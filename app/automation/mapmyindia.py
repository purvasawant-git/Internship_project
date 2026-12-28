"""
Mapmyindia InTouch NextGen Automation Module
============================================
Contains all automation steps specific to https://intouch.mapmyindia.com/nextgen/ :
- Open side navigation bar by clicking toggle icon and navigate to Reports
- Select Report: Device -> Movement Report
- Select Time: Yesterday (verify/apply yesterday date 00:00:00 to 23:59:59)
- Select ALL devices using the Select All checkbox in the Device dropdown
- Click Submit once to load the full report
- For each row in the paginated table:
    - Scroll row into view sequentially down to the bottom-most vehicle
    - Extract Registration (Vehicle No) and Total Distance(Km) directly from the row
    - Click "Next" pagination button until disabled
- Consolidate results against vehicles_df and export/return DataFrame
"""

import asyncio
import logging
import os
import re
from datetime import datetime
from typing import Optional

import pandas as pd
from playwright.async_api import Page

logger = logging.getLogger("gps_automation.mapmyindia")


# ─────────────────────────────────────────────────────────────────────────────
# STEP 1: Open Sidebar → Reports → Devices
# ─────────────────────────────────────────────────────────────────────────────

async def open_sidebar_and_navigate_to_reports(page: Page) -> bool:
    """
    1. Wait for dashboard to load after login.
    2. Check if sidebar (#hoverSideleft) is open — if closed, click #naviIcon to open.
       Target: <a id="naviIcon" class="naviIcon"> (hamburger menu icon)
    3. Click the 'Report' nav-link in the sidebar to navigate to Reports page.
    4. If 'Devices' sub-link appears, click it to enter Device Daily Summary report.
    """
    try:
        logger.info("[Mapmyindia] Waiting for dashboard and InTouch header...")
        await page.wait_for_selector('#naviIcon, a.naviIcon, #hoverSideleft', timeout=30000)
        await page.wait_for_timeout(2000)

        # Check sidebar state: is #hoverSideleft visible and wide enough?
        sidebar_state = await page.evaluate('''() => {
            const sidebar = document.getElementById('hoverSideleft') || document.querySelector('.sideleft');
            if (!sidebar) return { found: false, isOpen: false };
            const style = window.getComputedStyle(sidebar);
            const width = sidebar.offsetWidth;
            const isOpen = width > 100 && style.display !== 'none' && style.visibility !== 'hidden';
            return {
                found: true,
                width: width,
                display: style.display,
                visibility: style.visibility,
                isOpen: isOpen,
            };
        }''')
        logger.info(f"[Mapmyindia] Sidebar state: {sidebar_state}")

        if not sidebar_state.get("isOpen", False):
            logger.info("[Mapmyindia] Sidebar is closed. Clicking #naviIcon to open...")
            # Click #naviIcon — target <a id="naviIcon" class="naviIcon">
            await page.evaluate('''() => {
                const el = document.getElementById('naviIcon') ||
                           document.querySelector('a.naviIcon') ||
                           document.querySelector('#naviIcon');
                if (el) {
                    el.click();
                    el.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }));
                }
            }''')
            await page.wait_for_timeout(2000)

            # Check if opened
            post_open = await page.evaluate('''() => {
                const sidebar = document.getElementById('hoverSideleft') || document.querySelector('.sideleft');
                return sidebar ? sidebar.offsetWidth : 0;
            }''')
            logger.info(f"[Mapmyindia] Sidebar width after #naviIcon click: {post_open}px")

            if post_open < 100:
                try:
                    navi_btn = page.locator('#naviIcon, a.naviIcon').first
                    if await navi_btn.count() > 0:
                        await navi_btn.click(force=True)
                        await page.wait_for_timeout(2000)
                except Exception as e:
                    logger.debug(f"[Mapmyindia] Secondary naviIcon click: {e}")
        else:
            logger.info("[Mapmyindia] Sidebar is already open.")

        # Click "Report" in the sidebar menu
        # Target: <a class="nav-link" href="#/home/report"> with text containing "Report"
        logger.info("[Mapmyindia] Clicking 'Report' in sidebar...")

        clicked_report = await page.evaluate('''() => {
            const reportLink = document.querySelector('#hoverSideleft a[href*="#/home/report"]') ||
                               document.querySelector('a[href*="#/home/report"]') ||
                               Array.from(document.querySelectorAll('#hoverSideleft a, nav a, .sideleft a')).find(
                                   a => (a.innerText || '').toLowerCase().includes('report')
                               );
            if (reportLink) {
                reportLink.scrollIntoView({ behavior: 'instant', block: 'center' });
                reportLink.click();
                reportLink.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }));
                return true;
            }
            return false;
        }''')

        if clicked_report:
            logger.info("[Mapmyindia] Clicked Report link via JavaScript event.")
        else:
            logger.warning("[Mapmyindia] Report link not found via JS, trying Playwright locator...")
            report_nav = page.locator('#hoverSideleft a[href*="#/home/report"], a.nav-link:has-text("Report")').first
            if await report_nav.count() > 0:
                await report_nav.click(force=True)

        # Wait for the Report page / submenu to render
        await page.wait_for_timeout(4000)

        # If submenu expanded showing "Devices" (/devicereport), click "Devices"
        clicked_devices = await page.evaluate('''() => {
            const devLink = document.querySelector('a[href*="devicereport"]') ||
                            Array.from(document.querySelectorAll('a')).find(
                                a => (a.innerText || '').trim().toLowerCase() === 'devices'
                            );
            if (devLink && devLink.offsetWidth > 0) {
                devLink.click();
                devLink.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }));
                return true;
            }
            return false;
        }''')
        if clicked_devices:
            logger.info("[Mapmyindia] Clicked 'Devices' sub-link.")
            await page.wait_for_timeout(3000)

        # If not yet on devicereport, navigate to it
        if "devicereport" not in page.url:
            logger.info("[Mapmyindia] Navigating directly to devicereport route...")
            await page.goto("https://intouch.mapmyindia.com/nextgen/#/home/report/devicereport", wait_until="domcontentloaded")
            await page.wait_for_timeout(3000)

        logger.info(f"[Mapmyindia] Reached Reports section: {page.url}")
        return True

    except Exception as e:
        logger.error(f"[Mapmyindia] Navigation to Reports failed: {e}")
        return False


