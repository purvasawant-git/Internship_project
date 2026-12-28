"""
Autoriders Indecab Excel Export Automation Module
==================================================
Automates navigating to Indecab Duties Export and setting the date range:
1. Login to https://app.indecab.com/login using EXCEL_URL / EXCEL_USERNAME / EXCEL_PASSWORD.
2. Click "Duties" on top navigation bar -> click "Completed".
3. Click settings (gear) icon on top-right corner, to the right of "ADD BOOKING".
4. Click "Export Duties".
5. Change FromDate and ToDate to yesterday's date (DD/MM/YYYY).

Supports both pipeline execution via main.py and standalone execution:
    python app/automation/excel_export.py [--date DD-MM-YYYY] [--headless]
"""

import asyncio
import logging
import os
import re
import sys
from datetime import datetime, timedelta
from typing import Optional

_app_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_project_root = os.path.dirname(_app_dir)
for _p in (_project_root, _app_dir):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import pandas as pd
from playwright.async_api import Page

from config import (
    EXCEL_EXPORT,
    VendorConfig,
    COL_VEHICLE_NO,
    COL_CAR_BUS,
    COL_CITY,
    COL_SOURCE,
    COL_VARIANT,
    COL_VEHICLE_TYPE,
)

logger = logging.getLogger("gps_automation.excel_export")


# ─────────────────────────────────────────────────────────────────────────────
# 1. Two-Step Indecab Login
# ─────────────────────────────────────────────────────────────────────────────

async def perform_excel_login(page: Page, vendor: VendorConfig = EXCEL_EXPORT) -> bool:
    """
    Perform 2-step login on Indecab Portal using EXCEL_* credentials:
    1. Fill email/username -> click NEXT
    2. Wait for password input -> fill password -> click LOGIN
    """
    logger.info(f"[{vendor.name}] Navigating to {vendor.url}")
    await page.goto(vendor.url, wait_until="domcontentloaded", timeout=60_000)

    logger.info(f"[{vendor.name}] Entering username/email: {vendor.username}")
    username_field = page.locator('input[name="email"]')
    await username_field.wait_for(state="visible", timeout=15_000)
    await username_field.click()
    await username_field.fill(vendor.username or "")

    logger.info(f"[{vendor.name}] Clicking NEXT button")
    await page.locator('button:has-text("NEXT")').click()

    logger.info(f"[{vendor.name}] Waiting for password field...")
    password_field = page.locator('input[type="password"]')
    await password_field.wait_for(state="visible", timeout=15_000)
    await password_field.click()
    await password_field.fill(vendor.password or "")

    logger.info(f"[{vendor.name}] Clicking LOGIN button")
    await page.locator('button:has-text("LOGIN")').click()

    try:
        await page.wait_for_selector("a:has-text('Duties'), a:has-text('Operations'), nav", timeout=25_000)
        logger.info(f"[{vendor.name}] [SUCCESS] Logged in to Indecab -> {page.url}")
    except Exception:
        await page.wait_for_url(lambda u: "/login" not in u, timeout=10_000)
        logger.info(f"[{vendor.name}] Logged in to Indecab -> {page.url}")

    return True


# ─────────────────────────────────────────────────────────────────────────────
# 2. Navigation: Duties -> Completed -> Settings Icon -> Export Duties
# ─────────────────────────────────────────────────────────────────────────────

async def navigate_to_completed_duties(page: Page) -> bool:
    """Click 'Duties' on the top navigation bar, then click 'Completed'."""
    logger.info("[ExcelExport] Clicking 'Duties' on top navigation bar...")
    duties_link = page.locator('nav a:has-text("Duties"), header a:has-text("Duties"), a[href*="/app/duties"]').first
    try:
        await duties_link.wait_for(state="visible", timeout=15_000)
        await duties_link.click()
        await page.wait_for_timeout(1000)
    except Exception as e:
        logger.warning(f"[ExcelExport] Duties top-nav click warning ({e}); navigating directly...")
        await page.goto("https://app.indecab.com/app/duties/completed", wait_until="domcontentloaded", timeout=30_000)

    if "/app/duties/completed" not in page.url:
        logger.info("[ExcelExport] Clicking 'Completed' tab...")
        comp_tab = page.locator('a[href="/app/duties/completed"], a:has-text("Completed")').first
        try:
            await comp_tab.wait_for(state="visible", timeout=10_000)
            await comp_tab.click()
        except Exception:
            await page.goto("https://app.indecab.com/app/duties/completed", wait_until="domcontentloaded", timeout=30_000)

    await page.wait_for_selector(".selectize-input input, table", state="visible", timeout=20_000)
    await page.wait_for_timeout(1000)
    logger.info(f"[ExcelExport] Reached Completed Duties page: {page.url}")
    return True


