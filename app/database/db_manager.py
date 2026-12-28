"""
DistanceDB — SQLite Database Manager
=====================================
Single database file (distance.db) with 3 tables:
  - gps_distance   : GPS km from all vendors (Mapmyindia, Sensel, Transight)
  - ops_distance   : OPS duty slip km
  - result_distance : Joined result with extra_gps_km and risk_status

Provides idempotent upsert methods, batch operations, and Pandas integration.
"""

import logging
import os
import sqlite3
from typing import Optional

import pandas as pd

logger = logging.getLogger("gps_automation.db")

import sys

# Default database path: app/database/distance.db
if getattr(sys, "frozen", False):
    _PROJECT_ROOT = os.path.dirname(sys.executable)
    _DB_DIR = os.path.join(_PROJECT_ROOT, "app", "database")
    os.makedirs(_DB_DIR, exist_ok=True)
    DEFAULT_DB_PATH = os.path.join(_DB_DIR, "distance.db")
else:
    _DB_DIR = os.path.dirname(os.path.abspath(__file__))
    DEFAULT_DB_PATH = os.path.join(_DB_DIR, "distance.db")


# ─────────────────────────────────────────────────────────────────────────────
# Schema DDL
# ─────────────────────────────────────────────────────────────────────────────

_SCHEMA_SQL = """
-- GPS extraction data from all vendors
CREATE TABLE IF NOT EXISTS gps_distance (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    vehicle_no    TEXT    NOT NULL,
    gps_vendor    TEXT    NOT NULL,
    gps_km        REAL    NOT NULL DEFAULT 0.0,
    report_date   TEXT    NOT NULL,
    no_duty_flag  INTEGER NOT NULL DEFAULT 0,
    str_corporate TEXT    DEFAULT '',
    UNIQUE(vehicle_no, gps_vendor, report_date)
);

-- OPS duty slip data
CREATE TABLE IF NOT EXISTS ops_distance (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    duty_slip_no  TEXT    UNIQUE,
    vehicle_no    TEXT    NOT NULL,
    duty_km       REAL    NOT NULL DEFAULT 0.0,
    duty_date     TEXT    NOT NULL,
    service_type  TEXT    DEFAULT '',
    car_bus       TEXT    DEFAULT '',
    city          TEXT    DEFAULT '',
    source        TEXT    DEFAULT '',
    variant       TEXT    DEFAULT '',
    vehicle_type  TEXT    DEFAULT ''
);

-- Joined result: GPS km vs Duty km
CREATE TABLE IF NOT EXISTS result_distance (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    duty_slip_no  TEXT,
    vehicle_no    TEXT    NOT NULL,
    str_corporate TEXT    DEFAULT '',
    service_type  TEXT    DEFAULT '',
    car_bus       TEXT    DEFAULT '',
    city          TEXT    DEFAULT '',
    source        TEXT    DEFAULT '',
    variant       TEXT    DEFAULT '',
    vehicle_type  TEXT    DEFAULT '',
    gps_vendor    TEXT,
    duty_km       REAL    NOT NULL DEFAULT 0.0,
    gps_km        REAL    NOT NULL DEFAULT 0.0,
    extra_gps_km  REAL    NOT NULL DEFAULT 0.0,
    risk_status   TEXT    NOT NULL DEFAULT 'Normal',
    report_date   TEXT    NOT NULL,
    UNIQUE(vehicle_no, report_date)
);

-- Indexes for fast lookups
CREATE INDEX IF NOT EXISTS idx_gps_date ON gps_distance(report_date);
CREATE INDEX IF NOT EXISTS idx_gps_vendor_date ON gps_distance(gps_vendor, report_date);
CREATE INDEX IF NOT EXISTS idx_ops_date ON ops_distance(duty_date);
CREATE INDEX IF NOT EXISTS idx_result_date ON result_distance(report_date);
"""


