import { useState, useEffect } from 'react'
import { apiClient } from '../../api/client'
import { formatIstDate } from '../../utils/dateUtils'
import { useAuth } from '../../auth/AuthContext'
import { can } from '../../auth/rbac'
import { parseCategoryWorkingHours } from './AddDriverModal'
import { DatePicker } from '../common/UnifiedCalendars'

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

interface RecentShift {
  id: number
  business_date: string
  shift_no: number
  status: string
  category?: string | null
  punch_in_at: string
  punch_out_at?: string | null
  in_flagged: boolean
  out_flagged: boolean
}

interface DriverDetailData {
  id: number
  name: string
  branch_id: number
  branch_name: string | null
  login_id_masked: string
  login_type: string
  mobile: string
  default_category?: string | null
  ride_category?: string | null
  ride_category_id?: number | null
  reporting_from?: string | null
  reporting_to?: string | null
  working_hours_display?: string | null
  is_active: boolean
  must_change_password: boolean
  source_company: string | null
  dob: string | null
  dl_number: string | null
  dl_expiry: string | null
  default_duty_hours: number | null
  created_at: string
  recent_shifts: RecentShift[]
}

interface DriverProfileModalProps {
  driverId: number
  driverName?: string
  initialEditMode?: boolean
  branches?: BranchItem[]
  onClose: () => void
  onSuccess?: () => void
}

