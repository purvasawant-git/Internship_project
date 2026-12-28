"""
Transight Compass Pro Automation Module
=======================================
Contains all automation steps specific to https://compass.transight.in/ :
- Navigate to Reports section (TRIP report)
- Loop through vehicles from Transight_GPS.xlsx
- Set vehicle number, From Date (yesterday 00:00:00) and To Date (yesterday 23:59:59)
- Click Load button
- Extract Distance (km) across all paginated pages until Next button is disabled
- Calculate total sum of distance for each vehicle
- Save results to a temporary Excel file
"""

import asyncio
import logging
import os
from datetime import datetime
from typing import Optional

import pandas as pd
from playwright.async_api import Page

logger = logging.getLogger("gps_automation.transight")


async def navigate_to_reports(page: Page) -> bool:
    """Navigate to the Reports page from the Transight dashboard."""
    try:
        logger.info("[Transight Compass Pro] Navigating to Reports...")
        reports_link = page.locator('a[href*="reports"], a:has-text("Reports")').first
        await reports_link.click()
        await page.wait_for_timeout(3000)

        # Ensure the TRIP report form (#frm_trip) is visible
        await page.wait_for_selector("#frm_trip", state="visible", timeout=15_000)
        logger.info("[Transight Compass Pro] Reached TRIP Reports page successfully.")
        return True
    except Exception as e:
        logger.error(f"[Transight Compass Pro] Failed to navigate to Reports: {e}")
        return False


async def select_vehicle_and_date(
    page: Page,
    vehicle_no: str,
    from_date_str: str,
    to_date_str: str,
) -> bool:
    """
    Set vehicle number and date range in the TRIP report form.

    Parameters:
        vehicle_no: Vehicle number (e.g. 'KA03AK7731')
        from_date_str: Format 'YYYY-MM-DD 00:00:00'
        to_date_str: Format 'YYYY-MM-DD 23:59:59'
    """
    try:
        logger.info(f"[Transight Compass Pro] Setting Vehicle: {vehicle_no}")

        # Set Vehicle via input and trigger change event
        await page.evaluate(
            '''([veh]) => {
                const input = document.getElementById("select_trip_veh_id");
                if (input) {
                    input.value = veh;
                    if (window.$) $(input).val(veh).trigger("change");
                }
            }''',
            [vehicle_no],
        )

        # Set From Date & To Date
        logger.info(
            f"[Transight Compass Pro] Setting Dates -> From: {from_date_str} | To: {to_date_str}"
        )
        await page.evaluate(
            '''([fromD, toD]) => {
                const f = document.getElementById("datefrom_trip");
                const t = document.getElementById("dateto_trip");
                if (f) {
                    f.value = fromD;
                    if (window.$) $(f).val(fromD).trigger("change");
                }
                if (t) {
                    t.value = toD;
                    if (window.$) $(t).val(toD).trigger("change");
                }
            }''',
            [from_date_str, to_date_str],
        )

        # Click 'Done' button if datepicker popup is visible
        done_btn = page.locator('.ui-datepicker-close, button:has-text("Done")')
        done_count = await done_btn.count()
        for i in range(done_count):
            try:
                btn = done_btn.nth(i)
                if await btn.is_visible():
                    await btn.click()
            except Exception:
                pass

        return True
    except Exception as e:
        logger.error(f"[Transight Compass Pro] Error setting vehicle/date: {e}")
        return False