async def open_export_duties(page: Page) -> bool:
    """
    Click the settings (gear) icon to the right of 'ADD BOOKING',
    then click 'Export Duties'.
    """
    logger.info("[ExcelExport] Locating settings icon to the right of 'ADD BOOKING'...")

    # Strategy 1: Standard CSS/Playwright locators near visible ADD BOOKING or top-right toolbar
    gear_loc = page.locator(
        "button:visible:has-text('ADD BOOKING') ~ button, "
        "button:visible:has-text('ADD BOOKING') ~ .dropdown-toggle, "
        "a:visible:has-text('ADD BOOKING') ~ button, "
        "a:visible:has-text('ADD BOOKING') ~ .dropdown-toggle, "
        ".btn-group:has-text('ADD BOOKING') .dropdown-toggle:visible, "
        "span.icon-cog:visible, i.fa-cog:visible, [class*='icon-cog']:visible, [class*='gear']:visible"
    ).first

    clicked_gear = False
    if await gear_loc.count() > 0 and await gear_loc.is_visible():
        try:
            await gear_loc.click()
            clicked_gear = True
            logger.info("[ExcelExport] Clicked settings icon via locator.")
        except Exception as e:
            logger.debug(f"[ExcelExport] Locator gear click failed: {e}")

    # Strategy 2: Spatial JS lookup — find clickable element immediately to the right of ADD BOOKING
    if not clicked_gear:
        clicked_gear = await page.evaluate('''() => {
            const btns = Array.from(document.querySelectorAll('button, a'));
            const addBtn = btns.find(el => (el.innerText || '').trim().toUpperCase() === 'ADD BOOKING' && el.offsetParent !== null);
            if (!addBtn) return false;
            const addRect = addBtn.getBoundingClientRect();

            // Search siblings/nearby clickable elements to the right on the same horizontal band
            const candidates = Array.from(document.querySelectorAll('button, a, span[role="button"], .dropdown-toggle, [class*="cog"], [class*="setting"]'))
                .filter(el => el !== addBtn && el.offsetParent !== null)
                .map(el => ({ el, rect: el.getBoundingClientRect() }))
                .filter(item =>
                    item.rect.left >= addRect.right - 5 &&
                    item.rect.left <= addRect.right + 120 &&
                    Math.abs((item.rect.top + item.rect.height / 2) - (addRect.top + addRect.height / 2)) < 35 &&
                    item.rect.width > 0 && item.rect.height > 0
                )
                .sort((a, b) => a.rect.left - b.rect.left);

            if (candidates.length > 0) {
                candidates[0].el.click();
                return true;
            }
            return false;
        }''')
        if clicked_gear:
            logger.info("[ExcelExport] Clicked settings icon via spatial proximity to 'ADD BOOKING'.")

    if not clicked_gear:
        raise RuntimeError("Could not locate or click the settings icon next to 'ADD BOOKING'.")

    await page.wait_for_timeout(800)

    # Click "Export Duties" in the opened menu
    logger.info("[ExcelExport] Clicking 'Export Duties'...")
    export_opt = page.locator(
        "a:has-text('Export Duties'), button:has-text('Export Duties'), li:has-text('Export Duties'), [role='menuitem']:has-text('Export Duties')"
    ).first
    await export_opt.wait_for(state="visible", timeout=10_000)
    await export_opt.click()

    # Wait for Duties Export page to render
    await page.wait_for_selector("text=Duties Export", timeout=20_000)
    await page.wait_for_timeout(1500)
    logger.info(f"[ExcelExport] Opened Duties Export page: {page.url}")
    return True


