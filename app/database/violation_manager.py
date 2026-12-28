"""
Violation Manager — Database Layer
===================================
Manages the `violation_log` table inside the existing `distance.db` database.
Handles idempotent batch inserts, duplicate prevention on (vehicle_no, duty_slip_no, report_date),
and violation query helper methods.
"""

import logging
import os
import sqlite3
from typing import Optional, Union

import pandas as pd

logger = logging.getLogger("gps_automation.violation_db")

_DB_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DB_PATH = os.path.join(_DB_DIR, "distance.db")

_VIOLATION_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS violation_log (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    report_date      TEXT    NOT NULL,
    duty_slip_no     TEXT    NOT NULL DEFAULT '',
    vehicle_no       TEXT    NOT NULL,
    gps_vendor       TEXT    NOT NULL DEFAULT '',
    vehicle_category TEXT    NOT NULL DEFAULT 'Corporate',
    service_type     TEXT    NOT NULL DEFAULT '',
    car_bus          TEXT    NOT NULL DEFAULT '',
    city             TEXT    NOT NULL DEFAULT '',
    source           TEXT    NOT NULL DEFAULT '',
    variant          TEXT    NOT NULL DEFAULT '',
    vehicle_type     TEXT    NOT NULL DEFAULT '',
    duty_km          REAL    NOT NULL DEFAULT 0.0,
    gps_km           REAL    NOT NULL DEFAULT 0.0,
    variance_km      REAL    NOT NULL DEFAULT 0.0,
    risk_level       TEXT    NOT NULL DEFAULT 'Moderate',
    created_at       TEXT    DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(vehicle_no, duty_slip_no, report_date)
);

CREATE INDEX IF NOT EXISTS idx_violation_date ON violation_log(report_date);
CREATE INDEX IF NOT EXISTS idx_violation_risk ON violation_log(risk_level);
CREATE INDEX IF NOT EXISTS idx_violation_veh ON violation_log(vehicle_no);

