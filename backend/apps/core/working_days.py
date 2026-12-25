from datetime import date, timedelta


def compute_working_days_and_leave_summary(
    *,
    period_start: date,
    period_end: date,
    att_rows: list,
    leave_rows: list,
) -> dict:
    """
    Single source of truth for working days and leave usage across Salary, ESIC, and Leave Tracker.

    Rules:
    - calendar_days = (period_end - period_start).days + 1
    - working_days = calendar_days - unapproved_absent_days - (unapproved_half_days // 2)
    - Approved leave, holidays, and unmarked days are never deducted from working_days.
    - availed_leave_days counts approved/availed leave days (including approved absences)
      and direct on_leave attendance marks, NOT unpaid absences.
    """
    calendar_days = max(0, (period_end - period_start).days + 1)

    approved_full_dates: set[date] = set()
    approved_half_dates: set[date] = set()
    unapproved_half_dates: list[date] = []

    for lv in leave_rows:
        lv_status = str(getattr(lv, "status", "")).lower()
        dur = str(getattr(lv, "duration_type", "full_day")).lower()
        cur = max(period_start, lv.from_date)
        end = min(period_end, lv.to_date)
        while cur <= end:
            if lv_status in ("approved", "availed"):
                if dur == "full_day":
                    approved_full_dates.add(cur)
                else:
                    approved_half_dates.add(cur)
            elif lv_status in ("pending", "rejected") and dur != "full_day":
                unapproved_half_dates.append(cur)
            cur += timedelta(days=1)

    unapproved_absent_days = 0
    unapproved_half_days = 0
    seen_half_dates: set[date] = set()
    on_leave_att_dates: set[date] = set()

    for d in unapproved_half_dates:
        if d not in approved_full_dates and d not in approved_half_dates:
            unapproved_half_days += 1
            seen_half_dates.add(d)

    for m in att_rows:
        m_status = str(getattr(m, "status", "")).lower()
        m_res = str(getattr(m, "flag_resolution", "") or "").lower()
        d = m.date
        if d < period_start or d > period_end:
            continue
        if m_status == "holiday":
            continue
        if m_status == "on_leave":
            if d not in approved_full_dates and d not in approved_half_dates:
                on_leave_att_dates.add(d)
            continue
        if d in approved_full_dates:
            # Approved leave covers the full day (including approved absences).
            continue
        if m_status == "half_day" and d not in approved_half_dates and d not in seen_half_dates:
            unapproved_half_days += 1
        elif m_status == "absent" or m_res == "rejected":
            if d in approved_half_dates:
                # Approved half day covers half; remaining half counts as 1 unapproved half day.
                if d not in seen_half_dates:
                    unapproved_half_days += 1
            else:
                unapproved_absent_days += 1

    deducted_days = unapproved_absent_days + (unapproved_half_days // 2)
    working_days = max(0, calendar_days - deducted_days)

    availed_full = len(approved_full_dates) + len(on_leave_att_dates)
    availed_half = len(approved_half_dates - approved_full_dates - on_leave_att_dates)
    availed_leave_days = round(availed_full + (availed_half * 0.5), 2)

    return {
        "calendar_days": calendar_days,
        "working_days": working_days,
        "deducted_days": deducted_days,
        "unapproved_absent_days": unapproved_absent_days,
        "unapproved_half_days": unapproved_half_days,
        "availed_leave_days": availed_leave_days,
    }
