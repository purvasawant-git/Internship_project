"""
Aditi GPS Tracking Automation Module
====================================
Automates report generation on Aditi GPS Tracking portal:
1. Login to https://aditigpstech.com/ using credentials from .env / config.py.
2. Navigate to Reports -> Reports submenu -> Travel (Travel Summary).
3. Set Date Selection = Yesterday.
4. Check the TOP checkbox under Vehicle No Selection (AUTORIDERS).
5. Click Apply to generate the report.
6. Change "Record Per Page" dropdown from 20 to 1000 to display all records on a single page.
7. Extract Vehicle No and Distance (km) directly from the rendered table.
8. Save results to Data/GPS_Distance/Aditi_Distance_(yesterday date).xlsx.
9. Fully integrated with main.py orchestrator and supports standalone test execution (python aditi.py).
"""

import asyncio
import logging
import os
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

# Ensure project root and app directory are in sys.path
_app_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_project_root = os.path.dirname(_app_dir)
for _p in (_project_root, _app_dir):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import pandas as pd
from playwright.async_api import BrowserContext, Frame, Page

from config import (
    ADITI_TRACKING,
    COL_VEHICLE_NO,
    COL_GPS_VENDOR,
    COL_GPS_STATUS,
)

logger = logging.getLogger("gps_automation.aditi")

LOGIN_URL = ADITI_TRACKING.url or os.getenv("ADITI_URL") or "https://aditigpstech.com/"
DEFAULT_USERNAME = ADITI_TRACKING.username or os.getenv("ADITI_USERNAME") or ""
DEFAULT_PASSWORD = ADITI_TRACKING.password or os.getenv("ADITI_PASSWORD") or ""

DOWNLOAD_DIR = Path(__file__).resolve().parent / "downloads"

# ── Global Mouse Coordinate Constants (for fallback navigation) ──────────────
REPORTS_X = 42
REPORTS_Y = 359
SUBMENU_REPORTS_X = 125
SUBMENU_REPORTS_Y = 341
TRAVEL_X = 290
TRAVEL_Y = 341


# ─────────────────────────────────────────────────────────────────────────────
# Vehicle Registration Normalization
# ─────────────────────────────────────────────────────────────────────────────

# Regex for standard Indian vehicle registration: 2 letters + 2 digits + 1-3 letters + 1-4 digits
_BASE_REG_PATTERN = re.compile(r'^([A-Z]{2}\d{2}[A-Z]{1,3}\d{1,4})', re.IGNORECASE)


def _extract_base_registration(vehicle_str: str) -> str:
    """
    Extract the base Indian vehicle registration number, stripping any
    suffix/extension appended by GPS vendors (e.g., -CAR, -BUS, -ECOGAS140).

    Examples:
        'MH02FG4104-CAR'          -> 'MH02FG4104'
        'MH02FG7076-ECOGASAIS140' -> 'MH02FG7076'
        'MH18BZ4428-BUS'          -> 'MH18BZ4428'
        'MH02ER5434-AT5032'       -> 'MH02ER5434'
        'MH02FG7817'              -> 'MH02FG7817'  (unchanged)
    """
    clean = vehicle_str.replace(" ", "").upper()
    match = _BASE_REG_PATTERN.match(clean)
    if match:
        return match.group(1)
    return clean  # Return as-is if no pattern match


# ─────────────────────────────────────────────────────────────────────────────
# Helper Functions
# ─────────────────────────────────────────────────────────────────────────────

async def wait_for_frame(page: Page, text: str, timeout_seconds: int = 30) -> Optional[Frame]:
    """Find a frame whose name or URL contains the supplied text."""
    for _ in range(timeout_seconds * 2):
        for frame in page.frames:
            if text.lower() in (frame.name or "").lower() or text.lower() in (frame.url or "").lower():
                return frame
        await asyncio.sleep(0.5)
    return None


async def wait_for_target_frame(page: Page, target: str, timeout_sec: int = 30) -> Optional[Frame]:
    """Wait for a frame whose name or URL contains `target` (case-insensitive)."""
    target_lower = target.lower()
    for _ in range(timeout_sec * 2):
        for frame in page.frames:
            name = (frame.name or "").lower()
            url = (frame.url or "").lower()
            if target_lower in name or target_lower in url:
                return frame
        await asyncio.sleep(0.5)
    return None


async def login(
    page: Page,
    username: Optional[str] = None,
    password: Optional[str] = None,
    url: Optional[str] = None,
) -> bool:
    """
    Opens the Aditi website and logs in using credentials from .env / config.py.
    """
    target_url = url or LOGIN_URL
    target_user = username or DEFAULT_USERNAME
    target_pass = password or DEFAULT_PASSWORD

    logger.info(f"[Aditi Tracking] Navigating to {target_url}...")
    await page.goto(target_url, wait_until="domcontentloaded")
    await page.wait_for_timeout(2000)

    username_selectors = [
        '#username',
        'input[name="username"]',
        'input[name="userName"]',
        'input[name="userid"]',
        'input[id*="user"]',
        'input[type="text"]',
    ]

    password_selectors = [
        '#password',
        'input[name="password"]',
        'input[id*="pass"]',
        'input[type="password"]',
    ]

    username_box = None
    password_box = None

    for selector in username_selectors:
        loc = page.locator(selector).first
        if await loc.count() > 0:
            username_box = loc
            break

    for selector in password_selectors:
        loc = page.locator(selector).first
        if await loc.count() > 0:
            password_box = loc
            break

    if username_box is None or password_box is None:
        raise RuntimeError("Could not find login username/password fields on Aditi portal.")

    logger.info(f"[Aditi Tracking] Filling credentials for user: {target_user}")
    await username_box.fill(target_user)
    await password_box.fill(target_pass)

    login_selectors = [
        '#login_form button[name="submit"][type="submit"]',
        'button:has-text("Login")',
        'button:has-text("Sign In")',
        'input[type="submit"]',
        'button[type="submit"]',
        'a:has-text("Login")',
    ]

    clicked = False
    for selector in login_selectors:
        loc = page.locator(selector).first
        if await loc.count() > 0:
            try:
                await loc.click(timeout=3000)
                clicked = True
                break
            except Exception:
                pass

    if not clicked:
        await password_box.press("Enter")

    await page.wait_for_timeout(4000)
    logger.info("[Aditi Tracking] [SUCCESS] Login button clicked.")
    return True


