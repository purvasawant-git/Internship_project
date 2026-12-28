"""
Violation Detector Service
===========================
Identifies and processes Corporate vehicle mileage violations (variance_km >= 50)
from the distance pipeline results.
Persists violations into `violation_log` via `ViolationManager` and exports
`Data/Violation_Reports/Violation_Report_DD-MM-YYYY.xlsx`.
"""

import logging
import os
import sys
from datetime import datetime
from typing import Optional, Union

import pandas as pd

from database.db_manager import DistanceDB, DEFAULT_DB_PATH
from database.violation_manager import ViolationManager

logger = logging.getLogger("gps_automation.violation_detector")

# Base directories
if getattr(sys, "frozen", False):
    _PROJECT_ROOT = os.path.dirname(sys.executable)
else:
    _SERVICES_DIR = os.path.dirname(os.path.abspath(__file__))
    _APP_DIR = os.path.dirname(_SERVICES_DIR)
    _PROJECT_ROOT = os.path.dirname(_APP_DIR)
DEFAULT_VIOLATION_REPORTS_DIR = os.path.join(_PROJECT_ROOT, "Data", "Violation_Reports")


def classify_streak_risk(current_streak: int) -> str:
    """
    Classify risk status based on consecutive violation streak:
      Streak = 0   -> NORMAL
      Streak = 1   -> WATCHLIST
      Streak = 2   -> CONCERNING
      Streak >= 3  -> CRITICAL
    """
    if current_streak >= 3:
        return "CRITICAL"
    elif current_streak == 2:
        return "CONCERNING"
    elif current_streak == 1:
        return "WATCHLIST"
    else:
        return "NORMAL"


def is_corporate_vehicle(category_val: Union[str, None]) -> bool:
    """
    Determine if a vehicle category corresponds strictly to 'Corporate'.
    Excludes all STR categories (e.g. 'STR-Exxon BLR', 'STR-Uber Black', etc.)
    and empty values.
    """
    if not category_val:
        return False
    norm = str(category_val).strip().lower()
    return norm == "corporate"


def is_intercity_service(service_type_val: Union[str, None]) -> bool:
    """
    Determine if a service type represents an Intercity service.
    Matches any service type where the first 9 characters (case-insensitive) are 'intercity'
    (e.g., 'Intercity One Way', 'Intercity Round Trip', etc. where the first 9 chars match).
    Handles single values or comma-separated lists of service types.
    """
    if not service_type_val:
        return False
    parts = [p.strip() for p in str(service_type_val).split(",") if p.strip()]
    for p in parts:
        if len(p) >= 9 and p[:9].lower() == "intercity":
            return True
        if p.lower().startswith("intercity"):
            return True
    return False


