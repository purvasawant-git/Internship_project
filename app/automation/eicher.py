"""
My Eicher GPS Automation Module
===============================
Automation steps for https://www.myeicher.in/kam-portal/auth/login :
1. Performs authentication via mobile number and password on Angular SPA.
2. Clicks 'Our Services' dropdown on navigation bar.
3. Clicks 'Reports' under Fleet Monitoring.
4. Clicks 'Day Wise Report' tab.
5. Verifies 'Filter By' is Date and selects 'Yesterday' under Duration dropdown.
6. Clicks Submit button and waits for report table to render.
7. Extracts 'Vehicle No.' and 'Distance Travelled (Km)' column values.
8. Maps all vehicles from Eicher_GPS.xlsx to their respective distance values.
9. Saves results to app/Data/GPS_Distance/Eicher_Distance_{date}.xlsx (deleting old if present).
10. Supports standalone execution (without DB upsert) and orchestrator execution via main.py.
"""

import asyncio
import logging
import os
import re
import sys
from datetime import datetime
from typing import Dict, Optional

import pandas as pd
from playwright.async_api import Page, async_playwright

logger = logging.getLogger("gps_automation.eicher")


def normalize_vehicle_no(veh: str) -> str:
    """Normalize vehicle number by stripping non-alphanumeric characters and converting to upper case."""
    if not veh:
        return ""
    return re.sub(r"[^A-Za-z0-9]", "", str(veh)).upper()


def parse_distance_val(val: str) -> float:
    """Extract numeric distance from strings like '83', '84.2 km', '1,209', '-'."""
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


def _get_eicher_credentials() -> list[tuple[str, str]]:
    """
    Retrieve all available Eicher credential pairs from environment.
    Supports EICHER_USERNAME_1 / EICHER_PASSWORD_1, EICHER_USERNAME_2 / EICHER_PASSWORD_2,
    and falls back to EICHER_USERNAME / EICHER_PASSWORD.
    """
    creds = []
    # Check for numbered credentials (1, 2, 3...)
    idx = 1
    while True:
        u = os.getenv(f"EICHER_USERNAME_{idx}")
        p = os.getenv(f"EICHER_PASSWORD_{idx}")
        if u and p:
            creds.append((str(u).strip(), str(p).strip()))
            idx += 1
        else:
            break

    # If no numbered credentials found, fallback to default
    if not creds:
        u = os.getenv("EICHER_USERNAME")
        p = os.getenv("EICHER_PASSWORD")
        if u and p:
            creds.append((str(u).strip(), str(p).strip()))

    return creds


async def perform_eicher_login(page: Page, vendor_config, username: Optional[str] = None, password: Optional[str] = None) -> bool:
    """
    Perform 2-step authentication (Mobile Number -> Proceed -> Password -> Login) on My Eicher portal.
    """
    user = username or (vendor_config.username if vendor_config else None) or os.getenv("EICHER_USERNAME_1") or os.getenv("EICHER_USERNAME")
    pwd = password or (vendor_config.password if vendor_config else None) or os.getenv("EICHER_PASSWORD_1") or os.getenv("EICHER_PASSWORD")
    login_url = (vendor_config.url if vendor_config else None) or os.getenv("EICHER_URL", "https://www.myeicher.in/kam-portal/auth/login")

    try:
        # Check if already authenticated on dashboard
        if ("landing-page" in page.url or "home" in page.url or "reports" in page.url) and "/auth/login" not in page.url:
            logger.info(f"[My Eicher] Already authenticated on {page.url} for user {user}")
            return True

        logger.info(f"[My Eicher] Navigating to {login_url}")
        await page.goto(login_url, wait_until="domcontentloaded", timeout=60_000)
        await page.wait_for_timeout(3000)

        # If redirected to dashboard directly
        if ("landing-page" in page.url or "home" in page.url or "reports" in page.url) and "/auth/login" not in page.url:
            logger.info(f"[My Eicher] Session active, redirected to dashboard: {page.url}")
            return True

        # Step 1: Mobile number
        logger.info(f"[My Eicher] Submitting mobile number: {user}")
        mobile_input = page.locator("#mobile, input[placeholder*='mobile'], input[type='tel']").first
        await mobile_input.wait_for(state="visible", timeout=20_000)
        await mobile_input.click()
        await mobile_input.fill(str(user).strip())
        await page.wait_for_timeout(1000)

        proceed_btn = page.locator("button:has-text('PROCEED'), button[type='submit']:has-text('PROCEED')").first
        await proceed_btn.click()
        logger.info("[My Eicher] Clicked PROCEED. Waiting for password field...")

        # Step 2: Password
        pwd_input = page.locator("#pwd, input[type='password']").first
        await pwd_input.wait_for(state="visible", timeout=20_000)
        await pwd_input.click()
        await pwd_input.fill(str(pwd).strip())
        await page.wait_for_timeout(1000)

        login_btn = page.locator("button:has-text('LOGIN'), button[type='submit']:has-text('LOGIN')").first
        await login_btn.click()
        logger.info("[My Eicher] Clicked LOGIN. Waiting for dashboard...")

        # Wait for redirect to dashboard
        logged_in = False
        for _ in range(25):
            await page.wait_for_timeout(1000)
            if "landing-page" in page.url or "home" in page.url or "reports" in page.url:
                logged_in = True
                break

        if not logged_in:
            logger.error(f"[My Eicher] Redirect to dashboard timed out. Current URL: {page.url}")
            return False

        await page.wait_for_timeout(4000)
        logger.info(f"[My Eicher] [SUCCESS] Logged in with user: {user}")
        return True

    except Exception as e:
        logger.error(f"[My Eicher] Login failed for {user}: {e}")
        return False


