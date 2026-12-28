import { useState, useMemo, useEffect, useCallback } from 'react'
import { apiClient } from '../api/client'
import { useToast } from '../components/common/Toast'
import { PageHelpBanner } from '../components/common/PageHelpBanner'
import { PageTopBar } from '../components/common/PageChrome'
import { getTodayIst } from '../utils/dateUtils'

export interface LeaveGrantRow {
  id: string
  employeeNo: string
  name: string
  status: string
  joiningDate: string
  days: number
  reason?: string
}

export interface LeaveGrantBatch {
  batchId: number
  grantedOn: string
  period: string
  frequency: string
  leaveType: string
  scheme: string
  leaveStatus?: string
  headcount: number
  rows: LeaveGrantRow[]
}

const INITIAL_BATCHES: LeaveGrantBatch[] = []

const GRANT_TYPE_OPTIONS = ['All', 'Mobile Request', 'Ad-hoc']
const LEAVE_TYPE_OPTIONS = ['All', 'Casual Leave', 'Sick Leave', 'Half Day']
const STATUS_FILTER_OPTIONS = ['All', 'Pending', 'Approved', 'Rejected']
const PERIOD_OPTIONS = [
  'Jan 2024 - Dec 2024',
  'Jan 2025 - Dec 2025',
  'Jan 2026 - Dec 2026',
  'Jan 2027 - Dec 2027',
]

function extractYearFromPeriod(period: string): number {
  const match = period.match(/\b(20\d{2})\b/)
  return match ? parseInt(match[1], 10) : new Date().getFullYear()
}

