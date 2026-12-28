"""
Autoriders Indecab Portal Operations Automation Module
======================================================
Automates operations portal navigation, date filtering, duty slip inspection,
and Speedo KM extraction on the Indecab portal (https://app.indecab.com/):
1. Login to https://app.indecab.com/login using 2-step authentication:
   - Enter OPS_USERNAME -> click NEXT -> enter OPS_PASSWORD -> click LOGIN.
2. Navigate to Duties -> Completed tab (https://app.indecab.com/app/duties/completed).
3. Set Date From and Date To to yesterday's date (Airbnb react-dates calendar picker).
4. For each vehicle in OPS_New_Master.xlsx:
   - Sequentially type Vehicle No in search bar (.selectize-input input).
   - Match and click the vehicle option under Vehicles category ([data-value^='vehicle_']).
   - If matching duties are found in table.duties-list:
     - For each duty row:
       - Click "View Duty Slip" (a.-btn-duty-slip / td.js-menu).
       - Extract Duty ID, Speedo KM Reporting (From KM), Release (To KM), and Total (Distance).
       - Close modal (button:has-text('CLOSE') / Escape).
   - If vehicle not found in dropdown or 0 duty rows:
     - Store [vehicle_no, "No duties.", 0.0, 0.0, 0.0].
   - Clear Selectize chip before next vehicle.
5. Batch write to Excel: Data/GPS_Distance/OPS_Distance_(date).xlsx.
6. Feeds into Step 6-10 downstream pipeline (DB upsert, violation report, PBI refresh, email dispatch).
"""

import asyncio
import logging
import os
import re
import sys
from datetime import datetime, timedelta
from typing import Optional

# Ensure project root and app directory are in sys.path
_app_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_project_root = os.path.dirname(_app_dir)
_PROJECT_ROOT = _project_root
_APP_DIR = _app_dir
for _p in (_project_root, _app_dir):
    if _p not in sys.path:
        sys.path.insert(0, _p)

try:
    from bs4 import BeautifulSoup
except ImportError:
    BeautifulSoup = None
import openpyxl
import pandas as pd
from playwright.async_api import BrowserContext, Locator, Page

from config import (
    OPS_MANIFEST_V3,
    VendorConfig,
    COL_VEHICLE_NO,
    COL_GPS_VENDOR,
    COL_GPS_STATUS,
    COL_CAR_BUS,
    COL_CITY,
    COL_SOURCE,
    COL_VARIANT,
    COL_VEHICLE_TYPE,
)

logger = logging.getLogger("gps_automation")


# ─────────────────────────────────────────────────────────────────────────────
# 1. Dedicated Two-Step Login for Indecab Portal
# ─────────────────────────────────────────────────────────────────────────────

async def perform_ops_login(page: Page, vendor: VendorConfig) -> bool:
    """
    Perform 2-step login on Indecab Portal:
    1. Fill email / username -> click NEXT
    2. Wait for password input -> fill password -> click LOGIN
    """
    logger.info(f"[{vendor.name}] Navigating to {vendor.url}")
    await page.goto(vendor.url, wait_until="domcontentloaded", timeout=60_000)

    # Step 1: Fill email / username
    logger.info(f"[{vendor.name}] Entering username/email: {vendor.username}")
    username_field = page.locator('input[name="email"]')
    await username_field.wait_for(state="visible", timeout=15_000)
    await username_field.click()
    await username_field.fill(vendor.username)

    # Click NEXT
    logger.info(f"[{vendor.name}] Clicking NEXT button")
    next_btn = page.locator('button:has-text("NEXT")')
    await next_btn.click()

    # Step 2: Fill password
    logger.info(f"[{vendor.name}] Waiting for password field...")
    password_field = page.locator('input[type="password"]')
    await password_field.wait_for(state="visible", timeout=15_000)
    await password_field.click()
    await password_field.fill(vendor.password)

    # Click LOGIN
    logger.info(f"[{vendor.name}] Clicking LOGIN button")
    login_btn = page.locator('button:has-text("LOGIN")')
    await login_btn.click()

    # Wait for dashboard / app landing
    try:
        await page.wait_for_selector("a:has-text('Duties'), a:has-text('Operations'), nav", timeout=25_000)
        logger.info(f"[{vendor.name}] [SUCCESS] Logged in to Indecab successfully -> {page.url}")
    except Exception:
        await page.wait_for_url(lambda u: "/login" not in u, timeout=10_000)
        logger.info(f"[{vendor.name}] Logged in to Indecab -> {page.url}")

    return True


# ─────────────────────────────────────────────────────────────────────────────
# 2. Speedo KM Table Parser
# ─────────────────────────────────────────────────────────────────────────────