# ─────────────────────────────────────────────────────────────────────────────
# 3. Set FromDate & ToDate to Yesterday
# ─────────────────────────────────────────────────────────────────────────────

async def set_export_date_range(page: Page, target_dt: datetime) -> bool:
    """
    Set FromDate and ToDate strictly inside the 'Duties Export' right sidebar/drawer
    (ignoring the main Completed Duties page underneath) to target_dt (DD/MM/YYYY).
    """
    dmy_str = target_dt.strftime("%d/%m/%Y")
    aria_str = target_dt.strftime("%B %d, %Y").replace(" 0", " ")
    logger.info(f"[ExcelExport] Setting FromDate and ToDate in Duties Export drawer to yesterday: {dmy_str}")

    # Pure Playwright locator scoped to the innermost container holding both 'Duties Export' and 'Columns'
    drawer = page.locator("div:has-text('Duties Export'):has-text('Columns')").last
    date_inputs = drawer.locator(".DateRangePickerInput input:visible, .DateRangePicker input:visible, input[placeholder='DD/MM/YYYY']:visible")

    if await date_inputs.count() < 2:
        # Fallback: any visible text inputs at the top of the drawer (before Status/Feedback)
        date_inputs = drawer.locator("input[type='text']:visible")

    inp_count = await date_inputs.count()
    logger.info(f"[ExcelExport] Found {inp_count} visible input(s) in Duties Export drawer.")
    if inp_count < 2:
        logger.warning("[ExcelExport] Could not locate 2 date inputs inside Duties Export drawer.")
        return False

    # In Duties Export, index 0 is the search filter ("Type here to filter..."),
    # and the next two inputs (or .DateRangePickerInput inputs) are FromDate & ToDate.
    picker_inputs = drawer.locator(".DateRangePickerInput input:visible, .DateRangePicker input:visible, input[placeholder='DD/MM/YYYY']:visible")
    if await picker_inputs.count() >= 2:
        start_input = picker_inputs.first
        end_input = picker_inputs.nth(1)
    else:
        # Skip the search filter input if it's first
        first_ph = (await date_inputs.first.get_attribute("placeholder") or "").lower()
        offset = 1 if "filter" in first_ph else 0
        if inp_count < offset + 2:
            logger.warning("[ExcelExport] Not enough date inputs after search filter.")
            return False
        start_input = date_inputs.nth(offset)
        end_input = date_inputs.nth(offset + 1)

    # 1. Try calendar click via react-dates inside the drawer
    try:
        await start_input.click(force=True)
        await page.wait_for_timeout(500)

        target_day = page.locator(f"td.CalendarDay:visible[aria-label*='{aria_str}']")
        prev_btn = page.locator("div[aria-label*='Move backward to switch to the previous month']:visible, .DayPickerNavigation_leftButton__horizontalDefault:visible")
        next_btn = page.locator("div[aria-label*='Move forward to switch to the next month']:visible, .DayPickerNavigation_rightButton__horizontalDefault:visible")

        if await target_day.count() == 0:
            for _ in range(3):
                if await prev_btn.count() > 0:
                    await prev_btn.first.click()
                    await page.wait_for_timeout(400)
                    if await target_day.count() > 0:
                        break
            if await target_day.count() == 0:
                for _ in range(6):
                    if await next_btn.count() > 0:
                        await next_btn.first.click()
                        await page.wait_for_timeout(400)
                        if await target_day.count() > 0:
                            break

        if await target_day.count() > 0:
            await target_day.last.click(force=True)
            await page.wait_for_timeout(400)
            target_day_end = page.locator(f"td.CalendarDay:visible[aria-label*='{aria_str}']")
            if await target_day_end.count() > 0:
                await target_day_end.last.click(force=True)
            else:
                await target_day.last.click(force=True)
            await page.wait_for_timeout(1000)

            from_val = (await start_input.input_value()).strip()
            to_val = (await end_input.input_value()).strip()
            logger.info(f"[ExcelExport] Drawer date range set via calendar -> From: '{from_val}' | To: '{to_val}'")
            return True
    except Exception as e:
        logger.debug(f"[ExcelExport] Calendar selection fallback to typing ({e})")

    # 2. Direct typing fallback strictly on the drawer inputs
    for inp in (start_input, end_input):
        await inp.scroll_into_view_if_needed()
        await inp.click(force=True)
        await page.keyboard.press("Control+A")
        await page.keyboard.press("Backspace")
        await inp.press_sequentially(dmy_str, delay=40)
        await page.keyboard.press("Enter")
        await page.wait_for_timeout(400)

    from_val = (await start_input.input_value()).strip()
    to_val = (await end_input.input_value()).strip()
    logger.info(f"[ExcelExport] Drawer date range set via typing -> From: '{from_val}' | To: '{to_val}'")
    return True


