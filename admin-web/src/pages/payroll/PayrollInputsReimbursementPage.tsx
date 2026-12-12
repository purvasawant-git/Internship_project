import { useState } from 'react'
import { STEADY_DRIVERS } from '../../data/payrollData'
import { useToast } from '../../components/common/Toast'
import { ShowHelpButton, PageHelpBanner } from '../../components/common/PageHelpBanner'
import { PayrollRefreshButton } from '../../components/common/PayrollRefreshButton'
import { MonthYearPicker } from '../../components/common/MonthYearPicker'
import { PayrollSuperAdminFilters } from '../../components/payroll/PayrollSuperAdminFilters'

const PRESET_EXPENSE_TYPES = [
  'Toll & Parking',
  'Fuel / CNG Emergency',
  'Outstation DA / Night Halt',
  'Border Tax / Entry Permit',
  'Vehicle Wash & Puncture',
  'Miscellaneous Duty Expense',
]

export interface ReimbursementRecord {
  id: string
  empCode: string
  name: string
  branch: string
  category: string
  claimId: string
  expenseType: string
  billDate: string
  claimedAmount: number
  receiptName: string
  payoutIn: string
}

export default function PayrollInputsReimbursementPage() {
  const { showToast } = useToast()
  const [showHelp, setShowHelp] = useState(false)
  const [search, setSearch] = useState('')
  const [selectedBranch, setSelectedBranch] = useState('All Branches')
  const [selectedCategory, setSelectedCategory] = useState('All Categories')

  const [records, setRecords] = useState<ReimbursementRecord[]>([])

  // Modals
  const [showModal, setShowModal] = useState(false)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [viewingReceipt, setViewingReceipt] = useState<ReimbursementRecord | null>(null)

  // Form
  const [form, setForm] = useState({
    empCode: (STEADY_DRIVERS[0]?.empCode || ''),
    expenseType: 'Toll & Parking',
    customExpenseType: '',
    billDate: '14 May 2026',
    billDateIso: '2026-05-14',
    claimedAmount: 850,
    receiptName: '',
    payoutMonth: '',
    payoutYear: 2026,
    payoutIn: "May'26",
  })

  const handleOpenAddModal = () => {
    setEditingId(null)
    setForm({
      empCode: (STEADY_DRIVERS[0]?.empCode || ''),
      expenseType: 'Toll & Parking',
      customExpenseType: '',
      billDate: '14 May 2026',
      billDateIso: '2026-05-14',
      claimedAmount: 850,
      receiptName: '',
      payoutMonth: '',
      payoutYear: 2026,
      payoutIn: '',
    })
    setShowModal(true)
  }

  const handleOpenEditModal = (r: ReimbursementRecord) => {
    setEditingId(r.id)
    // Convert e.g. "14 May 2026" to "2026-05-14"
    let iso = '2026-05-14'
    const parts = r.billDate.split(' ')
    if (parts.length === 3) {
      const monthNames = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
      const mIdx = monthNames.indexOf(parts[1])
      if (mIdx !== -1) {
        iso = `${parts[2]}-${String(mIdx + 1).padStart(2, '0')}-${String(parts[0]).padStart(2, '0')}`
      }
    }

    const isPreset = PRESET_EXPENSE_TYPES.includes(r.expenseType)
    const payoutMatch = r.payoutIn.match(/^([A-Za-z]{3})'(\d{2})$/)
    const payoutMonth = payoutMatch ? payoutMatch[1] : ''
    const payoutYear = payoutMatch ? 2000 + parseInt(payoutMatch[2], 10) : 2026

    setForm({
      empCode: r.empCode,
      expenseType: isPreset ? r.expenseType : 'Other',
      customExpenseType: isPreset ? '' : r.expenseType,
      billDate: r.billDate,
      billDateIso: iso,
      claimedAmount: r.claimedAmount,
      receiptName: r.receiptName,
      payoutMonth,
      payoutYear,
      payoutIn: r.payoutIn,
    })
    setShowModal(true)
  }

  const handleSaveClaim = (e: React.FormEvent) => {
    e.preventDefault()
    const driver = STEADY_DRIVERS.find((d) => d.empCode === form.empCode) || STEADY_DRIVERS[0]
    const resolvedExpenseType =
      form.expenseType === 'Other'
        ? form.customExpenseType.trim() || 'Other Expense'
        : form.expenseType
    const resolvedPayoutIn = form.payoutMonth
      ? `${form.payoutMonth}'${String(form.payoutYear).slice(-2)}`
      : form.payoutIn || "May'26"

    if (editingId) {
      setRecords((prev) =>
        prev.map((r) =>
          r.id === editingId
            ? {
                ...r,
                empCode: driver.empCode,
                name: driver.name,
                branch: driver.branch,
                category: driver.category,
                expenseType: resolvedExpenseType,
                billDate: form.billDate,
                claimedAmount: Number(form.claimedAmount),
                receiptName: form.receiptName,
                payoutIn: resolvedPayoutIn,
              }
            : r
        )
      )
      showToast('Reimbursement claim updated successfully', 'success')
    } else {
      const newRec: ReimbursementRecord = {
        id: `clm-${Date.now()}`,
        empCode: driver.empCode,
        name: driver.name,
        branch: driver.branch,
        category: driver.category,
        claimId: `CLM-2026-${Math.floor(100 + Math.random() * 900)}`,
        expenseType: resolvedExpenseType,
        billDate: form.billDate,
        claimedAmount: Number(form.claimedAmount),
        receiptName: form.receiptName,
        payoutIn: resolvedPayoutIn,
      }
      setRecords([newRec, ...records])
      showToast(`Added claim of ₹${form.claimedAmount} for ${driver.name}`, 'success')
    }

    setShowModal(false)
  }

  const handleDeleteClaim = (id: string, claimId: string) => {
    setRecords((prev) => prev.filter((r) => r.id !== id))
    showToast(`Claim ${claimId} deleted successfully`, 'info')
  }

  const filteredRecords = records.filter((r) => {
    const matchesSearch =
      r.name.toLowerCase().includes(search.toLowerCase()) ||
      r.empCode.toLowerCase().includes(search.toLowerCase()) ||
      r.claimId.toLowerCase().includes(search.toLowerCase()) ||
      r.expenseType.toLowerCase().includes(search.toLowerCase())
    const matchesBranch =
      selectedBranch === 'All Branches' ||
      r.branch.toLowerCase() === selectedBranch.toLowerCase()
    const matchesCategory =
      selectedCategory === 'All Categories' ||
      r.category.toLowerCase() === selectedCategory.toLowerCase()
    return matchesSearch && matchesBranch && matchesCategory
  })

  const totalClaimed = filteredRecords.reduce((sum, r) => sum + r.claimedAmount, 0)

  return (
    <div className="flex-1 flex flex-col min-h-[calc(100vh-3.75rem)] bg-white font-sans">
      {/* ── Top Bar ── */}
      <div className="shrink-0 bg-white border-b border-slate-200 px-3 sm:px-6 py-2.5 shadow-2xs z-30 flex items-center justify-between">
        <div className="flex items-center gap-1.5 text-xs select-none">
          <span className="font-medium text-slate-500">Payroll</span>
          <span className="text-slate-300">/</span>
          <span className="font-medium text-slate-500">Payroll Inputs</span>
          <span className="text-slate-300">/</span>
          <span className="font-bold text-slate-900">Reimbursement</span>
        </div>

        <div className="flex items-center gap-3">
          <div className="text-xs text-slate-500">
            Showing <strong>{filteredRecords.length}</strong> claims
          </div>
          <PayrollRefreshButton label="Reimbursements refreshed" />
          <ShowHelpButton isOpen={showHelp} onToggle={() => setShowHelp((prev) => !prev)} />
        </div>
      </div>

      {/* Page Help Description */}
      <PageHelpBanner isOpen={showHelp}>
        On the <strong className="font-semibold text-slate-800">Reimbursement</strong> page, manage and review chauffeur field expense claims such as Toll, Parking, Emergency Fuel, and Outstation DA. Verify digital bill receipts and schedule approved disbursements with monthly payroll runs.
      </PageHelpBanner>

      {/* ── Super Admin Branch & Category Filters + Search ── */}
      <PayrollSuperAdminFilters
        selectedBranch={selectedBranch}
        onBranchChange={setSelectedBranch}
        selectedCategory={selectedCategory}
        onCategoryChange={setSelectedCategory}
        search={search}
        onSearchChange={setSearch}
        searchPlaceholder="Search driver name, claim ID, expense..."
        rightContent={
          <button
            type="button"
            onClick={handleOpenAddModal}
            className="h-8 px-3 py-1 text-xs font-bold text-white bg-rose-600 hover:bg-rose-700 rounded-lg shadow-2xs transition-colors cursor-pointer flex items-center gap-1"
          >
            <span className="material-symbols-outlined text-[15px]">add</span>
            <span>Add Claim</span>
          </button>
        }
      />

      {/* ── Full-Width Edge-to-Edge Fluid Table matching Salary Theme ── */}
      <div className="flex-1 flex flex-col bg-white overflow-hidden">
        <div className="flex-1 overflow-auto">
          <table className="w-full text-left border-collapse min-w-[950px]">
            <thead>
              <tr className="bg-[#eef2f6] border-b border-slate-300 text-xs font-semibold text-slate-700 select-none sticky top-0 z-20">
                <th className="bg-[#eef2f6] py-3 px-4 w-28 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-between gap-1">
                    <span>Driver ID</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="bg-[#eef2f6] py-3 px-4 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-between gap-1">
                    <span>Name</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="bg-[#eef2f6] py-3 px-4 w-32 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-between gap-1">
                    <span>Branch</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="bg-[#eef2f6] py-3 px-4 w-36 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-between gap-1">
                    <span>Category</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="bg-[#eef2f6] py-3 px-4 w-32 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-between gap-1">
                    <span>Claim ID</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="bg-[#eef2f6] py-3 px-4 w-44 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-between gap-1">
                    <span>Expense Type</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="bg-[#eef2f6] py-3 px-4 w-32 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-between gap-1">
                    <span>Bill Date</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="bg-[#eef2f6] py-3 px-4 text-right w-32 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-end gap-1">
                    <span>Claimed (₹)</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="bg-[#eef2f6] py-3 px-4 w-36 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-between gap-1">
                    <span>Payout In</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="bg-[#eef2f6] py-3 px-4 text-right w-28">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-xs">
              {filteredRecords.map((r) => (
                <tr key={r.id} className="hover:bg-slate-50/80 transition-colors">
                  <td className="py-3.5 px-4 font-mono font-bold text-slate-800 border-r border-slate-100">
                    {r.empCode}
                  </td>
                  <td className="py-3.5 px-4 font-semibold text-slate-900 border-r border-slate-100">
                    {r.name}
                  </td>
                  <td className="py-3.5 px-4 text-slate-600 border-r border-slate-100">
                    {r.branch}
                  </td>
                  <td className="py-3.5 px-4 text-slate-600 border-r border-slate-100">
                    {r.category}
                  </td>
                  <td className="py-3.5 px-4 font-mono text-slate-700 font-semibold border-r border-slate-100">
                    {r.claimId}
                  </td>
                  <td className="py-3.5 px-4 text-slate-800 border-r border-slate-100">
                    {r.expenseType}
                  </td>
                  <td className="py-3.5 px-4 text-slate-600 border-r border-slate-100">
                    {r.billDate}
                  </td>
                  <td className="py-3.5 px-4 text-right font-mono font-bold text-slate-900 border-r border-slate-100">
                    ₹{r.claimedAmount.toLocaleString('en-IN')}
                  </td>
                  <td className="py-3.5 px-4 font-medium text-slate-700 border-r border-slate-100">
                    {r.payoutIn}
                  </td>
                  <td className="py-3.5 px-4 text-right">
                    <div className="flex items-center justify-end gap-1.5">
                      <button
                        type="button"
                        onClick={() => handleOpenEditModal(r)}
                        title="Edit claim"
                        className="p-1 text-slate-400 hover:text-blue-600 hover:bg-blue-50 rounded transition-colors cursor-pointer flex items-center justify-center"
                      >
                        <span className="material-symbols-outlined text-[17px]">edit</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDeleteClaim(r.id, r.claimId)}
                        title="Delete claim"
                        className="p-1 text-slate-400 hover:text-rose-600 hover:bg-rose-50 rounded transition-colors cursor-pointer flex items-center justify-center"
                      >
                        <span className="material-symbols-outlined text-[17px]">delete</span>
                      </button>
                    </div>
                  </td>
                </tr>
              ))}

              {filteredRecords.length === 0 && (
                <tr>
                  <td colSpan={10} className="py-12 text-center text-slate-400 text-xs">
                    No reimbursement claims matching the selected filters.
                  </td>
                </tr>
              )}
            </tbody>

            {/* Total Footer */}
            {filteredRecords.length > 0 && (
              <tfoot>
                <tr className="bg-[#eef2f6] border-t-2 border-slate-300 text-xs font-bold text-slate-800 select-none sticky bottom-0 z-20">
                  <td colSpan={7} className="py-3 px-4 text-center border-r border-slate-300/80 font-bold uppercase tracking-wider text-slate-700">
                    Total Claimed ({filteredRecords.length} records)
                  </td>
                  <td className="py-3 px-4 text-right font-mono font-bold text-slate-900 border-r border-slate-300/80">
                    ₹{totalClaimed.toLocaleString('en-IN')}
                  </td>
                  <td colSpan={2} className="py-3 px-4 border-r border-slate-300/80"></td>
                </tr>
              </tfoot>
            )}
          </table>
        </div>
      </div>

      {/* ── Modal: Add / Edit Claim ── */}
      {showModal && (
        <div className="fixed inset-0 bg-slate-900/40 backdrop-blur-xs flex items-center justify-center p-4 z-50">
          <div className="bg-white rounded-2xl border border-slate-200 shadow-2xl w-full max-w-md p-5 flex flex-col gap-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <h3 className="text-sm font-bold text-slate-900">
                {editingId ? 'Edit Reimbursement Claim' : 'Add Reimbursement Claim'}
              </h3>
              <button
                type="button"
                onClick={() => setShowModal(false)}
                className="text-slate-400 hover:text-slate-700 cursor-pointer"
              >
                ✕
              </button>
            </div>

            <form onSubmit={handleSaveClaim} className="flex flex-col gap-3 text-xs">
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Select Chauffeur</label>
                <select
                  value={form.empCode}
                  onChange={(e) => setForm({ ...form, empCode: e.target.value })}
                  className="w-full h-8 px-2.5 rounded-lg border border-slate-200 bg-white"
                >
                  {STEADY_DRIVERS.map((d) => (
                    <option key={d.empCode} value={d.empCode}>
                      {d.name} ({d.empCode}) — {d.branch}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">Expense Type</label>
                <select
                  value={form.expenseType}
                  onChange={(e) => setForm({ ...form, expenseType: e.target.value })}
                  className="w-full h-8 px-2.5 rounded-lg border border-slate-200 bg-white"
                >
                  {PRESET_EXPENSE_TYPES.map((t) => (
                    <option key={t} value={t}>
                      {t}
                    </option>
                  ))}
                  <option value="Other">Other</option>
                </select>
                {form.expenseType === 'Other' && (
                  <input
                    type="text"
                    required
                    value={form.customExpenseType}
                    onChange={(e) => setForm({ ...form, customExpenseType: e.target.value })}
                    placeholder="Enter other expense type..."
                    className="mt-2 w-full h-8 px-2.5 rounded-lg border border-slate-300 bg-white text-xs text-slate-800 focus:outline-none focus:border-slate-800"
                  />
                )}
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Bill Date</label>
                  <input
                    type="date"
                    value={form.billDateIso || '2026-05-14'}
                    onChange={(e) => {
                      const val = e.target.value
                      if (!val) return
                      const [yyyy, mm, dd] = val.split('-')
                      const monthNames = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
                      const formatted = `${parseInt(dd, 10)} ${monthNames[parseInt(mm, 10) - 1]} ${yyyy}`
                      setForm({ ...form, billDate: formatted, billDateIso: val })
                    }}
                    className="w-full h-8 px-2.5 rounded-lg border border-slate-300 focus:border-slate-800 bg-white text-xs text-slate-800 cursor-pointer shadow-2xs focus:outline-none"
                    placeholder="e.g. 14 May 2026"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Claimed Amount (₹)</label>
                  <input
                    type="number"
                    min="0"
                    value={form.claimedAmount}
                    onChange={(e) => setForm({ ...form, claimedAmount: Number(e.target.value) })}
                    className="w-full h-8 px-2.5 rounded-lg border border-slate-300 font-mono font-bold"
                  />
                </div>
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">Payout In (Payroll Month)</label>
                <MonthYearPicker
                  month={form.payoutMonth}
                  year={form.payoutYear}
                  onChange={(m, y) =>
                    setForm({
                      ...form,
                      payoutMonth: m,
                      payoutYear: y,
                      payoutIn: `${m}'${String(y).slice(-2)}`,
                    })
                  }
                  placeholder="Choose a month"
                />
              </div>

              <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-100">
                <button
                  type="button"
                  onClick={() => setShowModal(false)}
                  className="px-3.5 py-1.5 font-semibold text-slate-700 bg-slate-100 hover:bg-slate-200 rounded-lg cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="px-4 py-1.5 font-bold text-white bg-rose-600 hover:bg-rose-700 rounded-lg cursor-pointer shadow-xs"
                >
                  {editingId ? 'Save Changes' : 'Submit Claim'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ── Modal: View Receipt Preview ── */}
      {viewingReceipt && (
        <div className="fixed inset-0 bg-slate-900/50 backdrop-blur-xs flex items-center justify-center p-4 z-50">
          <div className="bg-white rounded-2xl border border-slate-200 shadow-2xl w-full max-w-lg p-5 flex flex-col gap-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <div>
                <h3 className="text-sm font-bold text-slate-900">Receipt Voucher Preview</h3>
                <span className="text-[11px] text-slate-500 font-mono">
                  {viewingReceipt.claimId} • {viewingReceipt.name} ({viewingReceipt.empCode})
                </span>
              </div>
              <button
                type="button"
                onClick={() => setViewingReceipt(null)}
                className="text-slate-400 hover:text-slate-700 cursor-pointer text-base"
              >
                ✕
              </button>
            </div>

            <div className="p-4 bg-slate-50 border border-slate-200 rounded-xl flex flex-col gap-3">
              <div className="flex items-center justify-between text-xs border-b border-slate-200 pb-2">
                <span className="text-slate-500">Expense Category:</span>
                <span className="font-bold text-slate-800">{viewingReceipt.expenseType}</span>
              </div>
              <div className="flex items-center justify-between text-xs border-b border-slate-200 pb-2">
                <span className="text-slate-500">Bill Date:</span>
                <span className="font-semibold text-slate-800">{viewingReceipt.billDate}</span>
              </div>
              <div className="flex items-center justify-between text-xs border-b border-slate-200 pb-2">
                <span className="text-slate-500">Claim Amount:</span>
                <span className="font-mono font-bold text-blue-700 text-sm">
                  ₹{viewingReceipt.claimedAmount.toLocaleString('en-IN')}
                </span>
              </div>
              <div className="flex items-center justify-between text-xs border-b border-slate-200 pb-2">
                <span className="text-slate-500">Payout Cycle:</span>
                <span className="font-semibold text-slate-800">{viewingReceipt.payoutIn}</span>
              </div>
              <div className="flex items-center justify-between text-xs">
                <span className="text-slate-500">Attached File:</span>
                <span className="font-mono text-[11px] text-slate-700 bg-white px-2 py-0.5 rounded border border-slate-200">
                  {viewingReceipt.receiptName}
                </span>
              </div>

              {/* Simulated Receipt Preview Box */}
              <div className="mt-2 h-44 bg-white border border-dashed border-slate-300 rounded-lg flex flex-col items-center justify-center p-4 text-center">
                <span className="material-symbols-outlined text-[40px] text-slate-400 mb-1">
                  receipt_long
                </span>
                <span className="text-xs font-bold text-slate-700">{viewingReceipt.receiptName}</span>
                <span className="text-[11px] text-slate-400 mt-0.5">
                  Verified Electronic Tax Receipt • Autoriders Chauffeur Services
                </span>
                <span className="mt-2 text-[10px] font-semibold text-emerald-700 bg-emerald-50 px-2.5 py-0.5 rounded-full border border-emerald-200">
                  Audit Verified
                </span>
              </div>
            </div>

            <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-100">
              <button
                type="button"
                onClick={() => setViewingReceipt(null)}
                className="px-4 py-1.5 text-xs font-semibold text-slate-700 bg-slate-100 hover:bg-slate-200 rounded-lg cursor-pointer"
              >
                Close Preview
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
