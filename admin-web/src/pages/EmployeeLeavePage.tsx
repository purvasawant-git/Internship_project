import { useState, useMemo } from 'react'
import { useToast } from '../components/common/Toast'
import { PageHelpBanner, ShowHelpButton } from '../components/common/PageHelpBanner'

export interface EmployeeProfile {
  id: string
  name: string
  employeeNo: string
  category: string
  branch: string
  phone: string
  joiningDate: string
  status: string
}

export interface LeaveOverviewRow {
  code: string // e.g. "CL", "SL", "PL", "EL", "CO"
  leaveType: string // e.g. "Casual Leave", "Sick Leave"
  openingBalance: number // O/B
  granted: number
  availed: number
  applied: number
  leaveDeduction: number
  lapsed: number
  balance: number
}

export interface LeaveTransactionRecord {
  id: string
  code: string
  leaveType: string
  fromDate: string
  toDate: string
  days: number
  duration: 'Full Day' | 'First Half' | 'Second Half'
  reason: string
  status: 'Availed' | 'Approved' | 'Pending' | 'Rejected'
  appliedOn: string
  approvedBy?: string
}

// ── Dummy Employees Catalog ──────────────────────────────────────────────────
const EMPLOYEES: EmployeeProfile[] = []

// ── Dummy Leave Overview Records per Employee ────────────────────────────────
const INITIAL_LEAVE_OVERVIEW: Record<string, LeaveOverviewRow[]> = {
  'AR-DRV-1021': [
    { code: 'CL', leaveType: 'Casual Leave', openingBalance: 4, granted: 8, availed: 3, applied: 1, leaveDeduction: 0, lapsed: 0, balance: 8 },
    { code: 'SL', leaveType: 'Sick Leave', openingBalance: 2, granted: 6, availed: 2, applied: 0, leaveDeduction: 0, lapsed: 0, balance: 6 },
    { code: 'PL', leaveType: 'Privilege Leave', openingBalance: 8, granted: 12, availed: 5, applied: 0, leaveDeduction: 0, lapsed: 0, balance: 15 },
    { code: 'EL', leaveType: 'Earned Leave', openingBalance: 0, granted: 4, availed: 1, applied: 0, leaveDeduction: 0, lapsed: 0, balance: 3 },
    { code: 'CO', leaveType: 'Compensatory Off', openingBalance: 1, granted: 2, availed: 1, applied: 0, leaveDeduction: 0, lapsed: 0, balance: 2 },
  ],
  'AR-DRV-1054': [
    { code: 'CL', leaveType: 'Casual Leave', openingBalance: 3, granted: 8, availed: 4, applied: 0, leaveDeduction: 0, lapsed: 0, balance: 7 },
    { code: 'SL', leaveType: 'Sick Leave', openingBalance: 1, granted: 6, availed: 3, applied: 1, leaveDeduction: 0, lapsed: 0, balance: 3 },
    { code: 'PL', leaveType: 'Privilege Leave', openingBalance: 6, granted: 12, availed: 4, applied: 0, leaveDeduction: 0, lapsed: 0, balance: 14 },
    { code: 'EL', leaveType: 'Earned Leave', openingBalance: 2, granted: 4, availed: 2, applied: 0, leaveDeduction: 0, lapsed: 0, balance: 4 },
  ],
  'T0031': [
    { code: 'CL', leaveType: 'Casual Leave', openingBalance: 5, granted: 8, availed: 2, applied: 0, leaveDeduction: 0, lapsed: 0, balance: 11 },
    { code: 'SL', leaveType: 'Sick Leave', openingBalance: 4, granted: 6, availed: 1, applied: 0, leaveDeduction: 0, lapsed: 0, balance: 9 },
    { code: 'PL', leaveType: 'Privilege Leave', openingBalance: 14, granted: 12, availed: 6, applied: 2, leaveDeduction: 0, lapsed: 0, balance: 18 },
    { code: 'EL', leaveType: 'Earned Leave', openingBalance: 3, granted: 4, availed: 0, applied: 0, leaveDeduction: 0, lapsed: 0, balance: 7 },
  ],
}

