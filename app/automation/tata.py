"""
Tata Motors Fleet Edge Automation Module
========================================
Automation steps for https://fleetedge.home.tatamotors/auth/login :
1. Performs automated authentication including dynamic captcha retrieval.
2. Navigates to Playback view (clicks .playback-icon below search/Live CSS).
3. Changes Date & Time dropdown from 'Today' to 'Yesterday'.
4. Loops through vehicles from Tata_GPS.xlsx, selecting each from the vehicle dropdown.
5. Extracts the numeric distance value located above 'Total Kilometers'.
6. Saves results to app/Data/GPS_Distance/Tata_Distance_{date}.xlsx (deleting old if present).
7. Supports standalone execution (without DB upsert) and orchestrator execution via main.py.
"""

import asyncio
import logging
import os
import re
import sys
from datetime import datetime
from typing import Optional

import pandas as pd
from playwright.async_api import Page, async_playwright

logger = logging.getLogger("gps_automation.tata")


def normalize_vehicle_no(veh: str) -> str:
    """Normalize vehicle number by stripping non-alphanumeric characters and converting to upper case."""
    if not veh:
        return ""
    return re.sub(r"[^A-Za-z0-9]", "", str(veh)).upper()


def parse_distance_val(val: str) -> float:
    """Extract numeric distance from strings like '96.2KMs', '84.2 km', '0 KM', '-'."""
    if not val:
        return 0.0
    s = str(val).lower().replace("kms", "").replace("km", "").replace(",", "").strip()
    if s in ("-", "no data", "none", "nan", ""):
        return 0.0
    try:
        return float(s)
    except ValueError:
        match = re.search(r"(\d+(\.\d+)?)", s)
        if match:
            return float(match.group(1))
    return 0.0


async def perform_tata_login(page: Page, vendor_config) -> bool:
    """
    Perform specialized Angular reactive form login on Tata Fleet Edge with captcha extraction.
    """
    try:
        if "fms" in page.url:
            return True

        logger.info(f"[TM Fleet Edge] Navigating to {vendor_config.url}")
        await page.goto(vendor_config.url, wait_until="networkidle", timeout=60_000)
        await page.wait_for_timeout(3500)

        logger.info(f"[TM Fleet Edge] Submitting authentication for user: {vendor_config.username}")

        # Fill and submit form via Angular component
        await page.evaluate("""([user, pwd]) => {
            const el = document.querySelector("app-login") || document.querySelector("form");
            if (!el || !window.ng || !window.ng.getComponent) return false;
            const comp = window.ng.getComponent(el);
            if (!comp || !comp.loginForm) return false;

            comp.loginForm.controls.userName.setValue(String(user).trim());
            comp.loginForm.controls.password.setValue(String(pwd).trim());
            comp.loginForm.controls.mathCaptcha.setValue(String(comp.captchaAnswer).trim());
            if (comp.loginForm.controls.role) {
                comp.loginForm.controls.role.setValue("fe_connected");
            }
            comp.isVerifiedToken = true;
            comp.isVerifyDisabled = false;
            comp.loginForm.updateValueAndValidity();
            comp.login();
            return true;
        }""", [vendor_config.username, vendor_config.password])

        # Wait for redirect to dashboard
        logged_in = False
        for _ in range(20):
            await page.wait_for_timeout(1000)
            if "fms" in page.url or "track" in page.url:
                logged_in = True
                break

        if not logged_in:
            logger.error(f"[TM Fleet Edge] Redirect to dashboard timed out. Current URL: {page.url}")
            return False

        await page.wait_for_timeout(4000)
        logger.info("[TM Fleet Edge] [SUCCESS] Logged in to Fleet Edge dashboard.")

        # Dismiss any popup dialogs/overlays
        await page.keyboard.press("Escape")
        await page.evaluate("""() => {
            document.querySelectorAll(".p-dialog-mask, p-dynamicdialog").forEach(m => m.remove());
        }""")
        await page.wait_for_timeout(1000)
        return True

    except Exception as e:
        logger.error(f"[TM Fleet Edge] Login failed: {e}")
        return False