# ─────────────────────────────────────────────────────────────────────────────
# 3b. Select Required Columns & Export File
# ─────────────────────────────────────────────────────────────────────────────

TARGET_EXPORT_COLUMNS = [
    "Duty Id",
    "Start Date",
    "End Date",
    "Vehicle Number",
    "Duty Type",
    "Speed-o-meter Start Km",
    "Speed-o-meter End Km",
    "Total Speed-o-meter Km",
]


async def select_export_columns(page: Page) -> list[str]:
    """
    Step 2: Inside the 'Duties Export' drawer, locate each '.export-column-item',
    read its label from the nested text <input value="..."> (or placeholder),
    tick the 8 TARGET_EXPORT_COLUMNS (scrolling back to top and sweeping if needed),
    and finally scroll to the bottom for rename_and_click_export.
    """
    logger.info(f"[ExcelExport] Selecting {len(TARGET_EXPORT_COLUMNS)} columns in Duties Export drawer...")

    checked_set: set[str] = set()

    async def _scan_and_tick_pass() -> None:
        items = await page.evaluate('''(targets) => {
            const targetMap = new Map(targets.map(t => [t.trim().toLowerCase(), t]));
            const matchedKeys = new Set();
            const found = [];

            const colItems = Array.from(document.querySelectorAll('.export-column-item, div.checkbox.export-column-item'));
            for (const item of colItems) {
                const labelInp = item.querySelector("input[type='text']");
                const cb = item.querySelector("input[type='checkbox']");
                if (!labelInp || !cb) continue;

                const rawLabel = (labelInp.value || labelInp.getAttribute('placeholder') || '').replace(/\\s+/g, ' ').trim();
                const norm = rawLabel.toLowerCase();
                if (!targetMap.has(norm) || matchedKeys.has(norm)) continue;

                matchedKeys.add(norm);
                found.push({
                    name: targetMap.get(norm),
                    cbId: cb.id || '',
                    checked: cb.checked,
                });
            }
            return found;
        }''', TARGET_EXPORT_COLUMNS)

        for entry in items:
            col_name = entry["name"]
            if col_name in checked_set:
                continue
            cb_id = entry["cbId"]
            is_checked = entry["checked"]

            if not is_checked and cb_id:
                cb_loc = page.locator(f'input[id="{cb_id}"]').first
                await cb_loc.scroll_into_view_if_needed()
                await cb_loc.click(force=True)
                await page.wait_for_timeout(150)
                is_checked = await cb_loc.is_checked()

            logger.info(f"[ExcelExport] Column '{col_name}' -> checked={is_checked}")
            if is_checked:
                checked_set.add(col_name)

    # Pass 1: Tick initially visible/mounted target columns
    await _scan_and_tick_pass()

    # Pass 2: Scroll back up to the top of the drawer for remaining columns (e.g. Speed-o-meter in col 2)
    if len(checked_set) < len(TARGET_EXPORT_COLUMNS):
        logger.info("[ExcelExport] Scrolling back to top of Duties Export drawer for remaining columns...")
        await page.evaluate('''() => {
            const heading = Array.from(document.querySelectorAll('h1, h2, h3, h4, div, span, p'))
                .find(el => (el.innerText || '').trim() === 'Duties Export' && el.offsetParent !== null);
            if (heading) heading.scrollIntoView({ behavior: 'instant', block: 'start' });
            const containers = Array.from(document.querySelectorAll('div'))
                .filter(d => d.scrollHeight > d.clientHeight + 50 && d.innerText && d.innerText.includes('Duties Export'));
            for (const c of containers) c.scrollTop = 0;
        }''')
        await page.wait_for_timeout(400)
        await _scan_and_tick_pass()

    # Pass 3: If any still missing, sweep down the drawer incrementally
    if len(checked_set) < len(TARGET_EXPORT_COLUMNS):
        for _ in range(6):
            if len(checked_set) >= len(TARGET_EXPORT_COLUMNS):
                break
            await page.evaluate('''() => {
                const containers = Array.from(document.querySelectorAll('div'))
                    .filter(d => d.scrollHeight > d.clientHeight + 50 && d.innerText && d.innerText.includes('Duties Export'));
                const target = containers[containers.length - 1];
                if (target) target.scrollTop += 350;
            }''')
            await page.wait_for_timeout(250)
            await _scan_and_tick_pass()

    missing = [t for t in TARGET_EXPORT_COLUMNS if t not in checked_set]
    if missing:
        logger.warning(f"[ExcelExport] Columns still not checked/found in drawer: {missing}")

    # Scroll down to the bottom of the drawer for rename_and_click_export
    await page.evaluate('''() => {
        const labelEl = Array.from(document.querySelectorAll('label, span, div, p'))
            .find(el => (el.innerText || '').trim().startsWith('Export As') && el.offsetParent !== null);
        if (labelEl) labelEl.scrollIntoView({ behavior: 'instant', block: 'center' });
    }''')
    await page.wait_for_timeout(400)
    return [t for t in TARGET_EXPORT_COLUMNS if t in checked_set]


