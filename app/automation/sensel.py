"""
Sensel Technology Automation Module
=====================================
Contains all automation steps specific to https://ui.vehicle-tracking.co.in/ :

BATCH FLOW:
  1. Login to Sensel portal.
  2. Click "Reports" in the top navigation bar.
  3. Select "Distance Report" from the "Show Report" dropdown.
  4. Set From Date to yesterday 00:00 and To Date to yesterday 23:55.
  5. Click the Vehicle-column header checkbox (selects ALL vehicles in the list).
  6. Click the "Show Report" button and wait 30 s for the report to load.
  7. Extract vehicle, Date, TotalDistance for ALL rows from the rendered table.
  8. Return a DataFrame — main.py pipeline handles DB upsert after all vendors complete.
  9. [Testing only] Save to Data/GPS_Distance/Sensel_Distance_(date).xlsx.
"""

import asyncio
import logging
import os
import re
import sys
import time
from datetime import datetime
from typing import Optional

import pandas as pd
from playwright.async_api import Page

logger = logging.getLogger("gps_automation.sensel")


# ─────────────────────────────────────────────────────────────────────────────
# Date-picker helper (unchanged — reused for From / To date selection)
# ─────────────────────────────────────────────────────────────────────────────

async def _select_sensel_datepicker(
    page: Page,
    year: str,
    month: str,
    day: str,
    target_time: str = "00:00",
    is_to_date: bool = False,
):
    """
    Select yesterday's date in the Sensel xdsoft datetimepicker and set the time
    using the right-side time scroll bar:
      - For FROM Date: Select yesterday's date, scroll time list to top, click "00:00"
      - For TO Date:   Select yesterday's date, scroll time list to bottom, click "23:55"
    """
    try:
        day_int = int(day)
        month_0idx = int(month) - 1
        year_str = str(year)
        logger.info(
            f"[Sensel] Selecting in datepicker: Day={day_int}, Month(0-idx)={month_0idx}, Year={year_str}, Time={target_time} (is_to={is_to_date})"
        )
        await page.wait_for_timeout(600)

        # Execute JS selection on the active xdsoft_datetimepicker
        result = await page.evaluate(
            """({ dayNum, monthNum, yearNum, targetTime, isTo }) => {
                // Find visible xdsoft_datetimepicker
                const pickers = Array.from(document.querySelectorAll('.xdsoft_datetimepicker')).filter(p => {
                    const st = window.getComputedStyle(p);
                    return st.display !== 'none' && st.visibility !== 'hidden' && p.offsetWidth > 0;
                });
                const picker = pickers[pickers.length - 1] || document;

                // 1. Select Day in calendar table (ignoring other month days)
                let dayClicked = false;
                const dayCells = Array.from(picker.querySelectorAll('.xdsoft_calendar td.xdsoft_date:not(.xdsoft_other_month)')).filter(td => {
                    return td.getAttribute('data-date') === String(dayNum);
                });

                if (dayCells.length > 0) {
                    dayCells[0].scrollIntoView({ block: 'nearest' });
                    dayCells[0].click();
                    dayCells[0].dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }));
                    dayClicked = true;
                } else {
                    // Fallback to any day cell with matching text
                    const anyCells = Array.from(picker.querySelectorAll('td, .day, a, span')).filter(el => {
                        return (el.innerText || '').trim() === String(dayNum) && !el.className.includes('other');
                    });
                    if (anyCells.length > 0) {
                        anyCells[0].click();
                        dayClicked = true;
                    }
                }

                // 2. Select Time in the right side scroll box
                let timeClicked = false;
                const timeBox = picker.querySelector('.xdsoft_time_box') || picker.querySelector('.xdsoft_timepicker');
                if (timeBox) {
                    if (isTo || targetTime === '23:55') {
                        timeBox.scrollTop = timeBox.scrollHeight;
                    } else {
                        timeBox.scrollTop = 0;
                    }
                    timeBox.dispatchEvent(new Event('scroll', { bubbles: true }));
                }

                // Find matching time item (e.g. 00:00 or 23:55)
                const timeItems = Array.from(picker.querySelectorAll('.xdsoft_time')).filter(t => {
                    const txt = (t.innerText || '').trim();
                    if (isTo || targetTime === '23:55') {
                        return txt === '23:55' || (t.getAttribute('data-hour') === '23' && t.getAttribute('data-minute') === '55');
                    } else {
                        return txt === '00:00' || (t.getAttribute('data-hour') === '0' && t.getAttribute('data-minute') === '0');
                    }
                });

                if (timeItems.length > 0) {
                    const timeEl = timeItems[0];
                    timeEl.scrollIntoView({ block: 'nearest' });
                    timeEl.click();
                    timeEl.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }));
                    timeClicked = true;
                }

                return { dayClicked, timeClicked };
            }""",
            {
                "dayNum": day_int,
                "monthNum": month_0idx,
                "yearNum": year_str,
                "targetTime": target_time,
                "isTo": is_to_date,
            },
        )
        logger.info(f"[Sensel] Picker selection result: {result}")
        await page.wait_for_timeout(600)

    except Exception as e:
        logger.warning(f"[Sensel] Error during popup selection: {e}")


# ─────────────────────────────────────────────────────────────────────────────
# ─────────────────────────────────────────────────────────────────────────────
# POPUP HANDLER: Information popup modal / card (clicks "Remind me later")
# ─────────────────────────────────────────────────────────────────────────────

