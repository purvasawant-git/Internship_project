import { useState, useMemo } from 'react'
import { useToast } from '../components/common/Toast'
import { PageHelpBanner, ShowHelpButton } from '../components/common/PageHelpBanner'

export interface LeaveGrantRow {
  id: string
  employeeNo: string
  name: string
  status: string
  joiningDate: string
  days: number
}

export interface LeaveGrantBatch {
  batchId: number
  grantedOn: string
  period: string
  frequency: string
  leaveType: string
  scheme: string
  headcount: number
  rows: LeaveGrantRow[]
}

const INITIAL_BATCHES: LeaveGrantBatch[] = []

const GRANT_TYPE_OPTIONS = ['All', 'Monthly', 'Yearly', 'Ad-hoc']
const LEAVE_TYPE_OPTIONS = ['All', 'Privilege Leave', 'Casual Leave', 'Sick Leave', 'Earned Leave']
const PERIOD_OPTIONS = [
  'Jan 2024 - Dec 2024',
  'Jan 2025 - Dec 2025',
  'Jan 2026 - Dec 2026',
  'Jan 2027 - Dec 2027',
]

export default function LeaveGranterPage() {
  const { showToast } = useToast()

  const [batches, setBatches] = useState<LeaveGrantBatch[]>(INITIAL_BATCHES)
  const [selectedGrantType, setSelectedGrantType] = useState<string>('All')
  const [selectedLeaveType, setSelectedLeaveType] = useState<string>('All')
  const [selectedEmployee, setSelectedEmployee] = useState<string>('All')
  const [selectedPeriod, setSelectedPeriod] = useState<string>('Jan 2025 - Dec 2025')
  const [collapsedBatches, setCollapsedBatches] = useState<Set<number>>(new Set())
  const [isRefreshing, setIsRefreshing] = useState<boolean>(false)
  const [showHelp, setShowHelp] = useState<boolean>(false)

  // Modal State
  const [showGrantModal, setShowGrantModal] = useState<boolean>(false)
  const [grantForm, setGrantForm] = useState({
    leaveType: 'Privilege Leave',
    frequency: 'Monthly',
    periodMonth: "Jan'26",
    days: 1,
    scheme: 'General Scheme',
  })

  // Filtered Batches
  const filteredBatches = useMemo(() => {
    return batches
      .filter((b) => {
        if (selectedGrantType !== 'All' && b.frequency !== selectedGrantType) return false
        if (selectedLeaveType !== 'All' && b.leaveType !== selectedLeaveType) return false
        return true
      })
      .map((b) => {
        if (selectedEmployee === 'All') return b
        const filteredRows = b.rows.filter(
          (r) => r.employeeNo === selectedEmployee || r.name.toLowerCase().includes(selectedEmployee.toLowerCase())
        )
        return { ...b, rows: filteredRows }
      })
      .filter((b) => b.rows.length > 0)
  }, [batches, selectedGrantType, selectedLeaveType, selectedEmployee])

  const toggleBatchCollapse = (batchId: number) => {
    setCollapsedBatches((prev) => {
      const next = new Set(prev)
      if (next.has(batchId)) next.delete(batchId)
      else next.add(batchId)
      return next
    })
  }

  const handleDeleteBatch = (batchId: number, e: React.MouseEvent) => {
    e.stopPropagation()
    setBatches((prev) => prev.filter((b) => b.batchId !== batchId))
    showToast(`Batch #${batchId} deleted successfully`, 'success')
  }

  const handleDeleteRow = (batchId: number, rowId: string) => {
    setBatches((prev) =>
      prev.map((b) => {
        if (b.batchId !== batchId) return b
        const newRows = b.rows.filter((r) => r.id !== rowId)
        return { ...b, rows: newRows, headcount: newRows.length }
      })
    )
    showToast('Employee leave grant record removed', 'success')
  }

  const handleGrantSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    const newBatchId = Math.max(...batches.map((b) => b.batchId), 730) + 1
    const newBatch: LeaveGrantBatch = {
      batchId: newBatchId,
      grantedOn: `22 Nov 2026 09:15:00`,
      period: grantForm.periodMonth,
      frequency: grantForm.frequency,
      leaveType: grantForm.leaveType,
      scheme: grantForm.scheme,
      headcount: 8,
      rows: [
        { id: `nb-${Date.now()}-1`, employeeNo: 'T0031', name: 'Rajeev Dixit', status: 'Confirmed', joiningDate: '18 Apr 2016', days: grantForm.days },
        { id: `nb-${Date.now()}-2`, employeeNo: 'T0046', name: 'Dinesh Babu', status: 'Confirmed', joiningDate: '10 Feb 2025', days: grantForm.days },
        { id: `nb-${Date.now()}-3`, employeeNo: 'AR-DRV-1021', name: 'Ramesh Patel', status: 'Confirmed', joiningDate: '12 Jan 2021', days: grantForm.days },
        { id: `nb-${Date.now()}-4`, employeeNo: 'AR-DRV-1054', name: 'Suresh Sharma', status: 'Confirmed', joiningDate: '05 Mar 2020', days: grantForm.days },
      ],
    }

    setBatches((prev) => [newBatch, ...prev])
    showToast(`Successfully granted ${grantForm.leaveType} (Batch #${newBatchId})`, 'success')
    setShowGrantModal(false)
  }

  const handleRefresh = () => {
    setIsRefreshing(true)
    setTimeout(() => {
      setIsRefreshing(false)
      showToast('Leave granter records synchronized', 'info')
    }, 400)
  }

  const handleExport = () => {
    const headers = ['Batch ID', 'Period', 'Leave Type', 'Employee No', 'Employee Name', 'Status', 'Joining Date', 'Days']
    const csvRows: string[][] = []

    filteredBatches.forEach((b) => {
      b.rows.forEach((r) => {
        csvRows.push([
          String(b.batchId),
          b.period,
          `"${b.leaveType}"`,
          r.employeeNo,
          `"${r.name}"`,
          r.status,
          r.joiningDate,
          String(r.days),
        ])
      })
    })

    const csv = [headers.join(','), ...csvRows.map((r) => r.join(','))].join('\n')
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `Leave_Granter_${selectedPeriod}.csv`
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
    showToast('Leave granter exported to Excel (CSV)', 'success')
  }

  return (
    <div className="flex-1 flex flex-col min-h-[calc(100vh-3.75rem)] bg-slate-50">
      {/* ── 1. Top Bar: Path String on Left + Actions on Right ── */}
      <div className="shrink-0 bg-white border-b border-slate-200 px-3 sm:px-6 py-2.5 shadow-2xs z-30">
        <div className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-1.5 text-xs select-none min-w-0">
            <span className="font-medium text-slate-500">Chauffeur Management</span>
            <span className="text-slate-300">/</span>
            <span className="font-medium text-slate-500">Leave</span>
            <span className="text-slate-300">/</span>
            <span className="font-bold text-slate-900 truncate">Leave Granter</span>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={handleExport}
              title="Export to Excel"
              className="h-7.5 px-3 py-1 text-xs font-semibold text-slate-700 bg-white hover:bg-slate-50 border border-slate-200 rounded-lg shadow-2xs transition-colors flex items-center gap-1.5 cursor-pointer"
            >
              <span className="material-symbols-outlined text-[15px]">download</span>
              <span>Export</span>
            </button>

            <button
              type="button"
              onClick={handleRefresh}
              disabled={isRefreshing}
              title="Refresh granter records"
              className="h-7.5 w-7.5 p-1 text-slate-600 hover:text-slate-900 bg-white hover:bg-slate-50 border border-slate-200 rounded-lg shadow-2xs transition-colors flex items-center justify-center cursor-pointer shrink-0"
            >
              <span className={`material-symbols-outlined text-[16px] ${isRefreshing ? 'animate-spin' : ''}`}>
                refresh
              </span>
            </button>

            <ShowHelpButton isOpen={showHelp} onToggle={() => setShowHelp((prev) => !prev)} />
          </div>
        </div>
      </div>

      {/* ── Help / Description Banner (Toggled via 'Show Help') ── */}
      <PageHelpBanner isOpen={showHelp} onClose={() => setShowHelp(false)}>
        The <strong className="font-semibold text-slate-800">Leave Granter</strong> page facilitates batch allocation of periodic leave quotas (earned leaves, annual leaves, and special privileges) to eligible chauffeurs based on policy criteria and service tenure.
      </PageHelpBanner>

      {/* ── 2. Top Right Period Bar (Image 2 Style) ── */}
      <div className="bg-white border-b border-slate-200 px-3 sm:px-6 py-2 flex items-center justify-end z-20">
        <div className="w-52">
          <select
            value={selectedPeriod}
            onChange={(e) => setSelectedPeriod(e.target.value)}
            className="w-full h-8 px-3 py-1 text-xs rounded-lg border border-slate-200 bg-white text-slate-700 font-medium focus:outline-none focus:ring-1 focus:ring-slate-800 cursor-pointer shadow-2xs"
          >
            {PERIOD_OPTIONS.map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* ── 3. Filters & Action Bar (Image 2: Grant Type: All | Leave Type: All | Employee: All | Grant Leave) ── */}
      <div className="bg-white border-b border-slate-200 px-3 sm:px-6 py-2.5 flex flex-wrap items-center justify-between gap-3 z-10 shadow-2xs">
        <div className="flex flex-wrap items-center gap-2.5">
          {/* Grant Type */}
          <div className="relative">
            <select
              value={selectedGrantType}
              onChange={(e) => setSelectedGrantType(e.target.value)}
              className="h-8 pl-2.5 pr-7 text-xs rounded-lg border border-slate-200 bg-white text-slate-700 font-medium hover:border-slate-300 focus:outline-none focus:ring-1 focus:ring-slate-800 cursor-pointer shadow-2xs"
            >
              {GRANT_TYPE_OPTIONS.map((g) => (
                <option key={g} value={g}>
                  Grant Type: {g}
                </option>
              ))}
            </select>
          </div>

          {/* Leave Type */}
          <div className="relative">
            <select
              value={selectedLeaveType}
              onChange={(e) => setSelectedLeaveType(e.target.value)}
              className="h-8 pl-2.5 pr-7 text-xs rounded-lg border border-slate-200 bg-white text-slate-700 font-medium hover:border-slate-300 focus:outline-none focus:ring-1 focus:ring-slate-800 cursor-pointer shadow-2xs"
            >
              {LEAVE_TYPE_OPTIONS.map((l) => (
                <option key={l} value={l}>
                  Leave Type: {l}
                </option>
              ))}
            </select>
          </div>

          {/* Employee */}
          <div className="relative">
            <select
              value={selectedEmployee}
              onChange={(e) => setSelectedEmployee(e.target.value)}
              className="h-8 pl-2.5 pr-7 text-xs rounded-lg border border-slate-200 bg-white text-slate-700 font-medium hover:border-slate-300 focus:outline-none focus:ring-1 focus:ring-slate-800 cursor-pointer shadow-2xs"
            >
              <option value="All">Employee: All</option>
              <option value="T0031">Rajeev Dixit (T0031)</option>
              <option value="T0046">Dinesh Babu (T0046)</option>
              <option value="T0033">Manoj Biradari (T0033)</option>
              <option value="AR-DRV-1021">Ramesh Patel (AR-DRV-1021)</option>
              <option value="AR-DRV-1054">Suresh Sharma (AR-DRV-1054)</option>
            </select>
          </div>
        </div>

        {/* Grant Leave Button (Matching Image 2 on Right) */}
        <button
          type="button"
          onClick={() => setShowGrantModal(true)}
          className="h-8 px-4 py-1 text-xs font-semibold rounded-lg border border-blue-600 text-blue-600 hover:bg-blue-50 transition-colors flex items-center gap-1.5 cursor-pointer shadow-2xs"
        >
          <span>Grant Leave</span>
        </button>
      </div>

      {/* ── 4. Main Batch Workspace: Matching Image 2 Structure ── */}
      <div className="flex-1 p-3 sm:p-6 overflow-x-auto">
        <div className="bg-white rounded-xl border border-slate-200 shadow-2xs overflow-hidden min-w-[850px]">
          {/* Main Table Column Headers */}
          <div className="grid grid-cols-12 bg-slate-100/90 border-b border-slate-200 text-xs font-semibold text-slate-700 py-2.5 px-4 select-none">
            <div className="col-span-1 text-center">#</div>
            <div className="col-span-2 border-l border-slate-200/80 pl-4">Employee No</div>
            <div className="col-span-4 border-l border-slate-200/80 pl-4">Employee Name</div>
            <div className="col-span-2 border-l border-slate-200/80 pl-4">Status</div>
            <div className="col-span-1 border-l border-slate-200/80 pl-4">Joining Date</div>
            <div className="col-span-1 border-l border-slate-200/80 text-center">Days</div>
            <div className="col-span-1 border-l border-slate-200/80 text-center">Actions</div>
          </div>

          {/* Batches List */}
          <div className="divide-y divide-slate-200">
            {filteredBatches.map((batch) => {
              const isCollapsed = collapsedBatches.has(batch.batchId)

              return (
                <div key={batch.batchId} className="flex flex-col">
                  {/* Batch Header Bar (Exact match to Image 2) */}
                  <div
                    onClick={() => toggleBatchCollapse(batch.batchId)}
                    className="flex items-center justify-between px-4 py-2 bg-slate-50/90 border-b border-slate-200 text-xs cursor-pointer hover:bg-slate-100/70 transition-colors select-none"
                  >
                    <div className="flex items-center gap-4 flex-wrap">
                      {/* Collapse Toggle & Batch ID */}
                      <div className="flex items-center gap-2 font-bold text-slate-900">
                        <span className="w-4 h-4 rounded border border-slate-300 bg-white inline-flex items-center justify-center text-[11px] font-mono leading-none">
                          {isCollapsed ? '+' : '−'}
                        </span>
                        <span>Batch ID:{batch.batchId}</span>
                      </div>

                      {/* Period & Frequency */}
                      <div className="flex items-center gap-3 text-slate-600">
                        <span>Period:<strong>{batch.period}</strong></span>
                        <span>Frequency:<strong>{batch.frequency}</strong></span>
                      </div>

                      {/* Leave Type & Scheme */}
                      <div className="flex items-center gap-3 text-slate-600">
                        <span>Leave Type:<strong>{batch.leaveType}</strong></span>
                        <span>Scheme:<strong>{batch.scheme}</strong></span>
                      </div>

                      {/* Headcount */}
                      <div className="text-slate-700">
                        <span>Headcount:<strong>{batch.headcount}</strong></span>
                      </div>
                    </div>

                    {/* Delete Batch Icon & Timestamp */}
                    <div className="flex items-center gap-4">
                      <span className="text-[11px] text-slate-400 font-mono hidden md:inline">
                        Granted On:{batch.grantedOn}
                      </span>
                      <button
                        type="button"
                        onClick={(e) => handleDeleteBatch(batch.batchId, e)}
                        title="Delete this batch"
                        className="text-slate-400 hover:text-rose-600 p-1 rounded transition-colors cursor-pointer"
                      >
                        <span className="material-symbols-outlined text-[16px]">delete</span>
                      </button>
                    </div>
                  </div>

                  {/* Batch Sub-Rows Table (Image 2) */}
                  {!isCollapsed && (
                    <div className="divide-y divide-slate-100">
                      {batch.rows.map((row, idx) => (
                        <div
                          key={row.id}
                          className="grid grid-cols-12 items-center py-2.5 px-4 text-xs hover:bg-slate-50/70 transition-colors text-slate-800"
                        >
                          <div className="col-span-1 text-center font-mono text-slate-400">
                            {idx + 1}
                          </div>
                          <div className="col-span-2 font-mono font-medium text-slate-700 pl-4">
                            {row.employeeNo}
                          </div>
                          <div className="col-span-4 font-semibold text-slate-900 pl-4">
                            {row.name}
                          </div>
                          <div className="col-span-2 text-slate-600 pl-4">
                            {row.status}
                          </div>
                          <div className="col-span-1 text-slate-600 pl-4">
                            {row.joiningDate}
                          </div>
                          <div className="col-span-1 text-center font-bold text-slate-900 font-mono">
                            {row.days}
                          </div>
                          <div className="col-span-1 text-center">
                            <button
                              type="button"
                              onClick={() => handleDeleteRow(batch.batchId, row.id)}
                              title="Delete row"
                              className="text-slate-400 hover:text-rose-600 transition-colors cursor-pointer p-0.5"
                            >
                              <span className="material-symbols-outlined text-[15px]">delete</span>
                            </button>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )
            })}

            {filteredBatches.length === 0 && (
              <div className="py-12 text-center text-slate-400 text-xs">
                No leave grant batches match your filter criteria.
              </div>
            )}
          </div>

          {/* Footer Note */}
          <div className="px-4 py-2.5 border-t border-slate-200 bg-slate-50/60 flex items-center justify-between text-xs text-slate-600">
            <span className="font-semibold select-none">
              Showing {filteredBatches.length} batch(es) for {selectedPeriod}
            </span>
            <span className="text-[11px] text-slate-400">
              AutoRiders Leave Allotment & Granter Service
            </span>
          </div>
        </div>
      </div>

      {/* ── Modal: Grant Leave ── */}
      {showGrantModal && (
        <div className="fixed inset-0 bg-slate-900/40 backdrop-blur-xs flex items-center justify-center p-4 z-50 animate-in fade-in duration-150">
          <div className="bg-white rounded-2xl border border-slate-200 shadow-2xl w-full max-w-md p-5 flex flex-col gap-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <div className="flex items-center gap-2">
                <span className="material-symbols-outlined text-[20px] text-blue-600">assignment_turned_in</span>
                <h3 className="text-sm font-bold text-slate-900">Grant Leave</h3>
              </div>
              <button
                type="button"
                onClick={() => setShowGrantModal(false)}
                className="text-slate-400 hover:text-slate-700 cursor-pointer"
              >
                ✕
              </button>
            </div>

            <form onSubmit={handleGrantSubmit} className="flex flex-col gap-3 text-xs">
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Leave Type</label>
                <select
                  value={grantForm.leaveType}
                  onChange={(e) => setGrantForm({ ...grantForm, leaveType: e.target.value })}
                  className="w-full h-8 px-2.5 rounded-lg border border-slate-200 bg-white text-slate-800"
                >
                  <option value="Privilege Leave">Privilege Leave (PL)</option>
                  <option value="Casual Leave">Casual Leave (CL)</option>
                  <option value="Sick Leave">Sick Leave (SL)</option>
                  <option value="Earned Leave">Earned Leave (EL)</option>
                </select>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Frequency</label>
                  <select
                    value={grantForm.frequency}
                    onChange={(e) => setGrantForm({ ...grantForm, frequency: e.target.value })}
                    className="w-full h-8 px-2.5 rounded-lg border border-slate-200 bg-white text-slate-800"
                  >
                    <option value="Monthly">Monthly</option>
                    <option value="Quarterly">Quarterly</option>
                    <option value="Yearly">Yearly</option>
                    <option value="Ad-hoc">Ad-hoc</option>
                  </select>
                </div>

                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Grant Period</label>
                  <input
                    type="text"
                    value={grantForm.periodMonth}
                    onChange={(e) => setGrantForm({ ...grantForm, periodMonth: e.target.value })}
                    placeholder="e.g. Jan'26"
                    className="w-full h-8 px-2.5 rounded-lg border border-slate-200 bg-white text-slate-800"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Days to Grant</label>
                  <input
                    type="number"
                    min="0.5"
                    step="0.5"
                    value={grantForm.days}
                    onChange={(e) => setGrantForm({ ...grantForm, days: parseFloat(e.target.value) || 1 })}
                    className="w-full h-8 px-2.5 rounded-lg border border-slate-200 bg-white text-slate-800"
                  />
                </div>

                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Scheme</label>
                  <input
                    type="text"
                    value={grantForm.scheme}
                    onChange={(e) => setGrantForm({ ...grantForm, scheme: e.target.value })}
                    className="w-full h-8 px-2.5 rounded-lg border border-slate-200 bg-white text-slate-800"
                  />
                </div>
              </div>

              <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-100">
                <button
                  type="button"
                  onClick={() => setShowGrantModal(false)}
                  className="px-3.5 py-1.5 font-semibold text-slate-700 bg-slate-100 hover:bg-slate-200 rounded-lg cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="px-4 py-1.5 font-bold text-white bg-blue-600 hover:bg-blue-700 rounded-lg cursor-pointer shadow-xs"
                >
                  Execute Grant
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}