export default function LeaveGranterPage() {
  const { showToast } = useToast()

  const [batches, setBatches] = useState<LeaveGrantBatch[]>(INITIAL_BATCHES)
  const [selectedGrantType, setSelectedGrantType] = useState<string>('All')
  const [selectedLeaveType, setSelectedLeaveType] = useState<string>('All')
  const [selectedStatusFilter, setSelectedStatusFilter] = useState<string>('All')
  const [selectedEmployee, setSelectedEmployee] = useState<string>('All')
  const [selectedPeriod, setSelectedPeriod] = useState<string>(() => {
    const yr = new Date().getFullYear()
    return PERIOD_OPTIONS.find((p) => p.includes(String(yr))) || 'Jan 2026 - Dec 2026'
  })
  const [collapsedBatches, setCollapsedBatches] = useState<Set<number>>(new Set())
  const [isRefreshing, setIsRefreshing] = useState<boolean>(false)
  const [showHelp, setShowHelp] = useState<boolean>(false)

  // Modal State
  const [showGrantModal, setShowGrantModal] = useState<boolean>(false)
  const [drivers, setDrivers] = useState<Array<{ id: number; name: string; mobile: string }>>([])
  const [selectedDriverIds, setSelectedDriverIds] = useState<number[]>([])
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false)
  const [grantForm, setGrantForm] = useState({
    leaveType: 'CL',
    durationType: 'full_day',
    fromDate: getTodayIst(),
    toDate: getTodayIst(),
    reason: 'Admin granted leave',
  })

  const fetchGrantBatches = useCallback(async () => {
    setIsRefreshing(true)
    try {
      const year = extractYearFromPeriod(selectedPeriod)
      const params: Record<string, string | number> = { year }
      if (selectedStatusFilter !== 'All') {
        params.status = selectedStatusFilter.toLowerCase()
      }
      const res = await apiClient.get<LeaveGrantBatch[]>('/v1/admin/leaves/grant', { params })
      setBatches(Array.isArray(res.data) ? res.data : [])
    } catch {
      showToast('Failed to load leave grant records', 'error')
    } finally {
      setIsRefreshing(false)
    }
  }, [selectedPeriod, selectedStatusFilter, showToast])

  const fetchDrivers = useCallback(async () => {
    try {
      const res = await apiClient.get<{ results?: Array<{ id: number; name: string; mobile: string }> } | Array<{ id: number; name: string; mobile: string }>>('/v1/admin/drivers', {
        params: { is_active: true, page_size: 200 },
      })
      const list = Array.isArray(res.data) ? res.data : (res.data?.results ?? [])
      setDrivers(list)
    } catch {
      // Non-fatal
    }
  }, [])

  useEffect(() => {
    fetchGrantBatches()
    fetchDrivers()
  }, [fetchGrantBatches, fetchDrivers])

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

  const handleDecision = async (rowId: string, decision: 'approved' | 'rejected') => {
    try {
      await apiClient.patch(`/v1/admin/leaves/calendar/${rowId}`, { status: decision })
      showToast(
        decision === 'approved' ? 'Leave granted and synced to Calendar' : 'Leave request rejected',
        'success'
      )
      await fetchGrantBatches()
    } catch {
      showToast(`Failed to ${decision === 'approved' ? 'approve' : 'reject'} leave request`, 'error')
    }
  }

  const handleDeleteBatch = async (batchId: number, e: React.MouseEvent) => {
    e.stopPropagation()
    const batch = batches.find((b) => b.batchId === batchId)
    if (!batch) return
    try {
      await Promise.all(batch.rows.map((r) => apiClient.delete(`/v1/admin/leaves/calendar/${r.id}`)))
      setBatches((prev) => prev.filter((b) => b.batchId !== batchId))
      showToast(`Batch #${batchId} deleted successfully`, 'success')
    } catch {
      showToast('Failed to delete batch', 'error')
    }
  }

  const handleDeleteRow = async (batchId: number, rowId: string) => {
    try {
      await apiClient.delete(`/v1/admin/leaves/calendar/${rowId}`)
      setBatches((prev) =>
        prev
          .map((b) => {
            if (b.batchId !== batchId) return b
            const newRows = b.rows.filter((r) => r.id !== rowId)
            return { ...b, rows: newRows, headcount: newRows.length }
          })
          .filter((b) => b.rows.length > 0)
      )
      showToast('Employee leave grant record removed', 'success')
    } catch {
      showToast('Failed to remove leave record', 'error')
    }
  }

  const handleGrantSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (selectedDriverIds.length === 0) {
      showToast('Please select at least one chauffeur', 'error')
      return
    }
    setIsSubmitting(true)
    try {
      const res = await apiClient.post<{ granted_records: number }>('/v1/admin/leaves/grant', {
        driver_ids: selectedDriverIds,
        from_date: grantForm.fromDate,
        to_date: grantForm.durationType === 'full_day' ? grantForm.toDate : grantForm.fromDate,
        leave_type: grantForm.leaveType,
        duration_type: grantForm.durationType,
        reason: grantForm.reason.trim() || 'Admin granted leave',
      })
      showToast(`Successfully granted ${res.data.granted_records} leave record(s)`, 'success')
      setShowGrantModal(false)
      setSelectedDriverIds([])
      await fetchGrantBatches()
    } catch {
      showToast('Failed to grant leaves', 'error')
    } finally {
      setIsSubmitting(false)
    }
  }

  const handleRefresh = () => {
    fetchGrantBatches()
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
    <div className="flex-1 flex flex-col min-h-[calc(100vh-3.75rem)] bg-white font-['Inter',sans-serif]">
      <PageTopBar
        breadcrumbs={['Chauffeur Management', 'Leave', 'Leave Granter']}
        onRefresh={handleRefresh}
        refreshing={isRefreshing}
        refreshTitle="Refresh granter records"
        showHelp={showHelp}
        onToggleHelp={() => setShowHelp((prev) => !prev)}
        actions={
          <button
            type="button"
            onClick={handleExport}
            title="Export to Excel"
            className="h-9 px-3.5 text-[13px] font-medium text-slate-700 bg-white hover:bg-slate-50 border border-slate-300 rounded-[6px] transition-colors flex items-center gap-1.5 cursor-pointer"
          >
            <span className="material-symbols-outlined text-[16px]">download</span>
            <span>Export</span>
          </button>
        }
      />

      {/* ── Help / Description Banner (Toggled via 'Show Help') ── */}
      <PageHelpBanner isOpen={showHelp} onClose={() => setShowHelp(false)}>
        The <strong className="font-semibold text-slate-800">Leave Granter</strong> page facilitates batch allocation of periodic leave quotas (earned leaves, annual leaves, and special privileges) to eligible chauffeurs based on policy criteria and service tenure.
      </PageHelpBanner>

      {/* ── Filters & Action Bar (Calendar beside Grant Leave) ── */}
      <div className="bg-slate-50/70 border-b border-slate-200 px-3 sm:px-6 py-2.5 flex flex-wrap items-center justify-between gap-3 z-10">
        <div className="flex flex-wrap items-center gap-2.5">
          {/* Grant Type */}
          <div className="relative">
            <select
              value={selectedGrantType}
              onChange={(e) => setSelectedGrantType(e.target.value)}
              className="h-9 pl-3 pr-7 text-[13px] rounded-[6px] border border-slate-300 bg-white text-slate-800 hover:border-slate-400 focus:outline-none focus:border-rose-500 cursor-pointer"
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
              className="h-9 pl-3 pr-7 text-[13px] rounded-[6px] border border-slate-300 bg-white text-slate-800 hover:border-slate-400 focus:outline-none focus:border-rose-500 cursor-pointer"
            >
              {LEAVE_TYPE_OPTIONS.map((l) => (
                <option key={l} value={l}>
                  Leave Type: {l}
                </option>
              ))}
            </select>
          </div>

          {/* Status Filter */}
          <div className="relative">
            <select
              value={selectedStatusFilter}
              onChange={(e) => setSelectedStatusFilter(e.target.value)}
              className="h-9 pl-3 pr-7 text-[13px] rounded-[6px] border border-slate-300 bg-white text-slate-800 hover:border-slate-400 focus:outline-none focus:border-rose-500 cursor-pointer"
            >
              {STATUS_FILTER_OPTIONS.map((s) => (
                <option key={s} value={s}>
                  Status: {s}
                </option>
              ))}
            </select>
          </div>

          {/* Search Employee */}
          <div className="relative">
            <input
              type="text"
              value={selectedEmployee === 'All' ? '' : selectedEmployee}
              onChange={(e) => setSelectedEmployee(e.target.value || 'All')}
              placeholder="Search employee name or ID..."
              title="Search employees in granted batches"
              className="h-9 px-3 text-[13px] rounded-[6px] border border-slate-300 bg-white text-slate-700 font-medium focus:outline-none focus:ring-1 focus:ring-slate-800 shadow-2xs w-56"
            />
          </div>
        </div>

        {/* Calendar / Period beside Grant Leave */}
        <div className="flex flex-wrap items-center gap-2.5">
          <div className="w-52">
            <select
              value={selectedPeriod}
              onChange={(e) => setSelectedPeriod(e.target.value)}
              className="w-full h-9 px-3 text-[13px] rounded-[6px] border border-slate-300 bg-white text-slate-800 font-medium focus:outline-none focus:border-rose-500 cursor-pointer"
            >
              {PERIOD_OPTIONS.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
          </div>
          <button
            type="button"
            onClick={() => setShowGrantModal(true)}
            title="Grant leave credits to selected chauffeurs in bulk"
            className="h-9 px-4 text-[13px] font-semibold rounded-[6px] border border-blue-600 text-blue-600 bg-white hover:bg-blue-50 transition-colors flex items-center gap-1.5 cursor-pointer"
          >
            <span>Grant Leave</span>
          </button>
        </div>
      </div>

      {/* ── 4. Main Batch Workspace: Matching Image 2 Structure ── */}
      <div className="flex-1 p-3 sm:p-6 overflow-x-auto">
        <div className="bg-white rounded-xl border border-slate-200 shadow-2xs overflow-hidden min-w-[850px]">
          {/* Main Table Column Headers */}
          <div className="grid grid-cols-12 bg-slate-100/90 border-b border-slate-200 text-xs font-semibold text-slate-700 py-2.5 px-4 select-none">
            <div title="Row serial number" className="col-span-1 text-center">#</div>
            <div title="Chauffeur employee ID / code" className="col-span-2 border-l border-slate-200/80 pl-4">Employee No</div>
            <div title="Chauffeur full name" className="col-span-4 border-l border-slate-200/80 pl-4">Employee Name</div>
            <div title="Current employment / active status" className="col-span-2 border-l border-slate-200/80 pl-4">Status</div>
            <div title="Chauffeur joining date" className="col-span-1 border-l border-slate-200/80 pl-4">Joining Date</div>
            <div title="Number of leave days granted in this batch" className="col-span-1 border-l border-slate-200/80 text-center">Days</div>
            <div title="Remove individual grant record" className="col-span-1 border-l border-slate-200/80 text-center">Actions</div>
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
                          <div className="col-span-2 pl-4">
                            <span
                              className={`inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-semibold ${
                                row.status === 'Pending'
                                  ? 'bg-amber-100 text-amber-800'
                                  : row.status === 'Rejected'
                                  ? 'bg-rose-100 text-rose-700'
                                  : 'bg-emerald-100 text-emerald-700'
                              }`}
                            >
                              {row.status}
                            </span>
                          </div>
                          <div className="col-span-1 text-slate-600 pl-4">
                            {row.joiningDate}
                          </div>
                          <div className="col-span-1 text-center font-bold text-slate-900 font-mono">
                            {row.days}
                          </div>
                          <div className="col-span-1 flex items-center justify-center gap-1">
                            {row.status === 'Pending' && (
                              <>
                                <button
                                  type="button"
                                  onClick={() => handleDecision(row.id, 'approved')}
                                  title="Grant / Approve leave"
                                  className="text-emerald-600 hover:text-emerald-800 transition-colors cursor-pointer p-0.5"
                                >
                                  <span className="material-symbols-outlined text-[17px]">check_circle</span>
                                </button>
                                <button
                                  type="button"
                                  onClick={() => handleDecision(row.id, 'rejected')}
                                  title="Reject leave"
                                  className="text-amber-600 hover:text-rose-600 transition-colors cursor-pointer p-0.5"
                                >
                                  <span className="material-symbols-outlined text-[17px]">cancel</span>
                                </button>
                              </>
                            )}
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
        <div className="fixed inset-0 bg-slate-900/40 flex items-center justify-center p-4 z-50">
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
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Leave Type</label>
                  <select
                    value={grantForm.leaveType}
                    onChange={(e) => setGrantForm({ ...grantForm, leaveType: e.target.value })}
                    className="w-full h-8 px-2.5 rounded-lg border border-slate-200 bg-white text-slate-800"
                  >
                    <option value="CL">Casual Leave (CL)</option>
                    <option value="SL">Sick Leave (SL)</option>
                    <option value="HALF_DAY">Half Day (0.5d)</option>
                  </select>
                </div>

                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Duration Type</label>
                  <select
                    value={grantForm.durationType}
                    onChange={(e) => setGrantForm({ ...grantForm, durationType: e.target.value })}
                    className="w-full h-8 px-2.5 rounded-lg border border-slate-200 bg-white text-slate-800"
                  >
                    <option value="full_day">Full Day</option>
                    <option value="first_half">First Half</option>
                    <option value="second_half">Second Half</option>
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">From Date</label>
                  <input
                    type="date"
                    value={grantForm.fromDate}
                    onChange={(e) => setGrantForm({ ...grantForm, fromDate: e.target.value })}
                    className="w-full h-8 px-2.5 rounded-lg border border-slate-200 bg-white text-slate-800"
                  />
                </div>

                <div>
                  <label className="block font-semibold text-slate-700 mb-1">To Date</label>
                  <input
                    type="date"
                    disabled={grantForm.durationType !== 'full_day'}
                    value={grantForm.durationType === 'full_day' ? grantForm.toDate : grantForm.fromDate}
                    onChange={(e) => setGrantForm({ ...grantForm, toDate: e.target.value })}
                    className="w-full h-8 px-2.5 rounded-lg border border-slate-200 bg-white text-slate-800 disabled:bg-slate-100"
                  />
                </div>
              </div>

              <div>
                <div className="flex items-center justify-between mb-1">
                  <label className="font-semibold text-slate-700">Chauffeurs ({selectedDriverIds.length} selected)</label>
                  <button
                    type="button"
                    onClick={() =>
                      setSelectedDriverIds(
                        selectedDriverIds.length === drivers.length ? [] : drivers.map((d) => d.id)
                      )
                    }
                    className="text-[11px] font-semibold text-blue-600 hover:underline cursor-pointer"
                  >
                    {selectedDriverIds.length === drivers.length ? 'Clear All' : 'Select All'}
                  </button>
                </div>
                <div className="max-h-36 overflow-y-auto border border-slate-200 rounded-lg divide-y divide-slate-100 p-1">
                  {drivers.map((drv) => {
                    const checked = selectedDriverIds.includes(drv.id)
                    return (
                      <label
                        key={drv.id}
                        className="flex items-center gap-2 px-2 py-1.5 hover:bg-slate-50 cursor-pointer"
                      >
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() =>
                            setSelectedDriverIds((prev) =>
                              checked ? prev.filter((id) => id !== drv.id) : [...prev, drv.id]
                            )
                          }
                        />
                        <span className="font-medium text-slate-800">{drv.name}</span>
                        <span className="text-slate-400 font-mono text-[11px] ml-auto">{drv.mobile}</span>
                      </label>
                    )
                  })}
                  {drivers.length === 0 && (
                    <div className="py-3 text-center text-slate-400">No active chauffeurs loaded</div>
                  )}
                </div>
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">Reason</label>
                <input
                  type="text"
                  value={grantForm.reason}
                  onChange={(e) => setGrantForm({ ...grantForm, reason: e.target.value })}
                  className="w-full h-8 px-2.5 rounded-lg border border-slate-200 bg-white text-slate-800"
                />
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
                  disabled={isSubmitting}
                  className="px-4 py-1.5 font-bold text-white bg-blue-600 hover:bg-blue-700 disabled:opacity-50 rounded-lg cursor-pointer shadow-xs"
                >
                  {isSubmitting ? 'Granting...' : 'Execute Grant'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}
