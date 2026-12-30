"""Excel (.xlsx) exporter for PayrollRun matching the Driver Salary Sheet format."""
from __future__ import annotations

import io
from datetime import date
from typing import Iterable

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from apps.drivers.admin_views import _safe_decrypt


def _num(val) -> float | None:
    if val is None or val == "":
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def build_driver_salary_sheet_xlsx(
    run,
    lines: Iterable,
    *,
    include_sensitive: bool = False,
    branch_label: str | None = None,
) -> bytes:
    """Build an XLSX workbook in the Driver Salary Sheet layout (columns A..BC)."""
    wb = Workbook()
    ws = wb.active

    raw_branch = (
        branch_label
        or (run.branch.name if getattr(run, "branch_id", None) and run.branch else "ALL BRANCHES")
    ).strip()
    sheet_title = f"{raw_branch.upper()}-PAYROLL"[:31]
    for bad in ("\\", "/", "?", "*", "[", "]", ":"):
        sheet_title = sheet_title.replace(bad, "-")
    ws.title = sheet_title or "PAYROLL"

    # Frozen header rows (1-4) and employee detail columns (A-F)
    ws.freeze_panes = "G5"

    # Styles matching reference workbook
    thin_side = Side(style="thin", color="FFBFBFBF")
    border_thin = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

    fill_title = PatternFill("solid", fgColor="FFADB9CA")
    fill_group = PatternFill("solid", fgColor="FFAFABAB")
    fill_col_hdr = PatternFill("solid", fgColor="FFFFFF00")
    fill_total = PatternFill("solid", fgColor="FFC5E0B4")

    font_title = Font(name="Calibri", size=14, bold=True, color="FF000000")
    font_meta = Font(name="Calibri", size=11, bold=True, color="FF000000")
    font_group = Font(name="Calibri", size=10, bold=True, color="FF000000")
    font_hdr = Font(name="Calibri", size=10, bold=True, color="FF000000")
    font_data = Font(name="Calibri", size=10, color="FF000000")
    font_total = Font(name="Calibri", size=10, bold=True, color="FF000000")

    align_center = Alignment(horizontal="center", vertical="center", wrap_text=True)
    align_left = Alignment(horizontal="left", vertical="center")
    align_right = Alignment(horizontal="right", vertical="center")

    # Row 1 & Row 2: Month, Branch, and Main Title
    yr, mo = run.pay_month // 100, run.pay_month % 100
    ws.merge_cells("A1:B1")
    ws.merge_cells("C1:F1")
    ws.merge_cells("A2:B2")
    ws.merge_cells("C2:F2")
    ws.merge_cells("H1:BC2")

    ws["A1"] = "Month"
    ws["C1"] = date(yr, mo, 1)
    ws["C1"].number_format = "MMM-YY"
    ws["A2"] = "Branch"
    ws["C2"] = raw_branch.upper()
    ws["H1"] = "DRIVER SALARY SHEET"

    for coord in ("A1", "C1", "A2", "C2"):
        ws[coord].font = font_meta
        ws[coord].alignment = align_left
    ws["H1"].font = font_title
    ws["H1"].alignment = align_center

    for r in (1, 2):
        for c in range(1, 56):
            cell = ws.cell(row=r, column=c)
            if c != 7:  # column G stays blank between metadata and title, like reference
                cell.fill = fill_title
            cell.border = border_thin

    # Row 3: Section Group Headers
    group_merges = [
        ("A3:G3", "Employee Details"),
        ("H3:L3", "SALARY PACKAGE"),
        ("M3:AA3", "CURRENT SALARY"),
        ("AB3:AK3", "EXTRA ALLOWANCES"),
        ("AL3:AP3", "OT"),
        ("AQ3:AQ4", "TOTAL GROSS PAYOUT"),
        ("AR3:BB3", "DEDUCTIONS"),
        ("BC3:BC4", "NET PAY PAID TO EMPLOYEE"),
    ]
    for rng, label in group_merges:
        ws.merge_cells(rng)
        top_left = rng.split(":")[0]
        ws[top_left] = label
        ws[top_left].font = font_group
        ws[top_left].alignment = align_center
        ws[top_left].fill = fill_group

    for c in range(1, 56):
        c3 = ws.cell(row=3, column=c)
        c3.fill = fill_group
        c3.border = border_thin
        if c in (43, 55):  # AQ, BC merged vertically
            c4 = ws.cell(row=4, column=c)
            c4.fill = fill_group
            c4.border = border_thin

    # Row 4: Column Headers (A..BB; AQ=43 and BC=55 are merged with row 3)
    col_headers = {
        1: "Sr.No.",
        2: "Emp.code",
        3: "D.O.J(PF Slip)",
        4: "PAN NO",
        5: "PF NO",
        6: "Name",
        7: "Designation",
        8: "Basic",
        9: "HRA",
        10: "Conv",
        11: "Oth Allw",
        12: "Total",
        13: "Days in the month",
        14: "Lve",
        15: "Abs",
        16: "Present days",
        17: "Hf-Day",
        18: "Paid Offs",
        19: "Paid Hldy",
        20: "Sunday",
        21: "Actual Duty day",
        22: "days pay",
        23: "Basic",
        24: "H.R.A.",
        25: "Conv",
        26: "Other allow",
        27: "Gross Pay",
        28: "EXTRA DAYS",
        29: "EXTRA DAYS AMOUNT",
        30: "Mobile",
        31: "Out-Station Driver Allowance",
        32: "Covid Allowance",
        33: "Bonus",
        34: "Travel Allowance",
        35: "Cleaning allowance",
        36: "STR allowance",
        37: "Any other Allowance",
        38: "OT Hours",
        39: "Rate",
        40: "Current OT Amount",
        41: "OT Arrears",
        42: "Total OT for the month",
        # 43 is AQ (merged AQ3:AQ4)
        44: "PF CONTRIBUTION-EMP",
        45: "PF CONTRIBUTION-EMPR",
        46: "ESIC CONTRIBUTION-EMP",
        47: "ESIC CONTRIBUTION-EMPR",
        48: "PT",
        49: "BONUS DEDUCTION IF ANY",
        50: "FINES",
        51: "PENALTY",
        52: "LOAN / ADVANCE",
        53: "EXTRA ADJUSTMENTS/IOU/ARREARS",
        54: "TOTAL DEDUCTIONS FOR THE MONTH",
        # 55 is BC (merged BC3:BC4)
    }
    for col_idx, text in col_headers.items():
        cell = ws.cell(row=4, column=col_idx, value=text)
        cell.font = font_hdr
        cell.fill = fill_col_hdr
        cell.alignment = align_center
        cell.border = border_thin

    ws.row_dimensions[1].height = 22
    ws.row_dimensions[2].height = 22
    ws.row_dimensions[3].height = 24
    ws.row_dimensions[4].height = 36

    # Data rows starting at row 5
    lines_list = list(lines)
    start_row = 5
    for idx, li in enumerate(lines_list, start=1):
        r = start_row + idx - 1
        drv = li.driver
        prof = getattr(drv, "sensitive_profile", None)

        emp_code = f"DRV-{li.driver_id}"
        doj_val = prof.doj if prof and prof.doj else None
        pan_val = _safe_decrypt(prof.pan_number_enc) if (include_sensitive and prof) else ""
        pf_val = _safe_decrypt(prof.pf_number_enc) if (include_sensitive and prof) else ""

        missing = bool(li.salary_missing or li.tax_rule_missing)
        pkg = li.package_snapshot or {}
        att = li.attendance_snapshot or {}
        earn = (pkg.get("salary_config") or {}).get("components", {}).get("earnings", {})
        ot_rate = (pkg.get("salary_config") or {}).get("components", {}).get("overtime", {}).get("ot_rate_per_hour")
        bd = pkg.get("breakdown") or {}
        att_sal = bd.get("att_salary") or {}
        allowances = bd.get("allowances") or {}
        ot_bd = bd.get("ot") or {}
        ded = bd.get("deductions") or {}

        pkg_basic = None if missing else _num(earn.get("basic"))
        pkg_hra = None if missing else _num(earn.get("hra"))
        pkg_conv = None if missing else _num(earn.get("conveyance"))
        pkg_oth = None if missing else _num(earn.get("other_allowance"))
        pkg_total = (
            None
            if missing
            else (pkg_basic or 0) + (pkg_hra or 0) + (pkg_conv or 0) + (pkg_oth or 0)
        )

        # Extra allowances mapping:
        # AB: EXTRA DAYS, AC: EXTRA DAYS AMOUNT,
        # AD: Mobile / Off-day allowance, AH: Travel/Reimbursement, AK: Any other / Arrears
        offday_allow = None if missing else _num(allowances.get("offday_allowance"))
        reimb_amt = None if missing else _num(allowances.get("reimbursement"))
        arrears_amt = None if missing else _num(allowances.get("arrears"))

        row_values = {
            1: idx,
            2: emp_code,
            3: doj_val.strftime("%d.%m.%Y") if doj_val else "",
            4: pan_val,
            5: pf_val,
            6: drv.name,
            7: "CHAUFFEUR",
            8: pkg_basic,
            9: pkg_hra,
            10: pkg_conv,
            11: pkg_oth,
            12: pkg_total,
            13: _num(att.get("days_in_month")),
            14: None,  # Lve
            15: _num(att.get("absent_days")),
            16: _num(att.get("present_days")),
            17: None,  # Hf-Day
            18: None,  # Paid Offs
            19: _num(att.get("holiday_days")),
            20: None,  # Sunday
            21: _num(att.get("paid_days")),  # Actual Duty day
            22: None if missing else _num(li.days_pay),
            23: None if missing else _num(att_sal.get("basic")),
            24: None if missing else _num(att_sal.get("hra")),
            25: None if missing else _num(att_sal.get("conv")),
            26: None if missing else _num(att_sal.get("other")),
            27: None if missing else _num(li.att_gross_pay),
            28: None if missing else _num(allowances.get("extra_days") if allowances.get("extra_days") is not None else att.get("extra_days")),
            29: None if missing else _num(allowances.get("extra_days_amount")),
            30: offday_allow,
            31: None,
            32: None,
            33: None,
            34: reimb_amt,
            35: None,
            36: None,
            37: arrears_amt,
            38: _num(att.get("ot_hours")),
            39: None if missing else _num(ot_rate),
            40: None if missing else _num(ot_bd.get("current_ot")),
            41: None,
            42: None if missing else _num(li.total_ot),
            43: None if missing else _num(li.total_gross_payout),
            44: None if missing else _num(ded.get("pf_emp")),
            45: None if missing else _num(ded.get("pf_empr")),
            46: None if missing else _num(ded.get("esic_emp")),
            47: None if missing else _num(ded.get("esic_empr")),
            48: None if missing else _num(ded.get("pt")),
            49: None,
            50: None,
            51: None,
            52: None if missing else _num(ded.get("loan")),
            53: None,
            54: None if missing else _num(li.total_deductions),
            55: None if missing else _num(li.net_pay),
        }

        for col_idx in range(1, 56):
            val = row_values.get(col_idx)
            cell = ws.cell(row=r, column=col_idx, value=val)
            cell.font = font_data
            cell.border = border_thin
            if col_idx in (1, 3, 13, 15, 16, 19, 21, 28):
                cell.alignment = align_center
            elif col_idx in (2, 4, 5, 6, 7):
                cell.alignment = align_left
            else:
                cell.alignment = align_right
                if col_idx in (38, 39):
                    cell.number_format = "0.00"
                elif val is not None:
                    cell.number_format = "0"

    # Totals row (matches green #FFC5E0B4 row in reference)
    end_row = start_row + len(lines_list) - 1
    total_row = end_row + 1 if lines_list else start_row
    ws.cell(row=total_row, column=6, value="TOTAL").font = font_total
    for col_idx in range(1, 56):
        cell = ws.cell(row=total_row, column=col_idx)
        cell.border = border_thin
        if col_idx >= 8:
            cell.fill = fill_total
            cell.font = font_total
            cell.alignment = align_right
            col_letter = get_column_letter(col_idx)
            if lines_list:
                cell.value = f"=SUM({col_letter}{start_row}:{col_letter}{end_row})"
            else:
                cell.value = 0
            cell.number_format = "0.00" if col_idx in (38, 39) else "0"

    # Sensible column widths
    widths = {
        1: 7, 2: 12, 3: 14, 4: 14, 5: 16, 6: 26, 7: 13,
        43: 16, 54: 18, 55: 18,
    }
    for col_idx in range(1, 56):
        col_letter = get_column_letter(col_idx)
        ws.column_dimensions[col_letter].width = widths.get(col_idx, 13)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
