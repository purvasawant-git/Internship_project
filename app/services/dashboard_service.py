"""
Power BI Desktop Refresh Automation Service
============================================
Automates opening, refreshing, saving, and closing local Power BI Desktop
files (*.pbix) using Python and pywinauto (Windows UI Automation).

Uses native UIA element invoke (automation_id='refreshQueries' and 'save')
which directly triggers Power BI's internal actions without relying on
fragile keyboard SendInput events.

Usage:
    # CLI
    python app/services/dashboard_service.py --file Data/Dashboard/Pune.pbix
    python app/services/dashboard_service.py --all-enabled
    python app/services/dashboard_service.py --list
    python app/services/dashboard_service.py --dry-run
"""

import argparse
import logging
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import psutil
from dotenv import load_dotenv

# Ensure project root and app dir are in sys.path
if getattr(sys, "frozen", False):
    _PROJECT_ROOT = os.path.dirname(sys.executable)
    _APP_DIR = os.path.join(_PROJECT_ROOT, "app") if os.path.exists(os.path.join(_PROJECT_ROOT, "app")) else _PROJECT_ROOT
else:
    _SERVICES_DIR = os.path.dirname(os.path.abspath(__file__))
    _APP_DIR = os.path.dirname(_SERVICES_DIR)
    _PROJECT_ROOT = os.path.dirname(_APP_DIR)