async def dismiss_information_popup(page: Page) -> bool:
    """
    Checks if an 'Information' popup dialog / card is visible (e.g. asking for
    Name, Email ID, Address, PIN Code, etc., or showing 'To help us serve you better').
    If found, clicks the 'Remind me later' button to dismiss it and allows
    the automation flow to continue.
    """
    try:
        # Check if Information popup / card is present and visible
        has_popup = await page.evaluate("""() => {
            const isVisible = (el) => {
                if (!el) return false;
                const st = window.getComputedStyle(el);
                return st.display !== 'none' && st.visibility !== 'hidden' && el.offsetHeight > 0 && el.offsetWidth > 0;
            };

            const allElements = Array.from(document.querySelectorAll('*'));
            
            // Check for 'Remind me later' button or text
            const hasRemind = allElements.some(el => {
                const txt = (el.innerText || el.value || el.textContent || '').trim().toLowerCase();
                return txt.includes('remind me later') && isVisible(el);
            });
            if (hasRemind) return true;

            // Check for 'Information' popup with form hints
            const hasInfoHeader = allElements.some(el => {
                const txt = (el.innerText || el.textContent || '').trim();
                return (txt === 'Information' || txt.includes('To help us serve you better') || txt.includes('Alteranative Email ID')) &&
                       isVisible(el);
            });
            return hasInfoHeader;
        }""")

        if not has_popup:
            count = await page.locator(':has-text("Remind me later"), input[value*="Remind" i], button:has-text("Remind")').count()
            if count == 0:
                return False

        logger.info("[Sensel] Detected 'Information' popup / card. Clicking 'Remind me later'...")

        remind_clicked = False
        remind_selectors = [
            'button:has-text("Remind me later")',
            'input[type="button"][value="Remind me later"]',
            'input[type="button"][value*="Remind" i]',
            'input[value="Remind me later"]',
            'input[value*="Remind" i]',
            'a:has-text("Remind me later")',
            'button:has-text("Remind")',
            '.ui-dialog button:has-text("Remind me later")',
            '.ui-dialog input[value*="Remind" i]',
            'div:has-text("Information") button:has-text("Remind me later")',
            'div:has-text("Information") input[value*="Remind" i]',
        ]

        # 1. Try Playwright locators for 'Remind me later'
        for sel in remind_selectors:
            try:
                btn = page.locator(sel).first
                if await btn.count() > 0 and await btn.is_visible():
                    await btn.click(force=True, timeout=3000)
                    remind_clicked = True
                    logger.info(f"[Sensel] Clicked 'Remind me later' via selector: {sel}")
                    break
            except Exception:
                pass

        # 2. If not clicked yet, click via JavaScript
        if not remind_clicked:
            remind_clicked = await page.evaluate("""() => {
                const isVisible = (el) => {
                    if (!el) return false;
                    const st = window.getComputedStyle(el);
                    return st.display !== 'none' && st.visibility !== 'hidden' && el.offsetHeight > 0 && el.offsetWidth > 0;
                };

                const buttons = Array.from(document.querySelectorAll('button, input[type="button"], input[type="submit"], a, span, div[role="button"]'));
                const remindBtn = buttons.find(b => {
                    const txt = (b.innerText || b.value || b.textContent || '').trim().toLowerCase();
                    return txt.includes('remind me later') && isVisible(b);
                }) || buttons.find(b => {
                    const txt = (b.innerText || b.value || b.textContent || '').trim().toLowerCase();
                    return txt.includes('remind') && isVisible(b);
                });

                if (remindBtn) {
                    remindBtn.scrollIntoView({ block: 'nearest' });
                    remindBtn.click();
                    remindBtn.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }));
                    return true;
                }
                return false;
            }""")
            if remind_clicked:
                logger.info("[Sensel] Clicked 'Remind me later' via JS evaluation.")

        await page.wait_for_timeout(1000)

        # 3. Fallback: if popup is still visible, try dialog close button (x) or hide it
        still_visible = await page.evaluate("""() => {
            const isVisible = (el) => {
                if (!el) return false;
                const st = window.getComputedStyle(el);
                return st.display !== 'none' && st.visibility !== 'hidden' && el.offsetHeight > 0 && el.offsetWidth > 0;
            };

            const allElements = Array.from(document.querySelectorAll('*'));
            return allElements.some(el => {
                const txt = (el.innerText || el.value || el.textContent || '').trim().toLowerCase();
                return (txt.includes('remind me later') || txt.includes('to help us serve you better')) && isVisible(el);
            });
        }""")

        if still_visible:
            logger.info("[Sensel] Information popup still visible after 'Remind me later'; clicking close (x) / dismissing...")
            await page.evaluate("""() => {
                const closeBtns = Array.from(document.querySelectorAll(
                    '.ui-dialog-titlebar-close, .close, [aria-label="Close"], .modal-close, button.close, span.ui-icon-closethick'
                ));
                for (const btn of closeBtns) {
                    if (btn.offsetHeight > 0 && btn.offsetWidth > 0) {
                        btn.click();
                        return;
                    }
                }
                // If modal dialog container is present, hide it directly
                const dialogs = Array.from(document.querySelectorAll('.ui-dialog, .modal, div[role="dialog"]'));
                for (const d of dialogs) {
                    const txt = (d.innerText || '').toLowerCase();
                    if (txt.includes('information') || txt.includes('to help us serve you better')) {
                        const cb = d.querySelector('.ui-dialog-titlebar-close, .close, button');
                        if (cb) {
                            cb.click();
                        } else {
                            d.style.display = 'none';
                        }
                    }
                }
                // Also clean up any overlay backdrop
                document.querySelectorAll('.ui-widget-overlay, .modal-backdrop').forEach(el => {
                    try { el.remove(); } catch(e) {}
                });
            }""")
            await page.wait_for_timeout(800)

        logger.info("[Sensel] 'Information' popup handled successfully.")
        return True

    except Exception as e:
        logger.debug(f"[Sensel] Error handling Information popup: {e}")
        return False


# ─────────────────────────────────────────────────────────────────────────────
# STEP 1: Navigate to Reports tab
# ─────────────────────────────────────────────────────────────────────────────

async def navigate_to_reports_tab(page: Page) -> bool:
    """
    Click the "Reports" link in the Sensel top navigation bar.
    The Reports tab is the first item to the right of "Vehicle" below KPIs.
    Returns True if navigation succeeded.
    """
    # Check and dismiss Information popup if it appeared after login
    await dismiss_information_popup(page)

    logger.info("[Sensel] Clicking 'Reports' in top navigation bar...")
    try:
        try:
            await page.wait_for_selector('a:has-text("Reports"), li a:has-text("Reports"), #Menu1', timeout=15000)
        except Exception:
            pass

        # Try multiple selectors for the Reports nav link
        selectors = [
            'a:text-is("Reports")',
            'li a:has-text("Reports")',
            'nav a:has-text("Reports")',
            '.nav a:has-text("Reports")',
            'a[href*="Report"]:not([href*="Show"]):not([href*="Detail"])',
            'ul.nav li a:has-text("Reports")',
        ]
        clicked = False
        for sel in selectors:
            try:
                loc = page.locator(sel).first
                if await loc.count() > 0:
                    await loc.wait_for(state="visible", timeout=5000)
                    await loc.click(force=True)
                    clicked = True
                    logger.info(f"[Sensel] Clicked Reports via selector: {sel}")
                    break
            except Exception:
                pass

        if not clicked:
            # JS fallback — find nav link whose text is exactly "Reports"
            clicked = await page.evaluate("""() => {
                const links = Array.from(document.querySelectorAll('a, li, span, button'));
                const target = links.find(el => {
                    const txt = (el.innerText || el.textContent || '').trim();
                    return txt === 'Reports' || txt === 'Report';
                });
                if (target) {
                    target.scrollIntoView();
                    target.click();
                    return true;
                }
                return false;
            }""")

        if clicked:
            try:
                await page.wait_for_selector('[id$=ddlReports], select[name*="Report" i], #grid_json', timeout=15000)
                logger.info("[Sensel] [SUCCESS] Reports tab clicked and reports page confirmed.")
            except Exception:
                await page.wait_for_timeout(3000)
                logger.info("[Sensel] [SUCCESS] Reports tab clicked.")
        else:
            logger.warning("[Sensel] Could not find Reports tab — proceeding anyway.")

        await dismiss_information_popup(page)
        return True

    except Exception as e:
        logger.error(f"[Sensel] navigate_to_reports_tab failed: {e}")
        return False