async def navigate_to_playback(page: Page) -> bool:
    """Click Playback icon on left navigation / header and wait for playback dropdowns."""
    try:
        logger.info("[TM Fleet Edge] Opening Playback view...")
        # Clear any popup overlays
        await page.keyboard.press("Escape")
        await page.evaluate("""() => {
            document.querySelectorAll(".p-dialog-mask, p-dynamicdialog").forEach(m => m.remove());
        }""")

        playback_btn = page.locator(".playback-icon, div:has-text('Playback')").first
        await playback_btn.click()

        # Wait for dropdowns (Vehicle & Date)
        await page.wait_for_selector(".p-dropdown, p-dropdown", timeout=15_000)
        await page.wait_for_timeout(2000)
        logger.info("[TM Fleet Edge] Reached Playback view successfully.")
        return True

    except Exception as e:
        logger.error(f"[TM Fleet Edge] Failed to navigate to Playback: {e}")
        return False


async def set_playback_date_to_yesterday(page: Page) -> bool:
    """Select 'Yesterday' in the Date & Time dropdown."""
    try:
        logger.info("[TM Fleet Edge] Changing Date dropdown to 'Yesterday'...")
        dropdowns = page.locator(".p-dropdown")
        count = await dropdowns.count()
        if count < 2:
            logger.warning("[TM Fleet Edge] Date dropdown not found.")
            return False

        # Date dropdown is the second dropdown (index 1)
        date_dd = dropdowns.nth(1)
        await date_dd.click()
        await page.wait_for_timeout(1000)

        yesterday_option = page.locator(".p-dropdown-item:has-text('Yesterday'), li:has-text('Yesterday')").first
        if await yesterday_option.count() > 0:
            await yesterday_option.click()
            await page.wait_for_timeout(3000)
            logger.info("[TM Fleet Edge] Successfully selected 'Yesterday'.")
            return True
        else:
            logger.warning("[TM Fleet Edge] 'Yesterday' option not found in dropdown list.")
            await page.keyboard.press("Escape")
            return False

    except Exception as e:
        logger.error(f"[TM Fleet Edge] Error setting date to Yesterday: {e}")
        return False


async def extract_vehicle_distance(page: Page, target_veh: str) -> float:
    """
    Select target vehicle from the vehicle dropdown and extract the distance above 'Total Kilometers'.
    """
    try:
        logger.info(f"[TM Fleet Edge] Selecting vehicle: {target_veh}...")
        veh_dd = page.locator(".p-dropdown").first
        await veh_dd.click()
        await page.wait_for_timeout(1000)

        norm_target = normalize_vehicle_no(target_veh)

        # Check options in dropdown
        clicked = False
        items = page.locator(".p-dropdown-panel li, .p-dropdown-item")
        item_count = await items.count()

        for i in range(item_count):
            txt = await items.nth(i).inner_text()
            if normalize_vehicle_no(txt) == norm_target:
                await items.nth(i).click()
                clicked = True
                break

        if not clicked:
            logger.warning(f"[TM Fleet Edge] Vehicle {target_veh} not available in dropdown list.")
            await page.keyboard.press("Escape")
            return 0.0

        # Wait for Summary card to load
        await page.wait_for_timeout(4000)

        # Extract numeric value above "Total Kilometers"
        raw_val = await page.evaluate("""() => {
            const all = Array.from(document.querySelectorAll("*"));
            for (const el of all) {
                const t = el.innerText ? el.innerText.trim() : '';
                if (t === "Total Kilometers") {
                    const parent = el.parentElement;
                    if (parent) {
                        const pText = parent.innerText.trim();
                        const lines = pText.split(/\\n+/).map(l => l.trim()).filter(l => l.length > 0);
                        const idx = lines.indexOf("Total Kilometers");
                        if (idx > 0) return lines[idx - 1];
                        if (lines.length > 1) return lines[0];
                    }
                }
            }
            return null;
        }""")

        dist_km = parse_distance_val(raw_val)
        logger.info(f"[TM Fleet Edge] Vehicle {target_veh} -> Raw: '{raw_val}' | Parsed: {dist_km} km")
        return round(dist_km, 2)

    except Exception as e:
        logger.error(f"[TM Fleet Edge] Error extracting distance for {target_veh}: {e}")
        return 0.0