def parse_speedo_table(html_content: str) -> dict:
    """
    Parse the duty slip view HTML to extract:
    - Duty ID (e.g. #62253255-1 or 95478129-1)
    - Distance: Dynamically resolved from KM row x Total column (e.g. 16 or 127),
      with fallback to Speedo KM x Total if KM row is absent.
    - From KM: Start / Reporting odometer reading
    - To KM: End / Release odometer reading
    """
    result = {
        "duty_slip_no": "N/A",
        "from_km": 0.0,
        "to_km": 0.0,
        "distance": 0.0,
    }

    if not html_content:
        return result

    def _clean_float(cell_el) -> float:
        if cell_el is None:
            return 0.0
        text_val = cell_el.get_text(strip=True) if hasattr(cell_el, "get_text") else str(cell_el).strip()
        clean_num = re.sub(r"[^\d.]", "", text_val)
        if clean_num:
            try:
                return float(clean_num)
            except ValueError:
                return 0.0
        return 0.0

    if BeautifulSoup is not None:
        soup = BeautifulSoup(html_content, "html.parser")

        # 1. Extract Duty ID (e.g. Duty #62253255-1 or Duty Id: #62253255-1 or Duty Id: 95478129-1)
        text = soup.get_text()
        id_match = re.search(r"Duty\s*(?:#|Id:?\s*#?)\s*([A-Za-z0-9\-]+)", text, re.IGNORECASE)
        if id_match:
            result["duty_slip_no"] = id_match.group(1).strip()

        # 2. Find table containing "KM" and "Total" (case-insensitive)
        for table in soup.find_all("table"):
            table_text = table.get_text().lower()
            if "km" not in table_text or "total" not in table_text:
                continue

            rows = table.find_all("tr")
            if not rows:
                continue

            header_cells = rows[0].find_all(["th", "td"])
            headers = [c.get_text(strip=True).lower() for c in header_cells]

            total_idx = -1
            reporting_idx = -1
            release_idx = -1
            start_idx = -1
            end_idx = -1

            for idx, h in enumerate(headers):
                if "total" in h:
                    total_idx = idx
                elif "report" in h:
                    reporting_idx = idx
                elif "release" in h:
                    release_idx = idx
                elif "start" in h:
                    start_idx = idx
                elif "end" in h:
                    end_idx = idx

            from_col_idx = reporting_idx if reporting_idx != -1 else start_idx
            to_col_idx = release_idx if release_idx != -1 else end_idx

            km_cells = None
            speedo_cells = None

            for row in rows[1:]:
                cells = row.find_all(["th", "td"])
                if not cells:
                    continue
                label = cells[0].get_text(strip=True).lower()
                if label == "km" or (label.startswith("km") and "speedo" not in label):
                    km_cells = cells
                elif "speedo" in label:
                    speedo_cells = cells

            # 1. Primary: KM x Total for Duty Distance
            if km_cells and total_idx != -1 and total_idx < len(km_cells):
                result["distance"] = _clean_float(km_cells[total_idx])

            # 2. Fallback: Speedo KM x Total if KM x Total was 0 or missing
            if result["distance"] == 0.0 and speedo_cells and total_idx != -1 and total_idx < len(speedo_cells):
                result["distance"] = _clean_float(speedo_cells[total_idx])

            # 3. Extract From KM & To KM
            speedo_from = _clean_float(speedo_cells[from_col_idx]) if speedo_cells and from_col_idx != -1 and from_col_idx < len(speedo_cells) else 0.0
            speedo_to = _clean_float(speedo_cells[to_col_idx]) if speedo_cells and to_col_idx != -1 and to_col_idx < len(speedo_cells) else 0.0
            km_from = _clean_float(km_cells[from_col_idx]) if km_cells and from_col_idx != -1 and from_col_idx < len(km_cells) else 0.0
            km_to = _clean_float(km_cells[to_col_idx]) if km_cells and to_col_idx != -1 and to_col_idx < len(km_cells) else 0.0

            if speedo_from > 0:
                result["from_km"] = speedo_from
            elif km_from > 0:
                result["from_km"] = km_from

            if speedo_to > 0:
                result["to_km"] = speedo_to
            elif km_to > 0:
                result["to_km"] = km_to

            if result["distance"] == 0.0 and result["from_km"] > 0 and result["to_km"] >= result["from_km"]:
                result["distance"] = round(result["to_km"] - result["from_km"], 2)

            if result["distance"] > 0 or result["from_km"] > 0:
                break
    else:
        # Standard library regex parser fallback (no bs4 required)
        id_match = re.search(r"Duty\s*(?:#|Id:?\s*#?)\s*([A-Za-z0-9\-]+)", html_content, re.IGNORECASE)
        if id_match:
            result["duty_slip_no"] = id_match.group(1).strip()

        tables = re.findall(r'<table[^>]*>(.*?)</table>', html_content, flags=re.DOTALL | re.IGNORECASE)
        for tbl in tables:
            tbl_lower = tbl.lower()
            if "km" not in tbl_lower or "total" not in tbl_lower:
                continue

            rows = re.findall(r'<tr[^>]*>(.*?)</tr>', tbl, flags=re.DOTALL | re.IGNORECASE)
            if not rows:
                continue

            header_cells = re.findall(r'<t[hd][^>]*>(.*?)</t[hd]>', rows[0], flags=re.DOTALL | re.IGNORECASE)
            headers = [re.sub(r'<[^>]+>', '', c).strip().lower() for c in header_cells]

            total_idx = next((i for i, h in enumerate(headers) if "total" in h), -1)
            reporting_idx = next((i for i, h in enumerate(headers) if "report" in h), -1)
            release_idx = next((i for i, h in enumerate(headers) if "release" in h), -1)
            start_idx = next((i for i, h in enumerate(headers) if "start" in h), -1)
            end_idx = next((i for i, h in enumerate(headers) if "end" in h), -1)

            from_col_idx = reporting_idx if reporting_idx != -1 else start_idx
            to_col_idx = release_idx if release_idx != -1 else end_idx

            km_cells = None
            speedo_cells = None

            for r in rows[1:]:
                cells = [re.sub(r'<[^>]+>', '', c).strip() for c in re.findall(r'<t[hd][^>]*>(.*?)</t[hd]>', r, flags=re.DOTALL | re.IGNORECASE)]
                if not cells:
                    continue
                label = cells[0].lower()
                if label == "km" or (label.startswith("km") and "speedo" not in label):
                    km_cells = cells
                elif "speedo" in label:
                    speedo_cells = cells

            if km_cells and total_idx != -1 and total_idx < len(km_cells):
                result["distance"] = _clean_float(km_cells[total_idx])

            if result["distance"] == 0.0 and speedo_cells and total_idx != -1 and total_idx < len(speedo_cells):
                result["distance"] = _clean_float(speedo_cells[total_idx])

            speedo_from = _clean_float(speedo_cells[from_col_idx]) if speedo_cells and from_col_idx != -1 and from_col_idx < len(speedo_cells) else 0.0
            speedo_to = _clean_float(speedo_cells[to_col_idx]) if speedo_cells and to_col_idx != -1 and to_col_idx < len(speedo_cells) else 0.0
            km_from = _clean_float(km_cells[from_col_idx]) if km_cells and from_col_idx != -1 and from_col_idx < len(km_cells) else 0.0
            km_to = _clean_float(km_cells[to_col_idx]) if km_cells and to_col_idx != -1 and to_col_idx < len(km_cells) else 0.0

            if speedo_from > 0:
                result["from_km"] = speedo_from
            elif km_from > 0:
                result["from_km"] = km_from

            if speedo_to > 0:
                result["to_km"] = speedo_to
            elif km_to > 0:
                result["to_km"] = km_to

            if result["distance"] == 0.0 and result["from_km"] > 0 and result["to_km"] >= result["from_km"]:
                result["distance"] = round(result["to_km"] - result["from_km"], 2)

            if result["distance"] > 0 or result["from_km"] > 0:
                break

    return result