# ─────────────────────────────────────────────────────────────────────────────
# STEP 2: Select Distance Report, set dates, select all vehicles, Show Report
# ─────────────────────────────────────────────────────────────────────────────

async def open_distance_report(page: Page, yesterday_ymd: str) -> bool:
    """
    On the Reports page:
      1. Select "Distance Report" from the Report dropdown.
      2. Set From Date = yesterday 00:00, To Date = yesterday 23:55.
      3. Click the header checkbox to select ALL vehicles.
      4. Click the "Show Report" button.
      5. Wait 30 seconds for the report to load.
    Returns True if all steps completed without error.
    """
    try:
        await dismiss_information_popup(page)
        parts = yesterday_ymd.split("-")
        yest_year, yest_month, yest_day = parts[0], parts[1], parts[2]
        formatted_from = f"{yest_day.zfill(2)}/{yest_month.zfill(2)}/{yest_year} 12:00:01 am"
        formatted_to   = f"{yest_day.zfill(2)}/{yest_month.zfill(2)}/{yest_year} 11:55:19 pm"
        logger.info(f"[Sensel] Target date range: FROM {formatted_from} | TO {formatted_to}")

        # ── Dedicated helper to strictly enforce 'Day' radio button ─────────
        async def _ensure_day_radio_selected() -> bool:
            """
            Strictly target and enforce 'Day' radio button throughout the entire flow.
            Target: <td class="GenricFont byTripOrDayTd"><input type="radio" name="byTripOrDay" value="Day">
            Unselects 'trip' and strictly selects 'Day', dispatching click and change events,
            and setting jQuery property to ensure Sensel always processes 'Day'.
            """
            try:
                # 1. Direct DOM and jQuery strict selection
                res = await page.evaluate("""() => {
                    const jq = window.jQuery || window.$;
                    const tripRadio = document.querySelector('td.byTripOrDayTd input[name="byTripOrDay"][value="trip"], input[name="byTripOrDay"][value="trip"]');
                    const dayRadio = document.querySelector('td.byTripOrDayTd input[name="byTripOrDay"][value="Day"], input[name="byTripOrDay"][value="Day"]');
                    
                    if (tripRadio) {
                        tripRadio.checked = false;
                        tripRadio.removeAttribute('checked');
                    }
                    if (dayRadio) {
                        dayRadio.checked = true;
                        dayRadio.setAttribute('checked', 'checked');
                        dayRadio.dispatchEvent(new Event('change', { bubbles: true }));
                        dayRadio.dispatchEvent(new Event('click', { bubbles: true }));
                    }

                    if (jq) {
                        try {
                            jq('input[name="byTripOrDay"][value="trip"]').prop('checked', false).removeAttr('checked');
                            jq('input[name="byTripOrDay"][value="Day"]').prop('checked', true).attr('checked', 'checked').trigger('change').trigger('click');
                        } catch(e) {}
                    }

                    const checkedVal = document.querySelector('input[name="byTripOrDay"]:checked')?.value;
                    return checkedVal === 'Day';
                }""")

                # 2. Playwright locator check
                day_loc = page.locator('td.byTripOrDayTd input[name="byTripOrDay"][value="Day"], input[name="byTripOrDay"][value="Day"]').first
                if await day_loc.count() > 0:
                    await day_loc.check(force=True)

                logger.info(f"[Sensel] Strictly ensured 'Day' radio button is checked (status: {res})")
                return bool(res)
            except Exception as e:
                logger.debug(f"[Sensel] Note on Day radio selection: {e}")
                return False

        # ── 2a. Select "Distance Report" from the dropdown ──────────────────
        logger.info("[Sensel] Selecting 'Distance Report' from Report dropdown...")
        report_selected = False

        # Try <select> element first
        for sel in ['select[name*="Report"]', 'select[id*="Report"]', 'select[id*="report"]', 'select']:
            try:
                loc = page.locator(sel).first
                if await loc.count() > 0 and await loc.is_visible():
                    await loc.select_option(label="Distance Report")
                    report_selected = True
                    logger.info(f"[Sensel] Distance Report selected via <select> ({sel}).")
                    break
            except Exception:
                pass

        if not report_selected:
            # Try custom dropdown (div/li based)
            report_selected = await page.evaluate("""() => {
                // Try native <select>
                const selects = Array.from(document.querySelectorAll('select'));
                for (const sel of selects) {
                    const opts = Array.from(sel.options);
                    const opt = opts.find(o => (o.text || '').toLowerCase().includes('distance'));
                    if (opt) {
                        sel.value = opt.value;
                        sel.dispatchEvent(new Event('change', { bubbles: true }));
                        return true;
                    }
                }
                // Try clicking dropdown trigger
                const triggers = Array.from(document.querySelectorAll('[data-toggle="dropdown"], .dropdown-toggle, .select2-selection'));
                for (const t of triggers) {
                    const parent = t.closest('.dropdown, .select2');
                    if (parent && (parent.innerText || '').toLowerCase().includes('report')) {
                        t.click();
                        break;
                    }
                }
                // Try clicking "Distance Report" text directly
                const items = Array.from(document.querySelectorAll('li, option, .dropdown-item, a'));
                const dist = items.find(el => (el.innerText || el.textContent || '').trim().toLowerCase().includes('distance report'));
                if (dist) { dist.click(); return true; }
                return false;
            }""")

        await page.wait_for_timeout(1000)
        await _ensure_day_radio_selected()

        # ── 2b. Set FROM Date ───────────────────────────────────────────────
        await dismiss_information_popup(page)
        logger.info("[Sensel] Setting From Date...")
        from_input = None
        for sel in [
            'input[id*="FromDate"]', 'input[id*="fromDate"]', 'input[id*="from_date"]',
            'input[name*="FromDate"]', 'input[name*="from"]',
            'input[placeholder*="From"]', 'input[placeholder*="from"]',
        ]:
            try:
                loc = page.locator(sel).first
                if await loc.count() > 0 and await loc.is_visible():
                    from_input = loc
                    break
            except Exception:
                pass

        # Fallback: first date input on page (excluding modal dialogs)
        if from_input is None:
            all_text_inputs = page.locator('input[type="text"]:not(.ui-dialog input):not(.modal input):not(div[role="dialog"] input)')
            cnt = await all_text_inputs.count()
            if cnt > 0:
                from_input = all_text_inputs.first

        if from_input and await from_input.count() > 0:
            try:
                await from_input.click(force=True, timeout=5000)
                await page.wait_for_timeout(300)
            except Exception:
                pass
            # Fill the From Date value directly
            try:
                await from_input.fill(formatted_from)
                await page.evaluate(
                    "([el, val]) => { if(el){ el.value=val; el.dispatchEvent(new Event('change',{bubbles:true})); } }",
                    [await from_input.element_handle(), formatted_from],
                )
            except Exception:
                pass
        else:
            logger.warning("[Sensel] Could not find From Date input.")

        await page.wait_for_timeout(600)

        # ── 2c. Set TO Date ─────────────────────────────────────────────────
        await dismiss_information_popup(page)
        logger.info("[Sensel] Setting To Date...")
        to_input = None
        for sel in [
            'input[id*="ToDate"]', 'input[id*="toDate"]', 'input[id*="to_date"]',
            'input[name*="ToDate"]', 'input[name*="to"]',
            'input[placeholder*="To"]', 'input[placeholder*="to"]',
        ]:
            try:
                loc = page.locator(sel).first
                if await loc.count() > 0 and await loc.is_visible():
                    to_input = loc
                    break
            except Exception:
                pass

        # Fallback: second text input (excluding modal dialogs)
        if to_input is None:
            all_text_inputs = page.locator('input[type="text"]:not(.ui-dialog input):not(.modal input):not(div[role="dialog"] input)')
            cnt = await all_text_inputs.count()
            if cnt >= 2:
                to_input = all_text_inputs.nth(1)

        if to_input and await to_input.count() > 0:
            try:
                await to_input.click(force=True, timeout=5000)
                await page.wait_for_timeout(300)
            except Exception:
                pass
            # Fill the To Date value directly
            try:
                await to_input.fill(formatted_to)
                await page.evaluate(
                    "([el, val]) => { if(el){ el.value=val; el.dispatchEvent(new Event('change',{bubbles:true})); } }",
                    [await to_input.element_handle(), formatted_to],
                )
            except Exception:
                pass
        else:
            logger.warning("[Sensel] Could not find To Date input.")

        await page.wait_for_timeout(600)

        # ── 2d. Strictly select "Day" radio button ──────────────────────────
        await _ensure_day_radio_selected()
        await page.wait_for_timeout(500)

        # ── 2e. Select ALL vehicles via #selectAll checkbox & pqGrid ────────
        async def _select_all_vehicles() -> bool:
            """
            Ensure ALL vehicles are selected.
            1. Enforces 'Day' radio button is strictly checked before grid loading.
            2. Waits for loading overlays/spinners to disappear so the grid isn't mid-render.
            3. Waits for vehicle row checkboxes (.pq-grid-row input.chck) to be visible in DOM.
            4. Waits for grid rendering stabilization.
            5. Populates pqGrid internal selection data model (rowData[1] = rowData.VehicleID,
               pqGrid selection add, jStorage set chkValues = 'SelectAll') to match Sensel's internal logic.
            6. Checks all #selectAll and .chck checkboxes in the DOM.
            7. Re-enforces 'Day' radio button.
            8. Verifies selection count and returns True if vehicles are selected.
            """
            # Strict Day radio check before grid selection
            await dismiss_information_popup(page)
            await _ensure_day_radio_selected()

            logger.info("[Sensel] 1. Waiting for loading overlays to disappear...")
            try:
                for sel in ['.loading-overlay', '.pq-grid-loading', '#loadingDiv', '.loader', '.blockUI', '.loadmask']:
                    loc = page.locator(sel)
                    if await loc.count() > 0:
                        try:
                            await loc.first.wait_for(state="hidden", timeout=10000)
                        except Exception:
                            pass
            except Exception:
                pass

            logger.info("[Sensel] 2. Waiting for vehicle rows to render in DOM...")
            try:
                await page.wait_for_selector(
                    '.pq-grid-row input.chck, input[name="chk"].chck, #selectAll',
                    state='visible',
                    timeout=25000
                )
            except Exception as e:
                logger.warning(f"[Sensel] Timeout waiting for vehicle checkboxes: {e}")

            # Settle wait for AJAX row rendering
            await page.wait_for_timeout(1500)

            logger.info("[Sensel] 3. Selecting all vehicles via pqGrid data model & DOM checkboxes...")
            result = await page.evaluate("""() => {
                const jq = window.jQuery || window.$;
                const $g = jq ? jq("#grid_json") : null;
                let pqCount = 0;
                if ($g && $g.length && $g.pqGrid) {
                    const seldata = $g.pqGrid("option", "dataModel.data");
                    if (seldata && seldata.length) {
                        for (let i = 0; i < seldata.length; i++) {
                            seldata[i][1] = seldata[i].VehicleID;
                            seldata[i].Select = seldata[i].VehicleID;
                            $g.pqGrid("selection", { type: 'row', method: 'add', rowIndx: i });
                            $g.pqGrid("refreshCell", { rowIndx: i, dataIndx: 1 });
                            pqCount++;
                        }
                        if (jq.jStorage) {
                            jq.jStorage.set("ReportMasterVehListdata", seldata);
                            jq.jStorage.set("chkValues", "SelectAll");
                        }
                    }
                }

                // Check all DOM checkboxes
                const selectAlls = Array.from(document.querySelectorAll('#selectAll, .selectAll'));
                for (const sa of selectAlls) {
                    sa.checked = true;
                }
                const rowCbs = Array.from(document.querySelectorAll('.pq-grid-row input.chck, input[name="chk"].chck'));
                for (const cb of rowCbs) {
                    cb.checked = true;
                }

                return {
                    pqRowsSelected: pqCount,
                    totalDomRows: rowCbs.length,
                    checkedDomRows: rowCbs.filter(c => c.checked).length
                };
            }""")
            logger.info(f"[Sensel] Selection result: {result}")

            # Strict Day radio check after grid selection
            await _ensure_day_radio_selected()

            await page.wait_for_timeout(600)
            return (result.get("pqRowsSelected", 0) > 0) or (result.get("checkedDomRows", 0) > 0)

        await _select_all_vehicles()
        await page.wait_for_timeout(800)

        # ── 2f. Click "Show Report" (with retry if popup fires) ─────────────
        async def _click_show_report() -> bool:
            """Click the Show Report button. Returns True if clicked."""
            await dismiss_information_popup(page)
            # Strictly enforce 'Day' radio button immediately before clicking Show Report
            await _ensure_day_radio_selected()

            for sel in [
                '#ShowReport',
                'input[value="Show Report"]',
                'button:text-is("Show Report")',
                'input[type="button"][value="Show Report"]',
                'button:has-text("Show Report")',
                'a:has-text("Show Report")',
                '#showReport',
                'input[id*="showReport" i]',
                'button[id*="showReport" i]',
            ]:
                try:
                    loc = page.locator(sel).first
                    if await loc.count() > 0 and await loc.is_visible():
                        await loc.click(force=True, no_wait_after=True)
                        logger.info(f"[Sensel] 'Show Report' clicked via: {sel}")
                        return True
                except Exception:
                    pass

            clicked = await page.evaluate("""() => {
                const btn = document.querySelector('#ShowReport') || document.querySelector('input[value="Show Report"]');
                if (btn) { btn.click(); return true; }
                const els = Array.from(document.querySelectorAll(
                    'button, input[type="button"], input[type="submit"], a'
                ));
                const target = els.find(el => {
                    const txt = (el.innerText || el.value || '').trim().toLowerCase();
                    return txt === 'show report' || txt === 'show';
                });
                if (target) { target.click(); return true; }
                return false;
            }""")
            if clicked:
                logger.info("[Sensel] 'Show Report' clicked via JS fallback.")
            return clicked

        async def _popup_visible() -> bool:
            """Return True if the 'Select atleast one row.!' info popup is visible."""
            try:
                pop_loc = page.locator('text="Select atleast one row.!"')
                if await pop_loc.count() > 0 and await pop_loc.first.is_visible():
                    return True
            except Exception:
                pass

            try:
                return await page.evaluate("""() => {
                    const bodyText = (document.body.innerText || '').toLowerCase();
                    if (bodyText.includes('select atleast one row')
                            || bodyText.includes('select at least one row')) {
                        return true;
                    }
                    const dialogs = Array.from(document.querySelectorAll(
                        '.msgBox, .ui-dialog, div[role="dialog"], .modal, .dialog'
                    ));
                    for (const d of dialogs) {
                        const txt = (d.innerText || '').toLowerCase();
                        if (txt.includes('atleast one row') || txt.includes('at least one row')) {
                            return true;
                        }
                    }
                    return false;
                }""")
            except Exception:
                return False

        async def _dismiss_popup() -> None:
            """Click OK in the 'Select atleast one row.!' popup and remove it."""
            try:
                # 1. Playwright click on OK button
                for sel in [
                    '.msgBox input[value="Ok"]',
                    '.msgBox input[type="button"]',
                    '.msgBox button',
                    'input[type="button"][value="Ok"]',
                    'input[type="button"][value="OK"]',
                    'button:text-is("Ok")',
                    'button:text-is("OK")',
                    '.ui-dialog button',
                ]:
                    try:
                        loc = page.locator(sel).first
                        if await loc.count() > 0 and await loc.is_visible():
                            await loc.click(force=True)
                            logger.info(f"[Sensel] Dismissed popup via: {sel}")
                            await page.wait_for_timeout(400)
                            return
                    except Exception:
                        pass
            except Exception as e:
                logger.debug(f"[Sensel] Playwright dismiss popup: {e}")

            # 2. JS fallback to click OK and remove any dialog containers
            try:
                await page.evaluate("""() => {
                    const btns = Array.from(document.querySelectorAll(
                        '.msgBox button, .msgBox input[type="button"], .ui-dialog button, button, input[type="button"]'
                    ));
                    const okBtn = btns.find(b => {
                        const txt = (b.innerText || b.value || '').trim().toLowerCase();
                        return txt === 'ok' || txt === 'okay';
                    });
                    if (okBtn) {
                        try { okBtn.click(); } catch(e) {}
                    }

                    // Remove popup elements and overlay
                    document.querySelectorAll('.msgBox, .msgBoxBackGround, .ui-widget-overlay').forEach(el => {
                        try { el.remove(); } catch(e) {}
                    });
                    document.querySelectorAll('.ui-dialog').forEach(d => {
                        const txt = (d.innerText || '').toLowerCase();
                        if (txt.includes('atleast one row') || txt.includes('at least one row')) {
                            const closeBtn = d.querySelector('.ui-dialog-titlebar-close');
                            if (closeBtn) { try { closeBtn.click(); } catch(e) {} } else { try { d.remove(); } catch(e) {} }
                        }
                    });
                }""")
                logger.info("[Sensel] Dismissed popup via JS cleanup.")
            except Exception as e:
                logger.warning(f"[Sensel] JS dismiss popup error: {e}")

            await page.wait_for_timeout(600)

        # Retry loop: click Show Report → check popup → dismiss → re-check checkbox → retry
        max_attempts = 4
        report_loaded = False
        for attempt in range(1, max_attempts + 1):
            logger.info(f"[Sensel] Show Report attempt {attempt}/{max_attempts}...")
            # Re-verify and ensure checkboxes are checked before each attempt
            await _select_all_vehicles()
            await page.wait_for_timeout(600)

            await _click_show_report()

            # Give the site up to 2.5 s to show the popup (fast check, not 30 s wait)
            await page.wait_for_timeout(2500)

            if await _popup_visible():
                logger.warning(
                    f"[Sensel] [Attempt {attempt}] 'Select atleast one row.!' popup detected. "
                    "Dismissing and re-selecting all vehicles..."
                )
                await _dismiss_popup()
                await page.wait_for_timeout(800)
                # Re-select vehicles
                await _select_all_vehicles()
                await page.wait_for_timeout(800)
                # Loop back to retry Show Report
                continue

            # No popup — report is loading dynamically
            logger.info(f"[Sensel] No popup on attempt {attempt}. Waiting for report to finish loading...")

            # Dynamic wait: poll for spinner/loader to disappear AND report table to render
            max_wait_seconds = 180
            poll_interval = 5.0
            start_time = time.time()
            report_loaded = False

            # Wait initially for request/navigation to start
            try:
                await page.wait_for_load_state("domcontentloaded", timeout=15000)
            except Exception:
                pass
            await page.wait_for_timeout(3000)

            while (time.time() - start_time) < max_wait_seconds:
                # 1. Check if any loading spinner/overlay is visible
                try:
                    is_loading = await page.evaluate("""() => {
                        const isVisible = (el) => {
                            if (!el) return false;
                            const style = window.getComputedStyle(el);
                            const rect = el.getBoundingClientRect();
                            return style && style.display !== 'none' && style.visibility !== 'hidden'
                                   && style.opacity !== '0' && rect.width > 0 && rect.height > 0;
                        };

                        // Check overlay / loader classes
                        const loadingSelectors = [
                            '.blockUI', '.blockOverlay', '.blockPage',
                            '.loading', '.loader', '.loading-overlay', '.pq-grid-loading',
                            '#loadingDiv', '#divLoading', '#loading', '#loader', '#wait',
                            'div[class*="loading" i]', 'div[id*="loading" i]',
                            'div[class*="loader" i]', 'div[id*="loader" i]',
                            '.loadmask', '.spinner', '#spinner',
                        ];
                        for (const sel of loadingSelectors) {
                            for (const el of document.querySelectorAll(sel)) {
                                if (isVisible(el)) return true;
                            }
                        }

                        // Check elements with text "LOADING"
                        for (const el of document.querySelectorAll('div, span, p, h1, h2, h3, b')) {
                            if (el.children.length <= 2) {
                                const txt = (el.innerText || el.textContent || '').trim().toUpperCase();
                                if (txt === 'LOADING' || txt === 'L O A D I N G' || txt.includes('LOADING')) {
                                    if (isVisible(el)) return true;
                                }
                            }
                        }

                        return false;
                    }""")
                except Exception:
                    is_loading = True

                # 2. Check if the report table is rendered with at least 1 valid row
                try:
                    table_has_data = await page.evaluate("""() => {
                        const tables = Array.from(document.querySelectorAll('table, .pq-grid'));
                        for (const t of tables) {
                            const rows = t.querySelectorAll('tbody tr, tr, .pq-grid-row');
                            if (rows.length < 2) continue;
                            const thText = (t.innerText || '').toLowerCase();
                            if ((thText.includes('totaldistance') || thText.includes('distance') || thText.includes('total distance'))
                                && (thText.includes('vehicle') || thText.includes('date'))) {
                                for (let i = 1; i < rows.length; i++) {
                                    const cells = rows[i].querySelectorAll('td');
                                    if (cells.length >= 3) return true;
                                }
                            }
                        }
                        return false;
                    }""")
                except Exception:
                    table_has_data = False

                elapsed = int(time.time() - start_time)
                if is_loading:
                    logger.info(f"[Sensel] Loading spinner active... (elapsed: {elapsed}s)")
                elif table_has_data:
                    logger.info(f"[Sensel] [SUCCESS] Report table rendered and ready! (elapsed: {elapsed}s)")
                    report_loaded = True
                    break
                else:
                    logger.info(f"[Sensel] Waiting for report table to render... (elapsed: {elapsed}s)")

                await page.wait_for_timeout(int(poll_interval * 1000))

            # Extra settle time
            await page.wait_for_timeout(2000)
            break

        if not report_loaded:
            logger.warning("[Sensel] All Show Report attempts exhausted; extracting whatever is on the page.")

        logger.info("[Sensel] [SUCCESS] Distance Report flow complete.")
        return True

    except Exception as e:
        logger.error(f"[Sensel] open_distance_report failed: {e}")
        return False