async def perform_eicher_logout(page: Page) -> bool:
    """
    Log out from My Eicher portal:
    1. Click user/profile dropdown arrow on extreme right in the navigation bar.
    2. Click 'Logout'.
    3. Wait for login page to load.
    4. If logout menu not found or redirected poorly, clear storage and navigate to login.
    """
    login_url = os.getenv("EICHER_URL", "https://www.myeicher.in/kam-portal/auth/login")

    try:
        logger.info("[My Eicher] Logging out: Locating user profile / dropdown on navigation bar...")

        # Bring page to top
        await page.evaluate("window.scrollTo(0, 0)")
        await page.wait_for_timeout(1000)

        # 1. Try clicking the profile dropdown arrow in header / navbar
        clicked_dropdown = False

        # CSS candidates for top-right profile/account icon or dropdown trigger
        dropdown_selectors = [
            "mat-toolbar .mat-menu-trigger",
            "header .mat-menu-trigger",
            ".header .mat-menu-trigger",
            ".navbar .mat-menu-trigger",
            "header button.mat-icon-button",
            "mat-toolbar button.mat-icon-button",
            ".user-profile",
            ".profile-dropdown",
            "mat-icon:has-text('account_circle')",
            "mat-icon:has-text('arrow_drop_down')",
            "mat-icon:has-text('keyboard_arrow_down')",
            "mat-icon:has-text('expand_more')",
            "mat-icon:has-text('person')",
        ]

        for sel in dropdown_selectors:
            loc = page.locator(sel).last
            if await loc.count() > 0 and await loc.is_visible():
                try:
                    await loc.click(timeout=3000)
                    clicked_dropdown = True
                    logger.info(f"[My Eicher] Clicked profile dropdown trigger via: {sel}")
                    await page.wait_for_timeout(1500)
                    break
                except Exception:
                    pass

        # If not clicked via Playwright, try JS click on the rightmost element in header
        if not clicked_dropdown:
            clicked_dropdown = await page.evaluate("""() => {
                const header = document.querySelector('header, .navbar, .header, mat-toolbar, .mat-toolbar');
                if (!header) return false;
                
                // Find all clickable elements in header
                const items = Array.from(header.querySelectorAll('button, a, [aria-haspopup], mat-icon, .mat-menu-trigger'));
                if (!items.length) return false;

                // Sort items by horizontal X position (left to right) and pick the rightmost visible one
                const visible = items.filter(el => {
                    const rect = el.getBoundingClientRect();
                    return rect.width > 0 && rect.height > 0 && window.getComputedStyle(el).display !== 'none';
                });

                if (!visible.length) return false;
                visible.sort((a, b) => b.getBoundingClientRect().right - a.getBoundingClientRect().right);
                
                // Click the rightmost visible header element
                visible[0].click();
                return true;
            }""")
            if clicked_dropdown:
                logger.info("[My Eicher] Clicked rightmost header element via JS.")
            await page.wait_for_timeout(1500)

        # 2. Click 'Logout' from the opened menu / overlay
        logger.info("[My Eicher] Clicking 'Logout' option...")
        logout_selectors = [
            ".mat-menu-panel button:has-text('Logout')",
            ".mat-menu-panel a:has-text('Logout')",
            ".mat-menu-content button:has-text('Logout')",
            ".mat-menu-item:has-text('Logout')",
            "button:has-text('Logout')",
            "a:has-text('Logout')",
            ".mat-menu-item:has-text('LOGOUT')",
            "button:has-text('LOGOUT')",
            "a:has-text('LOGOUT')",
            "span:has-text('Logout')",
        ]

        clicked_logout = False
        for l_sel in logout_selectors:
            loc = page.locator(l_sel).first
            if await loc.count() > 0 and await loc.is_visible():
                try:
                    await loc.click(timeout=3000)
                    clicked_logout = True
                    logger.info(f"[My Eicher] Clicked Logout button via: {l_sel}")
                    break
                except Exception:
                    pass

        if not clicked_logout:
            # Fallback JS search and click on any visible element with text 'Logout'
            clicked_logout = await page.evaluate("""() => {
                const all = Array.from(document.querySelectorAll('.cdk-overlay-container *, .mat-menu-panel *, button, a, span, div, li'));
                const match = all.find(el => {
                    const txt = (el.innerText || el.textContent || '').trim().toLowerCase();
                    return txt === 'logout' || txt === 'sign out' || txt === 'log out';
                });
                if (match) {
                    match.click();
                    return true;
                }
                return false;
            }""")
            if clicked_logout:
                logger.info("[My Eicher] Clicked Logout element via JS overlay search.")

        # 3. Wait for redirect or check for login page
        logger.info("[My Eicher] Waiting for login page to appear...")
        logged_out = False
        for _ in range(15):
            await page.wait_for_timeout(1000)
            if "auth/login" in page.url or "login" in page.url:
                if await page.locator("#mobile, input[placeholder*='mobile'], input[type='tel']").count() > 0:
                    logged_out = True
                    break

        # 4. If not logged out automatically, clear storage/cookies and force navigate to login URL
        if not logged_out:
            logger.warning("[My Eicher] Portal did not navigate to login page automatically. Clearing session and navigating to login URL...")
            try:
                await page.evaluate("""() => {
                    localStorage.clear();
                    sessionStorage.clear();
                }""")
            except Exception:
                pass
            await page.context.clear_cookies()
            await page.goto(login_url, wait_until="domcontentloaded", timeout=60_000)
            await page.wait_for_timeout(4000)

        # Confirm mobile input is visible and ready
        try:
            mobile_input = page.locator("#mobile, input[placeholder*='mobile'], input[type='tel']").first
            await mobile_input.wait_for(state="visible", timeout=25_000)
            logger.info("[My Eicher] [SUCCESS] Logged out successfully. Login form is ready for next account.")
            return True
        except Exception:
            logger.warning("[My Eicher] Mobile input not yet visible after logout, attempting reload...")
            await page.goto(login_url, wait_until="domcontentloaded", timeout=60_000)
            await page.wait_for_timeout(4000)
            mobile_input = page.locator("#mobile, input[placeholder*='mobile'], input[type='tel']").first
            await mobile_input.wait_for(state="visible", timeout=25_000)
            return True

    except Exception as e:
        logger.error(f"[My Eicher] Error in perform_eicher_logout: {e}. Forcing navigation to login URL...")
        try:
            try:
                await page.evaluate("() => { localStorage.clear(); sessionStorage.clear(); }")
            except Exception:
                pass
            await page.context.clear_cookies()
            await page.goto(login_url, wait_until="domcontentloaded", timeout=60_000)
            await page.wait_for_timeout(4000)
            mobile_input = page.locator("#mobile, input[placeholder*='mobile'], input[type='tel']").first
            await mobile_input.wait_for(state="visible", timeout=25_000)
            return True
        except Exception as e2:
            logger.error(f"[My Eicher] Emergency recovery failed: {e2}")
            return False


