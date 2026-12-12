import { useEffect, useState } from 'react'
import { apiClient } from '../../api/client'
import { STEADY_DRIVERS } from '../../data/payrollData'
import { useToast } from '../../components/common/Toast'
import { ShowHelpButton, PageHelpBanner } from '../../components/common/PageHelpBanner'
import { PayrollRefreshButton } from '../../components/common/PayrollRefreshButton'
import { PayrollSuperAdminFilters } from '../../components/payroll/PayrollSuperAdminFilters'

export interface LoanRecord {
  id: string
  empCode: string
  name: string
  principal: number
  interestRate: number
  installments: number
  monthlyEMI: number
  repaid: number
  balance: number
  granter1: string
  granter2: string
  status: 'Active' | 'Closed'
}

export default function PayrollInputsLoanPage() {
  const { showToast } = useToast()
  const [showHelp, setShowHelp] = useState(false)
  const [selectedBranch, setSelectedBranch] = useState('All Branches')
  const [selectedCategory, setSelectedCategory] = useState('All Categories')
  const [search, setSearch] = useState('')

  const [loans, setLoans] = useState<LoanRecord[]>([])

  // Create Loan Modal
  const [showModal, setShowModal] = useState(false)
  const [form, setForm] = useState({
    empCode: STEADY_DRIVERS[0]?.empCode || '',
    principal: 25000,
    interestRate: 6,
    installments: 10,
    granter1: '',
    granter2: '',
  })

  // Edit Loan Modal
  const [editingLoan, setEditingLoan] = useState<LoanRecord | null>(null)

  useEffect(() => {
    apiClient
      .get('/v1/admin/payroll/loans')
      .then((res: { data: any[] }) => {
        if (Array.isArray(res.data) && res.data.length > 0) {
          setLoans(
            res.data.map((l: any) => ({
              id: l.loan_code || String(l.id),
              empCode: String(l.driver_id),
              name: l.driver_name || 'Driver',
              principal: Number(l.principal || 0),
              interestRate: Number(l.interest_rate || 0),
              installments: Number(l.installments || 1),
              monthlyEMI: Number(l.monthly_emi || 0),
              repaid: Number(l.repaid_amount || 0),
              balance: Number(l.balance || 0),
              granter1: '',
              granter2: '',
              status: l.status === 'CLOSED' ? 'Closed' : 'Active',
            }))
          )
        }
      })
      .catch(() => {
        // Keep local data when backend is unavailable
      })
  }, [])

  const computeEmiAndTotal = (principal: number, interestRate: number, installments: number) => {
    const n = Math.max(1, installments || 1)
    const totalInterest = Math.round(principal * (interestRate / 100) * (n / 12))
    const totalPayable = principal + totalInterest
    const emi = Math.round(totalPayable / n)
    return { emi, totalPayable }
  }

  // Auto calculate monthly EMI (includes interestRate)
  const { emi: computedMonthlyEMI, totalPayable: computedTotalPayable } = computeEmiAndTotal(
    form.principal,
    form.interestRate,
    form.installments
  )

  const handleCreateLoan = (e: React.FormEvent) => {
    e.preventDefault()
    const driver = STEADY_DRIVERS.find((d) => d.empCode === form.empCode) || STEADY_DRIVERS[0]

    const newId = `LN-${loans.length + 101}`
    const newLoan: LoanRecord = {
      id: newId,
      empCode: driver.empCode,
      name: driver.name,
      principal: form.principal,
      interestRate: form.interestRate,
      installments: form.installments,
      monthlyEMI: computedMonthlyEMI,
      repaid: 0,
      balance: computedTotalPayable,
      granter1: form.granter1.trim(),
      granter2: form.granter2.trim(),
      status: 'Active',
    }

    setLoans([newLoan, ...loans])
    setForm({ ...form, granter1: '', granter2: '' })
    setShowModal(false)
    showToast(`Loan issued for ${driver.name}. EMI: ₹${computedMonthlyEMI}/mo`, 'success')
  }

  const handleEditLoan = (loan: LoanRecord) => {
    setEditingLoan({ ...loan })
  }

  const handleSaveEditedLoan = (e: React.FormEvent) => {
    e.preventDefault()
    if (!editingLoan) return

    const { emi, totalPayable } = computeEmiAndTotal(
      editingLoan.principal,
      editingLoan.interestRate,
      editingLoan.installments
    )
    const balance = Math.max(0, Math.round(totalPayable - editingLoan.repaid))

    const updated: LoanRecord = {
      ...editingLoan,
      monthlyEMI: emi,
      balance,
      status: balance <= 0 ? 'Closed' : editingLoan.status,
    }

    setLoans((prev) => prev.map((l) => (l.id === editingLoan.id ? updated : l)))
    setEditingLoan(null)
    showToast(`Loan ${editingLoan.id} updated successfully`, 'success')
  }

  const handleDeleteLoan = (loanId: string) => {
    setLoans((prev) => prev.filter((l) => l.id !== loanId))
    showToast(`Loan ${loanId} deleted`, 'info')
  }

  const filteredLoans = loans.filter((ln) => {
    const driver = STEADY_DRIVERS.find((d) => d.empCode === ln.empCode)
    const matchesSearch =
      ln.name.toLowerCase().includes(search.toLowerCase()) ||
      ln.empCode.toLowerCase().includes(search.toLowerCase()) ||
      ln.id.toLowerCase().includes(search.toLowerCase())
    const matchesBranch =
      selectedBranch === 'All Branches' ||
      (driver && driver.branch.toLowerCase() === selectedBranch.toLowerCase())
    const matchesCategory =
      selectedCategory === 'All Categories' ||
      (driver && driver.category.toLowerCase() === selectedCategory.toLowerCase())
    return matchesSearch && matchesBranch && matchesCategory
  })

  return (
    <div className="flex-1 flex flex-col min-h-[calc(100vh-3.75rem)] bg-white font-sans">
      {/* ── Top Bar ── */}
      <div className="shrink-0 bg-white border-b border-slate-200 px-3 sm:px-6 py-2.5 shadow-2xs z-30 flex items-center justify-between">
        <div className="flex items-center gap-1.5 text-xs select-none">
          <span className="font-medium text-slate-500">Payroll</span>
          <span className="text-slate-300">/</span>
          <span className="font-medium text-slate-500">Payroll Inputs</span>
          <span className="text-slate-300">/</span>
          <span className="font-bold text-slate-900">Loan</span>
        </div>

        <div className="flex items-center gap-3">
          <div className="text-xs text-slate-500">
            Showing <strong>{filteredLoans.length}</strong> loans
          </div>
          <button
            type="button"
            onClick={() => setShowModal(true)}
            className="h-7.5 px-3 py-1 text-xs font-bold text-white bg-rose-600 hover:bg-rose-700 rounded-lg shadow-2xs transition-colors cursor-pointer flex items-center gap-1"
          >
            <span className="material-symbols-outlined text-[15px]">add</span>
            <span>Create Loan</span>
          </button>
          <PayrollRefreshButton label="Loans refreshed" />
          <ShowHelpButton isOpen={showHelp} onToggle={() => setShowHelp((prev) => !prev)} />
        </div>
      </div>

      {/* Page Help Description */}
      <PageHelpBanner isOpen={showHelp}>
        On the <strong className="font-semibold text-slate-800">Loan</strong> page, manage chauffeur employee loans and salary advances. Create loan schedules, monitor interest rates, track monthly EMI deductions, repaid amounts, and outstanding balances.
      </PageHelpBanner>

      {/* ── Super Admin Branch & Category Filters + Search ── */}
      <PayrollSuperAdminFilters
        selectedBranch={selectedBranch}
        onBranchChange={setSelectedBranch}
        selectedCategory={selectedCategory}
        onCategoryChange={setSelectedCategory}
        search={search}
        onSearchChange={setSearch}
        searchPlaceholder="Search by loan ID, driver name, code..."
      />

      {/* ── Full-Width Edge-to-Edge Fluid Table matching Salary Theme ── */}
      <div className="flex-1 flex flex-col bg-white overflow-hidden">
        <div className="flex-1 overflow-auto">
          <table className="w-full text-left border-collapse min-w-[950px]">
            <thead>
              <tr className="bg-[#eef2f6] border-b border-slate-300 text-xs font-semibold text-slate-700 select-none sticky top-0 z-20">
                <th className="bg-[#eef2f6] py-3 px-4 w-28 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-between gap-1">
                    <span>Loan ID</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="bg-[#eef2f6] py-3 px-4 w-36 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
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
                <th className="bg-[#eef2f6] py-3 px-4 text-right w-32 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-end gap-1">
                    <span>Principal</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="bg-[#eef2f6] py-3 px-4 text-center w-32 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-center gap-1">
                    <span>Installments</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="bg-[#eef2f6] py-3 px-4 text-right w-32 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-end gap-1">
                    <span>Monthly EMI</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="bg-[#eef2f6] py-3 px-4 text-right w-32 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-end gap-1">
                    <span>Repaid</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="bg-[#eef2f6] py-3 px-4 text-right w-32 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-end gap-1">
                    <span>Balance</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="bg-[#eef2f6] py-3 px-4 text-center w-28 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-center gap-1">
                    <span>Status</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="bg-[#eef2f6] py-3 px-4 w-36 border-r border-slate-300/80">Granter</th>
                <th className="bg-[#eef2f6] py-3 px-4 text-right w-28">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-xs">
              {filteredLoans.map((ln) => (
                <tr key={ln.id} className="hover:bg-slate-50/80 transition-colors">
                  <td className="py-3.5 px-4 font-mono font-semibold text-slate-800 border-r border-slate-100">{ln.id}</td>
                  <td className="py-3.5 px-4 font-mono font-bold text-slate-800 border-r border-slate-100">{ln.empCode}</td>
                  <td className="py-3.5 px-4 font-semibold text-slate-900 border-r border-slate-100">{ln.name}</td>
                  <td className="py-3.5 px-4 text-right font-mono text-slate-800 border-r border-slate-100">
                    ₹{ln.principal.toLocaleString('en-IN')}
                  </td>
                  <td className="py-3.5 px-4 text-center font-mono text-slate-600 border-r border-slate-100">
                    {ln.installments} mo
                  </td>
                  <td className="py-3.5 px-4 text-right font-mono text-slate-800 border-r border-slate-100">
                    ₹{ln.monthlyEMI.toLocaleString('en-IN')}
                  </td>
                  <td className="py-3.5 px-4 text-right font-mono text-slate-800 border-r border-slate-100">
                    ₹{ln.repaid.toLocaleString('en-IN')}
                  </td>
                  <td className="py-3.5 px-4 text-right font-mono text-slate-800 border-r border-slate-100">
                    ₹{ln.balance.toLocaleString('en-IN')}
                  </td>
                  <td className="py-3.5 px-4 text-center border-r border-slate-100">
                    <span
                      className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                        ln.status === 'Active'
                          ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                          : 'bg-slate-100 text-slate-500'
                      }`}
                    >
                      {ln.status}
                    </span>
                  </td>
                  <td className="py-2.5 px-4 border-r border-slate-100">
                    <div className="flex flex-col gap-1.5 min-w-[110px]">
                      <span className="block border-b border-slate-300 text-[11px] text-slate-700 min-h-[16px] leading-4">
                        {ln.granter1 || '\u00A0'}
                      </span>
                      <span className="block border-b border-slate-300 text-[11px] text-slate-700 min-h-[16px] leading-4">
                        {ln.granter2 || '\u00A0'}
                      </span>
                    </div>
                  </td>
                  <td className="py-3.5 px-4 text-right">
                    <div className="flex items-center justify-end gap-1">
                      <button
                        type="button"
                        onClick={() => handleEditLoan(ln)}
                        title="Edit Loan"
                        className="p-1 rounded text-slate-500 hover:text-blue-600 hover:bg-blue-50 transition-colors cursor-pointer"
                      >
                        <span className="material-symbols-outlined text-[16px]">edit</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDeleteLoan(ln.id)}
                        title="Delete Loan"
                        className="p-1 rounded text-slate-500 hover:text-rose-600 hover:bg-rose-50 transition-colors cursor-pointer"
                      >
                        <span className="material-symbols-outlined text-[16px]">delete</span>
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* ── Modal: Create Loan ── */}
      {showModal && (
        <div className="fixed inset-0 bg-slate-900/40 backdrop-blur-xs flex items-center justify-center p-4 z-50">
          <div className="bg-white rounded-2xl border border-slate-200 shadow-2xl w-full max-w-md p-5 flex flex-col gap-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <h3 className="text-sm font-bold text-slate-900">Create Employee Loan</h3>
              <button
                type="button"
                onClick={() => setShowModal(false)}
                className="text-slate-400 hover:text-slate-700 cursor-pointer"
              >
                ✕
              </button>
            </div>

            <form onSubmit={handleCreateLoan} className="flex flex-col gap-3 text-xs">
              {/* Select Driver Dropdown: Driver ID removed */}
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Select Driver</label>
                <select
                  value={form.empCode}
                  onChange={(e) => setForm({ ...form, empCode: e.target.value })}
                  className="w-full h-8 px-2.5 rounded-lg border border-slate-200 bg-white"
                >
                  {STEADY_DRIVERS.map((d) => (
                    <option key={d.empCode} value={d.empCode}>
                      {d.name}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">Principal Amount (₹)</label>
                <input
                  type="number"
                  min="1000"
                  step="500"
                  value={form.principal}
                  onChange={(e) => setForm({ ...form, principal: Number(e.target.value) })}
                  className="w-full h-8 px-2.5 rounded-lg border border-slate-200 font-mono"
                />
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">Installments (Months)</label>
                <input
                  type="number"
                  min="1"
                  max="60"
                  value={form.installments}
                  onChange={(e) => setForm({ ...form, installments: Number(e.target.value) })}
                  className="w-full h-8 px-2.5 rounded-lg border border-slate-200 font-mono"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Granter 1</label>
                  <input
                    type="text"
                    value={form.granter1}
                    onChange={(e) => setForm({ ...form, granter1: e.target.value })}
                    placeholder="Enter Granter 1"
                    className="w-full h-8 px-1 border-b border-slate-300 focus:border-slate-800 focus:outline-none bg-transparent text-xs text-slate-800"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Granter 2</label>
                  <input
                    type="text"
                    value={form.granter2}
                    onChange={(e) => setForm({ ...form, granter2: e.target.value })}
                    placeholder="Enter Granter 2"
                    className="w-full h-8 px-1 border-b border-slate-300 focus:border-slate-800 focus:outline-none bg-transparent text-xs text-slate-800"
                  />
                </div>
              </div>

              {/* Deduction calculation box */}
              <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 flex items-center justify-between">
                <div>
                  <span className="text-rose-900 font-semibold block">Automatic Monthly Deduction:</span>
                </div>
                <span className="font-bold font-mono text-rose-900 text-base">
                  ₹{computedMonthlyEMI.toLocaleString('en-IN')}/mo
                </span>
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
                  Confirm Loan
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ── Modal: Edit Loan ── */}
      {editingLoan && (
        <div className="fixed inset-0 bg-slate-900/40 backdrop-blur-xs flex items-center justify-center p-4 z-50">
          <div className="bg-white rounded-2xl border border-slate-200 shadow-2xl w-full max-w-md p-5 flex flex-col gap-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <div>
                <h3 className="text-sm font-bold text-slate-900">Edit Employee Loan</h3>
                <span className="text-xs text-slate-500">
                  {editingLoan.name} • {editingLoan.id}
                </span>
              </div>
              <button
                type="button"
                onClick={() => setEditingLoan(null)}
                className="text-slate-400 hover:text-slate-700 cursor-pointer"
              >
                ✕
              </button>
            </div>

            <form onSubmit={handleSaveEditedLoan} className="flex flex-col gap-3 text-xs">
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Principal Amount (₹)</label>
                <input
                  type="number"
                  min="1000"
                  step="500"
                  value={editingLoan.principal}
                  onChange={(e) => setEditingLoan({ ...editingLoan, principal: Number(e.target.value) })}
                  className="w-full h-8 px-2.5 rounded-lg border border-slate-200 font-mono"
                />
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">Installments (Months)</label>
                <input
                  type="number"
                  min="1"
                  max="60"
                  value={editingLoan.installments}
                  onChange={(e) => setEditingLoan({ ...editingLoan, installments: Number(e.target.value) })}
                  className="w-full h-8 px-2.5 rounded-lg border border-slate-200 font-mono"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Repaid Amount (₹)</label>
                  <input
                    type="number"
                    min="0"
                    value={editingLoan.repaid}
                    onChange={(e) => setEditingLoan({ ...editingLoan, repaid: Number(e.target.value) })}
                    className="w-full h-8 px-2.5 rounded-lg border border-slate-200 font-mono"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Status</label>
                  <select
                    value={editingLoan.status}
                    onChange={(e) => setEditingLoan({ ...editingLoan, status: e.target.value as 'Active' | 'Closed' })}
                    className="w-full h-8 px-2.5 rounded-lg border border-slate-200 bg-white"
                  >
                    <option value="Active">Active</option>
                    <option value="Closed">Closed</option>
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Granter 1</label>
                  <input
                    type="text"
                    value={editingLoan.granter1}
                    onChange={(e) => setEditingLoan({ ...editingLoan, granter1: e.target.value })}
                    placeholder="Enter Granter 1"
                    className="w-full h-8 px-1 border-b border-slate-300 focus:border-slate-800 focus:outline-none bg-transparent text-xs text-slate-800"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Granter 2</label>
                  <input
                    type="text"
                    value={editingLoan.granter2}
                    onChange={(e) => setEditingLoan({ ...editingLoan, granter2: e.target.value })}
                    placeholder="Enter Granter 2"
                    className="w-full h-8 px-1 border-b border-slate-300 focus:border-slate-800 focus:outline-none bg-transparent text-xs text-slate-800"
                  />
                </div>
              </div>

              <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-100">
                <button
                  type="button"
                  onClick={() => setEditingLoan(null)}
                  className="px-3.5 py-1.5 font-semibold text-slate-700 bg-slate-100 hover:bg-slate-200 rounded-lg cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="px-4 py-1.5 font-bold text-white bg-rose-600 hover:bg-rose-700 rounded-lg cursor-pointer shadow-xs"
                >
                  Save Changes
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}