async def rename_and_click_export(page: Page, target_dt: datetime) -> Optional[str]:
    """
    Step 3 & 4: Scroll to the bottom of the 'Duties Export' drawer, locate the 'Export As:'
    input (explicitly excluding the top search filter input), rename it to
    'Duty KM <DD-MM-YYYY>', click 'EXPORT', and save the downloaded file to Data/GPS_Distance/.
    """
    export_name = f"Duty KM {target_dt.strftime('%d-%m-%Y')}"
    logger.info(f"[ExcelExport] Renaming 'Export As:' to '{export_name}' and clicking EXPORT...")

    drawer = page.locator("div:has-text('Duties Export'):has-text('Export As:')").last
    tagged = await drawer.evaluate('''(drawerEl) => {
        const isVisible = el => el && el.offsetParent !== null;

        // Scroll Export As section into view
        const labelEl = Array.from(drawerEl.querySelectorAll('label, span, div, p'))
            .find(el => (el.innerText || '').trim().startsWith('Export As') && isVisible(el));
        if (!labelEl) return { ok: false, reason: 'Export As label not found' };
        labelEl.scrollIntoView({ behavior: 'instant', block: 'center' });
        const labelRect = labelEl.getBoundingClientRect();

        // Candidate inputs inside drawer, explicitly excluding top search filter & date inputs
        const candidates = Array.from(drawerEl.querySelectorAll("input[type='text'], input:not([type])"))
            .filter(inp => {
                if (!isVisible(inp)) return false;
                const ph = (inp.getAttribute('placeholder') || '').toLowerCase();
                if (ph.includes('filter') || ph.includes('dd/mm/yyyy') || ph.includes('name, number')) return false;
                if (inp.closest('.DateRangePicker, .DateRangePickerInput')) return false;
                return true;
            });

        // Prefer input whose value starts with 'Duties-' or is positioned directly below 'Export As:'
        let nameInput = candidates.find(inp => (inp.value || '').trim().startsWith('Duties-'));
        if (!nameInput) {
            nameInput = candidates
                .map(inp => ({ inp, rect: inp.getBoundingClientRect() }))
                .filter(item => item.rect.top >= labelRect.top - 10 && item.rect.top <= labelRect.bottom + 80)
                .sort((a, b) => Math.abs(a.rect.top - labelRect.bottom) - Math.abs(b.rect.top - labelRect.bottom))
                .map(item => item.inp)[0] || null;
        }
        if (!nameInput) return { ok: false, reason: 'Export As input not found' };

        nameInput.setAttribute('data-export-as', 'true');
        nameInput.scrollIntoView({ behavior: 'instant', block: 'center' });

        // Step 4: Locate exact 'EXPORT' button at bottom right
        const exportBtn = Array.from(drawerEl.querySelectorAll('button, a'))
            .find(b => (b.innerText || '').trim().toUpperCase() === 'EXPORT' && isVisible(b));
        if (!exportBtn) return { ok: false, reason: 'EXPORT button not found' };

        exportBtn.setAttribute('data-export-submit', 'true');
        exportBtn.scrollIntoView({ behavior: 'instant', block: 'center' });
        return { ok: true, oldName: nameInput.value };
    }''')

    if not tagged.get("ok"):
        logger.warning(f"[ExcelExport] {tagged.get('reason', 'Failed to locate Export As / EXPORT')}")
        return None

    name_input = drawer.locator("input[data-export-as='true']").first
    await name_input.scroll_into_view_if_needed()
    await name_input.click(force=True)
    await page.keyboard.press("Control+A")
    await page.keyboard.press("Backspace")
    await name_input.fill(export_name)
    await page.wait_for_timeout(400)

    actual_name = (await name_input.input_value()).strip()
    logger.info(f"[ExcelExport] 'Export As:' set to '{actual_name}'")

    export_btn = drawer.locator("[data-export-submit='true']").first
    await export_btn.scroll_into_view_if_needed()

    dest_dir = os.path.join(_project_root, "Data", "GPS_Distance")
    os.makedirs(dest_dir, exist_ok=True)

    try:
        async with page.expect_download(timeout=60_000) as download_info:
            await export_btn.click()
        download = await download_info.value
        suggested = download.suggested_filename or f"{export_name}.xlsx"
        dest_path = os.path.join(dest_dir, suggested)
        await download.save_as(dest_path)
        logger.info(f"[ExcelExport] [SUCCESS] Downloaded duties file -> {dest_path}")
        return dest_path
    except Exception as dl_err:
        logger.error(f"[ExcelExport] Download after clicking EXPORT failed: {dl_err}")
        return None