export function DriverProfileModal({
  driverId,
  driverName,
  initialEditMode = false,
  branches = [],
  onClose,
  onSuccess,
}: DriverProfileModalProps) {
  const { user } = useAuth()
  const canEditDriver = can(user, 'edit', 'drivers')
  const isSuperAdmin = user?.role === 'super_admin'

  const [detail, setDetail] = useState<DriverDetailData | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  // Edit Mode state
  const [isEditing, setIsEditing] = useState(initialEditMode)
  const [isSaving, setIsSaving] = useState(false)
  const [saveError, setSaveError] = useState<string | null>(null)
  const [suggestedNames, setSuggestedNames] = useState<string[]>([])

  // Categories for dropdown
  const [categories, setCategories] = useState<CategoryItem[]>([])

  // Edit fields
  const [editName, setEditName] = useState('')
  const [editMobile, setEditMobile] = useState('')
  const [editBranchId, setEditBranchId] = useState<number | ''>('')
  const [editCategory, setEditCategory] = useState('')
  const [editDutyHours, setEditDutyHours] = useState('')
  const [editDlNumber, setEditDlNumber] = useState('')
  const [editDlExpiry, setEditDlExpiry] = useState('')
  const [editDob, setEditDob] = useState('')

  const matchedEditCategory = categories.find((c) => c.name === editCategory)

  // Password reset state
  const [isResetting, setIsResetting] = useState(false)
  const [tempPassword, setTempPassword] = useState<string | null>(null)
  const [copied, setCopied] = useState(false)

  useEffect(() => {
    let isMounted = true

    async function loadCategories(bId?: number | '') {
      try {
        const url = bId ? `/v1/categories?branch_id=${bId}` : '/v1/categories'
        const res = await apiClient.get<CategoryItem[]>(url)
        if (Array.isArray(res.data) && isMounted) {
          setCategories(res.data.filter((c: any) => c.is_active !== false))
        }
      } catch {
        // ignore error
      }
    }
    loadCategories(editBranchId)

    async function fetchDetail() {
      try {
        setLoading(true)
        setError(null)
        const res = await apiClient.get<DriverDetailData>(`/v1/admin/drivers/${driverId}`)
        if (isMounted) {
          setDetail(res.data)
          setEditName(res.data.name || '')
          setEditMobile(res.data.mobile || '')
          setEditBranchId(res.data.branch_id || ''); loadCategories(res.data.branch_id)
          setEditCategory(res.data.ride_category || res.data.default_category || '')
          setEditDutyHours(res.data.default_duty_hours != null ? String(res.data.default_duty_hours) : '')
          setEditDlNumber(res.data.dl_number || '')
          setEditDlExpiry(res.data.dl_expiry || '')
          setEditDob(res.data.dob || '')
        }
      } catch (err: unknown) {
        if (isMounted) {
          const e = err as { response?: { data?: { detail?: string } } }
          setError(e.response?.data?.detail || 'Unable to load driver profile.')
        }
      } finally {
        if (isMounted) setLoading(false)
      }
    }
    fetchDetail()

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => {
      isMounted = false
      window.removeEventListener('keydown', handleKeyDown)
    }
  }, [driverId, onClose])

  // Reload categories when branch changes in edit mode
  useEffect(() => {
    if (!editBranchId) return
    let active = true
    apiClient.get<CategoryItem[]>(`/v1/categories?branch_id=${editBranchId}`).then((res) => {
      if (!active || !Array.isArray(res.data)) return
      const activeCats = res.data.filter((c: any) => c.is_active !== false)
      setCategories(activeCats)
      if (activeCats.length > 0 && !activeCats.some((c) => c.name === editCategory)) {
        setEditCategory(activeCats[0].name)
      }
    }).catch(() => {})
    return () => { active = false }
  }, [editBranchId])

  // Automatically sync duty hours from category
  useEffect(() => {
    if (!editCategory) return
    const matched = categories.find((c) => c.name === editCategory)
    if (matched) {
      const hours = parseCategoryWorkingHours(matched)
      if (hours) setEditDutyHours(hours)
    }
  }, [editCategory, categories])

  const handleSaveEdit = async (e: React.FormEvent) => {
    e.preventDefault()
    setIsSaving(true)
    setSaveError(null)

    try {
      const matchedCat = categories.find((c) => c.name === editCategory)
      await apiClient.patch(`/v1/admin/drivers/${driverId}`, {
        name: editName.trim().toUpperCase(),
        mobile: editMobile.trim() || null,
        branch_id: editBranchId ? Number(editBranchId) : undefined,
        ride_category_id: matchedCat?.id || null,
        default_category: editCategory.trim() || null,
        dl_number: editDlNumber.trim() || null,
        dl_expiry: editDlExpiry.trim() || null,
        dob: editDob.trim() || null,
      })

      const refreshed = await apiClient.get<DriverDetailData>(`/v1/admin/drivers/${driverId}`)
      setDetail(refreshed.data)
      setIsEditing(false)
      onSuccess?.()
    } catch (err: unknown) {
      const error = err as { response?: { data?: { detail?: string | { message?: string; suggestions?: string[] } } } }
      const detail = error.response?.data?.detail
      let msg = 'Failed to save driver updates.'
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

      setSaveError(msg)
      setSuggestedNames(sugs)
    } finally {
      setIsSaving(false)
    }
  }

  const handleResetPassword = async () => {
    if (!window.confirm(`Reset password for driver "${detail?.name || driverName}"? The password will be reset to the default "driver@autoriders". Existing active sessions will be terminated.`)) return
    setIsResetting(true)
    setSaveError(null)
    try {
      const res = await apiClient.post<{ temp_password: string; login_id: string; driver_name: string }>(
        `/v1/admin/drivers/${driverId}/reset-password`
      )
      setTempPassword(res.data.temp_password)
      setCopied(false)
    } catch (err: unknown) {
      const error = err as { response?: { data?: { detail?: string } } }
      setSaveError(error.response?.data?.detail || 'Failed to reset password.')
    } finally {
      setIsResetting(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 backdrop-blur-xs p-2.5 sm:p-4 animate-in fade-in duration-150">
      <div className="bg-white w-full max-w-[880px] rounded-2xl border border-slate-200 shadow-2xl overflow-hidden flex flex-col max-h-[92vh]">
        {/* Header: Only Name and Login ID */}
        <div className="px-4 sm:px-6 py-3.5 sm:py-4 border-b border-slate-100 flex items-center justify-between bg-slate-50/70 shrink-0">
          <div>
            <h3 className="text-base font-bold text-slate-900 leading-tight">
              {detail?.name || driverName || 'Driver Profile'}
            </h3>
            <p className="text-xs text-slate-500 font-mono mt-0.5">
              {detail?.mobile || detail?.login_id_masked || `Driver #${driverId}`}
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

        {/* Content Body */}
        <div className="p-4 sm:p-6 overflow-y-auto flex flex-col gap-4 text-xs">
          {loading && (
            <div className="py-12 flex flex-col items-center justify-center gap-2 text-slate-400">
              <span className="material-symbols-outlined text-[28px] animate-spin">progress_activity</span>
              <span>Loading driver profile details...</span>
            </div>
          )}

          {error && (
            <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-rose-700 flex items-center gap-2">
              <span className="material-symbols-outlined text-[18px] text-rose-500">error</span>
              <span>{error}</span>
            </div>
          )}

          {saveError && (
            <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 flex flex-col gap-2.5 shadow-2xs">
              <div className="flex items-start gap-2">
                <span className="material-symbols-outlined text-[18px] text-rose-600 shrink-0 mt-0.5">error</span>
                <span className="leading-relaxed font-medium">{saveError}</span>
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
                          setEditName(sug)
                          setSaveError(null)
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

          {/* Temporary Password Notification */}
          {tempPassword && (
            <div className="p-3.5 bg-emerald-50 border border-emerald-200 rounded-xl flex items-center justify-between animate-in fade-in duration-100">
              <div>
                <span className="text-[10px] font-bold text-emerald-800 uppercase tracking-wider block">
                  New Temporary Password
                </span>
                <span className="font-mono text-base font-bold text-slate-900 tracking-wider">
                  {tempPassword}
                </span>
              </div>
              <button
                type="button"
                onClick={() => {
                  navigator.clipboard.writeText(tempPassword)
                  setCopied(true)
                  setTimeout(() => setCopied(false), 2000)
                }}
                className="px-2.5 py-1 bg-white hover:bg-emerald-100/50 border border-emerald-300 rounded text-xs font-semibold text-emerald-800 flex items-center gap-1 cursor-pointer shadow-2xs"
              >
                <span className="material-symbols-outlined text-[14px]">
                  {copied ? 'done' : 'content_copy'}
                </span>
                <span>{copied ? 'Copied!' : 'Copy'}</span>
              </button>
            </div>
          )}

          {!loading && detail && (
            <>
              {isEditing ? (
                /* Edit Form */
                <form id="driver-edit-form" onSubmit={handleSaveEdit} className="flex flex-col gap-3.5">
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div className="flex flex-col gap-1">
                      <label className="text-[11px] font-semibold text-slate-700 uppercase tracking-wider">
                        Driver Name <span className="text-rose-500">*</span>
                      </label>
                      <input
                        type="text"
                        required
                        value={editName}
                        onChange={(e) => setEditName(e.target.value)}
                        className="px-3 py-1.5 text-xs bg-slate-50 border border-slate-200 rounded-lg focus:outline-none focus:ring-1 focus:ring-slate-900 focus:bg-white"
                      />
                    </div>
                    <div className="flex flex-col gap-1">
                      <label className="text-[11px] font-semibold text-slate-700 uppercase tracking-wider">
                        Mobile (Login ID) <span className="text-rose-500">*</span>
                      </label>
                      <input
                        type="text"
                        required
                        value={editMobile}
                        onChange={(e) => setEditMobile(e.target.value)}
                        className="px-3 py-1.5 text-xs font-mono bg-slate-50 border border-slate-200 rounded-lg focus:outline-none focus:ring-1 focus:ring-slate-900 focus:bg-white"
                      />
                    </div>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div className="flex flex-col gap-1">
                      <label className="text-[11px] font-semibold text-slate-700 uppercase tracking-wider">
                        Assigned Branch
                      </label>
                      <select
                        value={editBranchId}
                        disabled={!isSuperAdmin}
                        onChange={(e) => setEditBranchId(Number(e.target.value))}
                        title={!isSuperAdmin ? 'Branch transfer is restricted to Super Admin' : undefined}
                        className={`px-3 py-1.5 text-xs rounded-lg border ${
                          !isSuperAdmin
                            ? 'bg-slate-100 border-slate-200 cursor-not-allowed opacity-80'
                            : 'bg-slate-50 border-slate-200 focus:outline-none focus:ring-1 focus:ring-slate-900 focus:bg-white'
                        }`}
                      >
                        {branches.map((b) => (
                          <option key={b.id} value={b.id}>
                            {b.name}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div className="flex flex-col gap-1">
                      <label className="text-[11px] font-semibold text-slate-700 uppercase tracking-wider">
                        Default Category
                      </label>
                      <select
                        value={editCategory}
                        onChange={(e) => {
                          const val = e.target.value
                          setEditCategory(val)
                          const match = categories.find((c) => c.name === val)
                          if (match) {
                            if (match.branch_id && match.branch_id !== editBranchId) {
                              setEditBranchId(match.branch_id)
                            }
                            const hours = parseCategoryWorkingHours(match)
                            if (hours) setEditDutyHours(hours)
                          } else {
                            setEditDutyHours('')
                          }
                        }}
                        className="px-3 py-1.5 text-xs bg-slate-50 border border-slate-200 rounded-lg focus:outline-none focus:ring-1 focus:ring-slate-900 focus:bg-white"
                      >
                        <option value="">None (Standard Duty)</option>
                        {categories.map((c) => (
                          <option key={c.id} value={c.name}>
                            {c.name}
                          </option>
                        ))}
                      </select>
                    </div>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div className="flex flex-col gap-1">
                      <label className="text-[11px] font-semibold text-slate-700 uppercase tracking-wider">
                        Driving License No.
                      </label>
                      <input
                        type="text"
                        value={editDlNumber}
                        onChange={(e) => setEditDlNumber(e.target.value)}
                        placeholder="e.g. MH-01-20150001234"
                        className="px-3 py-1.5 text-xs font-mono bg-slate-50 border border-slate-200 rounded-lg focus:outline-none focus:ring-1 focus:ring-slate-900 focus:bg-white"
                      />
                    </div>
                    <div className="flex flex-col gap-1">
                      <label className="text-[11px] font-semibold text-slate-700 uppercase tracking-wider">
                        DL Expiry Date
                      </label>
                      <DatePicker value={editDlExpiry} onChange={setEditDlExpiry} placeholder="Select DL expiry" />
                    </div>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div className="flex flex-col gap-1">
                      <label className="text-[11px] font-semibold text-slate-700 uppercase tracking-wider">
                        Date of Birth
                      </label>
                      <DatePicker value={editDob} onChange={setEditDob} placeholder="Select DOB" />
                    </div>
                  </div>

                  {/* Category Timings & Working Hours (Locked) */}
                  <div className="flex flex-col gap-1 p-2.5 bg-slate-50 border border-slate-200 rounded-lg">
                    <div className="flex items-center justify-between mb-1">
                      <span className="text-[10px] font-bold text-slate-600 uppercase tracking-wider flex items-center gap-1">
                        <span className="material-symbols-outlined text-[12px] text-slate-500">lock</span>
                        Category Timings & Working Hours
                      </span>
                      <span className="text-[9px] font-semibold text-emerald-700 bg-emerald-50 px-1.5 py-0.5 rounded border border-emerald-200">
                        🔒 Locked to Category
                      </span>
                    </div>
                    <div className="grid grid-cols-3 gap-2 text-xs">
                      <div className="bg-white p-1.5 rounded border border-slate-200">
                        <span className="text-[9px] text-slate-400 font-semibold uppercase block">Reporting From</span>
                        <span className="font-mono font-bold text-slate-800">{matchedEditCategory?.reporting_from || '—'}</span>
                      </div>
                      <div className="bg-white p-1.5 rounded border border-slate-200">
                        <span className="text-[9px] text-slate-400 font-semibold uppercase block">Reporting To</span>
                        <span className="font-mono font-bold text-slate-800">{matchedEditCategory?.reporting_to || '—'}</span>
                      </div>
                      <div className="bg-white p-1.5 rounded border border-slate-200">
                        <span className="text-[9px] text-slate-400 font-semibold uppercase block">Working Hours</span>
                        <span className="font-bold text-slate-800">{matchedEditCategory?.working_hours_display || (editDutyHours ? `${editDutyHours} hrs` : '—')}</span>
                      </div>
                    </div>
                  </div>
                </form>
              ) : (
                /* View Mode */
                <>
                  {/* Section 1: Operational Meta Info */}
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-y-3.5 gap-x-4 p-4 rounded-xl bg-slate-50/80">
                    <div>
                      <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-0.5">Branch / Depot</span>
                      <span className="text-xs font-semibold text-slate-800">{detail.branch_name || 'Unassigned'}</span>
                    </div>
                    <div>
                      <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-0.5">Category</span>
                      <span className="text-xs font-semibold text-slate-800">{detail.ride_category || detail.default_category || '—'}</span>
                    </div>
                    <div>
                      <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-0.5">Reporting Hours</span>
                      <span className="text-xs font-semibold font-mono text-slate-800">
                        {detail.reporting_from && detail.reporting_to ? `${detail.reporting_from} – ${detail.reporting_to}` : '—'}
                      </span>
                    </div>
                    <div>
                      <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-0.5">Daily Duty Hours</span>
                      <span className="text-xs font-semibold text-slate-800">
                        {detail.working_hours_display || (detail.default_duty_hours != null ? `${detail.default_duty_hours} hrs` : 'Not Set')}
                      </span>
                    </div>
                    <div>
                      <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-0.5">Status</span>
                      <span
                        className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                          detail.is_active
                            ? 'bg-emerald-100 text-emerald-800'
                            : 'bg-slate-200 text-slate-700'
                        }`}
                      >
                        <span className={`w-1.5 h-1.5 rounded-full ${detail.is_active ? 'bg-emerald-500' : 'bg-slate-400'}`} />
                        <span>{detail.is_active ? 'Active' : 'Inactive'}</span>
                      </span>
                    </div>
                    <div>
                      <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-0.5">Mobile (Login ID)</span>
                      <span className="text-xs font-semibold font-mono text-slate-800">{detail.mobile}</span>
                    </div>
                    <div>
                      <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-0.5">Role</span>
                      <span className="text-xs font-semibold text-slate-800">Driver</span>
                    </div>
                    <div>
                      <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-0.5">Registered Date</span>
                      <span className="text-xs font-semibold text-slate-800">
                        {detail.created_at ? formatIstDate(detail.created_at) : 'N/A'}
                      </span>
                    </div>
                  </div>

                  {/* Section 2: Stored Registry & License Data (Clean, no nested box borders) */}
                  <div className="pt-2 flex flex-col gap-2.5">
                    <span className="text-xs font-bold text-slate-800 flex items-center gap-1.5">
                      <span className="material-symbols-outlined text-[16px] text-slate-400">assignment_ind</span>
                      Registry & Credentials
                    </span>

                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 p-3.5 rounded-xl bg-slate-50/80">
                      <div>
                        <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-0.5">Date of Birth</span>
                        <span className="text-xs font-semibold text-slate-800">{detail.dob || 'Not Recorded'}</span>
                      </div>
                      <div>
                        <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-0.5">Driving License No.</span>
                        <span className="text-xs font-semibold font-mono text-slate-800">{detail.dl_number || 'Not Recorded'}</span>
                      </div>
                      <div>
                        <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-0.5">License Expiry</span>
                        <span className="text-xs font-semibold text-slate-800">{detail.dl_expiry || 'Not Recorded'}</span>
                      </div>
                    </div>
                  </div>

                  {/* Recent Shifts */}
                  <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-2xs space-y-2.5">
                    <h4 className="text-xs font-bold text-slate-800 uppercase tracking-wider">Recent Shifts</h4>
                    {detail.recent_shifts && detail.recent_shifts.length > 0 ? (
                      <div className="divide-y divide-slate-100 max-h-40 overflow-y-auto">
                        {detail.recent_shifts.slice(0, 5).map((s) => (
                          <div key={s.id} className="py-1.5 flex items-center justify-between text-xs">
                            <span className="font-mono text-slate-700">{s.business_date} (S{s.shift_no})</span>
                            <span className="text-slate-500">{s.status}</span>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <p className="text-xs text-slate-400">No recent shifts recorded.</p>
                    )}
                  </div>
                </>
              )}
            </>
          )}
        </div>

        {/* Footer: Reset Password at bottom left, Edit/Save at bottom right */}
        <div className="px-4 sm:px-6 py-3 border-t border-slate-100 bg-slate-50/70 flex flex-wrap items-center justify-between gap-2 shrink-0">
          <div>
            {canEditDriver && (
              <button
                type="button"
                onClick={handleResetPassword}
                disabled={isResetting || loading}
                title="Generate Temporary Password"
                className="px-3 py-1.5 text-xs font-semibold text-rose-700 hover:text-rose-800 bg-white hover:bg-rose-50 rounded-lg border border-rose-200/80 shadow-2xs flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
              >
                <span className="material-symbols-outlined text-[15px]">lock_reset</span>
                <span>{isResetting ? 'Resetting...' : 'Reset Password'}</span>
              </button>
            )}
          </div>

          <div className="flex items-center gap-2">
            {isEditing && canEditDriver ? (
              <>
                <button
                  type="button"
                  onClick={() => setIsEditing(false)}
                  disabled={isSaving}
                  className="px-3.5 py-1.5 text-xs font-medium text-slate-700 bg-white hover:bg-slate-100 rounded-lg border border-slate-200 cursor-pointer disabled:opacity-50"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  onClick={handleSaveEdit}
                  disabled={isSaving}
                  className="px-4 py-1.5 text-xs font-semibold text-white bg-slate-900 hover:bg-slate-800 rounded-lg shadow-xs cursor-pointer disabled:opacity-50 flex items-center gap-1"
                >
                  {isSaving ? 'Saving...' : 'Save Changes'}
                </button>
              </>
            ) : (
              <>
                {canEditDriver && (
                  <button
                    type="button"
                    onClick={() => setIsEditing(true)}
                    className="px-3.5 py-1.5 text-xs font-semibold text-slate-800 bg-white hover:bg-slate-50 rounded-lg border border-slate-200 shadow-2xs flex items-center gap-1 cursor-pointer"
                  >
                    <span className="material-symbols-outlined text-[14px]">edit</span>
                    <span>Edit</span>
                  </button>
                )}
                <button
                  onClick={onClose}
                  className="px-4 py-1.5 text-xs font-semibold text-slate-700 bg-white hover:bg-slate-100 rounded-lg border border-slate-200 shadow-xs cursor-pointer"
                >
                  Close
                </button>
              </>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