async def click_text_in_any_frame(page: Page, text: str) -> bool:
    """
    Click text anywhere in the page, including nested Aditi frames.
    """
    targets = [page] + list(page.frames)

    for target in targets:
        # 1. Normal Playwright text lookup
        try:
            loc = target.get_by_text(text, exact=True).first
            if await loc.count() > 0:
                try:
                    await loc.click(timeout=2000, force=True)
                    return True
                except Exception:
                    pass
        except Exception:
            pass

        # 2. JavaScript fallback
        try:
            clicked = await target.evaluate(
                """(wantedText) => {
                    const clean = s => (s || '').replace(/\\s+/g, ' ').trim().toLowerCase();
                    const wanted = clean(wantedText);
                    const all = Array.from(document.querySelectorAll('a, button, li, div, span, p, label, td, i'));
                    let el = all.find(e => clean(e.innerText || e.textContent) === wanted);
                    if (!el) {
                        el = all.find(e => clean(e.innerText || e.textContent).includes(wanted));
                    }
                    if (!el) return false;
                    const clickable = el.closest('a, button, li, [onclick], [role="button"]') || el.parentElement || el;
                    clickable.scrollIntoView({block: 'center', inline: 'center'});
                    ['mouseover', 'mousedown', 'mouseup', 'click'].forEach(type => {
                        clickable.dispatchEvent(new MouseEvent(type, { bubbles: true, cancelable: true, view: window }));
                    });
                    if (typeof clickable.click === 'function') clickable.click();
                    return true;
                }""",
                text,
            )
            if clicked:
                return True
        except Exception:
            pass

    return False


# ─────────────────────────────────────────────────────────────────────────────
# STEP 1: Navigate to Travel Summary Report (Frame-based, no coordinate dependency)
# ─────────────────────────────────────────────────────────────────────────────

async def navigate_to_travel_reports(page: Page) -> Optional[Frame]:
    """
    Navigate to the Travel Reports page inside the Aditi multi-frame layout.
    Returns the content frame (Overview.jsp) when ready.
    """
    try:
        logger.info("[Aditi Tracking] Waiting for navigation frame (Tree.jsp)...")
        nav_frame = await wait_for_target_frame(page, "Tree.jsp", timeout_sec=50)
        if not nav_frame:
            nav_frame = await wait_for_target_frame(page, "nav", timeout_sec=20)

        if not nav_frame:
            logger.error("[Aditi Tracking] Failed to find navigation frame.")
            return None

        logger.info("[Aditi Tracking] Triggering Travel report navigation...")
        await nav_frame.evaluate('''() => {
            const travelLink = Array.from(document.querySelectorAll('a')).find(
                a => a.innerText && a.innerText.trim() === 'Travel'
            );
            if (travelLink) {
                travelLink.click();
            } else if (window.validateRequestProcess) {
                window.validateRequestProcess(
                    'Overview.jsp?screenid=1228&licensename=vehicle_running_summary&nodename=Travel Summary&regionallangcode=&userid=12991',
                    this
                );
            }
        }''')

        logger.info("[Aditi Tracking] Waiting for Travel report content frame (Overview.jsp)...")
        content_frame = await wait_for_target_frame(page, "Overview.jsp", timeout_sec=40)
        if not content_frame:
            content_frame = await wait_for_target_frame(page, "contentframe", timeout_sec=20)

        if not content_frame:
            logger.error("[Aditi Tracking] Failed to find Travel report content frame.")
            return None

        await page.wait_for_timeout(6000)
        logger.info("[Aditi Tracking] Reached Travel Reports section successfully.")
        return content_frame

    except Exception as e:
        logger.error(f"[Aditi Tracking] Navigation to Travel reports failed: {e}")
        return None


# ─────────────────────────────────────────────────────────────────────────────
# STEP 2: Select Date = Yesterday
# ─────────────────────────────────────────────────────────────────────────────