# ─────────────────────────────────────────────────────────────────────────────
# 4. Main Orchestration
# ─────────────────────────────────────────────────────────────────────────────

def _parse_target_date(yesterday_str: Optional[str]) -> datetime:
    if yesterday_str:
        clean_date = yesterday_str.strip().replace("/", "-")
        for fmt in ("%d-%m-%Y", "%Y-%m-%d", "%d-%b-%Y"):
            try:
                return datetime.strptime(clean_date, fmt)
            except ValueError:
                continue
    return datetime.now() - timedelta(days=1)


def _norm_vehicle_key(val: object) -> str:
    return re.sub(r"[\s\-]+", "", str(val or "")).upper()


def build_ops_dataframe_from_csv(
    csv_path: str,
    vehicles_df: Optional[pd.DataFrame] = None,
) -> pd.DataFrame:
    """
    Read the downloaded Indecab Duties Export CSV/Excel and transform it into
    the standardized 11-column OPS DataFrame for distance.db ingestion.

    For vehicles with multiple duties on the same day:
      - Duty Slip No : comma-separated unique Duty Ids
      - Service_Type : comma-separated unique Duty Types
      - From KM      : min positive Speed-o-meter Start Km
      - To KM        : max Speed-o-meter End Km
      - Distance (km): round(To KM - From KM, 2)
    """
    cols = [
        "Vehicle No", "Duty Slip No", "Service_Type", "Car/Bus",
        "City", "Source", "Variant", "Vehicle Type", "From KM", "To KM", "Distance (km)",
    ]
    if not csv_path or not os.path.exists(csv_path):
        logger.warning(f"[ExcelExport] Exported file not found: {csv_path}")
        return pd.DataFrame(columns=cols)

    if csv_path.lower().endswith((".xlsx", ".xls")):
        raw_df = pd.read_excel(csv_path)
    else:
        raw_df = pd.read_csv(csv_path)

    if raw_df.empty:
        logger.warning(f"[ExcelExport] Exported file is empty: {csv_path}")
        return pd.DataFrame(columns=cols)

    raw_df.columns = [str(c).strip() for c in raw_df.columns]
    raw_df["_vkey"] = raw_df.get("Vehicle Number", pd.Series(dtype=str)).apply(_norm_vehicle_key)
    raw_df["_start_km"] = pd.to_numeric(raw_df.get("Speed-o-meter Start Km"), errors="coerce").fillna(0.0)
    raw_df["_end_km"] = pd.to_numeric(raw_df.get("Speed-o-meter End Km"), errors="coerce").fillna(0.0)
    raw_df["_total_km"] = pd.to_numeric(raw_df.get("Total Speed-o-meter Km"), errors="coerce").fillna(0.0)

    grouped_map: dict[str, dict] = {}
    for vkey, grp in raw_df.groupby("_vkey", sort=False):
        if not vkey:
            continue

        duty_ids = list(dict.fromkeys(
            str(x).strip() for x in grp.get("Duty Id", [])
            if str(x).strip() and str(x).strip().lower() not in ("nan", "none")
        ))
        duty_types = list(dict.fromkeys(
            str(x).strip() for x in grp.get("Duty Type", [])
            if str(x).strip() and str(x).strip().lower() not in ("nan", "none")
        ))

        pos_starts = [float(x) for x in grp["_start_km"] if x > 0]
        pos_ends = [float(x) for x in grp["_end_km"] if x > 0]

        from_km = min(pos_starts) if pos_starts else 0.0
        to_km = max(pos_ends) if pos_ends else 0.0

        if from_km > 0 and to_km >= from_km:
            distance_km = round(to_km - from_km, 2)
        else:
            distance_km = round(float(grp["_total_km"].sum()), 2)

        grouped_map[vkey] = {
            "Vehicle No": str(grp["Vehicle Number"].iloc[0]).strip(),
            "Duty Slip No": ", ".join(duty_ids) if duty_ids else f"Duty-{vkey}",
            "Service_Type": ", ".join(duty_types),
            "From KM": from_km,
            "To KM": to_km,
            "Distance (km)": distance_km,
        }

    results: list[dict] = []
    if vehicles_df is not None and not vehicles_df.empty:
        seen_keys: set[str] = set()
        for _, mrow in vehicles_df.iterrows():
            vno = str(mrow.get(COL_VEHICLE_NO, mrow.get("Vehicle", "")) or "").strip()
            if not vno:
                continue
            vkey = _norm_vehicle_key(vno)
            if vkey in seen_keys:
                continue
            seen_keys.add(vkey)

            meta = {
                "Car/Bus": str(mrow.get(COL_CAR_BUS, "") or "").strip(),
                "City": str(mrow.get(COL_CITY, "") or "").strip(),
                "Source": str(mrow.get(COL_SOURCE, "") or "").strip(),
                "Variant": str(mrow.get(COL_VARIANT, "") or "").strip(),
                "Vehicle Type": str(mrow.get(COL_VEHICLE_TYPE, "") or "").strip(),
            }

            if vkey in grouped_map:
                g = grouped_map[vkey]
                results.append({
                    "Vehicle No": vno,
                    "Duty Slip No": g["Duty Slip No"],
                    "Service_Type": g["Service_Type"],
                    **meta,
                    "From KM": g["From KM"],
                    "To KM": g["To KM"],
                    "Distance (km)": g["Distance (km)"],
                })
            else:
                results.append({
                    "Vehicle No": vno,
                    "Duty Slip No": "No duties.",
                    "Service_Type": "",
                    **meta,
                    "From KM": 0.0,
                    "To KM": 0.0,
                    "Distance (km)": 0.0,
                })
    else:
        for g in grouped_map.values():
            results.append({
                "Vehicle No": g["Vehicle No"],
                "Duty Slip No": g["Duty Slip No"],
                "Service_Type": g["Service_Type"],
                "Car/Bus": "",
                "City": "",
                "Source": "",
                "Variant": "",
                "Vehicle Type": "",
                "From KM": g["From KM"],
                "To KM": g["To KM"],
                "Distance (km)": g["Distance (km)"],
            })

    ops_df = pd.DataFrame(results, columns=cols) if results else pd.DataFrame(columns=cols)
    active_cnt = sum(1 for r in results if r["Duty Slip No"] != "No duties.")
    total_km = round(sum(r["Distance (km)"] for r in results), 2)
    logger.info(
        f"[ExcelExport] Built OPS DataFrame: {len(ops_df)} rows "
        f"({active_cnt} vehicles with duties | Total KM: {total_km})"
    )
    return ops_df


