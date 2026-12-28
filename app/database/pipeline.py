"""
Distance Pipeline — JOIN, Calculate, Export
=============================================
Pipeline Flow:
  1. Read gps_distance & ops_distance from distance.db for yesterday's date
  2. LEFT JOIN on vehicle_no (report_date = duty_date)
  3. Calculate: EXTRA_GPS_KM = GPS_KM - DUTY_KM
  4. Assign risk_status:
     - 0 - 50 km   : Normal
     - 50 - 100 km : Moderate
     - 100+ km     : High Risk
  5. Upsert into result_distance
  6. Export Data/Result/(DD-MM-YYYY)_extra_km.xlsx
  7. Detect Corporate vehicle violations (variance >= 50 km) -> violation_log
  8. Export Data/Violation_Reports/Violation_Report_DD-MM-YYYY.xlsx

Usage:
    python app/database/pipeline.py          # runs for yesterday
    python app/database/pipeline.py 06-09-2026  # runs for specific date
"""

import logging
import os
import sys
from datetime import datetime, timedelta
from typing import Optional

# Ensure project root and app dir are in sys.path
if getattr(sys, "frozen", False):
    _PROJECT_ROOT = os.path.dirname(sys.executable)
    _APP_DIR = os.path.join(_PROJECT_ROOT, "app") if os.path.exists(os.path.join(_PROJECT_ROOT, "app")) else _PROJECT_ROOT
else:
    _THIS_DIR = os.path.dirname(os.path.abspath(__file__))
    _APP_DIR = os.path.dirname(_THIS_DIR)
    _PROJECT_ROOT = os.path.dirname(_APP_DIR)