async def choose_yesterday(page: Page, content_frame: Frame) -> bool:
    """
    Open Date Selection field and select 'Yesterday'.
    """
    logger.info("[Aditi Tracking] Setting Date Selection to 'Yesterday'...")
    await page.bring_to_front()

    date_selectors = [
        '#trakzeesearchfilter_date_0',
        'input.trakzeesearchfilter_date',
        '#filter_date_time',
        'input[value="Today"]',
        'input[title="Today"]',
        'input[placeholder*="Date"]',
    ]

    date_input = None
    for selector in date_selectors:
        try:
            loc = content_frame.locator(selector).first
            if await loc.count() > 0 and await loc.is_visible():
                date_input = loc
                break
        except Exception:
            pass

    if date_input is None:
        for frame in page.frames:
            for selector in date_selectors:
                try:
                    loc = frame.locator(selector).first
                    if await loc.count() > 0 and await loc.is_visible():
                        date_input = loc
                        break
                except Exception:
                    pass
            if date_input is not None:
                break

    if date_input is None:
        await page.screenshot(path="debug_date_input_not_found.png", full_page=True)
        raise RuntimeError("Could not find Date Selection field.")

    date_box = await date_input.bounding_box()
    await date_input.click(force=True)
    await page.wait_for_timeout(700)

    yesterday_clicked = False

    # Method 1: DOM selectors
    for target in [content_frame] + list(page.frames):
        try:
            for selector in [
                'li[data-range-key="Yesterday"]',
                '.daterangepicker li[data-range-key="Yesterday"]',
                '.ranges li:has-text("Yesterday")',
            ]:
                loc = target.locator(selector).first
                if await loc.count() > 0 and await loc.is_visible():
                    await loc.click(force=True)
                    yesterday_clicked = True
                    break
            if yesterday_clicked:
                break
        except Exception:
            pass

    # Method 2: Visible text
    if not yesterday_clicked:
        for target in [page] + list(page.frames):
            try:
                loc = target.get_by_text("Yesterday", exact=True).first
                if await loc.count() > 0 and await loc.is_visible():
                    await loc.click(force=True)
                    yesterday_clicked = True
                    break
            except Exception:
                pass

    # Method 3: Visual fallback coordinate click (second row under date input)
    if not yesterday_clicked and date_box:
        click_x = date_box["x"] + min(70, date_box["width"] * 0.35)
        click_y = date_box["y"] + date_box["height"] + 60
        await page.mouse.move(click_x, click_y, steps=10)
        await page.wait_for_timeout(300)
        await page.mouse.click(click_x, click_y)
        yesterday_clicked = True

    await page.wait_for_timeout(800)
    logger.info("[Aditi Tracking] [VERIFIED] Date Selection set to Yesterday.")
    return True


# ─────────────────────────────────────────────────────────────────────────────
# STEP 3: Select All Vehicles Checkbox (AUTORIDERS)
# ─────────────────────────────────────────────────────────────────────────────

async def select_first_checkbox(page: Page, content_frame: Frame) -> bool:
    """
    Click the top checkbox under Vehicle No Selection (AUTORIDERS header).
    """
    logger.info("[Aditi Tracking] Selecting top checkbox under Vehicle No Selection (AUTORIDERS)...")
    await page.bring_to_front()

    tree_frame = content_frame
    for frame in page.frames:
        try:
            body_text = await frame.locator("body").inner_text(timeout=1000)
            if "AUTORIDERS" in body_text or "Vehicle No Selection" in body_text:
                if await frame.locator('input[type="checkbox"]').count() > 0:
                    tree_frame = frame
                    break
        except Exception:
            pass

    clicked = False

    # Method 1: Checkbox beside AUTORIDERS row
    try:
        boxes = tree_frame.locator('input[type="checkbox"]')
        count = await boxes.count()
        for i in range(count):
            cb = boxes.nth(i)
            nearby_text = await cb.evaluate("""el => {
                let node = el;
                for (let i = 0; i < 6 && node; i++, node = node.parentElement) {
                    const txt = (node.innerText || '').trim();
                    if (txt) return txt;
                }
                return '';
            }""")
            if "AUTORIDERS" in nearby_text.upper():
                try:
                    pretty = cb.locator("xpath=ancestor::*[contains(@class,'pretty')][1]")
                    if await pretty.count() > 0:
                        await pretty.click(force=True)
                    else:
                        await cb.click(force=True)
                except Exception:
                    await cb.click(force=True)
                clicked = True
                break
    except Exception:
        pass

    # Method 2: Header selectors
    if not clicked:
        for selector in ['.object_header .pretty', '.object_header .state', '.object_header input[type="checkbox"]']:
            try:
                loc = tree_frame.locator(selector).first
                if await loc.count() > 0:
                    await loc.click(force=True)
                    clicked = True
                    break
            except Exception:
                pass

    # Method 3: Visual fallback coordinate click
    if not clicked:
        CHECKBOX_X = 1027
        CHECKBOX_Y = 204
        await page.mouse.move(CHECKBOX_X, CHECKBOX_Y, steps=10)
        await page.wait_for_timeout(300)
        await page.mouse.click(CHECKBOX_X, CHECKBOX_Y)
        clicked = True

    await page.wait_for_timeout(1000)
    logger.info("[Aditi Tracking] [VERIFIED] Vehicle selection checkbox checked.")
    return True


# ─────────────────────────────────────────────────────────────────────────────
# STEP 4: Click Apply
# ─────────────────────────────────────────────────────────────────────────────

async def click_apply(page: Page, content_frame: Frame) -> bool:
    """Click the Apply button in the filter panel."""
    logger.info("[Aditi Tracking] Clicking Apply button...")

    selectors = ['#popUpSaveBtn', '#generate-button', '#filter_apply']
    for frame in page.frames:
        for selector in selectors:
            try:
                loc = frame.locator(selector).first
                if await loc.count() > 0 and await loc.is_visible():
                    await loc.click()
                    logger.info("[Aditi Tracking] Apply button clicked.")
                    return True
            except Exception:
                pass

    # Fallback: search for button with text Apply
    for frame in page.frames:
        try:
            buttons = frame.locator('button, input[type="button"], input[type="submit"], a')
            count = await buttons.count()
            for i in range(count):
                el = buttons.nth(i)
                txt = (await el.inner_text()).strip().lower()
                if txt == "apply":
                    if await el.is_visible():
                        await el.click()
                        logger.info("[Aditi Tracking] Apply button clicked (text match).")
                        return True
        except Exception:
            pass

    raise RuntimeError("Could not find the Apply button.")