# ─────────────────────────────────────────────────────────────────────────────
# STEP 3: Extract Vehicle No + Distance from YUI3 datatable
# ─────────────────────────────────────────────────────────────────────────────

async def extract_distance_report_table(
    page: Page,
    target_vehicles: Optional[list[str]] = None,
) -> dict[str, tuple[str, float]]:
    """
    Extract Vehicle No -> (Date, TotalDistance) from the rendered YUI3 datatable.

    Uses class-based selectors on the YUI3 datatable structure:
      - Table:    table.yui3-datatable-table
      - Vehicle:  td.yui3-datatable-col-vehicle
      - Distance: td.yui3-datatable-col-TotalDistance

    Single-pass JS evaluation scans all rows in one call for optimal performance
    (172+ rows without per-row round-trips).

    Returns dict { normalized_vehicle_no -> (date_str, total_km) }
    """
    extracted: dict[str, tuple[str, float]] = {}

    logger.info("[Sensel] Extracting from YUI3 datatable (class-based selectors)...")

    try:
        # Wait for the YUI3 datatable to be present in DOM
        try:
            await page.wait_for_selector(
                "table.yui3-datatable-table td.yui3-datatable-col-vehicle",
                state="attached",
                timeout=30_000,
            )
            logger.info("[Sensel] YUI3 datatable with vehicle cells detected in DOM.")
        except Exception:
            logger.warning("[Sensel] Timeout waiting for YUI3 datatable cells. Attempting extraction anyway...")

        # Give a moment for all rows to render
        await page.wait_for_timeout(2000)

        # Single-pass JS extraction: scan every <tr> in the datatable,
        # pull text from .yui3-datatable-col-vehicle and .yui3-datatable-col-TotalDistance cells.
        raw_rows = await page.evaluate(r'''() => {
            const table = document.querySelector('table.yui3-datatable-table');
            if (!table) return { error: 'YUI3 datatable table not found' };

            const tbody = table.querySelector('tbody.yui3-datatable-data');
            if (!tbody) return { error: 'tbody.yui3-datatable-data not found' };

            const rows = Array.from(tbody.querySelectorAll('tr'));
            const results = [];

            for (const tr of rows) {
                const vehicleCell = tr.querySelector('td.yui3-datatable-col-vehicle');
                const distCell    = tr.querySelector('td.yui3-datatable-col-TotalDistance');

                if (!vehicleCell || !distCell) continue;

                // Read text: prefer title attribute (tooltip), then innerText, then textContent
                const vehText  = (vehicleCell.getAttribute('title') || vehicleCell.innerText || vehicleCell.textContent || '').trim();
                const distText = (distCell.getAttribute('title') || distCell.innerText || distCell.textContent || '').trim();

                if (vehText) {
                    results.push({ vehicle: vehText, distance: distText });
                }
            }

            return { rows: results, totalRows: rows.length };
        }''')

        if isinstance(raw_rows, dict) and "error" in raw_rows:
            logger.error(f"[Sensel] JS extraction error: {raw_rows['error']}")
            # Capture debug screenshot
            try:
                debug_path = os.path.join(
                    os.path.dirname(os.path.abspath(__file__)),
                    "debug_sensel_extraction.png",
                )
                await page.screenshot(path=debug_path)
                logger.info(f"[Sensel] Debug screenshot saved: {debug_path}")
            except Exception:
                pass
            return extracted

        # ── Gateway error guard ──────────────────────────────────────────────
        # Sensel portal occasionally renders a "Gateway" / "Bad Gateway" error
        # page instead of the report table. Browser-refresh recovers it and
        # extraction resumes from exactly where it stopped (table still in DOM
        # after reload if session is still alive).
        try:
            page_text = await page.evaluate("() => document.body.innerText || ''")
            if any(kw in page_text for kw in ("Gateway", "gateway", "Bad Gateway", "502", "504")):
                logger.warning("[Sensel] Gateway error detected on page. Triggering browser refresh and retrying extraction...")
                await page.reload(wait_until="domcontentloaded", timeout=30_000)
                await page.wait_for_timeout(3000)
                # Re-run the same JS extraction after page recovers
                raw_rows = await page.evaluate(r'''() => {
                    const table = document.querySelector('table.yui3-datatable-table');
                    if (!table) return { error: 'YUI3 datatable table not found (post-gateway-refresh)' };
                    const tbody = table.querySelector('tbody.yui3-datatable-data');
                    if (!tbody) return { error: 'tbody.yui3-datatable-data not found (post-gateway-refresh)' };
                    const rows = Array.from(tbody.querySelectorAll('tr'));
                    const results = [];
                    for (const tr of rows) {
                        const vehicleCell = tr.querySelector('td.yui3-datatable-col-vehicle');
                        const distCell    = tr.querySelector('td.yui3-datatable-col-TotalDistance');
                        if (!vehicleCell || !distCell) continue;
                        const vehText  = (vehicleCell.getAttribute('title') || vehicleCell.innerText || vehicleCell.textContent || '').trim();
                        const distText = (distCell.getAttribute('title') || distCell.innerText || distCell.textContent || '').trim();
                        if (vehText) results.push({ vehicle: vehText, distance: distText });
                    }
                    return { rows: results, totalRows: rows.length };
                }''')
                if isinstance(raw_rows, dict) and "error" in raw_rows:
                    logger.error(f"[Sensel] Post-gateway-refresh extraction still failed: {raw_rows['error']}")
                    return extracted
                logger.info("[Sensel] Gateway recovered — re-extraction succeeded after browser refresh.")
        except Exception as gw_err:
            logger.debug(f"[Sensel] Gateway check skipped: {gw_err}")

        rows_data = raw_rows.get("rows", [])
        total_rows = raw_rows.get("totalRows", 0)
        logger.info(f"[Sensel] JS scanned {total_rows} <tr> rows, extracted {len(rows_data)} vehicle-distance pairs.")

        # Parse each row into the result dict
        for row in rows_data:
            veh_raw = str(row.get("vehicle", "")).strip()
            dist_raw = str(row.get("distance", "")).strip()

            if not veh_raw:
                continue

            # Normalize vehicle number: remove spaces, uppercase
            norm_veh = veh_raw.replace(" ", "").upper()

            # Parse distance: strip non-numeric chars except dot
            dist_clean = re.sub(r"[^\d.]", "", dist_raw)
            try:
                km = float(dist_clean) if dist_clean else 0.0
            except ValueError:
                km = 0.0

            # Store (use empty date string since Distance Report may not have per-row dates)
            extracted[norm_veh] = ("", km)

        # Log summary
        nonzero = [(k, v[1]) for k, v in extracted.items() if v[1] > 0]
        logger.info(
            f"[Sensel] Extraction SUCCESS: {len(extracted)} vehicles total, "
            f"{len(nonzero)} with non-zero distance."
        )
        if nonzero:
            logger.info(f"[Sensel] Sample non-zero distances: {nonzero[:5]}")
        if extracted and not nonzero:
            logger.warning("[Sensel] WARNING: All extracted distances are 0.0 — check page rendering!")

    except Exception as e:
        logger.error(f"[Sensel] Extraction exception: {e}")

    return extracted