async def run_excel_export_automation(
    page: Page,
    vehicles_df: Optional[pd.DataFrame] = None,
    yesterday_str: Optional[str] = None,
) -> pd.DataFrame:
    """
    Main entry point for Indecab Excel Export automation:
    1. Ensure logged in via EXCEL_EXPORT credentials.
    2. Click Duties -> Completed.
    3. Click settings icon next to 'ADD BOOKING' -> Export Duties.
    4. Set FromDate and ToDate to yesterday's date.
    5. Tick the required 8 columns.
    6. Rename 'Export As:' to 'Duty KM <yesterday's date>' and click EXPORT.
    7. Parse downloaded CSV into standardized 11-column OPS DataFrame (To KM - From KM).
    """
    target_dt = _parse_target_date(yesterday_str)
    logger.info("=" * 60)
    logger.info(f"[ExcelExport] Starting Indecab Duties Export for Date: {target_dt.strftime('%d-%m-%Y')}")
    logger.info("=" * 60)

    if "login" in page.url or "/app" not in page.url:
        await perform_excel_login(page, EXCEL_EXPORT)

    await navigate_to_completed_duties(page)
    await open_export_duties(page)
    await set_export_date_range(page, target_dt)
    await select_export_columns(page)
    downloaded_path = await rename_and_click_export(page, target_dt)

    logger.info(f"[ExcelExport] Finished Indecab Duties Export. File: {downloaded_path}")
    if not downloaded_path:
        return pd.DataFrame()
    return build_ops_dataframe_from_csv(downloaded_path, vehicles_df=vehicles_df)