for _p in (_PROJECT_ROOT, _APP_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import re

import pandas as pd

from database.db_manager import DistanceDB

logger = logging.getLogger("gps_automation.pipeline")

# Regex for standard Indian vehicle registration: 2 letters + 2 digits + 1-3 letters + 1-4 digits
_BASE_REG_PATTERN = re.compile(r'^([A-Z]{2}\d{2}[A-Z]{1,3}\d{1,4})', re.IGNORECASE)


def _extract_base_registration(vehicle_str: str) -> str:
    """
    Extract the base Indian vehicle registration number, stripping any
    vendor-appended suffixes (e.g., -CAR, -BUS, -ECOGAS140).
    Used as a safety net for Aditi data flowing through the pipeline.
    """
    clean = vehicle_str.replace(" ", "").upper()
    match = _BASE_REG_PATTERN.match(clean)
    if match:
        return match.group(1)
    return clean


# ─────────────────────────────────────────────────────────────────────────────
# Risk Classification
# ─────────────────────────────────────────────────────────────────────────────

def classify_risk(extra_km: float) -> str:
    """
    Assign risk status based on extra GPS km.
      0 - 50 km   -> Normal
      50 - 100 km  -> Moderate
      100+ km      -> High Risk
    """
    if extra_km < 50:
        return "Normal"
    elif extra_km < 100:
        return "Moderate"
    else:
        return "High Risk"


# ─────────────────────────────────────────────────────────────────────────────
# Ingest from Temp Excel (fallback for vendors that haven't written to DB)
# ─────────────────────────────────────────────────────────────────────────────

def ingest_vendor_excel_to_db(db: DistanceDB, report_date: str) -> int:
    """
    Scan app/Data/GPS_Distance/ for (vendor)_Distance_(date).xlsx files
    and import any records not already in the database.

    Returns total records ingested.
    """
    gps_dist_dir = os.path.join(_PROJECT_ROOT, "Data", "GPS_Distance")
    if not os.path.isdir(gps_dist_dir):
        gps_dist_dir = os.path.join(_APP_DIR, "Data", "GPS_Distance")
    if not os.path.isdir(gps_dist_dir):
        logger.warning(f"[Pipeline] GPS_Distance directory not found: {gps_dist_dir}")
        return 0

    total = 0
    vendor_map = {
        "Mapmyindia": "Mapmyindia",
        "Sensel": "Sensel Technology",
        "Transight": "Transight Compass Pro",
        "Aditi": "Aditi Tracking",
        "Force": "Force i-Pulse",
        "Tata": "TM Fleet Edge",
        "Eicher": "My Eicher",
    }

    for filename in os.listdir(gps_dist_dir):
        if not filename.endswith(".xlsx") or filename.startswith("~$"):
            continue

        # Match files like Transight_Distance_06-09-2026.xlsx
        vendor_name = None
        for prefix, vendor in vendor_map.items():
            if filename.lower().startswith(prefix.lower()):
                vendor_name = vendor
                break

        if not vendor_name:
            continue

        # Check if the date in the filename matches
        if report_date.replace("/", "-") not in filename:
            continue

        filepath = os.path.join(gps_dist_dir, filename)
        try:
            df = pd.read_excel(filepath, engine="openpyxl")
            if df.empty:
                continue

            # Normalise column names
            col_map = {}
            for col in df.columns:
                cl = col.strip().lower()
                if "vehicle" in cl and "no" in cl:
                    col_map[col] = "vehicle_no"
                elif "distance" in cl or "km" in cl:
                    col_map[col] = "gps_km"
                elif "str" in cl or "corporate" in cl:
                    col_map[col] = "str_corporate"

            if "vehicle_no" not in col_map.values():
                logger.warning(f"[Pipeline] No vehicle_no column in {filename}. Skipping.")
                continue

            df = df.rename(columns=col_map)

            try:
                from services.ignore_filter import load_ignore_set, filter_ignored_vehicles
                _ignore_set = load_ignore_set()
                if _ignore_set:
                    df, _ = filter_ignored_vehicles(df, vendor_name, _ignore_set)
            except Exception as _e:
                logger.debug(f"[Pipeline] Ignore filter check error: {_e}")

            records = []
            for _, row in df.iterrows():
                vno = str(row.get("vehicle_no", "")).strip()
                if not vno:
                    continue

                # Normalize Aditi vehicle numbers (strip -CAR, -BUS, etc.)
                if vendor_name == "Aditi Tracking":
                    vno = _extract_base_registration(vno)

                km_val = row.get("gps_km", 0.0)
                no_duty = 0
                if isinstance(km_val, str):
                    if km_val.lower().strip() in ("no duty", "no data", ""):
                        km_val = 0.0
                        no_duty = 1
                    else:
                        try:
                            km_val = float(km_val)
                        except ValueError:
                            km_val = 0.0
                            no_duty = 1

                records.append({
                    "vehicle_no": vno,
                    "gps_vendor": vendor_name,
                    "gps_km": float(km_val),
                    "report_date": report_date,
                    "no_duty_flag": no_duty,
                    "str_corporate": str(row.get("str_corporate", "") or "").strip(),
                })

            if records:
                count = db.upsert_gps_batch(records)
                total += count
                logger.info(f"[Pipeline] Ingested {count} records from {filename} -> gps_distance")

        except Exception as e:
            logger.error(f"[Pipeline] Error reading {filename}: {e}")

    return total


# ─────────────────────────────────────────────────────────────────────────────
# OPS Excel Ingest (fallback)
# ─────────────────────────────────────────────────────────────────────────────

def ingest_ops_excel_to_db(db: DistanceDB, report_date: str) -> int:
    """
    Scan app/Data/GPS_Distance/ for OPS_Distance_(date).xlsx and import
    into ops_distance table.

    Returns total records ingested.
    """
    gps_dist_dir = os.path.join(_PROJECT_ROOT, "Data", "GPS_Distance")
    if not os.path.isdir(gps_dist_dir):
        gps_dist_dir = os.path.join(_APP_DIR, "Data", "GPS_Distance")
    if not os.path.isdir(gps_dist_dir):
        return 0

    total = 0
    for filename in os.listdir(gps_dist_dir):
        if not filename.lower().startswith("ops") or not filename.endswith(".xlsx"):
            continue
        if filename.startswith("~$"):
            continue
        if report_date.replace("/", "-") not in filename:
            continue

        filepath = os.path.join(gps_dist_dir, filename)
        try:
            df = pd.read_excel(filepath, engine="openpyxl")
            if df.empty:
                continue

            records = []
            for _, row in df.iterrows():
                vno = str(row.get("Vehicle No", row.get("vehicle_no", ""))).strip()
                duty_slip = str(row.get("Duty Slip No", row.get("duty_slip_no", ""))).strip()
                from_km = float(row.get("From KM", row.get("from_km", 0.0)) or 0.0)
                to_km = float(row.get("To KM", row.get("to_km", 0.0)) or 0.0)
                dist_val = row.get("Distance (km)", row.get("Distance", row.get("distance", 0.0)))
                try:
                    distance = float(dist_val or 0.0)
                except (ValueError, TypeError):
                    distance = 0.0

                # duty_km: use calculated distance directly if present (> 0), else fallback to to_km - from_km
                duty_km = distance if distance > 0 else ((to_km - from_km) if (to_km > 0 and from_km >= 0) else 0.0)

                service_type = str(row.get("Service_Type", row.get("Service Type", row.get("service_type", ""))) or "").strip()
                if service_type.lower() in ("nan", "none"):
                    service_type = ""

                car_bus = str(row.get("Car/Bus", row.get("car_bus", "")) or "").strip()
                if car_bus.lower() in ("nan", "none"):
                    car_bus = ""

                city = str(row.get("City", row.get("city", "")) or "").strip()
                if city.lower() in ("nan", "none"):
                    city = ""
                source_val = str(row.get("Source", row.get("source", "")) or "").strip()
                if source_val.lower() in ("nan", "none"):
                    source_val = ""
                variant = str(row.get("Variant", row.get("variant", "")) or "").strip()
                if variant.lower() in ("nan", "none"):
                    variant = ""
                vehicle_type = str(row.get("Vehicle Type", row.get("vehicle_type", "")) or "").strip()
                if vehicle_type.lower() in ("nan", "none"):
                    vehicle_type = ""

                if not vno or not duty_slip or duty_slip.startswith("Error") or duty_slip.lower() in ("nan", "none", "no matching records", "no duties.", "no duties"):
                    continue

                records.append({
                    "duty_slip_no": duty_slip,
                    "vehicle_no": vno,
                    "duty_km": abs(duty_km),
                    "duty_date": report_date,
                    "service_type": service_type,
                    "car_bus": car_bus,
                    "city": city,
                    "source": source_val,
                    "variant": variant,
                    "vehicle_type": vehicle_type,
                })

            if records:
                count = db.upsert_ops_batch(records)
                total += count
                logger.info(f"[Pipeline] Ingested {count} OPS records from {filename} -> ops_distance")

        except Exception as e:
            logger.error(f"[Pipeline] Error reading OPS file {filename}: {e}")

    return total


# ─────────────────────────────────────────────────────────────────────────────
# In-Memory DataFrame Standardizers
# ─────────────────────────────────────────────────────────────────────────────

def standardize_gps_dataframe(
    df: pd.DataFrame,
    vendor_name: str,
    report_date: str,
) -> list[dict]:
    """
    Standardize a single vendor's DataFrame into database-ready records.
    """
    if df is None or df.empty:
        return []

    col_map = {}
    for col in df.columns:
        cl = str(col).strip().lower()
        if "vehicle" in cl and "no" in cl:
            col_map[col] = "vehicle_no"
        elif "total distance" in cl or "distance" in cl or "km" in cl:
            col_map[col] = "gps_km"
        elif "str" in cl or "corporate" in cl:
            col_map[col] = "str_corporate"

    renamed = df.rename(columns=col_map)
    if "vehicle_no" not in renamed.columns:
        logger.warning(f"[Pipeline] No vehicle_no column in {vendor_name} DataFrame. Columns: {list(df.columns)}")
        return []

    records = []
    for _, row in renamed.iterrows():
        vno = str(row.get("vehicle_no", "")).strip()
        if not vno or vno.lower() in ("nan", "none"):
            continue

        # Normalize Aditi vehicle numbers (strip -CAR, -BUS, -ECOGAS140 etc.)
        if vendor_name == "Aditi Tracking":
            vno = _extract_base_registration(vno)

        km_val = row.get("gps_km", 0.0)
        no_duty = 0
        if isinstance(km_val, str):
            if km_val.lower().strip() in ("no duty", "no data", ""):
                km_val = 0.0
                no_duty = 1
            else:
                try:
                    km_val = float(km_val)
                except ValueError:
                    km_val = 0.0
                    no_duty = 1
        else:
            try:
                km_val = float(km_val) if pd.notna(km_val) else 0.0
            except (ValueError, TypeError):
                km_val = 0.0

        records.append({
            "vehicle_no": vno,
            "gps_vendor": vendor_name,
            "gps_km": float(km_val),
            "report_date": report_date,
            "no_duty_flag": no_duty,
            "str_corporate": str(row.get("str_corporate", "") or "").strip(),
        })
    return records


def standardize_ops_dataframe(df: pd.DataFrame, report_date: str) -> list[dict]:
    """
    Standardize OPS DataFrame into database-ready records.
    """
    if df is None or df.empty:
        return []

    records = []
    for _, row in df.iterrows():
        vno = str(row.get("Vehicle No", row.get("vehicle_no", ""))).strip()
        duty_slip = str(row.get("Duty Slip No", row.get("duty_slip_no", ""))).strip()
        from_km = float(row.get("From KM", row.get("from_km", 0.0)) or 0.0)
        to_km = float(row.get("To KM", row.get("to_km", 0.0)) or 0.0)
        dist_val = row.get("Distance (km)", row.get("Distance", row.get("distance", 0.0)))
        try:
            distance = float(dist_val or 0.0)
        except (ValueError, TypeError):
            distance = 0.0

        # duty_km: use calculated distance directly if present (> 0), else fallback to to_km - from_km
        duty_km = distance if distance > 0 else ((to_km - from_km) if (to_km > 0 and from_km >= 0) else 0.0)

        service_type = str(row.get("Service_Type", row.get("Service Type", row.get("service_type", ""))) or "").strip()
        if service_type.lower() in ("nan", "none"):
            service_type = ""

        car_bus = str(row.get("Car/Bus", row.get("car_bus", "")) or "").strip()
        if car_bus.lower() in ("nan", "none"):
            car_bus = ""

        city = str(row.get("City", row.get("city", "")) or "").strip()
        if city.lower() in ("nan", "none"):
            city = ""
        source_val = str(row.get("Source", row.get("source", "")) or "").strip()
        if source_val.lower() in ("nan", "none"):
            source_val = ""
        variant = str(row.get("Variant", row.get("variant", "")) or "").strip()
        if variant.lower() in ("nan", "none"):
            variant = ""
        vehicle_type = str(row.get("Vehicle Type", row.get("vehicle_type", "")) or "").strip()
        if vehicle_type.lower() in ("nan", "none"):
            vehicle_type = ""

        if not vno or not duty_slip or duty_slip.startswith("Error") or duty_slip.lower() in (
            "nan", "none", "no matching records", "no duties.", "no duties", "no duty slips extracted", "n/a", "no data available"
        ):
            continue

        records.append({
            "duty_slip_no": duty_slip,
            "vehicle_no": vno,
            "duty_km": abs(float(duty_km)),
            "duty_date": report_date,
            "service_type": service_type,
            "car_bus": car_bus,
            "city": city,
            "source": source_val,
            "variant": variant,
            "vehicle_type": vehicle_type,
        })
    return records


# ─────────────────────────────────────────────────────────────────────────────
# Pre-Result Database Validation
# ─────────────────────────────────────────────────────────────────────────────

ALL_GPS_VENDORS = [
    "Mapmyindia",
    "Aditi Tracking",
    "Sensel Technology",
    "Transight Compass Pro",
    "Force i-Pulse",
    # "TM Fleet Edge",  # Temporarily excluded per requirement
    "My Eicher",
]


def validate_pipeline_data(
    db: DistanceDB,
    report_date: str,
    expected_vendors: Optional[list[str]] = None,
    allow_partial_gps: bool = True,
) -> tuple[bool, dict]:
    """
    Validate data completeness in distance.db before result calculation and export.

    Verification Rules:
      1. OPS Data: Must exist in ops_distance for report_date. (CRITICAL)
         Without OPS duty slips, duty_km is 0 for all vehicles, yielding 100% false extra km.
      2. GPS Data: Total records across all vendors must be > 0. (CRITICAL)
      3. Vendor Breakdown: Verify each vendor returned records in .db.
         Reports per-vendor status (PASS / FAILED / SKIPPED).

    Args:
        db: Connected DistanceDB instance.
        report_date: Date string (DD-MM-YYYY).
        expected_vendors: Optional list of vendor names to check.
        allow_partial_gps: If True, partial GPS results are accepted as long as at least
                           one vendor succeeded and OPS exists.

    Returns:
        tuple[bool, dict]: (is_valid, validation_summary)
    """
    vendors = expected_vendors or ALL_GPS_VENDORS
    vendor_counts = db.get_vendor_record_counts(report_date)
    ops_count = db.get_ops_record_count(report_date)
    total_gps = sum(vendor_counts.values())

    aditi_enabled = os.getenv("ADITI_ENABLED", "true").strip().lower() != "false"
    tata_enabled = os.getenv("TATA", os.getenv("TATA_ENABLED", "true")).strip().lower() not in ("false", "0", "no")
    ops_enabled = os.getenv("OPS", os.getenv("OPS_ENABLED", "true")).strip().lower() not in ("false", "0", "no")

    has_critical_error = False
    critical_reasons = []

    # 1. OPS Verification
    if ops_count > 0:
        ops_status = "PASS"
    elif not ops_enabled:
        ops_status = "SKIPPED"
    else:
        ops_status = "FAILED"
        has_critical_error = True
        critical_reasons.append("OPS duty slip data is completely missing in database.")

    # 2. Per-vendor Verification
    vendor_statuses = {}
    missing_vendors = []
    success_vendors = []

    for v in vendors:
        cnt = vendor_counts.get(v, 0)
        # Check case-insensitive / bi-directional normalized match if exact key not found
        if cnt == 0:
            for k, val in vendor_counts.items():
                if v.lower() in k.lower() or k.lower() in v.lower():
                    cnt = val
                    break

        if v.lower() == "aditi" and not aditi_enabled:
            status = "SKIPPED"
        elif v.lower() in ("tm fleet edge", "tata", "tata motors") and not tata_enabled:
            status = "SKIPPED"
        elif cnt > 0:
            status = "PASS"
            success_vendors.append(v)
        else:
            status = "FAILED"
            missing_vendors.append(v)

        vendor_statuses[v] = {"count": cnt, "status": status}

    # 3. Overall GPS check
    if total_gps == 0:
        has_critical_error = True
        critical_reasons.append("No GPS distance records found across any vendor in database.")
    elif not allow_partial_gps and missing_vendors:
        has_critical_error = True
        critical_reasons.append(f"Missing required vendors: {', '.join(missing_vendors)}")

    is_valid = not has_critical_error

    # Log structured validation summary table
    logger.info("=" * 75)
    logger.info(f"DATABASE PRE-RESULT VALIDATION REPORT — Date: {report_date}")
    logger.info("=" * 75)
    logger.info(f"{'Dataset / Vendor':<30} {'In-DB Records':<15} {'Status':<12} {'Critical'}")
    logger.info("-" * 75)
    logger.info(f"{'OPS Manifest V3 (Duty Slips)':<30} {ops_count:<15} {ops_status:<12} YES")
    logger.info("-" * 75)

    for v, info in vendor_statuses.items():
        logger.info(f"{v:<30} {info['count']:<15} {info['status']:<12} NO")

    logger.info("-" * 75)
    logger.info(
        f"Validation Summary: Total GPS Records = {total_gps} | "
        f"OPS Records = {ops_count} | "
        f"Vendors with Data = {len(success_vendors)}/{len(vendors)}"
    )

    if has_critical_error:
        logger.error("=" * 75)
        logger.error("[Validation] CRITICAL DATASET(S) MISSING — RESULT GENERATION HALTED!")
        for r in critical_reasons:
            logger.error(f"  • {r}")
        logger.error("Result.xlsx / (date)_extra_km.xlsx generation PREVENTED to avoid false variance.")
        logger.error("=" * 75)
    else:
        logger.info("[Validation] All critical datasets verified. Proceeding to Result.xlsx generation.")
        logger.info("=" * 75)

    summary = {
        "is_valid": is_valid,
        "ops_count": ops_count,
        "total_gps": total_gps,
        "vendor_statuses": vendor_statuses,
        "critical_reasons": critical_reasons,
    }
    return is_valid, summary


# ─────────────────────────────────────────────────────────────────────────────
# Main Pipeline
# ─────────────────────────────────────────────────────────────────────────────

def run_pipeline(
    report_date: str,
    vendor_dfs: Optional[dict[str, pd.DataFrame]] = None,
    ops_df: Optional[pd.DataFrame] = None,
    db: Optional[DistanceDB] = None,
    expected_vendors: Optional[list[str]] = None,
) -> pd.DataFrame:
    """
    Execute the full pipeline for a given date:
      1. Ingest GPS and OPS DataFrames (in-memory or Excel fallback)
      2. Validate data in database (verify vendors, verify OPS, block if critical missing)
      3. JOIN gps_distance & ops_distance on vehicle_no
      4. Calculate: extra_gps_km = gps_km - duty_km
      5. Classify risk status (Normal, Moderate, High Risk)
      6. Upsert into result_distance
      7. Export Data/Result/(date)_extra_km.xlsx (NO Result.xlsx)
      8. Detect Corporate violations, update state machine, and export Violation reports

    Args:
        report_date: Date string in DD-MM-YYYY format (e.g. "06-09-2026")
        vendor_dfs: Optional dict of {vendor_name: pd.DataFrame}
        ops_df: Optional OPS pd.DataFrame
        db: Optional pre-existing DistanceDB instance
        expected_vendors: Optional list of vendor names to validate

    Returns:
        DataFrame of result_distance for the given date, or empty DataFrame if validation fails.
    """
    close_db = db is None
    if db is None:
        db = DistanceDB()

    logger.info("=" * 60)
    logger.info(f"[Pipeline] Starting pipeline for date: {report_date}")
    logger.info("=" * 60)

    try:
        # ── Step 1: Ingest Data (In-Memory or File Fallback) ─────────────────
        if vendor_dfs:
            logger.info(f"[Pipeline] Processing {len(vendor_dfs)} in-memory vendor DataFrames...")
            all_gps_records = []
            for v_name, v_df in vendor_dfs.items():
                v_records = standardize_gps_dataframe(v_df, v_name, report_date)
                all_gps_records.extend(v_records)
                logger.info(f"[Pipeline] Vendor '{v_name}': {len(v_records)} records prepared")

            # Single batch upsert for all GPS data
            if all_gps_records:
                upserted = db.upsert_gps_batch(all_gps_records)
                logger.info(f"[Pipeline] [SUCCESS] Single batch upsert: {upserted} GPS records -> distance.db")
        else:
            logger.info("[Pipeline] No in-memory GPS DataFrames provided. Falling back to Excel files...")
            gps_ingested = ingest_vendor_excel_to_db(db, report_date)
            logger.info(f"[Pipeline] GPS Excel ingest fallback: {gps_ingested} records")

        # ── Build Master Lookups & Valid Vehicles from OPS_New_Master.xlsx ──
        car_bus_lookup: dict[str, str] = {}
        city_lookup: dict[str, str] = {}
        source_lookup: dict[str, str] = {}
        variant_lookup: dict[str, str] = {}
        vehicle_type_lookup: dict[str, str] = {}
        str_corporate_lookup: dict[str, str] = {}
        valid_master_keys: set[str] = set()

        try:
            from services.ignore_filter import get_reg_variants
        except ImportError:
            def get_reg_variants(v: str) -> list[str]:
                c = v.replace(" ", "").upper()
                return [c]

        # Always load OPS_New_Master.xlsx as the Single Source of Truth for metadata & valid fleet
        master_candidates = [
            os.path.join(_PROJECT_ROOT, "Data", "GPS_Details", "OPS_New_Master.xlsx"),
            os.path.join(_PROJECT_ROOT, "Data", "OPS_New_Master.xlsx"),
            os.path.join(_APP_DIR, "Data", "GPS_Details", "OPS_New_Master.xlsx"),
        ]
        master_path = None
        for cand in master_candidates:
            if os.path.exists(cand):
                master_path = cand
                break

        if master_path:
            try:
                master_df = pd.read_excel(master_path, engine="openpyxl")
                for _, row in master_df.iterrows():
                    vno = str(row.get("Vehicle No", "") or "").strip()
                    if not vno or vno.lower() in ("nan", "none"):
                        continue

                    cb = str(row.get("Car/Bus", "") or "").strip()
                    ct = str(row.get("City", "") or "").strip()
                    sr = str(row.get("Source", "") or "").strip()
                    vr = str(row.get("Variant", "") or "").strip()
                    vt = str(row.get("Vehicle Type", "") or "").strip()
                    sc = str(row.get("STR/Corporate", row.get("STR / Corporate", "")) or "").strip()

                    for v_variant in get_reg_variants(vno):
                        valid_master_keys.add(v_variant)
                        if cb and cb.lower() not in ("nan", "none"):
                            car_bus_lookup[v_variant] = cb
                        if ct and ct.lower() not in ("nan", "none"):
                            city_lookup[v_variant] = ct
                        if sr and sr.lower() not in ("nan", "none"):
                            source_lookup[v_variant] = sr
                        if vr and vr.lower() not in ("nan", "none"):
                            variant_lookup[v_variant] = vr
                        if vt and vt.lower() not in ("nan", "none"):
                            vehicle_type_lookup[v_variant] = vt
                        if sc and sc.lower() not in ("nan", "none"):
                            str_corporate_lookup[v_variant] = sc

                logger.info(
                    f"[Pipeline] Master fleet loaded from {os.path.basename(master_path)}: "
                    f"{len(valid_master_keys)} recognized keys, {len(city_lookup)} cities, {len(str_corporate_lookup)} STR/Corp"
                )
            except Exception as e:
                logger.warning(f"[Pipeline] Could not load OPS master for lookups: {e}")

        if ops_df is not None and not ops_df.empty:
            logger.info(f"[Pipeline] Processing in-memory OPS DataFrame ({len(ops_df)} rows)...")
            ops_records = standardize_ops_dataframe(ops_df, report_date)
            if ops_records:
                upserted_ops = db.upsert_ops_batch(ops_records)
                logger.info(f"[Pipeline] [SUCCESS] Single batch upsert: {upserted_ops} OPS records -> distance.db")
        else:
            logger.info("[Pipeline] Falling back to OPS Excel files...")
            ops_ingested = ingest_ops_excel_to_db(db, report_date)
            logger.info(f"[Pipeline] OPS Excel ingest fallback: {ops_ingested} records")

        # ── Step 2: Validate Data in DB Before Result Generation ────────────
        is_valid, val_summary = validate_pipeline_data(db, report_date, expected_vendors=expected_vendors)
        if not is_valid:
            logger.error(
                f"[Pipeline] [HALTED] Result generation aborted for {report_date}. "
                "Critical dataset(s) missing. (date)_extra_km.xlsx was not created."
            )
            return pd.DataFrame()

        # ── Step 3: Read data from DB ────────────────────────────────────────
        gps_df = db.get_gps_data(report_date)
        ops_from_db = db.get_ops_data(report_date)

        logger.info(f"[Pipeline] GPS records in DB for {report_date}: {len(gps_df)}")
        logger.info(f"[Pipeline] OPS records in DB for {report_date}: {len(ops_from_db)}")

        if gps_df.empty:
            logger.warning(f"[Pipeline] No GPS data found for {report_date}. Skipping calculation.")
            return pd.DataFrame()

        def to_canonical_key(val: str) -> str:
            clean = str(val or "").replace(" ", "").replace("-", "").upper()
            if clean.startswith("TS") and len(clean) >= 4 and clean[2:4].isdigit():
                return "TG" + clean[2:]
            return clean

        # ── Step 4: Filter GPS records against OPS_New_Master & JOIN with OPS ──
        gps_df["join_key"] = gps_df["vehicle_no"].apply(to_canonical_key)

        if valid_master_keys:
            # Add canonical versions of all master keys
            canon_master_keys = {to_canonical_key(k) for k in valid_master_keys}
            before_len = len(gps_df)
            gps_df = gps_df[gps_df["join_key"].isin(canon_master_keys)].copy()
            dropped_cnt = before_len - len(gps_df)
            if dropped_cnt > 0:
                logger.info(
                    f"[Pipeline] Filtered out {dropped_cnt} unlisted GPS records not found in OPS_New_Master.xlsx "
                    f"({len(gps_df)} valid company vehicles retained)"
                )

        # Deduplicate gps_df by join_key (keep highest gps_km to prevent 0km overwriting valid travel)
        gps_df = (
            gps_df.sort_values(by="gps_km", ascending=False)
            .drop_duplicates(subset=["join_key"], keep="first")
            .reset_index(drop=True)
        )

        if not ops_from_db.empty:
            ops_from_db["join_key"] = ops_from_db["vehicle_no"].apply(to_canonical_key)
            ops_grouped = ops_from_db.groupby("join_key", as_index=False).agg({
                "duty_slip_no": lambda s: ", ".join([str(x).strip() for x in s if str(x).strip() and str(x).lower() not in ("nan", "none")]),
                "duty_km": "sum",
                "service_type": lambda s: ", ".join([str(x).strip() for x in s if str(x).strip() and str(x).lower() not in ("nan", "none")]),
                "car_bus": "first",
                "city": "first",
                "source": "first",
                "variant": "first",
                "vehicle_type": "first",
            })
            merged = gps_df.merge(
                ops_grouped[["join_key", "duty_slip_no", "duty_km", "service_type", "car_bus", "city", "source", "variant", "vehicle_type"]],
                on="join_key",
                how="left",
                suffixes=("", "_ops"),
            )
        else:
            merged = gps_df.copy()
            merged["duty_slip_no"] = None
            merged["duty_km"] = 0.0
            merged["service_type"] = ""
            merged["car_bus"] = ""
            merged["city"] = ""
            merged["source"] = ""
            merged["variant"] = ""
            merged["vehicle_type"] = ""

        merged["duty_km"] = merged["duty_km"].fillna(0.0)
        merged["duty_slip_no"] = merged["duty_slip_no"].fillna("")
        merged["service_type"] = merged["service_type"].fillna("")
        merged["car_bus"] = merged["car_bus"].fillna("")
        merged["city"] = merged["city"].fillna("")
        merged["source"] = merged["source"].fillna("")
        merged["variant"] = merged["variant"].fillna("")
        merged["vehicle_type"] = merged["vehicle_type"].fillna("")

        # Apply lookups from OPS Master for ALL vehicles
        # (ensures vehicles without valid duty slips still get their metadata values)
        if car_bus_lookup:
            merged["car_bus"] = merged.apply(
                lambda r: car_bus_lookup.get(r["join_key"], r["car_bus"] if r["car_bus"] else ""),
                axis=1,
            )
        if city_lookup:
            merged["city"] = merged.apply(
                lambda r: city_lookup.get(r["join_key"], r["city"] if r["city"] else ""),
                axis=1,
            )
        if source_lookup:
            merged["source"] = merged.apply(
                lambda r: source_lookup.get(r["join_key"], r["source"] if r["source"] else ""),
                axis=1,
            )
        if variant_lookup:
            merged["variant"] = merged.apply(
                lambda r: variant_lookup.get(r["join_key"], r["variant"] if r["variant"] else ""),
                axis=1,
            )
        if vehicle_type_lookup:
            merged["vehicle_type"] = merged.apply(
                lambda r: vehicle_type_lookup.get(r["join_key"], r["vehicle_type"] if r["vehicle_type"] else ""),
                axis=1,
            )
        if str_corporate_lookup:
            merged["str_corporate"] = merged.apply(
                lambda r: str_corporate_lookup.get(r["join_key"], r.get("str_corporate", "") or ""),
                axis=1,
            )

        # ── Step 5: Calculate extra_gps_km ───────────────────────────────────
        merged["extra_gps_km"] = (merged["gps_km"] - merged["duty_km"]).round(2)

        # ── Step 6: Classify risk ────────────────────────────────────────────
        merged["risk_status"] = merged["extra_gps_km"].apply(classify_risk)

        logger.info(f"[Pipeline] Merged calculations: {len(merged)} vehicles evaluated")
        risk_counts = merged["risk_status"].value_counts().to_dict()
        for status, count in sorted(risk_counts.items()):
            logger.info(f"[Pipeline] Risk '{status}': {count} vehicles")

        # ── Step 7: Upsert into result_distance ──────────────────────────────
        result_records = []
        for _, row in merged.iterrows():
            result_records.append({
                "duty_slip_no": str(row.get("duty_slip_no", "") or ""),
                "vehicle_no": row["vehicle_no"],
                "str_corporate": str(row.get("str_corporate", "") or ""),
                "service_type": str(row.get("service_type", "") or ""),
                "car_bus": str(row.get("car_bus", "") or ""),
                "city": str(row.get("city", "") or ""),
                "source": str(row.get("source", "") or ""),
                "variant": str(row.get("variant", "") or ""),
                "vehicle_type": str(row.get("vehicle_type", "") or ""),
                "gps_vendor": row.get("gps_vendor", ""),
                "duty_km": float(row.get("duty_km", 0.0)),
                "gps_km": float(row["gps_km"]),
                "extra_gps_km": float(row["extra_gps_km"]),
                "risk_status": row["risk_status"],
                "report_date": report_date,
            })

        db.delete_results_for_date(report_date)
        db.upsert_result_batch(result_records)

        # ── Step 8: Export (date)_extra_km.xlsx (NO Result.xlsx) ─────────────
        result_df = db.get_results(report_date)

        output_dir = os.path.join(_PROJECT_ROOT, "Data", "Result")
        os.makedirs(output_dir, exist_ok=True)

        final_excel_path = os.path.join(output_dir, f"{report_date}_extra_km.xlsx")

        # Ensure clean headers in output Excel
        export_df = result_df.rename(columns={
            "str_corporate": "STR/Corporate",
            "service_type": "Service_Type",
            "car_bus": "Car/Bus",
            "city": "City",
            "source": "Source",
            "variant": "Variant",
            "vehicle_type": "Vehicle Type",
        })
        try:
            export_df.to_excel(final_excel_path, index=False, engine="openpyxl")
            logger.info(f"[Pipeline] [SUCCESS] Exported {len(export_df)} records -> {final_excel_path}")
        except PermissionError:
            alt_path = os.path.join(output_dir, f"{report_date}_extra_km_updated.xlsx")
            export_df.to_excel(alt_path, index=False, engine="openpyxl")
            logger.warning(
                f"[Pipeline] '{os.path.basename(final_excel_path)}' is currently open in Excel. "
                f"Saved to '{os.path.basename(alt_path)}' instead. Please close Excel to overwrite the main file."
            )

        # Ensure no Result.xlsx exists per requirement
        legacy_result_path = os.path.join(output_dir, "Result.xlsx")
        if os.path.exists(legacy_result_path):
            try:
                os.remove(legacy_result_path)
                logger.info(f"[Pipeline] Removed legacy alias -> {legacy_result_path}")
            except Exception as e:
                logger.warning(f"[Pipeline] Could not remove legacy Result.xlsx: {e}")

        # ── Step 8: Detect & Record Corporate Violations ────────────────────
        try:
            from services.violation_detector import ViolationDetector
            detector = ViolationDetector(db=db)
            detector.process_violations(report_date=report_date, result_df=result_df)
        except Exception as v_err:
            logger.error(f"[Pipeline] Violation detection failed: {v_err}", exc_info=True)

        # ── Step 8.5: Refresh Power BI Dashboards (Optional via PBI_REFRESH_ENABLED) ─
        _pbi_refresh = os.getenv("PBI_REFRESH_ENABLED", "false").strip().lower() in ("true", "1", "yes")
        if _pbi_refresh:
            try:
                from services.dashboard_service import refresh_enabled_dashboards
                logger.info(f"[Pipeline] PBI_REFRESH_ENABLED=true: Refreshing enabled Power BI dashboards before email dispatch...")
                refresh_enabled_dashboards()
            except Exception as pbi_err:
                logger.error(f"[Pipeline] Power BI refresh failed: {pbi_err}", exc_info=True)

        # ── Step 9: Email Automation Dispatch ─────────────────────────────
        # 1. State & Head Office Routes Dispatch (via EMAIL_ROUTES_ENABLED)
        _routes_enabled = os.getenv("EMAIL_ROUTES_ENABLED", "false").strip().lower() in ("true", "1", "yes")
        if _routes_enabled:
            try:
                from services.email_service import send_state_reports
                logger.info(f"[Pipeline] EMAIL_ROUTES_ENABLED=true: Dispatching email routes for {report_date}...")
                send_state_reports(report_date=report_date)
            except Exception as r_err:
                logger.error(f"[Pipeline] State routes dispatch failed: {r_err}", exc_info=True)

        # 2. Legacy Master Report Dispatch (via EMAIL_ENABLED, optional)
        _email_enabled = os.getenv("EMAIL_ENABLED", "false").strip().lower() in ("true", "1", "yes")
        if _email_enabled:
            try:
                from services.email_service import send_daily_reports
                logger.info(f"[Pipeline] EMAIL_ENABLED=true: Dispatching legacy daily reports for {report_date}...")
                send_daily_reports(report_date=report_date)
            except Exception as mail_err:
                logger.error(f"[Pipeline] Daily email dispatch failed: {mail_err}", exc_info=True)

        # Log table counts (includes gps_distance, ops_distance, result_distance, violation_log)
        counts = db.table_counts(report_date)
        logger.info(f"[Pipeline] Table counts in distance.db for {report_date}: {counts}")

        logger.info("=" * 60)
        logger.info(f"[Pipeline] Pipeline complete for {report_date}")
        logger.info("=" * 60)

        return result_df

    except Exception as e:
        logger.error(f"[Pipeline] Pipeline failed: {e}", exc_info=True)
        raise

    finally:
        if close_db:
            db.close()


# ─────────────────────────────────────────────────────────────────────────────
# Standalone Execution
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-7s | %(message)s",
        datefmt="%H:%M:%S",
        handlers=[logging.StreamHandler(sys.stdout)],
    )

    # Accept date as argument, default to yesterday
    if len(sys.argv) > 1:
        date_arg = sys.argv[1]
    else:
        date_arg = (datetime.now() - timedelta(days=1)).strftime("%d-%m-%Y")

    logger.info(f"Running pipeline standalone for date: {date_arg}")
    run_pipeline(date_arg)