# ─────────────────────────────────────────────────────────────────────────────
# STEP 2: Select Report Type & Date
# ─────────────────────────────────────────────────────────────────────────────

async def select_report_and_time(page: Page, yesterday_str: str) -> bool:
    """
    1. Select Report -> Movement Report (scrolling dropdown if needed) and verify selection.
    2. Set Time -> Yesterday (DD-MM-YYYY 00:00:00 - DD-MM-YYYY 23:59:59) and verify.
    """
    try:
        # 1. Report -> Movement Report
        logger.info("[Mapmyindia] Selecting Report: Movement Report...")
        report_dropdown = page.locator('ng-select[name="Reports"], ng-select[placeholder*="Report"], form ng-select').first
        await report_dropdown.click()
        await page.wait_for_timeout(1000)

        movement_opt = page.locator('.ng-dropdown-panel .ng-option:has-text("Movement Report"), .ng-option:has-text("Movement Report")').first

        # Scroll down inside dropdown panel until Movement Report is visible
        for _ in range(10):
            if await movement_opt.count() > 0:
                try:
                    await movement_opt.scroll_into_view_if_needed()
                    break
                except Exception:
                    pass
            await page.evaluate('''() => {
                const panel = document.querySelector('.ng-dropdown-panel .ng-dropdown-panel-items, .ng-dropdown-panel .scrollable-content, .ng-dropdown-panel');
                if (panel) panel.scrollTop += 150;
            }''')
            await page.wait_for_timeout(200)

        if await movement_opt.count() > 0:
            await movement_opt.scroll_into_view_if_needed()
            await movement_opt.click()
        else:
            logger.warning("[Mapmyindia] 'Movement Report' option not found in dropdown.")
        await page.wait_for_timeout(1000)

        # Verify Report selection
        selected_report = await page.evaluate('''() => {
            const el = document.querySelector('ng-select[name="Reports"], ng-select[placeholder*="Report"]');
            return el ? el.innerText.trim() : '';
        }''')
        logger.info(f"[Mapmyindia] [VERIFIED] Report selection: '{selected_report}'")

        # 2. Time -> Yesterday
        logger.info(f"[Mapmyindia] Setting Time -> Yesterday ({yesterday_str})...")
        await page.evaluate('''([yestStr]) => {
            const dateRangeDiv = document.querySelector('#reportrange, #reportrange2, .reportRangeSec');
            if (dateRangeDiv) {
                dateRangeDiv.click();
            }

            const rangeItems = Array.from(document.querySelectorAll('.ranges li, .daterangepicker li'));
            const yestOpt = rangeItems.find(li => li.innerText && li.innerText.trim().toLowerCase() === 'yesterday') ||
                            rangeItems.find(li => li.getAttribute('data-range-key') === 'Yesterday');
            if (yestOpt) {
                yestOpt.click();
            }

            if (dateRangeDiv && window.$ && $(dateRangeDiv).data('daterangepicker')) {
                const drp = $(dateRangeDiv).data('daterangepicker');
                if (window.moment) {
                    drp.setStartDate(moment(yestStr + " 00:00:00", "DD-MM-YYYY HH:mm:ss"));
                    drp.setEndDate(moment(yestStr + " 23:59:59", "DD-MM-YYYY HH:mm:ss"));
                    drp.updateView();
                    drp.updateCalendars();
                }
            }

            const applyBtn = Array.from(document.querySelectorAll('.daterangepicker .applyBtn, button.applyBtn')).find(b => b.offsetParent !== null || b.innerText.includes('Apply'));
            if (applyBtn) {
                applyBtn.click();
            }
        }''', [yesterday_str])
        await page.wait_for_timeout(1000)

        # Verify Time selection
        selected_time = await page.evaluate('''() => {
            const el = document.querySelector('#reportrange, #reportrange2, .reportRangeSec');
            return el ? el.innerText.trim() : '';
        }''')
        logger.info(f"[Mapmyindia] [VERIFIED] Time selection: '{selected_time}'")

        return True

    except Exception as e:
        logger.error(f"[Mapmyindia] Error setting report type and time: {e}")
        return False