# ─────────────────────────────────────────────────────────────────────────────
# 5. Standalone Execution Runner
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import argparse
    from playwright.async_api import async_playwright

    try:
        from app.main import get_yesterday_date_range, get_date_range, load_vehicle_data
    except ImportError:
        from main import get_yesterday_date_range, get_date_range, load_vehicle_data

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-7s | %(message)s",
        datefmt="%H:%M:%S",
    )

    parser = argparse.ArgumentParser(description="Indecab Duties Excel Export Standalone Runner")
    parser.add_argument("--date", type=str, default=None, help="Target report date (DD-MM-YYYY or YYYY-MM-DD)")
    parser.add_argument("--headless", action="store_true", default=False, help="Run browser in headless mode")
    parser.add_argument("--push-db", action="store_true", default=False, help="Upsert extracted OPS DataFrame into distance.db")
    cli_args = parser.parse_args()

    async def standalone_main():
        if cli_args.date:
            dates = get_date_range(cli_args.date)
            target_date_str = dates.get("ops_yesterday") or dates.get("yesterday_dmy")
        else:
            dates = get_yesterday_date_range()
            target_date_str = dates["yesterday_dmy"]

        vehicles_df = load_vehicle_data(EXCEL_EXPORT)

        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=cli_args.headless,
                args=["--start-maximized"],
            )
            context = await browser.new_context(no_viewport=True, accept_downloads=True)
            page = await context.new_page()

            ops_df = await run_excel_export_automation(
                page=page,
                vehicles_df=vehicles_df,
                yesterday_str=target_date_str,
            )
            print("\nExtracted OPS DataFrame preview (active duties):")
            active_preview = ops_df[ops_df["Duty Slip No"] != "No duties."] if not ops_df.empty else ops_df
            print(active_preview.head(10))

            if cli_args.push_db and not ops_df.empty:
                from database.db_manager import DatabaseManager
                from database.pipeline import standardize_ops_dataframe

                db = DatabaseManager()
                records = standardize_ops_dataframe(ops_df, target_date_str)
                upserted = db.upsert_ops_batch(records)
                print(f"\n[DB] Upserted {upserted} OPS records into distance.db for {target_date_str}.")

            await page.wait_for_timeout(2000)
            await browser.close()

    asyncio.run(standalone_main())