async def navigate_to_day_wise_report(page: Page) -> bool:
    """
    Navigate to Reports -> Day Wise Report via 'Our Services' dropdown menu.
    """
    try:
        logger.info("[My Eicher] Opening 'Our Services' dropdown...")
        our_services = page.locator(
            "button:has-text('Our Services'), span:has-text('Our Services'), .dropbtn:has-text('Our Services')"
        ).first
        await our_services.wait_for(state="visible", timeout=20_000)
        await our_services.click()
        await page.wait_for_timeout(2000)

        logger.info("[My Eicher] Clicking 'Reports' under Fleet Monitoring...")
        reports_link = page.locator("a:has-text('Reports')").first
        await reports_link.wait_for(state="visible", timeout=15_000)
        await reports_link.click()
        await page.wait_for_timeout(4000)

        logger.info("[My Eicher] Clicking 'Day Wise Report' tab...")
        day_wise_tab = page.locator("a:has-text('Day Wise Report'), .mat-tab-link:has-text('Day Wise')").first
        await day_wise_tab.wait_for(state="visible", timeout=15_000)
        await day_wise_tab.click()
        await page.wait_for_timeout(3000)

        logger.info("[My Eicher] Reached Day Wise Report view successfully.")
        return True

    except Exception as e:
        logger.error(f"[My Eicher] Failed navigating to Day Wise Report: {e}")
        return False