async def check_and_handle_no_data_popup(page: Page, vehicle_no: str) -> bool:
    """
    Check if 'No Data for such Vehicle in entered period....!!!!!' popup or card is visible.
    If so, click 'Ok' at the bottom right corner of the card and return True.
    """
    try:
        # Check text in the whole DOM or popup cards/dialogs
        popup_selectors = [
            'div.modal:has-text("No Data")',
            'div.swal-modal:has-text("No Data")',
            'div.swal2-modal:has-text("No Data")',
            'div.sweet-alert:has-text("No Data")',
            'div.ui-dialog:has-text("No Data")',
            'div.jconfirm:has-text("No Data")',
            'div.card:has-text("No Data")',
            '[role="dialog"]:has-text("No Data")',
            '[role="alertdialog"]:has-text("No Data")',
            'div.alert:has-text("No Data")',
            'div:has-text("No Data for such Vehicle")',
        ]

        found_popup = None
        for sel in popup_selectors:
            loc = page.locator(sel).first
            if await loc.count() > 0 and await loc.is_visible():
                found_popup = loc
                break

        if not found_popup:
            has_text = await page.evaluate(
                '''() => {
                    const text = document.body ? document.body.innerText : "";
                    return text.includes("No Data for such Vehicle in entered period") ||
                           text.includes("No Data for such Vehicle") ||
                           text.includes("No Data");
                }'''
            )
            if has_text:
                found_popup = page.locator("body")

        if found_popup:
            logger.warning(
                f"[Transight Compass Pro] 'No Data for such Vehicle in entered period' popup detected for {vehicle_no}."
            )

            # Look for 'Ok' button inside the popup card (bottom right)
            ok_selectors = [
                'button:has-text("Ok")',
                'button:has-text("OK")',
                'button.confirm',
                'button.swal-button--confirm',
                'button.swal2-confirm',
                '.modal-footer button',
                '.card-footer button',
                'a.btn:has-text("Ok")',
                'a.btn:has-text("OK")',
                'input[type="button"][value*="Ok" i]',
                'input[type="submit"][value*="Ok" i]',
            ]

            clicked = False
            for btn_sel in ok_selectors:
                btn = found_popup.locator(btn_sel).first
                if await btn.count() > 0 and await btn.is_visible():
                    await btn.click()
                    clicked = True
                    logger.info(f"[Transight Compass Pro] Clicked 'Ok' on popup card for {vehicle_no}.")
                    break

            if not clicked:
                for btn_sel in ['button:has-text("Ok")', 'button:has-text("OK")', '.swal-button--confirm', '.swal2-confirm', 'button.confirm']:
                    g_btn = page.locator(btn_sel).first
                    if await g_btn.count() > 0 and await g_btn.is_visible():
                        await g_btn.click()
                        clicked = True
                        logger.info(f"[Transight Compass Pro] Clicked 'Ok' button via fallback selector for {vehicle_no}.")
                        break

            await page.wait_for_timeout(1000)
            return True

    except Exception as e:
        logger.debug(f"[Transight Compass Pro] check_and_handle_no_data_popup exception: {e}")

    return False


