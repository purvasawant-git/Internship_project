import React, { useState } from 'react'
import type { ShiftRecord } from '../../types/operations'
import {
  formatIstTime,
  formatWorkDate,
  formatDuration,
  formatIstDate,
  formatDisplayDate,
  isDateExpired,
  getInitials,
  getIstCalendarDayDiff,
} from '../../utils/dateUtils'
import { useAuth } from '../../auth/AuthContext'
import { can } from '../../auth/rbac'
import { getShiftStatusConfig } from '../../utils/shiftStatus'

/**
 * Calculates Total Hours and Extra Hours (Total - Duty)
 */
function calculateShiftHours(
  punchIn?: string | null,
  punchOut?: string | null,
  durationMinutes?: number | null,
  dutyHours?: number | null
): { totalHours: string; extraHours: string } {
  let totalMin: number | null = null

  if (punchIn && punchOut) {
    const diffMs = new Date(punchOut).getTime() - new Date(punchIn).getTime()
    if (diffMs > 0) {
      totalMin = Math.floor(diffMs / (1000 * 60))
    }
  } else if (durationMinutes != null && durationMinutes > 0) {
    totalMin = durationMinutes
  }

  if (totalMin == null) {
    return { totalHours: '-', extraHours: '-' }
  }

  const totH = Math.floor(totalMin / 60)
  const totM = totalMin % 60
  const totalHoursStr = `${totH}h ${totM}m`

  if (dutyHours != null && dutyHours > 0) {
    const dutyMin = Math.round(dutyHours * 60)
    const extraMin = totalMin - dutyMin
    if (extraMin > 0) {
      const extH = Math.floor(extraMin / 60)
      const extM = extraMin % 60
      return {
        totalHours: totalHoursStr,
        extraHours: `${extH}h ${extM}m`,
      }
    } else {
      return {
        totalHours: totalHoursStr,
        extraHours: '0h 0m',
      }
    }
  }

  return {
    totalHours: totalHoursStr,
    extraHours: '0h 0m',
  }
}



interface ShiftRowProps {
  shift: ShiftRecord
  onReview: (shift: ShiftRecord) => void
  onCorrect: (shift: ShiftRecord) => void
  isExpanded?: boolean
  onToggleExpand?: (id: number) => void
}

