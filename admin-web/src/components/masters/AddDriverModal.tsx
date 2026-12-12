import { useState, useEffect } from 'react'
import { apiClient } from '../../api/client'
import { useToast } from '../common/Toast'

interface BranchItem {
  id: number
  name: string
}

interface CategoryItem {
  id: number
  name: string
  branch_id?: number | null
  working_hours_display?: string | null
  reporting_from?: string | null
  reporting_to?: string | null
}

export function parseCategoryWorkingHours(cat?: CategoryItem | null): string {
  if (!cat) return ''
  if (cat.working_hours_display) {
    const val = cat.working_hours_display.trim()
    const hm = val.match(/(\d+)\s*h(?:ours?)?(?:\s*(\d+)\s*m(?:in(?:ute)?s?)?)?/i)
    if (hm) {
      const h = parseFloat(hm[1])
      const m = hm[2] ? parseFloat(hm[2]) / 60 : 0
      return String(Math.round((h + m) * 10) / 10)
    }
    const colonMatch = val.match(/^(\d{1,2}):(\d{2})$/)
    if (colonMatch) {
      const h = parseFloat(colonMatch[1])
      const m = parseFloat(colonMatch[2]) / 60
      return String(Math.round((h + m) * 10) / 10)
    }
    const numM = val.match(/(\d+(?:\.\d+)?)/)
    if (numM) return numM[1]
  }

  // Fallback: If working_hours_display is missing/empty, calculate from reporting_from and reporting_to
  if (cat.reporting_from && cat.reporting_to && cat.reporting_from !== '—' && cat.reporting_to !== '—') {
    const [fromH, fromM] = cat.reporting_from.split(':').map(Number)
    const [toH, toM] = cat.reporting_to.split(':').map(Number)
    if (!isNaN(fromH) && !isNaN(fromM) && !isNaN(toH) && !isNaN(toM)) {
      let diffM = (toH * 60 + toM) - (fromH * 60 + fromM)
      if (diffM < 0) diffM += 24 * 60 // cross midnight
      const diffHours = diffM / 60
      return String(Math.round(diffHours * 10) / 10)
    }
  }

  return ''
}

interface AddDriverModalProps {
  branches: BranchItem[]
  onClose: () => void
  onSuccess: () => void
}

