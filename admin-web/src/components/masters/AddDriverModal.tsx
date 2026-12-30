import { useState, useEffect } from 'react'
import { apiClient } from '../../api/client'
import { useToast } from '../common/Toast'
import { DatePicker } from '../common/UnifiedCalendars'
import { getTodayIst } from '../../utils/dateUtils'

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
  if (cat.reporting_from && cat.reporting_to && cat.reporting_from !== '—' && cat.reporting_to !== '—') {
    const [fromH, fromM] = cat.reporting_from.split(':').map(Number)
    const [toH, toM] = cat.reporting_to.split(':').map(Number)
    if (!isNaN(fromH) && !isNaN(fromM) && !isNaN(toH) && !isNaN(toM)) {
      let diffM = toH * 60 + toM - (fromH * 60 + fromM)
      if (diffM < 0) diffM += 24 * 60
      return String(Math.round((diffM / 60) * 10) / 10)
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

  // Personal
  const [name, setName] = useState('')
  const [mobile, setMobile] = useState('')
  const [gender, setGender] = useState('Male')
  const [bloodGroup, setBloodGroup] = useState('')
  const [address, setAddress] = useState('')
  const [isDisabled, setIsDisabled] = useState(false)
  const [disabilityDetails, setDisabilityDetails] = useState('')

  // Allotted to
  const [branchId, setBranchId] = useState<number | ''>(branches[0]?.id || '')
  const [rideCategoryId, setRideCategoryId] = useState<number | ''>('')
  const [doj, setDoj] = useState(() => getTodayIst())
  const [isActive, setIsActive] = useState(true)

  // Salary
  const [basic, setBasic] = useState('')
  const [hra, setHra] = useState('0')
  const [convenience, setConvenience] = useState('0')
  const [otherAllowance, setOtherAllowance] = useState('0')
  const [overtimeRate, setOvertimeRate] = useState('0')

  const [isSubmitting, setIsSubmitting] = useState(false)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)

  useEffect(() => {
    async function loadCategories() {
      try {
        const url = branchId ? `/v1/categories?branch_id=${branchId}` : '/v1/categories'
        const res = await apiClient.get<CategoryItem[]>(url)
        if (Array.isArray(res.data)) {
          setCategories(res.data)
          if (res.data.length > 0) {
            const currentMatch = res.data.find((c) => c.id === rideCategoryId)
            setRideCategoryId((currentMatch || res.data[0]).id)
          } else {
            setRideCategoryId('')
          }
        }
      } catch {
        setCategories([])
      }
    }
    void loadCategories()
  }, [branchId])

  const totalMonthlyPackage =
    (Number(basic) || 0) +
    (Number(hra) || 0) +
    (Number(convenience) || 0) +
    (Number(otherAllowance) || 0)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setErrorMessage(null)

    if (!name.trim()) return setErrorMessage('Driver name is required.')
    if (!/^[6-9]\d{9}$/.test(mobile.trim())) {
      return setErrorMessage('Phone number must be a valid 10-digit number starting with 6-9.')
    }
    if (!doj) return setErrorMessage('Date of joining is required.')
    if (!branchId) return setErrorMessage('Branch is required.')
    if (!rideCategoryId) return setErrorMessage('Ride category is required.')
    if (isDisabled && !disabilityDetails.trim()) {
      return setErrorMessage('Please specify the disability details.')
    }
    if (basic === '' || Number(basic) <= 0) {
      return setErrorMessage('Basic monthly salary must be greater than 0.')
    }
    if (
      hra === '' || Number(hra) < 0 ||
      convenience === '' || Number(convenience) < 0 ||
      otherAllowance === '' || Number(otherAllowance) < 0 ||
      overtimeRate === '' || Number(overtimeRate) < 0
    ) {
      return setErrorMessage('HRA, Convenience, Other Allowance, and OT Rate must be 0 or greater.')
    }

    setIsSubmitting(true)
    try {
      const res = await apiClient.post<{ temp_password?: string }>('/v1/admin/drivers', {
        name: name.trim(),
        mobile: mobile.trim(),
        doj,
        gender,
        is_active: isActive,
        branch_id: Number(branchId),
        ride_category_id: Number(rideCategoryId),
        is_disabled: isDisabled,
        disability_details: isDisabled ? disabilityDetails.trim() : null,
        blood_group: bloodGroup.trim() || null,
        address: address.trim() || null,
        basic: Number(basic),
        hra: Number(hra),
        convenience: Number(convenience),
        other_allowance: Number(otherAllowance),
        overtime_rate: Number(overtimeRate),
      })
      const pwNote = res.data?.temp_password ? ` (Temp password: ${res.data.temp_password})` : ''
      showToast(`Driver ${name.trim()} created${pwNote}`, 'success')
      onSuccess()
      onClose()
    } catch (err: any) {
      const msg = err?.response?.data?.detail || 'Failed to add driver.'
      setErrorMessage(msg)
      showToast(msg, 'error')
    } finally {
      setIsSubmitting(false)
    }
  }

  const inputCls =
    'w-full h-9 px-3 border border-slate-300 rounded-[6px] text-[13px] text-slate-900 bg-white placeholder:text-slate-400 focus:outline-none focus:border-slate-500 transition-colors'
  const labelCls = 'block text-[11px] font-medium text-slate-700 mb-1'

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 font-['Inter',sans-serif]">
      <div className="bg-white rounded-[10px] border border-slate-200 shadow-2xl w-full max-w-5xl max-h-[92vh] flex flex-col overflow-hidden">
        {/* Light Grey Header */}
        <div className="px-6 py-3.5 bg-[#f1f5f9] border-b border-slate-200 text-slate-900 flex items-center justify-between">
          <h2 className="text-[17px] font-semibold">Add new chauffeur</h2>
          <button
            type="button"
            onClick={onClose}
            className="text-slate-500 hover:text-slate-800 p-1 rounded hover:bg-slate-200/70 cursor-pointer"
            aria-label="Close"
          >
            <span className="material-symbols-outlined text-[20px]">close</span>
          </button>
        </div>

        <form onSubmit={handleSubmit} className="flex-1 flex flex-col overflow-hidden">
          <div className="flex-1 overflow-y-auto lg:overflow-visible">
            {errorMessage && (
              <div className="mx-6 mt-4 p-3 rounded-[6px] bg-rose-50 border border-rose-200 text-[13px] text-rose-700">
                {errorMessage}
              </div>
            )}

            {/* 3-Column Divided Body */}
            <div className="grid grid-cols-1 lg:grid-cols-3 divide-y lg:divide-y-0 lg:divide-x divide-slate-200">
              {/* Column 1: Personal */}
              <div className="p-5 space-y-3">
                <h3 className="text-[15px] font-semibold text-slate-900">Personal</h3>

                <div>
                  <label className={labelCls}>
                    Full name <span className="text-rose-500">*</span>
                  </label>
                  <input
                    type="text"
                    required
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="Enter full name"
                    className={inputCls}
                  />
                </div>

                <div>
                  <label className={labelCls}>
                    Mobile number <span className="text-rose-500">*</span>
                  </label>
                  <input
                    type="tel"
                    required
                    maxLength={10}
                    value={mobile}
                    onChange={(e) => setMobile(e.target.value.replace(/\D/g, ''))}
                    placeholder="10-digit mobile"
                    className={inputCls}
                  />
                </div>

                <div>
                  <label className={labelCls}>
                    Gender <span className="text-rose-500">*</span>
                  </label>
                  <select value={gender} onChange={(e) => setGender(e.target.value)} className={inputCls}>
                    <option value="Male">Male</option>
                    <option value="Female">Female</option>
                    <option value="Other">Other</option>
                  </select>
                </div>

                <div>
                  <label className={labelCls}>Blood group</label>
                  <select value={bloodGroup} onChange={(e) => setBloodGroup(e.target.value)} className={inputCls}>
                    <option value="">Select (optional)</option>
                    <option value="A+">A+</option>
                    <option value="A-">A-</option>
                    <option value="B+">B+</option>
                    <option value="B-">B-</option>
                    <option value="O+">O+</option>
                    <option value="O-">O-</option>
                    <option value="AB+">AB+</option>
                    <option value="AB-">AB-</option>
                  </select>
                </div>

                <div>
                  <label className={labelCls}>Disability</label>
                  <select
                    value={isDisabled ? 'Yes' : 'No'}
                    onChange={(e) => {
                      const yes = e.target.value === 'Yes'
                      setIsDisabled(yes)
                      if (!yes) setDisabilityDetails('')
                    }}
                    className={inputCls}
                  >
                    <option value="No">No</option>
                    <option value="Yes">Yes</option>
                  </select>
                </div>

                {isDisabled && (
                  <div>
                    <label className={labelCls}>
                      Specify disability <span className="text-rose-500">*</span>
                    </label>
                    <input
                      type="text"
                      required
                      value={disabilityDetails}
                      onChange={(e) => setDisabilityDetails(e.target.value)}
                      placeholder="Specify disability"
                      className={inputCls}
                    />
                  </div>
                )}

                <div>
                  <label className={labelCls}>Account status</label>
                  <select
                    value={isActive ? 'Active' : 'Inactive'}
                    onChange={(e) => setIsActive(e.target.value === 'Active')}
                    className={inputCls}
                  >
                    <option value="Active">Active</option>
                    <option value="Inactive">Inactive</option>
                  </select>
                </div>
              </div>

              {/* Column 2: Allotted to */}
              <div className="p-5 space-y-3">
                <h3 className="text-[15px] font-semibold text-slate-900">Allotted to</h3>

                <div>
                  <label className={labelCls}>
                    Branch <span className="text-rose-500">*</span>
                  </label>
                  <select
                    required
                    value={branchId}
                    onChange={(e) => setBranchId(e.target.value ? Number(e.target.value) : '')}
                    className={inputCls}
                  >
                    {branches.map((b) => (
                      <option key={b.id} value={b.id}>
                        {b.name}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className={labelCls}>
                    Ride category <span className="text-rose-500">*</span>
                  </label>
                  <select
                    required
                    value={rideCategoryId}
                    onChange={(e) => setRideCategoryId(e.target.value ? Number(e.target.value) : '')}
                    className={inputCls}
                  >
                    {categories.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className={labelCls}>
                    Date of joining <span className="text-rose-500">*</span>
                  </label>
                  <DatePicker value={doj} onChange={setDoj} className="w-full" />
                </div>

                <div>
                  <label className={labelCls}>Address</label>
                  <textarea
                    rows={5}
                    value={address}
                    onChange={(e) => setAddress(e.target.value)}
                    placeholder="Optional"
                    className="w-full px-3 py-2 border border-slate-300 rounded-[6px] text-[13px] text-slate-900 bg-white placeholder:text-slate-400 focus:outline-none focus:border-slate-500 resize-y"
                  />
                </div>
              </div>

              {/* Column 3: Salary */}
              <div className="p-5 space-y-3.5">
                <h3 className="text-[15px] font-semibold text-slate-900">Salary</h3>

                <div className="flex items-center justify-between py-1">
                  <span className="text-[13px] font-medium text-slate-600">Total monthly</span>
                  <span className="text-[15px] font-bold text-slate-900">
                    ₹{totalMonthlyPackage.toLocaleString('en-IN')}
                  </span>
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className={labelCls}>
                      Basic (₹) <span className="text-rose-500">*</span>
                    </label>
                    <input
                      type="number"
                      required
                      min={1}
                      step="0.01"
                      value={basic}
                      onChange={(e) => setBasic(e.target.value)}
                      placeholder="12000"
                      className={inputCls}
                    />
                  </div>
                  <div>
                    <label className={labelCls}>
                      HRA (₹) <span className="text-rose-500">*</span>
                    </label>
                    <input
                      type="number"
                      required
                      min={0}
                      step="0.01"
                      value={hra}
                      onChange={(e) => setHra(e.target.value)}
                      className={inputCls}
                    />
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className={labelCls}>
                      Convenience (₹) <span className="text-rose-500">*</span>
                    </label>
                    <input
                      type="number"
                      required
                      min={0}
                      step="0.01"
                      value={convenience}
                      onChange={(e) => setConvenience(e.target.value)}
                      className={inputCls}
                    />
                  </div>
                  <div>
                    <label className={labelCls}>
                      Other allowance (₹) <span className="text-rose-500">*</span>
                    </label>
                    <input
                      type="number"
                      required
                      min={0}
                      step="0.01"
                      value={otherAllowance}
                      onChange={(e) => setOtherAllowance(e.target.value)}
                      className={inputCls}
                    />
                  </div>
                </div>

                <div className="w-1/2 pr-1.5">
                  <label className={labelCls}>
                    Overtime rate (₹ per hour) <span className="text-rose-500">*</span>
                  </label>
                  <input
                    type="number"
                    required
                    min={0}
                    step="0.01"
                    value={overtimeRate}
                    onChange={(e) => setOvertimeRate(e.target.value)}
                    className={inputCls}
                  />
                </div>
              </div>
            </div>
          </div>

          {/* Footer */}
          <div className="px-6 py-3.5 border-t border-slate-200 bg-white flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
            <p className="text-[12px] text-slate-500">
              The chauffeur adds DL number, DL expiry and date of birth in the mobile app.
            </p>
            <div className="flex items-center justify-end gap-2.5">
              <button
                type="button"
                onClick={onClose}
                className="h-9 px-4 text-[13px] font-medium text-slate-700 bg-white border border-slate-300 rounded-[6px] hover:bg-slate-50 cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={isSubmitting}
                className="h-9 px-5 text-[13px] font-semibold text-white bg-[#e11d48] hover:bg-[#be123c] rounded-[6px] cursor-pointer disabled:opacity-50"
              >
                {isSubmitting ? 'Saving...' : 'Save and create chauffeur'}
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  )
}
