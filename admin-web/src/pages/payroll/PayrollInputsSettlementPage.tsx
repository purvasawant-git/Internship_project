import { useState } from 'react'
import { STEADY_DRIVERS, INITIAL_SETTLEMENTS } from '../../data/payrollData'
import { useToast } from '../../components/common/Toast'
import { ShowHelpButton, PageHelpBanner } from '../../components/common/PageHelpBanner'
import { PayrollRefreshButton } from '../../components/common/PayrollRefreshButton'
import { PayrollSuperAdminFilters } from '../../components/payroll/PayrollSuperAdminFilters'

export interface SettlementRecord {
  id: string
  empCode: string
  name: string
  designation: 'Driver'
  leavingDate: string
  settlementDate: string
  earnedSalary: number
  gratuity: number
  leaveEncashment: number
  deductions: number
  netPay: number
  processedOn: string
  isLocked: boolean
  status: 'Ready for Delivery' | 'Settled'
}

export default function PayrollInputsSettlementPage() {
  const { showToast } = useToast()
  const [showHelp, setShowHelp] = useState(false)
  const [search, setSearch] = useState('')
  const [selectedBranch, setSelectedBranch] = useState('All Branches')
  const [selectedCategory, setSelectedCategory] = useState('All Categories')

  const [settlements, setSettlements] = useState<SettlementRecord[]>(INITIAL_SETTLEMENTS)

  const [showModal, setShowModal] = useState(false)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [form, setForm] = useState({
    empCode: (STEADY_DRIVERS[1]?.empCode || ''),
    leavingDate: '30 Nov 2026',
    settlementDate: '05 Dec 2026',
    earnedSalary: 25500,
    gratuity: 52000,
    leaveEncashment: 11000,
    deductions: 0,
    processedOn: '01 Dec 2026',
    isLocked: false,
  })

  const computedNet =
    Number(form.earnedSalary) + Number(form.gratuity) + Number(form.leaveEncashment) - Number(form.deductions)

  const handleOpenAddModal = () => {
    setEditingId(null)
    setForm({
      empCode: (STEADY_DRIVERS[1]?.empCode || ''),
      leavingDate: '30 Nov 2026',
      settlementDate: '05 Dec 2026',
      earnedSalary: 25500,
      gratuity: 52000,
      leaveEncashment: 11000,
      deductions: 0,
      processedOn: '01 Dec 2026',
      isLocked: false,
    })
    setShowModal(true)
  }

  const handleOpenEditModal = (s: SettlementRecord) => {
    setEditingId(s.id)
    setForm({
      empCode: s.empCode,
      leavingDate: s.leavingDate,
      settlementDate: s.settlementDate,
      earnedSalary: s.earnedSalary,
      gratuity: s.gratuity,
      leaveEncashment: s.leaveEncashment,
      deductions: s.deductions,
      processedOn: s.processedOn,
      isLocked: s.isLocked,
    })
    setShowModal(true)
  }

  const handleSettle = (e: React.FormEvent) => {
    e.preventDefault()
    const driver = STEADY_DRIVERS.find((d) => d.empCode === form.empCode) || STEADY_DRIVERS[0]

    if (editingId) {
      setSettlements((prev) =>
        prev.map((item) =>
          item.id === editingId
            ? {
                ...item,
                empCode: driver.empCode,
                name: driver.name,
                leavingDate: form.leavingDate,
                settlementDate: form.settlementDate,
                earnedSalary: Number(form.earnedSalary),
                gratuity: Number(form.gratuity),
                leaveEncashment: Number(form.leaveEncashment),
                deductions: Number(form.deductions),
                netPay: computedNet,
                processedOn: form.processedOn || 'Today',
                isLocked: form.isLocked,
                status: form.isLocked ? 'Settled' : 'Ready for Delivery',
              }
            : item
        )
      )
      setShowModal(false)
      setEditingId(null)
      showToast(`Settlement updated for ${driver.name}.`, 'success')
      return
    }

    const newRecord: SettlementRecord = {
      id: `SET-${Date.now().toString().slice(-3)}`,
      empCode: driver.empCode,
      name: driver.name,
      designation: 'Driver',
      leavingDate: form.leavingDate,
      settlementDate: form.settlementDate,
      earnedSalary: Number(form.earnedSalary),
      gratuity: Number(form.gratuity),
      leaveEncashment: Number(form.leaveEncashment),
      deductions: Number(form.deductions),
      netPay: computedNet,
      processedOn: form.processedOn || 'Today',
      isLocked: form.isLocked,
      status: form.isLocked ? 'Settled' : 'Ready for Delivery',
    }

    setSettlements([newRecord, ...settlements])
    setShowModal(false)
    showToast(`Settlement processed for ${driver.name}. Settlement sheet generated.`, 'success')
  }

  const handleDownloadSheet = (s: SettlementRecord) => {
    showToast(`Downloading Final Settlement Sheet for ${s.name} (${s.id})`, 'info')
  }

  const filteredSettlements = settlements.filter((s) => {
    const driver = STEADY_DRIVERS.find((d) => d.empCode === s.empCode)
    if (selectedBranch !== 'All Branches' && driver && driver.branch !== selectedBranch) return false
    if (selectedCategory !== 'All Categories' && driver && driver.category !== selectedCategory) return false
    if (search.trim()) {
      const q = search.toLowerCase()
      const match =
        s.empCode.toLowerCase().includes(q) ||
        s.name.toLowerCase().includes(q) ||
        s.id.toLowerCase().includes(q)
      if (!match) return false
    }
    return true
  })

  return (
    <div className="flex-1 flex flex-col min-h-[calc(100vh-3.75rem)] bg-white font-sans">
      {/* ── Top Bar ── */}
      <div className="shrink-0 bg-white border-b border-slate-200 px-3 sm:px-6 py-2.5 shadow-2xs z-30 flex items-center justify-between">
        <div className="flex items-center gap-1.5 text-[13px] select-none">
          <span className="font-medium text-slate-500">Payroll</span>
          <span className="text-slate-300">/</span>
          <span className="font-medium text-slate-500">Payroll Inputs</span>
          <span className="text-slate-300">/</span>
          <span className="font-semibold text-slate-900 text-[17px]">Final Settlement</span>
        </div>

        <div className="flex items-center gap-3">
          <div className="text-[12px] text-slate-500">
            Showing <strong>{filteredSettlements.length}</strong> settlements
          </div>
          <PayrollRefreshButton label="Final settlements refreshed" />
          <ShowHelpButton isOpen={showHelp} onToggle={() => setShowHelp((prev) => !prev)} />
        </div>
      </div>

      {/* Page Help Description matching exact requested wording */}
      <PageHelpBanner isOpen={showHelp}>
        The Final Settlement page helps you easily handle the settlement process when an employee separates from the organization. Click Settle Chauffeurs to perform the final settlement process of an employee. Once the settlement is processed, the settlement sheets are automatically generated and ready for delivery!
      </PageHelpBanner>

      {/* Super Admin Branch & Category Filters */}
      <PayrollSuperAdminFilters
        selectedBranch={selectedBranch}
        onBranchChange={setSelectedBranch}
        selectedCategory={selectedCategory}
        onCategoryChange={setSelectedCategory}
        search={search}
        onSearchChange={setSearch}
        searchPlaceholder="Search emp code, name, or settlement ID..."
        rightContent={
          <button
            type="button"
            onClick={handleOpenAddModal}
            className="h-8 px-3 py-1 text-xs font-bold text-white bg-rose-600 hover:bg-rose-700 rounded-lg shadow-2xs transition-colors cursor-pointer flex items-center gap-1"
          >
            <span className="material-symbols-outlined text-[15px]">verified_user</span>
            <span>Settle Chauffeurs</span>
          </button>
        }
      />

      {/* ── Full-Width Edge-to-Edge Fluid Table matching Salary Theme ── */}
      <div className="flex-1 flex flex-col bg-white overflow-hidden">
        <div className="flex-1 overflow-auto">
          <table className="w-full text-left border-collapse min-w-[1150px]">
            <thead>
              <tr className="bg-[#eef2f6] border-b border-slate-300 text-xs font-bold text-slate-700 select-none sticky top-0 z-20">
                <th className="py-3 px-4 w-28 text-left font-bold border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-between gap-1">
                    <span>Driver ID</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="py-3 px-4 text-left font-bold border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-between gap-1">
                    <span>Name</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="py-3 px-4 w-32 text-left font-bold border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-between gap-1">
                    <span>Leaving Date</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="py-3 px-4 w-32 text-left font-bold border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-between gap-1">
                    <span>Settlement Date</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="py-3 px-4 text-left font-bold w-28 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-between gap-1">
                    <span>Earned Salary</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="py-3 px-4 text-left font-bold w-28 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-between gap-1">
                    <span>Gratuity</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="py-3 px-4 text-left font-bold w-36 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-between gap-1">
                    <span>Leave Encashment</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="py-3 px-4 text-left font-bold w-28 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-between gap-1">
                    <span>Deductions</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="py-3 px-4 text-left font-bold w-28 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group text-slate-900">
                  <div className="flex items-center justify-between gap-1">
                    <span>Net Pay</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="py-3 px-4 text-left font-bold w-32 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-between gap-1">
                    <span>Processed On</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="py-3 px-4 text-left font-bold w-28 border-r border-slate-300/80">
                  <span>Status</span>
                </th>
                <th className="py-3 px-4 text-left font-bold w-32">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-xs">
              {filteredSettlements.map((s) => (
                <tr key={s.id} className="hover:bg-slate-50/80 transition-colors">
                  <td className="py-3.5 px-4 font-normal text-slate-900 border-r border-slate-100">{s.empCode}</td>
                  <td className="py-3.5 px-4 font-normal text-slate-900 border-r border-slate-100">{s.name}</td>
                  <td className="py-3.5 px-4 font-normal text-slate-900 border-r border-slate-100">{s.leavingDate}</td>
                  <td className="py-3.5 px-4 font-normal text-slate-900 border-r border-slate-100">{s.settlementDate}</td>
                  <td className="py-3.5 px-4 text-right font-normal text-slate-900 border-r border-slate-100">
                    ₹{s.earnedSalary.toLocaleString('en-IN')}
                  </td>
                  <td className="py-3.5 px-4 text-right font-normal text-slate-900 border-r border-slate-100">
                    ₹{s.gratuity.toLocaleString('en-IN')}
                  </td>
                  <td className="py-3.5 px-4 text-right font-normal text-slate-900 border-r border-slate-100">
                    ₹{s.leaveEncashment.toLocaleString('en-IN')}
                  </td>
                  <td className="py-3.5 px-4 text-right font-normal text-slate-900 border-r border-slate-100">
                    -₹{s.deductions.toLocaleString('en-IN')}
                  </td>
                  <td className="py-3.5 px-4 text-right font-normal text-slate-900 border-r border-slate-100">
                    ₹{s.netPay.toLocaleString('en-IN')}
                  </td>
                  <td className="py-3.5 px-4 text-left font-normal text-slate-900 border-r border-slate-100">
                    {s.processedOn}
                  </td>
                  <td className="py-3.5 px-4 text-left border-r border-slate-100">
                    <span
                      className={`px-2 py-0.5 rounded text-[10px] font-normal ${
                        s.isLocked
                          ? 'bg-slate-100 text-slate-800 border border-slate-200'
                          : 'bg-amber-50 text-amber-800 border border-amber-200'
                      }`}
                    >
                      {s.isLocked ? 'Completed' : 'Incomplete'}
                    </span>
                  </td>
                  <td className="py-3.5 px-4 text-left">
                    <div className="flex items-center justify-start gap-1.5">
                      <button
                        type="button"
                        onClick={() => handleOpenEditModal(s)}
                        title="Edit"
                        className="p-1 text-slate-400 hover:text-blue-600 hover:bg-blue-50 rounded transition-colors cursor-pointer"
                      >
                        <span className="material-symbols-outlined text-[16px]">edit</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDownloadSheet(s)}
                        title="Print"
                        className="p-1 text-slate-400 hover:text-slate-700 hover:bg-slate-100 rounded transition-colors cursor-pointer"
                      >
                        <span className="material-symbols-outlined text-[16px]">print</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setSettlements((prev) => prev.filter((item) => item.id !== s.id))
                          showToast(`Deleted settlement for ${s.name}`, 'info')
                        }}
                        title="Delete"
                        className="p-1 text-slate-400 hover:text-rose-600 hover:bg-rose-50 rounded transition-colors cursor-pointer"
                      >
                        <span className="material-symbols-outlined text-[16px]">delete</span>
                      </button>
                    </div>
                  </td>
                </tr>
              ))}

              {filteredSettlements.length === 0 && (
                <tr>
                  <td colSpan={12} className="py-12 text-center text-slate-400 text-xs">
                    No settlement records found.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* ── Modal: Settle Employee ── */}
      {showModal && (
        <div className="fixed inset-0 bg-slate-900/40 backdrop-blur-xs flex items-center justify-center p-4 z-50">
          <div className="bg-white rounded-2xl border border-slate-200 shadow-2xl w-full max-w-md p-5 flex flex-col gap-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <h3 className="text-sm font-bold text-slate-900">Settle Employee</h3>
              <button
                type="button"
                onClick={() => {
                  setShowModal(false)
                  setEditingId(null)
                }}
                className="text-slate-400 hover:text-slate-700 cursor-pointer"
              >
                ✕
              </button>
            </div>

            <form onSubmit={handleSettle} className="flex flex-col gap-3 text-xs">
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

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Leaving Date</label>
                  <input
                    type="text"
                    value={form.leavingDate}
                    onChange={(e) => setForm({ ...form, leavingDate: e.target.value })}
                    className="w-full h-8 px-2.5 rounded-lg border border-slate-200"
                    placeholder="e.g. 30 Nov 2026"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Settlement Date</label>
                  <input
                    type="text"
                    value={form.settlementDate}
                    onChange={(e) => setForm({ ...form, settlementDate: e.target.value })}
                    className="w-full h-8 px-2.5 rounded-lg border border-slate-200"
                    placeholder="e.g. 05 Dec 2026"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Earned Salary (₹)</label>
                  <input
                    type="number"
                    value={form.earnedSalary}
                    onChange={(e) => setForm({ ...form, earnedSalary: Number(e.target.value) })}
                    className="w-full h-8 px-2.5 rounded-lg border border-slate-200"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Gratuity Amount (₹)</label>
                  <input
                    type="number"
                    value={form.gratuity}
                    onChange={(e) => setForm({ ...form, gratuity: Number(e.target.value) })}
                    className="w-full h-8 px-2.5 rounded-lg border border-slate-200"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Leave Encashment (₹)</label>
                  <input
                    type="number"
                    value={form.leaveEncashment}
                    onChange={(e) => setForm({ ...form, leaveEncashment: Number(e.target.value) })}
                    className="w-full h-8 px-2.5 rounded-lg border border-slate-200"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Deductions/Loans (₹)</label>
                  <input
                    type="number"
                    value={form.deductions}
                    onChange={(e) => setForm({ ...form, deductions: Number(e.target.value) })}
                    className="w-full h-8 px-2.5 rounded-lg border border-slate-200"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Processed On</label>
                  <input
                    type="text"
                    value={form.processedOn}
                    onChange={(e) => setForm({ ...form, processedOn: e.target.value })}
                    className="w-full h-8 px-2.5 rounded-lg border border-slate-200"
                    placeholder="e.g. 04 Nov 2026"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Status</label>
                  <select
                    value={form.isLocked ? 'Completed' : 'Incomplete'}
                    onChange={(e) => setForm({ ...form, isLocked: e.target.value === 'Completed' })}
                    className="w-full h-8 px-2.5 rounded-lg border border-slate-200 bg-white"
                  >
                    <option value="Incomplete">Incomplete</option>
                    <option value="Completed">Completed</option>
                  </select>
                </div>
              </div>

              <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 flex items-center justify-between">
                <div>
                  <span className="text-rose-950 font-bold block">Net Full & Final Settlement:</span>
                  <span className="text-[10px] text-rose-700">Auto-generates printable clearance sheet</span>
                </div>
                <span className="font-bold text-rose-800 text-base">
                  ₹{computedNet.toLocaleString('en-IN')}
                </span>
              </div>

              <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-100">
                <button
                  type="button"
                  onClick={() => {
                    setShowModal(false)
                    setEditingId(null)
                  }}
                  className="px-3.5 py-1.5 font-semibold text-slate-700 bg-slate-100 hover:bg-slate-200 rounded-lg cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="px-4 py-1.5 font-bold text-white bg-rose-600 hover:bg-rose-700 rounded-lg cursor-pointer shadow-xs"
                >
                  {editingId ? 'Save Changes' : 'Confirm Settlement'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}