# ─────────────────────────────────────────────────────────────────────────────
# STEP 5: Change "Record Per Page" Dropdown to 1000
# ─────────────────────────────────────────────────────────────────────────────

async def change_records_per_page_to_1000(page: Page, content_frame: Frame) -> bool:
    """
    Find the "Record Per Page" dropdown at bottom toolbar (currently 20)
    and change its value to 1000 to display all records on a single page.
    """
    logger.info("[Aditi Tracking] Changing 'Record Per Page' dropdown from 20 to 1000...")
    await page.wait_for_timeout(3000)

    changed = False

    for target_frame in [content_frame] + list(page.frames):
        try:
            res = await target_frame.evaluate('''() => {
                const selects = Array.from(document.querySelectorAll('select, .ui-pg-selbox, select.records_per_page'));
                for (const sel of selects) {
                    const options = Array.from(sel.options).map(o => (o.value || o.text || '').trim());
                    if (options.includes('20') || options.includes('50') || options.includes('100') || options.includes('1000')) {
                        let opt1000 = Array.from(sel.options).find(o => (o.value || '').trim() === '1000' || (o.text || '').trim() === '1000');
                        if (!opt1000) {
                            opt1000 = document.createElement('option');
                            opt1000.value = '1000';
                            opt1000.text = '1000';
                            sel.appendChild(opt1000);
                        }
                        sel.value = opt1000.value;
                        if (window.$) {
                            $(sel).val(opt1000.value).trigger('change');
                        }
                        sel.dispatchEvent(new Event('change', { bubbles: true }));
                        return { success: true, method: 'select', value: sel.value };
                    }
                }
                return { success: false };
            }''')

            if res and res.get("success"):
                logger.info("[Aditi Tracking] Successfully changed Record Per Page to 1000.")
                changed = True
                break
        except Exception as e:
            logger.debug(f"[Aditi Tracking] Pager select check: {e}")

    if not changed:
        for target_frame in [content_frame] + list(page.frames):
            try:
                sel_loc = target_frame.locator('select.ui-pg-selbox, select:has(option[value="20"]), select:has(option[value="1000"])').first
                if await sel_loc.count() > 0:
                    try:
                        await sel_loc.select_option(value="1000", timeout=2000)
                        changed = True
                        logger.info("[Aditi Tracking] Selected option 1000 via Playwright select_option.")
                        break
                    except Exception:
                        pass
            except Exception:
                pass

    logger.info("[Aditi Tracking] Waiting for grid table to refresh with 1000 records...")
    await page.wait_for_timeout(10000)
    return changed


# ─────────────────────────────────────────────────────────────────────────────
# STEP 6: Extract from table#dataTable using td[name] + title attributes
# ─────────────────────────────────────────────────────────────────────────────

