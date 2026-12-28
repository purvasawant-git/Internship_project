import os
import sys
import sqlite3

# Absolute path discovery
_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
_DB_PATH = os.path.join(_BASE_DIR, "app", "database", "distance.db")

target_date = sys.argv[1] if len(sys.argv) > 1 else "28-10-2026"

print(f"Connecting to database: {_DB_PATH}")
if not os.path.exists(_DB_PATH):
    print(f"ERROR: Database file not found at {_DB_PATH}")
    sys.exit(1)

conn = sqlite3.connect(_DB_PATH)

queries = [
    ("gps_distance", "DELETE FROM gps_distance WHERE report_date = ?"),
    ("ops_distance", "DELETE FROM ops_distance WHERE duty_date = ?"),
    ("result_distance", "DELETE FROM result_distance WHERE report_date = ?"),
    ("violation_log", "DELETE FROM violation_log WHERE report_date = ?"),
]

print(f"Deleting entries for date: {target_date}...")
for table, q in queries:
    cursor = conn.execute(q, (target_date,))
    print(f"  - Deleted {cursor.rowcount} records from {table}")

conn.commit()
conn.close()
print(f"Done! All records for {target_date} removed successfully.")

