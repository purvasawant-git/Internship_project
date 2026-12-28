"""
Force i-Pulse (Intangles) Automation Module
===========================================
Automation steps for https://ipulse.fml.intangles.in/ :
1. Click "Reports" in the top navigation bar.
2. Click "Vehicle Daily Report".
3. Set From Date and To Date to yesterday's date (YYYY-MM-DD).
4. Click "Search" button.
5. Extract values from "Vehicle" and "Dist" (Distance) columns.
6. Map against input vehicles from Force_GPS.xlsx.
7. Save results to Data/GPS_Distance/Force_GPS_{date}.xlsx (and replace old file if existing).
8. Support both Standalone execution and execution via main.py.
"""

import asyncio
import logging
import os
import re
import sys
from datetime import datetime, timedelta
from typing import Optional

import pandas as pd
from playwright.async_api import Page, async_playwright

logger = logging.getLogger("gps_automation.force")


def normalize_vehicle_no(veh: str) -> str:
    """Normalize vehicle number by stripping non-alphanumeric characters and converting to upper case."""
    if not veh:
        return ""
    return re.sub(r"[^A-Za-z0-9]", "", str(veh)).upper()


def parse_distance_val(val: str) -> float:
    """Extract numeric distance from strings like '262 km', '12.5 KM', '-'."""
    if not val:
        return 0.0
    s = str(val).lower().replace("km", "").replace(",", "").strip()
    if s in ("-", "no data", "none", "nan", ""):
        return 0.0
    try:
        return float(s)
    except ValueError:
        match = re.search(r"(\d+(\.\d+)?)", s)
        if match:
            return float(match.group(1))
    return 0.0


async def navigate_to_daily_report(page: Page) -> bool:
    """Navigate to Reports -> Vehicle Daily Report."""
    try:
        logger.info("[Force i-Pulse] Opening Reports menu...")
        reports_nav = page.locator("a:has-text('Reports'), span:has-text('Reports')").first
        await reports_nav.wait_for(state="visible", timeout=15_000)
        await reports_nav.click()
        await page.wait_for_timeout(1000)

        logger.info("[Force i-Pulse] Clicking 'Vehicle Daily Report'...")
        daily_link = page.locator("a:has-text('Vehicle Daily Report'), a[href*='dailyreport']").first
        await daily_link.wait_for(state="visible", timeout=10_000)
        await daily_link.click()
        await page.wait_for_timeout(2500)

        # Confirm we are on the daily report page
        await page.wait_for_selector("input[ng-model='vm.fromDate'], button[data-testid='search-button']", timeout=15_000)
        logger.info("[Force i-Pulse] Reached Vehicle Daily Report page.")
        return True
    except Exception as e:
        logger.error(f"[Force i-Pulse] Failed to navigate to Vehicle Daily Report: {e}")
        # Direct navigation fallback
        try:
            logger.info("[Force i-Pulse] Attempting direct navigation to #/reports/dailyreport...")
            await page.goto("https://ipulse.fml.intangles.in/#/reports/dailyreport", wait_until="networkidle")
            await page.wait_for_selector("input[ng-model='vm.fromDate'], button[data-testid='search-button']", timeout=15_000)
            return True
        except Exception as e2:
            logger.error(f"[Force i-Pulse] Direct navigation failed: {e2}")
            return False


async def set_report_date_and_search(page: Page, target_date_ymd: str) -> bool:
    """
    Set From Date and To Date to target date (YYYY-MM-DD) and trigger search.
    """
    try:
        logger.info(f"[Force i-Pulse] Setting From Date & To Date to: {target_date_ymd}")

        # Update input fields directly and trigger events
        from_input = page.locator("input[ng-model='vm.fromDate']").first
        if await from_input.count() > 0:
            await from_input.click()
            await from_input.fill(target_date_ymd)
            await from_input.press("Enter")

        to_input = page.locator("input[ng-model='vm.toDate']").first
        if await to_input.count() > 0:
            await to_input.click()
            await to_input.fill(target_date_ymd)
            await to_input.press("Enter")

        # Sync Angular Scope
        await page.evaluate(f"""([d]) => {{
            const f = document.querySelector("input[ng-model='vm.fromDate']");
            const t = document.querySelector("input[ng-model='vm.toDate']");
            if (f) {{
                f.value = d;
                f.dispatchEvent(new Event('input', {{ bubbles: true }}));
                f.dispatchEvent(new Event('change', {{ bubbles: true }}));
            }}
            if (t) {{
                t.value = d;
                t.dispatchEvent(new Event('input', {{ bubbles: true }}));
                t.dispatchEvent(new Event('change', {{ bubbles: true }}));
            }}
        }}""", [target_date_ymd])

        await page.wait_for_timeout(1000)

        # Click Search button
        logger.info("[Force i-Pulse] Clicking Search button...")
        search_btn = page.locator("button[data-testid='search-button'], button:has-text('Search'), button[ng-click*='searchVehicle']").first
        await search_btn.click()

        # Wait for table to load
        await page.wait_for_timeout(4000)
        return True
    except Exception as e:
        logger.error(f"[Force i-Pulse] Error setting date and searching: {e}")
        return False