parse_duty_table = parse_speedo_table


# ─────────────────────────────────────────────────────────────────────────────
# 3. Navigation & Filter Helpers
# ─────────────────────────────────────────────────────────────────────────────

async def navigate_to_completed_duties(page: Page) -> bool:
    """
    Navigate to Duties -> Completed tab:
    URL: https://app.indecab.com/app/duties/completed
    """
    logger.info("[OPS] Navigating to Duties -> Completed...")
    target_url = "https://app.indecab.com/app/duties/completed"

    try:
        if "/app/duties/completed" in page.url:
            await page.wait_for_selector('.selectize-input input, table', state="visible", timeout=15_000)
            return True

        # Try top navigation link if present
        duties_link = page.locator('nav a:has-text("Duties"), a[href*="/app/duties"]')
        if await duties_link.count() > 0 and await duties_link.first.is_visible():
            await duties_link.first.click()
            await page.wait_for_timeout(1000)

            # Click Completed tab
            comp_tab = page.locator('a[href="/app/duties/completed"], a:has-text("Completed")')
            if await comp_tab.count() > 0:
                await comp_tab.first.click()
                await page.wait_for_selector('.selectize-input input, table', state="visible", timeout=15_000)
                return True

        # Direct navigation fallback
        await page.goto(target_url, wait_until="networkidle", timeout=30_000)
        await page.wait_for_selector('.selectize-input input, table', state="visible", timeout=15_000)
        return True

    except Exception as e:
        logger.warning(f"[OPS] Menu navigation warning ({e}). Navigating directly to {target_url}...")
        await page.goto(target_url, wait_until="domcontentloaded", timeout=30_000)
        await page.wait_for_selector('.selectize-input input, table', state="visible", timeout=15_000)
        return True