async def select_duration_yesterday(page: Page) -> bool:
    """
    Select 'Yesterday' in the Duration dropdown and click Submit.
    """
    try:
        logger.info("[My Eicher] Opening Duration dropdown...")
        duration_select = page.locator(
            "mat-form-field:has-text('Duration') mat-select, "
            "mat-select[placeholder*='Duration'], "
            "mat-select:has-text('Last 7 Days'), "
            "mat-select:has-text('Today'), "
            "mat-select:has-text('Yesterday')"
        ).first
        await duration_select.wait_for(state="visible", timeout=15_000)
        await duration_select.click()
        await page.wait_for_timeout(1000)

        logger.info("[My Eicher] Selecting 'Yesterday' option...")
        yesterday_option = page.locator("mat-option:has-text('Yesterday'), .mat-option:has-text('Yesterday')").first
        await yesterday_option.wait_for(state="visible", timeout=10_000)
        await yesterday_option.click()
        await page.wait_for_timeout(1500)

        logger.info("[My Eicher] Clicking Submit button...")
        submit_btn = page.locator("button.submit-filter-button, button:has-text('Submit')").first
        await submit_btn.click()
        await page.wait_for_timeout(6000)

        # Wait for loading overlay if present
        try:
            await page.wait_for_selector(".mat-progress-spinner, .spinner, .loader", state="hidden", timeout=15_000)
        except Exception:
            pass

        logger.info("[My Eicher] Report query submitted successfully.")
        return True

    except Exception as e:
        logger.error(f"[My Eicher] Error setting duration to Yesterday: {e}")
        return False


