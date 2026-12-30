import { useCallback, useEffect, useMemo, useState } from 'react'
import { apiClient } from '../../api/client'
import { useAuth } from '../../auth/AuthContext'
import { can } from '../../auth/rbac'
import { useScopedBranchesAndCategories } from '../../hooks/useScopedBranchesAndCategories'
import { useToast } from '../../components/common/Toast'
import { PageHelpBanner } from '../../components/common/PageHelpBanner'
import { PageTopBar, PageFilterBar } from '../../components/common/PageChrome'
import { SearchableDriverSelect } from '../../components/common/SearchableDriverSelect'
import { MonthPicker } from '../../components/common/UnifiedCalendars'
import { getTodayIst } from '../../utils/dateUtils'

export interface LoanRecord {
  id: number
  loanCode: string
  driverId: number
  empCode: string
  name: string
  branchId: number | null
  branchName: string
  categoryId: number | null
  categoryName: string
  principal: number
  interestRate: number
  installments: number
  monthlyEMI: number
  repaid: number
  balance: number
  granter1Id: number | null
  granter1Name: string
  granter2Id: number | null
  granter2Name: string
  status: 'Active' | 'Closed'
  disbursedAt: string
}

interface DriverOption {
  driver_id: number
  emp_code: string
  name: string
}

function mapApiLoan(l: any): LoanRecord {
  return {
    id: Number(l.id),
    loanCode: l.loan_code || `LN-${l.id}`,
    driverId: Number(l.driver_id),
    empCode: `DRV-${l.driver_id}`,
    name: l.driver_name || 'Driver',
    branchId: l.branch_id ?? null,
    branchName: l.branch_name || '',
    categoryId: l.category_id ?? null,
    categoryName: l.category_name || '',
    principal: Number(l.principal ?? 0),
    interestRate: Number(l.interest_rate ?? 0),
    installments: Number(l.installments ?? 1),
    monthlyEMI: Number(l.monthly_emi ?? 0),
    repaid: Number(l.repaid_amount ?? 0),
    balance: Number(l.balance_amount ?? 0),
    granter1Id: l.granter_1_driver_id ?? null,
    granter1Name: l.granter_1_name || '',
    granter2Id: l.granter_2_driver_id ?? null,
    granter2Name: l.granter_2_name || '',
    status: String(l.status).toUpperCase() === 'CLOSED' ? 'Closed' : 'Active',
    disbursedAt: l.disbursed_at || '',
  }
}