async def check_and_handle_timeout_popup(page: Page, vehicle_no: str = "") -> bool:
    """
    Check if 'Request timed Out..PLease retry' popup dialog is visible.
    If so, click 'OK' at the bottom right corner of the dialog and return True.
    """
    try:
        # Check via JS evaluation for any modal/card/dialog containing 'Request timed Out' or 'timed Out..PLease retry'
        popup_info = await page.evaluate(r'''() => {
            const allElements = Array.from(document.querySelectorAll('.modal, .ui-dialog, .swal-modal, .swal2-modal, .jconfirm, .card, [role="dialog"], [role="alertdialog"], .alert, div'));
            
            const match = allElements.find(el => {
                const txt = (el.innerText || el.textContent || '').trim();
                const lower = txt.toLowerCase();
                return (lower.includes("request timed out") ||
                        (lower.includes("timed out") && (lower.includes("retry") || lower.includes("please"))) ||
                        lower.includes("timed out..please retry")) &&
                       el.offsetHeight > 0 && el.offsetWidth > 0 &&
                       el.children.length <= 15;
            });

            if (!match) return null;

            // Find OK button inside the bottom right of this modal
            const buttons = Array.from(match.querySelectorAll('button, a.btn, input[type="button"], input[type="submit"], span.btn, div[role="button"]') || []);
            const okBtn = buttons.find(b => {
                const t = (b.innerText || b.value || b.textContent || '').trim().toUpperCase();
                return t === 'OK' || t === 'OKAY' || t.includes('OK');
            });

            if (okBtn) {
                okBtn.scrollIntoView({ block: 'nearest' });
                okBtn.click();
                return 'clicked_ok_in_modal';
            }

            // Fallback: close (x) button on modal
            const closeBtn = match.querySelector('.close, [data-dismiss="modal"], .ui-dialog-titlebar-close, a[class*="close"]');
            if (closeBtn) {
                closeBtn.click();
                return 'clicked_close_in_modal';
            }

            return 'modal_found_no_button';
        }''')

        if popup_info:
            logger.warning(
                f"[Transight Compass Pro] 'Request timed Out..PLease retry' popup detected for {vehicle_no}. Action: {popup_info}"
            )
            await page.wait_for_timeout(1000)
            return True

        # Fallback via Playwright locators
        timeout_selectors = [
            'div:has-text("Request timed Out")',
            'div:has-text("timed Out..PLease retry")',
            'div:has-text("Request timed out")',
            '.modal:has-text("timed Out")',
            '.ui-dialog:has-text("timed Out")',
        ]

        found_loc = None
        for sel in timeout_selectors:
            try:
                loc = page.locator(sel).first
                if await loc.count() > 0 and await loc.is_visible():
                    found_loc = loc
                    break
            except Exception:
                pass

        if found_loc:
            logger.warning(
                f"[Transight Compass Pro] 'Request timed Out' popup found via selector for {vehicle_no}. Clicking 'OK'..."
            )
            for btn_sel in ['button:has-text("OK")', 'button:has-text("Ok")', 'button:text-is("OK")', 'input[value="OK"]', 'a:has-text("OK")', '.close']:
                try:
                    btn = found_loc.locator(btn_sel).first
                    if await btn.count() > 0 and await btn.is_visible():
                        await btn.click(force=True, timeout=2000)
                        logger.info(f"[Transight Compass Pro] Clicked '{btn_sel}' on timeout popup.")
                        await page.wait_for_timeout(1000)
                        return True
                except Exception:
                    pass

            # Global OK fallback
            try:
                g_ok = page.locator('button:has-text("OK"), button:has-text("Ok")').first
                if await g_ok.count() > 0 and await g_ok.is_visible():
                    await g_ok.click(force=True, timeout=2000)
                    logger.info(f"[Transight Compass Pro] Clicked OK button via global locator.")
                    await page.wait_for_timeout(1000)
                    return True
            except Exception:
                pass

            return True

    except Exception as e:
        logger.debug(f"[Transight Compass Pro] check_and_handle_timeout_popup exception: {e}")

    return False