# ─────────────────────────────────────────────────────────────────────────────
# STEP 3: Select ALL Devices
# ─────────────────────────────────────────────────────────────────────────────

async def select_all_devices(page: Page) -> bool:
    """
    1. Open the Device dropdown (ng-select[name="device"]).
    2. Use Playwright native .click() (NOT JS dispatchEvent) on the ng-optgroup
       checkbox so Angular's reactive change detection actually fires.
       DOM target: div.ng-optgroup input[type="checkbox"]  (id="item-0")
    3. Verify at least 1 device is selected via .ng-value-label pills.
    4. Close the dropdown.
    """
    try:
        logger.info("[Mapmyindia] Opening Device dropdown to select ALL devices...")
        device_dropdown = page.locator(
            'ng-select[name="device"]:visible, ng-select[placeholder*="Device"]:visible, ng-select[placeholder="Devices"]:visible, ng-select[name="group"]:visible'
        ).first

        # Click dropdown to open it
        await device_dropdown.click()
        await page.wait_for_timeout(1200)

        # Ensure the dropdown panel is open
        panel_visible = await page.locator('.ng-dropdown-panel').count()
        if panel_visible == 0:
            logger.warning("[Mapmyindia] Dropdown panel not visible. Retrying click...")
            await device_dropdown.click(force=True)
            await page.wait_for_timeout(1200)

        # ── PRIMARY: Playwright native click on the ng-optgroup checkbox ────────
        # This correctly fires Angular's (change) and pointer events unlike JS dispatchEvent.
        # Targets the checkbox INSIDE div.ng-optgroup (the "Select All" group header).
        # The checkbox has id="item-0" in Mapmyindia's ng-select.
        optgroup_cb = page.locator(
            '.ng-dropdown-panel div.ng-optgroup input[type="checkbox"], '
            '.ng-dropdown-panel input#item-0'
        ).first

        if await optgroup_cb.count() > 0:
            logger.info("[Mapmyindia] Found ng-optgroup checkbox. Using Playwright native click...")
            await optgroup_cb.scroll_into_view_if_needed()
            await page.wait_for_timeout(300)
            await optgroup_cb.click(force=True)          # ← real pointer event; Angular detects this
            await page.wait_for_timeout(1500)
            logger.info("[Mapmyindia] Clicked ng-optgroup Select All checkbox (Playwright native).")
        else:
            # ── FALLBACK 1: click the entire ng-optgroup row (parent div) ───────
            logger.warning("[Mapmyindia] ng-optgroup checkbox not found. Trying parent div click...")
            optgroup_row = page.locator('.ng-dropdown-panel div.ng-optgroup').first
            if await optgroup_row.count() > 0:
                await optgroup_row.scroll_into_view_if_needed()
                await optgroup_row.click(force=True)
                await page.wait_for_timeout(1500)
                logger.info("[Mapmyindia] Clicked ng-optgroup parent row (fallback 1).")
            else:
                # ── FALLBACK 2: first checkbox in the entire panel ───────────────
                logger.warning("[Mapmyindia] ng-optgroup row not found. Clicking first checkbox in panel...")
                first_cb = page.locator('.ng-dropdown-panel input[type="checkbox"]').first
                if await first_cb.count() > 0:
                    await first_cb.scroll_into_view_if_needed()
                    await first_cb.click(force=True)
                    await page.wait_for_timeout(1500)
                    logger.info("[Mapmyindia] Clicked first checkbox in panel (fallback 2).")
                else:
                    logger.error("[Mapmyindia] No checkbox found in dropdown panel. Cannot select all devices.")

        # ── Verify: count selected .ng-value-label pills ────────────────────────
        selected_count = await page.evaluate('''() => {
            const pills = document.querySelectorAll(
                'ng-select[name="device"] .ng-value-label, '  +
                'ng-select[name="group"] .ng-value-label'
            );
            return pills.length;
        }''')
        logger.info(f"[Mapmyindia] [VERIFIED] Devices selected (pill count): {selected_count}")

        if selected_count == 0:
            logger.warning(
                "[Mapmyindia] No pills visible after checkbox click. "
                "Device may show a count badge (e.g. '438 selected') instead of individual pills."
            )
            # Check for a count-style badge (some ng-selects show "N items selected")
            badge_text = await page.evaluate('''() => {
                const badge = document.querySelector(
                    'ng-select[name="device"] .ng-value, '
                    'ng-select[name="group"] .ng-value, '
                    'ng-select .ng-value'
                );
                return badge ? badge.innerText.trim() : '';
            }''')
            logger.info(f"[Mapmyindia] Badge/value text: '{badge_text}'")

        # Close the dropdown panel
        await page.keyboard.press("Escape")
        await page.wait_for_timeout(500)

        return True

    except Exception as e:
        logger.error(f"[Mapmyindia] Error in select_all_devices: {e}")
        return False


