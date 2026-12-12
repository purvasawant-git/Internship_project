import React, { useState } from 'react'
import type {
  ConstraintInspectionFailure,
  ConstraintWaiverItemPayload,
} from '../../types/attendance'

interface AttendanceWaiverModalProps {
  driverId: number
  driverName: string
  dateStr: string
  hardFailures: ConstraintInspectionFailure[]
  totalWorkedMins: number
  dutyMins: number
  onClose: () => void
  onSubmit: (waivers: Record<string, ConstraintWaiverItemPayload>) => Promise<void>
}

export const AttendanceWaiverModal: React.FC<AttendanceWaiverModalProps> = ({
  driverId,
  driverName,
  dateStr,
  hardFailures,
  totalWorkedMins,
  dutyMins,
  onClose,
  onSubmit,
}) => {
  const [reasons, setReasons] = useState<Record<string, string>>({})
  const [allowanceModes, setAllowanceModes] = useState<
    Record<string, 'full' | 'prorated' | 'none'>
  >(() => {
    const initial: Record<string, 'full' | 'prorated' | 'none'> = {}
    hardFailures.forEach((hf) => {
      initial[hf.code] = 'full'
    })
    return initial
  })
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [submitError, setSubmitError] = useState<string | null>(null)

  const handleReasonChange = (code: string, value: string) => {
    setReasons((prev) => ({
      ...prev,
      [code]: value,
    }))
  }

  const handleAllowanceModeChange = (
    code: string,
    mode: 'full' | 'prorated' | 'none'
  ) => {
    setAllowanceModes((prev) => ({
      ...prev,
      [code]: mode,
    }))
  }

  // Every failed constraint must have a valid reason >= 15 characters
  const allReasonsValid = hardFailures.every((hf) => {
    const val = (reasons[hf.code] || '').trim()
    return val.length >= 15
  })

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!allReasonsValid || isSubmitting) return

    setSubmitError(null)
    setIsSubmitting(true)

    const waiversPayload: Record<string, ConstraintWaiverItemPayload> = {}
    hardFailures.forEach((hf) => {
      waiversPayload[hf.code] = {
        reason: (reasons[hf.code] || '').trim(),
        allowance_mode: allowanceModes[hf.code] || 'full',
      }
    })

    try {
      await onSubmit(waiversPayload)
    } catch (err: any) {
      const msg =
        err?.response?.data?.detail ||
        err?.message ||
        'Failed to submit waiver. Please verify authorization.'
      setSubmitError(typeof msg === 'string' ? msg : JSON.stringify(msg))
      setIsSubmitting(false)
    }
  }

  const workedHoursStr = `${Math.floor(totalWorkedMins / 60)}h ${totalWorkedMins % 60}m`
  const dutyHoursStr = `${Math.floor(dutyMins / 60)}h ${dutyMins % 60}m`

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs overflow-y-auto">
      <div className="relative w-full max-w-2xl bg-white rounded-2xl shadow-2xl border border-slate-200 overflow-hidden my-8">
        {/* Header */}
        <div className="px-6 py-4 bg-slate-50 border-b border-slate-200 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-amber-100 border border-amber-200 flex items-center justify-center text-amber-700">
              <span className="material-symbols-outlined text-[24px]">verified_user</span>
            </div>
            <div>
              <h3 className="text-base font-bold text-slate-800">
                Supervisor Override & Constraint Waiver
              </h3>
              <p className="text-xs text-slate-500">
                Driver: <span className="font-semibold text-slate-700">{driverName}</span> (ID #{driverId}) &bull; Date: <span className="font-semibold text-slate-700">{dateStr}</span>
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="text-slate-400 hover:text-slate-600 p-1.5 rounded-lg hover:bg-slate-200/60 transition-colors"
          >
            <span className="material-symbols-outlined text-[20px]">close</span>
          </button>
        </div>

        {/* Informational banner */}
        <div className="px-6 pt-4">
          <div className="p-3 bg-amber-50/80 border border-amber-200 rounded-xl text-xs text-amber-900 flex items-start gap-2.5">
            <span className="material-symbols-outlined text-[18px] text-amber-600 shrink-0 mt-0.5">
              warning
            </span>
            <div>
              <span className="font-semibold">Core Attendance Rule Violation:</span> This shift violates{' '}
              {hardFailures.length} hard constraint(s). Marking <strong>Present</strong> requires an explicit, individual waiver with a mandatory audit reason (&ge; 15 characters) for each failure.
              {dutyMins > 0 && (
                <div className="mt-1 text-[11px] text-amber-800 font-mono">
                  Recorded Work: {workedHoursStr} / Quota: {dutyHoursStr}
                </div>
              )}
            </div>
          </div>
        </div>

        {submitError && (
          <div className="mx-6 mt-3 p-3 bg-rose-50 border border-rose-200 rounded-xl text-xs text-rose-800 flex items-start gap-2">
            <span className="material-symbols-outlined text-[18px] text-rose-600 shrink-0">
              error
            </span>
            <span>{submitError}</span>
          </div>
        )}

        {/* Form Body */}
        <form onSubmit={handleSubmit} className="px-6 py-4 space-y-4 max-h-[60vh] overflow-y-auto">
          {hardFailures.map((hf) => {
            const currentReason = reasons[hf.code] || ''
            const charCount = currentReason.trim().length
            const isValid = charCount >= 15
            const currentMode = allowanceModes[hf.code] || 'full'

            return (
              <div
                key={hf.code}
                className="p-4 rounded-xl border border-slate-200 bg-slate-50/50 space-y-3"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="px-2 py-0.5 rounded-md bg-rose-100 border border-rose-200 text-rose-800 text-[11px] font-bold">
                      Constraint #{hf.constraint_no}
                    </span>
                    <span className="font-semibold text-xs text-slate-800">
                      {hf.title} ({hf.code})
                    </span>
                  </div>
                </div>

                <div className="text-xs text-slate-600 bg-white p-2.5 rounded-lg border border-slate-200 font-mono">
                  {hf.message}
                </div>

                {/* Allowance Policy Option C Toggle */}
                <div>
                  <label className="block text-[11px] font-semibold text-slate-700 mb-1.5">
                    Allowance Policy on Waiver:
                  </label>
                  <div className="grid grid-cols-3 gap-2">
                    <button
                      type="button"
                      onClick={() => handleAllowanceModeChange(hf.code, 'full')}
                      className={`px-2.5 py-1.5 rounded-lg text-xs font-semibold border flex items-center justify-center gap-1.5 transition-all ${
                        currentMode === 'full'
                          ? 'bg-emerald-50 border-emerald-500 text-emerald-800 shadow-xs'
                          : 'bg-white border-slate-200 text-slate-600 hover:bg-slate-100'
                      }`}
                    >
                      <span className="material-symbols-outlined text-[14px]">
                        {currentMode === 'full' ? 'check_circle' : 'radio_button_unchecked'}
                      </span>
                      Full (Default)
                    </button>
                    <button
                      type="button"
                      onClick={() => handleAllowanceModeChange(hf.code, 'prorated')}
                      className={`px-2.5 py-1.5 rounded-lg text-xs font-semibold border flex items-center justify-center gap-1.5 transition-all ${
                        currentMode === 'prorated'
                          ? 'bg-blue-50 border-blue-500 text-blue-800 shadow-xs'
                          : 'bg-white border-slate-200 text-slate-600 hover:bg-slate-100'
                      }`}
                    >
                      <span className="material-symbols-outlined text-[14px]">
                        {currentMode === 'prorated' ? 'check_circle' : 'radio_button_unchecked'}
                      </span>
                      Pro-rated
                    </button>
                    <button
                      type="button"
                      onClick={() => handleAllowanceModeChange(hf.code, 'none')}
                      className={`px-2.5 py-1.5 rounded-lg text-xs font-semibold border flex items-center justify-center gap-1.5 transition-all ${
                        currentMode === 'none'
                          ? 'bg-amber-50 border-amber-500 text-amber-800 shadow-xs'
                          : 'bg-white border-slate-200 text-slate-600 hover:bg-slate-100'
                      }`}
                    >
                      <span className="material-symbols-outlined text-[14px]">
                        {currentMode === 'none' ? 'check_circle' : 'radio_button_unchecked'}
                      </span>
                      No Allowance (₹0)
                    </button>
                  </div>
                </div>

                {/* Reason Textarea */}
                <div>
                  <div className="flex items-center justify-between mb-1">
                    <label className="text-[11px] font-semibold text-slate-700">
                      Audit Reason for Waiver <span className="text-rose-500">*</span>
                    </label>
                    <span
                      className={`text-[11px] font-semibold px-1.5 py-0.2 rounded ${
                        isValid
                          ? 'text-emerald-700 bg-emerald-50'
                          : 'text-rose-700 bg-rose-50'
                      }`}
                    >
                      {charCount}/15 chars min
                    </span>
                  </div>
                  <textarea
                    rows={2}
                    value={currentReason}
                    onChange={(e) => handleReasonChange(hf.code, e.target.value)}
                    placeholder="Provide specific operational reason for waiving this constraint (e.g. client requested early dispatch, vehicle maintenance verified)..."
                    className={`w-full text-xs p-2.5 rounded-lg border bg-white focus:outline-hidden transition-all ${
                      isValid
                        ? 'border-emerald-300 focus:border-emerald-500 focus:ring-1 focus:ring-emerald-500'
                        : 'border-slate-300 focus:border-rose-400 focus:ring-1 focus:ring-rose-400'
                    }`}
                  />
                  {!isValid && charCount > 0 && (
                    <p className="text-[10px] text-rose-500 mt-0.5">
                      Reason too short ({15 - charCount} more characters required). Empty or trivial text will be rejected by backend.
                    </p>
                  )}
                </div>
              </div>
            )
          })}

          {/* Footer Controls */}
          <div className="pt-2 flex items-center justify-end gap-3 border-t border-slate-100">
            <button
              type="button"
              onClick={onClose}
              disabled={isSubmitting}
              className="px-4 py-2 text-xs font-semibold text-slate-600 hover:text-slate-800 hover:bg-slate-100 rounded-lg transition-colors cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={!allReasonsValid || isSubmitting}
              className={`px-5 py-2 text-xs font-bold rounded-lg transition-all flex items-center gap-1.5 shadow-xs cursor-pointer ${
                allReasonsValid && !isSubmitting
                  ? 'bg-emerald-600 hover:bg-emerald-700 text-white'
                  : 'bg-slate-200 text-slate-400 cursor-not-allowed'
              }`}
            >
              {isSubmitting ? (
                <>
                  <span className="material-symbols-outlined text-[16px] animate-spin">
                    progress_activity
                  </span>
                  Applying Waiver...
                </>
              ) : (
                <>
                  <span className="material-symbols-outlined text-[16px]">done_all</span>
                  Authorize & Waive Constraints
                </>
              )}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