async def load_and_extract_distance(page: Page, vehicle_no: str, max_retries: int = 3) -> float:
    """
    Click Load, wait for table data or popup, and paginate through all pages
    extracting and summing the Distance (km) column values.

    Handles:
      - 'No Data for such Vehicle in entered period' popup (returns 0.0)
      - 'Request timed Out..PLease retry' popup (clicks OK at bottom right and retries)

    Returns:
        float: Total distance in km for the vehicle.
    """
    for attempt in range(1, max_retries + 1):
        logger.info(
            f"[Transight Compass Pro] [Attempt {attempt}/{max_retries}] Clicking 'Load' for vehicle {vehicle_no}..."
        )
        try:
            await page.click("#trip_report_id")
        except Exception as e:
            logger.warning(f"[Transight Compass Pro] Failed to click #trip_report_id: {e}")
            await page.wait_for_timeout(1000)

        # Check for popups (No Data OR Request Timed Out)
        timed_out = False
        no_data = False

        for _ in range(12):  # Check every 500ms up to 6s
            await page.wait_for_timeout(500)

            # 1. Check for Request timed out popup
            if await check_and_handle_timeout_popup(page, vehicle_no):
                logger.warning(
                    f"[Transight Compass Pro] 'Request timed Out..PLease retry' popup dismissed with 'OK' (attempt {attempt}/{max_retries})."
                )
                timed_out = True
                await page.wait_for_timeout(1500)
                break

            # 2. Check for No Data popup
            if await check_and_handle_no_data_popup(page, vehicle_no):
                no_data = True
                break

        if no_data:
            return 0.0

        if timed_out:
            if attempt < max_retries:
                logger.info(
                    f"[Transight Compass Pro] Retrying 'Load' for vehicle {vehicle_no} (attempt {attempt + 1}/{max_retries})..."
                )
                continue
            else:
                logger.warning(
                    f"[Transight Compass Pro] Max retries exhausted for {vehicle_no} due to Request Timed Out. Continuing with 0.0 km..."
                )
                return 0.0

        # If neither popup appeared, proceed with table extraction
        break

    # Locate headers to dynamically determine the Distance (km) column index
    headers = await page.eval_on_selector_all(
        "#data-trip-table thead th",
        "els => els.map(e => e.innerText.trim())",
    )

    dist_col_idx = -1
    for idx, h in enumerate(headers):
        if "distance" in h.lower():
            dist_col_idx = idx
            break

    # Fallback to column index 5 if header search didn't match
    if dist_col_idx == -1:
        dist_col_idx = 5

    logger.info(f"[Transight Compass Pro] Distance column index: {dist_col_idx}")

    total_distance = 0.0
    page_num = 1
    record_count = 0

    while True:
        # Check if a timeout popup popped up mid-pagination
        await check_and_handle_timeout_popup(page, vehicle_no)

        # Extract rows on current page
        rows = await page.eval_on_selector_all(
            "#data-trip-table tbody tr",
            f'''els => els.map(r => {{
                const cells = Array.from(r.querySelectorAll("td"));
                return cells.length > {dist_col_idx} ? cells[{dist_col_idx}].innerText.trim() : null;
            }})''',
        )

        for val in rows:
            if val:
                clean_val = (
                    val.replace("km", "").replace("KM", "").replace(",", "").strip()
                )
                if (
                    clean_val
                    and clean_val.lower() != "no data available in table"
                    and clean_val != "-"
                ):
                    try:
                        d = float(clean_val)
                        total_distance += d
                        record_count += 1
                    except ValueError:
                        pass

        # Check pagination Next button
        next_btn = page.locator(
            "#data-trip-table_next, a.paginate_button.next, .next a, a:has-text('Next')"
        ).first

        if await next_btn.count() > 0:
            is_disabled = await next_btn.evaluate(
                '''el => el.classList.contains("disabled") ||
                         el.parentElement.classList.contains("disabled") ||
                         el.getAttribute("disabled") !== null ||
                         el.getAttribute("aria-disabled") === "true"'''
            )
            if is_disabled:
                break
            else:
                logger.info(
                    f"[Transight Compass Pro] Clicking Next page (current page {page_num})..."
                )
                await next_btn.click()
                await page.wait_for_timeout(2000)
                page_num += 1
        else:
            break

    logger.info(
        f"[Transight Compass Pro] Vehicle {vehicle_no}: {total_distance:.2f} km across {record_count} records ({page_num} page(s))"
    )
    return round(total_distance, 2)