# ─────────────────────────────────────────────────────────────────────────────
# STEP 4: Click Submit (with popup guard)
# ─────────────────────────────────────────────────────────────────────────────

async def click_submit(page: Page) -> bool:
    """
    Click the Submit button and wait for the report table to load.
    Also handles the 'Please select device' error popup — dismisses it and
    returns False so the caller can retry the device selection step.
    """
    try:
        logger.info("[Mapmyindia] Clicking Submit to generate report...")
        submit_btn = page.locator('#submitButton, button:has-text("Submit")').first
        if await submit_btn.count() > 0:
            await submit_btn.click()
        else:
            logger.warning("[Mapmyindia] Submit button not found via locator. Trying JS...")
            await page.evaluate('''() => {
                const btn = document.querySelector('#submitButton') ||
                            Array.from(document.querySelectorAll('button')).find(b => b.innerText.trim() === 'Submit');
                if (btn) btn.click();
            }''')

        # Wait briefly then check for "Please select device" error popup
        await page.wait_for_timeout(2000)
        popup_dismissed = await page.evaluate('''() => {
            // The popup has text "Please select device." and an OK button
            const okBtn = Array.from(document.querySelectorAll('button, .swal2-confirm, .btn-primary')).find(b =>
                (b.innerText || '').trim().toUpperCase() === 'OK'
            );
            const msgEl = document.querySelector('.swal2-content, .modal-body, .message-content, [class*="message"]');
            const hasError = msgEl && (msgEl.innerText || '').toLowerCase().includes('please select device');
            if (okBtn && (hasError || document.querySelector('[class*="swal"], [class*="modal"][style*="display: block"]'))) {
                okBtn.click();
                return true;
            }
            return false;
        }''')

        if popup_dismissed:
            logger.error(
                "[Mapmyindia] 'Please select device' popup appeared — device selection failed. "
                "Dismissing popup. Will retry device selection."
            )
            await page.wait_for_timeout(1000)
            return False   # signal to caller to retry

        # Wait for the "Please Select the Report" loader to disappear and the report table to load (up to 60s)
        logger.info("[Mapmyindia] Waiting for report loader ('Please Select the Report') to finish and table to render...")
        loader_loc = page.locator("text=Please Select the Report")
        max_wait_sec = 60
        for sec in range(max_wait_sec):
            loader_visible = False
            try:
                if await loader_loc.count() > 0 and await loader_loc.first.is_visible():
                    loader_visible = True
            except Exception:
                pass

            row_count = await _get_outer_table_row_count(page)
            if not loader_visible and row_count > 0:
                logger.info(f"[Mapmyindia] Report table loaded ({row_count} rows) after {sec + 2}s.")
                await page.wait_for_timeout(1000)
                return True

            await page.wait_for_timeout(1000)

        logger.warning("[Mapmyindia] Timed out waiting 60s for report loader to clear; proceeding anyway...")
        return True

    except Exception as e:
        logger.error(f"[Mapmyindia] Error clicking Submit: {e}")
        return False






# ─────────────────────────────────────────────────────────────────────────────
# STEP 5: Extract all vehicles row by row (Registration & Total Distance(Km))
# ─────────────────────────────────────────────────────────────────────────────

async def _get_outer_table_row_count(page: Page) -> int:
    """Return the number of visible data rows in the main report table."""
    return await page.evaluate('''() => {
        const tables = Array.from(document.querySelectorAll('table')).filter(
            t => !t.closest('.daterangepicker') &&
                 !t.classList.contains('table-condensed') &&
                 !t.classList.contains('calendar-table')
        );
        if (!tables.length) return 0;
        let mainTable = tables[0];
        for (const t of tables) {
            if ((t.querySelectorAll('tbody tr').length) > (mainTable.querySelectorAll('tbody tr').length)) {
                mainTable = t;
            }
        }
        const rows = Array.from(mainTable.querySelectorAll('tbody > tr')).filter(r =>
            !r.classList.contains('child') &&
            !r.classList.contains('details-row') &&
            r.style.display !== 'none' &&
            r.querySelectorAll('td').length > 1
        );
        return rows.length;
    }''')


