import { useState, useEffect } from 'react'
import type { ShiftRecord, ShiftFullDetailResponse } from '../../types/operations'
import {
  formatIstTime,
  formatIstFull,
  formatIstDate,
  formatIstDateShort,
  getIstCalendarDayDiff,
} from '../../utils/dateUtils'
import { apiClient } from '../../api/client'
import { getShiftStatusConfig } from '../../utils/shiftStatus'

interface ShiftReviewModalProps {
  shift: ShiftRecord
  onClose: () => void
}

export function ShiftReviewModal({ shift, onClose }: ShiftReviewModalProps) {
  const [detail, setDetail] = useState<ShiftFullDetailResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let isMounted = true
    async function loadDetail() {
      try {
        setLoading(true)
        setError(null)
        const res = await apiClient.get<ShiftFullDetailResponse>(`/v1/admin/shifts/${shift.id}`)
        if (isMounted) setDetail(res.data)
      } catch (err: unknown) {
        if (isMounted) {
          const e = err as { response?: { data?: { detail?: string } } }
          setError(e.response?.data?.detail || 'Unable to load shift detail.')
        }
      } finally {
        if (isMounted) setLoading(false)
      }
    }
    loadDetail()
    return () => {
      isMounted = false
    }
  }, [shift.id])

  const punchInIso = detail?.punch_in_at || shift.punch_in_at
  const punchOutIso = detail?.punch_out_at || shift.punch_out_at
  const dayDiff = getIstCalendarDayDiff(punchInIso, punchOutIso)
  const statusStr = detail?.status || shift.status
  const statusConfig = getShiftStatusConfig(statusStr)

  const branchName = detail?.branch_name || shift.branch_name || 'All Branches'
  const categoryName = detail?.category || shift.category || 'Corporate'

  // Format Duration string e.g. "18h 1m"
  const durationStr = (() => {
    const mins = detail?.duration_minutes ?? shift.duration_minutes
    if (mins !== undefined && mins !== null && mins > 0) {
      const h = Math.floor(mins / 60)
      const m = mins % 60
      return h > 0 ? `${h}h ${m}m` : `${m}m`
    }
    if (punchInIso) {
      const inDate = new Date(punchInIso)
      const outDate = punchOutIso ? new Date(punchOutIso) : new Date()
      const diffMins = Math.max(0, Math.floor((outDate.getTime() - inDate.getTime()) / 60000))
      const h = Math.floor(diffMins / 60)
      const m = diffMins % 60
      return h > 0 ? `${h}h ${m}m` : `${m}m`
    }
    return '--'
  })()

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="shift-review-driver-name"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 backdrop-blur-xs p-2.5 sm:p-6 animate-in fade-in duration-150"
    >
      <div className="bg-white w-full max-w-[880px] rounded-2xl border border-slate-200 shadow-2xl overflow-hidden flex flex-col max-h-[92vh]">
        {/* Header: Driver Name, Mobile, and Close Icon */}
        <div className="px-4 sm:px-8 pt-4 sm:pt-6 pb-2 flex items-start justify-between shrink-0">
          <div>
            <h2
              id="shift-review-driver-name"
              className="text-lg sm:text-xl font-bold text-slate-900 leading-tight tracking-tight uppercase"
            >
              {shift.driver_name}
            </h2>
            <p className="text-xs text-slate-500 font-mono mt-0.5">
              {shift.driver_mobile || `Driver #${shift.driver_id}`}
            </p>
          </div>
          <button
            onClick={onClose}
            aria-label="Close modal"
            className="p-1.5 text-slate-400 hover:text-slate-700 hover:bg-slate-100 rounded-lg transition-colors cursor-pointer"
          >
            <span className="material-symbols-outlined text-[20px]">close</span>
          </button>
        </div>

        {/* Modal Scrollable Body */}
        <div className="px-4 sm:px-8 pb-6 sm:pb-8 pt-2 overflow-y-auto flex flex-col gap-6">
          {loading && (
            <div className="py-16 flex flex-col items-center justify-center gap-2 text-slate-400">
              <span className="material-symbols-outlined text-[32px] animate-spin text-slate-500">
                progress_activity
              </span>
              <span className="text-sm">Loading shift telemetry...</span>
            </div>
          )}

          {error && (
            <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-sm flex items-center gap-2.5">
              <span className="material-symbols-outlined text-[18px] text-rose-500 shrink-0">error</span>
              <span>{error}</span>
            </div>
          )}

          {!loading && (
            <>
              {/* Hero Section: Status bullet, Duration, Subtitle */}
              <div className="flex flex-col">
                {/* Status Bullet */}
                <div className="flex items-center gap-2 text-sm font-semibold">
                  <span className={`w-2.5 h-2.5 rounded-full shrink-0 ${statusConfig.dotClass}`} />
                  <span className={statusConfig.textClass}>{statusConfig.label}</span>
                </div>

                {/* Duration */}
                <div className="text-3xl sm:text-4xl font-extrabold text-slate-900 tracking-tight leading-none mt-2 mb-1.5 font-sans">
                  {durationStr}
                </div>

                {/* Subtitle: Branch · Category */}
                <div className="text-xs sm:text-sm text-slate-600 font-medium break-words leading-relaxed uppercase tracking-wide">
                  <span>{branchName}</span>
                  <span className="mx-2 text-slate-400">·</span>
                  <span>{categoryName}</span>
                </div>

                {/* Timeline Track with Status Color */}
                <div className="mt-6 mb-2">
                  <div className="relative flex items-center">
                    {/* Left Start Dot */}
                    <div
                      className={`w-3 h-3 rounded-full shrink-0 z-10 ${statusConfig.dotClass}`}
                    />
                    {/* Connecting Timeline Line */}
                    <div className={`h-[2.5px] flex-1 ${statusConfig.lineClass}`} />
                    {/* Right End Dot */}
                    <div
                      className={`w-3 h-3 rounded-full shrink-0 z-10 ${statusConfig.dotClass} ${
                        statusConfig.key === 'OPEN' ? 'animate-pulse ring-4 ring-amber-400/20' : ''
                      }`}
                    />
                  </div>

                  {/* Punch In / Out Times & Dates */}
                  <div className="flex items-start justify-between mt-3 text-sm">
                    {/* Punch In Time & Date */}
                    <div className="flex flex-col items-start">
                      <span className="font-semibold text-slate-900 text-sm sm:text-base lowercase font-mono">
                        {formatIstTime(punchInIso)}
                      </span>
                      <span className="text-slate-500 text-xs sm:text-sm mt-0.5">
                        {formatIstDate(punchInIso)}
                      </span>
                    </div>

                    {/* Punch Out Time & Date */}
                    <div className="flex flex-col items-end">
                      <div className="flex items-center gap-1.5">
                        <span className="font-semibold text-slate-900 text-sm sm:text-base lowercase font-mono">
                          {punchOutIso ? formatIstTime(punchOutIso) : 'Active'}
                        </span>
                        {dayDiff > 0 && (
                          <span
                            title={`Punched out ${dayDiff} day${dayDiff > 1 ? 's' : ''} after punch in`}
                            className="inline-flex items-center gap-1 font-semibold text-amber-600 text-xs font-sans"
                          >
                            <span>•</span>
                            <span>+{dayDiff}d</span>
                          </span>
                        )}
                      </div>
                      <span className="text-slate-500 text-xs sm:text-sm mt-0.5">
                        {punchOutIso ? formatIstDate(punchOutIso) : 'Active Duty'}
                      </span>
                    </div>
                  </div>
                </div>
              </div>

              {/* GPS & DEVICE Section */}
              <div className="pt-2">
                <h3 className="text-xs sm:text-sm font-bold text-slate-800 uppercase tracking-wider mb-4">
                  GPS & DEVICE
                </h3>

                <div className="grid grid-cols-1 sm:grid-cols-2 relative gap-6 sm:gap-0">
                  {/* Punch In Column */}
                  <div className="flex flex-col gap-3 sm:pr-8">
                    <span className="text-sm font-semibold text-slate-800">
                      Punch in · {formatIstDateShort(punchInIso)}
                    </span>

                    <div className="flex flex-col gap-2.5 text-sm">
                      {/* Accuracy */}
                      <div className="flex items-center justify-between">
                        <span className="text-slate-600">Accuracy</span>
                        <span
                          className={`font-mono text-sm ${
                            detail?.in_flagged
                              ? 'text-rose-600 font-bold'
                              : 'text-slate-900 font-medium'
                          }`}
                        >
                          {detail?.in_accuracy_m !== null && detail?.in_accuracy_m !== undefined
                            ? `${detail.in_accuracy_m} m`
                            : 'N/A'}
                          {detail?.in_flagged && ' (Flagged >50m)'}
                        </span>
                      </div>

                      {/* Mock Location */}
                      <div className="flex items-center justify-between">
                        <span className="text-slate-600">Mock location</span>
                        <span
                          className={`text-sm ${
                            detail?.in_is_mocked
                              ? 'text-rose-600 font-bold'
                              : 'text-slate-900 font-medium'
                          }`}
                        >
                          {detail?.in_is_mocked ? 'Detected' : 'No'}
                        </span>
                      </div>

                      {/* Coords */}
                      <div className="flex items-center justify-between">
                        <span className="text-slate-600">Coords</span>
                        <span className="font-mono text-sm text-slate-900 font-medium">
                          {detail?.in_lat && detail?.in_lng
                            ? `${detail.in_lat.toFixed(4)}, ${detail.in_lng.toFixed(4)}`
                            : 'N/A'}
                        </span>
                      </div>
                    </div>
                  </div>

                  {/* Vertical Divider for sm+ */}
                  <div className="hidden sm:block absolute left-1/2 top-0 bottom-0 w-px bg-slate-200" />

                  {/* Punch Out Column */}
                  <div className="flex flex-col gap-3 sm:pl-8">
                    <span className="text-sm font-semibold text-slate-800">
                      Punch out · {punchOutIso ? formatIstDateShort(punchOutIso) : 'Active'}
                    </span>

                    <div className="flex flex-col gap-2.5 text-sm">
                      {/* Accuracy */}
                      <div className="flex items-center justify-between">
                        <span className="text-slate-600">Accuracy</span>
                        <span
                          className={`font-mono text-sm ${
                            detail?.out_flagged
                              ? 'text-rose-600 font-bold'
                              : 'text-slate-900 font-medium'
                          }`}
                        >
                          {punchOutIso
                            ? detail?.out_accuracy_m !== null && detail?.out_accuracy_m !== undefined
                              ? `${detail.out_accuracy_m} m`
                              : 'N/A'
                            : '—'}
                          {detail?.out_flagged && ' (Flagged >50m)'}
                        </span>
                      </div>

                      {/* Mock Location */}
                      <div className="flex items-center justify-between">
                        <span className="text-slate-600">Mock location</span>
                        <span
                          className={`text-sm ${
                            detail?.out_is_mocked
                              ? 'text-rose-600 font-bold'
                              : 'text-slate-900 font-medium'
                          }`}
                        >
                          {punchOutIso ? (detail?.out_is_mocked ? 'Detected' : 'No') : '—'}
                        </span>
                      </div>

                      {/* Coords */}
                      <div className="flex items-center justify-between">
                        <span className="text-slate-600">Coords</span>
                        <span className="font-mono text-sm text-slate-900 font-medium">
                          {punchOutIso && detail?.out_lat && detail?.out_lng
                            ? `${detail.out_lat.toFixed(4)}, ${detail.out_lng.toFixed(4)}`
                            : punchOutIso
                            ? 'N/A'
                            : '—'}
                        </span>
                      </div>
                    </div>
                  </div>
                </div>
              </div>

              {/* AUDIT TRAIL Section */}
              <div className="pt-2">
                <h3 className="text-xs sm:text-sm font-bold text-slate-800 uppercase tracking-wider mb-4">
                  AUDIT TRAIL
                </h3>

                {detail?.adjustments && detail.adjustments.length > 0 ? (
                  <div className="flex flex-col gap-3.5">
                    {detail.adjustments.map((adj) => (
                      <div key={adj.id} className="flex items-start gap-3">
                        <span
                          className={`w-2.5 h-2.5 rounded-full mt-1.5 shrink-0 ${statusConfig.dotClass}`}
                        />
                        <div className="flex flex-col">
                          <p className="text-sm font-semibold text-slate-900 leading-snug">
                            &ldquo;{adj.reason}&rdquo;
                          </p>
                          <p className="text-xs sm:text-sm text-slate-500 mt-1">
                            {adj.admin_name || `Admin #${adj.admin_id}`} ·{' '}
                            {formatIstFull(adj.created_at)}
                          </p>
                        </div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-sm text-slate-400 italic">
                    No manual corrections recorded for this shift record.
                  </p>
                )}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  )
}