async def run_transight_automation(
    page: Page,
    vehicles_df: pd.DataFrame,
    from_date_str: str,
    to_date_str: str,
    output_excel_path: Optional[str] = None,
) -> pd.DataFrame:
    """
    Main orchestration routine for Transight Compass Pro:
    1. Navigate to Reports
    2. Loop through all vehicles in DataFrame
    3. Extract total distance for each vehicle
    4. Save results to a temporary Excel file
    """
    # If output_excel_path is provided, prepare destination directory and clean old file
    if output_excel_path is not None:
        os.makedirs(os.path.dirname(output_excel_path), exist_ok=True)
        if os.path.exists(output_excel_path):
            try:
                os.remove(output_excel_path)
                logger.info(f"[Transight Compass Pro] Removed previous file for fresh restart: {output_excel_path}")
            except Exception as e:
                logger.warning(f"[Transight Compass Pro] Could not remove existing file: {e}")

    # Attach dialog listener in case of native alert popups
    async def handle_dialog(dialog):
        logger.warning(
            f"[Transight Compass Pro] Browser alert dialog: '{dialog.message}'. Automatically accepting."
        )
        await dialog.accept()

    page.on("dialog", handle_dialog)

    # Step 1: Navigate to Reports
    success = await navigate_to_reports(page)
    if not success:
        logger.error("[Transight Compass Pro] Cannot proceed without Reports page.")
        return pd.DataFrame()

    results = []

    # Step 2: Loop through each vehicle
    for index, row in vehicles_df.iterrows():
        vehicle_no = str(row.get("Vehicle No", "")).strip()
        gps_vendor = str(row.get("GPS  Vendor", "Transight Compass Pro")).strip()
        str_corp = str(row.get("STR/Corporate", row.get("STR / Corporate", "Corporate"))).strip()

        if not vehicle_no:
            continue

        logger.info(
            f"[Transight Compass Pro] [{index + 1}/{len(vehicles_df)}] Processing {vehicle_no}..."
        )

        # Set vehicle and date range
        await select_vehicle_and_date(
            page,
            vehicle_no=vehicle_no,
            from_date_str=from_date_str,
            to_date_str=to_date_str,
        )

        # Load and sum distance
        total_km = await load_and_extract_distance(page, vehicle_no=vehicle_no)

        results.append(
            {
                "Vehicle No": vehicle_no,
                "GPS Vendor": gps_vendor,
                "Date": from_date_str.split(" ")[0],
                "Total Distance (km)": total_km,
                "STR/Corporate": str_corp,
            }
        )

        # Save incrementally if output_excel_path is provided
        if output_excel_path:
            results_df = pd.DataFrame(results)
            results_df.to_excel(output_excel_path, index=False, engine="openpyxl")
            logger.info(
                f"[Transight Compass Pro] [SAVED] [{index + 1}/{len(vehicles_df)}] Stored {vehicle_no} -> {total_km} km in {os.path.basename(output_excel_path)}"
            )

    final_df = pd.DataFrame(results) if results else pd.DataFrame(columns=["Vehicle No", "GPS Vendor", "Date", "Total Distance (km)", "STR/Corporate"])
    if output_excel_path:
        logger.info(
            f"[Transight Compass Pro] [SUCCESS] Completed and saved {len(final_df)} vehicle distance records to: {output_excel_path}"
        )
    else:
        logger.info(
            f"[Transight Compass Pro] [SUCCESS] Extracted {len(final_df)} vehicle distance records to DataFrame."
        )

    return final_df


if __name__ == "__main__":
    import sys
    app_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    project_root = os.path.dirname(app_dir)
    for _p in (project_root, app_dir):
        if _p not in sys.path:
            sys.path.insert(0, _p)

    from playwright.async_api import async_playwright
    from config import TRANSIGHT_COMPASS_PRO
    from main import get_yesterday_date_range, perform_login, load_vehicle_data

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-7s | %(message)s",
        datefmt="%H:%M:%S",
    )

    async def standalone_run():
        df = load_vehicle_data(TRANSIGHT_COMPASS_PRO)
        dates = get_yesterday_date_range()

        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=False,
                slow_mo=100,
                args=['--start-maximized'],
            )
            context = await browser.new_context(no_viewport=True)
            page = await context.new_page()

            await perform_login(page, TRANSIGHT_COMPASS_PRO)
            await page.wait_for_timeout(2000)
            await page.evaluate('document.body.style.zoom = "80%"')

            await run_transight_automation(
                page=page,
                vehicles_df=df,
                from_date_str=dates["transight_from"],
                to_date_str=dates["transight_to"],
            )
            await browser.close()

    asyncio.run(standalone_run())