async def _extract_vehicle_and_distance_from_row(page: Page, row_index: int) -> tuple[str, float]:
    """
    Scroll the row at `row_index` into view and extract directly from its cells:
      - vehicle_no: from the 'Registration' column
      - distance: from the 'Total Distance(Km)' column
    Returns (vehicle_no, distance_km).
    """
    result = await page.evaluate(r'''([rowIdx]) => {
        const tables = Array.from(document.querySelectorAll('table')).filter(
            t => !t.closest('.daterangepicker') &&
                 !t.classList.contains('table-condensed') &&
                 !t.classList.contains('calendar-table')
        );
        let mainTable = tables[0];
        for (const t of tables) {
            if (t.querySelectorAll('tbody > tr').length > mainTable.querySelectorAll('tbody > tr').length) {
                mainTable = t;
            }
        }
        if (!mainTable) return { vehicle_no: '', distance: 0.0, debug: 'No main table found' };

        const allRows = Array.from(mainTable.querySelectorAll('tbody > tr'));
        const dataRows = allRows.filter(r =>
            !r.classList.contains('child') &&
            !r.classList.contains('details-row') &&
            r.style.display !== 'none' &&
            r.querySelectorAll('td').length > 1
        );

        if (rowIdx >= dataRows.length) return { vehicle_no: '', distance: 0.0, debug: 'Row index out of bounds' };

        const targetRow = dataRows[rowIdx];
        targetRow.scrollIntoView({ behavior: 'instant', block: 'center' });

        const cells = Array.from(targetRow.querySelectorAll('td'));
        let regColIdx = -1;
        let distColIdx = -1;

        const theadRow = mainTable.querySelector('thead tr');
        if (theadRow) {
            const ths = Array.from(theadRow.children);
            for (let i = 0; i < ths.length; i++) {
                const hText = (ths[i].innerText || ths[i].textContent || '').trim().toLowerCase().replace(/\s+/g, ' ');
                if (regColIdx === -1 && (hText.includes('registration') || hText.includes('reg no') || hText === 'reg')) {
                    regColIdx = i;
                }
                if (hText.includes('total distance') || hText.includes('distance')) {
                    distColIdx = i;
                }
            }
        }
        if (regColIdx === -1 && cells.length >= 2) {
            regColIdx = 1;
        }
        if (distColIdx === -1 && cells.length > 0) {
            distColIdx = cells.length - 1;
        }

        let vehicleNo = '';
        if (regColIdx >= 0 && regColIdx < cells.length) {
            vehicleNo = (cells[regColIdx].innerText || cells[regColIdx].textContent || '').trim();
        }

        if (!vehicleNo) {
            const vehPattern = /^[A-Z]{2}[0-9]{1,2}[A-Z]{1,3}[0-9]{4,5}$/i;
            const spaceVehPattern = /^[A-Z]{2}[0-9]{1,2}\s[A-Z]{1,3}\s[0-9]{4,5}$/i;
            for (const cell of cells) {
                const txt = (cell.innerText || '').trim().replace(/\s+/g, ' ');
                const compacted = txt.replace(/\s/g, '');
                if (vehPattern.test(compacted) || spaceVehPattern.test(txt)) {
                    vehicleNo = txt;
                    break;
                }
            }
        }

        if (vehicleNo) {
            const cleanNorm = vehicleNo.replace(/\s+/g, '').toUpperCase();
            const match = cleanNorm.match(/^([A-Z]{2}[0-9]{1,2}[A-Z]{1,3}[0-9]{4})/);
            if (match) {
                vehicleNo = match[1];
            } else {
                const alphanumericOnly = cleanNorm.replace(/[^A-Z0-9]/g, '');
                vehicleNo = alphanumericOnly.slice(0, 10);
            }
        }

        let distance = 0.0;
        if (distColIdx >= 0 && distColIdx < cells.length) {
            const raw = (cells[distColIdx].innerText || cells[distColIdx].textContent || '').trim();
            const clean = raw.replace(/km/gi, '').replace(/,/g, '').trim();
            const num = parseFloat(clean);
            if (!isNaN(num) && num >= 0) {
                distance = num;
            }
        }

        return {
            vehicle_no: vehicleNo,
            distance: distance,
            debug: `regColIdx:${regColIdx}, distColIdx:${distColIdx}`
        };
    }''', [row_index])

    raw_veh = result.get("vehicle_no", "").strip()
    clean_v = raw_veh.replace(" ", "").upper()
    match = re.match(r"^([A-Z]{2}[0-9]{1,2}[A-Z]{1,3}[0-9]{4})", clean_v)
    if match:
        vehicle_no = match.group(1)
    else:
        alphanumeric_only = re.sub(r"[^A-Z0-9]", "", clean_v)
        vehicle_no = alphanumeric_only[:10] if alphanumeric_only else clean_v

    distance = round(float(result.get("distance", 0.0)), 2)
    debug = result.get("debug", "")
    logger.debug(f"[Mapmyindia] Row[{row_index}] -> '{vehicle_no}' (raw: '{raw_veh}') = {distance} km | {debug}")
    return vehicle_no, distance