async def extract_daily_report_data(page: Page) -> dict[str, float]:
    """
    Extract vehicle distance mapping from the daily report table across all pages.
    Returns: { normalized_vehicle_no: total_distance_km }
    """
    extracted_map: dict[str, float] = {}

    try:
        # Check if table is present
        table_loc = page.locator("table").first
        if await table_loc.count() == 0:
            logger.warning("[Force i-Pulse] No table found on page.")
            return extracted_map

        # Find column indices for Vehicle and Dist
        headers = await page.eval_on_selector_all(
            "table thead th",
            "els => els.map(e => e.innerText.trim())"
        )
        logger.info(f"[Force i-Pulse] Table headers: {headers}")

        veh_idx = -1
        dist_idx = -1
        for i, h in enumerate(headers):
            hl = h.lower()
            if "vehicle" in hl:
                veh_idx = i
            elif "dist" in hl:
                dist_idx = i

        if veh_idx == -1:
            veh_idx = 0
        if dist_idx == -1:
            dist_idx = 3

        logger.info(f"[Force i-Pulse] Columns -> Vehicle Index: {veh_idx}, Distance Index: {dist_idx}")

        page_num = 1
        while True:
            # Extract rows on current page
            rows = await page.eval_on_selector_all(
                "table tbody tr",
                f"""els => els.map(r => {{
                    const cells = Array.from(r.querySelectorAll("td"));
                    return cells.length > Math.max({veh_idx}, {dist_idx}) ? [
                        cells[{veh_idx}].innerText.trim(),
                        cells[{dist_idx}].innerText.trim()
                    ] : null;
                }}).filter(x => x !== null)"""
            )

            for row in rows:
                if len(row) >= 2:
                    raw_veh, raw_dist = row[0], row[1]
                    norm_v = normalize_vehicle_no(raw_veh)
                    dist_km = parse_distance_val(raw_dist)
                    if norm_v:
                        extracted_map[norm_v] = dist_km
                        logger.debug(f"[Force i-Pulse] Scraped {raw_veh} ({norm_v}) -> {dist_km} km")

            logger.info(f"[Force i-Pulse] Extracted {len(rows)} records from page {page_num}.")

            # Handle pagination (Next button)
            next_btn = page.locator("ul.pagination li:has-text('Next'), .pagination a:has-text('Next'), a:has-text('Next')").first
            if await next_btn.count() > 0:
                is_disabled = await next_btn.evaluate(
                    """el => el.classList.contains('disabled') || 
                             el.parentElement.classList.contains('disabled') ||
                             el.getAttribute('disabled') !== null"""
                )
                if is_disabled:
                    break
                else:
                    await next_btn.click()
                    await page.wait_for_timeout(2000)
                    page_num += 1
            else:
                break

    except Exception as e:
        logger.error(f"[Force i-Pulse] Error during table extraction: {e}")

    return extracted_map