export default function PayrollInputsLoanPage() {
  const { user } = useAuth()
  const { showToast } = useToast()
  const canEdit = can(user, 'edit', 'payroll')

  const {
    branches,
    filteredCategories,
    selectedBranch,
    setSelectedBranch,
    selectedCategory,
    setSelectedCategory,
    isBranchLocked,
    isCategoryLocked,
  } = useScopedBranchesAndCategories()

  const [showHelp, setShowHelp] = useState(false)
  const [search, setSearch] = useState('')
  const [loans, setLoans] = useState<LoanRecord[]>([])
  const [driverOptions, setDriverOptions] = useState<DriverOption[]>([])
  const [loading, setLoading] = useState(true)
  const [submitting, setSubmitting] = useState(false)

  // Create Loan Modal
  const [showModal, setShowModal] = useState(false)
  const [form, setForm] = useState({
    driverId: '',
    principal: '',
    interestRate: '',
    installments: '',
    startMonth: getTodayIst().slice(0, 7),
    granter1Id: '',
    granter2Id: '',
  })

  // Edit Loan Modal
  const [editingLoan, setEditingLoan] = useState<LoanRecord | null>(null)
  // Skip/Pause Month Modal
  const [skippingLoan, setSkippingLoan] = useState<LoanRecord | null>(null)
  const [skipMonth, setSkipMonth] = useState(() => getTodayIst().slice(0, 7))
  const [skipSubmitting, setSkipSubmitting] = useState(false)

  const fetchLoansAndDrivers = useCallback(async () => {
    setLoading(true)
    try {
      const [loanRes, drvRes] = await Promise.all([
        apiClient.get<any[]>('/v1/admin/payroll/loans'),
        apiClient.get<{ items: DriverOption[] }>('/v1/admin/payroll/salaries'),
      ])
      setLoans(Array.isArray(loanRes.data) ? loanRes.data.map(mapApiLoan) : [])
      const drvList = Array.isArray(drvRes.data?.items) ? drvRes.data.items : []
      setDriverOptions(drvList)
      setForm((prev) => ({
        ...prev,
        driverId: prev.driverId || (drvList[0] ? String(drvList[0].driver_id) : ''),
      }))
    } catch {
      showToast('Failed to load loan records', 'error')
      setLoans([])
    } finally {
      setLoading(false)
    }
  }, [showToast])

  useEffect(() => {
    void fetchLoansAndDrivers()
  }, [fetchLoansAndDrivers])

  const computeEmiAndTotal = (principal: number, interestRate: number, installments: number) => {
    const p = Math.max(0, Number(principal) || 0)
    const n = Math.max(1, Math.floor(Number(installments) || 1))
    const annualRate = Math.max(0, Number(interestRate) || 0)
    if (annualRate === 0) {
      const emi = Math.round((p / n) * 100) / 100
      return { emi, totalPayable: Math.round(p * 100) / 100 }
    }
    const r = annualRate / 100 / 12
    const factor = Math.pow(1 + r, n)
    const emi = Math.round(((p * r * factor) / (factor - 1)) * 100) / 100
    let rem = p
    let totalPayable = 0
    for (let i = 1; i <= n; i++) {
      const iComp = Math.round(rem * r * 100) / 100
      const pComp = i === n ? Math.round(rem * 100) / 100 : Math.round((emi - iComp) * 100) / 100
      rem = Math.max(0, Math.round((rem - pComp) * 100) / 100)
      totalPayable = Math.round((totalPayable + pComp + iComp) * 100) / 100
    }
    return { emi, totalPayable }
  }

  const { emi: computedMonthlyEMI, totalPayable: computedTotalPayable } = computeEmiAndTotal(
    Number(form.principal) || 0,
    Number(form.interestRate) || 0,
    Number(form.installments) || 1
  )

  const handleCreateLoan = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!form.driverId) {
      showToast('Please select a driver', 'error')
      return
    }
    const principalNum = Number(form.principal)
    const rateNum = form.interestRate === '' ? 0 : Number(form.interestRate)
    const monthsNum = Number(form.installments)
    if (!principalNum || principalNum < 100 || rateNum < 0 || !monthsNum || monthsNum < 1) {
      showToast('Enter valid Principal (>= ₹100), Interest % (>= 0), and Months (>= 1)', 'error')
      return
    }
    setSubmitting(true)
    try {
      const res = await apiClient.post('/v1/admin/payroll/loans', {
        driver_id: Number(form.driverId),
        principal: principalNum,
        interest_rate: rateNum,
        installments: monthsNum,
        start_pay_month: Number(form.startMonth.replace('-', '')),
        granter_1_driver_id: form.granter1Id ? Number(form.granter1Id) : null,
        granter_2_driver_id: form.granter2Id ? Number(form.granter2Id) : null,
      })
      const created = mapApiLoan(res.data)
      setLoans((prev) => [created, ...prev])
      setForm((prev) => ({
        ...prev,
        principal: '',
        interestRate: '',
        installments: '',
        granter1Id: '',
        granter2Id: '',
      }))
      setShowModal(false)
      showToast(
        `Loan ${created.loanCode} issued for ${created.name}. EMI: ₹${created.monthlyEMI.toLocaleString('en-IN')}/mo`,
        'success'
      )
    } catch (err: any) {
      showToast(err?.response?.data?.detail || 'Failed to create loan', 'error')
    } finally {
      setSubmitting(false)
    }
  }

  const handleSaveEditedLoan = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!editingLoan) return
    setSubmitting(true)
    try {
      const payload: Record<string, any> = {
        granter_1_driver_id: editingLoan.granter1Id || null,
        granter_2_driver_id: editingLoan.granter2Id || null,
        status: editingLoan.status === 'Closed' ? 'CLOSED' : 'ACTIVE',
      }
      if (editingLoan.repaid === 0) {
        payload.principal = editingLoan.principal
        payload.interest_rate = editingLoan.interestRate
        payload.installments = editingLoan.installments
      }
      const res = await apiClient.patch(`/v1/admin/payroll/loans/${editingLoan.id}`, payload)
      const updated = mapApiLoan(res.data)
      setLoans((prev) => prev.map((l) => (l.id === updated.id ? updated : l)))
      setEditingLoan(null)
      showToast(`Loan ${updated.loanCode} updated`, 'success')
    } catch (err: any) {
      showToast(err?.response?.data?.detail || 'Failed to update loan', 'error')
    } finally {
      setSubmitting(false)
    }
  }

  const handleDeleteLoan = async (loan: LoanRecord) => {
    if (!window.confirm(`Delete loan ${loan.loanCode} for ${loan.name}?`)) return
    try {
      await apiClient.delete(`/v1/admin/payroll/loans/${loan.id}`)
      setLoans((prev) => prev.filter((l) => l.id !== loan.id))
      showToast(`Deleted loan ${loan.loanCode}`, 'info')
    } catch (err: any) {
      showToast(err?.response?.data?.detail || 'Cannot delete loan', 'error')
    }
  }

  const filteredLoans = useMemo(() => {
    const q = search.trim().toLowerCase()
    return loans.filter((l) => {
      if (selectedBranch !== 'All' && String(l.branchId ?? '') !== selectedBranch) return false
      if (selectedCategory !== 'All' && String(l.categoryId ?? '') !== selectedCategory) return false
      if (q) {
        const hit =
          l.loanCode.toLowerCase().includes(q) ||
          l.name.toLowerCase().includes(q) ||
          l.empCode.toLowerCase().includes(q) ||
          l.granter1Name.toLowerCase().includes(q) ||
          l.granter2Name.toLowerCase().includes(q)
        if (!hit) return false
      }
      return true
    })
  }, [loans, selectedBranch, selectedCategory, search])

  return (
    <div className="flex-1 flex flex-col min-h-[calc(100vh-3.75rem)] bg-white font-['Inter',sans-serif]">
      <PageTopBar
        breadcrumbs={['Payroll', 'Payroll Inputs', 'Loan']}
        countText={
          <>
            Showing <strong className="text-slate-800">{filteredLoans.length}</strong> loans
          </>
        }
        onRefresh={() => void fetchLoansAndDrivers()}
        refreshing={loading}
        showHelp={showHelp}
        onToggleHelp={() => setShowHelp((prev) => !prev)}
        actions={
          canEdit && (
            <button
              type="button"
              onClick={() => setShowModal(true)}
              className="h-9 px-4 text-[13px] font-semibold text-white bg-[#e11d48] hover:bg-[#be123c] rounded-[6px] transition-colors flex items-center gap-1.5 cursor-pointer"
            >
              <span className="material-symbols-outlined text-[16px]">add</span>
              <span>Create Loan</span>
            </button>
          )
        }
      />

      <PageHelpBanner isOpen={showHelp} onClose={() => setShowHelp(false)}>
        <p className="font-semibold text-slate-800 mb-1">Driver Loans &amp; EMI Schedule</p>
        <p>
          Issue chauffeur loans with automatic EMI schedule generation in PostgreSQL (`driver_loans` &amp; `loan_repayment_schedule`). Loans with existing repayments cannot have their principal or terms overwritten.
        </p>
      </PageHelpBanner>

      <PageFilterBar
        search={search}
        onSearchChange={setSearch}
        searchPlaceholder="Search by loan ID, driver name, granter..."
        branches={branches}
        selectedBranch={selectedBranch}
        onBranchChange={setSelectedBranch}
        isBranchLocked={isBranchLocked}
        categories={filteredCategories}
        selectedCategory={selectedCategory}
        onCategoryChange={setSelectedCategory}
        isCategoryLocked={isCategoryLocked}
      />

      <div className="flex-1 flex flex-col bg-white overflow-hidden">
        <div className="flex-1 overflow-auto">
          <table className="w-full text-left border-collapse min-w-[980px]">
            <thead>
              <tr className="bg-[#eef2f6] border-b border-slate-300 text-[12px] font-semibold text-slate-700 select-none sticky top-0 z-20">
                <th className="py-3 px-4 border-r border-slate-300/80">Loan ID</th>
                <th className="py-3 px-4 border-r border-slate-300/80">Driver ID</th>
                <th className="py-3 px-4 border-r border-slate-300/80">Name</th>
                <th className="py-3 px-4 text-right border-r border-slate-300/80">Principal</th>
                <th className="py-3 px-4 text-center border-r border-slate-300/80">Installments</th>
                <th className="py-3 px-4 text-right border-r border-slate-300/80">Monthly EMI</th>
                <th className="py-3 px-4 text-right border-r border-slate-300/80">Repaid</th>
                <th className="py-3 px-4 text-right border-r border-slate-300/80">Balance</th>
                <th className="py-3 px-4 text-center border-r border-slate-300/80">Status</th>
                <th className="py-3 px-4 border-r border-slate-300/80">Granter</th>
                {canEdit && <th className="py-3 px-4 text-center">Actions</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 text-[13px] text-slate-800">
              {loading ? (
                <tr>
                  <td colSpan={canEdit ? 11 : 10} className="py-12 text-center text-slate-500">
                    Loading loans...
                  </td>
                </tr>
              ) : filteredLoans.length === 0 ? (
                <tr>
                  <td colSpan={canEdit ? 11 : 10} className="py-12 text-center text-slate-500">
                    No loan records found.
                  </td>
                </tr>
              ) : (
                filteredLoans.map((l) => (
                  <tr key={l.id} className="hover:bg-slate-50/80 transition-colors">
                    <td className="py-2.5 px-4 border-r border-slate-200/80 font-mono text-[12px] font-semibold text-slate-700">
                      {l.loanCode}
                    </td>
                    <td className="py-2.5 px-4 border-r border-slate-200/80 font-mono text-[12px] text-slate-600">
                      {l.empCode}
                    </td>
                    <td className="py-2.5 px-4 border-r border-slate-200/80 font-semibold text-slate-900">
                      {l.name}
                    </td>
                    <td className="py-2.5 px-4 border-r border-slate-200/80 text-right tabular-nums">
                      ₹{l.principal.toLocaleString('en-IN')}
                    </td>
                    <td className="py-2.5 px-4 border-r border-slate-200/80 text-center tabular-nums">
                      {l.installments} mo
                    </td>
                    <td className="py-2.5 px-4 border-r border-slate-200/80 text-right tabular-nums font-medium">
                      ₹{l.monthlyEMI.toLocaleString('en-IN')}
                    </td>
                    <td className="py-2.5 px-4 border-r border-slate-200/80 text-right tabular-nums text-emerald-700">
                      ₹{l.repaid.toLocaleString('en-IN')}
                    </td>
                    <td className="py-2.5 px-4 border-r border-slate-200/80 text-right tabular-nums font-semibold text-slate-900">
                      ₹{l.balance.toLocaleString('en-IN')}
                    </td>
                    <td className="py-2.5 px-4 border-r border-slate-200/80 text-center">
                      <span
                        className={`inline-flex px-2 py-0.5 text-[11px] font-semibold rounded-[6px] border ${
                          l.status === 'Active'
                            ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                            : 'bg-slate-100 text-slate-600 border-slate-200'
                        }`}
                      >
                        {l.status}
                      </span>
                    </td>
                    <td className="py-2.5 px-4 border-r border-slate-200/80 text-[12px] text-slate-600">
                      {[l.granter1Name, l.granter2Name].filter(Boolean).join(', ') || '—'}
                    </td>
                    {canEdit && (
                      <td className="py-2.5 px-4 text-center">
                        <div className="flex items-center justify-center gap-1.5">
                          {l.status === 'Active' && (
                            <button
                              type="button"
                              onClick={() => {
                                setSkippingLoan(l)
                                setSkipMonth(getTodayIst().slice(0, 7))
                              }}
                              title="Skip / Resume month EMI"
                              className="p-1.5 text-slate-500 hover:text-amber-700 hover:bg-amber-50 rounded-[6px] cursor-pointer"
                            >
                              <span className="material-symbols-outlined text-[16px]">pause_circle</span>
                            </button>
                          )}
                          <button
                            type="button"
                            onClick={() => setEditingLoan({ ...l })}
                            title="Edit loan"
                            className="p-1.5 text-slate-500 hover:text-slate-900 hover:bg-slate-100 rounded-[6px] cursor-pointer"
                          >
                            <span className="material-symbols-outlined text-[16px]">edit</span>
                          </button>
                          <button
                            type="button"
                            onClick={() => void handleDeleteLoan(l)}
                            title="Delete loan"
                            className="p-1.5 text-slate-500 hover:text-rose-600 hover:bg-rose-50 rounded-[6px] cursor-pointer"
                          >
                            <span className="material-symbols-outlined text-[16px]">delete</span>
                          </button>
                        </div>
                      </td>
                    )}
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Create Loan Modal */}
      {showModal && (
        <div className="fixed inset-0 bg-slate-900/40 z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-[8px] border border-slate-200 shadow-xl w-full max-w-md overflow-hidden">
            <div className="px-5 py-3.5 border-b border-slate-200 flex items-center justify-between">
              <h3 className="text-[15px] font-semibold text-slate-900">Create Driver Loan</h3>
              <button
                type="button"
                onClick={() => setShowModal(false)}
                className="text-slate-400 hover:text-slate-700 cursor-pointer"
              >
                <span className="material-symbols-outlined text-[20px]">close</span>
              </button>
            </div>
            <form onSubmit={handleCreateLoan} className="p-5 space-y-3.5 text-[13px]">
              <div>
                <label className="block text-[12px] font-medium text-slate-600 mb-1">Driver</label>
                <SearchableDriverSelect
                  drivers={driverOptions}
                  value={form.driverId}
                  onChange={(id) =>
                    setForm((prev) => ({
                      ...prev,
                      driverId: id,
                      granter1Id: prev.granter1Id === id ? '' : prev.granter1Id,
                      granter2Id: prev.granter2Id === id ? '' : prev.granter2Id,
                    }))
                  }
                  placeholder="Type driver name or initials..."
                  required
                />
              </div>
              <div className="grid grid-cols-3 gap-2.5">
                <div>
                  <label className="block text-[12px] font-medium text-slate-600 mb-1">Principal (₹)</label>
                  <input
                    type="number"
                    min={100}
                    required
                    placeholder="e.g. 50000"
                    value={form.principal}
                    onChange={(e) => setForm({ ...form, principal: e.target.value })}
                    className="w-full h-9 px-3 border border-slate-300 rounded-[6px] text-[13px] focus:outline-none focus:border-rose-500"
                  />
                </div>
                <div>
                  <label className="block text-[12px] font-medium text-slate-600 mb-1">Interest %</label>
                  <input
                    type="number"
                    min={0}
                    step="0.5"
                    placeholder="e.g. 0"
                    value={form.interestRate}
                    onChange={(e) => setForm({ ...form, interestRate: e.target.value })}
                    className="w-full h-9 px-3 border border-slate-300 rounded-[6px] text-[13px] focus:outline-none focus:border-rose-500"
                  />
                </div>
                <div>
                  <label className="block text-[12px] font-medium text-slate-600 mb-1">Months</label>
                  <input
                    type="number"
                    min={1}
                    max={60}
                    required
                    placeholder="e.g. 12"
                    value={form.installments}
                    onChange={(e) => setForm({ ...form, installments: e.target.value })}
                    className="w-full h-9 px-3 border border-slate-300 rounded-[6px] text-[13px] focus:outline-none focus:border-rose-500"
                  />
                </div>
              </div>
              <div>
                <label className="block text-[12px] font-medium text-slate-600 mb-1">First Deduction Month</label>
                <MonthPicker
                  value={form.startMonth}
                  onChange={(m) => setForm((prev) => ({ ...prev, startMonth: m }))}
                />
              </div>
              <div className="grid grid-cols-2 gap-2.5">
                <div>
                  <label className="block text-[12px] font-medium text-slate-600 mb-1">Granter 1 (Optional)</label>
                  <SearchableDriverSelect
                    drivers={driverOptions.filter((d) => String(d.driver_id) !== form.driverId)}
                    value={form.granter1Id}
                    onChange={(id) =>
                      setForm((prev) => ({
                        ...prev,
                        granter1Id: id,
                        granter2Id: prev.granter2Id === id ? '' : prev.granter2Id,
                      }))
                    }
                    placeholder="Search granter 1..."
                    allowNone
                    noneLabel="None"
                  />
                </div>
                <div>
                  <label className="block text-[12px] font-medium text-slate-600 mb-1">Granter 2 (Optional)</label>
                  <SearchableDriverSelect
                    drivers={driverOptions.filter(
                      (d) =>
                        String(d.driver_id) !== form.driverId &&
                        String(d.driver_id) !== form.granter1Id
                    )}
                    value={form.granter2Id}
                    onChange={(id) => setForm((prev) => ({ ...prev, granter2Id: id }))}
                    placeholder="Search granter 2..."
                    allowNone
                    noneLabel="None"
                  />
                </div>
              </div>
              <div className="p-3 bg-slate-50 border border-slate-200 rounded-[6px] flex justify-between text-[12px]">
                <span className="text-slate-600">
                  Est. Monthly EMI: <strong className="text-slate-900">₹{computedMonthlyEMI.toLocaleString('en-IN')}</strong>
                </span>
                <span className="text-slate-600">
                  Total Payable: <strong className="text-slate-900">₹{computedTotalPayable.toLocaleString('en-IN')}</strong>
                </span>
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowModal(false)}
                  className="h-9 px-4 text-[13px] font-medium text-slate-700 bg-white border border-slate-300 rounded-[6px] hover:bg-slate-50 cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="h-9 px-4 text-[13px] font-semibold text-white bg-[#e11d48] hover:bg-[#be123c] rounded-[6px] cursor-pointer disabled:opacity-60"
                >
                  {submitting ? 'Saving...' : 'Issue Loan'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Edit Loan Modal */}
      {editingLoan && (
        <div className="fixed inset-0 bg-slate-900/40 z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-[8px] border border-slate-200 shadow-xl w-full max-w-md overflow-hidden">
            <div className="px-5 py-3.5 border-b border-slate-200 flex items-center justify-between">
              <h3 className="text-[15px] font-semibold text-slate-900">
                Edit Loan ({editingLoan.loanCode})
              </h3>
              <button
                type="button"
                onClick={() => setEditingLoan(null)}
                className="text-slate-400 hover:text-slate-700 cursor-pointer"
              >
                <span className="material-symbols-outlined text-[20px]">close</span>
              </button>
            </div>
            <form onSubmit={handleSaveEditedLoan} className="p-5 space-y-3.5 text-[13px]">
              <div className="text-[12px] text-slate-600">
                Driver: <strong className="text-slate-900">{editingLoan.name}</strong> ({editingLoan.empCode})
              </div>
              {editingLoan.repaid > 0 && (
                <div className="p-2.5 bg-amber-50 border border-amber-200 rounded-[6px] text-[12px] text-amber-800">
                  Repayments exist (₹{editingLoan.repaid.toLocaleString('en-IN')}). Principal &amp; terms are locked.
                </div>
              )}
              <div className="grid grid-cols-3 gap-2.5">
                <div>
                  <label className="block text-[12px] font-medium text-slate-600 mb-1">Principal</label>
                  <input
                    type="number"
                    disabled={editingLoan.repaid > 0}
                    value={editingLoan.principal}
                    onChange={(e) =>
                      setEditingLoan({ ...editingLoan, principal: Number(e.target.value) })
                    }
                    className="w-full h-9 px-3 border border-slate-300 rounded-[6px] text-[13px] disabled:bg-slate-100"
                  />
                </div>
                <div>
                  <label className="block text-[12px] font-medium text-slate-600 mb-1">Interest %</label>
                  <input
                    type="number"
                    step="0.5"
                    disabled={editingLoan.repaid > 0}
                    value={editingLoan.interestRate}
                    onChange={(e) =>
                      setEditingLoan({ ...editingLoan, interestRate: Number(e.target.value) })
                    }
                    className="w-full h-9 px-3 border border-slate-300 rounded-[6px] text-[13px] disabled:bg-slate-100"
                  />
                </div>
                <div>
                  <label className="block text-[12px] font-medium text-slate-600 mb-1">Months</label>
                  <input
                    type="number"
                    min={1}
                    disabled={editingLoan.repaid > 0}
                    value={editingLoan.installments}
                    onChange={(e) =>
                      setEditingLoan({ ...editingLoan, installments: Number(e.target.value) })
                    }
                    className="w-full h-9 px-3 border border-slate-300 rounded-[6px] text-[13px] disabled:bg-slate-100"
                  />
                </div>
              </div>
              <div>
                <label className="block text-[12px] font-medium text-slate-600 mb-1">Status</label>
                <select
                  value={editingLoan.status}
                  onChange={(e) =>
                    setEditingLoan({ ...editingLoan, status: e.target.value as 'Active' | 'Closed' })
                  }
                  className="w-full h-9 px-3 border border-slate-300 rounded-[6px] bg-white text-[13px]"
                >
                  <option value="Active">Active</option>
                  <option value="Closed">Closed</option>
                </select>
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setEditingLoan(null)}
                  className="h-9 px-4 text-[13px] font-medium text-slate-700 bg-white border border-slate-300 rounded-[6px] hover:bg-slate-50 cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="h-9 px-4 text-[13px] font-semibold text-white bg-[#e11d48] hover:bg-[#be123c] rounded-[6px] cursor-pointer disabled:opacity-60"
                >
                  {submitting ? 'Saving...' : 'Save Changes'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Skip / Resume Month EMI Modal */}
      {skippingLoan && (
        <div className="fixed inset-0 bg-slate-900/40 z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-[8px] border border-slate-200 shadow-xl w-full max-w-sm overflow-hidden">
            <div className="px-5 py-3.5 border-b border-slate-200 flex items-center justify-between">
              <h3 className="text-[15px] font-semibold text-slate-900">
                Pause / Resume EMI ({skippingLoan.loanCode})
              </h3>
              <button
                type="button"
                onClick={() => setSkippingLoan(null)}
                className="text-slate-400 hover:text-slate-700 cursor-pointer"
              >
                <span className="material-symbols-outlined text-[20px]">close</span>
              </button>
            </div>
            <div className="p-5 space-y-4 text-[13px]">
              <p className="text-[12px] text-slate-600">
                Driver: <strong className="text-slate-900">{skippingLoan.name}</strong>. Skipping a month pauses that month&apos;s EMI deduction and defers it by 1 month at the end of the schedule.
              </p>
              <div>
                <label className="block text-[12px] font-medium text-slate-600 mb-1">Target Month</label>
                <MonthPicker value={skipMonth} onChange={setSkipMonth} />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  disabled={skipSubmitting}
                  onClick={async () => {
                    setSkipSubmitting(true)
                    try {
                      await apiClient.post(`/v1/admin/payroll/loans/${skippingLoan.id}/skip-month`, {
                        pay_month: Number(skipMonth.replace('-', '')),
                        action: 'resume',
                      })
                      showToast(`Resumed ${skipMonth} EMI for ${skippingLoan.name}`, 'success')
                      setSkippingLoan(null)
                      void fetchLoansAndDrivers()
                    } catch (err: any) {
                      showToast(err?.response?.data?.detail || 'Failed to resume EMI', 'error')
                    } finally {
                      setSkipSubmitting(false)
                    }
                  }}
                  className="h-9 px-3.5 text-[13px] font-medium text-slate-700 bg-white border border-slate-300 rounded-[6px] hover:bg-slate-50 cursor-pointer disabled:opacity-60"
                >
                  Resume Month
                </button>
                <button
                  type="button"
                  disabled={skipSubmitting}
                  onClick={async () => {
                    setSkipSubmitting(true)
                    try {
                      await apiClient.post(`/v1/admin/payroll/loans/${skippingLoan.id}/skip-month`, {
                        pay_month: Number(skipMonth.replace('-', '')),
                        action: 'skip',
                      })
                      showToast(`Skipped ${skipMonth} EMI for ${skippingLoan.name}`, 'success')
                      setSkippingLoan(null)
                      void fetchLoansAndDrivers()
                    } catch (err: any) {
                      showToast(err?.response?.data?.detail || 'Failed to skip EMI', 'error')
                    } finally {
                      setSkipSubmitting(false)
                    }
                  }}
                  className="h-9 px-4 text-[13px] font-semibold text-white bg-amber-600 hover:bg-amber-700 rounded-[6px] cursor-pointer disabled:opacity-60"
                >
                  {skipSubmitting ? 'Updating...' : 'Skip Month'}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