// ── Dummy Granular Transactions per Employee ─────────────────────────────────
const INITIAL_TRANSACTIONS: Record<string, LeaveTransactionRecord[]> = {
  'AR-DRV-1021': [
    {
      id: 'tx-101',
      code: 'CL',
      leaveType: 'Casual Leave',
      fromDate: '01 Nov 2026',
      toDate: '01 Nov 2026',
      days: 1,
      duration: 'Full Day',
      reason: 'Family function in native village',
      status: 'Availed',
      appliedOn: '28 Oct 2026',
      approvedBy: 'Kishore Dave (Ops Lead)',
    },
    {
      id: 'tx-102',
      code: 'CL',
      leaveType: 'Casual Leave',
      fromDate: '14 Aug 2026',
      toDate: '15 Aug 2026',
      days: 2,
      duration: 'Full Day',
      reason: 'Personal work at taluka registrar office',
      status: 'Availed',
      appliedOn: '10 Aug 2026',
      approvedBy: 'Kishore Dave (Ops Lead)',
    },
    {
      id: 'tx-103',
      code: 'SL',
      leaveType: 'Sick Leave',
      fromDate: '12 May 2026',
      toDate: '13 May 2026',
      days: 2,
      duration: 'Full Day',
      reason: 'Viral fever & medical prescription rest',
      status: 'Availed',
      appliedOn: '12 May 2026',
      approvedBy: 'Kishore Dave (Ops Lead)',
    },
    {
      id: 'tx-104',
      code: 'PL',
      leaveType: 'Privilege Leave',
      fromDate: '20 Dec 2026',
      toDate: '24 Dec 2026',
      days: 5,
      duration: 'Full Day',
      reason: 'Annual family pilgrimage tour to Somnath',
      status: 'Approved',
      appliedOn: '01 Nov 2026',
      approvedBy: 'Kishore Dave (Ops Lead)',
    },
  ],
  'AR-DRV-1054': [
    {
      id: 'tx-201',
      code: 'SL',
      leaveType: 'Sick Leave',
      fromDate: '01 Nov 2026',
      toDate: '02 Nov 2026',
      days: 2,
      duration: 'Full Day',
      reason: 'Severe migraine recovery',
      status: 'Availed',
      appliedOn: '01 Nov 2026',
      approvedBy: 'Mehul Mehta (Ops Mgr)',
    },
  ],
}

const PERIOD_OPTIONS = [
  'Jan 2024 - Dec 2024',
  'Jan 2025 - Dec 2025',
  'Jan 2026 - Dec 2026',
  'Jan 2027 - Dec 2027',
]

const BRANCH_OPTIONS = [
  'All Branches',
  'Ahmedabad',
  'Mumbai',
  'Delhi',
  'Bangalore',
  'Pune',
  'Hyderabad',
]