async def set_date_filter(page: Page, target_dt: datetime) -> bool:
    """
    Set Date From and Date To in Airbnb react-dates picker to target_dt.
    Navigates month carousel forward if the target day is in a future/current month.
    """
    dmy_str = target_dt.strftime("%d/%m/%Y")
    aria_str = target_dt.strftime("%B %d, %Y").replace(" 0", " ")
    logger.info(f"[OPS] Setting date filter to: {dmy_str} (aria: '{aria_str}')")

    try:
        date_inputs = page.locator(".DateRangePickerInput input, .DateRangePicker input, input[placeholder='DD/MM/YYYY']")
        if await date_inputs.count() >= 2:
            start_input = date_inputs.first

            # 1. Open Airbnb calendar
            await start_input.click()
            await page.wait_for_timeout(500)

            # Look for target day in visible calendar
            target_day = page.locator(f"td.CalendarDay:visible[aria-label*='{aria_str}']")
            next_btn = page.locator("div[aria-label*='Move forward to switch to the next month'], .DayPickerNavigation_rightButton__horizontalDefault")

            # Navigate forward up to 6 months if target day is not yet visible
            for _ in range(6):
                if await target_day.count() > 0:
                    break
                if await next_btn.count() > 0 and await next_btn.first.is_visible():
                    await next_btn.first.click()
                    await page.wait_for_timeout(500)

            # If target day found in calendar
            if await target_day.count() > 0:
                # Click start date
                await target_day.first.click()
                await page.wait_for_timeout(500)

                # Click end date (same day)
                target_day_end = page.locator(f"td.CalendarDay:visible[aria-label*='{aria_str}']")
                if await target_day_end.count() > 0:
                    await target_day_end.first.click()
                else:
                    await target_day.first.click()

                await page.wait_for_timeout(2000)
                logger.info(f"[OPS] Calendar date set successfully: {aria_str}")
                return True

            # 2. Fallback: Type directly with D/M/YYYY without leading zeroes
            d_no_zero = f"{target_dt.day}/{target_dt.month}/{target_dt.year}"
            end_input = date_inputs.nth(1)

            await start_input.click()
            await page.keyboard.press("Control+A")
            await page.keyboard.press("Backspace")
            await start_input.press_sequentially(d_no_zero, delay=40)
            await page.keyboard.press("Enter")
            await page.wait_for_timeout(500)

            await end_input.click()
            await page.keyboard.press("Control+A")
            await page.keyboard.press("Backspace")
            await end_input.press_sequentially(d_no_zero, delay=40)
            await page.keyboard.press("Enter")
            await page.wait_for_timeout(2000)
            logger.info(f"[OPS] Typed date filter: {d_no_zero}")
            return True

    except Exception as e:
        logger.warning(f"[OPS] Failed to set date filter via UI ({e}). Proceeding...")
        return False

    return False


# ─────────────────────────────────────────────────────────────────────────────
# 4. Main Automation Orchestrator
# ─────────────────────────────────────────────────────────────────────────────

def _no_duty_row(
    vehicle_no: str,
    car_bus: str = "",
    city: str = "",
    source: str = "",
    variant: str = "",
    vehicle_type: str = "",
) -> dict:
    """Return standard 0 km record for vehicle with no duties."""
    return {
        "Vehicle No": vehicle_no,
        "Duty Slip No": "No duties.",
        "Service_Type": "",
        "Car/Bus": car_bus,
        "City": city,
        "Source": source,
        "Variant": variant,
        "Vehicle Type": vehicle_type,
        "From KM": 0.0,
        "To KM": 0.0,
        "Distance (km)": 0.0,
    }


