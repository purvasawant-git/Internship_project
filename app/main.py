"""
GPS Vendor Login Automation Pipeline
=====================================
Reads vehicle data from per-vendor Excel files and performs parallel
logins across 4 GPS tracking portals using isolated Playwright browser
contexts.

Architecture:
    Browser (single Chromium instance)
     ├── Context 1 → Mapmyindia
     ├── Context 2 → Aditi Tracking
     ├── Context 3 → Sensel Technology
     └── Context 4 → Transight Compass Pro

Usage:
    python main.py
    python main.py --headless
    python main.py --headless --non-interactive
    python main.py --date 20-09-2026
"""

import argparse
import asyncio
import logging
import os
import sys
from datetime import datetime, timedelta
from typing import Optional

from dotenv import load_dotenv
load_dotenv()

# ── Feature Flags ─────────────────────────────────────────────────────────────
# Read once at startup so it's consistent for the whole run.
_ADITI_ENABLED = os.getenv("ADITI_ENABLED", "true").strip().lower() != "false"
_TATA_ENABLED = os.getenv("TATA", os.getenv("TATA_ENABLED", "true")).strip().lower() not in ("false", "0", "no")
_OPS_ENABLED = os.getenv("OPS", os.getenv("OPS_ENABLED", "true")).strip().lower() not in ("false", "0", "no")

# Ensure project root (where config.py lives) and app/ dir are in sys.path
if getattr(sys, "frozen", False):
    _PROJECT_ROOT = os.path.dirname(sys.executable)
    _APP_DIR = os.path.join(_PROJECT_ROOT, "app") if os.path.exists(os.path.join(_PROJECT_ROOT, "app")) else _PROJECT_ROOT
else:
    _APP_DIR = os.path.dirname(os.path.abspath(__file__))
    _PROJECT_ROOT = os.path.dirname(_APP_DIR)

