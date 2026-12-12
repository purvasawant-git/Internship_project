import { useState, useEffect, type FormEvent } from 'react'
import type { AttendanceDriverItem } from '../../types/attendance'
import { apiClient } from '../../api/client'
import { useToast } from '../common/Toast'

interface AddManualShiftModalProps {
  driver: AttendanceDriverItem
  dateStr: string
  onClose: () => void
  onSuccess: () => void
}

export function AddManualShiftModal({
  driver,
  dateStr,
  onClose,
  onSuccess,
}: AddManualShiftModalProps) {
  const { showToast } = useToast()

  // Calculate default timing based on driver's duty_hours (default 8 hours)
  const dutyHours = driver.duty_hours && driver.duty_hours > 0 ? driver.duty_hours : 8
  const pad = (n: number) => String(n).padStart(2, '0')

  const totalEndMinutes = Math.round((9 + dutyHours) * 60)
  const endHour = Math.floor(totalEndMinutes / 60)
  const endMinute = totalEndMinutes % 60

  const defaultPunchIn = `${dateStr}T09:00`
  const defaultPunchOut = `${dateStr}T${pad(endHour)}:${pad(endMinute)}`

  const [punchIn, setPunchIn] = useState(defaultPunchIn)
  const [punchOut, setPunchOut] = useState(defaultPunchOut)
  const [category, setCategory] = useState(driver.category || 'Corporate')
  const [categoryList, setCategoryList] = useState<string[]>([])

  useEffect(() => {
    async function load() {
      try {
        const res = await apiClient.get<Array<{ name: string }>>('/v1/categories')
        if (Array.isArray(res.data)) {
          setCategoryList(res.data.map((item) => item.name))
        }
      } catch {
        // Fallback
      }
    }
    load()
  }, [])
  const [reason, setReason] = useState('Manual shift added by admin - duty verified')
  const [markPresent, setMarkPresent] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [errorMsg, setErrorMsg] = useState('')

  // Calculate duration preview
  const getDurationPreview = () => {
    try {
      if (!punchIn || !punchOut) return '-'
      const d1 = new Date(`${punchIn}:00+05:30`).getTime()
      const d2 = new Date(`${punchOut}:00+05:30`).getTime()
      const diffMins = Math.round((d2 - d1) / (60 * 1000))
      if (diffMins <= 0) return 'Invalid: End before Start'
      const h = Math.floor(diffMins / 60)
      const m = diffMins % 60
      return `${h}h ${m}m`
    } catch {
      return '-'
    }
  }

  // Format date display (e.g. "26-Oct-2026")
  const formattedDate = (() => {
    try {
      const [y, m, d] = dateStr.split('-').map(Number)
      const dt = new Date(y, m - 1, d)
      return dt.toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' })
    } catch {
      return dateStr
    }
  })()

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    if (!reason.trim() || reason.trim().length < 5) {
      setErrorMsg('Mandatory reason must be at least 5 characters for compliance audit log.')
      return
    }

    if (!punchIn) {
      setErrorMsg('Please select a Punch In time.')
      return
    }

    setSubmitting(true)
    setErrorMsg('')

    try {
      const istIsoIn = `${punchIn}:00+05:30`
      const utcIn = new Date(istIsoIn).toISOString()

      let utcOut: string | null = null
      if (punchOut) {
        const istIsoOut = `${punchOut}:00+05:30`
        utcOut = new Date(istIsoOut).toISOString()
      }

      await apiClient.post('/v1/admin/shifts', {
        driver_id: driver.id,
        business_date: dateStr,
        punch_in_at: utcIn,
        punch_out_at: utcOut,
        category: category.trim() || undefined,
        reason: reason.trim(),
        mark_present: markPresent,
      })

      showToast(`Manual shift successfully created and driver marked Present for ${formattedDate}`, 'success')
      onSuccess()
      onClose()
    } catch (err: unknown) {
      const error = err as { response?: { status?: number; data?: { detail?: string } } }
      const msg = error.response?.data?.detail || 'Failed to create manual shift. Please check input times.'
      setErrorMsg(typeof msg === 'string' ? msg : JSON.stringify(msg))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 backdrop-blur-xs p-2.5 sm:p-4 animate-in fade-in duration-150">
      <div className="bg-white w-full max-w-[800px] max-h-[92vh] rounded-2xl border border-slate-200 shadow-2xl overflow-hidden flex flex-col">
        {/* Header - Matching ShiftCorrectionModal design */}
        <div className="px-4 sm:px-6 py-3.5 sm:py-4 border-b border-slate-100 flex items-center justify-between bg-slate-50/70 shrink-0">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded-lg bg-rose-50 border border-rose-200/70 text-rose-700 flex items-center justify-center shrink-0">
              <span className="material-symbols-outlined text-[18px]">edit_calendar</span>
            </div>
            <div>
              <h3 className="text-base font-bold text-slate-900 leading-tight">
                {driver.name}
              </h3>
              <p className="text-xs text-slate-500 font-mono mt-0.5">
                {driver.mobile || `Driver #${driver.id}`} · {driver.branch_name}
              </p>
            </div>
          </div>

          <button
            onClick={onClose}
            aria-label="Close modal"
            className="p-1 text-slate-400 hover:text-slate-600 rounded-md hover:bg-slate-100 cursor-pointer"
          >
            <span className="material-symbols-outlined text-[18px]">close</span>
          </button>
        </div>

        {/* Form Body - Matching ShiftCorrectionModal */}
        <form onSubmit={handleSubmit} className="p-4 sm:p-6 flex flex-col gap-4 overflow-y-auto">
          {errorMsg && (
            <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-700 flex items-start gap-2">
              <span className="material-symbols-outlined text-[16px] text-rose-500 shrink-0 mt-0.5">error</span>
              <span>{errorMsg}</span>
            </div>
          )}

          {/* Subheader banner */}
          <div className="p-3 rounded-lg bg-slate-50 border border-slate-200/80 text-xs text-slate-600 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            <span className="font-medium text-slate-700">
              Shift Date: <strong>{formattedDate}</strong> ({dutyHours}h Standard Duty)
            </span>
            <div className="flex items-center gap-2">
              <span className="text-[11px] text-slate-500">Status & GPS:</span>
              <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold border bg-emerald-50 border-emerald-200 text-emerald-700">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />
                ADJUSTED · GPS: None
              </span>
            </div>
          </div>

          {/* Punch In and Punch Out inputs with default 9am to (9 + duty_hours) */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">
                Punch In Time (IST) <span className="text-rose-600">*</span>
              </label>
              <input
                type="datetime-local"
                value={punchIn}
                onChange={(e) => setPunchIn(e.target.value)}
                required
                className="w-full px-3 py-2 text-xs bg-white border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-slate-900/10 focus:border-slate-800"
              />
              <span className="text-[10px] text-slate-400 mt-1 block">Default: 09:00 AM</span>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">
                Punch Out Time (IST)
              </label>
              <input
                type="datetime-local"
                value={punchOut}
                onChange={(e) => setPunchOut(e.target.value)}
                className="w-full px-3 py-2 text-xs bg-white border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-slate-900/10 focus:border-slate-800"
              />
              <span className="text-[10px] text-slate-400 mt-1 block">
                Default: 09:00 AM + {dutyHours}h duty
              </span>
            </div>
          </div>

          {/* Duration preview */}
          <div className="flex items-center justify-between px-3 py-2 bg-slate-50 border border-slate-200 rounded-lg text-xs text-slate-700">
            <span>Calculated Shift Duration:</span>
            <span className="font-bold tabular-nums text-slate-900">
              {getDurationPreview()}
            </span>
          </div>

          {/* Ride Category */}
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">
              Ride Category
            </label>
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="w-full px-3 py-2 text-xs bg-white border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-slate-900/10 focus:border-slate-800"
            >
              {category && !categoryList.includes(category) && (
                <option value={category}>{category}</option>
              )}
              <option value="Corporate">Corporate</option>
              {categoryList.filter(c => c !== 'Corporate').map((catName) => (
                <option key={catName} value={catName}>{catName}</option>
              ))}
            </select>
          </div>

          {/* Mandatory Reason */}
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">
              Audit Reason <span className="text-rose-600">*</span>
            </label>
            <textarea
              rows={2}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Provide mandatory justification for manual shift creation (min 5 chars)..."
              required
              className="w-full p-3 text-xs bg-white border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-slate-900/10 focus:border-slate-800 resize-none text-slate-800 placeholder:text-slate-400"
            />
            <span className="text-[10px] text-slate-400">Min. 5 characters. Written to compliance audit trail.</span>
          </div>

          {/* Auto Mark Present Checkbox */}
          <label className="flex items-center gap-2 cursor-pointer select-none text-slate-700 text-xs">
            <input
              type="checkbox"
              checked={markPresent}
              onChange={(e) => setMarkPresent(e.target.checked)}
              className="w-4 h-4 rounded text-slate-900 focus:ring-slate-900 border-slate-300"
            />
            <span>
              Automatically mark driver as <strong className="text-emerald-700 font-semibold">Present</strong> on {formattedDate}
            </span>
          </label>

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
                  <span>Saving Shift...</span>
                </>
              ) : (
                <>
                  <span className="material-symbols-outlined text-[16px]">check_circle</span>
                  <span>Save Shift</span>
                </>
              )}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