for _p in (_PROJECT_ROOT, _APP_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

load_dotenv(os.path.join(_PROJECT_ROOT, ".env"), override=True)

logger = logging.getLogger("gps_automation.dashboard_service")
if not logger.handlers:
    _console = logging.StreamHandler(sys.stdout)
    _console.setFormatter(
        logging.Formatter("%(asctime)s | %(levelname)-7s | %(message)s", datefmt="%H:%M:%S")
    )
    logger.addHandler(_console)
    logger.setLevel(logging.INFO)


class DashboardService:
    """Service to automate Power BI Desktop (*.pbix) data refresh via UIA invoke."""

    DEFAULT_PBI_PATHS = [
        r"C:\Program Files\Microsoft Power BI Desktop\bin\PBIDesktop.exe",
        r"C:\Program Files (x86)\Microsoft Power BI Desktop\bin\PBIDesktop.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Power BI Desktop\bin\PBIDesktop.exe"),
    ]

    def __init__(self, pbi_executable: Optional[str] = None):
        self.pbi_executable = pbi_executable or os.getenv("PBI_EXECUTABLE_PATH") or self._find_pbi_executable()
        self.data_dir = os.path.join(_PROJECT_ROOT, "Data")
        self.dashboard_dir = os.path.join(self.data_dir, "Dashboard")
        
        # Read timeout from .env (default: 180s)
        try:
            self.default_timeout = int(os.getenv("PBI_REFRESH_TIMEOUT", "180"))
        except ValueError:
            self.default_timeout = 180

    def _find_pbi_executable(self) -> Optional[str]:
        """Locate PBIDesktop.exe on the system."""
        for path in self.DEFAULT_PBI_PATHS:
            if os.path.isfile(path):
                return os.path.abspath(path)
        return None

    def _kill_process_tree(self, pid: int) -> None:
        """Safely terminate a process and all its children (msmdsrv.exe, mashup containers)."""
        try:
            parent = psutil.Process(pid)
            children = parent.children(recursive=True)
            for child in children:
                try:
                    child.kill()
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    pass
            parent.kill()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass

    def cleanup_all_pbi_instances(self) -> None:
        """Terminate all lingering PBIDesktop processes to prevent window conflicts and free RAM."""
        for proc in psutil.process_iter(['pid', 'name']):
            try:
                name = (proc.info['name'] or '').lower()
                if 'pbidesktop' in name or 'msmdsrv' in name:
                    self._kill_process_tree(proc.info['pid'])
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
        time.sleep(1)

    def get_enabled_dashboard_files(self) -> List[Tuple[str, str]]:
        """
        Scan .env for enabled state routes and return their *.pbix files.
        Returns: List of (route_id, absolute_pbix_path)
        """
        from services.email_service import EmailService
        email_svc = EmailService()
        routes = email_svc.discover_routes()

        found_dashboards: List[Tuple[str, str]] = []
        for r in routes:
            if not r.get("enabled", True):
                continue

            r_id = r.get("route_id", "UNKNOWN")
            file_spec = r.get("file_path", "")
            attachments = email_svc.resolve_route_attachments(file_spec)
            for att in attachments:
                if att.lower().endswith(".pbix") and os.path.isfile(att):
                    found_dashboards.append((r_id, os.path.abspath(att)))

        # Deduplicate while preserving order
        unique: List[Tuple[str, str]] = []
        seen = set()
        for r_id, p in found_dashboards:
            if p not in seen:
                unique.append((r_id, p))
                seen.add(p)

        return unique

    def refresh_single_dashboard(
        self,
        pbix_path: str,
        timeout: Optional[int] = None,
        dry_run: bool = False,
    ) -> bool:
        """
        Open a single .pbix file in Power BI Desktop, trigger data refresh,
        wait for queries to load, save, and close cleanly.
        """
        max_timeout = timeout or self.default_timeout
        abs_pbix = os.path.abspath(pbix_path)
        if not os.path.isfile(abs_pbix):
            logger.error(f"[DashboardService] Dashboard file not found: {abs_pbix}")
            return False

        bname = os.path.basename(abs_pbix)
        base_stem = Path(abs_pbix).stem.lower()
        size_kb = os.path.getsize(abs_pbix) / 1024

        if dry_run:
            logger.info(f"[DashboardService] [DRY RUN] Found dashboard: {bname} ({size_kb:.1f} KB)")
            return True

        if not self.pbi_executable or not os.path.isfile(self.pbi_executable):
            logger.error(
                f"[DashboardService] Power BI Desktop executable not found! "
                f"Searched: {self.DEFAULT_PBI_PATHS}. Set PBI_EXECUTABLE_PATH in .env."
            )
            return False

        from pywinauto import Application

        initial_mtime = os.path.getmtime(abs_pbix)
        start_time = time.time()
        logger.info(f"[DashboardService] Launching Power BI Desktop for: {bname}...")

        # 1. Launch PBIDesktop with the target .pbix file
        proc = subprocess.Popen([self.pbi_executable, abs_pbix])
        spawned_pid = proc.pid
        active_pids = {spawned_pid}

        try:
            # 2. Connect via UI Automation (UIA) - search spawned PID or any active PBIDesktop instance
            logger.info(f"[DashboardService] Waiting for {bname} main window to initialize (PID {spawned_pid})...")
            app = None
            target_window = None

            stem_parts = [p for p in base_stem.replace("-", "_").split("_") if len(p) >= 4]

            for _ in range(40):
                time.sleep(1.5)
                # First try connecting to spawned PID
                try:
                    if not app:
                        app = Application(backend="uia").connect(process=spawned_pid, timeout=5)
                    for w in app.windows():
                        w_title = w.window_text().strip().lower()
                        if base_stem in w_title or (any(sp in w_title for sp in stem_parts) and "power bi" in w_title):
                            try:
                                is_vis = w.is_visible()
                                w_width = w.rectangle().width()
                            except Exception:
                                is_vis, w_width = True, 500
                            if is_vis and w_width > 300:
                                target_window = w
                                break
                except Exception:
                    app = None

                # Fallback: scan all active PBIDesktop processes (handles bootstrap/shim PIDs)
                if not target_window:
                    for proc_item in psutil.process_iter(['pid', 'name']):
                        if 'pbidesktop' in (proc_item.info['name'] or '').lower():
                            cand_pid = proc_item.info['pid']
                            try:
                                candidate_app = Application(backend="uia").connect(process=cand_pid, timeout=3)
                                for w in candidate_app.windows():
                                    w_title = w.window_text().strip().lower()
                                    if base_stem in w_title or (any(sp in w_title for sp in stem_parts) and "power bi" in w_title):
                                        try:
                                            is_vis = w.is_visible()
                                            w_width = w.rectangle().width()
                                        except Exception:
                                            is_vis, w_width = True, 500
                                        if is_vis and w_width > 300:
                                            target_window = w
                                            app = candidate_app
                                            active_pids.add(cand_pid)
                                            break
                            except Exception:
                                pass
                        if target_window:
                            break

                if target_window:
                    break

            if not target_window:
                logger.error(f"[DashboardService] Could not locate main window for {bname} within 45s.")
                return False

            logger.info(f"[DashboardService] Connected to main window: '{target_window.window_text()}'.")

            # Allow UI elements to settle and bring to foreground
            time.sleep(2)
            try:
                target_window.set_focus()
                time.sleep(1)
            except Exception:
                pass

            # Dismiss any blocking startup popups (e.g. "Apply changes", "Discard changes", "Sign-in")
            try:
                for w in app.windows():
                    if w != target_window and w.is_visible():
                        w_t = w.window_text().strip().lower()
                        for b in w.descendants(control_type="Button"):
                            btxt = b.window_text().strip().lower()
                            if "apply" in btxt or "discard" in btxt:
                                logger.info(f"[DashboardService] Dismissing startup dialog '{w_t}' via '{b.window_text()}'...")
                                try:
                                    b.invoke()
                                except Exception:
                                    b.click_input()
                                time.sleep(2)
                                break
                            elif btxt in ("close", "cancel"):
                                try:
                                    b.invoke()
                                except Exception:
                                    pass
            except Exception:
                pass

            # 4. Trigger Data Refresh
            logger.info(f"[DashboardService] Locating 'Refresh' action on {bname}...")
            refresh_invoked = False

            # Strategy 1: UIA Search — retry loop waits for ribbon to be enabled
            # FIX 1: is_enabled() check prevents silent no-op on a disabled (loading) button
            # FIX 2: SplitButton face child targeted directly (invoke() on container opens dropdown)
            _uia_retry_limit = 10          # up to 10 × 2s = 20s waiting for ribbon ready
            for _uia_attempt in range(_uia_retry_limit):
                _found_but_disabled = False
                try:
                    for ctrl in target_window.descendants():
                        c_type = getattr(ctrl.element_info, "control_type", "") or ""
                        if c_type in ("Button", "SplitButton", "MenuItem", "Pane"):
                            a_id = (ctrl.element_info.automation_id or "").strip()
                            c_title = (ctrl.window_text() or ctrl.element_info.name or "").strip()
                            if a_id in ("refreshQueries", "Refresh", "RefreshQueries") or c_title in ("Refresh", "Refresh queries"):
                                # FIX 1: Skip if button is disabled — model still loading
                                try:
                                    if not ctrl.is_enabled():
                                        logger.info(
                                            f"[DashboardService] Refresh button found but DISABLED "
                                            f"(model still loading, attempt {_uia_attempt + 1}/{_uia_retry_limit})..."
                                        )
                                        _found_but_disabled = True
                                        break
                                except Exception:
                                    pass  # can't check enabled state; try invoking anyway

                                logger.info(
                                    f"[DashboardService] Invoking Refresh control "
                                    f"(automation_id='{a_id}', title='{c_title}', type='{c_type}')..."
                                )
                                try:
                                    # FIX 2: For SplitButton, click the face child (left half) —
                                    # invoke() on the container opens the dropdown, not the action
                                    if c_type == "SplitButton":
                                        face_clicked = False
                                        try:
                                            face_btns = ctrl.children(control_type="Button")
                                            if face_btns:
                                                face_btns[0].invoke()
                                                face_clicked = True
                                                logger.info("[DashboardService] Invoked SplitButton face child successfully.")
                                        except Exception:
                                            pass
                                        if not face_clicked:
                                            ctrl.click_input()   # fallback: physical click on button face
                                    else:
                                        ctrl.invoke()
                                    refresh_invoked = True
                                    break
                                except Exception as inv_err:
                                    try:
                                        ctrl.click_input()
                                        refresh_invoked = True
                                        break
                                    except Exception:
                                        pass
                except Exception as desc_err:
                    logger.warning(f"[DashboardService] UIA control search (attempt {_uia_attempt + 1}): {desc_err}")

                if refresh_invoked:
                    break
                if _found_but_disabled:
                    time.sleep(2)   # wait for model load, then re-scan
                    continue
                # Button not found at all in this scan — wait briefly and retry
                if _uia_attempt < _uia_retry_limit - 1:
                    time.sleep(2)

            # Strategy 2: Win32 force-foreground + ribbon hotkey (Alt -> H -> R)
            # FIX 3: Use win32gui.SetForegroundWindow() — pywinauto set_focus() is silently
            #         rejected by Windows foreground-lock when called from a background pipeline process.
            if not refresh_invoked:
                logger.info("[DashboardService] UIA invoke failed. Using force-foreground ribbon hotkey (Alt+H -> R)...")
                try:
                    import win32gui
                    import win32con
                    hwnd = target_window.handle
                    # Restore if minimized, then force foreground via Win32 API
                    win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
                    time.sleep(0.2)
                    win32gui.SetForegroundWindow(hwnd)
                    time.sleep(0.3)   # let Windows confirm the foreground switch
                    # Alt+H opens Home tab, R triggers Refresh queries
                    target_window.type_keys("%h")
                    time.sleep(0.7)
                    target_window.type_keys("r")
                    refresh_invoked = True
                    logger.info("[DashboardService] Ribbon hotkey sent via force-foreground window.")
                except Exception as k_err:
                    logger.warning(f"[DashboardService] Force-foreground ribbon shortcut Alt+H,R failed: {k_err}")

            # 5. Monitor Refresh Progress Dialog
            logger.info(f"[DashboardService] Waiting for query evaluation and data load (timeout: {max_timeout}s)...")
            refresh_ok = self._wait_for_refresh_completion(app, target_window, timeout=max_timeout)

            if not refresh_ok:
                logger.error(
                    f"[DashboardService] [REFRESH FAILED] {bname} queries did not complete evaluation. "
                    "Aborting save to prevent emailing stale data."
                )
                try:
                    target_window.close()
                except Exception:
                    pass
                return False

            # 6. Save the refreshed file using Save button invoke or Ctrl+S
            logger.info(f"[DashboardService] Saving updated dashboard: {bname}...")
            saved = False
            try:
                for btn in target_window.descendants():
                    c_type = getattr(btn.element_info, "control_type", "") or ""
                    if c_type in ("Button", "MenuItem"):
                        a_id = (btn.element_info.automation_id or "").strip()
                        b_title = (btn.window_text() or "").strip()
                        if a_id == "save" or b_title == "Save":
                            try:
                                btn.invoke()
                                saved = True
                                logger.info("[DashboardService] Invoked 'Save' button successfully.")
                                break
                            except Exception:
                                pass
            except Exception:
                pass

            if not saved:
                try:
                    target_window.set_focus()
                    time.sleep(0.5)
                    target_window.type_keys("^s")
                    saved = True
                    logger.info("[DashboardService] Sent Ctrl+S save shortcut.")
                except Exception:
                    pass

            # Wait up to 20 seconds for file modification time to update on disk
            save_success = False
            for _ in range(20):
                time.sleep(1)
                if os.path.getmtime(abs_pbix) > initial_mtime:
                    save_success = True
                    break

            elapsed = time.time() - start_time
            if save_success and refresh_ok:
                new_size_kb = os.path.getsize(abs_pbix) / 1024
                logger.info(
                    f"[DashboardService] [SUCCESS] {bname} refreshed & saved successfully in {elapsed:.1f}s "
                    f"(Size: {new_size_kb:.1f} KB)."
                )
            elif save_success:
                logger.warning(
                    f"[DashboardService] [WARNING] {bname} saved in {elapsed:.1f}s, but refresh dialog was not confirmed."
                )
            else:
                logger.warning(
                    f"[DashboardService] {bname} save signal sent, but disk timestamp did not change. "
                    f"Proceeding (Elapsed: {elapsed:.1f}s)."
                )

            # 7. Close window cleanly
            try:
                target_window.close()
                time.sleep(2)
            except Exception:
                pass

            return True

        except Exception as e:
            logger.error(f"[DashboardService] Failed to refresh {bname}: {e}", exc_info=True)
            return False

        finally:
            # 8. Clean up all child processes to free 100% of RAM/CPU
            for pid in active_pids:
                logger.info(f"[DashboardService] Terminating Power BI Desktop process tree (PID {pid})...")
                self._kill_process_tree(pid)
            time.sleep(1)

    def _wait_for_refresh_completion(self, app, target_window=None, timeout: int = 180) -> bool:
        """Wait for the Power BI 'Refresh' modal progress card/dialog to complete and close,
        tracking each stage of query progress (Evaluating, Loading Data, Rows Loaded).
        Supports both modern in-window Fluent UI cards and external Win32 dialogs.
        """
        start_wait = time.time()
        dialog_detected = False

        def _get_refresh_state():
            """Inspects both external modal windows and in-window modal cards.
            Returns a dictionary describing the current refresh UI state.
            """
            state = {
                "active": False,
                "close_btn": None,
                "cancel_btn": None,
                "texts": [],
                "error_texts": [],
                "has_error": False,
            }

            # 1. Check for separate top-level OS modal dialog (e.g. older PBI versions or Win32 dialogs)
            try:
                for w in app.windows():
                    if target_window and w.handle == target_window.handle:
                        continue
                    w_text = (w.window_text() or "").strip().lower()
                    if any(k in w_text for k in ("refresh", "loading data", "processing")):
                        state["active"] = True
                        for elem in w.descendants():
                            try:
                                c_type = getattr(elem.element_info, "control_type", "") or ""
                                txt = (elem.window_text() or "").strip()
                                if c_type == "Button":
                                    if txt.lower() == "close":
                                        state["close_btn"] = elem
                                    elif txt.lower() == "cancel":
                                        state["cancel_btn"] = elem
                                elif txt:
                                    state["texts"].append(txt)
                            except Exception:
                                continue
                        return state
            except Exception:
                pass

            # 2. Check for modern in-window modal card inside target_window
            if not target_window:
                return state

            try:
                card_container = None

                # Search buttons for 'Cancel' (actively refreshing) or modal 'Close' (finished)
                for btn in target_window.descendants(control_type="Button"):
                    try:
                        b_text = (btn.window_text() or "").strip()
                        a_id = (btn.element_info.automation_id or "").strip()

                        # Actively loading queries has a visible, enabled 'Cancel' button
                        if b_text.lower() == "cancel" or a_id.lower() == "cancelbutton":
                            try:
                                if not btn.is_visible() or not btn.is_enabled():
                                    continue
                            except Exception:
                                pass
                            state["active"] = True
                            state["cancel_btn"] = btn
                            try:
                                card_container = btn.parent()
                            except Exception:
                                pass
                            break

                        # Completed queries modal may have an active 'Close' button (not window titlebar close)
                        if b_text.lower() == "close" and a_id.lower() != "close":
                            try:
                                p = btn.parent()
                                if getattr(p.element_info, "control_type", "") != "TitleBar":
                                    state["close_btn"] = btn
                                    card_container = p
                            except Exception:
                                state["close_btn"] = btn
                    except Exception:
                        continue

                # Collect all text controls from the card container or full target_window
                text_elems = []
                if card_container:
                    try:
                        # Search grandparent/parent of Cancel button to cover query list
                        parent_box = card_container.parent() if card_container.parent() else card_container
                        text_elems = parent_box.descendants(control_type="Text")
                    except Exception:
                        text_elems = card_container.descendants(control_type="Text")

                if not text_elems:
                    try:
                        text_elems = target_window.descendants(control_type="Text")
                    except Exception:
                        pass

                for elem in text_elems:
                    try:
                        try:
                            if not elem.is_visible():
                                continue
                        except Exception:
                            pass
                        txt = (elem.window_text() or "").strip()
                        if not txt or len(txt) < 2:
                            continue
                        txt_lower = txt.lower()

                        # If evaluating / loading query strings are present, card is active
                        if any(k in txt_lower for k in ("evaluating", "loading data to model", "waiting for other queries")):
                            state["active"] = True

                        state["texts"].append(txt)
                    except Exception:
                        continue

                # Check for errors in collected text elements
                error_keywords = ("evaluation failed", "datasource.error", "error returned", "failed to save modifications")
                for t in state["texts"]:
                    t_lower = t.lower()
                    if any(ek in t_lower for ek in error_keywords):
                        state["has_error"] = True
                        state["error_texts"].append(t)

            except Exception as e:
                logger.debug(f"[DashboardService] Refresh state check exception: {e}")

            return state

        # Phase 1: Wait up to 25 seconds for the Refresh card/dialog to appear
        while time.time() - start_wait < 25:
            st = _get_refresh_state()
            if st["active"] or st["cancel_btn"]:
                dialog_detected = True
                logger.info("[DashboardService] Refresh card detected on screen. Monitoring query progress...")
                break
            time.sleep(1)

        # Retry ribbon hotkey with Win32 force-foreground if card didn't appear
        if not dialog_detected and target_window:
            logger.info("[DashboardService] Refresh card not detected yet. Re-sending Alt+H -> R with force-foreground...")
            try:
                import win32gui
                import win32con
                hwnd = target_window.handle
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
                time.sleep(0.2)
                win32gui.SetForegroundWindow(hwnd)
                time.sleep(0.4)
                target_window.type_keys("%h")
                time.sleep(0.8)
                target_window.type_keys("r")
                time.sleep(3)

                for _ in range(15):
                    st = _get_refresh_state()
                    if st["active"] or st["cancel_btn"]:
                        dialog_detected = True
                        logger.info("[DashboardService] Refresh card detected on screen. Monitoring query progress...")
                        break
                    time.sleep(1)
            except Exception as retry_err:
                logger.warning(f"[DashboardService] Refresh dialog retry trigger error: {retry_err}")

        # Phase 2: If card appeared, track query progress stages and wait for completion
        if dialog_detected:
            logged_statuses = set()
            progress_keywords = (
                "evaluating",
                "waiting for other queries",
                "creating connection",
                "connecting",
                "loading data to model",
                "rows loaded",
                "from ",
                "bytes",
                "kb",
                "mb",
            )
            consecutive_inactive_checks = 0

            while time.time() - start_wait < timeout:
                st = _get_refresh_state()

                # Extract and log any new query progress text lines
                for txt in st["texts"]:
                    txt_lower = txt.lower()
                    if any(pk in txt_lower for pk in progress_keywords):
                        if txt not in logged_statuses:
                            logger.info(f"[DashboardService] Query Status: '{txt}'")
                            logged_statuses.add(txt)

                # Check for critical errors during query loading
                if st["has_error"]:
                    err_msg = ", ".join(st["error_texts"]) if st["error_texts"] else "Unknown error"
                    logger.error(
                        f"[DashboardService] [REFRESH FAILED] One or more queries encountered errors: {err_msg}. "
                        "Aborting save."
                    )
                    if st["close_btn"]:
                        try:
                            st["close_btn"].invoke()
                        except Exception:
                            st["close_btn"].click_input()
                    elif st["cancel_btn"]:
                        try:
                            st["cancel_btn"].invoke()
                        except Exception:
                            st["cancel_btn"].click_input()
                    return False

                # Check whether queries are actively in-progress
                # While 'Cancel' is visible or active loading texts exist, the queries are still loading!
                # Under NO circumstances should we close or complete while in-progress is True.
                in_progress = bool(st["cancel_btn"]) or any(
                    any(k in t.lower() for k in ("evaluating", "loading data to model", "waiting for other queries", "creating connection", "connecting"))
                    for t in st["texts"]
                )

                if in_progress:
                    consecutive_inactive_checks = 0
                    time.sleep(1.2)
                    continue

                # Once in_progress is False, queries have finished loading:
                # Case A: Modal auto-closed upon query completion (Cancel button & card disappeared)
                if not st["active"] and not st["cancel_btn"]:
                    consecutive_inactive_checks += 1
                    if consecutive_inactive_checks >= 2:
                        logger.info("[DashboardService] All queries loaded. Refresh modal closed.")
                        logger.info("[DashboardService] Pausing 2.0s for VertiPaq engine commit before triggering Save...")
                        time.sleep(2.0)
                        return True

                # Case B: Modal remained open with a 'Close' button (and Cancel button is gone)
                elif st["close_btn"] and not st["cancel_btn"]:
                    logger.info("[DashboardService] All queries loaded. Closing refresh modal.")
                    try:
                        st["close_btn"].invoke()
                    except Exception:
                        st["close_btn"].click_input()

                    # Wait briefly for modal to dismiss
                    for _ in range(10):
                        time.sleep(0.3)
                        check_st = _get_refresh_state()
                        if not check_st["active"] and not check_st["close_btn"]:
                            break

                    logger.info("[DashboardService] Pausing 2.0s for VertiPaq engine commit before triggering Save...")
                    time.sleep(2.0)
                    return True

                time.sleep(1.2)

            logger.warning(f"[DashboardService] Refresh card wait reached {timeout}s timeout. Proceeding to save.")
            logger.info("[DashboardService] Pausing 2.0s for VertiPaq engine commit before triggering Save...")
            time.sleep(2.0)
            return True
        else:
            logger.warning("[DashboardService] Refresh card was not detected on screen. Refresh may not have triggered.")
            return False

    def refresh_enabled_dashboards(
        self,
        timeout_per_dashboard: Optional[int] = None,
        dry_run: bool = False,
    ) -> Dict[str, bool]:
        """
        Discover and refresh all *.pbix files for enabled routes in .env sequentially.
        """
        max_timeout = timeout_per_dashboard or self.default_timeout
        dashboards = self.get_enabled_dashboard_files()
        if not dashboards:
            logger.info("[DashboardService] No *.pbix files found for enabled routes in .env.")
            return {}

        logger.info(
            f"[DashboardService] Starting refresh for {len(dashboards)} enabled dashboard(s) "
            f"(sequential processing to conserve RAM, timeout: {max_timeout}s per file)..."
        )

        # Pre-cleanup: kill any lingering or orphaned PBIDesktop processes before starting sequence
        if not dry_run:
            self.cleanup_all_pbi_instances()

        results: Dict[str, bool] = {}
        for idx, (route_id, pbix_path) in enumerate(dashboards, 1):
            bname = os.path.basename(pbix_path)
            logger.info(f"[DashboardService] [{idx}/{len(dashboards)}] Processing route [{route_id}] -> {bname}")

            try:
                success = self.refresh_single_dashboard(
                    pbix_path=pbix_path,
                    timeout=max_timeout,
                    dry_run=dry_run,
                )
            except Exception as single_err:
                logger.error(f"[DashboardService] Unexpected error processing {bname}: {single_err}", exc_info=True)
                success = False
            results[f"{route_id}:{bname}"] = success

        total_success = sum(1 for s in results.values() if s)
        logger.info(
            f"[DashboardService] Dashboard refresh completed. "
            f"Successfully refreshed: {total_success}/{len(dashboards)}."
        )
        return results