CREATE TABLE IF NOT EXISTS vehicle_violation_summary (
    vehicle_no           TEXT    PRIMARY KEY,
    gps_vendor           TEXT    NOT NULL DEFAULT '',
    service_type         TEXT    NOT NULL DEFAULT '',
    current_streak       INTEGER NOT NULL DEFAULT 0,
    last_3_days_variance TEXT    NOT NULL DEFAULT '',
    last_violation_date  TEXT    NOT NULL DEFAULT '',
    risk_status          TEXT    NOT NULL DEFAULT 'NORMAL',
    max_streak           INTEGER NOT NULL DEFAULT 0,
    count_critical       INTEGER NOT NULL DEFAULT 0,
    count_concerning     INTEGER NOT NULL DEFAULT 0,
    last_processed_date  TEXT    NOT NULL DEFAULT '',
    updated_at           TEXT    DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_summary_risk ON vehicle_violation_summary(risk_status);
"""


class ViolationManager:
    """
    Manages database operations for the `violation_log` table in `distance.db`.
    """

    def __init__(self, db_path_or_conn: Optional[Union[str, sqlite3.Connection]] = None):
        if isinstance(db_path_or_conn, sqlite3.Connection):
            self.conn = db_path_or_conn
            self._owns_conn = False
            self.db_path = ":memory:"
        else:
            self.db_path = db_path_or_conn or DEFAULT_DB_PATH
            os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
            self.conn = sqlite3.connect(self.db_path)
            self.conn.execute("PRAGMA journal_mode=WAL")
            self.conn.execute("PRAGMA foreign_keys=ON")
            self.conn.row_factory = sqlite3.Row
            self._owns_conn = True

        self._init_schema()

    def _init_schema(self) -> None:
        """Create violation_log table and indexes if not existing, and migrate columns."""
        self.conn.executescript(_VIOLATION_SCHEMA_SQL)
        self.conn.commit()
        self._migrate_schema()

    def _migrate_schema(self) -> None:
        """Ensure service_type and car_bus columns exist in existing tables and purge legacy NORMAL summary rows."""
        for table in ("violation_log", "vehicle_violation_summary"):
            try:
                cursor = self.conn.execute(f"PRAGMA table_info({table})")
                cols = [row["name"] for row in cursor.fetchall()]
                if "service_type" not in cols:
                    self.conn.execute(f"ALTER TABLE {table} ADD COLUMN service_type TEXT DEFAULT ''")
                    self.conn.commit()
                    logger.info(f"[Violation DB] Migrated schema: added service_type to {table}")
            except Exception as e:
                logger.warning(f"[Violation DB] Migration check failed for {table} (service_type): {e}")

        # car_bus, city, source, variant, vehicle_type in violation_log
        for new_col in ("car_bus", "city", "source", "variant", "vehicle_type"):
            try:
                cursor = self.conn.execute("PRAGMA table_info(violation_log)")
                cols = [row["name"] for row in cursor.fetchall()]
                if new_col not in cols:
                    self.conn.execute(f"ALTER TABLE violation_log ADD COLUMN {new_col} TEXT DEFAULT ''")
                    self.conn.commit()
                    logger.info(f"[Violation DB] Migrated schema: added {new_col} to violation_log")
            except Exception as e:
                logger.warning(f"[Violation DB] Migration check failed for violation_log ({new_col}): {e}")

        # Automatically purge any legacy NORMAL / streak 0 records from vehicle_violation_summary
        try:
            self.conn.execute("DELETE FROM vehicle_violation_summary WHERE UPPER(risk_status) = 'NORMAL' OR current_streak = 0")
            self.conn.commit()
        except Exception as e:
            logger.warning(f"[Violation DB] Failed to cleanup NORMAL summary rows: {e}")

    def insert_violations_batch(self, records: list[dict]) -> tuple[int, int]:
        """
        Batch insert violation records with deduplication on (vehicle_no, duty_slip_no, report_date).

        Args:
            records: List of dicts with keys:
                - report_date: str
                - duty_slip_no: str (optional)
                - vehicle_no: str
                - gps_vendor: str (optional)
                - vehicle_category: str (must be 'Corporate')
                - service_type: str (optional)
                - car_bus: str (optional)
                - city: str (optional)
                - source: str (optional)
                - variant: str (optional)
                - vehicle_type: str (optional)
                - duty_km: float
                - gps_km: float
                - variance_km: float
                - risk_level: str ('Moderate' or 'High')

        Returns:
            tuple (inserted_count, skipped_duplicates_count)
        """
        if not records:
            return 0, 0

        # Retrieve existing entries for the given report dates to accurately track duplicates
        dates = list({r["report_date"].strip() for r in records if "report_date" in r})
        placeholders = ",".join("?" for _ in dates)
        existing_keys = set()

        if dates:
            query = f"SELECT vehicle_no, duty_slip_no, report_date FROM violation_log WHERE report_date IN ({placeholders})"
            cursor = self.conn.execute(query, dates)
            for row in cursor.fetchall():
                key = (
                    str(row["vehicle_no"]).strip().replace(" ", "").upper(),
                    str(row["duty_slip_no"] or "").strip(),
                    str(row["report_date"]).strip(),
                )
                existing_keys.add(key)

        new_rows = []
        skipped_count = 0

        for r in records:
            v_no = str(r["vehicle_no"]).strip()
            duty_slip = str(r.get("duty_slip_no", "") or "").strip()
            rep_date = str(r["report_date"]).strip()

            norm_key = (
                v_no.replace(" ", "").upper(),
                duty_slip,
                rep_date,
            )

            if norm_key in existing_keys:
                skipped_count += 1
                continue

            existing_keys.add(norm_key)
            new_rows.append((
                rep_date,
                duty_slip,
                v_no,
                str(r.get("gps_vendor", "") or "").strip(),
                str(r.get("vehicle_category", "Corporate")).strip(),
                str(r.get("service_type", "") or "").strip(),
                str(r.get("car_bus", "") or "").strip(),
                str(r.get("city", "") or "").strip(),
                str(r.get("source", "") or "").strip(),
                str(r.get("variant", "") or "").strip(),
                str(r.get("vehicle_type", "") or "").strip(),
                float(r.get("duty_km", 0.0)),
                float(r.get("gps_km", 0.0)),
                float(r.get("variance_km", 0.0)),
                str(r.get("risk_level", "Moderate")).strip(),
            ))

        if new_rows:
            self.conn.executemany(
                """
                INSERT INTO violation_log
                    (report_date, duty_slip_no, vehicle_no, gps_vendor,
                     vehicle_category, service_type, car_bus, city, source, variant, vehicle_type,
                     duty_km, gps_km, variance_km, risk_level)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(vehicle_no, duty_slip_no, report_date) DO NOTHING
                """,
                new_rows,
            )
            self.conn.commit()

        inserted_count = len(new_rows)
        return inserted_count, skipped_count

    def get_violations(self, report_date: str) -> pd.DataFrame:
        """
        Query all violations for a given report date.
        """
        query = """
        SELECT report_date, duty_slip_no, vehicle_no, gps_vendor,
               vehicle_category, service_type, car_bus, city, source, variant, vehicle_type,
               duty_km, gps_km, variance_km, risk_level, created_at
        FROM violation_log
        WHERE report_date = ?
        ORDER BY variance_km DESC
        """
        return pd.read_sql_query(query, self.conn, params=(report_date.strip(),))

    def get_all_violations(self) -> pd.DataFrame:
        """
        Query all recorded violations across all dates.
        """
        query = """
        SELECT report_date, duty_slip_no, vehicle_no, gps_vendor,
               vehicle_category, service_type, car_bus, city, source, variant, vehicle_type,
               duty_km, gps_km, variance_km, risk_level, created_at
        FROM violation_log
        ORDER BY report_date DESC, variance_km DESC
        """
        return pd.read_sql_query(query, self.conn)

    def delete_violations_for_date(self, report_date: str) -> int:
        """
        Delete violations for a given date (useful for pipeline restarts).
        """
        cursor = self.conn.execute(
            "DELETE FROM violation_log WHERE report_date = ?",
            (report_date.strip(),),
        )
        self.conn.commit()
        deleted = cursor.rowcount
        if deleted:
            logger.info(f"[Violation DB] Deleted {deleted} records for {report_date}.")
        return deleted

    def get_summary_map(self) -> dict[str, dict]:
        """
        Query all existing vehicle violation summary profiles and return as a dict
        keyed by normalized vehicle_no.
        """
        cursor = self.conn.execute("SELECT * FROM vehicle_violation_summary")
        rows = cursor.fetchall()
        result = {}
        for r in rows:
            v_no = str(r["vehicle_no"]).strip()
            norm = v_no.replace(" ", "").upper()
            result[norm] = {
                "vehicle_no": v_no,
                "gps_vendor": str(r["gps_vendor"] or "").strip(),
                "service_type": str(r["service_type"] or "").strip(),
                "current_streak": int(r["current_streak"] or 0),
                "last_3_days_variance": str(r["last_3_days_variance"] or "").strip(),
                "last_violation_date": str(r["last_violation_date"] or "").strip(),
                "risk_status": str(r["risk_status"] or "NORMAL").strip(),
                "max_streak": int(r["max_streak"] or 0),
                "count_critical": int(r["count_critical"] or 0),
                "count_concerning": int(r["count_concerning"] or 0),
                "last_processed_date": str(r["last_processed_date"] or "").strip(),
            }
        return result

    def upsert_summary_batch(self, summary_records: list[dict]) -> int:
        """
        Upsert a list of vehicle_violation_summary profiles.
        """
        if not summary_records:
            return 0

        rows = []
        for s in summary_records:
            status = str(s.get("risk_status", "NORMAL")).strip()
            if status.upper() == "NORMAL" or int(s.get("current_streak", 0)) <= 0:
                continue

            rows.append((
                str(s["vehicle_no"]).strip(),
                str(s.get("gps_vendor", "") or "").strip(),
                str(s.get("service_type", "") or "").strip(),
                int(s.get("current_streak", 0)),
                str(s.get("last_3_days_variance", "") or "").strip(),
                str(s.get("last_violation_date", "") or "").strip(),
                status,
                int(s.get("max_streak", 0)),
                int(s.get("count_critical", 0)),
                int(s.get("count_concerning", 0)),
                str(s.get("last_processed_date", "") or "").strip(),
            ))

        if not rows:
            return 0

        self.conn.executemany(
            """
            INSERT INTO vehicle_violation_summary
                (vehicle_no, gps_vendor, service_type, current_streak, last_3_days_variance,
                 last_violation_date, risk_status, max_streak, count_critical,
                 count_concerning, last_processed_date, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(vehicle_no) DO UPDATE SET
                gps_vendor = excluded.gps_vendor,
                service_type = excluded.service_type,
                current_streak = excluded.current_streak,
                last_3_days_variance = excluded.last_3_days_variance,
                last_violation_date = excluded.last_violation_date,
                risk_status = excluded.risk_status,
                max_streak = excluded.max_streak,
                count_critical = excluded.count_critical,
                count_concerning = excluded.count_concerning,
                last_processed_date = excluded.last_processed_date,
                updated_at = CURRENT_TIMESTAMP
            """,
            rows,
        )
        self.conn.commit()
        return len(rows)

    def delete_vehicle_summary(self, vehicle_no: str) -> None:
        """Remove a vehicle from vehicle_violation_summary if its status is clean/NORMAL."""
        self.conn.execute("DELETE FROM vehicle_violation_summary WHERE vehicle_no = ?", (vehicle_no.strip(),))
        self.conn.commit()

    def get_all_summaries(self) -> pd.DataFrame:
        """
        Query all vehicle violation summaries formatted for reporting (excluding NORMAL).
        """
        query = """
        SELECT vehicle_no, gps_vendor, service_type, current_streak, last_3_days_variance,
               last_violation_date, risk_status, max_streak, count_critical,
               count_concerning, last_processed_date, updated_at
        FROM vehicle_violation_summary
        WHERE UPPER(risk_status) != 'NORMAL'
        ORDER BY 
            CASE risk_status 
                WHEN 'CRITICAL' THEN 1 
                WHEN 'CONCERNING' THEN 2 
                WHEN 'WATCHLIST' THEN 3 
                ELSE 4 
            END,
            current_streak DESC,
            max_streak DESC,
            vehicle_no ASC
        """
        return pd.read_sql_query(query, self.conn)

    def close(self) -> None:
        """Close DB connection if owned."""
        if self._owns_conn and self.conn:
            self.conn.close()
            self.conn = None