async def run_tata_automation(
    page: Page,
    vehicles_df: pd.DataFrame,
    yesterday_ymd: str,
    vendor_config=None,
    output_excel_path: Optional[str] = None,
) -> pd.DataFrame:
    """
    Main orchestration routine for Tata Motors Fleet Edge:
    1. Ensure logged in and on Playback view.
    2. Set Date & Time dropdown to 'Yesterday'.
    3. Iterate through all vehicles from Tata_GPS.xlsx and extract Total Kilometers.
    4. Save results to Data/GPS_Distance/Tata_Distance_{date}.xlsx (replacing old file).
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
                logger.info(f"[TM Fleet Edge] Deleted existing file to replace with fresh results: {output_excel_path}")
            except Exception as e:
                logger.warning(f"[TM Fleet Edge] Could not delete existing file: {e}")

    # Check if we are already logged in or need to log in
    if "fms" not in page.url:
        if vendor_config:
            login_ok = await perform_tata_login(page, vendor_config)
            if not login_ok:
                logger.error("[TM Fleet Edge] Could not log in to Fleet Edge.")
                return pd.DataFrame()

    # Step 1: Navigate to Playback
    pb_ok = await navigate_to_playback(page)
    if not pb_ok:
        logger.error("[TM Fleet Edge] Failed to access Playback view.")
        return pd.DataFrame()

    # Step 2: Set Date to Yesterday
    await set_playback_date_to_yesterday(page)

    # Step 3: Loop through all vehicles
    results = []
    for _, row in vehicles_df.iterrows():
        veh_no = str(row.get("Vehicle No", "")).strip()
        gps_vendor = str(row.get("GPS  Vendor", row.get("GPS Vendor", "TM Fleet Edge"))).strip()
        str_corp = str(row.get("STR/Corporate", row.get("STR / Corporate", "Corporate"))).strip()

        if not veh_no:
            continue

        dist_km = await extract_vehicle_distance(page, target_veh=veh_no)

        record = {
            "Vehicle No": veh_no,
            "GPS Vendor": gps_vendor,
            "Date": clean_date,
            "Total Distance (km)": dist_km,
            "STR/Corporate": str_corp,
        }

        results.append(record)

    final_df = pd.DataFrame(results) if results else pd.DataFrame(columns=["Vehicle No", "GPS Vendor", "Date", "Total Distance (km)", "STR/Corporate"])

    # Save to Excel only if output_excel_path is provided
    if output_excel_path:
        try:
            final_df.to_excel(output_excel_path, index=False, engine="openpyxl")
            logger.info(f"[TM Fleet Edge] [SUCCESS] Saved {len(final_df)} records to: {output_excel_path}")
        except Exception as e:
            logger.error(f"[TM Fleet Edge] Failed to write Excel file: {e}")
    else:
        logger.info(f"[TM Fleet Edge] [SUCCESS] Extracted {len(final_df)} records into DataFrame.")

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

    from config import TATA_FLEET_EDGE
    from main import get_yesterday_date_range, load_vehicle_data

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-7s | %(message)s",
        datefmt="%H:%M:%S",
    )

    async def standalone_run():
        logger.info("=" * 60)
        logger.info("Standalone TM Fleet Edge (Tata) Automation Run")
        logger.info("=" * 60)

        df = load_vehicle_data(TATA_FLEET_EDGE)
        dates = get_yesterday_date_range()
        yesterday_ymd = dates["yesterday_ymd"]

        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=False,
                slow_mo=100,
                args=["--start-maximized"],
            )
            context = await browser.new_context(viewport={"width": 1366, "height": 768})
            page = await context.new_page()

            extracted_df = await run_tata_automation(
                page=page,
                vehicles_df=df,
                yesterday_ymd=yesterday_ymd,
                vendor_config=TATA_FLEET_EDGE,
            )

            logger.info("=" * 60)
            logger.info(f"Standalone extraction completed: {len(extracted_df)} records.")
            logger.info("Note: DB upsertion is deferred to main.py batch execution.")
            logger.info("Press Enter to close browser...")
            logger.info("=" * 60)
            await asyncio.get_event_loop().run_in_executor(None, input)
            await browser.close()

    asyncio.run(standalone_run())