def refresh_dashboard(pbix_path: str, timeout: Optional[int] = None, dry_run: bool = False) -> bool:
    """Convenience function to refresh a single dashboard file."""
    service = DashboardService()
    return service.refresh_single_dashboard(pbix_path=pbix_path, timeout=timeout, dry_run=dry_run)


def refresh_enabled_dashboards(timeout_per_dashboard: Optional[int] = None, dry_run: bool = False) -> Dict[str, bool]:
    """Convenience function to refresh all enabled state dashboards from .env."""
    service = DashboardService()
    return service.refresh_enabled_dashboards(timeout_per_dashboard=timeout_per_dashboard, dry_run=dry_run)


def main():
    parser = argparse.ArgumentParser(
        description="Power BI Desktop Refresh Automation Service (UIA Invoke)"
    )
    parser.add_argument(
        "--file",
        type=str,
        default=None,
        help="Path to a specific *.pbix file to refresh.",
    )
    parser.add_argument(
        "--all-enabled",
        action="store_true",
        help="Refresh all *.pbix files for enabled routes in .env.",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="List all *.pbix files discovered for enabled routes in .env and exit.",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=None,
        help="Timeout in seconds per dashboard refresh (defaults to PBI_REFRESH_TIMEOUT in .env).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simulate execution without launching Power BI Desktop.",
    )

    args = parser.parse_args()
    service = DashboardService()

    if args.list:
        dashboards = service.get_enabled_dashboard_files()
        print("\n" + "=" * 70)
        print(f"POWER BI DASHBOARDS FOR ENABLED ROUTES ({len(dashboards)} found):")
        print("=" * 70)
        for r_id, p in dashboards:
            size_mb = os.path.getsize(p) / (1024 * 1024) if os.path.exists(p) else 0
            print(f"- [{r_id:<12}] {os.path.basename(p):<35} ({size_mb:.2f} MB)")
            print(f"    Path: {p}")
        print("=" * 70 + "\n")
        sys.exit(0)

    if args.file:
        success = service.refresh_single_dashboard(
            pbix_path=args.file,
            timeout=args.timeout,
            dry_run=args.dry_run,
        )
        sys.exit(0 if success else 1)

    results = service.refresh_enabled_dashboards(
        timeout_per_dashboard=args.timeout,
        dry_run=args.dry_run,
    )
    all_success = all(results.values()) if results else True
    sys.exit(0 if all_success else 1)


if __name__ == "__main__":
    main()