# ─────────────────────────────────────────────────────────────────────────────
# Session helpers (unchanged)
# ─────────────────────────────────────────────────────────────────────────────

async def _is_logged_out(page: Page) -> bool:
    """
    Detect whether the Sensel portal has logged us out — URL-based only.
    Logged IN  → Landing.aspx  OR  ShowDetailRouteReport.aspx
    Logged OUT → Login.html  (session expired / redirected)
    """
    url = page.url.lower()
    if "login.html" in url:
        return True
    if "landing.aspx" in url or "showdetailroutereport.aspx" in url or "report" in url:
        return False
    # Unknown URL — treat as logged out to be safe
    return True


async def _sensel_relogin(page: Page, vendor_config) -> bool:
    """
    Re-authenticate with the Sensel portal on the existing page object.
    Navigates to the login URL, fills credentials, submits, and waits
    for the vehicle search grid to reappear. Restores 80% page zoom.
    Returns True on success, False on failure.
    """
    try:
        logger.info("[Sensel] [RE-LOGIN] Navigating to Sensel login page...")
        await page.goto(vendor_config.url, wait_until="domcontentloaded", timeout=60_000)
        await page.wait_for_selector(vendor_config.username_selector, state="visible", timeout=15_000)
        logger.info("[Sensel] [RE-LOGIN] Filling credentials...")
        await page.locator(vendor_config.username_selector).fill(vendor_config.username)
        await page.locator(vendor_config.password_selector).fill(vendor_config.password)
        await page.locator(vendor_config.submit_selector).click()
        await page.wait_for_selector(
            "#grid_json, .pq-grid, .pq-grid-toolbar-search input, a:has-text('Reports')",
            state="visible",
            timeout=30_000,
        )
        await dismiss_information_popup(page)
        await page.evaluate('document.body.style.zoom = "80%"')
        logger.info("[Sensel] [RE-LOGIN] Re-login successful.")
        return True
    except Exception as e:
        logger.error(f"[Sensel] [RE-LOGIN] Re-login failed: {e}")
        return False