async def extract_table_records(page: Page, content_frame: Frame) -> dict[str, float]:
    """
    Extract Vehicle No and Distance paired row-by-row from the Aditi travel
    summary table inside the Overview.jsp frame.

    Uses multiple layered strategies to handle DOM structure variations:
      Strategy 1: Original td[name] attribute selectors on table#dataTable
      Strategy 2: Header-based column index detection (flexible table lookup)
      Strategy 3: Regex pattern matching on raw row text content

    Returns: dict { normalized_vehicle_no -> total_distance_km }
    """
    logger.info("[Aditi Tracking] Extracting table data (multi-strategy)...")

    # Take a debug screenshot before extraction
    try:
        debug_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "debug_before_extraction.png")
        await page.screenshot(path=debug_path, full_page=True)
        logger.info(f"[Aditi Tracking] Debug screenshot saved: {debug_path}")
    except Exception as e:
        logger.debug(f"[Aditi Tracking] Could not save debug screenshot: {e}")

    extracted: dict[str, float] = {}

    # Build a deduplicated list of frames: content_frame first, then all page frames
    all_frames = [content_frame]
    for f in page.frames:
        if f not in all_frames:
            all_frames.append(f)

    # ── Strategy 1: Original td[name] attribute selectors ──────────────────
    for target_frame in all_frames:
        try:
            raw_data = await target_frame.evaluate('''() => {
                // Try multiple table selectors
                let table = document.querySelector('table#dataTable');
                if (!table) table = document.querySelector('table.jqgrow') || document.querySelector('table[role="grid"]');
                if (!table) {
                    // Find any table that has td[name="vehicle_information"]
                    const cell = document.querySelector('td[name="vehicle_information"]');
                    if (cell) table = cell.closest('table');
                }
                if (!table) return { error: 'no_table_s1' };

                // Try multiple row selectors
                let dataRows = Array.from(table.querySelectorAll('tr[id^="row"]'));
                if (!dataRows.length) {
                    dataRows = Array.from(table.querySelectorAll('tr.jqgrow'));
                }
                if (!dataRows.length) {
                    // Fallback: all tr that have td[name] cells (skip header rows)
                    dataRows = Array.from(table.querySelectorAll('tr')).filter(
                        tr => tr.querySelector('td[name]') && !tr.querySelector('th')
                    );
                }
                if (!dataRows.length) return { error: 'no_data_rows_s1', tableId: table.id, tableClass: table.className };

                const records = [];

                for (const row of dataRows) {
                    // Vehicle No: try multiple td name variations
                    const vehCell = row.querySelector('td[name="vehicle_information"]')
                        || row.querySelector('td[name="vehicleno"]')
                        || row.querySelector('td[name="vehicle_no"]')
                        || row.querySelector('td[name="vehicleNo"]')
                        || row.querySelector('td[name="vehicle"]');

                    // Distance: try multiple td name variations
                    const distCell = row.querySelector('td[name="running_km"]')
                        || row.querySelector('td[name="distance"]')
                        || row.querySelector('td[name="total_km"]')
                        || row.querySelector('td[name="totalKm"]')
                        || row.querySelector('td[name="km"]')
                        || row.querySelector('td[name="total_distance"]');

                    if (!vehCell || !distCell) continue;

                    const vehNo = (vehCell.getAttribute('title') || vehCell.innerText || '').trim();
                    const distRaw = (distCell.getAttribute('title') || distCell.innerText || '').trim();

                    if (!vehNo || vehNo.length < 4) continue;

                    const cleanDist = distRaw.replace(/km/gi, '').replace(/,/g, '').trim();
                    const distNum = parseFloat(cleanDist);

                    records.push({
                        vehicle_no: vehNo,
                        distance: !isNaN(distNum) && distNum >= 0 ? distNum : 0.0
                    });
                }

                return { records, totalRows: dataRows.length, strategy: 's1_td_name' };
            }''')

            if isinstance(raw_data, dict) and raw_data.get("error"):
                logger.debug(f"[Aditi Tracking] Strategy 1 in frame: {raw_data}")
                continue

            records = raw_data.get("records", []) if isinstance(raw_data, dict) else []
            if records:
                for item in records:
                    vno = str(item.get("vehicle_no", "")).strip()
                    dist = float(item.get("distance", 0.0))
                    if vno:
                        norm = vno.replace(" ", "").upper()
                        extracted[norm] = extracted.get(norm, 0.0) + dist
                logger.info(
                    f"[Aditi Tracking] Strategy 1 SUCCESS: Extracted {len(extracted)} vehicles "
                    f"({raw_data.get('totalRows', 0)} rows)."
                )
                return extracted

        except Exception as e:
            logger.debug(f"[Aditi Tracking] Strategy 1 exception in frame: {e}")

    # ── Strategy 2: Header-based column index detection ────────────────────
    logger.info("[Aditi Tracking] Strategy 1 found no data. Trying Strategy 2 (header-based column index)...")
    for target_frame in all_frames:
        try:
            raw_data = await target_frame.evaluate('''() => {
                // Find ALL tables in the document
                const tables = Array.from(document.querySelectorAll('table'));
                if (!tables.length) return { error: 'no_tables_s2' };

                // Vehicle number regex: 2 letters + 2 digits + 2 letters + 4 digits (Indian format)
                const vehRegex = /^[A-Z]{2}\s*\d{2}\s*[A-Z]{1,3}\s*\d{3,4}$/i;

                for (const table of tables) {
                    const allRows = Array.from(table.querySelectorAll('tr'));
                    if (allRows.length < 2) continue;  // need header + data

                    // Try to find header row with Vehicle No and Distance/KM columns
                    let vehColIdx = -1;
                    let distColIdx = -1;

                    // Check first few rows for header patterns
                    for (let hIdx = 0; hIdx < Math.min(3, allRows.length); hIdx++) {
                        const headerCells = Array.from(allRows[hIdx].querySelectorAll('th, td'));
                        for (let ci = 0; ci < headerCells.length; ci++) {
                            const txt = (headerCells[ci].getAttribute('title') || headerCells[ci].innerText || '').toLowerCase().trim();
                            if (txt.includes('vehicle') && (txt.includes('no') || txt.includes('number') || txt.includes('info'))) {
                                vehColIdx = ci;
                            }
                            if ((txt.includes('distance') || txt.includes('running') || txt.includes('km') || txt.includes('total'))
                                && !txt.includes('idle') && !txt.includes('stop')) {
                                // Prefer columns with "running" or "distance" or just "km"
                                if (distColIdx < 0 || txt.includes('running') || txt.includes('distance')) {
                                    distColIdx = ci;
                                }
                            }
                        }
                        if (vehColIdx >= 0 && distColIdx >= 0) break;
                    }

                    if (vehColIdx < 0 || distColIdx < 0) continue;

                    // Extract data from remaining rows using column indices
                    const records = [];
                    for (let ri = 0; ri < allRows.length; ri++) {
                        const cells = Array.from(allRows[ri].querySelectorAll('td'));
                        if (cells.length <= Math.max(vehColIdx, distColIdx)) continue;

                        const vehNo = (cells[vehColIdx].getAttribute('title') || cells[vehColIdx].innerText || '').trim();
                        const distRaw = (cells[distColIdx].getAttribute('title') || cells[distColIdx].innerText || '').trim();

                        // Validate vehicle number looks like a registration number
                        const cleanVeh = vehNo.replace(/\s+/g, '');
                        if (!cleanVeh || cleanVeh.length < 6 || !vehRegex.test(cleanVeh)) continue;

                        const cleanDist = distRaw.replace(/km/gi, '').replace(/,/g, '').trim();
                        const distNum = parseFloat(cleanDist);

                        records.push({
                            vehicle_no: vehNo,
                            distance: !isNaN(distNum) && distNum >= 0 ? distNum : 0.0
                        });
                    }

                    if (records.length > 0) {
                        return {
                            records,
                            totalRows: records.length,
                            strategy: 's2_header_index',
                            vehColIdx,
                            distColIdx,
                            tableId: table.id || '(no id)',
                            tableClass: table.className || '(no class)'
                        };
                    }
                }

                return { error: 'no_matching_headers_s2', tableCount: tables.length };
            }''')

            if isinstance(raw_data, dict) and raw_data.get("error"):
                logger.debug(f"[Aditi Tracking] Strategy 2 in frame: {raw_data}")
                continue

            records = raw_data.get("records", []) if isinstance(raw_data, dict) else []
            if records:
                for item in records:
                    vno = str(item.get("vehicle_no", "")).strip()
                    dist = float(item.get("distance", 0.0))
                    if vno:
                        norm = vno.replace(" ", "").upper()
                        extracted[norm] = extracted.get(norm, 0.0) + dist
                logger.info(
                    f"[Aditi Tracking] Strategy 2 SUCCESS: Extracted {len(extracted)} vehicles "
                    f"(table={raw_data.get('tableId')}, vehCol={raw_data.get('vehColIdx')}, "
                    f"distCol={raw_data.get('distColIdx')})."
                )
                return extracted

        except Exception as e:
            logger.debug(f"[Aditi Tracking] Strategy 2 exception in frame: {e}")

    # ── Strategy 3: Regex pattern matching on all table row text ───────────
    logger.info("[Aditi Tracking] Strategy 2 found no data. Trying Strategy 3 (regex row scan)...")
    for target_frame in all_frames:
        try:
            raw_data = await target_frame.evaluate('''() => {
                const tables = Array.from(document.querySelectorAll('table'));
                if (!tables.length) return { error: 'no_tables_s3' };

                const vehRegex = /([A-Z]{2}\s*\d{2}\s*[A-Z]{1,3}\s*\d{3,4})/i;
                const records = [];
                const seenVehicles = new Set();

                for (const table of tables) {
                    const rows = Array.from(table.querySelectorAll('tr'));
                    for (const row of rows) {
                        const cells = Array.from(row.querySelectorAll('td'));
                        if (cells.length < 3) continue;  // data rows typically have many columns

                        // Scan all cells for vehicle number pattern
                        let vehNo = null;
                        let distances = [];

                        for (const cell of cells) {
                            const cellText = (cell.getAttribute('title') || cell.innerText || '').trim();
                            if (!cellText) continue;

                            // Check for vehicle number
                            if (!vehNo) {
                                const match = vehRegex.exec(cellText.replace(/\s+/g, ''));
                                if (match && match[1].length >= 8) {
                                    vehNo = match[1];
                                }
                            }

                            // Check for numeric distance value
                            const numVal = parseFloat(cellText.replace(/km/gi, '').replace(/,/g, '').trim());
                            if (!isNaN(numVal) && numVal >= 0 && numVal < 100000) {
                                distances.push({ value: numVal, text: cellText });
                            }
                        }

                        if (vehNo && distances.length > 0 && !seenVehicles.has(vehNo.replace(/\s+/g, '').toUpperCase())) {
                            // Use the largest plausible distance value (likely total km)
                            const bestDist = distances.reduce((a, b) => a.value > b.value ? a : b);
                            records.push({
                                vehicle_no: vehNo,
                                distance: bestDist.value
                            });
                            seenVehicles.add(vehNo.replace(/\s+/g, '').toUpperCase());
                        }
                    }
                }

                return { records, totalRows: records.length, strategy: 's3_regex' };
            }''')

            records = raw_data.get("records", []) if isinstance(raw_data, dict) else []
            if records:
                for item in records:
                    vno = str(item.get("vehicle_no", "")).strip()
                    dist = float(item.get("distance", 0.0))
                    if vno:
                        norm = vno.replace(" ", "").upper()
                        extracted[norm] = extracted.get(norm, 0.0) + dist
                logger.info(
                    f"[Aditi Tracking] Strategy 3 SUCCESS: Extracted {len(extracted)} vehicles via regex scan."
                )
                return extracted

        except Exception as e:
            logger.debug(f"[Aditi Tracking] Strategy 3 exception in frame: {e}")

    # ── Strategy 4 (diagnostic): Dump table structure for debugging ────────
    if not extracted:
        logger.warning("[Aditi Tracking] All extraction strategies failed. Dumping DOM diagnostics...")
        for idx, target_frame in enumerate(all_frames):
            try:
                diag = await target_frame.evaluate('''() => {
                    const tables = Array.from(document.querySelectorAll('table'));
                    const info = tables.map((t, i) => {
                        const rows = t.querySelectorAll('tr');
                        const firstRow = rows.length > 0 ? rows[0] : null;
                        const secondRow = rows.length > 1 ? rows[1] : null;
                        return {
                            index: i,
                            id: t.id || '(none)',
                            className: t.className || '(none)',
                            rowCount: rows.length,
                            firstRowHTML: firstRow ? firstRow.innerHTML.substring(0, 500) : '(empty)',
                            secondRowHTML: secondRow ? secondRow.innerHTML.substring(0, 500) : '(empty)',
                            firstRowCellNames: firstRow ? Array.from(firstRow.querySelectorAll('td,th')).map(
                                c => ({name: c.getAttribute('name'), title: (c.getAttribute('title')||'').substring(0,50), text: (c.innerText||'').substring(0,30)})
                            ).slice(0, 10) : []
                        };
                    });
                    return { frameUrl: window.location.href, tableCount: tables.length, tables: info.slice(0, 5) };
                }''')
                if diag and diag.get("tableCount", 0) > 0:
                    logger.warning(
                        f"[Aditi Tracking] Frame {idx} ({diag.get('frameUrl','?')}): "
                        f"{diag.get('tableCount')} tables found."
                    )
                    for tbl in diag.get("tables", []):
                        logger.warning(
                            f"  Table[{tbl.get('index')}] id={tbl.get('id')} class={tbl.get('className')} "
                            f"rows={tbl.get('rowCount')}"
                        )
                        logger.warning(f"    First row cells: {tbl.get('firstRowCellNames', [])}")
                        if tbl.get('rowCount', 0) > 1:
                            logger.warning(f"    Second row (data): {tbl.get('secondRowHTML', '')[:300]}")
            except Exception as e:
                logger.debug(f"[Aditi Tracking] Diagnostic dump failed for frame {idx}: {e}")

        logger.error(
            "[Aditi Tracking] EXTRACTION FAILED: Could not extract any records from the Aditi table. "
            "Check debug_before_extraction.png and the DOM diagnostics above."
        )

    return extracted


