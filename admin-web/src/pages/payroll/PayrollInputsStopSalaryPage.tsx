import { useState } from 'react'
import { STEADY_DRIVERS, INITIAL_STOP_SALARY } from '../../data/payrollData'
import { useToast } from '../../components/common/Toast'
import { ShowHelpButton, PageHelpBanner } from '../../components/common/PageHelpBanner'
import { PayrollRefreshButton } from '../../components/common/PayrollRefreshButton'
import { Modal } from '../../components/common/Modal'
import { MonthYearPicker } from '../../components/common/MonthYearPicker'
import { PayrollSuperAdminFilters } from '../../components/payroll/PayrollSuperAdminFilters'

export interface StopSalaryRecord {
  id: string
  empCode: string
  name: string
  branch: string
  reason: string
  effectiveMonth: string
  effectiveYear: number
  addedOn: string
}

export default function PayrollInputsStopSalaryPage() {
  const { showToast } = useToast()
  const [showHelp, setShowHelp] = useState(false)
  const [search, setSearch] = useState('')
  const [selectedBranch, setSelectedBranch] = useState('All Branches')
  const [selectedCategory, setSelectedCategory] = useState('All Categories')

  const [stoppedList, setStoppedList] = useState<StopSalaryRecord[]>(INITIAL_STOP_SALARY)

  const [showModal, setShowModal] = useState(false)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [form, setForm] = useState({
    empCode: (STEADY_DRIVERS[1]?.empCode || ''),
    reason: 'Absconding / Unreported absence',
    effectiveMonth: '',
    effectiveYear: 2026,
  })

  const handleOpenAddModal = () => {
    setEditingId(null)
    setForm({
      empCode: (STEADY_DRIVERS[1]?.empCode || ''),
      reason: 'Absconding / Unreported absence',
      effectiveMonth: '',
      effectiveYear: 2026,
    })
    setShowModal(true)
  }

  const handleOpenEditModal = (rec: StopSalaryRecord) => {
    setEditingId(rec.id)
    setForm({
      empCode: rec.empCode,
      reason: rec.reason,
      effectiveMonth: rec.effectiveMonth,
      effectiveYear: rec.effectiveYear,
    })
    setShowModal(true)
  }

  const handleAddStopSalary = (e: React.FormEvent) => {
    e.preventDefault()
    const driver = STEADY_DRIVERS.find((d) => d.empCode === form.empCode) || STEADY_DRIVERS[0]
    const effMonth = form.effectiveMonth || 'May'

    if (editingId) {
      setStoppedList((prev) =>
        prev.map((item) =>
          item.id === editingId
            ? {
                ...item,
                empCode: driver.empCode,
                name: driver.name,
                branch: driver.branch,
                reason: form.reason,
                effectiveMonth: effMonth,
                effectiveYear: form.effectiveYear,
              }
            : item
        )
      )
      setShowModal(false)
      setEditingId(null)
      showToast(`Updated stop salary record for ${driver.name}`, 'success')
      return
    }

    const newRecord: StopSalaryRecord = {
      id: `stp-${Date.now()}`,
      empCode: driver.empCode,
      name: driver.name,
      branch: driver.branch,
      reason: form.reason,
      effectiveMonth: effMonth,
      effectiveYear: form.effectiveYear,
      addedOn: 'Today',
    }

    setStoppedList([newRecord, ...stoppedList])
    setShowModal(false)
    showToast(`Salary processing stopped for ${driver.name}`, 'warning')
  }

  const handleRemove = (id: string, name: string) => {
    setStoppedList(stoppedList.filter((s) => s.id !== id))
    showToast(`Salary processing resumed for ${name}. Past months remain protected.`, 'info')
  }

  const handleDelete = (id: string, name: string) => {
    setStoppedList(stoppedList.filter((s) => s.id !== id))
    showToast(`Deleted ${name} from stop salary list`, 'info')
  }

  const filteredStoppedList = stoppedList.filter((s) => {
    const driver = STEADY_DRIVERS.find((d) => d.empCode === s.empCode)
    const matchesSearch =
      s.name.toLowerCase().includes(search.toLowerCase()) ||
      s.empCode.toLowerCase().includes(search.toLowerCase()) ||
      s.reason.toLowerCase().includes(search.toLowerCase())
    const matchesBranch =
      selectedBranch === 'All Branches' ||
      s.branch.toLowerCase() === selectedBranch.toLowerCase()
    const matchesCategory =
      selectedCategory === 'All Categories' ||
      (driver && driver.category.toLowerCase() === selectedCategory.toLowerCase())
    return matchesSearch && matchesBranch && matchesCategory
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
          <span className="font-semibold text-slate-900 text-[17px]">Stop Salary Processing</span>
        </div>

        <div className="flex items-center gap-3">
          <div className="text-[12px] text-slate-500">
            Showing <strong>{filteredStoppedList.length}</strong> with held
          </div>
          <PayrollRefreshButton label="Stop salary list refreshed" />
          <ShowHelpButton isOpen={showHelp} onToggle={() => setShowHelp((prev) => !prev)} />
        </div>
      </div>

      {/* Page Help Description */}
      <PageHelpBanner isOpen={showHelp}>
        On the <strong className="font-semibold text-slate-800">Stop Salary Processing</strong> page, configure salary withholdings for employees undergoing disciplinary proceedings, absconding review, or clearance checks, and resume disbursements with one click when resolved.
      </PageHelpBanner>

      {/* ── Super Admin Branch & Category Filters + Search ── */}
      <PayrollSuperAdminFilters
        selectedBranch={selectedBranch}
        onBranchChange={setSelectedBranch}
        selectedCategory={selectedCategory}
        onCategoryChange={setSelectedCategory}
        search={search}
        onSearchChange={setSearch}
        searchPlaceholder="Search employee name, code, reason..."
        rightContent={
          <button
            type="button"
            onClick={handleOpenAddModal}
            className="h-8 px-3 py-1 text-xs font-bold text-white bg-rose-600 hover:bg-rose-700 rounded-lg shadow-2xs transition-colors cursor-pointer flex items-center gap-1"
          >
            <span className="material-symbols-outlined text-[15px]">add</span>
            <span>Add Driver</span>
          </button>
        }
      />

      {/* ── Full-Width Edge-to-Edge Fluid Table matching Salary Theme ── */}
      <div className="flex-1 flex flex-col bg-white overflow-hidden">
        <div className="flex-1 overflow-auto">
          <table className="w-full text-left border-collapse min-w-[850px]">
            <thead>
              <tr className="bg-[#eef2f6] border-b border-slate-300 text-xs font-semibold text-slate-700 select-none sticky top-0 z-20">
                <th className="py-3 px-4 w-32 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-between gap-1">
                    <span>Driver ID</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="py-3 px-4 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-between gap-1">
                    <span>Name</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="py-3 px-4 w-32 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-between gap-1">
                    <span>Effective</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="py-3 px-4 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-between gap-1">
                    <span>Stop Reason</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="py-3 px-4 w-32 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-between gap-1">
                    <span>Added On</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="py-3 px-4 text-left w-52">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-xs">
              {filteredStoppedList.map((s) => (
                <tr key={s.id} className="hover:bg-slate-50/80 transition-colors">
                  <td className="py-3.5 px-4 font-mono font-bold text-slate-800 border-r border-slate-100">{s.empCode}</td>
                  <td className="py-3.5 px-4 font-semibold text-slate-900 border-r border-slate-100">{s.name}</td>
                  <td className="py-3.5 px-4 text-black font-normal border-r border-slate-100">
                    {s.effectiveMonth} {s.effectiveYear}
                  </td>
                  <td className="py-3.5 px-4 text-slate-700 border-r border-slate-100">{s.reason}</td>
                  <td className="py-3.5 px-4 text-slate-500 font-mono text-[11px] border-r border-slate-100">{s.addedOn}</td>
                  <td className="py-3.5 px-4 text-left">
                    <div className="flex items-center justify-start gap-1.5 flex-nowrap">
                      <button
                        type="button"
                        onClick={() => handleRemove(s.id, s.name)}
                        className="px-2.5 py-1 text-xs font-semibold text-blue-600 hover:text-blue-800 hover:bg-blue-50 rounded border border-blue-200 cursor-pointer transition-colors whitespace-nowrap shrink-0"
                      >
                        Resume Pay
                      </button>
                      <button
                        type="button"
                        onClick={() => handleOpenEditModal(s)}
                        title="Edit"
                        className="p-1 text-slate-400 hover:text-slate-800 hover:bg-slate-100 rounded transition-colors cursor-pointer flex items-center justify-center shrink-0"
                      >
                        <span className="material-symbols-outlined text-[16px]">edit</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDelete(s.id, s.name)}
                        title="Delete"
                        className="p-1 text-slate-400 hover:text-rose-600 hover:bg-rose-50 rounded transition-colors cursor-pointer flex items-center justify-center shrink-0"
                      >
                        <span className="material-symbols-outlined text-[17px]">delete</span>
                      </button>
                    </div>
                  </td>
                </tr>
              ))}

              {stoppedList.length === 0 && (
                <tr>
                  <td colSpan={6} className="py-12 text-center text-slate-400 text-xs">
                    No employees currently on stop salary processing.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* ── Modal: Add Stop Salary ── */}
      <Modal
        isOpen={showModal}
        onClose={() => setShowModal(false)}
        title="Stop Salary Processing"
      >
        <form onSubmit={handleAddStopSalary} className="flex flex-col gap-3 text-xs">
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Select Driver</label>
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
                <label className="block font-semibold text-slate-700 mb-1">Effective Month & Year</label>
                <MonthYearPicker
                  month={form.effectiveMonth}
                  year={form.effectiveYear}
                  onChange={(m, y) => setForm({ ...form, effectiveMonth: m, effectiveYear: y })}
                  placeholder="Choose a month"
                />
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">Stop Reason</label>
                <select
                  value={form.reason}
                  onChange={(e) => setForm({ ...form, reason: e.target.value })}
                  className="w-full h-8 px-2.5 rounded-lg border border-slate-200 bg-white"
                >
                  <option value="Long Leave Without Pay">Long Leave Without Pay</option>
                  <option value="Absconding / Unreported absence">Absconding / Unreported absence</option>
                  <option value="On Notice / Resigned">On Notice / Resigned</option>
                  <option value="Pending Settlement Audit">Pending Settlement Audit</option>
                </select>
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
                  {editingId ? 'Save Changes' : 'Stop Processing'}
                </button>
              </div>
            </form>
      </Modal>
    </div>
  )
}
