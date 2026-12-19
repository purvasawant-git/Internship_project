import { useState } from 'react'
import { STEADY_DRIVERS, INITIAL_ARREARS } from '../../data/payrollData'
import { useToast } from '../../components/common/Toast'
import { ShowHelpButton, PageHelpBanner } from '../../components/common/PageHelpBanner'
import { PayrollRefreshButton } from '../../components/common/PayrollRefreshButton'
import { Modal } from '../../components/common/Modal'
import { MonthYearPicker } from '../../components/common/MonthYearPicker'
import { PayrollSuperAdminFilters } from '../../components/payroll/PayrollSuperAdminFilters'

export interface ArrearRecord {
  id: string
  empCode: string
  name: string
  designation: 'Driver'
  period: string
  basicDiff: number
  hraDiff: number
  convDiff: number
  otherAllowanceDiff: number
  grandTotal: number
  status: 'Calculated' | 'Disbursed' | 'Pending'
}

export default function PayrollInputsArrearsPage() {
  const { showToast } = useToast()
  const [showHelp, setShowHelp] = useState(false)
  const [search, setSearch] = useState('')
  const [selectedBranch, setSelectedBranch] = useState('All Branches')
  const [selectedCategory, setSelectedCategory] = useState('All Categories')

  const [arrears, setArrears] = useState<ArrearRecord[]>(INITIAL_ARREARS)

  const [showModal, setShowModal] = useState(false)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [formMonth, setFormMonth] = useState('')
  const [formYear, setFormYear] = useState('2026')
  const [form, setForm] = useState({
    empCode: (STEADY_DRIVERS[2]?.empCode || ''),
    period: "Oct'26",
    basicDiff: 1200,
    hraDiff: 240,
    convDiff: 200,
    otherAllowanceDiff: 350,
    status: 'Calculated' as ArrearRecord['status'],
  })

  const computedGross =
    Number(form.basicDiff) +
    Number(form.hraDiff) +
    Number(form.convDiff) +
    Number(form.otherAllowanceDiff)

  const handleOpenAddModal = () => {
    setEditingId(null)
    setFormMonth('')
    setFormYear('2026')
    setForm({
      empCode: (STEADY_DRIVERS[2]?.empCode || ''),
      period: "Oct'26",
      basicDiff: 1200,
      hraDiff: 240,
      convDiff: 200,
      otherAllowanceDiff: 350,
      status: 'Calculated',
    })
    setShowModal(true)
  }

  const handleOpenEditModal = (a: ArrearRecord) => {
    setEditingId(a.id)
    const match = a.period.match(/^([A-Za-z]{3})'(\d{2})$/)
    setFormMonth(match ? match[1] : '')
    setFormYear(match ? String(2000 + parseInt(match[2], 10)) : '2026')
    setForm({
      empCode: a.empCode,
      period: a.period,
      basicDiff: a.basicDiff,
      hraDiff: a.hraDiff,
      convDiff: a.convDiff,
      otherAllowanceDiff: a.otherAllowanceDiff,
      status: a.status,
    })
    setShowModal(true)
  }

  const handleDeleteArrear = (id: string, name: string) => {
    setArrears((prev) => prev.filter((a) => a.id !== id))
    showToast(`Deleted arrears record for ${name}`, 'info')
  }

  const handlePayArrears = (e: React.FormEvent) => {
    e.preventDefault()
    const driver = STEADY_DRIVERS.find((d) => d.empCode === form.empCode) || STEADY_DRIVERS[0]
    const periodVal = formMonth ? `${formMonth}'${formYear.slice(-2)}` : form.period

    if (editingId) {
      setArrears((prev) =>
        prev.map((item) =>
          item.id === editingId
            ? {
                ...item,
                empCode: driver.empCode,
                name: driver.name,
                period: periodVal,
                basicDiff: Number(form.basicDiff),
                hraDiff: Number(form.hraDiff),
                convDiff: Number(form.convDiff),
                otherAllowanceDiff: Number(form.otherAllowanceDiff),
                grandTotal: computedGross,
                status: form.status,
              }
            : item
        )
      )
      setShowModal(false)
      setEditingId(null)
      showToast(`Arrears updated for ${driver.name}`, 'success')
      return
    }

    const newRecord: ArrearRecord = {
      id: `arr-${Date.now()}`,
      empCode: driver.empCode,
      name: driver.name,
      designation: 'Driver',
      period: periodVal,
      basicDiff: Number(form.basicDiff),
      hraDiff: Number(form.hraDiff),
      convDiff: Number(form.convDiff),
      otherAllowanceDiff: Number(form.otherAllowanceDiff),
      grandTotal: computedGross,
      status: form.status,
    }

    setArrears([newRecord, ...arrears])
    setShowModal(false)
    showToast(`Arrears calculated for ${driver.name}: Grand Total ₹${computedGross}`, 'success')
  }

  const filteredArrears = arrears.filter((a) => {
    const driver = STEADY_DRIVERS.find((d) => d.empCode === a.empCode)
    if (selectedBranch !== 'All Branches' && driver && driver.branch !== selectedBranch) return false
    if (selectedCategory !== 'All Categories' && driver && driver.category !== selectedCategory) return false
    if (search.trim()) {
      const q = search.toLowerCase()
      const match =
        a.empCode.toLowerCase().includes(q) ||
        a.name.toLowerCase().includes(q) ||
        a.period.toLowerCase().includes(q)
      if (!match) return false
    }
    return true
  })

  return (
    <div className="flex-1 flex flex-col min-h-[calc(100vh-3.75rem)] bg-white">
      {/* ── Top Bar ── */}
      <div className="shrink-0 bg-white border-b border-slate-200 px-3 sm:px-6 py-2.5 shadow-2xs z-30 flex items-center justify-between">
        <div className="flex items-center gap-1.5 text-[13px] select-none">
          <span className="font-medium text-slate-500">Payroll</span>
          <span className="text-slate-300">/</span>
          <span className="font-medium text-slate-500">Payroll Inputs</span>
          <span className="text-slate-300">/</span>
          <span className="font-semibold text-slate-900 text-[17px]">Arrears</span>
        </div>

        <div className="flex items-center gap-3">
          <div className="text-[12px] text-slate-500">
            Showing <strong>{filteredArrears.length}</strong> records
          </div>
          <PayrollRefreshButton label="Arrears refreshed" />
          <ShowHelpButton isOpen={showHelp} onToggle={() => setShowHelp((prev) => !prev)} />
        </div>
      </div>

      {/* Page Help Description */}
      <PageHelpBanner isOpen={showHelp}>
        On the <strong className="font-semibold text-slate-800">Arrears</strong> page, compute and disburse retroactive pay revisions, salary adjustments, and pending differential allowances with automated statutory deduction offsets.
      </PageHelpBanner>

      {/* Super Admin Branch & Category Filters */}
      <PayrollSuperAdminFilters
        selectedBranch={selectedBranch}
        onBranchChange={setSelectedBranch}
        selectedCategory={selectedCategory}
        onCategoryChange={setSelectedCategory}
        search={search}
        onSearchChange={setSearch}
        searchPlaceholder="Search emp code, name, or period..."
        rightContent={
          <button
            type="button"
            onClick={handleOpenAddModal}
            className="h-8 px-3 py-1 text-xs font-bold text-white bg-rose-600 hover:bg-rose-700 rounded-lg shadow-2xs transition-colors cursor-pointer flex items-center gap-1"
          >
            <span className="material-symbols-outlined text-[15px]">add</span>
            <span>Pay Arrears</span>
          </button>
        }
      />

      {/* ── Full-Width Edge-to-Edge Fluid Table matching Salary Theme ── */}
      <div className="flex-1 flex flex-col bg-white overflow-hidden">
        <div className="flex-1 overflow-auto">
          <table className="w-full text-left border-collapse min-w-[1150px]">
            <thead>
              <tr className="bg-[#eef2f6] border-b border-slate-300 text-xs font-semibold text-slate-700 select-none sticky top-0 z-20">
                <th className="py-3 px-4 w-28 text-left border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-between gap-1">
                    <span>Driver ID</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="py-3 px-4 text-left border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-between gap-1">
                    <span>Name</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="py-3 px-4 min-w-[135px] whitespace-nowrap text-left border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-between gap-1">
                    <span>Arrears Month</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="py-3 px-4 text-left w-28 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-between gap-1">
                    <span>Basic Diff</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="py-3 px-4 text-left w-28 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-between gap-1">
                    <span>HRA Diff</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="py-3 px-4 text-left min-w-[135px] whitespace-nowrap border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-between gap-1">
                    <span>Convenience Diff</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="py-3 px-4 text-left min-w-[155px] whitespace-nowrap border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-between gap-1">
                    <span>Other Allowance Diff</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="py-3 px-4 text-left w-32 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group text-slate-900">
                  <div className="flex items-center justify-between gap-1">
                    <span>Grand Total</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="py-3 px-4 text-left w-28 border-r border-slate-300/80">Status</th>
                <th className="py-3 px-4 text-right w-28">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-xs">
              {filteredArrears.map((a) => (
                <tr key={a.id} className="hover:bg-slate-50/80 transition-colors">
                  <td className="py-3.5 px-4 font-bold text-slate-800 border-r border-slate-100">{a.empCode}</td>
                  <td className="py-3.5 px-4 font-semibold text-slate-900 border-r border-slate-100">{a.name}</td>
                  <td className="py-3.5 px-4 font-medium text-slate-700 border-r border-slate-100 whitespace-nowrap">{a.period}</td>
                  <td className="py-3.5 px-4 text-right text-slate-800 border-r border-slate-100">
                    ₹{a.basicDiff.toLocaleString('en-IN')}
                  </td>
                  <td className="py-3.5 px-4 text-right text-slate-800 border-r border-slate-100">
                    ₹{a.hraDiff.toLocaleString('en-IN')}
                  </td>
                  <td className="py-3.5 px-4 text-right text-slate-800 border-r border-slate-100">
                    ₹{a.convDiff.toLocaleString('en-IN')}
                  </td>
                  <td className="py-3.5 px-4 text-right text-slate-800 border-r border-slate-100">
                    ₹{a.otherAllowanceDiff.toLocaleString('en-IN')}
                  </td>
                  <td className="py-3.5 px-4 text-right font-normal text-slate-900 border-r border-slate-100">
                    ₹{a.grandTotal.toLocaleString('en-IN')}
                  </td>
                  <td className="py-3.5 px-4 text-left border-r border-slate-100">
                    <span
                      className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                        a.status === 'Pending'
                          ? 'bg-amber-50 text-amber-800 border border-amber-200'
                          : 'bg-blue-50 text-blue-700 border border-blue-200'
                      }`}
                    >
                      {a.status}
                    </span>
                  </td>
                  <td className="py-3.5 px-4 text-right">
                    <div className="flex items-center justify-end gap-1">
                      <button
                        type="button"
                        onClick={() => handleOpenEditModal(a)}
                        title="Edit Arrears"
                        className="p-1 rounded text-slate-500 hover:text-blue-600 hover:bg-blue-50 transition-colors cursor-pointer"
                      >
                        <span className="material-symbols-outlined text-[16px]">edit</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDeleteArrear(a.id, a.name)}
                        title="Delete Arrears"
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

      {/* ── Modal: Pay Arrears ── */}
      <Modal
        isOpen={showModal}
        onClose={() => setShowModal(false)}
        title="Pay Arrears Calculator"
      >
        <form onSubmit={handlePayArrears} className="flex flex-col gap-3 text-xs">
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Select Driver</label>
                <select
                  value={form.empCode}
                  onChange={(e) => setForm({ ...form, empCode: e.target.value })}
                  className="w-full h-8 px-2.5 rounded-lg border border-slate-200 bg-white"
                >
                  {STEADY_DRIVERS.map((d) => (
                    <option key={d.empCode} value={d.empCode}>
                      {d.name} ({d.empCode})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">Effective Month & Year</label>
                <MonthYearPicker
                  month={formMonth}
                  year={parseInt(formYear, 10) || 2026}
                  onChange={(m, y) => {
                    setFormMonth(m)
                    setFormYear(String(y))
                    setForm({ ...form, period: `${m}'${String(y).slice(-2)}` })
                  }}
                  placeholder="Choose a month"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Basic Difference (₹)</label>
                  <input
                    type="number"
                    value={form.basicDiff}
                    onChange={(e) => setForm({ ...form, basicDiff: Number(e.target.value) })}
                    className="w-full h-8 px-2.5 rounded-lg border border-slate-200 font-mono"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">HRA Difference (₹)</label>
                  <input
                    type="number"
                    value={form.hraDiff}
                    onChange={(e) => setForm({ ...form, hraDiff: Number(e.target.value) })}
                    className="w-full h-8 px-2.5 rounded-lg border border-slate-200 font-mono"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Convenience Difference (₹)</label>
                  <input
                    type="number"
                    value={form.convDiff}
                    onChange={(e) => setForm({ ...form, convDiff: Number(e.target.value) })}
                    className="w-full h-8 px-2.5 rounded-lg border border-slate-200 font-mono"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Other Allowance Diff (₹)</label>
                  <input
                    type="number"
                    value={form.otherAllowanceDiff}
                    onChange={(e) => setForm({ ...form, otherAllowanceDiff: Number(e.target.value) })}
                    className="w-full h-8 px-2.5 rounded-lg border border-slate-200 font-mono"
                  />
                </div>
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">Status</label>
                <select
                  value={form.status}
                  onChange={(e) => setForm({ ...form, status: e.target.value as ArrearRecord['status'] })}
                  className="w-full h-8 px-2.5 rounded-lg border border-slate-200 bg-white text-xs"
                >
                  <option value="Calculated">Calculated</option>
                  <option value="Pending">Pending</option>
                  <option value="Disbursed">Disbursed</option>
                </select>
              </div>

              <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 flex items-center justify-between">
                <div>
                  <span className="text-rose-950 font-bold block">Grand Total:</span>
                  <span className="text-[10px] text-rose-700">Sum of Basic, HRA, Convenience &amp; Other Diff</span>
                </div>
                <span className="font-bold text-rose-800 text-base">
                  ₹{computedGross.toLocaleString('en-IN')}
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
                  Save Arrears
                </button>
              </div>
            </form>
      </Modal>
    </div>
  )
}
