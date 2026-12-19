import React from 'react'
import type { AttendanceDriverItem, AttendanceStatus, AttendanceShiftDetail } from '../../types/attendance'
import { getTodayIst } from '../../utils/dateUtils'

function formatHHMM(val?: string | null): string {
  if (!val) return '-'
  const isoMatch = val.match(/T(\d{2}:\d{2})/)
  if (isoMatch) return isoMatch[1]
  const hmMatch = val.match(/^(\d{2}:\d{2})/)
  if (hmMatch) return hmMatch[1]
  return val
}

interface AttendanceDriverBlockProps {
  driver: AttendanceDriverItem
  isExpanded: boolean
  onToggleExpand: () => void
  canEdit: boolean
  selectedDayDate: string | null
  onSelectDay: (driverId: number, dateStr: string) => void
  onStatusSlotClick: (driverId: number, dateStr: string, nextStatus: AttendanceStatus | null) => void
  onOpenAddShift?: (driver: AttendanceDriverItem, dateStr: string) => void
}

const STATUS_ROWS: {
  key: AttendanceStatus
  label: string
  letter: string
  dotClass: string
  badgeClass: string
  countKey: 'days_worked' | 'absent_count' | 'holiday_count' | 'review_count'
}[] = [
  {
    key: 'present',
    label: 'Present',
    letter: 'P',
    dotClass: 'bg-[#137333]',
    badgeClass: 'bg-[#E6F4EA] border-[#A8DAB5] text-[#137333]',
    countKey: 'days_worked',
  },
  {
    key: 'absent',
    label: 'Absent',
    letter: 'A',
    dotClass: 'bg-[#C5221F]',
    badgeClass: 'bg-[#FCE8E6] border-[#F5C2C7] text-[#C5221F]',
    countKey: 'absent_count',
  },
  {
    key: 'holiday',
    label: 'Holiday',
    letter: 'H',
    dotClass: 'bg-blue-600',
    badgeClass: 'bg-blue-50 border-blue-200 text-blue-700',
    countKey: 'holiday_count',
  },
  {
    key: 'review',
    label: 'Review',
    letter: 'R',
    dotClass: 'bg-[#8430CE]',
    badgeClass: 'bg-[#F3E8FD] border-[#D7AEFB] text-[#8430CE]',
    countKey: 'review_count',
  },
]