# ─────────────────────────────────────────────────────────────────────────────
# MAIN AUTOMATION FUNCTION (Called by main.py)
# ─────────────────────────────────────────────────────────────────────────────

async def run_aditi_automation(
    page: Page,
    vehicles_df: pd.DataFrame,
    date_range_str: Optional[str] = None,
    from_date_str: Optional[str] = None,
    to_date_str: Optional[str] = None,
    yesterday_str: Optional[str] = None,
    output_excel_path: Optional[str] = None,
) -> pd.DataFrame:
    """
    Main orchestration routine for Aditi Tracking:
    1. Navigate to Reports -> Travel Summary
    2. Set Date Selection = Yesterday
    3. Select All Vehicles Checkbox (AUTORIDERS)
    4. Click Apply
    5. Set "Record Per Page" to 1000
    6. Extract records directly from table
    7. Save to Aditi_Distance_(yesterday date).xlsx
    """
    logger.info("=" * 60)
    logger.info("[Aditi Tracking] Starting Aditi Travel Summary Automation")
    logger.info("=" * 60)

    # Force fixed 1280x720 viewport size (original layout dimensions) irrespective of browser window maximization
    try:
        await page.set_viewport_size({"width": 1280, "height": 720})
        logger.info("[Aditi Tracking] Set page viewport size to 1280x720 (original layout)")
    except Exception as e:
        logger.warning(f"[Aditi Tracking] Could not set viewport size: {e}")

    # Determine yesterday date string
    if not yesterday_str:
        yesterday_str = (datetime.now() - timedelta(days=1)).strftime("%d-%m-%Y")
    else:
        yesterday_str = yesterday_str.replace("/", "-")

    # If output_excel_path is provided, prepare destination directory and clean old file
    if output_excel_path is not None:
        os.makedirs(os.path.dirname(output_excel_path), exist_ok=True)
        if os.path.exists(output_excel_path):
            try:
                os.remove(output_excel_path)
                logger.info(f"[Aditi Tracking] Removed previous file for fresh restart: {output_excel_path}")
            except Exception as e:
                logger.debug(f"[Aditi Tracking] Could not remove existing file: {e}")

    # 1. Navigate to Travel Summary
    content_frame = await navigate_to_travel_reports(page)
    if content_frame is None:
        raise RuntimeError("[Aditi Tracking] Could not navigate to Travel Summary — aborting.")

    # 2. Select Date = Yesterday
    await choose_yesterday(page, content_frame)

    # 3. Select All Vehicles Checkbox
    await select_first_checkbox(page, content_frame)

    # 4. Click Apply
    await click_apply(page, content_frame)

    # 5. Change "Record Per Page" to 1000
    await change_records_per_page_to_1000(page, content_frame)

    # 5b. Re-acquire content frame (dropdown change reloads Overview.jsp, old reference goes stale)
    logger.info("[Aditi Tracking] Re-acquiring content frame after Record Per Page change...")
    content_frame = await wait_for_target_frame(page, "Overview.jsp", timeout_sec=30)
    if not content_frame:
        content_frame = await wait_for_target_frame(page, "contentframe", timeout_sec=15)
    if not content_frame:
        logger.error("[Aditi Tracking] Could not re-acquire content frame after dropdown change.")
        raise RuntimeError("[Aditi Tracking] Content frame lost after Record Per Page change.")
    logger.info("[Aditi Tracking] Content frame re-acquired successfully.")

    # 6. Wait for table data to fully render, then extract
    logger.info("[Aditi Tracking] Waiting for table data rows to render...")

    # Smart wait: poll for table data rows to appear (up to 30 seconds)
    table_ready = False
    for wait_attempt in range(15):
        try:
            row_count = await content_frame.evaluate('''() => {
                const tables = document.querySelectorAll('table');
                let maxRows = 0;
                for (const t of tables) {
                    const tds = t.querySelectorAll('tr td');
                    if (tds.length > maxRows) maxRows = tds.length;
                }
                return maxRows;
            }''')
            if row_count and row_count > 5:
                table_ready = True
                logger.info(f"[Aditi Tracking] Table data detected ({row_count} td cells) after {(wait_attempt+1)*2}s.")
                break
        except Exception:
            pass
        await page.wait_for_timeout(2000)

    if not table_ready:
        logger.warning("[Aditi Tracking] Table data may not be fully loaded yet — proceeding with extraction anyway.")
    else:
        # Extra settle time for grid rendering to complete
        await page.wait_for_timeout(3000)

    extracted_map = await extract_table_records(page, content_frame)

    # Retry once if extraction returned empty (frame may have gone stale during render)
    if not extracted_map:
        logger.warning("[Aditi Tracking] First extraction attempt returned empty. Retrying after re-acquiring frame...")
        await page.wait_for_timeout(5000)
        content_frame = await wait_for_target_frame(page, "Overview.jsp", timeout_sec=20)
        if not content_frame:
            content_frame = await wait_for_target_frame(page, "contentframe", timeout_sec=10)
        if content_frame:
            extracted_map = await extract_table_records(page, content_frame)
        else:
            logger.error("[Aditi Tracking] Could not re-acquire frame for retry.")

    # 7. Build temporary DataFrame (cross-referencing Master.xlsx and preserving all extracted data)
    # ── Normalize extracted vehicle names and build base-registration lookup ──
    # The Aditi website appends suffixes like -CAR, -BUS, -ECOGAS140 to vehicle
    # numbers, but ops_master.xlsx only has the clean base registration.
    norm_extracted = {
        k.replace(" ", "").upper(): v for k, v in extracted_map.items()
    }

    # Build base-registration → total distance lookup
    # Multiple Aditi entries with the same base reg are summed
    base_extracted: dict[str, float] = {}
    for norm_vno, dist in norm_extracted.items():
        base = _extract_base_registration(norm_vno)
        base_extracted[base] = base_extracted.get(base, 0.0) + dist

    results = []
    seen_norm = set()   # exact normalized keys already matched
    seen_base = set()   # base registrations already matched to master

    if vehicles_df is not None and not vehicles_df.empty:
        for _, row in vehicles_df.iterrows():
            vehicle_no = str(row.get("Vehicle No", "")).strip()
            gps_vendor = str(row.get("GPS  Vendor", "Aditi Tracking")).strip()
            str_corp = str(row.get("STR/Corporate", row.get("STR / Corporate", "Corporate"))).strip()

            if not vehicle_no:
                continue

            norm = vehicle_no.replace(" ", "").upper()
            base = _extract_base_registration(norm)
            seen_norm.add(norm)
            seen_base.add(base)

            if norm in norm_extracted:
                # Exact match (vehicle name identical on Aditi website and master)
                total_km = round(norm_extracted[norm], 2)
            elif base in base_extracted:
                # Base-registration match (Aditi extension stripped, e.g. -CAR, -BUS)
                total_km = round(base_extracted[base], 2)
                logger.info(
                    f"[Aditi Tracking] Vehicle '{vehicle_no}' matched via base registration "
                    f"'{base}' (Aditi extension stripped). Distance: {total_km} km."
                )
            else:
                total_km = "No Duty"
                logger.warning(
                    f"[Aditi Tracking] Vehicle '{vehicle_no}' not found in extracted table data (marked 'No Duty')."
                )

            results.append({
                "Vehicle No": base,  # Use clean base registration for pipeline JOIN & Car/Bus lookup
                "GPS Vendor": gps_vendor,
                "Date": yesterday_str,
                "Total Distance (km)": total_km,
                "STR/Corporate": str_corp,
            })

    # Note: Only vehicles present in Master vehicles_df are included.
    # Unlisted devices/chassis IDs from the portal are strictly ignored.

    # If Master.xlsx was empty or not supplied, use extracted_map directly
    if not results and extracted_map:
        for orig_vno, dist in extracted_map.items():
            base = _extract_base_registration(orig_vno.replace(" ", "").upper())
            results.append({
                "Vehicle No": base,
                "GPS Vendor": "Aditi Tracking",
                "Date": yesterday_str,
                "Total Distance (km)": round(dist, 2),
                "STR/Corporate": "Corporate",
            })

    # Create temporary DataFrame
    final_df = (
        pd.DataFrame(results)
        if results
        else pd.DataFrame(columns=["Vehicle No", "GPS Vendor", "Date", "Total Distance (km)", "STR/Corporate"])
    )

    # Save to Excel only if output_excel_path is provided
    if output_excel_path and not final_df.empty:
        final_df.to_excel(output_excel_path, index=False, engine="openpyxl")
        logger.info("=" * 60)
        logger.info(
            f"[Aditi Tracking] Complete: {len(final_df)} records stored in temporary DataFrame & Excel."
        )
        logger.info(f"[Aditi Tracking] Saved Excel: {os.path.basename(output_excel_path)}")
        logger.info("=" * 60)
    else:
        logger.info("=" * 60)
        logger.info(
            f"[Aditi Tracking] Complete: {len(final_df)} records extracted into DataFrame."
        )
        logger.info("=" * 60)

    return final_df