export function AddDriverModal({ branches, onClose, onSuccess }: AddDriverModalProps) {
  const { showToast } = useToast()
  const [categories, setCategories] = useState<CategoryItem[]>([])
  const [name, setName] = useState('')
  const [mobile, setMobile] = useState('')
  const [branchId, setBranchId] = useState<number | ''>(branches[0]?.id || '')
  const [defaultCategory, setDefaultCategory] = useState('')
  const [defaultDutyHours, setDefaultDutyHours] = useState('')
  const [isActive, setIsActive] = useState(true)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const [suggestedNames, setSuggestedNames] = useState<string[]>([])

  const matchedCategory = categories.find((c) => c.name === defaultCategory)

  useEffect(() => {
    async function loadCategories() {
      try {
        const url = branchId ? `/v1/categories?branch_id=${branchId}` : '/v1/categories'
        const res = await apiClient.get<CategoryItem[]>(url)
        if (Array.isArray(res.data)) {
          setCategories(res.data)
          if (res.data.length > 0) {
            const currentMatch = res.data.find((c) => c.name === defaultCategory)
            const targetCat = currentMatch || res.data[0]
            setDefaultCategory(targetCat.name)
            const hours = parseCategoryWorkingHours(targetCat)
            if (hours) setDefaultDutyHours(hours)
          } else {
            setDefaultCategory('')
            setDefaultDutyHours('')
          }
        }
      } catch {
        // use fallback if categories fail
      }
    }
    loadCategories()
  }, [branchId])

  // Automatically sync duty hours whenever defaultCategory or categories update
  useEffect(() => {
    if (!defaultCategory) {
      return
    }
    const matched = categories.find((c) => c.name === defaultCategory)
    if (matched) {
      const hours = parseCategoryWorkingHours(matched)
      if (hours) {
        setDefaultDutyHours(hours)
      }
    }
  }, [defaultCategory, categories])

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [onClose])

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setErrorMessage(null)

    const cleanName = name.trim()
    const cleanMobile = mobile.trim()

    if (!cleanName) {
      setErrorMessage('Driver name is required.')
      return
    }

    if (!/^[6-9]\d{9}$/.test(cleanMobile)) {
      setErrorMessage('Mobile number must be a valid 10-digit number starting with 6-9.')
      return
    }

    if (!branchId) {
      setErrorMessage('Please select an operating branch / depot.')
      return
    }

    setIsSubmitting(true)
    try {
      await apiClient.post('/v1/admin/drivers', {
        name: cleanName,
        mobile: cleanMobile,
        branch_id: Number(branchId),
        ride_category_id: matchedCategory?.id || null,
        default_category: defaultCategory || null,
        is_active: isActive,
      })

      showToast(`Driver "${cleanName}" registered successfully! Initial password: driver@autoriders`, 'success')
      onSuccess()
      onClose()
    } catch (err: unknown) {
      const error = err as { response?: { data?: { detail?: string | { message?: string; suggestions?: string[] } } } }
      const detail = error.response?.data?.detail
      let msg = 'Failed to register driver.'
      let sugs: string[] = []

      if (typeof detail === 'object' && detail !== null) {
        msg = detail.message || msg
        if (Array.isArray(detail.suggestions)) {
          sugs = detail.suggestions
        }
      } else if (typeof detail === 'string') {
        msg = detail
        const match = detail.match(/Suggested full names:\s*(.*)/i)
        if (match) {
          sugs = match[1]
            .split(/,\s*/)
            .map((s) => s.replace(/^['"]|['"]$/g, '').trim())
            .filter(Boolean)
        }
      }

      setErrorMessage(msg)
      setSuggestedNames(sugs)
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 backdrop-blur-xs p-2.5 sm:p-4 animate-in fade-in duration-150">
      <div className="bg-white w-full max-w-[880px] rounded-2xl border border-slate-200 shadow-2xl overflow-hidden flex flex-col max-h-[92vh]">
        {/* Header */}
        <div className="px-4 sm:px-6 py-3.5 sm:py-4 border-b border-slate-100 flex items-center justify-between bg-slate-50/70 shrink-0">
          <div>
            <h3 className="text-base font-bold text-slate-900 leading-tight">Add New Driver</h3>
            <p className="text-xs text-slate-500 mt-0.5">
              Register a new driver into the central fleet registry
            </p>
          </div>
          <button
            onClick={onClose}
            title="Close (Esc)"
            className="p-1 text-slate-400 hover:text-slate-600 rounded-md hover:bg-slate-100 cursor-pointer"
          >
            <span className="material-symbols-outlined text-[18px]">close</span>
          </button>
        </div>

        {/* Content Form */}
        <form onSubmit={handleSubmit} className="p-4 sm:p-6 overflow-y-auto flex flex-col gap-4 text-xs">
          {errorMessage && (
            <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 flex flex-col gap-2.5 shadow-2xs">
              <div className="flex items-start gap-2">
                <span className="material-symbols-outlined text-[18px] text-rose-600 shrink-0 mt-0.5">error</span>
                <span className="leading-relaxed font-medium">{errorMessage}</span>
              </div>
              {suggestedNames.length > 0 && (
                <div className="mt-1 pt-2.5 border-t border-rose-200/80">
                  <div className="font-semibold text-rose-900 text-[11px] mb-1.5 flex items-center gap-1.5">
                    <span className="material-symbols-outlined text-[15px] text-amber-600">lightbulb</span>
                    <span>Click a suggested full name to use:</span>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {suggestedNames.map((sug) => (
                      <button
                        key={sug}
                        type="button"
                        onClick={() => {
                          setName(sug)
                          setErrorMessage(null)
                          setSuggestedNames([])
                        }}
                        className="px-2.5 py-1 text-[11px] font-semibold bg-white hover:bg-rose-100 text-rose-800 border border-rose-300 rounded-lg cursor-pointer transition-all hover:scale-[1.02] active:scale-[0.98] shadow-2xs"
                      >
                        {sug}
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Full Name */}
          <div className="flex flex-col gap-1.5">
            <label className="text-[11px] font-semibold text-slate-700 uppercase tracking-wider">
              Full Driver Name <span className="text-rose-500">*</span>
            </label>
            <input
              type="text"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. Ramesh Kumar"
              className="px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-lg focus:outline-none focus:ring-1 focus:ring-slate-900 focus:bg-white"
            />
          </div>

          {/* Mobile Number */}
          <div className="flex flex-col gap-1.5">
            <label className="text-[11px] font-semibold text-slate-700 uppercase tracking-wider">
              Mobile Number (Login ID) <span className="text-rose-500">*</span>
            </label>
            <div className="relative">
              <span className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400 font-mono text-xs pointer-events-none">
                +91
              </span>
              <input
                type="tel"
                required
                maxLength={10}
                value={mobile}
                onChange={(e) => setMobile(e.target.value.replace(/\D/g, ''))}
                placeholder="10-digit mobile number"
                className="w-full pl-11 pr-3 py-2 text-xs font-mono bg-slate-50 border border-slate-200 rounded-lg focus:outline-none focus:ring-1 focus:ring-slate-900 focus:bg-white"
              />
            </div>
            <p className="text-[10px] text-slate-500">Drivers log into the mobile app using this 10-digit mobile number.</p>
          </div>

          {/* Branch & Default Category */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div className="flex flex-col gap-1.5">
              <label className="text-[11px] font-semibold text-slate-700 uppercase tracking-wider">
                Branch / Depot <span className="text-rose-500">*</span>
              </label>
              <select
                value={branchId}
                onChange={(e) => setBranchId(Number(e.target.value))}
                className="px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-lg focus:outline-none focus:ring-1 focus:ring-slate-900 focus:bg-white cursor-pointer"
              >
                {branches.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.name}
                  </option>
                ))}
              </select>
            </div>

            <div className="flex flex-col gap-1.5">
              <label className="text-[11px] font-semibold text-slate-700 uppercase tracking-wider">
                Default Ride Category
              </label>
              <select
                value={defaultCategory}
                onChange={(e) => {
                  const val = e.target.value
                  setDefaultCategory(val)
                  const match = categories.find((c) => c.name === val)
                  if (match) {
                    if (match.branch_id && match.branch_id !== branchId) {
                      setBranchId(match.branch_id)
                    }
                    const hours = parseCategoryWorkingHours(match)
                    setDefaultDutyHours(hours)
                  } else {
                    setDefaultDutyHours('')
                  }
                }}
                className="px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-lg focus:outline-none focus:ring-1 focus:ring-slate-900 focus:bg-white cursor-pointer"
              >
                <option value="">Standard Duty (Default)</option>
                {categories.map((c) => (
                  <option key={c.id} value={c.name}>
                    {c.name}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {/* Timings & Duty Hours: Locked to Category (One Truth) */}
          <div className="flex flex-col gap-2 p-3 bg-slate-50/80 border border-slate-200/90 rounded-xl">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-semibold text-slate-700 uppercase tracking-wider flex items-center gap-1">
                <span className="material-symbols-outlined text-[14px] text-slate-500">lock</span>
                Category Timings & Working Hours
              </span>
              <span className="text-[10px] font-medium text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded-full border border-emerald-200/60">
                🔒 Locked to Category
              </span>
            </div>

            <div className="grid grid-cols-3 gap-2 text-xs">
              <div className="bg-white p-2 rounded-lg border border-slate-200 flex flex-col">
                <span className="text-[10px] text-slate-400 font-semibold uppercase">Reporting From</span>
                <span className="font-mono font-bold text-slate-800 mt-0.5">
                  {matchedCategory?.reporting_from || '—'}
                </span>
              </div>
              <div className="bg-white p-2 rounded-lg border border-slate-200 flex flex-col">
                <span className="text-[10px] text-slate-400 font-semibold uppercase">Reporting To</span>
                <span className="font-mono font-bold text-slate-800 mt-0.5">
                  {matchedCategory?.reporting_to || '—'}
                </span>
              </div>
              <div className="bg-white p-2 rounded-lg border border-slate-200 flex flex-col">
                <span className="text-[10px] text-slate-400 font-semibold uppercase">Working Hours</span>
                <span className="font-bold text-slate-800 mt-0.5">
                  {matchedCategory?.working_hours_display || (defaultDutyHours ? `${defaultDutyHours} hrs` : '—')}
                </span>
              </div>
            </div>

            <p className="text-[10px] text-slate-500 leading-normal">
              Single Source of Truth: Shift timings and working hours are inherited exclusively from the Ride Category and cannot be modified independently.
            </p>
          </div>

          {/* Default Access & Status */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 items-stretch">
            <div className="flex flex-col justify-between p-3 bg-slate-50 border border-slate-200 rounded-xl">
              <div>
                <div className="flex items-center justify-between mb-1.5">
                  <span className="text-[11px] font-semibold text-slate-700 uppercase tracking-wider">
                    Default Password
                  </span>
                  <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-slate-200/80 text-slate-700">
                    Standard Reset
                  </span>
                </div>
                <p className="font-mono text-xs font-bold text-slate-900">
                  driver@autoriders
                </p>
              </div>
              <p className="text-[10px] text-slate-500 mt-2 leading-relaxed">
                Assigned automatically upon creation. Driver must change password on first login. Can be reset anytime via Reset Password.
              </p>
            </div>

            <div className="flex flex-col justify-between p-3 bg-slate-50 border border-slate-200 rounded-xl">
              <div>
                <label className="text-[11px] font-semibold text-slate-700 uppercase tracking-wider block mb-1.5">
                  Account Status
                </label>
                <div className="flex items-center gap-4 pt-1">
                  <label className="flex items-center gap-1.5 text-xs font-semibold text-slate-700 cursor-pointer">
                    <input
                      type="radio"
                      name="driver_status"
                      checked={isActive}
                      onChange={() => setIsActive(true)}
                      className="accent-slate-900"
                    />
                    Active
                  </label>
                  <label className="flex items-center gap-1.5 text-xs font-semibold text-slate-700 cursor-pointer">
                    <input
                      type="radio"
                      name="driver_status"
                      checked={!isActive}
                      onChange={() => setIsActive(false)}
                      className="accent-slate-900"
                    />
                    Inactive
                  </label>
                </div>
              </div>
              <p className="text-[10px] text-slate-500 mt-2 leading-relaxed">
                Active drivers can log in and record attendance shifts.
              </p>
            </div>
          </div>

          {/* Footer inside form */}
          <div className="pt-4 border-t border-slate-100 flex items-center justify-end gap-2.5 mt-2">
            <button
              type="button"
              onClick={onClose}
              disabled={isSubmitting}
              className="px-4 py-2 text-xs font-semibold text-slate-700 bg-white hover:bg-slate-100 rounded-lg border border-slate-200 shadow-xs cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={isSubmitting}
              className="px-4 py-2 text-xs font-semibold text-white bg-slate-900 hover:bg-slate-800 disabled:opacity-60 rounded-lg shadow-xs flex items-center gap-1.5 cursor-pointer"
            >
              {isSubmitting && (
                <span className="material-symbols-outlined text-[16px] animate-spin">
                  progress_activity
                </span>
              )}
              <span>{isSubmitting ? 'Registering...' : 'Register Driver'}</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