async def extract_day_wise_table(page: Page) -> Dict[str, float]:
    """
    Extract Vehicle No and Distance Travelled (Km) from all rows in the Day Wise Report table.
    Returns a dictionary mapping normalized_vehicle_no -> distance_km.
    """
    scraped_map: Dict[str, float] = {}
    try:
        logger.info("[My Eicher] Extracting table data...")
        await page.wait_for_selector("mat-table, table, mat-row, tbody tr", timeout=20_000)
        await page.wait_for_timeout(2000)

        page_num = 1
        while True:
            table_info = await page.evaluate("""() => {
                const headerEls = Array.from(document.querySelectorAll("mat-header-cell, th, .mat-header-cell"));
                const headers = headerEls.map(h => (h.innerText || '').trim().toLowerCase().replace(/\\s+/g, ' '));
                
                let vIdx = -1;
                let dIdx = -1;
                
                for (let i = 0; i < headers.length; i++) {
                    const h = headers[i];
                    if (vIdx === -1 && (h.includes("vehicle") || h.includes("reg"))) {
                        vIdx = i;
                    }
                    if (dIdx === -1 && (h.includes("distance travelled") || (h.includes("distance") && !h.includes("odometer")) || h === "travelled (km)" || h === "distance (km)")) {
                        dIdx = i;
                    }
                }
                
                if (vIdx === -1) vIdx = 0;
                if (dIdx === -1) dIdx = 4;
                
                const rowEls = Array.from(document.querySelectorAll("mat-row, tbody tr, .mat-row"));
                const rows = [];
                for (const r of rowEls) {
                    const cells = Array.from(r.querySelectorAll("mat-cell, td, .mat-cell")).map(c => (c.innerText || '').trim().replace(/\\s+/g, ' '));
                    if (cells.length > Math.max(vIdx, dIdx)) {
                        rows.push({
                            veh: cells[vIdx],
                            dist: cells[dIdx]
                        });
                    }
                }
                
                return {
                    vIdx: vIdx,
                    dIdx: dIdx,
                    rows: rows
                };
            }""")

            rows = table_info.get("rows", [])
            logger.info(f"[My Eicher] Page {page_num}: Extracted {len(rows)} rows (Vehicle Col: {table_info.get('vIdx')}, Dist Col: {table_info.get('dIdx')})")

            for r in rows:
                v_raw = r.get("veh", "")
                d_raw = r.get("dist", "")
                norm_v = normalize_vehicle_no(v_raw)
                dist_km = parse_distance_val(d_raw)
                if norm_v:
                    scraped_map[norm_v] = round(dist_km, 2)

            # Check next page button in paginator
            next_btn = page.locator("button[aria-label='Next page']:not([disabled]), .mat-paginator-navigation-next:not([disabled])").first
            if await next_btn.count() > 0 and await next_btn.is_visible():
                await next_btn.click()
                page_num += 1
                await page.wait_for_timeout(3000)
            else:
                break

        logger.info(f"[My Eicher] [COMPLETE] Scraped {len(scraped_map)} unique vehicle records from current account.")
        return scraped_map

    except Exception as e:
        logger.error(f"[My Eicher] Error extracting table data: {e}")
        return scraped_map