async def run_ops_automation(
    page: Page,
    vehicles_df: pd.DataFrame,
    yesterday_str: Optional[str] = None,
    output_excel_path: Optional[str] = None,
) -> pd.DataFrame:
    """
    Main entry point for Indecab OPS automation:
    1. Authenticate if not already logged in.
    2. Navigate to Duties -> Completed tab (https://app.indecab.com/app/duties/completed).
    3. Set Date From & To to yesterday's date.
    4. For each vehicle in vehicles_df:
       - Type Vehicle No in search input.
       - Click specific vehicle option under Vehicles category ([data-value^='vehicle_']).
       - If duties exist in table:
         - For each duty row, click 'View duty slip' (a.-btn-duty-slip).
         - Extract Duty ID, Speedo KM From, To, and Distance (Speedo KM x Total).
         - Close modal.
       - If vehicle not found in dropdown or 0 duty rows:
         - Store [vehicle_no, "No duties.", 0.0, 0.0, 0.0].
       - Clear Selectize chip before next vehicle.
    5. Batch write to Excel: Data/GPS_Distance/OPS_Distance_(date).xlsx.
    6. Return DataFrame matching the schema required by Step 6-10 downstream pipeline.
    """
    # Parse target report date
    if yesterday_str:
        try:
            clean_date = yesterday_str.strip().replace("/", "-")
            parts = clean_date.split("-")
            if len(parts[0]) == 4:
                target_dt = datetime.strptime(clean_date, "%Y-%m-%d")
            elif parts[1].isalpha():
                target_dt = datetime.strptime(clean_date, "%d-%b-%Y")
            else:
                target_dt = datetime.strptime(clean_date, "%d-%m-%Y")
        except Exception:
            target_dt = datetime.now() - timedelta(days=1)
    else:
        target_dt = datetime.now() - timedelta(days=1)

    date_formatted = target_dt.strftime("%d-%m-%Y")
    logger.info("=" * 60)
    logger.info(f"[OPS] Starting Indecab OPS Automation for Date: {date_formatted}")
    logger.info("=" * 60)

    # Step 1: Ensure login
    if "login" in page.url or not ("/app" in page.url):
        logger.info("[OPS] Session not on /app — performing login...")
        await perform_ops_login(page, OPS_MANIFEST_V3)

    # Step 2: Navigate to Duties -> Completed
    await navigate_to_completed_duties(page)

    # Step 3: Set Date Filter to yesterday's date
    await set_date_filter(page, target_dt)
    await page.wait_for_timeout(2000)

    # Step 4: Prepare vehicle list
    if COL_VEHICLE_NO in vehicles_df.columns:
        unique_vehicles = (
            vehicles_df[COL_VEHICLE_NO]
            .dropna()
            .astype(str)
            .str.strip()
            .unique()
            .tolist()
        )
    elif "Vehicle" in vehicles_df.columns:
        unique_vehicles = (
            vehicles_df["Vehicle"]
            .dropna()
            .astype(str)
            .str.strip()
            .unique()
            .tolist()
        )
    else:
        unique_vehicles = vehicles_df.iloc[:, 0].dropna().astype(str).str.strip().unique().tolist()

    total_vehicles = len(unique_vehicles)
    logger.info(f"[OPS] Loaded {total_vehicles} vehicles to query sequentially.")

    # Build metadata lookup map from master
    meta_map: dict[str, dict] = {}
    for _, row in vehicles_df.iterrows():
        v = str(row.get(COL_VEHICLE_NO, row.get("Vehicle", ""))).strip()
        if v and v not in meta_map:
            meta_map[v] = {
                "car_bus": str(row.get(COL_CAR_BUS, "") or "").strip(),
                "city": str(row.get(COL_CITY, "") or "").strip(),
                "source": str(row.get(COL_SOURCE, "") or "").strip(),
                "variant": str(row.get(COL_VARIANT, "") or "").strip(),
                "vehicle_type": str(row.get(COL_VEHICLE_TYPE, "") or "").strip(),
            }

    results: list[dict] = []
    completed_duties_url = "https://app.indecab.com/app/duties/completed"

    # Step 5: Sequential Vehicle Query Loop
    for idx, vehicle_no in enumerate(unique_vehicles):
        v_meta = meta_map.get(vehicle_no, {})
        car_bus = v_meta.get("car_bus", "")
        city = v_meta.get("city", "")
        source = v_meta.get("source", "")
        variant = v_meta.get("variant", "")
        vehicle_type = v_meta.get("vehicle_type", "")

        logger.info(f"[OPS] [{idx + 1}/{total_vehicles}] {vehicle_no}")

        try:
            # Ensure on completed duties page
            if "/app/duties/completed" not in page.url:
                await page.goto(completed_duties_url, wait_until="networkidle", timeout=20_000)
                await page.wait_for_timeout(1000)

            # Clear previous search chip in Selectize filter
            try:
                await page.evaluate('''() => {
                    const el = document.querySelector('select.selectized, input.selectized');
                    if (el && el.selectize) {
                        el.selectize.clear();
                    }
                }''')
            except Exception:
                pass

            rem_btns = page.locator(".selectize-input .item .remove, .selectize-input a.remove")
            if await rem_btns.count() > 0:
                try:
                    await rem_btns.first.click()
                    await page.wait_for_timeout(100)
                except Exception:
                    pass

            # Locate search filter input inside Selectize
            search_input = page.locator('.selectize-input input, input[placeholder*="Type here to filter"]').first
            try:
                await search_input.wait_for(state="visible", timeout=6_000)
            except Exception:
                logger.debug(f"[OPS] Re-navigating to {completed_duties_url}...")
                await page.goto(completed_duties_url, wait_until="domcontentloaded", timeout=20_000)
                await page.wait_for_timeout(800)
                search_input = page.locator('.selectize-input input, input[placeholder*="Type here to filter"]').first
                await search_input.wait_for(state="visible", timeout=10_000)

            # Type vehicle number with safe keystroke cadence (20ms) to trigger Selectize filter
            await search_input.click()
            await page.keyboard.press("Control+A")
            await page.keyboard.press("Backspace")
            await search_input.press_sequentially(vehicle_no, delay=20)

            # Safe wait for dropdown options to render
            try:
                await page.locator(".selectize-dropdown .option, .selectize-dropdown [data-selectable]").first.wait_for(
                    state="visible", timeout=1200
                )
            except Exception:
                await page.wait_for_timeout(350)

            # Look for vehicle option under Vehicles category
            # (Matches data-value="vehicle_..." and excludes generic "Search for...")
            veh_opt = page.locator(f".selectize-dropdown [data-selectable][data-value^='vehicle_']:has-text('{vehicle_no}')")
            if await veh_opt.count() == 0:
                # Fallback: any selectable matching vehicle_no that is not 'Search for'
                veh_opt = page.locator(f".selectize-dropdown [data-selectable]:has-text('{vehicle_no}'):not(:has-text('Search for'))")

            # Check if vehicle exists in Indecab dropdown
            if await veh_opt.count() == 0:
                await page.keyboard.press("Escape")
                await page.wait_for_timeout(20)
                results.append(_no_duty_row(vehicle_no, car_bus, city, source, variant, vehicle_type))
                logger.info(f"[OPS] [{idx + 1}/{total_vehicles}] {vehicle_no} | No duties (Not in Indecab) | 0 km")
                continue

            # Click the matching vehicle option to filter the table
            await veh_opt.first.click()

            # Safe wait for table to settle after filter application
            try:
                await page.wait_for_selector("table tbody tr", state="attached", timeout=2500)
            except Exception:
                pass
            await page.wait_for_timeout(700)  # Safe buffer to ensure fresh Ajax rows

            # Check matching duty rows in table
            table_rows = page.locator("table tbody tr.clickable")
            row_count = await table_rows.count()

            # Empty state check
            if row_count == 0:
                results.append(_no_duty_row(vehicle_no, car_bus, city, source, variant, vehicle_type))
                logger.info(f"[OPS] [{idx + 1}/{total_vehicles}] {vehicle_no} | No duties (0 duty rows) | 0 km")
                continue

            # First row text check for empty state indicators
            first_row_text = (await table_rows.first.inner_text()).lower()
            if "no data" in first_row_text or "no matching" in first_row_text or "no duties" in first_row_text:
                results.append(_no_duty_row(vehicle_no, car_bus, city, source, variant, vehicle_type))
                logger.info(f"[OPS] [{idx + 1}/{total_vehicles}] {vehicle_no} | No duties (Empty table) | 0 km")
                continue

            # ─── LOOP A: Inspect duty rows for this vehicle ───
            logger.info(f"[OPS] [{idx + 1}/{total_vehicles}] {vehicle_no} | Found {row_count} duty row(s)")
            duty_types: list[str] = []
            duty_slip_nos: list[str] = []
            from_kms: list[float] = []
            to_kms: list[float] = []
            sum_speedo_km: float = 0.0

            for d_idx in range(row_count):
                current_duty_row = table_rows.nth(d_idx)

                # 1. Fetch Duty Type from marked column before clicking settings symbol
                dt_cell = current_duty_row.locator("td[data-label='Duty Type']")
                if await dt_cell.count() > 0:
                    raw_dt = await dt_cell.first.inner_text()
                    clean_dt = re.sub(r"\s+", " ", raw_dt).strip()
                    if clean_dt:
                        duty_types.append(clean_dt)
                        logger.debug(f"[OPS] [{vehicle_no}] Row #{d_idx + 1} Duty Type: '{clean_dt}'")

                # 2. Locate View Duty Slip link inside td.js-menu
                vds_link = current_duty_row.locator("td.js-menu a.-btn-duty-slip, a.-btn-duty-slip")

                if await vds_link.count() > 0:
                    try:
                        await vds_link.first.evaluate("el => el.click()")
                    except Exception:
                        await vds_link.first.click(force=True)
                else:
                    # Fallback: Click settings cog icon to reveal dropdown menu
                    gear_icon = current_duty_row.locator("td.js-menu span.icon-cog, td.js-menu .dropdown-toggle")
                    if await gear_icon.count() > 0:
                        await gear_icon.first.click()
                        await page.wait_for_timeout(350)
                        if await vds_link.count() > 0:
                            await vds_link.first.click(force=True)

                # 3. Wait for duty slip modal to appear
                modal = page.locator(".modal:visible, .modal-dialog:visible")
                try:
                    await modal.first.wait_for(state="visible", timeout=3500)
                except Exception:
                    pass

                # Explicitly wait for duty metrics table (KM / Total / Speedo) to render inside the modal
                table_target = page.locator(
                    ".modal:visible table tr:has-text('KM'), "
                    ".modal:visible td:has-text('KM'), "
                    ".modal:visible table:has-text('Total')"
                )
                try:
                    await table_target.first.wait_for(state="visible", timeout=3000)
                except Exception:
                    await page.wait_for_timeout(300)

                if await modal.count() > 0:
                    modal_html = await modal.first.evaluate("el => el.outerHTML")
                    duty_data = parse_speedo_table(modal_html)
                    # If duty ID or distance was not yet populated, give Ajax a brief moment and retry parse
                    if (not duty_data["duty_slip_no"] or duty_data["duty_slip_no"] == "N/A") and duty_data["distance"] == 0.0:
                        await page.wait_for_timeout(500)
                        modal_html = await modal.first.evaluate("el => el.outerHTML")
                        duty_data = parse_speedo_table(modal_html)
                else:
                    modal_html = await page.content()
                    duty_data = parse_speedo_table(modal_html)

                logger.debug(
                    f"[OPS] [{vehicle_no}] Extracted Duty {duty_data['duty_slip_no']}: "
                    f"From={duty_data['from_km']} | To={duty_data['to_km']} | KM x Total={duty_data['distance']} km"
                )

                if duty_data["duty_slip_no"] and duty_data["duty_slip_no"] != "N/A":
                    duty_slip_nos.append(duty_data["duty_slip_no"])
                if duty_data["from_km"] > 0:
                    from_kms.append(duty_data["from_km"])
                if duty_data["to_km"] > 0:
                    to_kms.append(duty_data["to_km"])
                sum_speedo_km += duty_data["distance"]

                # 4. Close modal (Back)
                close_btn = page.locator(".modal button:has-text('CLOSE'), .modal button.close, button:has-text('CLOSE')")
                if await close_btn.count() > 0 and await close_btn.first.is_visible():
                    await close_btn.first.click()
                else:
                    await page.keyboard.press("Escape")

                try:
                    await page.locator(".modal").first.wait_for(state="hidden", timeout=2000)
                except Exception:
                    pass
                await page.wait_for_timeout(350)  # Safe buffer before next row action

            # Consolidate all duty slips for this vehicle into a single summary row:
            # - Duty Type: comma-separated values
            # - Distance (km): sum of Total x Speedo KM of all duty slips
            combined_duty_type = ", ".join(duty_types) if duty_types else ""
            combined_duty_slip = ", ".join(duty_slip_nos) if duty_slip_nos else (f"Duty-{vehicle_no}" if sum_speedo_km > 0 else "No duties.")
            min_from_km = min(from_kms) if from_kms else 0.0
            max_to_km = max(to_kms) if to_kms else 0.0
            total_vehicle_km = round(sum_speedo_km, 2)

            logger.info(
                f"[OPS] [{idx + 1}/{total_vehicles}] {vehicle_no} | "
                f"Duties: {combined_duty_slip} | Types: {combined_duty_type} | Speedo KM: {total_vehicle_km} km"
            )

            results.append({
                "Vehicle No": vehicle_no,
                "Duty Slip No": combined_duty_slip,
                "Service_Type": combined_duty_type,
                "Car/Bus": car_bus,
                "City": city,
                "Source": source,
                "Variant": variant,
                "Vehicle Type": vehicle_type,
                "From KM": min_from_km,
                "To KM": max_to_km,
                "Distance (km)": total_vehicle_km,
            })

            # Clear Selectize chip before next vehicle
            try:
                await page.evaluate('''() => {
                    const el = document.querySelector('select.selectized, input.selectized');
                    if (el && el.selectize) {
                        el.selectize.clear();
                    }
                }''')
            except Exception:
                pass
            await page.wait_for_timeout(150)

        except Exception as veh_err:
            logger.error(f"[OPS] [{idx + 1}/{total_vehicles}] {vehicle_no} | Error: {veh_err}")
            try:
                await page.keyboard.press("Escape")
            except Exception:
                pass
            results.append(_no_duty_row(vehicle_no, car_bus, city, source, variant, vehicle_type))
            # Recover navigation back to completed duties
            try:
                if "/app/duties/completed" not in page.url:
                    await page.goto(completed_duties_url, wait_until="domcontentloaded", timeout=20_000)
                    await page.wait_for_timeout(1500)
            except Exception:
                pass

    # Summary statistics
    matched_bookings = [
        r for r in results
        if r["Duty Slip No"] not in ("No duties.", "No matching records", "No duty slips extracted", "Extraction error")
    ]
    total_dist_sum = round(sum(r["Distance (km)"] for r in results), 2)

    logger.info("=" * 60)
    logger.info(
        f"[OPS] Complete: {total_vehicles} vehicles processed | "
        f"{len(matched_bookings)} duty slip(s) extracted | Total OPS Distance: {total_dist_sum} km"
    )

    # Final batch write to Excel
    cols = [
        "Vehicle No", "Duty Slip No", "Service_Type", "Car/Bus",
        "City", "Source", "Variant", "Vehicle Type", "From KM", "To KM", "Distance (km)"
    ]
    ops_df = pd.DataFrame(results) if results else pd.DataFrame(columns=cols)

    if output_excel_path and not ops_df.empty:
        ops_df.to_excel(output_excel_path, index=False, engine="openpyxl")
        logger.info(f"[OPS] Saved {len(ops_df)} records to: {os.path.basename(output_excel_path)}")
    else:
        logger.info(f"[OPS] Extracted {len(ops_df)} records into DataFrame.")
    logger.info("=" * 60)

    return ops_df