class DistanceDB:
    """
    SQLite database manager for the GPS distance pipeline.

    Usage:
        db = DistanceDB()                    # uses default path
        db = DistanceDB("/path/to/dist.db")  # custom path
        db.upsert_gps_batch([...])
        df = db.get_gps_data("06-09-2026")
        db.close()

    Context manager:
        with DistanceDB() as db:
            db.upsert_gps_batch([...])
    """

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or DEFAULT_DB_PATH
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)

        self.conn = sqlite3.connect(self.db_path)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.row_factory = sqlite3.Row

        self._init_schema()
        logger.info(f"[DB] Connected to: {self.db_path}")

    def _init_schema(self):
        """Create tables if they don't exist, and migrate columns if missing."""
        self.conn.executescript(_SCHEMA_SQL)
        self.conn.commit()
        self._migrate_schema()

    def _migrate_schema(self):
        """Ensure required columns exist in existing tables."""
        # 1. str_corporate in gps_distance & result_distance
        for table in ("gps_distance", "result_distance"):
            try:
                cursor = self.conn.execute(f"PRAGMA table_info({table})")
                cols = [row["name"] for row in cursor.fetchall()]
                if "str_corporate" not in cols:
                    self.conn.execute(f"ALTER TABLE {table} ADD COLUMN str_corporate TEXT DEFAULT ''")
                    self.conn.commit()
                    logger.info(f"[DB] Migrated schema: added str_corporate to {table}")
            except Exception as e:
                logger.warning(f"[DB] Migration check failed for {table} (str_corporate): {e}")

        # 2. service_type in ops_distance & result_distance
        for table in ("ops_distance", "result_distance"):
            try:
                cursor = self.conn.execute(f"PRAGMA table_info({table})")
                cols = [row["name"] for row in cursor.fetchall()]
                if "service_type" not in cols:
                    self.conn.execute(f"ALTER TABLE {table} ADD COLUMN service_type TEXT DEFAULT ''")
                    self.conn.commit()
                    logger.info(f"[DB] Migrated schema: added service_type to {table}")
            except Exception as e:
                logger.warning(f"[DB] Migration check failed for {table} (service_type): {e}")

        # 3. car_bus in ops_distance & result_distance
        for table in ("ops_distance", "result_distance"):
            try:
                cursor = self.conn.execute(f"PRAGMA table_info({table})")
                cols = [row["name"] for row in cursor.fetchall()]
                if "car_bus" not in cols:
                    self.conn.execute(f"ALTER TABLE {table} ADD COLUMN car_bus TEXT DEFAULT ''")
                    self.conn.commit()
                    logger.info(f"[DB] Migrated schema: added car_bus to {table}")
            except Exception as e:
                logger.warning(f"[DB] Migration check failed for {table} (car_bus): {e}")

        # 4. city, source, variant, vehicle_type in ops_distance & result_distance
        for new_col in ("city", "source", "variant", "vehicle_type"):
            for table in ("ops_distance", "result_distance"):
                try:
                    cursor = self.conn.execute(f"PRAGMA table_info({table})")
                    cols = [row["name"] for row in cursor.fetchall()]
                    if new_col not in cols:
                        self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {new_col} TEXT DEFAULT ''")
                        self.conn.commit()
                        logger.info(f"[DB] Migrated schema: added {new_col} to {table}")
                except Exception as e:
                    logger.warning(f"[DB] Migration check failed for {table} ({new_col}): {e}")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

    def close(self):
        """Close the database connection."""
        if self.conn:
            self.conn.close()
            self.conn = None
            logger.info("[DB] Connection closed.")

    # ─────────────────────────────────────────────────────────────────────────
    # GPS Distance
    # ─────────────────────────────────────────────────────────────────────────

    def upsert_gps_distance(
        self,
        vehicle_no: str,
        gps_vendor: str,
        gps_km: float,
        report_date: str,
        no_duty_flag: int = 0,
        str_corporate: str = "",
    ) -> None:
        """Insert or replace a single GPS distance record."""
        self.conn.execute(
            """
            INSERT INTO gps_distance (vehicle_no, gps_vendor, gps_km, report_date, no_duty_flag, str_corporate)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(vehicle_no, gps_vendor, report_date)
            DO UPDATE SET gps_km = excluded.gps_km,
                          no_duty_flag = excluded.no_duty_flag,
                          str_corporate = excluded.str_corporate
            """,
            (vehicle_no.strip(), gps_vendor.strip(), gps_km, report_date.strip(), no_duty_flag, str_corporate.strip()),
        )
        self.conn.commit()

    def upsert_gps_batch(self, records: list[dict]) -> int:
        """
        Bulk upsert GPS distance records.

        Each dict must have keys: vehicle_no, gps_vendor, gps_km, report_date
        Optional keys: no_duty_flag (default 0), str_corporate (default "")

        Returns number of records processed.
        """
        if not records:
            return 0

        data = [
            (
                r["vehicle_no"].strip(),
                r["gps_vendor"].strip(),
                float(r["gps_km"]),
                r["report_date"].strip(),
                int(r.get("no_duty_flag", 0)),
                str(r.get("str_corporate", "") or "").strip(),
            )
            for r in records
        ]

        self.conn.executemany(
            """
            INSERT INTO gps_distance (vehicle_no, gps_vendor, gps_km, report_date, no_duty_flag, str_corporate)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(vehicle_no, gps_vendor, report_date)
            DO UPDATE SET gps_km = excluded.gps_km,
                          no_duty_flag = excluded.no_duty_flag,
                          str_corporate = excluded.str_corporate
            """,
            data,
        )
        self.conn.commit()
        logger.info(f"[DB] Upserted {len(data)} GPS records.")
        return len(data)

    def delete_gps_for_vendor_date(self, gps_vendor: str, report_date: str) -> int:
        """Delete all GPS records for a specific vendor and date (for re-run/restart)."""
        cursor = self.conn.execute(
            "DELETE FROM gps_distance WHERE gps_vendor = ? AND report_date = ?",
            (gps_vendor.strip(), report_date.strip()),
        )
        self.conn.commit()
        deleted = cursor.rowcount
        if deleted:
            logger.info(f"[DB] Deleted {deleted} GPS records for {gps_vendor} on {report_date}.")
        return deleted

    def get_gps_data(self, report_date: str) -> pd.DataFrame:
        """Read all GPS records for a given date into a DataFrame."""
        return pd.read_sql_query(
            "SELECT vehicle_no, gps_vendor, gps_km, report_date, no_duty_flag, str_corporate FROM gps_distance WHERE report_date = ?",
            self.conn,
            params=(report_date.strip(),),
        )

    # ─────────────────────────────────────────────────────────────────────────
    # OPS Distance
    # ─────────────────────────────────────────────────────────────────────────

    def upsert_ops_distance(
        self,
        duty_slip_no: str,
        vehicle_no: str,
        duty_km: float,
        duty_date: str,
        service_type: str = "",
        car_bus: str = "",
        city: str = "",
        source: str = "",
        variant: str = "",
        vehicle_type: str = "",
    ) -> None:
        """Insert or replace a single OPS distance record."""
        self.conn.execute(
            """
            INSERT INTO ops_distance (duty_slip_no, vehicle_no, duty_km, duty_date, service_type, car_bus, city, source, variant, vehicle_type)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(duty_slip_no)
            DO UPDATE SET vehicle_no = excluded.vehicle_no,
                          duty_km = excluded.duty_km,
                          duty_date = excluded.duty_date,
                          service_type = excluded.service_type,
                          car_bus = excluded.car_bus,
                          city = excluded.city,
                          source = excluded.source,
                          variant = excluded.variant,
                          vehicle_type = excluded.vehicle_type
            """,
            (duty_slip_no.strip(), vehicle_no.strip(), duty_km, duty_date.strip(), service_type.strip(), car_bus.strip(),
             city.strip(), source.strip(), variant.strip(), vehicle_type.strip()),
        )
        self.conn.commit()

    def upsert_ops_batch(self, records: list[dict]) -> int:
        """
        Bulk upsert OPS distance records.

        Each dict must have keys: duty_slip_no, vehicle_no, duty_km, duty_date
        Optional: service_type, car_bus, city, source, variant, vehicle_type

        Returns number of records processed.
        """
        if not records:
            return 0

        data = [
            (
                str(r["duty_slip_no"]).strip(),
                r["vehicle_no"].strip(),
                float(r["duty_km"]),
                r["duty_date"].strip(),
                str(r.get("service_type", "") or "").strip(),
                str(r.get("car_bus", "") or "").strip(),
                str(r.get("city", "") or "").strip(),
                str(r.get("source", "") or "").strip(),
                str(r.get("variant", "") or "").strip(),
                str(r.get("vehicle_type", "") or "").strip(),
            )
            for r in records
        ]

        self.conn.executemany(
            """
            INSERT INTO ops_distance (duty_slip_no, vehicle_no, duty_km, duty_date, service_type, car_bus, city, source, variant, vehicle_type)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(duty_slip_no)
            DO UPDATE SET vehicle_no = excluded.vehicle_no,
                          duty_km = excluded.duty_km,
                          duty_date = excluded.duty_date,
                          service_type = excluded.service_type,
                          car_bus = excluded.car_bus,
                          city = excluded.city,
                          source = excluded.source,
                          variant = excluded.variant,
                          vehicle_type = excluded.vehicle_type
            """,
            data,
        )
        self.conn.commit()
        logger.info(f"[DB] Upserted {len(data)} OPS records.")
        return len(data)

    def delete_ops_for_date(self, duty_date: str) -> int:
        """Delete all OPS records for a specific date (for re-run/restart)."""
        cursor = self.conn.execute(
            "DELETE FROM ops_distance WHERE duty_date = ?",
            (duty_date.strip(),),
        )
        self.conn.commit()
        deleted = cursor.rowcount
        if deleted:
            logger.info(f"[DB] Deleted {deleted} OPS records for {duty_date}.")
        return deleted

    def get_ops_data(self, duty_date: str) -> pd.DataFrame:
        """Read all OPS records for a given date into a DataFrame."""
        return pd.read_sql_query(
            "SELECT duty_slip_no, vehicle_no, duty_km, duty_date, service_type, car_bus, city, source, variant, vehicle_type FROM ops_distance WHERE duty_date = ?",
            self.conn,
            params=(duty_date.strip(),),
        )

    # ─────────────────────────────────────────────────────────────────────────
    # Result Distance
    # ─────────────────────────────────────────────────────────────────────────

    def upsert_result_batch(self, records: list[dict]) -> int:
        """
        Bulk upsert result_distance records.

        Each dict must have: vehicle_no, report_date
        Optional: duty_slip_no, str_corporate, service_type, car_bus, city, source, variant, vehicle_type, gps_vendor, duty_km, gps_km, extra_gps_km, risk_status
        """
        if not records:
            return 0

        data = [
            (
                str(r.get("duty_slip_no", "")).strip() or None,
                r["vehicle_no"].strip(),
                str(r.get("str_corporate", "") or "").strip(),
                str(r.get("service_type", "") or "").strip(),
                str(r.get("car_bus", "") or "").strip(),
                str(r.get("city", "") or "").strip(),
                str(r.get("source", "") or "").strip(),
                str(r.get("variant", "") or "").strip(),
                str(r.get("vehicle_type", "") or "").strip(),
                str(r.get("gps_vendor", "")).strip() or None,
                float(r.get("duty_km", 0.0)),
                float(r.get("gps_km", 0.0)),
                float(r.get("extra_gps_km", 0.0)),
                str(r.get("risk_status", "Normal")).strip(),
                r["report_date"].strip(),
            )
            for r in records
        ]

        self.conn.executemany(
            """
            INSERT INTO result_distance
                (duty_slip_no, vehicle_no, str_corporate, service_type, car_bus, city, source, variant, vehicle_type, gps_vendor, duty_km, gps_km, extra_gps_km, risk_status, report_date)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(vehicle_no, report_date)
            DO UPDATE SET
                duty_slip_no  = excluded.duty_slip_no,
                str_corporate = excluded.str_corporate,
                service_type  = excluded.service_type,
                car_bus       = excluded.car_bus,
                city          = excluded.city,
                source        = excluded.source,
                variant       = excluded.variant,
                vehicle_type  = excluded.vehicle_type,
                gps_vendor    = excluded.gps_vendor,
                duty_km       = excluded.duty_km,
                gps_km        = excluded.gps_km,
                extra_gps_km  = excluded.extra_gps_km,
                risk_status   = excluded.risk_status
            """,
            data,
        )
        self.conn.commit()
        logger.info(f"[DB] Upserted {len(data)} result records.")
        return len(data)

    def delete_results_for_date(self, report_date: str) -> int:
        """Delete all result records for a given report_date."""
        cursor = self.conn.execute(
            "DELETE FROM result_distance WHERE report_date = ?",
            (report_date.strip(),),
        )
        self.conn.commit()
        deleted = cursor.rowcount
        if deleted:
            logger.info(f"[DB] Deleted {deleted} result records for {report_date}.")
        return deleted

    def get_results(self, report_date: str) -> pd.DataFrame:
        """Read all result records for a given date into a DataFrame."""
        return pd.read_sql_query(
            """
            SELECT duty_slip_no, vehicle_no, str_corporate, service_type, car_bus, city, source, variant, vehicle_type, gps_vendor, duty_km, gps_km,
                   extra_gps_km, risk_status, report_date
            FROM result_distance
            WHERE report_date = ?
            ORDER BY extra_gps_km DESC
            """,
            self.conn,
            params=(report_date.strip(),),
        )

    # ─────────────────────────────────────────────────────────────────────────
    # Utility
    # ─────────────────────────────────────────────────────────────────────────

    def table_counts(self, report_date: Optional[str] = None) -> dict[str, int]:
        """Return row counts for each table, optionally filtered by date."""
        counts = {}
        if report_date:
            for table, col in [
                ("gps_distance", "report_date"),
                ("ops_distance", "duty_date"),
                ("result_distance", "report_date"),
                ("violation_log", "report_date"),
            ]:
                try:
                    row = self.conn.execute(
                        f"SELECT COUNT(*) FROM {table} WHERE {col} = ?",
                        (report_date.strip(),),
                    ).fetchone()
                    counts[table] = row[0] if row else 0
                except sqlite3.OperationalError:
                    counts[table] = 0
            try:
                row = self.conn.execute("SELECT COUNT(*) FROM vehicle_violation_summary").fetchone()
                counts["vehicle_violation_summary"] = row[0] if row else 0
            except sqlite3.OperationalError:
                counts["vehicle_violation_summary"] = 0
        else:
            for table in ("gps_distance", "ops_distance", "result_distance", "violation_log", "vehicle_violation_summary"):
                try:
                    row = self.conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()
                    counts[table] = row[0] if row else 0
                except sqlite3.OperationalError:
                    counts[table] = 0
        return counts

    def get_vendor_record_counts(self, report_date: str) -> dict[str, int]:
        """Return a mapping of {gps_vendor: record_count} in gps_distance for a given date."""
        try:
            cursor = self.conn.execute(
                "SELECT gps_vendor, COUNT(*) as cnt FROM gps_distance WHERE report_date = ? GROUP BY gps_vendor",
                (report_date.strip(),),
            )
            return {row["gps_vendor"]: row["cnt"] for row in cursor.fetchall()}
        except sqlite3.OperationalError:
            return {}

    def get_ops_record_count(self, duty_date: str) -> int:
        """Return the total number of OPS duty slip records for a given date."""
        try:
            row = self.conn.execute(
                "SELECT COUNT(*) as cnt FROM ops_distance WHERE duty_date = ?",
                (duty_date.strip(),),
            ).fetchone()
            return row["cnt"] if row else 0
        except sqlite3.OperationalError:
            return 0