async def _get_pagination_info(page: Page) -> tuple[int, int]:
    """
    Returns (current_page, total_pages) by reading the page badge (e.g. '1/22').
    Returns (0, 0) if no badge is found.
    """
    try:
        info = await page.evaluate('''() => {
            const pagePattern = /^\\s*(\\d+)\\s*\\/\\s*(\\d+)\\s*$/;
            
            // 1. Search all elements for text matching "1/22" or "1 / 22"
            const candidates = Array.from(document.querySelectorAll('button, span, a, div, li, p, strong, b'));
            for (const el of candidates) {
                const txt = (el.innerText || el.textContent || '').trim();
                const match = txt.match(pagePattern);
                if (match && el.offsetParent !== null) {
                    return {
                        curr: parseInt(match[1], 10),
                        total: parseInt(match[2], 10)
                    };
                }
            }
            
            // 2. Search inside pagination containers
            const pagers = document.querySelectorAll('.pagination, ngx-pagination, ngb-pagination, .dataTables_paginate, [class*="pagination"], [class*="pager"]');
            for (const p of pagers) {
                const match = (p.innerText || '').match(/(\\d+)\\s*\\/\\s*(\\d+)/);
                if (match) {
                    return {
                        curr: parseInt(match[1], 10),
                        total: parseInt(match[2], 10)
                    };
                }
            }
            return null;
        }''')
        if info:
            return int(info.get("curr", 0)), int(info.get("total", 0))
    except Exception as e:
        logger.debug(f"[Mapmyindia] Error reading pagination info: {e}")
    return 0, 0


async def _is_next_page_disabled(page: Page, current_page_num: int = 1) -> bool:
    """Return True if the 'Next' pagination button is disabled or last page reached."""
    try:
        # Check 1: Using page badge (e.g. 1/22, 22/22)
        curr, total = await _get_pagination_info(page)
        if total > 0 and curr > 0:
            if curr >= total:
                logger.info(f"[Mapmyindia] Page counter shows {curr}/{total} - last page reached.")
                return True
            else:
                return False

        # Check 2: Element disabled attribute / class on the Next button
        return await page.evaluate('''() => {
            const all = Array.from(document.querySelectorAll('a, button, span, li, div'));
            const nextEls = all.filter(el => {
                const t = (el.innerText || el.textContent || '').trim().toLowerCase();
                return (t === 'next' || t.startsWith('next')) && el.offsetParent !== null;
            });
            if (!nextEls.length) return true;
            
            const next = nextEls[nextEls.length - 1];
            const parent = next.closest('li') || next.parentElement;
            
            return (
                next.classList.contains('disabled') ||
                (parent && parent.classList.contains('disabled')) ||
                next.getAttribute('disabled') !== null ||
                next.getAttribute('aria-disabled') === 'true' ||
                window.getComputedStyle(next).pointerEvents === 'none' ||
                window.getComputedStyle(next).cursor === 'not-allowed'
            );
        }''')
    except Exception:
        return False


async def _click_next_page(page: Page, current_page_num: int = 1) -> bool:
    """
    Click the 'Next' pagination button at bottom right.
    Returns True if clicked and navigated to next page.
    """
    # Strategy 1: Playwright locator targeting exact "Next" text (last one on page)
    try:
        next_locs = page.locator('xpath=//*[(translate(normalize-space(text()), "NEXT", "next")="next" or normalize-space(text())="Next") and not(self::script) and not(self::style)]')
        count = await next_locs.count()
        if count > 0:
            btn = next_locs.nth(count - 1)
            await btn.scroll_into_view_if_needed()
            await btn.click(force=True)
            logger.info("[Mapmyindia] Clicked 'Next' button via locator.")
            # Wait for table / page to update
            await page.wait_for_timeout(3500)
            return True
    except Exception as e:
        logger.debug(f"[Mapmyindia] Strategy 1 Next click failed: {e}")

    # Strategy 2: JS evaluate targeting element with text 'Next'
    try:
        clicked = await page.evaluate('''() => {
            const all = Array.from(document.querySelectorAll('a, button, span, li, div'));
            const nextEls = all.filter(el => {
                const t = (el.innerText || el.textContent || '').trim().toLowerCase();
                return (t === 'next' || t.startsWith('next')) && el.offsetParent !== null;
            });
            if (nextEls.length > 0) {
                const next = nextEls[nextEls.length - 1];
                next.scrollIntoView({ behavior: 'instant', block: 'center' });
                next.click();
                next.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }));
                return true;
            }
            return false;
        }''')
        if clicked:
            logger.info("[Mapmyindia] Clicked 'Next' button via JS.")
            await page.wait_for_timeout(3500)
            return True
    except Exception as e:
        logger.warning(f"[Mapmyindia] Strategy 2 Next click failed: {e}")

    return False