# ─────────────────────────────────────────────────────────────────────────────
# MAIN ORCHESTRATION (updated — batch Distance Report flow)
# ─────────────────────────────────────────────────────────────────────────────

async def run_sensel_automation(
    page: Page,
    vehicles_df: pd.DataFrame,
    yesterday_ymd: str,
    output_excel_path: Optional[str] = None,
    vendor_config=None,
) -> pd.DataFrame:
    """
    Main orchestration routine for Sensel Technology (BATCH FLOW):
      1. Navigate to Reports tab in top navigation bar.
      2. Select "Distance Report" from dropdown.
      3. Set From Date = yesterday 00:00, To Date = yesterday 23:55.
      4. Click header checkbox to select ALL vehicles.
      5. Click "Show Report" and wait 30 seconds.
      6. Extract all vehicle → distance rows from the rendered table.
      7. Cross-reference with vehicles_df (Sensel_GPS.xlsx).
      8. Save results to Data/GPS_Distance/Sensel_Distance_(date).xlsx.
    """
    # If output_excel_path is provided, prepare destination directory
    if output_excel_path is not None:
        os.makedirs(os.path.dirname(output_excel_path), exist_ok=True)

    logger.info("=" * 60)
    logger.info("[Sensel] Starting Sensel Distance Report Automation (batch flow)")
    logger.info("=" * 60)

    # ── Build vehicle metadata lookup ──────────────────────────────────────
    vehicle_meta: dict[str, dict] = {}
    for _, row in vehicles_df.iterrows():
        vno = str(row.get("Vehicle No", "")).strip()
        if vno:
            norm = vno.replace(" ", "").upper()
            vehicle_meta[norm] = {
                "Vehicle No": vno,
                "GPS Vendor": str(row.get("GPS  Vendor", "Sensel Technology")).strip(),
                "STR/Corporate": str(row.get("STR/Corporate", row.get("STR / Corporate", "Corporate"))).strip(),
            }
    logger.info(f"[Sensel] Loaded {len(vehicle_meta)} vehicles from Excel.")

    # ── Session guard ──────────────────────────────────────────────────────
    if vendor_config and await _is_logged_out(page):
        logger.warning("[Sensel] Session expired at start. Re-logging in...")
        relogin_ok = await _sensel_relogin(page, vendor_config)
        if not relogin_ok:
            logger.error("[Sensel] Re-login failed. Cannot proceed.")
            return pd.DataFrame(columns=["Vehicle No", "Total Distance (km)", "Date", "GPS Vendor", "STR/Corporate"])

    # ── Check for Information popup after login ───────────────────────────
    await dismiss_information_popup(page)

    # ── Step 1: Navigate to Reports tab ───────────────────────────────────
    await navigate_to_reports_tab(page)

    # ── Steps 2–6: Select Distance Report, set dates, select all, Show Report
    report_ok = await open_distance_report(page, yesterday_ymd)
    if not report_ok:
        logger.error("[Sensel] open_distance_report failed. Attempting extraction anyway...")

    # ── Step 7: Extract table data ─────────────────────────────────────────
    extracted_map = await extract_distance_report_table(
        page, target_vehicles=list(vehicle_meta.keys())
    )

    if not extracted_map:
        logger.warning("[Sensel] No data extracted from Distance Report.")
    else:
        logger.info(f"[Sensel] Extracted {len(extracted_map)} vehicle records from Distance Report.")

    # ── Step 8: Cross-reference with vehicles_df ────────────────────────────
    # extracted_map values are (date_str, km) tuples
    norm_extracted: dict[str, tuple[str, float]] = {
        k.replace(" ", "").upper(): v for k, v in extracted_map.items()
    }

    final_rows = []
    seen_norm = set()

    for norm, meta in vehicle_meta.items():
        seen_norm.add(norm)
        vno = meta["Vehicle No"]
        gps_vendor = meta["GPS Vendor"]
        str_corp = meta["STR/Corporate"]

        if norm in norm_extracted:
            date_from_table, total_km_raw = norm_extracted[norm]
            total_km = round(float(total_km_raw), 2)
            no_duty = 0
        else:
            total_km = "No Duty"
            no_duty = 1
            logger.warning(f"[Sensel] Vehicle '{vno}' not found in Distance Report (marked 'No Duty').")

        final_rows.append({
            "Vehicle No": vno,
            "Total Distance (km)": total_km,
            "Date": yesterday_ymd,
            "GPS Vendor": gps_vendor,
            "STR/Corporate": str_corp,
        })

    # Note: Only vehicles present in Master vehicles_df are included.
    # Unlisted devices/chassis IDs from the portal are strictly ignored.

    final_df = (
        pd.DataFrame(final_rows)
        if final_rows
        else pd.DataFrame(columns=["Vehicle No", "Total Distance (km)", "Date", "GPS Vendor", "STR/Corporate"])
    )

    # ── Save Excel only if output_excel_path is provided ──
    if output_excel_path:
        final_df.to_excel(output_excel_path, index=False, engine="openpyxl")
        logger.info(f"[Sensel] [Testing] Excel saved: {output_excel_path}")

    logger.info("=" * 60)
    logger.info(f"[Sensel] [COMPLETE] {len(final_df)} records extracted. Returning DataFrame to pipeline.")
    logger.info("=" * 60)

    return final_df


