import { useState, type FormEvent } from 'react'
import type { ShiftRecord } from '../../types/operations'
import { formatIstFull } from '../../utils/dateUtils'
import { apiClient } from '../../api/client'
import { useToast } from '../common/Toast'
import { getShiftStatusConfig } from '../../utils/shiftStatus'

interface ShiftCorrectionModalProps {
  shift: ShiftRecord
  onClose: () => void
  onSuccess: () => void
}

export function ShiftCorrectionModal({
  shift,
  onClose,
  onSuccess,
}: ShiftCorrectionModalProps) {
  const { showToast } = useToast()

  // Convert UTC ISO string to datetime-local input value YYYY-MM-DDTHH:MM in IST
  const toIstLocalInput = (iso?: string | null) => {
    if (!iso) return ''
    try {
      const d = new Date(iso)
      if (isNaN(d.getTime())) return ''
      // Offset by IST (+5:30)
      const istTime = new Date(d.getTime() + 5.5 * 3600 * 1000)
      return istTime.toISOString().slice(0, 16)
    } catch {
      return ''
    }
  }

  const [inTime, setInTime] = useState(() => toIstLocalInput(shift.punch_in_at))
  const [outTime, setOutTime] = useState(() => toIstLocalInput(shift.punch_out_at))
  const [reason, setReason] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [errorMsg, setErrorMsg] = useState('')

  const handleSave = async (e: FormEvent) => {
    e.preventDefault()
    if (!reason.trim() || reason.trim().length < 5) {
      setErrorMsg('Mandatory reason must be at least 5 characters for compliance audit log.')
      return
    }

    setSubmitting(true)
    setErrorMsg('')

    try {
      const payload: {
        punch_in_at?: string
        punch_out_at?: string | null
        reason: string
        version?: number
      } = {
        reason: reason.trim(),
        version: shift.version,
      }

      if (inTime) {
        // Convert datetime-local value (treated as IST) to UTC ISO
        const [dPart, tPart] = inTime.split('T')
        const istIso = `${dPart}T${tPart}:00+05:30`
        payload.punch_in_at = new Date(istIso).toISOString()
      }
      if (outTime) {
        const [dPart, tPart] = outTime.split('T')
        const istIso = `${dPart}T${tPart}:00+05:30`
        payload.punch_out_at = new Date(istIso).toISOString()
      }

      await apiClient.patch(`/v1/admin/shifts/${shift.id}`, payload)
      showToast('Shift correction saved successfully with audit log', 'success')
      onSuccess()
      onClose()
    } catch (err: unknown) {
      const error = err as { response?: { status?: number; data?: { detail?: string } } }
      if (error.response?.status === 409) {
        setErrorMsg('Conflict: Shift was modified concurrently or times overlap with another shift. Please refresh.')
      } else {
        const msg = error.response?.data?.detail || 'Failed to update shift. Please verify times.'
        setErrorMsg(typeof msg === 'string' ? msg : JSON.stringify(msg))
      }
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 backdrop-blur-xs p-2.5 sm:p-4 animate-in fade-in duration-150">
      <div className="bg-white w-full max-w-[880px] max-h-[92vh] rounded-2xl border border-slate-200 shadow-2xl overflow-hidden flex flex-col">
        {/* Header */}
        <div className="px-4 sm:px-6 py-3.5 sm:py-4 border-b border-slate-100 flex items-center justify-between bg-slate-50/70 shrink-0">
          <div>
            <h3 className="text-base font-bold text-slate-900 leading-tight">
              {shift.driver_name}
            </h3>
            <p className="text-xs text-slate-500 font-mono mt-0.5">
              {shift.driver_mobile || `Driver #${shift.driver_id}`}
            </p>
          </div>
          <button
            onClick={onClose}
            aria-label="Close modal"
            className="p-1 text-slate-400 hover:text-slate-600 rounded-md hover:bg-slate-100 cursor-pointer"
          >
            <span className="material-symbols-outlined text-[18px]">close</span>
          </button>
        </div>

        {/* Form Body */}
        <form onSubmit={handleSave} className="p-4 sm:p-6 flex flex-col gap-4 overflow-y-auto">
          {errorMsg && (
            <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-700 flex items-start gap-2">
              <span className="material-symbols-outlined text-[16px] text-rose-500 shrink-0 mt-0.5">error</span>
              <span>{errorMsg}</span>
            </div>
          )}

          <div className="p-3 rounded-lg bg-slate-50 border border-slate-200/80 text-xs text-slate-600 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            <span className="font-medium text-slate-700">
              Branch: <strong>{shift.branch_name}</strong>
            </span>
            <div className="flex items-center gap-2">
              <span className="text-[11px] text-slate-500">Current Status:</span>
              {(() => {
                const config = getShiftStatusConfig(shift.status)
                return (
                  <span className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold border ${config.badgeClass}`}>
                    <span className={`w-1.5 h-1.5 rounded-full ${config.dotClass}`} />
                    {config.label}
                  </span>
                )
              })()}
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">
                Punch In Time (IST)
              </label>
              <input
                type="datetime-local"
                value={inTime}
                onChange={(e) => setInTime(e.target.value)}
                className="w-full px-3 py-2 text-xs bg-white border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-slate-900/10 focus:border-slate-800"
              />
              <span className="text-[10px] text-slate-400 mt-1 block">
                Original: {formatIstFull(shift.punch_in_at)}
              </span>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">
                Punch Out Time (IST)
              </label>
              <input
                type="datetime-local"
                value={outTime}
                onChange={(e) => setOutTime(e.target.value)}
                className="w-full px-3 py-2 text-xs bg-white border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-slate-900/10 focus:border-slate-800"
              />
              <span className="text-[10px] text-slate-400 mt-1 block">
                Original: {shift.punch_out_at ? formatIstFull(shift.punch_out_at) : 'None (Active Duty)'}
              </span>
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">
              Audit Reason <span className="text-rose-600">*</span>
            </label>
            <textarea
              rows={3}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Provide justification for manual override (e.g. Device connectivity issue verified by supervisor)..."
              className="w-full p-3 text-xs bg-white border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-slate-900/10 focus:border-slate-800 resize-none text-slate-800 placeholder:text-slate-400"
            />
            <span className="text-[10px] text-slate-400">Min. 5 characters. Written to compliance audit trail.</span>
          </div>

          {/* Footer Actions */}
          <div className="pt-3 border-t border-slate-100 flex items-center justify-end gap-2.5">
            <button
              type="button"
              onClick={onClose}
              disabled={submitting}
              className="px-3.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 rounded-lg border border-slate-200 transition-colors cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="px-4 py-1.5 text-xs font-semibold text-white bg-slate-900 hover:bg-slate-800 disabled:opacity-50 rounded-lg transition-colors flex items-center gap-1.5 shadow-xs cursor-pointer"
            >
              {submitting ? (
                <>
                  <span className="material-symbols-outlined text-[16px] animate-spin">progress_activity</span>
                  <span>Saving...</span>
                </>
              ) : (
                <>
                  <span className="material-symbols-outlined text-[16px]">check_circle</span>
                  <span>Save Correction</span>
                </>
              )}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