export const ShiftRow = React.memo(function ShiftRow({
  shift,
  onReview,
  onCorrect,
  isExpanded: controlledExpanded,
  onToggleExpand,
}: ShiftRowProps) {
  const { user } = useAuth()
  const canEditShifts = can(user, 'edit', 'shifts')
  const statusConfig = getShiftStatusConfig(shift.status)
  const isOpen = shift.status === 'OPEN'
  const isAutoClosed = shift.status === 'AUTO_CLOSED'
  const hasGpsFlag = shift.in_flagged || shift.out_flagged
  const dayDiff = getIstCalendarDayDiff(shift.punch_in_at, shift.punch_out_at)

  const [localExpanded, setLocalExpanded] = useState(false)
  const isRowExpanded = controlledExpanded !== undefined ? controlledExpanded : localExpanded

  const handleToggle = (e?: React.MouseEvent) => {
    if (e) e.stopPropagation()
    if (onToggleExpand) {
      onToggleExpand(shift.id)
    } else {
      setLocalExpanded((prev) => !prev)
    }
  }

  const hoursData = calculateShiftHours(
    shift.punch_in_at,
    shift.punch_out_at,
    shift.duration_minutes,
    shift.driver_duty_hours
  )

  return (
    <>
      {/* Main Table Row: Clicking row expands (+/-), clicking Status or Punches opens review modal */}
      <tr
        onClick={() => handleToggle()}
        className={`border-b border-slate-100 hover:bg-slate-50/80 transition-colors cursor-pointer ${
          hasGpsFlag ? 'bg-rose-50/20' : ''
        }`}
      >
        {/* 1. Driver Info with Expand Icon and Avatar */}
        <td className="px-5 py-3">
          <div className="flex items-center gap-2.5">
            {/* Expand / Collapse Button (Crisp SVG circle) */}
            <button
              type="button"
              onClick={(e) => handleToggle(e)}
              aria-label={isRowExpanded ? 'Collapse details' : 'Expand details'}
              title={isRowExpanded ? 'Collapse details' : 'Expand details'}
              className="w-5 h-5 flex items-center justify-center text-slate-400 hover:text-slate-800 transition-colors cursor-pointer shrink-0"
            >
              {isRowExpanded ? (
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
                  className="w-4 h-4 text-slate-500 hover:text-slate-800"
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

            {/* Driver Avatar Circle */}
            <div className="w-7 h-7 rounded-full bg-slate-200 text-slate-700 font-bold text-[11px] flex items-center justify-center shrink-0 select-none">
              {getInitials(shift.driver_name)}
            </div>

            <div>
              <div className="font-semibold text-slate-900 text-xs flex items-center gap-1.5 leading-snug">
                <span>{shift.driver_name}</span>
                {hasGpsFlag && (
                  <span
                    title="GPS accuracy flagged during shift"
                    className="inline-flex items-center gap-0.5 px-1 py-0.2 text-[10px] font-bold text-rose-700 bg-rose-100 rounded border border-rose-200"
                  >
                    <span className="material-symbols-outlined text-[12px]">warning</span>
                    FLAG
                  </span>
                )}
              </div>
              <div className="text-[11px] text-slate-500 flex items-center gap-2 leading-none mt-0.5">
                <span>#{shift.driver_id}</span>
                {shift.driver_mobile && (
                  <>
                    <span className="text-slate-300">•</span>
                    <span>{shift.driver_mobile}</span>
                  </>
                )}
              </div>
            </div>
          </div>
        </td>

        {/* 2. Branch */}
        <td className="px-5 py-3 whitespace-nowrap text-xs text-slate-800 font-medium">
          {shift.branch_name}
        </td>

        {/* 3. Category */}
        <td className="px-5 py-3 whitespace-nowrap text-xs text-slate-600">
          {(() => {
            const cat = shift.category?.trim() || 'Corporate'
            const isStr = cat.toUpperCase().startsWith('STR')
            return (
              <span
                className={`inline-flex items-center px-2 py-0.5 rounded text-[11px] font-bold max-w-[160px] truncate ${
                  isStr
                    ? 'bg-blue-50 text-blue-700 border border-blue-200/60'
                    : 'bg-purple-50 text-purple-700 border border-purple-200/60'
                }`}
                title={cat}
              >
                {cat}
              </span>
            )
          })()}
        </td>

        {/* 4. Date & Shift # */}
        <td className="px-5 py-3 whitespace-nowrap text-xs">
          <div className="text-slate-800 font-medium leading-tight">{formatWorkDate(shift.business_date)}</div>
          <div className="text-[11px] text-slate-500 leading-tight mt-0.5">Shift #{shift.shift_no}</div>
        </td>

        {/* 5. Status Badge: Clicking here opens the Shift Review Card Modal */}
        <td
          onClick={(e) => {
            e.stopPropagation()
            onReview(shift)
          }}
          title="Click to view full shift details"
          className="px-5 py-3 whitespace-nowrap cursor-pointer hover:bg-slate-100/60 transition-colors"
        >
          <span
            title={isAutoClosed ? 'Auto-closed by system due to 24-hour limit' : undefined}
            className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold border ${statusConfig.badgeClass}`}
          >
            <span
              className={`w-1.5 h-1.5 rounded-full ${statusConfig.dotClass} ${isOpen ? 'animate-pulse' : ''}`}
            />
            {statusConfig.label}
          </span>
        </td>

        {/* 6. Clock Times (Punch In / Out): Clicking here opens the Shift Review Card Modal */}
        <td
          onClick={(e) => {
            e.stopPropagation()
            onReview(shift)
          }}
          title="Click to view full shift details"
          className="px-5 py-3 whitespace-nowrap text-xs cursor-pointer hover:bg-slate-100/60 transition-colors"
        >
          <div className="flex flex-col gap-0.5">
            <div className="flex items-center gap-1.5 text-slate-800 leading-tight">
              <span className="text-[9px] font-bold text-slate-400 font-sans tracking-wide">IN:</span>
              <span className="font-semibold tabular-nums">{formatIstTime(shift.punch_in_at)}</span>
              <span className="text-[11px] text-slate-500">
                {formatIstDate(shift.punch_in_at)}
              </span>
            </div>
            <div className="flex items-center gap-1.5 text-slate-600 leading-tight">
              <span className="text-[9px] font-bold text-slate-400 font-sans tracking-wide">OUT:</span>
              {shift.punch_out_at ? (
                <>
                  <span className="font-semibold tabular-nums">{formatIstTime(shift.punch_out_at)}</span>
                  <span
                    className={`text-[11px] ${dayDiff > 0 ? 'text-amber-800 font-semibold' : 'text-slate-500'}`}
                  >
                    {formatIstDate(shift.punch_out_at)}
                  </span>
                  {dayDiff > 0 && (
                    <span
                      title={`Punched out ${dayDiff} day${dayDiff > 1 ? 's' : ''} after punch in`}
                      className="inline-flex items-center px-1.5 py-0.2 rounded text-[9px] font-bold bg-amber-100 text-amber-800 border border-amber-300 font-sans ml-0.5"
                    >
                      +{dayDiff}d
                    </span>
                  )}
                </>
              ) : (
                <span className="text-emerald-600 text-[11px] font-medium flex items-center gap-1">
                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
                  Active Duty
                </span>
              )}
            </div>
          </div>
        </td>

        {/* 7. Duration */}
        <td className="px-5 py-3 whitespace-nowrap text-xs font-medium text-slate-800 tabular-nums">
          {formatDuration(shift.duration_minutes, isOpen)}
        </td>

        {/* 8. Telemetry GPS Badges */}
        <td className="px-5 py-3 whitespace-nowrap text-xs">
          <div className="flex flex-col gap-0.5">
            <span className="inline-flex items-center gap-1 text-[11px] leading-tight">
              <span className="text-[10px] text-slate-400">IN:</span>
              {shift.in_flagged ? (
                <span className="font-semibold text-rose-600">Flagged</span>
              ) : (
                <span className="text-emerald-700 font-medium">OK</span>
              )}
            </span>
            <span className="inline-flex items-center gap-1 text-[11px] leading-tight">
              <span className="text-[10px] text-slate-400">OUT:</span>
              {shift.out_flagged ? (
                <span className="font-semibold text-rose-600">Flagged</span>
              ) : isOpen ? (
                <span className="text-slate-400">—</span>
              ) : (
                <span className="text-emerald-700 font-medium">OK</span>
              )}
            </span>
          </div>
        </td>

        {/* 9. Actions */}
        <td className="px-5 py-3 whitespace-nowrap text-right sticky right-0 bg-white group-hover:bg-slate-50 transition-colors z-10 shadow-[-4px_0_8px_rgba(0,0,0,0.04)]">
          {canEditShifts && (
            <div className="flex items-center justify-end">
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation()
                  onCorrect(shift)
                }}
                title="Manual Shift Correction"
                className="p-1 text-slate-400 hover:text-rose-700 hover:bg-rose-50 rounded-lg transition-colors cursor-pointer"
              >
                <span className="material-symbols-outlined text-[18px]">edit_calendar</span>
              </button>
            </div>
          )}
        </td>
      </tr>

      {/* Expandable Details Row - Seamless 4-Section Layout (No Boxes, No Wasted Space) */}
      {isRowExpanded && (
        <tr
          onClick={(e) => e.stopPropagation()}
          className="bg-[#FAF7F2] border-b border-stone-200 transition-colors"
        >
          <td colSpan={9} className="py-3 px-6 bg-[#FAF7F2]">
            <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 divide-y md:divide-y-0 md:divide-x divide-stone-300/60">
              {/* 1. Driver Details Section */}
              <div className="pr-4 sm:pr-5 py-1 flex flex-col justify-between">
                <div>
                  <h4 className="text-[11px] font-bold text-slate-800 tracking-wider uppercase mb-2">
                    Driver Details
                  </h4>
                  <div className="space-y-1 text-xs">
                    <div className="flex items-center justify-between py-1 leading-tight border-b border-stone-200/40">
                      <span className="text-[11px] text-stone-500 font-medium">DOB</span>
                      <span className="font-semibold text-slate-800 tabular-nums">
                        {formatDisplayDate(shift.driver_dob)}
                      </span>
                    </div>
                    <div className="flex items-center justify-between py-1 leading-tight border-b border-stone-200/40">
                      <span className="text-[11px] text-stone-500 font-medium">Driver License No.</span>
                      <span className="font-semibold text-slate-800">
                        {shift.driver_dl_number || '-'}
                      </span>
                    </div>
                    <div className="flex items-center justify-between py-1 leading-tight">
                      <span className="text-[11px] text-stone-500 font-medium">License Expiry</span>
                      <span
                        className={`font-semibold tabular-nums ${
                          isDateExpired(shift.driver_dl_expiry)
                            ? 'text-rose-600 font-bold'
                            : 'text-slate-800'
                        }`}
                      >
                        {formatDisplayDate(shift.driver_dl_expiry)}
                      </span>
                    </div>
                  </div>
                </div>
              </div>

              {/* 2. GPS Telemetry Section */}
              <div className="px-4 sm:px-5 py-1 flex flex-col justify-between">
                <div>
                  <h4 className="text-[11px] font-bold text-slate-800 tracking-wider uppercase mb-1.5">
                    GPS Telemetry
                  </h4>

                  {/* Sub-section A: Punch In */}
                  <div className="space-y-0.5 text-xs">
                    <div className="font-bold text-slate-800 text-[11px] leading-tight mb-0.5">
                      Punch In - {formatDisplayDate(shift.punch_in_at)}
                    </div>
                    <div className="flex items-center justify-between py-0.5 leading-tight">
                      <span className="text-[11px] text-stone-500 font-medium">Accuracy</span>
                      <span className="font-semibold text-slate-800 tabular-nums">
                        {shift.in_accuracy_m != null ? `${Math.round(shift.in_accuracy_m)} m` : '-'}
                      </span>
                    </div>
                    <div className="flex items-center justify-between py-0.5 leading-tight">
                      <span className="text-[11px] text-stone-500 font-medium">Mock Location</span>
                      {shift.in_is_mocked ? (
                        <span className="px-1.5 py-0.2 rounded text-[10px] font-bold bg-rose-100 text-rose-700 border border-rose-300">
                          Yes
                        </span>
                      ) : (
                        <span className="text-xs text-emerald-700 font-semibold">No</span>
                      )}
                    </div>
                    <div className="flex items-center justify-between py-0.5 leading-tight">
                      <span className="text-[11px] text-stone-500 font-medium">Latitude, Longitude</span>
                      <span className="font-semibold text-slate-800 tabular-nums">
                        {shift.in_lat != null && shift.in_lng != null
                          ? `${Number(shift.in_lat).toFixed(5)}, ${Number(shift.in_lng).toFixed(5)}`
                          : '-'}
                      </span>
                    </div>
                  </div>

                  {/* Sub-section B: Punch Out */}
                  <div className="space-y-0.5 text-xs pt-1 mt-1 border-t border-stone-200/50">
                    <div className="font-bold text-slate-800 text-[11px] leading-tight mb-0.5">
                      Punch Out - {shift.punch_out_at ? formatDisplayDate(shift.punch_out_at) : 'Active Duty'}
                    </div>
                    <div className="flex items-center justify-between py-0.5 leading-tight">
                      <span className="text-[11px] text-stone-500 font-medium">Accuracy</span>
                      <span className="font-semibold text-slate-800 tabular-nums">
                        {shift.out_accuracy_m != null ? `${Math.round(shift.out_accuracy_m)} m` : '-'}
                      </span>
                    </div>
                    <div className="flex items-center justify-between py-0.5 leading-tight">
                      <span className="text-[11px] text-stone-500 font-medium">Mock Location</span>
                      {shift.out_is_mocked ? (
                        <span className="px-1.5 py-0.2 rounded text-[10px] font-bold bg-rose-100 text-rose-700 border border-rose-300">
                          Yes
                        </span>
                      ) : shift.punch_out_at ? (
                        <span className="text-xs text-emerald-700 font-semibold">No</span>
                      ) : (
                        <span className="text-stone-400">-</span>
                      )}
                    </div>
                    <div className="flex items-center justify-between py-0.5 leading-tight">
                      <span className="text-[11px] text-stone-500 font-medium">Latitude, Longitude</span>
                      <span className="font-semibold text-slate-800 tabular-nums">
                        {shift.out_lat != null && shift.out_lng != null
                          ? `${Number(shift.out_lat).toFixed(5)}, ${Number(shift.out_lng).toFixed(5)}`
                          : '-'}
                      </span>
                    </div>
                  </div>
                </div>
              </div>

              {/* 3. Attendance Section */}
              <div className="px-4 sm:px-5 py-1 flex flex-col justify-between">
                <div>
                  <h4 className="text-[11px] font-bold text-slate-800 tracking-wider uppercase mb-2">
                    Attendance
                  </h4>
                  <div className="space-y-1 text-xs">
                    <div className="flex items-center justify-between py-1 leading-tight border-b border-stone-200/40">
                      <span className="text-[11px] text-stone-500 font-medium">Time In</span>
                      <span className="font-semibold text-slate-800 tabular-nums">
                        {formatIstTime(shift.punch_in_at).toLowerCase()}
                      </span>
                    </div>
                    <div className="flex items-center justify-between py-1 leading-tight border-b border-stone-200/40">
                      <span className="text-[11px] text-stone-500 font-medium">Time Out</span>
                      <span className="font-semibold text-slate-800 tabular-nums">
                        {shift.punch_out_at ? formatIstTime(shift.punch_out_at).toLowerCase() : '-'}
                      </span>
                    </div>
                    <div className="flex items-center justify-between py-1 leading-tight border-b border-stone-200/40">
                      <span className="text-[11px] text-stone-500 font-medium">Total Hours</span>
                      <span className="font-semibold text-slate-800 tabular-nums">
                        {hoursData.totalHours}
                      </span>
                    </div>
                    <div className="flex items-center justify-between py-1 leading-tight border-b border-stone-200/40">
                      <span className="text-[11px] text-stone-500 font-medium">Duty Hours</span>
                      <span className="font-semibold text-slate-800 tabular-nums">
                        {shift.driver_duty_hours != null ? `${shift.driver_duty_hours} hrs` : '-'}
                      </span>
                    </div>
                    <div className="flex items-center justify-between py-1 leading-tight">
                      <span className="text-[11px] text-stone-500 font-medium">
                        Extra Hours <span className="text-[9px] text-stone-400">(Total - Duty)</span>
                      </span>
                      <span className="font-semibold text-slate-800 tabular-nums">
                        {hoursData.extraHours}
                      </span>
                    </div>
                  </div>
                </div>
              </div>

              {/* 4. Allowances Section (Derived from Category Rules) */}
              <div className="pl-4 sm:pl-5 py-1 flex flex-col justify-between">
                <div>
                  <div className="flex items-center justify-between mb-2">
                    <h4 className="text-[11px] font-bold text-slate-800 tracking-wider uppercase">
                      Category Allowance
                    </h4>
                    <span className="text-[10px] font-semibold px-2 py-0.5 rounded bg-slate-100 text-slate-700">
                      {shift.category || 'Standard Duty'}
                    </span>
                  </div>
                  <div className="space-y-1.5 text-xs">
                    {hasGpsFlag || isOpen || isAutoClosed ? (
                      <div className="p-2.5 rounded-lg bg-amber-50/70 border border-amber-200/60 text-amber-900">
                        <div className="text-[11px] font-bold flex items-center gap-1.5">
                          <span className="material-symbols-outlined text-[15px] text-amber-600">pending</span>
                          <span>Pending Approval</span>
                        </div>
                        <p className="text-[10px] text-amber-700 mt-0.5">
                          ₹0 allowance earned until this shift/day is reviewed and marked Present.
                        </p>
                      </div>
                    ) : (
                      <div className="p-2.5 rounded-lg bg-emerald-50/70 border border-emerald-200/60 text-emerald-900">
                        <div className="text-[11px] font-bold flex items-center gap-1.5">
                          <span className="material-symbols-outlined text-[15px] text-emerald-600">check_circle</span>
                          <span>Present: Category Allowance Granted</span>
                        </div>
                        <p className="text-[10px] text-emerald-700 mt-0.5">
                          Earns allowances configured in {shift.category || 'assigned ride category'}.
                        </p>
                      </div>
                    )}
                  </div>
                </div>
              </div>
            </div>
          </td>
        </tr>
      )}
    </>
  )
})