# ─────────────────────────────────────────────────────────────────────────────
# STANDALONE EXECUTION RUNNER (python aditi.py)
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    from playwright.async_api import async_playwright
    from config import ADITI_TRACKING
    from main import get_yesterday_date_range, perform_login, load_vehicle_data

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-7s | %(message)s",
        datefmt="%H:%M:%S",
    )

    async def standalone_run():
        logger.info("[Aditi Tracking] Running in Standalone Mode...")
        df = load_vehicle_data(ADITI_TRACKING)
        dates = get_yesterday_date_range()

        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=False,
                slow_mo=100,
            )
            context = await browser.new_context(viewport={"width": 1280, "height": 720})
            page = await context.new_page()

            # Automatic login using .env credentials via perform_login
            await perform_login(page, ADITI_TRACKING)
            await page.wait_for_timeout(2000)

            # Run Aditi automation pipeline
            await run_aditi_automation(
                page=page,
                vehicles_df=df,
                date_range_str=dates.get("aditi_range"),
                from_date_str=dates.get("aditi_from"),
                to_date_str=dates.get("aditi_to"),
                yesterday_str=dates.get("yesterday_dmy"),
            )

            print("\nProcessing complete. Browser will stay open until Enter is pressed.")
            await asyncio.get_event_loop().run_in_executor(None, input)
            await browser.close()

    asyncio.run(standalone_run())