async def run_force_automation(
    page: Page,
    vehicles_df: pd.DataFrame,
    yesterday_ymd: str,
    vendor_config=None,
    output_excel_path: Optional[str] = None,
) -> pd.DataFrame:
    """
    Main orchestration routine for Force i-Pulse:
    1. Navigate to Reports -> Vehicle Daily Report
    2. Set From Date and To Date to yesterday (YYYY-MM-DD) and Click Search
    3. Extract distance values from the table
    4. Match against input master vehicles_df
    5. Save results to Data/GPS_Distance/Force_GPS_{date}.xlsx (replacing old file if present)
    """
    # Determine date format for file naming
    try:
        dt = datetime.strptime(yesterday_ymd, "%Y-%m-%d")
        clean_date = dt.strftime("%d-%m-%Y")
    except Exception:
        clean_date = yesterday_ymd.replace("/", "-")

    # If output_excel_path is provided, prepare destination directory and clean old file
    if output_excel_path is not None:
        os.makedirs(os.path.dirname(output_excel_path), exist_ok=True)
        if os.path.exists(output_excel_path):
            try:
                os.remove(output_excel_path)
                logger.info(f"[Force i-Pulse] Deleted existing file to replace with fresh results: {output_excel_path}")
            except Exception as e:
                logger.warning(f"[Force i-Pulse] Could not delete existing file: {e}")
        legacy_alt_path = os.path.join(
            os.path.dirname(output_excel_path), f"Force_GPS_{clean_date}.xlsx"
        )
        if os.path.exists(legacy_alt_path):
            try:
                os.remove(legacy_alt_path)
                logger.info(f"[Force i-Pulse] Cleaned up legacy file: {legacy_alt_path}")
            except Exception:
                pass

    # Step 1: Navigate to Vehicle Daily Report
    nav_ok = await navigate_to_daily_report(page)
    if not nav_ok:
        logger.error("[Force i-Pulse] Navigation to Daily Report failed.")
        return pd.DataFrame()

    # Step 2: Set Date and Search
    search_ok = await set_report_date_and_search(page, yesterday_ymd)
    if not search_ok:
        logger.error("[Force i-Pulse] Search action failed.")
        return pd.DataFrame()

    # Step 3: Extract table data
    scraped_map = await extract_daily_report_data(page)
    logger.info(f"[Force i-Pulse] Scraped {len(scraped_map)} unique vehicles from portal.")

    # Step 4: Map against master vehicles DataFrame
    results = []
    for _, row in vehicles_df.iterrows():
        veh_no = str(row.get("Vehicle No", "")).strip()
        gps_vendor = str(row.get("GPS  Vendor", row.get("GPS Vendor", "Force i-Pulse"))).strip()
        str_corp = str(row.get("STR/Corporate", row.get("STR / Corporate", "Corporate"))).strip()

        if not veh_no:
            continue

        norm_v = normalize_vehicle_no(veh_no)
        # Check if scraped data contains this vehicle
        distance_km = scraped_map.get(norm_v, 0.0)

        record = {
            "Vehicle No": veh_no,
            "GPS Vendor": gps_vendor,
            "Date": clean_date,
            "Total Distance (km)": round(distance_km, 2),
            "STR/Corporate": str_corp,
        }

        results.append(record)
        logger.info(f"[Force i-Pulse] Mapped {veh_no} -> {distance_km} km")

    final_df = pd.DataFrame(results) if results else pd.DataFrame(columns=["Vehicle No", "GPS Vendor", "Date", "Total Distance (km)", "STR/Corporate"])

    # Save to Excel only if output_excel_path is provided
    if output_excel_path:
        try:
            final_df.to_excel(output_excel_path, index=False, engine="openpyxl")
            logger.info(f"[Force i-Pulse] [SUCCESS] Saved {len(final_df)} records to: {output_excel_path}")
        except Exception as e:
            logger.error(f"[Force i-Pulse] Failed to write Excel file: {e}")
    else:
        logger.info(f"[Force i-Pulse] [SUCCESS] Extracted {len(final_df)} records into DataFrame.")

    return final_df


# ─────────────────────────────────────────────────────────────────────────────
# Standalone Execution Entry Point
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    _app_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    _project_root = os.path.dirname(_app_dir)
    for _p in (_project_root, _app_dir):
        if _p not in sys.path:
            sys.path.insert(0, _p)

    from config import FORCE_IPULSE
    from main import get_yesterday_date_range, perform_login, load_vehicle_data

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-7s | %(message)s",
        datefmt="%H:%M:%S",
    )

    async def standalone_run():
        logger.info("=" * 60)
        logger.info("Standalone Force i-Pulse Automation Run")
        logger.info("=" * 60)

        df = load_vehicle_data(FORCE_IPULSE)
        dates = get_yesterday_date_range()
        yesterday_ymd = dates["yesterday_ymd"]

        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=False,
                slow_mo=100,
                args=["--start-maximized"],
            )
            context = await browser.new_context(no_viewport=True)
            page = await context.new_page()

            await perform_login(page, FORCE_IPULSE)
            await page.wait_for_timeout(3000)

            extracted_df = await run_force_automation(
                page=page,
                vehicles_df=df,
                yesterday_ymd=yesterday_ymd,
                vendor_config=FORCE_IPULSE,
            )

            logger.info("=" * 60)
            logger.info(f"Standalone extraction completed: {len(extracted_df)} records.")
            logger.info("Note: DB upsertion is deferred to main.py batch execution.")
            logger.info("Press Enter to close browser...")
            logger.info("=" * 60)
            await asyncio.get_event_loop().run_in_executor(None, input)
            await browser.close()

    asyncio.run(standalone_run())