async def extract_all_distances(
    page: Page,
) -> dict[str, float]:
    """
    Main extraction loop:
    - Iterates every row on every page of the Movement Report table sequentially.
    - Scrolls each row into view and extracts Registration + Total Distance(Km).
    - When all rows on current page are done, clicks 'Next' until disabled.
    - Returns dict: { vehicle_no (normalised) -> total_km }
    """
    results: dict[str, float] = {}   # norm_vehicle_no -> km
    page_num = 1
    total_extracted = 0

    while True:
        # Check current page counter from UI badge (e.g. 1/24)
        curr_badge, total_badge = await _get_pagination_info(page)
        badge_str = f"{curr_badge}/{total_badge}" if total_badge > 0 else f"{page_num}"

        row_count = await _get_outer_table_row_count(page)
        if row_count == 0:
            logger.warning(f"[Mapmyindia] No data rows found on page {page_num}. Stopping pagination.")
            break

        logger.info(f"[Mapmyindia] Processing Page {badge_str} ({row_count} rows)...")

        for row_idx in range(row_count):
            vehicle_no, distance = await _extract_vehicle_and_distance_from_row(page, row_idx)

            if vehicle_no:
                norm = vehicle_no.replace(" ", "").upper()
                results[norm] = results.get(norm, 0.0) + distance
                total_extracted += 1
                logger.info(
                    f"[Mapmyindia] [Page {badge_str} | Row {row_idx + 1:<2}/{row_count}] {vehicle_no:<12} -> {distance:.2f} km"
                )
            else:
                logger.warning(
                    f"[Mapmyindia] [Page {badge_str} | Row {row_idx + 1:<2}/{row_count}] Could not identify vehicle number."
                )

        # Check if we're on the last page before clicking Next
        is_last = await _is_next_page_disabled(page, page_num)
        if is_last:
            logger.info(
                f"[Mapmyindia] Last page reached ({badge_str}). Total extracted: {total_extracted} vehicles."
            )
            break

        # Click Next to go to the next page
        next_clicked = await _click_next_page(page, page_num)
        if not next_clicked:
            logger.warning("[Mapmyindia] Could not click Next or next page failed to load. Stopping pagination.")
            break

        page_num += 1

    logger.info(f"[Mapmyindia] Extraction complete: {len(results)} vehicles extracted across {page_num} page(s).")
    return results


# ─────────────────────────────────────────────────────────────────────────────
# MAIN ORCHESTRATION
# ─────────────────────────────────────────────────────────────────────────────