class ViolationDetector:
    """
    Production-grade service for Corporate vehicle violation detection and consecutive streak tracking.
    Maintains:
      1. `violation_log`: Daily transactional audit trail (Corporate only, NO Intercity, NO STR).
      2. `vehicle_violation_summary`: Stateful per-vehicle profile with streaks, 3-day history, and escalation counters.
      3. `Violation_Report.xlsx`: Single persistent action-oriented Excel report updated daily (NO CHANGES).
      4. `{date}_Violation.xlsx`: Daily violation report saving Risk Level (High, Moderate, Low) with Service Type column.
    """

    def __init__(
        self,
        db: Optional[DistanceDB] = None,
        violation_mgr: Optional[ViolationManager] = None,
        reports_dir: Optional[str] = None,
    ):
        self._owns_db = db is None
        self.db = db or DistanceDB()
        self.violation_mgr = violation_mgr or ViolationManager(self.db.conn)
        self.reports_dir = reports_dir or DEFAULT_VIOLATION_REPORTS_DIR
        os.makedirs(self.reports_dir, exist_ok=True)

    def process_violations(
        self,
        report_date: str,
        result_df: Optional[pd.DataFrame] = None,
        output_excel_path: Optional[str] = None,
    ) -> pd.DataFrame:
        """
        Main execution flow:
          1. Read result_distance for report_date if result_df is not supplied.
          2. Filter for Corporate vehicles and filter out Intercity trips (NO STR, NO Intercity).
          3. Log daily violations (variance >= 50 km) into `violation_log` audit trail.
          4. Update `vehicle_violation_summary` state machine:
             - If variance >= 50 km: current_streak += 1, update last_violation_date, update max_streak, track milestone counters.
             - If variance < 50 km: reset current_streak to 0, risk_status = NORMAL.
             - Maintain rolling last_3_days_variance list (latest 3 values).
             - Prevent duplicate execution on same date via last_processed_date guard.
          5. Export/Update persistent `Data/Violation_Reports/Violation_Report.xlsx` from `vehicle_violation_summary`.
          6. Export daily `Data/Violation_Reports/(date)_Violation.xlsx` with Risk Level (High, Moderate, Low) & Service Type.

        Returns:
          pd.DataFrame of all vehicle violation summaries.
        """
        logger.info("=" * 60)
        logger.info(f"[Violation Detector] Starting violation detection for date: {report_date}")
        logger.info("=" * 60)

        # 1. Fetch data from result_distance if not provided
        if result_df is None or result_df.empty:
            logger.info(f"[Violation Detector] Fetching results from result_distance for {report_date}...")
            result_df = self.db.get_results(report_date)

        if result_df is None or result_df.empty:
            logger.warning(f"[Violation Detector] No records found in result_distance for {report_date}.")
            return pd.DataFrame()

        # 2. Identify category column ('str_corporate' or 'STR/Corporate')
        cat_col = None
        for candidate in ("str_corporate", "STR/Corporate", "vehicle_category"):
            if candidate in result_df.columns:
                cat_col = candidate
                break

        # Identify service type column
        srv_col = None
        for candidate in ("service_type", "Service_Type", "Service Type"):
            if candidate in result_df.columns:
                srv_col = candidate
                break

        # Identify variance column ('variance_km', 'extra_gps_km')
        var_col = None
        for candidate in ("variance_km", "extra_gps_km"):
            if candidate in result_df.columns:
                var_col = candidate
                break

        if not var_col:
            logger.error("[Violation Detector] No variance/extra_gps_km column found in result DataFrame.")
            return pd.DataFrame()

        # 3. Process Corporate vehicles (exclude STR and Intercity)
        violation_records = []
        corporate_vehicle_map = {}  # { norm_veh: { raw_veh, gps_vendor, service_type, variance_km, is_violation } }

        for _, row in result_df.iterrows():
            category_raw = str(row.get(cat_col, "") or "") if cat_col else ""
            if not is_corporate_vehicle(category_raw):
                continue

            service_type_raw = str(row.get(srv_col, "") or "") if srv_col else ""
            if is_intercity_service(service_type_raw):
                logger.debug(
                    f"[Violation Detector] Skipping Intercity vehicle: {row.get('vehicle_no')} (Service Type: '{service_type_raw}')"
                )
                continue

            v_no = str(row.get("vehicle_no", "")).strip()
            if not v_no:
                continue

            norm_v = v_no.replace(" ", "").upper()

            try:
                variance_val = round(float(row.get(var_col, 0.0) or 0.0), 2)
            except (ValueError, TypeError):
                variance_val = 0.0

            is_violation = (variance_val >= 50.0)
            gps_vend = str(row.get("gps_vendor", "") or "").strip()

            corporate_vehicle_map[norm_v] = {
                "vehicle_no": v_no,
                "gps_vendor": gps_vend,
                "service_type": service_type_raw,
                "variance_km": variance_val,
                "is_violation": is_violation,
            }

            if is_violation:
                duty_slip = str(row.get("duty_slip_no", "") or "").strip()
                if duty_slip.lower() in ("nan", "none"):
                    duty_slip = ""

                # Risk level for daily log
                daily_risk = "High" if variance_val >= 100.0 else "Moderate"

                violation_records.append({
                    "report_date": report_date.strip(),
                    "duty_slip_no": duty_slip,
                    "vehicle_no": v_no,
                    "gps_vendor": gps_vend,
                    "vehicle_category": "Corporate",
                    "service_type": service_type_raw,
                    "car_bus": str(row.get("car_bus", row.get("Car/Bus", "")) or "").strip(),
                    "city": str(row.get("city", row.get("City", "")) or "").strip(),
                    "source": str(row.get("source", row.get("Source", "")) or "").strip(),
                    "variant": str(row.get("variant", row.get("Variant", "")) or "").strip(),
                    "vehicle_type": str(row.get("vehicle_type", row.get("Vehicle Type", "")) or "").strip(),
                    "duty_km": round(float(row.get("duty_km", 0.0) or 0.0), 2),
                    "gps_km": round(float(row.get("gps_km", 0.0) or 0.0), 2),
                    "variance_km": variance_val,
                    "risk_level": daily_risk,
                })

        # 4. Insert into daily transactional audit trail (violation_log)
        inserted_count, skipped_count = self.violation_mgr.insert_violations_batch(violation_records)
        logger.info(f"[Violation Detector] [Daily Log] Total violations today (>=50km): {len(violation_records)}")
        logger.info(f"[Violation Detector] [Daily Log] Inserted into violation_log: {inserted_count}, Skipped duplicates: {skipped_count}")

        # 5. Update State Machine in vehicle_violation_summary
        existing_summaries = self.violation_mgr.get_summary_map()
        clean_date = report_date.strip()

        updated_summaries = []
        critical_count = 0
        concerning_count = 0
        watchlist_count = 0

        for norm_v, current_info in corporate_vehicle_map.items():
            raw_v = current_info["vehicle_no"]
            gps_vend = current_info["gps_vendor"]
            srv_type = current_info["service_type"]
            today_variance = current_info["variance_km"]
            is_violation = current_info["is_violation"]

            # If vehicle has no violation today and no existing tracked summary, skip creating a NORMAL record
            if not is_violation and norm_v not in existing_summaries:
                continue

            # Load existing state or initialize default profile
            if norm_v in existing_summaries:
                profile = dict(existing_summaries[norm_v])
            else:
                profile = {
                    "vehicle_no": raw_v,
                    "gps_vendor": gps_vend,
                    "service_type": srv_type,
                    "current_streak": 0,
                    "last_3_days_variance": "",
                    "last_violation_date": "",
                    "risk_status": "NORMAL",
                    "max_streak": 0,
                    "count_critical": 0,
                    "count_concerning": 0,
                    "last_processed_date": "",
                }

            # If vehicle vendor was blank, fill from current
            if not profile.get("gps_vendor"):
                profile["gps_vendor"] = gps_vend
            if srv_type:
                profile["service_type"] = srv_type

            # Check idempotency guard: only update streak/history if not already processed for this date
            if profile.get("last_processed_date") != clean_date:
                # Update Rolling 3-Day Variance Window (Oldest -> Latest)
                raw_history_str = profile.get("last_3_days_variance", "") or ""
                history_list = [h.strip() for h in raw_history_str.split(",") if h.strip()]
                history_list.append(f"{today_variance:.1f}")
                profile["last_3_days_variance"] = ", ".join(history_list[-3:])

                # Update Streaks & Severity Counters
                if is_violation:
                    profile["current_streak"] += 1
                    profile["last_violation_date"] = clean_date

                    # Increment milestone escalation counters only once per reaching streak
                    if profile["current_streak"] == 2:
                        profile["count_concerning"] += 1
                    elif profile["current_streak"] == 3:
                        profile["count_critical"] += 1

                    # Update highest lifetime streak
                    if profile["current_streak"] > profile["max_streak"]:
                        profile["max_streak"] = profile["current_streak"]

                else:
                    # Reset streak to 0 on clean day
                    profile["current_streak"] = 0

                # Compute new Risk Status based on updated streak
                profile["risk_status"] = classify_streak_risk(profile["current_streak"])
                profile["last_processed_date"] = clean_date

            # Only retain/upsert active violation profiles (WATCHLIST, CONCERNING, CRITICAL)
            if profile["risk_status"] == "CRITICAL":
                critical_count += 1
                updated_summaries.append(profile)
            elif profile["risk_status"] == "CONCERNING":
                concerning_count += 1
                updated_summaries.append(profile)
            elif profile["risk_status"] == "WATCHLIST":
                watchlist_count += 1
                updated_summaries.append(profile)
            else:
                # If existing tracked vehicle became clean/NORMAL, remove it from summary table
                if norm_v in existing_summaries:
                    self.violation_mgr.delete_vehicle_summary(raw_v)

        # Batch upsert active violation profiles
        upserted = self.violation_mgr.upsert_summary_batch(updated_summaries)
        logger.info(f"[Violation Detector] [Summary] Upserted {upserted} active violation profiles (NORMAL excluded).")
        logger.info(f"[Violation Detector] [Summary State] CRITICAL: {critical_count} | CONCERNING: {concerning_count} | WATCHLIST: {watchlist_count}")

        # 6. Export to Single Persistent Violation_Report.xlsx
        if output_excel_path is None:
            output_excel_path = os.path.join(self.reports_dir, "Violation_Report.xlsx")

        summary_df = self.violation_mgr.get_all_summaries()

        # Build lookups from result_df to enrich Violation_Report.xlsx
        _car_bus_map = {}
        _city_map = {}
        _source_map = {}
        _variant_map = {}
        _vehicle_type_map = {}

        for _, row in result_df.iterrows():
            _v = str(row.get("vehicle_no", "")).strip()
            if not _v:
                continue
            _norm = _v.replace(" ", "").upper()
            _cb = str(row.get("car_bus", row.get("Car/Bus", "")) or "").strip()
            if _cb and _cb.lower() not in ("nan", "none"):
                _car_bus_map[_norm] = _cb
            _ct = str(row.get("city", row.get("City", "")) or "").strip()
            if _ct and _ct.lower() not in ("nan", "none"):
                _city_map[_norm] = _ct
            _sr = str(row.get("source", row.get("Source", "")) or "").strip()
            if _sr and _sr.lower() not in ("nan", "none"):
                _source_map[_norm] = _sr
            _vr = str(row.get("variant", row.get("Variant", "")) or "").strip()
            if _vr and _vr.lower() not in ("nan", "none"):
                _variant_map[_norm] = _vr
            _vt = str(row.get("vehicle_type", row.get("Vehicle Type", "")) or "").strip()
            if _vt and _vt.lower() not in ("nan", "none"):
                _vehicle_type_map[_norm] = _vt

        if not summary_df.empty:
            # Build presentation DataFrame with Sr. No. and professional headers
            summary_df.insert(0, "Sr. No.", range(1, len(summary_df) + 1))
            
            # Format display column for last 3 days variance with clear separator
            summary_df["last_3_days_variance"] = summary_df["last_3_days_variance"].apply(
                lambda x: " | ".join(s.strip() for s in str(x).split(",") if s.strip()) if x else "N/A"
            )

            # Enrich with lookups from result_df
            summary_df["car_bus"] = summary_df["vehicle_no"].apply(
                lambda v: _car_bus_map.get(str(v).strip().replace(" ", "").upper(), "")
            )
            summary_df["city"] = summary_df["vehicle_no"].apply(
                lambda v: _city_map.get(str(v).strip().replace(" ", "").upper(), "")
            )
            summary_df["source"] = summary_df["vehicle_no"].apply(
                lambda v: _source_map.get(str(v).strip().replace(" ", "").upper(), "")
            )
            summary_df["variant"] = summary_df["vehicle_no"].apply(
                lambda v: _variant_map.get(str(v).strip().replace(" ", "").upper(), "")
            )
            summary_df["vehicle_type"] = summary_df["vehicle_no"].apply(
                lambda v: _vehicle_type_map.get(str(v).strip().replace(" ", "").upper(), "")
            )

            export_df = summary_df.rename(columns={
                "Sr. No.": "Sr. No.",
                "vehicle_no": "Vehicle No",
                "gps_vendor": "GPS Vendor",
                "service_type": "Service_Type",
                "car_bus": "Car/Bus",
                "city": "City",
                "source": "Source",
                "variant": "Variant",
                "vehicle_type": "Vehicle Type",
                "current_streak": "Current Streak (Days)",
                "last_3_days_variance": "Last 3 Days Variance (KM)",
                "last_violation_date": "Last Violation Date",
                "risk_status": "Risk Status",
                "max_streak": "Max Streak (Days)",
                "count_critical": "Count Critical (Streak >= 3)",
                "count_concerning": "Count Concerning (Streak = 2)",
                "last_processed_date": "Last Processed Date",
                "updated_at": "Last Updated",
            })
        else:
            export_df = pd.DataFrame(columns=[
                "Sr. No.", "Vehicle No", "GPS Vendor", "Service_Type", "Car/Bus",
                "City", "Source", "Variant", "Vehicle Type",
                "Current Streak (Days)",
                "Last 3 Days Variance (KM)", "Last Violation Date", "Risk Status",
                "Max Streak (Days)", "Count Critical (Streak >= 3)",
                "Count Concerning (Streak = 2)", "Last Processed Date", "Last Updated"
            ])

        try:
            export_df.to_excel(output_excel_path, index=False, engine="openpyxl")
            logger.info(f"[Violation Detector] [SUCCESS] Updated persistent report ({len(export_df)} vehicles) -> {output_excel_path}")
        except Exception as e:
            logger.error(f"[Violation Detector] Failed to write persistent Excel report: {e}", exc_info=True)

        # 7. Export Daily Violation File: Data/Violation_Reports/(date)_Violation.xlsx
        # Saves Risk Level (High, Moderate, Low) and Service Type (Intercity...others)
        daily_records = []
        for _, row in result_df.iterrows():
            category_raw = str(row.get(cat_col, "") or "") if cat_col else ""
            if not is_corporate_vehicle(category_raw):
                continue

            v_no = str(row.get("vehicle_no", "")).strip()
            if not v_no:
                continue

            service_type_raw = str(row.get(srv_col, "") or "") if srv_col else ""
            duty_slip = str(row.get("duty_slip_no", "") or "").strip()
            if duty_slip.lower() in ("nan", "none"):
                duty_slip = ""

            try:
                variance_val = round(float(row.get(var_col, 0.0) or 0.0), 2)
            except (ValueError, TypeError):
                variance_val = 0.0

            try:
                d_km = round(float(row.get("duty_km", 0.0) or 0.0), 2)
            except (ValueError, TypeError):
                d_km = 0.0

            try:
                g_km = round(float(row.get("gps_km", 0.0) or 0.0), 2)
            except (ValueError, TypeError):
                g_km = 0.0

            if variance_val >= 100.0:
                risk_lvl = "High"
            elif variance_val >= 50.0:
                risk_lvl = "Moderate"
            else:
                risk_lvl = "Low"

            daily_records.append({
                "Report Date": clean_date,
                "Duty Slip No": duty_slip,
                "Vehicle No": v_no,
                "GPS Vendor": str(row.get("gps_vendor", "") or "").strip(),
                "Vehicle Category": "Corporate",
                "Service_Type": service_type_raw,
                "Car/Bus": str(row.get("car_bus", row.get("Car/Bus", "")) or "").strip(),
                "City": str(row.get("city", row.get("City", "")) or "").strip(),
                "Source": str(row.get("source", row.get("Source", "")) or "").strip(),
                "Variant": str(row.get("variant", row.get("Variant", "")) or "").strip(),
                "Vehicle Type": str(row.get("vehicle_type", row.get("Vehicle Type", "")) or "").strip(),
                "Duty KM": d_km,
                "GPS KM": g_km,
                "Variance KM": variance_val,
                "Risk Level": risk_lvl,
            })

        if daily_records:
            daily_df = pd.DataFrame(daily_records)
            daily_df = daily_df.sort_values(by="Variance KM", ascending=False).reset_index(drop=True)
        else:
            daily_df = pd.DataFrame(columns=[
                "Report Date", "Duty Slip No", "Vehicle No", "GPS Vendor",
                "Vehicle Category", "Service_Type", "Car/Bus", "City", "Source", "Variant", "Vehicle Type",
                "Duty KM", "GPS KM", "Variance KM", "Risk Level"
            ])

        daily_excel_path = os.path.join(self.reports_dir, f"{clean_date}_Violation.xlsx")
        try:
            daily_df.to_excel(daily_excel_path, index=False, engine="openpyxl")
            logger.info(
                f"[Violation Detector] [SUCCESS] Exported daily violation report ({len(daily_df)} vehicles) -> {daily_excel_path}"
            )
            # Clean up older naming format if present
            legacy_report_path = os.path.join(self.reports_dir, f"Violation_Report_{clean_date}.xlsx")
            if os.path.exists(legacy_report_path):
                try:
                    os.remove(legacy_report_path)
                    logger.info(f"[Violation Detector] Removed legacy report format: {legacy_report_path}")
                except Exception:
                    pass
        except Exception as e:
            logger.error(f"[Violation Detector] Failed to write daily Excel report: {e}", exc_info=True)

        logger.info("=" * 60)
        logger.info(f"[Violation Detector] Completed violation processing for {report_date}")
        logger.info("=" * 60)

        return summary_df

    def close(self) -> None:
        """Cleanup resources."""
        if self._owns_db and self.db:
            self.db.close()