# ─────────────────────────────────────────────────────────────────────────────
# 5. Standalone Execution Runner (python app/automation/ops.py)
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import argparse

    app_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    project_root = os.path.dirname(app_dir)
    for _p in (project_root, app_dir):
        if _p not in sys.path:
            sys.path.insert(0, _p)

    from playwright.async_api import async_playwright
    from config import OPS_MANIFEST_V3
    try:
        from app.main import get_yesterday_date_range, get_date_range, load_vehicle_data
    except ImportError:
        from main import get_yesterday_date_range, get_date_range, load_vehicle_data

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-7s | %(message)s",
        datefmt="%H:%M:%S",
    )

    parser = argparse.ArgumentParser(description="Indecab OPS Automation Standalone Runner")
    parser.add_argument("--date", type=str, default=None, help="Target report date (DD-MM-YYYY, YYYY-MM-DD, or DD/MM/YYYY)")
    parser.add_argument("--vehicle", type=str, default=None, help="Filter to a specific vehicle number (e.g. HR38AE2669)")
    parser.add_argument("--headless", action="store_true", default=None, help="Run browser in headless mode")
    parser.add_argument("--output", type=str, default=None, help="Custom output Excel file path")
    cli_args = parser.parse_args()

    async def standalone_main():
        if cli_args.date:
            dates = get_date_range(cli_args.date)
            target_date_str = dates.get("ops_yesterday") or dates.get("yesterday_dmy")
        else:
            dates = get_yesterday_date_range()
            target_date_str = dates["yesterday_dmy"]

        print(f"[OPS STANDALONE] Target report date: {target_date_str}")

        # Load vehicles from master
        vehicles_df = load_vehicle_data(OPS_MANIFEST_V3)
        if vehicles_df.empty:
            print("[OPS STANDALONE] Master Excel empty or not found.")
            return

        if cli_args.vehicle:
            v_filter = cli_args.vehicle.strip().upper()
            col = COL_VEHICLE_NO if COL_VEHICLE_NO in vehicles_df.columns else "Vehicle"
            vehicles_df = vehicles_df[vehicles_df[col].astype(str).str.strip().str.upper() == v_filter]
            if vehicles_df.empty:
                print(f"[OPS STANDALONE] Vehicle '{v_filter}' not found in master sheet. Creating ad-hoc test record...")
                vehicles_df = pd.DataFrame([{col: v_filter}])
            print(f"[OPS STANDALONE] Filtered to 1 target vehicle: {v_filter}")
        else:
            print(f"[OPS STANDALONE] Processing {len(vehicles_df)} vehicles from master sheet.")

        # Determine output Excel path
        clean_date_tag = target_date_str.strip().replace("/", "-")
        default_out = os.path.join(project_root, "Data", "GPS_Distance", f"OPS_Distance_{clean_date_tag}.xlsx")
        out_path = cli_args.output if cli_args.output else default_out
        os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)

        is_headless = cli_args.headless if cli_args.headless is not None else (os.getenv("HEADLESS", "false").lower() == "true")

        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=is_headless,
                args=["--start-maximized"],
            )
            context = await browser.new_context(no_viewport=True)
            page = await context.new_page()

            # Execute automation
            df = await run_ops_automation(
                page=page,
                vehicles_df=vehicles_df,
                yesterday_str=target_date_str,
                output_excel_path=out_path,
            )
            print("\nExtracted OPS DataFrame preview:")
            print(df.head(10))
            print(f"\n[OPS STANDALONE] Completed. Saved results to: {out_path}")

            await browser.close()

    asyncio.run(standalone_main())