export default function EmployeeLeavePage() {
  const { showToast } = useToast()

  // ── States ──
  const [selectedEmployeeNo, setSelectedEmployeeNo] = useState<string>('AR-DRV-1021')
  const [selectedPeriod, setSelectedPeriod] = useState<string>('Jan 2026 - Dec 2026')
  const [selectedBranch, setSelectedBranch] = useState<string>('All Branches')
  const [activeTab, setActiveTab] = useState<'Overview' | 'All'>('Overview')
  const [isRefreshing, setIsRefreshing] = useState(false)
  const [showHelp, setShowHelp] = useState(false)

  // ── Post Leave Transaction Modal State ──
  const [showPostModal, setShowPostModal] = useState(false)
  const [postForm, setPostForm] = useState({
    code: 'CL',
    fromDate: '2026-11-25',
    toDate: '2026-11-25',
    days: 1,
    duration: 'Full Day' as 'Full Day' | 'First Half' | 'Second Half',
    reason: '',
    status: 'Availed' as 'Availed' | 'Approved' | 'Pending',
  })

  // Current selected employee
  const selectedEmployee = useMemo<EmployeeProfile>(() => {
    return (
      EMPLOYEES.find((e) => e.employeeNo === selectedEmployeeNo) ||
      EMPLOYEES[0] || {
        id: 'empty',
        name: 'No Driver Selected',
        employeeNo: '-',
        category: '-',
        branch: '-',
        phone: '-',
        joiningDate: '-',
        status: 'Unassigned',
      }
    )
  }, [selectedEmployeeNo])

  // Overview rows for selected employee
  const overviewRows = useMemo(() => {
    return INITIAL_LEAVE_OVERVIEW[selectedEmployeeNo] || []
  }, [selectedEmployeeNo])

  // Transactions list for selected employee
  const transactions = useMemo(() => {
    return INITIAL_TRANSACTIONS[selectedEmployeeNo] || []
  }, [selectedEmployeeNo])

  // Totals for Overview Table
  const totals = useMemo(() => {
    return overviewRows.reduce(
      (acc, r) => ({
        openingBalance: acc.openingBalance + r.openingBalance,
        granted: acc.granted + r.granted,
        availed: acc.availed + r.availed,
        applied: acc.applied + r.applied,
        leaveDeduction: acc.leaveDeduction + r.leaveDeduction,
        lapsed: acc.lapsed + r.lapsed,
        balance: acc.balance + r.balance,
      }),
      { openingBalance: 0, granted: 0, availed: 0, applied: 0, leaveDeduction: 0, lapsed: 0, balance: 0 }
    )
  }, [overviewRows])

  // ── Actions ──
  const handleRefresh = () => {
    setIsRefreshing(true)
    setTimeout(() => {
      setIsRefreshing(false)
      showToast('Employee leave records synchronized', 'info')
    }, 400)
  }

  const handleDownload = () => {
    if (activeTab === 'Overview') {
      const headers = ['Code', 'Leave Type', 'O/B', 'Granted', 'Availed', 'Applied', 'Leave Deduction', 'Lapsed', 'Balance']
      const rows = overviewRows.map((r) => [
        r.code,
        `"${r.leaveType}"`,
        r.openingBalance,
        r.granted,
        r.availed,
        r.applied,
        r.leaveDeduction,
        r.lapsed,
        r.balance,
      ])
      const csv = [headers.join(','), ...rows.map((row) => row.join(','))].join('\n')
      const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `Employee_Leave_Overview_${selectedEmployee.employeeNo}_${selectedPeriod}.csv`
      document.body.appendChild(a)
      a.click()
      document.body.removeChild(a)
      URL.revokeObjectURL(url)
    } else {
      const headers = ['Code', 'Leave Type', 'From Date', 'To Date', 'Days', 'Duration', 'Reason', 'Status', 'Approved By']
      const rows = transactions.map((t) => [
        t.code,
        `"${t.leaveType}"`,
        t.fromDate,
        t.toDate,
        t.days,
        t.duration,
        `"${t.reason.replace(/"/g, '""')}"`,
        t.status,
        `"${t.approvedBy || ''}"`,
      ])
      const csv = [headers.join(','), ...rows.map((row) => row.join(','))].join('\n')
      const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `Employee_Leave_Transactions_${selectedEmployee.employeeNo}.csv`
      document.body.appendChild(a)
      a.click()
      document.body.removeChild(a)
      URL.revokeObjectURL(url)
    }
    showToast('Leave report downloaded successfully', 'success')
  }

  const handlePostTransactionSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    if (!postForm.reason.trim()) {
      showToast('Please enter a reason for the leave transaction', 'error')
      return
    }

    const leaveTypeMap: Record<string, string> = {
      CL: 'Casual Leave',
      SL: 'Sick Leave',
      PL: 'Privilege Leave',
      EL: 'Earned Leave',
      CO: 'Compensatory Off',
    }

    const newRecord: LeaveTransactionRecord = {
      id: `tx-${Date.now()}`,
      code: postForm.code,
      leaveType: leaveTypeMap[postForm.code] || 'Casual Leave',
      fromDate: postForm.fromDate,
      toDate: postForm.toDate,
      days: postForm.days,
      duration: postForm.duration,
      reason: postForm.reason,
      status: postForm.status,
      appliedOn: 'Today',
      approvedBy: 'Current Admin',
    }

    if (!INITIAL_TRANSACTIONS[selectedEmployeeNo]) {
      INITIAL_TRANSACTIONS[selectedEmployeeNo] = []
    }
    INITIAL_TRANSACTIONS[selectedEmployeeNo].unshift(newRecord)

    showToast(`Leave transaction posted for ${selectedEmployee.name}`, 'success')
    setShowPostModal(false)
    setPostForm({
      code: 'CL',
      fromDate: '2026-11-25',
      toDate: '2026-11-25',
      days: 1,
      duration: 'Full Day',
      reason: '',
      status: 'Availed',
    })
  }

  return (
    <div className="flex-1 flex flex-col min-h-[calc(100vh-3.75rem)] bg-slate-50">
      {/* ── 1. Top Bar: Path String on Left + Actions on Right ── */}
      <div className="shrink-0 bg-white border-b border-slate-200 px-3 sm:px-6 py-2.5 shadow-2xs z-30">
        <div className="flex items-center justify-between gap-3">
          {/* Path String */}
          <div className="flex items-center gap-1.5 text-xs select-none min-w-0">
            <span className="font-medium text-slate-500">Chauffeur Management</span>
            <span className="text-slate-300">/</span>
            <span className="font-medium text-slate-500">Leave</span>
            <span className="text-slate-300">/</span>
            <span className="font-bold text-slate-900 truncate">Employee Leave</span>
          </div>

          {/* Action Buttons: Export, Refresh & Show Help */}
          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={handleDownload}
              title="Export leave report"
              className="h-7.5 px-3 py-1 text-xs font-semibold text-slate-700 bg-white hover:bg-slate-50 border border-slate-200 rounded-lg shadow-2xs transition-colors flex items-center gap-1.5 cursor-pointer"
            >
              <span className="material-symbols-outlined text-[15px]">download</span>
              <span>Export</span>
            </button>

            <button
              type="button"
              onClick={handleRefresh}
              disabled={isRefreshing}
              title="Refresh leave data"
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
        The <strong className="font-semibold text-slate-800">Employee Leave</strong> page allows you to view chauffeur-specific leave balances, entitlements, and transaction history. Post manual leave adjustments or review approved leaves for individual chauffeurs.
      </PageHelpBanner>

      {/* ── 2. Top Filter Bar (Employee, Year/Period, Branch) ── */}
      <div className="bg-white border-b border-slate-200 px-3 sm:px-6 py-2.5 flex flex-wrap items-center justify-between gap-3 z-20 shadow-2xs">
        <div className="flex flex-wrap items-center gap-3">
          {/* Employee Selector */}
          <div className="w-64 sm:w-72">
            <label className="block text-[10px] font-semibold text-slate-400 uppercase tracking-wider mb-0.5">
              Select Chauffeur / Employee
            </label>
            <select
              value={selectedEmployeeNo}
              onChange={(e) => setSelectedEmployeeNo(e.target.value)}
              className="w-full h-8 px-2.5 py-1 text-xs rounded-lg border border-slate-200 bg-white text-slate-800 font-semibold focus:outline-none focus:ring-1 focus:ring-slate-800 cursor-pointer shadow-2xs"
            >
              {EMPLOYEES.map((emp) => (
                <option key={emp.employeeNo} value={emp.employeeNo}>
                  {emp.name} ({emp.employeeNo})
                </option>
              ))}
            </select>
          </div>

          {/* Period Selector (e.g. Jan 2026 - Dec 2026) */}
          <div className="w-48 sm:w-52">
            <label className="block text-[10px] font-semibold text-slate-400 uppercase tracking-wider mb-0.5">
              Leave Period
            </label>
            <select
              value={selectedPeriod}
              onChange={(e) => setSelectedPeriod(e.target.value)}
              className="w-full h-8 px-2.5 py-1 text-xs rounded-lg border border-slate-200 bg-white text-slate-800 font-bold focus:outline-none focus:ring-1 focus:ring-slate-800 cursor-pointer shadow-2xs"
            >
              {PERIOD_OPTIONS.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
          </div>

          {/* Branch Dropdown */}
          <div className="w-48">
            <label className="block text-[10px] font-semibold text-slate-400 uppercase tracking-wider mb-0.5">
              Branch
            </label>
            <select
              value={selectedBranch}
              onChange={(e) => setSelectedBranch(e.target.value)}
              className="w-full h-8 px-2.5 py-1 text-xs rounded-lg border border-slate-200 bg-white text-slate-700 font-medium focus:outline-none focus:ring-1 focus:ring-slate-800 cursor-pointer shadow-2xs"
            >
              {BRANCH_OPTIONS.map((b) => (
                <option key={b} value={b}>
                  {b}
                </option>
              ))}
            </select>
          </div>
        </div>
      </div>

      {/* ── 3. Main Workspace: Exact Layout matching Image 1 ── */}
      <div className="flex-1 p-3 sm:p-6 flex flex-col gap-4">
        <div className="bg-white rounded-xl border border-slate-200 shadow-2xs flex flex-col overflow-hidden">
          {/* Top Row matching Image 1: [Overview | All] Tabs on Left + [Post Leave Transaction] on Right */}
          <div className="px-4 py-2.5 border-b border-slate-200 flex flex-wrap items-center justify-between gap-3 bg-white">
            {/* Tabs: Overview | All */}
            <div className="inline-flex rounded-lg border border-slate-200 bg-slate-50/80 p-0.5 text-xs shadow-2xs">
              <button
                type="button"
                onClick={() => setActiveTab('Overview')}
                className={`px-4 py-1.5 rounded-md font-bold transition-all cursor-pointer ${
                  activeTab === 'Overview'
                    ? 'bg-white text-blue-700 shadow-xs border border-slate-200/80'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                Overview
              </button>
              <button
                type="button"
                onClick={() => setActiveTab('All')}
                className={`px-4 py-1.5 rounded-md font-bold transition-all cursor-pointer ${
                  activeTab === 'All'
                    ? 'bg-white text-blue-700 shadow-xs border border-slate-200/80'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                All
              </button>
            </div>

            {/* Action Buttons matching Image 1 */}
            <div className="flex items-center gap-2.5">
              {/* Post Leave Transaction Button */}
              <button
                type="button"
                onClick={() => setShowPostModal(true)}
                className="h-8 px-4 py-1 text-xs font-semibold rounded-lg border border-blue-600 text-blue-600 hover:bg-blue-50 transition-colors flex items-center gap-1.5 cursor-pointer shadow-2xs"
              >
                <span>Post Leave Transaction</span>
              </button>
            </div>
          </div>

          {/* ── Table Content ── */}
          {activeTab === 'Overview' ? (
            /* Table 1: Overview Table matching Image 1 Headers:
               Code | Leave Type | O/B | Granted | Availed | Applied | Leave Deduction | Lapsed | Balance */
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse min-w-[750px]">
                <thead>
                  <tr className="bg-slate-100/90 border-b border-slate-200 text-xs font-semibold text-slate-700 select-none">
                    <th className="py-2.5 px-4 w-20">Code</th>
                    <th className="py-2.5 px-4 border-l border-slate-200/80">Leave Type</th>
                    <th className="py-2.5 px-4 text-center border-l border-slate-200/80 w-20">O/B</th>
                    <th className="py-2.5 px-4 text-center border-l border-slate-200/80 w-24">Granted</th>
                    <th className="py-2.5 px-4 text-center border-l border-slate-200/80 w-24">Availed</th>
                    <th className="py-2.5 px-4 text-center border-l border-slate-200/80 w-24">Applied</th>
                    <th className="py-2.5 px-4 text-center border-l border-slate-200/80 w-32">Leave Deduction</th>
                    <th className="py-2.5 px-4 text-center border-l border-slate-200/80 w-24">Lapsed</th>
                    <th className="py-2.5 px-4 text-center border-l border-slate-200/80 w-28">Balance</th>
                  </tr>
                </thead>

                <tbody className="divide-y divide-slate-100 text-xs">
                  {overviewRows.map((row) => (
                    <tr key={row.code} className="hover:bg-slate-50/90 transition-colors group">
                      {/* Code */}
                      <td className="py-3 px-4 font-bold text-slate-900 font-mono">
                        {row.code}
                      </td>

                      {/* Leave Type */}
                      <td className="py-3 px-4 text-slate-800 font-medium border-l border-slate-100">
                        {row.leaveType}
                      </td>

                      {/* O/B (Opening Balance) */}
                      <td className="py-3 px-4 text-center font-mono text-slate-700 border-l border-slate-100">
                        {row.openingBalance}
                      </td>

                      {/* Granted */}
                      <td className="py-3 px-4 text-center font-mono text-blue-700 font-semibold border-l border-slate-100">
                        {row.granted}
                      </td>

                      {/* Availed */}
                      <td className="py-3 px-4 text-center font-mono text-rose-700 font-semibold border-l border-slate-100">
                        {row.availed}
                      </td>

                      {/* Applied */}
                      <td className="py-3 px-4 text-center font-mono text-amber-700 font-semibold border-l border-slate-100">
                        {row.applied}
                      </td>

                      {/* Leave Deduction */}
                      <td className="py-3 px-4 text-center font-mono text-slate-500 border-l border-slate-100">
                        {row.leaveDeduction}
                      </td>

                      {/* Lapsed */}
                      <td className="py-3 px-4 text-center font-mono text-slate-400 border-l border-slate-100">
                        {row.lapsed}
                      </td>

                      {/* Balance */}
                      <td className="py-3 px-4 text-center font-mono text-emerald-700 font-bold border-l border-slate-100">
                        {row.balance}
                      </td>
                    </tr>
                  ))}

                  {/* Summary Totals Row */}
                  <tr className="bg-slate-50 font-bold border-t-2 border-slate-200 text-xs text-slate-900">
                    <td className="py-3 px-4">Total</td>
                    <td className="py-3 px-4 border-l border-slate-200/80">—</td>
                    <td className="py-3 px-4 text-center font-mono border-l border-slate-200/80">{totals.openingBalance}</td>
                    <td className="py-3 px-4 text-center font-mono text-blue-700 border-l border-slate-200/80">{totals.granted}</td>
                    <td className="py-3 px-4 text-center font-mono text-rose-700 border-l border-slate-200/80">{totals.availed}</td>
                    <td className="py-3 px-4 text-center font-mono text-amber-700 border-l border-slate-200/80">{totals.applied}</td>
                    <td className="py-3 px-4 text-center font-mono border-l border-slate-200/80">{totals.leaveDeduction}</td>
                    <td className="py-3 px-4 text-center font-mono border-l border-slate-200/80">{totals.lapsed}</td>
                    <td className="py-3 px-4 text-center font-mono text-emerald-700 border-l border-slate-200/80">{totals.balance}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          ) : (
            /* Table 2: All Granular Transactions */
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse min-w-[700px]">
                <thead>
                  <tr className="bg-slate-100/90 border-b border-slate-200 text-xs font-semibold text-slate-700 select-none">
                    <th className="py-2.5 px-4 w-12 text-slate-400">#</th>
                    <th className="py-2.5 px-4">Leave Type</th>
                    <th className="py-2.5 px-4">From Date</th>
                    <th className="py-2.5 px-4">To Date</th>
                    <th className="py-2.5 px-4 w-16 text-center">Days</th>
                    <th className="py-2.5 px-4">Duration</th>
                    <th className="py-2.5 px-4">Reason / Notes</th>
                    <th className="py-2.5 px-4 w-28">Status</th>
                    <th className="py-2.5 px-4">Approver</th>
                  </tr>
                </thead>

                <tbody className="divide-y divide-slate-100 text-xs">
                  {transactions.map((tx, idx) => (
                    <tr key={tx.id} className="hover:bg-slate-50/90 transition-colors">
                      <td className="py-3 px-4 text-slate-400 font-mono">{idx + 1}</td>
                      <td className="py-3 px-4 font-semibold text-slate-900">
                        <span className="font-mono text-blue-600 mr-1.5">[{tx.code}]</span>
                        {tx.leaveType}
                      </td>
                      <td className="py-3 px-4 text-slate-700">{tx.fromDate}</td>
                      <td className="py-3 px-4 text-slate-700">{tx.toDate}</td>
                      <td className="py-3 px-4 text-center font-bold text-slate-900">{tx.days}</td>
                      <td className="py-3 px-4 text-slate-600">{tx.duration}</td>
                      <td className="py-3 px-4 text-slate-700 max-w-xs truncate">{tx.reason}</td>
                      <td className="py-3 px-4">
                        <span
                          className={`inline-block px-2 py-0.5 rounded text-[10px] font-bold ${
                            tx.status === 'Availed'
                              ? 'bg-rose-50 text-rose-700 border border-rose-200'
                              : tx.status === 'Approved'
                              ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                              : 'bg-amber-50 text-amber-700 border border-amber-200'
                          }`}
                        >
                          {tx.status}
                        </span>
                      </td>
                      <td className="py-3 px-4 text-slate-500 text-[11px]">{tx.approvedBy || '—'}</td>
                    </tr>
                  ))}

                  {transactions.length === 0 && (
                    <tr>
                      <td colSpan={9} className="py-12 text-center text-slate-400">
                        No transactions recorded for {selectedEmployee.name}. Click &quot;Post Leave Transaction&quot; to add one.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          )}

          {/* Table Footer */}
          <div className="px-4 py-2.5 border-t border-slate-200 bg-slate-50/60 flex items-center justify-between text-xs text-slate-600">
            <span className="font-semibold select-none">
              Showing records for {selectedEmployee.name} ({selectedEmployee.employeeNo}) • {selectedPeriod}
            </span>
            <span className="text-[11px] text-slate-400">
              AutoRiders Workforce Leave Ledger
            </span>
          </div>
        </div>
      </div>

      {/* ── Modal: Post Leave Transaction ── */}
      {showPostModal && (
        <div className="fixed inset-0 bg-slate-900/40 backdrop-blur-xs flex items-center justify-center p-4 z-50 animate-in fade-in duration-150">
          <div className="bg-white rounded-2xl border border-slate-200 shadow-2xl w-full max-w-lg p-5 flex flex-col gap-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <div className="flex items-center gap-2">
                <span className="material-symbols-outlined text-[20px] text-blue-600">post_add</span>
                <h3 className="text-sm font-bold text-slate-900">
                  Post Leave Transaction • {selectedEmployee.name}
                </h3>
              </div>
              <button
                type="button"
                onClick={() => setShowPostModal(false)}
                className="text-slate-400 hover:text-slate-700 cursor-pointer"
              >
                ✕
              </button>
            </div>

            <form onSubmit={handlePostTransactionSubmit} className="flex flex-col gap-3 text-xs">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Leave Type</label>
                  <select
                    value={postForm.code}
                    onChange={(e) => setPostForm({ ...postForm, code: e.target.value })}
                    className="w-full h-8 px-2.5 rounded-lg border border-slate-200 bg-white text-slate-800"
                  >
                    <option value="CL">Casual Leave (CL)</option>
                    <option value="SL">Sick Leave (SL)</option>
                    <option value="PL">Privilege Leave (PL)</option>
                    <option value="EL">Earned Leave (EL)</option>
                    <option value="CO">Compensatory Off (CO)</option>
                  </select>
                </div>

                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Transaction Status</label>
                  <select
                    value={postForm.status}
                    onChange={(e) => setPostForm({ ...postForm, status: e.target.value as any })}
                    className="w-full h-8 px-2.5 rounded-lg border border-slate-200 bg-white text-slate-800"
                  >
                    <option value="Availed">Availed</option>
                    <option value="Approved">Approved</option>
                    <option value="Pending">Pending</option>
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">From Date</label>
                  <input
                    type="date"
                    value={postForm.fromDate}
                    onChange={(e) => setPostForm({ ...postForm, fromDate: e.target.value })}
                    className="w-full h-8 px-2.5 rounded-lg border border-slate-200 bg-white text-slate-800"
                  />
                </div>

                <div>
                  <label className="block font-semibold text-slate-700 mb-1">To Date</label>
                  <input
                    type="date"
                    value={postForm.toDate}
                    onChange={(e) => setPostForm({ ...postForm, toDate: e.target.value })}
                    className="w-full h-8 px-2.5 rounded-lg border border-slate-200 bg-white text-slate-800"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Days</label>
                  <input
                    type="number"
                    min="0.5"
                    step="0.5"
                    value={postForm.days}
                    onChange={(e) => setPostForm({ ...postForm, days: parseFloat(e.target.value) || 1 })}
                    className="w-full h-8 px-2.5 rounded-lg border border-slate-200 bg-white text-slate-800"
                  />
                </div>

                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Duration</label>
                  <select
                    value={postForm.duration}
                    onChange={(e) => setPostForm({ ...postForm, duration: e.target.value as any })}
                    className="w-full h-8 px-2.5 rounded-lg border border-slate-200 bg-white text-slate-800"
                  >
                    <option value="Full Day">Full Day</option>
                    <option value="First Half">First Half</option>
                    <option value="Second Half">Second Half</option>
                  </select>
                </div>
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">Reason / Notes</label>
                <textarea
                  rows={2}
                  required
                  placeholder="Enter reason for leave transaction..."
                  value={postForm.reason}
                  onChange={(e) => setPostForm({ ...postForm, reason: e.target.value })}
                  className="w-full p-2 rounded-lg border border-slate-200 bg-white text-slate-800 focus:outline-none focus:ring-1 focus:ring-slate-800"
                />
              </div>

              <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-100">
                <button
                  type="button"
                  onClick={() => setShowPostModal(false)}
                  className="px-3.5 py-1.5 font-semibold text-slate-700 bg-slate-100 hover:bg-slate-200 rounded-lg cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="px-4 py-1.5 font-bold text-white bg-blue-600 hover:bg-blue-700 rounded-lg cursor-pointer shadow-xs"
                >
                  Save Transaction
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}