async def run_mapmyindia_automation(
    page: Page,
    vehicles_df: pd.DataFrame,
    yesterday_str: str,
    output_excel_path: Optional[str] = None,
) -> pd.DataFrame:
    """
    Orchestration routine for Mapmyindia (Movement Report):
    1. Navigate to Reports -> Devices (once).
    2. Select Report -> Movement Report and Time -> Yesterday (once).
    3. Select ALL devices via the Device dropdown Select All checkbox.
    4. Click Submit (once) to load the full report table.
    5. For each row across all paginated pages:
       a. Scroll row into view sequentially down to the bottom-most vehicle.
       b. Extract Registration + Total Distance(Km) directly from the row.
       c. After all rows on page: click Next if enabled.
    6. Match extracted vehicles to vehicles_df, save to output_excel_path (if given), and return final_df.
    """
    # ── If output_excel_path is provided, prepare destination directory and clean old file
    if output_excel_path is not None:
        os.makedirs(os.path.dirname(output_excel_path), exist_ok=True)
        if os.path.exists(output_excel_path):
            try:
                os.remove(output_excel_path)
                logger.info(f"[Mapmyindia] Removed previous file for fresh restart: {output_excel_path}")
            except Exception as e:
                logger.warning(f"[Mapmyindia] Could not remove existing file: {e}")

    # ── STEP 1: Navigate to Reports -> Devices ─────────────────────────────
    logger.info("[Mapmyindia] Step 1: Navigating to Reports -> Devices...")
    nav_success = await open_sidebar_and_navigate_to_reports(page)
    if not nav_success:
        logger.error("[Mapmyindia] Navigation to Reports failed. Retrying...")
        nav_success = await open_sidebar_and_navigate_to_reports(page)
    if not nav_success:
        logger.error("[Mapmyindia] Cannot proceed. Navigation failed twice.")
        return pd.DataFrame()

    # ── STEP 2: Select Report Type & Set Date ─────────────────────────────
    logger.info(f"[Mapmyindia] Step 2: Setting Report=Movement Report, Time=Yesterday ({yesterday_str})...")
    await select_report_and_time(page, yesterday_str=yesterday_str)

    # ── STEP 3 + 4: Select ALL Devices, then Submit ────────────────────────
    # Retry up to 3 times if "Please select device" popup appears.
    submit_ok = False
    for attempt in range(1, 4):
        logger.info(f"[Mapmyindia] Step 3 (attempt {attempt}/3): Selecting ALL devices...")
        await select_all_devices(page)

        logger.info(f"[Mapmyindia] Step 4 (attempt {attempt}/3): Clicking Submit to load the full report...")
        submit_ok = await click_submit(page)
        if submit_ok:
            break
        logger.warning(f"[Mapmyindia] Submit failed (device not selected). Retrying device selection (attempt {attempt}/3)...")
        await page.wait_for_timeout(1000)

    if not submit_ok:
        logger.error("[Mapmyindia] Device selection failed after 3 attempts. Cannot proceed.")
        return pd.DataFrame()

    # ── STEP 5: Extract all vehicles row by row across pages ──────────────
    logger.info("[Mapmyindia] Step 5: Extracting Registration and Total Distance(Km) from table...")
    extracted_map = await extract_all_distances(page=page)

    # ── STEP 6: Final consolidated save (all vehicles_df entries, 0 km for not found) ──
    logger.info(f"[Mapmyindia] Step 6: Final save. Extracted {len(extracted_map)} vehicles from table.")
    results = []
    for _, row in vehicles_df.iterrows():
        vehicle_no = str(row.get("Vehicle No", "")).strip()
        gps_vendor = str(row.get("GPS  Vendor", "Mapmyindia")).strip()
        str_corp = str(row.get("STR/Corporate", row.get("STR / Corporate", "Corporate"))).strip()

        if not vehicle_no:
            continue

        norm = vehicle_no.replace(" ", "").upper()
        if norm in extracted_map:
            total_km = round(extracted_map[norm], 2)
        else:
            total_km = "No Duty"
            logger.warning(f"[Mapmyindia] Vehicle '{vehicle_no}' not found in extracted table data (stored 'No Duty').")

        results.append({
            "Vehicle No": vehicle_no,
            "GPS Vendor": gps_vendor,
            "Date": yesterday_str,
            "Total Distance (km)": total_km,
            "STR/Corporate": str_corp,
        })

    final_df = pd.DataFrame(results) if results else pd.DataFrame(columns=["Vehicle No", "GPS Vendor", "Date", "Total Distance (km)", "STR/Corporate"])
    if output_excel_path:
        final_df.to_excel(output_excel_path, index=False, engine="openpyxl")
        logger.info(
            f"[Mapmyindia] [SUCCESS] Final file saved: {len(final_df)} records -> {output_excel_path}"
        )
    else:
        logger.info(
            f"[Mapmyindia] [SUCCESS] Extracted {len(final_df)} records into DataFrame."
        )

    return final_df


# ─────────────────────────────────────────────────────────────────────────────
# Standalone execution
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import argparse
    import sys

    app_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    project_root = os.path.dirname(app_dir)
    for _p in (project_root, app_dir):
        if _p not in sys.path:
            sys.path.insert(0, _p)

    from playwright.async_api import async_playwright
    from config import MAPMYINDIA
    try:
        from app.main import get_yesterday_date_range, get_date_range, perform_login, load_vehicle_data
    except ImportError:
        from main import get_yesterday_date_range, get_date_range, perform_login, load_vehicle_data

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-7s | %(message)s",
        datefmt="%H:%M:%S",
    )

    parser = argparse.ArgumentParser(description="Mapmyindia Movement Report Standalone Runner")
    parser.add_argument("--date", type=str, default=None, help="Target report date (DD-MM-YYYY or YYYY-MM-DD)")
    parser.add_argument("--headless", action="store_true", default=False, help="Run browser in headless mode")
    parser.add_argument("--output", type=str, default=None, help="Optional output Excel file path")
    cli_args = parser.parse_args()

    async def standalone_run():
        df = load_vehicle_data(MAPMYINDIA)
        dates = get_date_range(cli_args.date) if cli_args.date else get_yesterday_date_range()

        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=cli_args.headless,
                slow_mo=200,
                args=['--start-maximized', '--dns-result-order=ipv4first'],
            )
            context = await browser.new_context(no_viewport=True)
            page = await context.new_page()

            await perform_login(page, MAPMYINDIA)
            await page.wait_for_timeout(2000)
            await page.evaluate('document.body.style.zoom = "80%"')

            out_df = await run_mapmyindia_automation(
                page=page,
                vehicles_df=df,
                yesterday_str=dates["yesterday_dmy"],
                output_excel_path=cli_args.output,
            )
            print("\nExtracted Mapmyindia DataFrame preview:")
            print(out_df.head(10))
            await browser.close()

    asyncio.run(standalone_run())