async def run_eicher_automation(
    page: Page,
    vehicles_df: pd.DataFrame,
    yesterday_ymd: str,
    vendor_config=None,
    output_excel_path: Optional[str] = None,
) -> pd.DataFrame:
    """
    Main orchestration routine for My Eicher with Multi-Account Support:
    1. Retrieve all account credentials (EICHER_USERNAME_1, EICHER_USERNAME_2, etc.).
    2. For each account:
       a. Login with account credentials.
       b. Navigate to 'Day Wise Report'.
       c. Select Duration as 'Yesterday' and click Submit.
       d. Extract table data (Vehicle No & Distance).
       e. If more accounts exist and unmapped vehicles remain:
          - Click dropdown arrow on extreme right in navbar -> click Logout -> wait for login page.
    3. Merge extracted data across all accounts.
    4. Map against master vehicle list from Eicher_GPS.xlsx.
    5. Save results to app/Data/GPS_Distance/Eicher_Distance_{date}.xlsx.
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
                logger.info(f"[My Eicher] Deleted existing file to replace with fresh results: {output_excel_path}")
            except Exception as e:
                logger.warning(f"[My Eicher] Could not delete existing file: {e}")

    # Build list of normalized target vehicle numbers from vehicles_df
    target_vehicles: set[str] = set()
    for _, row in vehicles_df.iterrows():
        v = normalize_vehicle_no(str(row.get("Vehicle No", "")).strip())
        if v:
            target_vehicles.add(v)

    # Retrieve all credential pairs (e.g. account 1, account 2)
    accounts = _get_eicher_credentials()
    if not accounts:
        # Fallback to vendor_config if passed
        if vendor_config and vendor_config.username and vendor_config.password:
            accounts = [(str(vendor_config.username).strip(), str(vendor_config.password).strip())]

    logger.info(f"[My Eicher] Found {len(accounts)} account(s) for extraction: {[acc[0] for acc in accounts]}")

    all_scraped_map: Dict[str, float] = {}

    for acc_idx, (uname, pwd) in enumerate(accounts, start=1):
        logger.info("=" * 60)
        logger.info(f"[My Eicher] Starting extraction for Account {acc_idx}/{len(accounts)}: {uname}")
        logger.info("=" * 60)

        # Login with current account credentials
        login_ok = await perform_eicher_login(page, vendor_config, username=uname, password=pwd)
        if not login_ok:
            logger.error(f"[My Eicher] Skipping Account {acc_idx} ({uname}) due to login failure.")
            continue

        # Step 1: Navigate to Day Wise Report
        nav_ok = await navigate_to_day_wise_report(page)
        if not nav_ok:
            logger.error(f"[My Eicher] Failed to navigate to Day Wise Report on Account {acc_idx}.")
        else:
            # Step 2: Set Duration to Yesterday and Submit
            sel_ok = await select_duration_yesterday(page)
            if not sel_ok:
                logger.error(f"[My Eicher] Failed to select Duration on Account {acc_idx}.")
            else:
                # Step 3: Extract table data
                acc_scraped = await extract_day_wise_table(page)
                for veh_k, dist_v in acc_scraped.items():
                    # If already extracted with > 0 km, keep; otherwise update
                    if veh_k not in all_scraped_map or (all_scraped_map[veh_k] == 0.0 and dist_v > 0.0):
                        all_scraped_map[veh_k] = dist_v

                logger.info(f"[My Eicher] Total accumulated records so far: {len(all_scraped_map)}")

        # Check if all target vehicles from Excel have been extracted
        missing_vehicles = target_vehicles - set(all_scraped_map.keys())
        logger.info(f"[My Eicher] Remaining target vehicles to find: {len(missing_vehicles)} / {len(target_vehicles)}")

        # If more accounts exist and unmapped vehicles remain (or more accounts to process):
        if acc_idx < len(accounts):
            if len(missing_vehicles) == 0:
                logger.info("[My Eicher] All target vehicles already found across processed account(s). Skipping remaining accounts.")
                break

            logger.info(f"[My Eicher] Switching from Account {acc_idx} ({uname}) to next account...")
            logout_ok = await perform_eicher_logout(page)
            if not logout_ok:
                logger.warning(f"[My Eicher] Logout may have encountered an issue, proceeding to next login anyway.")

    # Step 4: Map against master vehicle list from vehicles_df
    results = []
    for _, row in vehicles_df.iterrows():
        veh_no = str(row.get("Vehicle No", "")).strip()
        gps_vendor = str(row.get("GPS  Vendor", row.get("GPS Vendor", "My Eicher"))).strip()
        str_corp = str(row.get("STR/Corporate", row.get("STR / Corporate", "Corporate"))).strip()

        if not veh_no:
            continue

        norm_veh = normalize_vehicle_no(veh_no)
        dist_km = all_scraped_map.get(norm_veh, 0.0)

        record = {
            "Vehicle No": veh_no,
            "GPS Vendor": gps_vendor,
            "Date": clean_date,
            "Total Distance (km)": dist_km,
            "STR/Corporate": str_corp,
        }

        results.append(record)
        logger.info(f"[My Eicher] Mapped {veh_no} -> {dist_km} km")

    final_df = pd.DataFrame(results) if results else pd.DataFrame(columns=["Vehicle No", "GPS Vendor", "Date", "Total Distance (km)", "STR/Corporate"])

    # Save to Excel only if output_excel_path is provided
    if output_excel_path:
        try:
            final_df.to_excel(output_excel_path, index=False, engine="openpyxl")
            logger.info(f"[My Eicher] [SUCCESS] Saved {len(final_df)} records to: {output_excel_path}")
        except Exception as e:
            logger.error(f"[My Eicher] Failed to write Excel file: {e}")
    else:
        logger.info(f"[My Eicher] [SUCCESS] Extracted {len(final_df)} records into DataFrame.")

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

    from config import MY_EICHER
    from main import get_yesterday_date_range, load_vehicle_data

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-7s | %(message)s",
        datefmt="%H:%M:%S",
    )

    async def standalone_run():
        logger.info("=" * 60)
        logger.info("Standalone My Eicher Automation Run (Multi-Account)")
        logger.info("=" * 60)

        df = load_vehicle_data(MY_EICHER)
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

            extracted_df = await run_eicher_automation(
                page=page,
                vehicles_df=df,
                yesterday_ymd=yesterday_ymd,
                vendor_config=MY_EICHER,
            )

            logger.info("=" * 60)
            logger.info(f"Standalone extraction completed: {len(extracted_df)} records.")
            logger.info("Note: DB upsertion is deferred to main.py batch execution.")
            logger.info("Press Enter to close browser...")
            logger.info("=" * 60)
            await asyncio.get_event_loop().run_in_executor(None, input)
            await browser.close()

    asyncio.run(standalone_run())