for _p in (_PROJECT_ROOT, _APP_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# Playwright browser discovery: check if portable ms-playwright or browsers folder exists next to exe
for _b_folder in ("ms-playwright", "browsers"):
    _local_browser = os.path.join(_PROJECT_ROOT, _b_folder)
    if os.path.exists(_local_browser):
        os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", _local_browser)
        break

import pandas as pd
from playwright.async_api import async_playwright, Browser, BrowserContext, Page

from config import (
    ALL_VENDORS,
    VendorConfig,
    COL_VEHICLE_NO,
    COL_GPS_VENDOR,
)
from automation import (
    run_transight_automation,
    run_aditi_automation,
    run_mapmyindia_automation,
    run_sensel_automation,
    run_force_automation,
    run_tata_automation,
    run_eicher_automation,
    run_ops_automation,
    run_excel_export_automation,
)

# ─────────────────────────────────────────────────────────────────────────────
# Logging Setup — Dual Output: Console + logs/variance_YYYY-MM-DD.log
# ─────────────────────────────────────────────────────────────────────────────

_LOGS_DIR = os.path.join(_PROJECT_ROOT, "logs")
os.makedirs(_LOGS_DIR, exist_ok=True)
_DAILY_LOG_FILE = os.path.join(
    _LOGS_DIR, f"variance_{datetime.now().strftime('%Y-%m-%d')}.log"
)

# Root logger handlers
_root_logger = logging.getLogger()
_root_logger.setLevel(logging.INFO)
_root_logger.handlers.clear()

_console_handler = logging.StreamHandler(sys.stdout)
_console_handler.setFormatter(
    logging.Formatter(
        fmt="%(asctime)s | %(levelname)-7s | %(message)s",
        datefmt="%H:%M:%S",
    )
)
_root_logger.addHandler(_console_handler)

_file_handler = logging.FileHandler(_DAILY_LOG_FILE, encoding="utf-8")
_file_handler.setFormatter(
    logging.Formatter(
        fmt="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
)
_root_logger.addHandler(_file_handler)

logger = logging.getLogger("gps_automation")
logger.info(f"[Logging] Daily log active: {_DAILY_LOG_FILE}")

def purge_old_logs(log_dir: str, retention_days: int = 30) -> None:
    """
    Scans the log directory and purges log files and error screenshots older than retention_days.
    """
    if not os.path.exists(log_dir):
        return
    cutoff_time = datetime.now() - timedelta(days=retention_days)
    purged_count = 0
    for fname in os.listdir(log_dir):
        fpath = os.path.join(log_dir, fname)
        if not os.path.isfile(fpath):
            continue
        try:
            mtime = datetime.fromtimestamp(os.path.getmtime(fpath))
            if mtime < cutoff_time:
                os.remove(fpath)
                purged_count += 1
        except Exception as e:
            logger.debug(f"[Log Purge] Failed to remove {fname}: {e}")
    if purged_count > 0:
        logger.info(f"[Logging] Purged {purged_count} log/artifact files older than {retention_days} days.")

_RETENTION_DAYS = int(os.getenv("LOG_RETENTION_DAYS", "30"))
purge_old_logs(_LOGS_DIR, retention_days=_RETENTION_DAYS)


# ─────────────────────────────────────────────────────────────────────────────
# Date & CLI Argument Helpers
# ─────────────────────────────────────────────────────────────────────────────

def get_date_range(target_date_str: Optional[str] = None) -> dict[str, str]:
    """
    Get date range formatted for each GPS vendor and OPS portal.
    Defaults to yesterday if target_date_str is omitted.
    """
    if target_date_str:
        try:
            target_clean = target_date_str.strip().replace("/", "-")
            parts = target_clean.split("-")
            if len(parts[0]) == 4:  # YYYY-MM-DD
                dt = datetime.strptime(target_clean, "%Y-%m-%d")
            else:  # DD-MM-YYYY
                dt = datetime.strptime(target_clean, "%d-%m-%Y")
        except Exception as e:
            logger.warning(f"[Date] Failed to parse custom date '{target_date_str}' ({e}). Defaulting to yesterday.")
            dt = datetime.now() - timedelta(days=1)
    else:
        dt = datetime.now() - timedelta(days=1)

    ymd = dt.strftime("%Y-%m-%d")
    dmy = dt.strftime("%d-%m-%Y")
    d_b_y = dt.strftime("%d/%b/%Y")
    return {
        "yesterday_ymd": ymd,
        "yesterday_dmy": dmy,
        "ops_yesterday": d_b_y,
        "transight_from": f"{ymd} 00:00:00",
        "transight_to": f"{ymd} 23:59:59",
        "aditi_from": f"{dmy} 12:00 AM",
        "aditi_to": f"{dmy} 11:59 PM",
        "aditi_range": f"{dmy} 12:00 AM - {dmy} 11:59 PM",
    }


def get_yesterday_date_range() -> dict[str, str]:
    return get_date_range()


def parse_cli_args() -> argparse.Namespace:
    """Parse command line arguments for Docker, scheduler, and headless execution."""
    parser = argparse.ArgumentParser(description="GPS Vendor Parallel Extraction & Variance Pipeline")
    parser.add_argument(
        "--headless",
        action="store_true",
        default=os.getenv("HEADLESS", "false").strip().lower() in ("true", "1", "yes"),
        help="Run Playwright browser in headless mode (default: false or from HEADLESS env var)",
    )
    parser.add_argument(
        "--non-interactive",
        action="store_true",
        default=os.getenv("NON_INTERACTIVE", "false").strip().lower() in ("true", "1", "yes") or not sys.stdin.isatty(),
        help="Run without blocking for input at completion (ideal for Docker / cron / Task Scheduler)",
    )
    parser.add_argument(
        "--date",
        type=str,
        default=os.getenv("REPORT_DATE", None),
        help="Target report date in DD-MM-YYYY or YYYY-MM-DD format (default: yesterday)",
    )
    return parser.parse_args()


# ─────────────────────────────────────────────────────────────────────────────
# Data Layer — Read vehicle data from Single Master (OPS_New_Master.xlsx)
# ─────────────────────────────────────────────────────────────────────────────

def load_vehicle_data(vendor: VendorConfig) -> pd.DataFrame:
    """
    Load vehicle data dynamically from OPS_New_Master.xlsx as the Single Source of Truth.
    
    - For OPS_ManifestV3: returns all master vehicles.
    - For GPS vendors: filters OPS_New_Master where:
        1. canonical_vendor(GPS  Vendor) matches vendor.name
        2. Excludes vehicles matching Ignore.xlsx rules
    """
    from services.ignore_filter import canonical_vendor, load_ignore_set, filter_ignored_vehicles

    master_path = vendor.excel_path
    # Ensure we use OPS_New_Master.xlsx as primary source
    if not os.path.basename(master_path).startswith("OPS_"):
        candidates = [
            os.path.join(_PROJECT_ROOT, "Data", "GPS_Details", "OPS_New_Master.xlsx"),
            os.path.join(_PROJECT_ROOT, "Data", "OPS_New_Master.xlsx"),
        ]
        for c in candidates:
            if os.path.exists(c):
                master_path = c
                break

    try:
        df = pd.read_excel(master_path, engine="openpyxl")
        if df.empty:
            logger.warning(f"[{vendor.name}] Master Excel file '{master_path}' is empty.")
            return pd.DataFrame()

        # Find vendor column
        vend_col = None
        for c in ("GPS  Vendor", "GPS Vendor", "gps_vendor", "Vendor"):
            if c in df.columns:
                vend_col = c
                break

        # For OPS portal / Excel Export automation, return all vehicles
        if vendor.name in ("OPS_ManifestV3", "Indecab_Excel_Export"):
            logger.info(f"[{vendor.name}] Loaded {len(df)} total vehicles from {os.path.basename(master_path)}")
            return df

        # Filter for specific GPS vendor
        if vend_col:
            c_target = canonical_vendor(vendor.name)
            v_mask = df[vend_col].astype(str).apply(canonical_vendor) == c_target
            df = df[v_mask].copy()

        # Filter out ignored vehicles
        ignore_set = load_ignore_set()
        if ignore_set and not df.empty:
            df, removed_cnt = filter_ignored_vehicles(df, vendor.name, ignore_set)

        df = df.reset_index(drop=True)
        logger.info(
            f"[{vendor.name}] Loaded {len(df)} non-ignored vehicles from {os.path.basename(master_path)}"
        )
        return df

    except FileNotFoundError:
        logger.error(f"[{vendor.name}] Master Excel file not found: {master_path}")
        return pd.DataFrame()
    except Exception as e:
        logger.error(f"[{vendor.name}] Failed to read master Excel: {e}")
        return pd.DataFrame()


# ─────────────────────────────────────────────────────────────────────────────
# Automation Core — Per-vendor login flow
# ─────────────────────────────────────────────────────────────────────────────

async def perform_login(page: Page, vendor: VendorConfig) -> bool:
    """
    Navigate to the vendor's login page, fill credentials, and click
    the sign-in / login button.

    Returns True if the login button was clicked successfully.
    """
    logger.info(f"[{vendor.name}] Navigating to {vendor.url}")
    
    # Retry up to 3 times for network/CDN load timeouts
    for attempt in range(3):
        try:
            await page.goto(vendor.url, wait_until="domcontentloaded", timeout=60_000)
            break
        except Exception as nav_err:
            if attempt < 2:
                logger.warning(f"[{vendor.name}] Initial navigation attempt {attempt + 1} timed out ({nav_err}). Retrying...")
                await asyncio.sleep(2)
            else:
                raise nav_err

    # For Tata Motors Fleet Edge, use dedicated reactive component authentication
    if "fleet edge" in vendor.name.lower() or "tata" in vendor.name.lower():
        from automation.tata import perform_tata_login
        return await perform_tata_login(page, vendor)

    # For My Eicher, use dedicated 2-step mobile and password authentication
    if "eicher" in vendor.name.lower():
        from automation.eicher import perform_eicher_login
        return await perform_eicher_login(page, vendor)

    # For Autoriders Indicab / OPS Portal / Excel Export, use dedicated 2-step authentication
    if "excel" in vendor.name.lower():
        from automation.excel_export import perform_excel_login
        return await perform_excel_login(page, vendor)

    if "ops" in vendor.name.lower() or "indecab" in vendor.name.lower():
        from automation.ops import perform_ops_login
        return await perform_ops_login(page, vendor)

    # For SPA pages (Angular/React), wait for the login form to render
    if vendor.is_spa:
        logger.info(
            f"[{vendor.name}] SPA detected — waiting for login form to render..."
        )
        await page.wait_for_selector(
            vendor.username_selector,
            state="visible",
            timeout=vendor.spa_load_timeout,
        )

    # Fill username
    logger.info(f"[{vendor.name}] Filling username: {vendor.username}")
    username_field = page.locator(vendor.username_selector)
    await username_field.click()
    await username_field.fill(vendor.username)

    # Fill password
    logger.info(f"[{vendor.name}] Filling password")
    password_field = page.locator(vendor.password_selector)
    await password_field.click()
    await password_field.fill(vendor.password)

    # Click the sign-in / login button
    logger.info(f"[{vendor.name}] Clicking login button")
    submit_button = page.locator(vendor.submit_selector)
    await submit_button.click()

    logger.info(f"[{vendor.name}] [SUCCESS] Login button clicked successfully")
    return True


async def process_vendor(
    browser: Browser,
    vendor: VendorConfig,
    dates: Optional[dict[str, str]] = None,
) -> dict:
    """
    Process a single GPS vendor:
    1. Load vehicle data from Excel
    2. Create an isolated browser context
    3. Perform login
    4. Run vendor-specific automation (in-memory extraction, no direct DB write)
    5. Return structured result dict with vendor name, success flag, DataFrame, and count

    Each vendor gets its own browser context with independent
    cookies, local storage, and session state.
    """
    if vendor.name == "OPS_ManifestV3" and not _OPS_ENABLED:
        logger.warning(
            f"[{vendor.name}] DISABLED via OPS=FALSE — "
            "skipping login, extraction, DB upsert, and Excel export."
        )
        return {
            "vendor": vendor.name,
            "success": False,
            "df": None,
            "error": "Disabled via OPS=FALSE",
            "count": 0,
            "is_skipped": True,
        }

    # Step 1: Load vehicle data
    df = load_vehicle_data(vendor)
    if df.empty:
        logger.warning(f"[{vendor.name}] No vehicle data — skipping")
        return {
            "vendor": vendor.name,
            "success": False,
            "df": None,
            "error": "No vehicle data found in Excel",
            "count": 0,
        }

    # Log first vehicle as confirmation
    first_vehicle = df.iloc[0][COL_VEHICLE_NO]
    first_vendor = df.iloc[0][COL_GPS_VENDOR]
    logger.info(
        f"[{vendor.name}] First vehicle: {first_vehicle} | Vendor: {first_vendor}"
    )

    # Step 2: Create isolated browser context
    _ua = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    )
    if vendor.name in ("Aditi Tracking", "TM Fleet Edge", "My Eicher"):
        context: BrowserContext = await browser.new_context(
            viewport={"width": 1366, "height": 768},
            user_agent=_ua,
        )
    else:
        context: BrowserContext = await browser.new_context(
            no_viewport=True,
            user_agent=_ua,
            accept_downloads=True,
        )
    page: Page = await context.new_page()
    extracted_df: Optional[pd.DataFrame] = None

    if dates is None:
        dates = get_yesterday_date_range()

    try:
        # Step 3: Perform login
        await perform_login(page, vendor)

        # Set zoom to 80% for easier navigation (skip for Aditi and Sensel — requires 100% for grid rendering)
        await page.wait_for_timeout(2000)
        if vendor.name not in ("Aditi Tracking", "Sensel Technology"):
            try:
                await page.evaluate('if (document.body) { document.body.style.zoom = "80%"; }')
            except Exception:
                pass

        # Step 4: Run vendor-specific automation
        if vendor.name == "Transight Compass Pro":
            logger.info(
                f"[{vendor.name}] Starting trip report extraction for date: {dates['yesterday_ymd']}..."
            )
            extracted_df = await run_transight_automation(
                page=page,
                vehicles_df=df,
                from_date_str=dates["transight_from"],
                to_date_str=dates["transight_to"],
            )

        elif vendor.name == "Aditi Tracking":
            if not _ADITI_ENABLED:
                logger.warning(
                    f"[{vendor.name}] DISABLED via ADITI_ENABLED=false — "
                    "skipping login, extraction, DB upsert, and Excel export."
                )
                return {
                    "vendor": vendor.name,
                    "success": False,
                    "df": None,
                    "error": "Disabled via ADITI_ENABLED=false",
                    "count": 0,
                    "is_skipped": True,
                }
            logger.info(
                f"[{vendor.name}] Starting travel report extraction for date: {dates['yesterday_dmy']}..."
            )
            extracted_df = await run_aditi_automation(
                page=page,
                vehicles_df=df,
                date_range_str=dates["aditi_range"],
                from_date_str=dates["aditi_from"],
                to_date_str=dates["aditi_to"],
                yesterday_str=dates["yesterday_dmy"],
            )

        elif vendor.name == "Mapmyindia":
            logger.info(
                f"[{vendor.name}] Starting daily summary report extraction for date: {dates['yesterday_dmy']}..."
            )
            extracted_df = await run_mapmyindia_automation(
                page=page,
                vehicles_df=df,
                yesterday_str=dates["yesterday_dmy"],
            )

        elif vendor.name == "Sensel Technology":
            logger.info(
                f"[{vendor.name}] Starting detail route report extraction for date: {dates['yesterday_ymd']}..."
            )
            extracted_df = await run_sensel_automation(
                page=page,
                vehicles_df=df,
                yesterday_ymd=dates["yesterday_ymd"],
                vendor_config=vendor,
            )

        elif vendor.name == "Force i-Pulse":
            logger.info(
                f"[{vendor.name}] Starting vehicle daily report extraction for date: {dates['yesterday_ymd']}..."
            )
            extracted_df = await run_force_automation(
                page=page,
                vehicles_df=df,
                yesterday_ymd=dates["yesterday_ymd"],
                vendor_config=vendor,
            )

        elif vendor.name == "TM Fleet Edge":
            if not _TATA_ENABLED:
                logger.warning(
                    f"[{vendor.name}] DISABLED via TATA=FALSE — "
                    "skipping login, extraction, DB upsert, and Excel export."
                )
                return {
                    "vendor": vendor.name,
                    "success": False,
                    "df": None,
                    "error": "Disabled via TATA=FALSE",
                    "count": 0,
                    "is_skipped": True,
                }
            logger.info(
                f"[{vendor.name}] Starting playback distance extraction for date: {dates['yesterday_ymd']}..."
            )
            extracted_df = await run_tata_automation(
                page=page,
                vehicles_df=df,
                yesterday_ymd=dates["yesterday_ymd"],
                vendor_config=vendor,
            )

        elif vendor.name == "My Eicher":
            logger.info(
                f"[{vendor.name}] Starting day wise report extraction for date: {dates['yesterday_ymd']}..."
            )
            extracted_df = await run_eicher_automation(
                page=page,
                vehicles_df=df,
                yesterday_ymd=dates["yesterday_ymd"],
                vendor_config=vendor,
            )

        elif vendor.name == "OPS_ManifestV3":
            if not _OPS_ENABLED:
                logger.warning(
                    f"[{vendor.name}] DISABLED via OPS=FALSE — "
                    "skipping login, extraction, DB upsert, and Excel export."
                )
                return {
                    "vendor": vendor.name,
                    "success": False,
                    "df": None,
                    "error": "Disabled via OPS=FALSE",
                    "count": 0,
                    "is_skipped": True,
                }
            logger.info(
                f"[{vendor.name}] Starting Manifest V3 report automation for date: {dates['ops_yesterday']}..."
            )
            extracted_df = await run_ops_automation(
                page=page,
                vehicles_df=df,
                yesterday_str=dates["ops_yesterday"],
            )

        elif vendor.name == "Indecab_Excel_Export":
            logger.info(
                f"[{vendor.name}] Starting Indecab Excel Export automation for date: {dates['ops_yesterday']}..."
            )
            extracted_df = await run_excel_export_automation(
                page=page,
                vehicles_df=df,
                yesterday_str=dates["ops_yesterday"],
            )

        record_count = len(extracted_df) if isinstance(extracted_df, pd.DataFrame) else 0
        logger.info(
            f"[{vendor.name}] [COMPLETE] Extraction succeeded: {record_count} records extracted."
        )

        return {
            "vendor": vendor.name,
            "success": True,
            "df": extracted_df,
            "error": None,
            "count": record_count,
        }

    except NotImplementedError as nie:
        logger.warning(f"[{vendor.name}] [SKIPPED] {nie}")
        return {
            "vendor": vendor.name,
            "success": False,
            "df": None,
            "error": f"Skipped: {nie}",
            "count": 0,
            "is_skipped": True,
        }

    except Exception as e:
        logger.error(f"[{vendor.name}] [ERROR] Vendor automation failed: {e}", exc_info=True)
        screenshot_path = os.path.join(_LOGS_DIR, f"error_{vendor.name.replace(' ', '_').lower()}.png")
        if page and not page.is_closed():
            try:
                await page.screenshot(path=screenshot_path)
                logger.error(f"[{vendor.name}] Screenshot saved: {screenshot_path}")
            except Exception:
                pass

        return {
            "vendor": vendor.name,
            "success": False,
            "df": None,
            "error": str(e),
            "count": 0,
        }


# ─────────────────────────────────────────────────────────────────────────────
# Orchestrator — Parallel execution across all vendors
# ─────────────────────────────────────────────────────────────────────────────

async def main(args: Optional[argparse.Namespace] = None) -> None:
    """
    Main orchestrator:
    1. Parse runtime arguments & determine date range
    2. Launch Chromium browser (headless if configured for Docker / scheduler)
    3. Spawn one async task per vendor (each in its own context)
    4. Run all extraction tasks in parallel via asyncio.gather()
    5. Validate all vendor completions, log record counts and failures
    6. Merge DataFrames and execute a single batch SQLite upsert via pipeline
    7. Perform pre-result database validation and export Data/Result/(date)_extra_km.xlsx
    8. Graceful exit without blocking on user input when in Docker/scheduler mode
    """
    if args is None:
        args = parse_cli_args()

    dates = get_date_range(args.date)
    is_headless = bool(args.headless)
    is_non_interactive = bool(args.non_interactive)

    logger.info("=" * 70)
    logger.info("GPS Vendor Parallel Extraction & Variance Pipeline")
    logger.info(f"Started at         : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info(f"Target Report Date : {dates['yesterday_dmy']} (OPS: {dates['ops_yesterday']})")
    logger.info(f"Vendors Configured : {len(ALL_VENDORS)}")
    logger.info(f"Headless Mode      : {is_headless}")
    logger.info(f"Non-Interactive    : {is_non_interactive}")
    logger.info(f"Log File           : {_DAILY_LOG_FILE}")
    logger.info("=" * 70)

    # Chromium launch flags optimized for both Windows desktop and Docker Linux containers
    chromium_args = [
        '--dns-result-order=ipv4first',
    ]
    if not is_headless:
        chromium_args.append('--start-maximized')
    else:
        # Docker container-safe execution flags
        chromium_args.extend([
            '--no-sandbox',
            '--disable-setuid-sandbox',
            '--disable-dev-shm-usage',
            '--disable-gpu',
        ])

    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(
            headless=is_headless,
            slow_mo=0 if is_headless else 100,
            args=chromium_args,
        )
        logger.info(f"Browser launched (headless={is_headless})")

        # Create one async task per vendor for parallel execution
        tasks = [
            process_vendor(browser, vendor, dates=dates)
            for vendor in ALL_VENDORS
        ]

        # Run all vendor extractions in parallel
        logger.info(f"Launching {len(tasks)} parallel extraction tasks...")
        raw_results = await asyncio.gather(*tasks, return_exceptions=True)

        # ── Step 8 & 9: Extraction Results Normalization & Logging ────────────
        normalized_results = []
        for i, res in enumerate(raw_results):
            vendor_name = ALL_VENDORS[i].name
            if isinstance(res, Exception):
                logger.error(f"[{vendor_name}] Unhandled task exception: {res}", exc_info=True)
                normalized_results.append({
                    "vendor": vendor_name,
                    "success": False,
                    "df": None,
                    "error": str(res),
                    "count": 0,
                })
            elif isinstance(res, dict):
                normalized_results.append(res)
            else:
                normalized_results.append({
                    "vendor": vendor_name,
                    "success": False,
                    "df": None,
                    "error": "Unknown result format",
                    "count": 0,
                })

        # ── Step 8 & 9: Summary & Targeted Retry for Failed Vendors ───────────
        def print_extraction_summary(results: list[dict], title: str = "VENDOR EXTRACTION SUMMARY"):
            logger.info("=" * 75)
            logger.info(title)
            logger.info("=" * 75)
            logger.info(f"{'Vendor':<25} {'Status':<12} {'Records':<10} {'Details'}")
            logger.info("-" * 75)
            t_extracted, t_success, t_failed = 0, 0, 0
            for r in results:
                v_name = r["vendor"]
                cnt = r.get("count", 0)
                t_extracted += cnt
                if r.get("success"):
                    status = "SUCCESS"
                    details = f"{cnt} records extracted"
                    t_success += 1
                elif r.get("is_skipped"):
                    status = "SKIPPED"
                    details = r.get("error", "Skipped")
                else:
                    status = "FAILED"
                    details = r.get("error", "Error")
                    t_failed += 1
                logger.info(f"{v_name:<25} {status:<12} {cnt:<10} {details}")
            logger.info("-" * 75)
            logger.info(
                f"Summary: {t_success} succeeded, {t_failed} failed. "
                f"Total records extracted: {t_extracted}"
            )
            logger.info("=" * 75)
            return t_success, t_failed, t_extracted

        print_extraction_summary(normalized_results, "INITIAL VENDOR EXTRACTION SUMMARY")

        # ── Step 10: Automatic Targeted Retry for Failed Vendors ──────────────
        MAX_RETRIES = int(os.getenv("MAX_VENDOR_RETRIES", "2"))
        RETRY_COOLDOWN_SEC = 5

        for retry_round in range(1, MAX_RETRIES + 1):
            failed_indices = [
                i for i, r in enumerate(normalized_results)
                if not r.get("success") and not r.get("is_skipped")
            ]
            if not failed_indices:
                logger.info("[Retry Manager] All vendors have succeeded. No retries required.")
                break

            failed_names = [ALL_VENDORS[i].name for i in failed_indices]
            logger.warning("=" * 75)
            logger.warning(
                f"[Retry Manager] [Round {retry_round}/{MAX_RETRIES}] Retrying {len(failed_indices)} failed vendor(s): "
                f"{', '.join(failed_names)}"
            )
            logger.warning("=" * 75)

            await asyncio.sleep(RETRY_COOLDOWN_SEC)

            # Re-run only the failed vendors in parallel with clean browser contexts
            retry_tasks = [
                process_vendor(browser, ALL_VENDORS[i], dates=dates)
                for i in failed_indices
            ]
            retry_raw_results = await asyncio.gather(*retry_tasks, return_exceptions=True)

            for idx_pos, orig_idx in enumerate(failed_indices):
                v_name = ALL_VENDORS[orig_idx].name
                res = retry_raw_results[idx_pos]
                if isinstance(res, Exception):
                    logger.error(f"[Retry {retry_round}] [{v_name}] Retry unhandled exception: {res}", exc_info=True)
                    normalized_results[orig_idx] = {
                        "vendor": v_name,
                        "success": False,
                        "df": None,
                        "error": str(res),
                        "count": 0,
                    }
                elif isinstance(res, dict):
                    normalized_results[orig_idx] = res
                    if res.get("success"):
                        logger.info(
                            f"[Retry {retry_round}] [{v_name}] [SUCCESS] Recovered with {res.get('count', 0)} records!"
                        )
                    else:
                        logger.warning(
                            f"[Retry {retry_round}] [{v_name}] [FAILED] Attempt failed: {res.get('error')}"
                        )

        # Print final extraction summary
        t_success, t_failed, _ = print_extraction_summary(normalized_results, "FINAL VENDOR EXTRACTION SUMMARY")

        # ── Step 11: Strict Pipeline Gate (All 8 Vendors Must Succeed) ────────
        failed_vendors = [
            r["vendor"] for r in normalized_results
            if not r.get("success") and not r.get("is_skipped")
        ]

        if failed_vendors:
            logger.error("=" * 75)
            logger.error("[Pipeline Gate] [HALTED] Cannot start data pipeline & extra_km.xlsx generation!")
            logger.error(f"  • {len(failed_vendors)} vendor(s) failed extraction after {MAX_RETRIES} retries: {', '.join(failed_vendors)}")
            logger.error("  • Pipeline requires ALL 8 vendors (or enabled vendors) to succeed before proceeding.")
            logger.error("=" * 75)
        else:
            logger.info("=" * 75)
            logger.info("[Pipeline Gate] [SUCCESS] All vendors extracted successfully! Handing off to data pipeline...")
            logger.info("=" * 75)

            try:
                from database.pipeline import run_pipeline
                from services.ignore_filter import load_ignore_set, filter_ignored_vehicles
                report_date = dates["yesterday_dmy"]  # DD-MM-YYYY

                # Load Ignore.xlsx rules (Vehicle No + GPS Vendor)
                ignore_set = load_ignore_set()

                # Separate GPS vendor DataFrames from OPS DataFrame (using identical vendor names)
                # and filter out ignored vehicles before pushing to distance.db
                gps_dfs: dict[str, pd.DataFrame] = {}
                ops_df: Optional[pd.DataFrame] = None

                for r in normalized_results:
                    v_name = r["vendor"]
                    df_val = r.get("df")
                    if not r["success"] or df_val is None or df_val.empty:
                        continue

                    # Filter ignored vehicles with respect to their GPS vendor
                    if ignore_set and v_name not in ("OPS_ManifestV3", "Indecab_Excel_Export"):
                        filtered_df, removed_count = filter_ignored_vehicles(df_val, v_name, ignore_set)
                        df_val = filtered_df
                        r["df"] = df_val
                        r["count"] = len(df_val) if df_val is not None else 0

                    if v_name == "OPS_ManifestV3":
                        ops_df = df_val
                    elif v_name == "Indecab_Excel_Export":
                        if ops_df is None:
                            ops_df = df_val
                    else:
                        gps_dfs[v_name] = df_val

                logger.info(
                    f"Handing off {len(gps_dfs)} GPS DataFrames and "
                    f"{'1' if ops_df is not None else '0'} OPS DataFrame to pipeline for date {report_date}..."
                )

                # Single batch upsert, DB validation, variance calculation, and (date)_extra_km.xlsx export
                expected_vendor_names = [
                    v.name for v in ALL_VENDORS
                    if v.name not in ("OPS_ManifestV3", "Indecab_Excel_Export")
                ]
                result_df = run_pipeline(
                    report_date,
                    vendor_dfs=gps_dfs if gps_dfs else None,
                    ops_df=ops_df,
                    expected_vendors=expected_vendor_names,
                )

                if result_df is not None and not result_df.empty:
                    logger.info(f"[Pipeline] Data pipeline completed successfully ({len(result_df)} results generated).")
                else:
                    logger.warning("[Pipeline] Pipeline finished without generating results (check validation log above).")

            except Exception as pipeline_err:
                logger.error(f"[Pipeline] Data pipeline failed: {pipeline_err}", exc_info=True)


        # ── Step 7: Completion & Browser Teardown ────────────────────────────
        if is_non_interactive or is_headless:
            logger.info("[Main] Non-interactive / Docker execution complete. Shutting down browser...")
        else:
            logger.info("=" * 60)
            logger.info("Browser windows remain open for inspection.")
            logger.info("Press Enter to close the browser and exit...")
            logger.info("=" * 60)
            try:
                await asyncio.get_event_loop().run_in_executor(None, input)
            except (EOFError, KeyboardInterrupt):
                pass

        await browser.close()
        logger.info("Browser closed. Pipeline finished.")


# ─────────────────────────────────────────────────────────────────────────────
# Entry Point
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    cli_args = parse_cli_args()
    try:
        asyncio.run(main(cli_args))
    except Exception as _fatal:
        logger.error(f"[FATAL] Unhandled exception: {_fatal}", exc_info=True)
        import traceback
        traceback.print_exc()
    finally:
        # When running as .exe (double-clicked), keep the window open so
        # the user can read any error messages before the window closes.
        if getattr(sys, "frozen", False):
            print("\n" + "=" * 60)
            print("Pipeline finished. Press Enter to close this window...")
            print("=" * 60)
            try:
                input()
            except (EOFError, KeyboardInterrupt):
                pass