export const AttendanceDriverBlock = React.memo(function AttendanceDriverBlock({
  driver,
  isExpanded,
  onToggleExpand,
  canEdit,
  selectedDayDate,
  onSelectDay,
  onStatusSlotClick,
  onOpenAddShift,
}: AttendanceDriverBlockProps) {
  // Determine which shift details to show in the 2-row grid:
  // By default, show current day's data (today) if present in this month.
  // If user explicitly selected a day (via click), show that selected day.
  const todayIst = getTodayIst()
  const effectiveDayDate = selectedDayDate !== null && selectedDayDate !== undefined
    ? selectedDayDate
    : (driver.days[todayIst] ? todayIst : null)

  let displayedShift: AttendanceShiftDetail | null = null
  let isNoShiftForSelectedDay = false
  let selectedDayLabel = ''
  let selectedDayStatus: AttendanceStatus | null = null

  if (effectiveDayDate && driver.days[effectiveDayDate]) {
    const dayData = driver.days[effectiveDayDate]
    selectedDayLabel = effectiveDayDate === todayIst ? 'Today' : `Day ${dayData.day}`
    selectedDayStatus = dayData.status
    if (dayData.shift) {
      displayedShift = dayData.shift
    } else {
      isNoShiftForSelectedDay = true
    }
  } else if (driver.latest_shift) {
    displayedShift = driver.latest_shift
  }

  const hasSelectedDay = Boolean(effectiveDayDate && driver.days[effectiveDayDate])
  const canAddShift = Boolean(canEdit && hasSelectedDay && isNoShiftForSelectedDay)
  const selectedDayData = effectiveDayDate && driver.days[effectiveDayDate] ? driver.days[effectiveDayDate] : null

  // Format human-friendly review reasons
  const reviewReasonText = React.useMemo(() => {
    if (!selectedDayData || selectedDayData.status !== 'review') return ''
    const rawNote = selectedDayData.note || ''
    const cleaned = rawNote.replace(/^Review:\s*/i, '').trim()
    const codes = cleaned
      ? cleaned.split(',').map((s) => s.trim())
      : (selectedDayData.reason_codes || [])

    if (codes.length === 0) return 'Needs Review'

    return codes
      .map((c) => {
        const u = c.toUpperCase()
        if (u === 'SHORT_HOURS') return 'Short Hours'
        if (u === 'NO_PUNCH_OUT') return 'No Punch Out'
        if (u === 'LATE_IN') return 'Late In'
        if (u === 'EARLY_IN') return 'Early In'
        if (u === 'LOCATION_FLAGGED') return 'Location Flagged'
        if (u === 'SHIFT_FLAGGED') return 'Shift Flagged'
        if (u === 'DATA_MISSING') return 'Data Missing'
        return c
      })
      .join(', ')
  }, [selectedDayData])

  // Days array for the month (1..31)
  const daysList = Object.values(driver.days).sort((a, b) => a.day - b.day)

  const handleSlotClick = (dateStr: string) => {
    // Single click: only select day to view shift details
    onSelectDay(driver.id, dateStr)
  }

  const handleSlotDoubleClick = (dateStr: string, rowKey: AttendanceStatus, isFuture: boolean) => {
    onSelectDay(driver.id, dateStr)
    if (!canEdit || isFuture) return
    const currentDayStatus = driver.days[dateStr]?.status ?? null
    if (currentDayStatus === rowKey) {
      onStatusSlotClick(driver.id, dateStr, null)
    } else {
      onStatusSlotClick(driver.id, dateStr, rowKey)
    }
  }

  return (
    <div className="border-b border-slate-200 bg-white hover:bg-slate-50/50 transition-colors">
      {/* ── Driver Header Block: Name on left, 2 aligned rows on right ── */}
      <div
        onClick={() => {
          const selection = window.getSelection()?.toString()
          if (selection && selection.trim().length > 0) return
          onToggleExpand()
        }}
        className="px-4 sm:px-6 py-3 cursor-pointer flex flex-col lg:flex-row lg:items-center gap-3 lg:gap-6"
      >
        {/* Left: Expand Icon + Driver Name & ID */}
        <div className="flex items-center gap-3 shrink-0 w-full sm:w-auto lg:w-[200px] xl:w-[220px]">
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation()
              onToggleExpand()
            }}
            aria-label={isExpanded ? 'Collapse month attendance' : 'Expand month attendance'}
            title={isExpanded ? 'Collapse month attendance' : 'Expand month attendance'}
            className="w-5 h-5 flex items-center justify-center text-slate-400 hover:text-slate-800 transition-colors cursor-pointer shrink-0"
          >
            {isExpanded ? (
              <svg
                className="w-4 h-4 text-slate-700"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2.2"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <circle cx="12" cy="12" r="10" />
                <line x1="8" y1="12" x2="16" y2="12" />
              </svg>
            ) : (
              <svg
                className="w-4 h-4 text-slate-500"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2.2"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <circle cx="12" cy="12" r="10" />
                <line x1="12" y1="8" x2="12" y2="16" />
                <line x1="8" y1="12" x2="16" y2="12" />
              </svg>
            )}
          </button>

          <div className="overflow-hidden">
            <div className="font-bold text-slate-900 text-[13px] tracking-wide uppercase leading-tight truncate" title={driver.name}>
              {driver.name}
            </div>
          </div>
        </div>

        {/* Right: Unified 2-Row Aligned Grid (matching exact 6-col structure) */}
        <div className="flex-1 flex flex-col justify-center gap-2.5 w-full">
          {/* ── ROW 1: mob no. | branch | cooridinate in | punch in | total hour | status ── */}
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-x-4 gap-y-2 items-center">
            {/* Col 1: mob no. */}
            <div>
              <div title="Driver registered mobile number" className="text-[10px] font-bold text-slate-400 uppercase tracking-wider leading-none mb-1">
                Mob No.
              </div>
              <div className="text-xs font-semibold text-slate-800 tabular-nums leading-none">
                {driver.mobile || '-'}
              </div>
            </div>

            {/* Col 2: branch */}
            <div>
              <div title="Assigned branch / depot" className="text-[10px] font-bold text-slate-400 uppercase tracking-wider leading-none mb-1">
                Branch
              </div>
              <div className="text-xs font-semibold text-slate-800 uppercase leading-none truncate" title={driver.branch_name}>
                {driver.branch_name}
              </div>
            </div>

            {/* Col 3: cooridinate in */}
            <div>
              <div title="GPS coordinates captured at Punch In" className="text-[10px] font-bold text-slate-400 uppercase tracking-wider leading-none mb-1">
                Coordinate In
              </div>
              <div className="text-[11px] font-mono text-slate-700 leading-tight">
                {isNoShiftForSelectedDay ? '-' : displayedShift?.in_coords || '-'}
              </div>
            </div>

            {/* Col 4: punch in */}
            <div>
              <div title="Shift start time (HH:MM)" className="text-[10px] font-bold text-slate-400 uppercase tracking-wider leading-none mb-1">
                Punch In {selectedDayLabel ? `(${selectedDayLabel})` : ''}
              </div>
              <div className="text-xs font-medium text-slate-800 tabular-nums leading-none">
                {isNoShiftForSelectedDay ? 'No shift' : formatHHMM(displayedShift?.punch_in_at)}
              </div>
            </div>

            {/* Col 5: total hour */}
            <div>
              <div title="Total worked hours for the selected day's shift(s)" className="text-[10px] font-bold text-slate-400 uppercase tracking-wider leading-none mb-1">
                Total Hour
              </div>
              <div className="text-xs font-bold text-slate-900 tabular-nums leading-none">
                {isNoShiftForSelectedDay ? '-' : displayedShift?.total_hours || '-'}
              </div>
              {!isNoShiftForSelectedDay && (displayedShift?.shift_count ?? 1) >= 2 && (
                <div className="text-[10px] text-slate-400 font-medium leading-tight mt-0.5">
                  shift 1 + shift 2
                </div>
              )}
            </div>

            {/* Col 6: status + edit button beside it */}
            <div className="flex items-center justify-between gap-1.5">
              <div className="min-w-0">
                <div title="Attendance status for the selected day" className="text-[10px] font-bold text-slate-400 uppercase tracking-wider leading-none mb-1">
                  Status
                </div>
                <div>
                  {effectiveDayDate ? (
                    selectedDayStatus ? (
                      <div className="text-xs font-semibold flex items-center gap-1.5 leading-none">
                        <span className={`w-2 h-2 rounded-full ${
                          selectedDayStatus === 'present' ? 'bg-emerald-500' :
                          selectedDayStatus === 'absent' ? 'bg-rose-500' :
                          selectedDayStatus === 'holiday' ? 'bg-blue-600' : 'bg-purple-500'
                        }`} />
                        <span className={`capitalize ${
                          selectedDayStatus === 'present' ? 'text-emerald-700 font-bold' :
                          selectedDayStatus === 'absent' ? 'text-rose-700 font-bold' :
                          selectedDayStatus === 'holiday' ? 'text-blue-700 font-bold' : 'text-purple-700 font-bold'
                        }`}>
                          {selectedDayStatus}
                        </span>
                      </div>
                    ) : (displayedShift?.status === 'OPEN' || displayedShift?.status === 'ACTIVE') ? (
                      <div className="text-xs font-semibold flex items-center gap-1.5 leading-none">
                        <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
                        <span className="text-emerald-700 font-medium">On Duty</span>
                      </div>
                    ) : (
                      <span className="text-xs text-slate-400 font-medium">-</span>
                    )
                  ) : (
                    <div className="text-xs font-semibold flex items-center gap-1.5 leading-none">
                      <span
                        className={`w-1.5 h-1.5 rounded-full ${
                          driver.is_active ? 'bg-emerald-500 animate-pulse' : 'bg-slate-400'
                        }`}
                      />
                      <span className={driver.is_active ? 'text-emerald-700' : 'text-slate-500'}>
                        {driver.is_active ? 'Active' : 'Inactive'}
                      </span>
                    </div>
                  )}
                </div>
              </div>

              {/* Edit / Add Shift Button beside Status (active only when selected day has no shift) */}
              <button
                type="button"
                disabled={!canAddShift}
                onClick={(e) => {
                  e.stopPropagation()
                  if (canAddShift && effectiveDayDate && onOpenAddShift) {
                    onOpenAddShift(driver, effectiveDayDate)
                  }
                }}
                title={
                  canAddShift
                    ? `Add manual shift for ${selectedDayLabel} (${effectiveDayDate})`
                    : effectiveDayDate
                    ? `Shift already exists for ${selectedDayLabel}`
                    : 'Select a day without a shift to add manual shift'
                }
                className={`w-8 h-8 rounded-lg flex items-center justify-center transition-all shrink-0 ${
                  canAddShift
                    ? 'text-rose-700 bg-rose-50 hover:bg-rose-100 hover:text-rose-800 border border-rose-200/70 shadow-xs cursor-pointer'
                    : 'text-slate-300 bg-slate-50 border border-slate-200/60 cursor-not-allowed opacity-60'
                }`}
              >
                <span className="material-symbols-outlined text-[18px]">edit_calendar</span>
              </button>
            </div>
          </div>

          {/* ── ROW 2: duty hour | category | corridinate out | punch out | extra hour | gps ── */}
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-x-4 gap-y-2 items-center pt-2 border-t border-slate-100">
            {/* Col 1: duty hour (strictly below mob no.) */}
            <div>
              <div className="text-[10px] font-bold text-slate-400 uppercase tracking-wider leading-none mb-1">
                Duty Hour
              </div>
              <div className="text-xs font-bold text-slate-900 tabular-nums leading-none">
                {driver.duty_hours ? `${driver.duty_hours}h` : '-'}
              </div>
            </div>

            {/* Col 2: category (strictly below branch) */}
            <div>
              <div className="text-[10px] font-bold text-slate-400 uppercase tracking-wider leading-none mb-1">
                Category
              </div>
              <div className="text-xs font-semibold text-slate-800 leading-none truncate" title={displayedShift?.category || driver.category}>
                {displayedShift?.category || driver.category}
              </div>
            </div>

            {/* Col 3: corridinate out (strictly below cooridinate in) */}
            <div>
              <div className="text-[10px] font-bold text-slate-400 uppercase tracking-wider leading-none mb-1">
                Coordinate Out
              </div>
              <div className="text-[11px] font-mono text-slate-700 leading-tight">
                {isNoShiftForSelectedDay ? '-' : displayedShift?.out_coords || '-'}
              </div>
            </div>

            {/* Col 4: punch out (strictly below punch in) */}
            <div>
              <div title="Shift end time (HH:MM)" className="text-[10px] font-bold text-slate-400 uppercase tracking-wider leading-none mb-1">
                Punch Out
              </div>
              <div className="text-xs font-medium text-slate-800 tabular-nums leading-none">
                {isNoShiftForSelectedDay ? '-' : formatHHMM(displayedShift?.punch_out_at)}
              </div>
            </div>

            {/* Col 5: extra hour (strictly below total hour) */}
            <div>
              <div title="Overtime hours worked beyond scheduled duty hours" className="text-[10px] font-bold text-slate-400 uppercase tracking-wider leading-none mb-1">
                Extra Hour
              </div>
              <div className="text-xs font-semibold text-slate-700 tabular-nums leading-none">
                {isNoShiftForSelectedDay ? '-' : displayedShift?.extra_hours || '-'}
              </div>
            </div>

            {/* Col 6: gps (strictly below status) + review reason (strictly below edit option) */}
            <div className="flex items-center justify-between gap-1.5">
              <div>
                <div title="GPS verification status (OK or FLAGGED)" className="text-[10px] font-bold text-slate-400 uppercase tracking-wider leading-none mb-1">
                  GPS
                </div>
                <div>
                  {isNoShiftForSelectedDay ? (
                    <span className="text-slate-400">-</span>
                  ) : displayedShift?.is_flagged ? (
                    <span className="inline-flex items-center px-1.5 py-0.5 rounded text-[10px] font-bold bg-rose-100 text-rose-700 border border-rose-300">
                      FLAGGED
                    </span>
                  ) : displayedShift?.punch_in_at && displayedShift.punch_in_at !== '-' ? (
                    <span className="inline-flex items-center px-1.5 py-0.5 rounded text-[10px] font-bold bg-emerald-50 text-emerald-700 border border-emerald-200">
                      OK
                    </span>
                  ) : (
                    <span className="text-slate-400">-</span>
                  )}
                </div>
              </div>

              {/* Review Reason below Edit Option */}
              {selectedDayStatus === 'review' && reviewReasonText && (
                <div className="text-right min-w-0 max-w-[130px]">
                  <div className="text-[10px] font-bold text-purple-600 uppercase tracking-wider leading-none mb-1">
                    Reason
                  </div>
                  <span
                    className="inline-block max-w-[130px] truncate text-[10px] font-bold text-purple-700 bg-purple-50 border border-purple-200/90 px-1.5 py-0.5 rounded shadow-2xs leading-tight"
                    title={reviewReasonText}
                  >
                    {reviewReasonText}
                  </span>
                </div>
              )}
            </div>
          </div>
        </div>
      </div>

      {/* ── EXPANDED MONTH STATUS ROWS MATRIX (INSPIRATION LAYOUT) ── */}
      {isExpanded && (
        <div className="bg-[#FAF7F2] border-t border-stone-200 px-4 sm:px-6 py-4 transition-all">
          {/* Header Title matching inspo */}
          <div className="flex items-center justify-between text-xs mb-3 pb-1 border-b border-stone-200/60">
            <span className="font-bold text-stone-800 text-[11px] sm:text-xs tracking-wider uppercase">
              {daysList.length > 0
                ? new Date(daysList[0].date).toLocaleString('en-US', { month: 'long', year: 'numeric' }).toUpperCase()
                : 'MONTHLY ATTENDANCE'}{' '}
              · MONTHLY ATTENDANCE (STATUS ROWS)
            </span>
            <span className="text-[11px] text-stone-500 hidden sm:inline">
              {canEdit
                ? 'Click any date to view shift · Double-click a slot to edit status'
                : 'Click any date to inspect shift details'}
            </span>
          </div>

          {/* Matrix Table with horizontal scroll support */}
          <div className="overflow-x-auto pb-1">
            <div className="inline-flex flex-col gap-1.5 min-w-max">
              {/* Day numbers header row */}
              <div className="flex items-center">
                {/* Blank space above status label column */}
                <div className="w-24 sm:w-28 shrink-0" />

                {/* Day numbers 1..31 */}
                <div className="flex items-center gap-1">
                  {daysList.map((d) => {
                    const isSelected = effectiveDayDate === d.date
                    const isSunday = new Date(d.date + 'T00:00:00').getDay() === 0
                    return (
                      <div
                        key={d.date}
                        onClick={() => handleSlotClick(d.date)}
                        className={`w-7 sm:w-8 text-center text-[11px] font-bold cursor-pointer select-none ${
                          isSunday
                            ? isSelected
                              ? 'text-blue-600 underline decoration-2'
                              : 'text-blue-600'
                            : isSelected
                            ? 'text-[#BB0017] underline decoration-2'
                            : 'text-slate-500'
                        }`}
                        title={`Day ${d.day} (${d.date})${isSunday ? ' - Sunday' : ''} — Click to view shift`}
                      >
                        {d.day}
                      </div>
                    )
                  })}
                </div>

                {/* Total label */}
                <div className="w-12 sm:w-14 shrink-0 text-center text-[10px] font-bold text-slate-400 uppercase tracking-wider pl-2">
                  Total
                </div>
              </div>

              {/* 4 Status Rows: Present, Absent, Holiday, Review */}
              {STATUS_ROWS.map((row) => {
                const count = driver.summary[row.countKey]

                return (
                  <div key={row.key} className="flex items-center">
                    {/* Status Label on Left */}
                    <div className="w-24 sm:w-28 shrink-0 flex items-center pr-2">
                      <span className={`w-2 h-2 sm:w-2.5 sm:h-2.5 rounded-full mr-2 shrink-0 ${row.dotClass}`} />
                      <span className="text-xs font-semibold text-slate-700 leading-none">
                        {row.label}
                      </span>
                    </div>

                    {/* Day Slot Cells */}
                    <div className="flex items-center gap-1">
                      {daysList.map((d) => {
                        const isMatch = d.status === row.key
                        const isFuture = d.is_future

                        return (
                          <div
                            key={d.date}
                            className="w-7 h-7 sm:w-8 sm:h-8 shrink-0 flex items-center justify-center p-0.5"
                          >
                            <button
                              type="button"
                              disabled={isFuture}
                              onClick={() => handleSlotClick(d.date)}
                              onDoubleClick={() => handleSlotDoubleClick(d.date, row.key, isFuture)}
                              title={
                                isFuture
                                  ? `Day ${d.day} (Future date)`
                                  : isMatch
                                  ? `Day ${d.day}: ${row.label}${d.note ? ` (${d.note})` : ''}. Click to view shift${canEdit ? '; double-click to unmark' : ''}`
                                  : `Day ${d.day}: Click to view shift${canEdit ? `; double-click to mark ${row.label}` : ''}`
                              }
                              className={`w-full h-full rounded-md sm:rounded-lg flex items-center justify-center text-xs font-bold transition-all ${
                                isFuture
                                  ? 'bg-stone-100/40 border border-stone-200/50 opacity-40 cursor-not-allowed'
                                  : isMatch
                                  ? `border shadow-2xs cursor-pointer hover:brightness-95 active:scale-95 ${row.badgeClass}`
                                  : 'bg-white border border-stone-200/80 hover:border-stone-400 hover:bg-stone-50/80 active:scale-95 cursor-pointer'
                              }`}
                            >
                              {isMatch ? row.letter : null}
                            </button>
                          </div>
                        )
                      })}
                    </div>

                    {/* Row Total */}
                    <div className="w-12 sm:w-14 shrink-0 text-center text-xs font-bold text-slate-700 tabular-nums pl-2">
                      {count}
                    </div>
                  </div>
                )
              })}
            </div>
          </div>
        </div>
      )}
    </div>
  )
})