# ─────────────────────────────────────────────────────────────────────────────
# Standalone runner (python sensel.py)
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    app_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    project_root = os.path.dirname(app_dir)
    for _p in (project_root, app_dir):
        if _p not in sys.path:
            sys.path.insert(0, _p)

    from playwright.async_api import async_playwright
    from config import SENSEL_TECHNOLOGY
    from main import get_yesterday_date_range, perform_login, load_vehicle_data

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-7s | %(message)s",
        datefmt="%H:%M:%S",
        handlers=[logging.StreamHandler(sys.stdout)],
    )

    async def standalone_run():
        df = load_vehicle_data(SENSEL_TECHNOLOGY)
        dates = get_yesterday_date_range()

        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=False,
                slow_mo=200,
                args=["--start-maximized"],
            )
            context = await browser.new_context(no_viewport=True)
            page = await context.new_page()

            await perform_login(page, SENSEL_TECHNOLOGY)
            await page.wait_for_timeout(3000)
            await dismiss_information_popup(page)
            await page.evaluate('document.body.style.zoom = "100%"')

            await run_sensel_automation(
                page=page,
                vehicles_df=df,
                yesterday_ymd=dates["yesterday_ymd"],
                vendor_config=SENSEL_TECHNOLOGY,
            )

            print("\nProcessing complete. Browser will stay open until Enter is pressed.")
            await asyncio.get_event_loop().run_in_executor(None, input)
            await browser.close()

    asyncio.run(standalone_run())
