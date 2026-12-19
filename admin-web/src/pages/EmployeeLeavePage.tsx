import { useState, useMemo, useEffect, useCallback } from 'react'
import { apiClient } from '../api/client'
import { useToast } from '../components/common/Toast'
import { getTodayIst } from '../utils/dateUtils'
import { useScopedBranchesAndCategories } from '../hooks/useScopedBranchesAndCategories'
import { PageHelpBanner, ShowHelpButton } from '../components/common/PageHelpBanner'

export interface EmployeeLeaveLedgerRow {
  driver_id: number
  driver_name: string
  mobile: string
  branch_id: number | null
  branch_name: string
  category_id: number | null
  category_name: string
  joining_date: string
  opening_balance: number
  applied: number
  granted: number
  availed: number
  leave_deduction: number
  lapsed: number
  balance: number
}

export default function EmployeeLeavePage() {
  const { showToast } = useToast()

  const todayIst = useMemo(() => getTodayIst(), [])
  const currentYearIst = Number(todayIst.slice(0, 4))
  const yearOptions = useMemo(
    () => [currentYearIst - 2, currentYearIst - 1, currentYearIst, currentYearIst + 1],
    [currentYearIst]
  )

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
  const [rows, setRows] = useState<EmployeeLeaveLedgerRow[]>([])

  const [searchQuery, setSearchQuery] = useState<string>('')
  const [selectedYear, setSelectedYear] = useState<number>(currentYearIst)
  const [isRefreshing, setIsRefreshing] = useState(false)
  const [showHelp, setShowHelp] = useState(false)

  const fetchEmployeeLedger = useCallback(async () => {
    setIsRefreshing(true)
    try {
      const params: Record<string, string | number> = { year: selectedYear }
      if (selectedBranch !== 'All') params.branch_id = Number(selectedBranch)
      if (selectedCategory !== 'All') params.category_id = Number(selectedCategory)
      if (searchQuery.trim()) params.search = searchQuery.trim()

      const res = await apiClient.get<{ items: EmployeeLeaveLedgerRow[] }>(
        '/v1/admin/leaves/employee',
        { params }
      )
      setRows(res.data?.items || [])
    } catch (err: any) {
      setRows([])
      showToast(err.response?.data?.detail || 'Failed to load employee leave ledger.', 'error')
    } finally {
      setIsRefreshing(false)
    }
  }, [selectedYear, selectedBranch, selectedCategory, searchQuery, showToast])

  useEffect(() => {
    fetchEmployeeLedger()
  }, [fetchEmployeeLedger])

  // Real-time refresh when tab/window regains focus after edits on Leave Calendar / Grantor / Attendance / Admin Tools
  useEffect(() => {
    const onFocus = () => {
      fetchEmployeeLedger()
    }
    const onVisibility = () => {
      if (document.visibilityState === 'visible') {
        fetchEmployeeLedger()
      }
    }
    const onTabActivated = (e: Event) => {
      const detail = (e as CustomEvent<{ pathname?: string }>).detail
      if (detail?.pathname === '/chauffeur/leave/employee') {
        fetchEmployeeLedger()
      }
    }
    window.addEventListener('focus', onFocus)
    window.addEventListener('tab:activated', onTabActivated)
    document.addEventListener('visibilitychange', onVisibility)
    return () => {
      window.removeEventListener('focus', onFocus)
      window.removeEventListener('tab:activated', onTabActivated)
      document.removeEventListener('visibilitychange', onVisibility)
    }
  }, [fetchEmployeeLedger])

  const handleRefresh = async () => {
    await fetchEmployeeLedger()
    showToast('Employee leave ledger synchronized', 'info')
  }

  const handleExport = () => {
    const headers = [
      'Chauffeur Name',
      'Opening Balance (O/B)',
      'Applied',
      'Granted',
      'Availed',
      'Leave Deduction',
      'Lapsed',
      'Balance',
    ]
    const csvRows = rows.map((r) => [
      `"${r.driver_name.replace(/"/g, '""')}"`,
      r.opening_balance,
      r.applied,
      r.granted,
      r.availed,
      r.leave_deduction,
      r.lapsed,
      r.balance,
    ])
    const csv = [headers.join(','), ...csvRows.map((row) => row.join(','))].join('\n')
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `Employee_Leave_${selectedYear}.csv`
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
    showToast(`Exported ${rows.length} chauffeur leave records`, 'success')
  }

  return (
    <div className="flex-1 flex flex-col min-h-[calc(100vh-3.75rem)] bg-slate-50 font-sans">
      {/* Top Bar */}
      <div className="shrink-0 bg-white border-b border-slate-200 px-3 sm:px-6 py-2.5 shadow-2xs z-30">
        <div className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-1.5 text-xs select-none min-w-0">
            <span className="font-medium text-slate-500">Chauffeur Management</span>
            <span className="text-slate-300">/</span>
            <span className="font-medium text-slate-500">Leave</span>
            <span className="text-slate-300">/</span>
            <span className="font-bold text-slate-900 truncate">Employee Leave</span>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={handleExport}
              title="Export employee leave ledger to CSV"
              className="h-9 px-3.5 text-[13px] font-medium text-slate-600 hover:text-slate-900 bg-white hover:bg-slate-50 border border-slate-200 rounded-[6px] shadow-2xs transition-colors flex items-center gap-1.5 cursor-pointer"
            >
              <span className="material-symbols-outlined text-[15px]">download</span>
              <span>Export</span>
            </button>

            <button
              type="button"
              onClick={handleRefresh}
              disabled={isRefreshing}
              title="Refresh employee leave ledger"
              className="h-9 w-9 p-1 text-slate-600 hover:text-slate-900 bg-white hover:bg-slate-50 border border-slate-200 rounded-[6px] shadow-2xs transition-colors flex items-center justify-center cursor-pointer shrink-0"
            >
              <span className={`material-symbols-outlined text-[16px] ${isRefreshing ? 'animate-spin' : ''}`}>
                refresh
              </span>
            </button>

            <ShowHelpButton isOpen={showHelp} onToggle={() => setShowHelp((prev) => !prev)} />
          </div>
        </div>
      </div>

      <PageHelpBanner isOpen={showHelp} onClose={() => setShowHelp(false)}>
        The <strong className="font-semibold text-slate-800">Employee Leave</strong> table derives every chauffeur&apos;s live leave ledger from their joining date, the global monthly policy in Admin Tools, mobile applications, Leave Grantor approvals, and Attendance absent days.
      </PageHelpBanner>

      {/* Top Filter Bar: Chauffeur/Employee | Year | Branch | Category */}
      <div className="bg-white border-b border-slate-200 px-4 sm:px-6 py-3 flex flex-wrap items-center gap-3 z-20 shadow-2xs">
        <div className="w-60 sm:w-64">
          <label className="block text-[11.5px] font-medium text-slate-500 uppercase tracking-wider mb-1">
            Chauffeur / Employee
          </label>
          <div className="relative">
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search chauffeur name, mobile..."
              title="Search chauffeurs within your RBAC scope"
              className="w-full h-9 pl-8 pr-7 text-[13px] rounded-[6px] border border-slate-300 bg-white text-slate-800 font-medium focus:outline-none focus:ring-1 focus:ring-slate-800 shadow-2xs"
            />
            <span className="material-symbols-outlined text-[15px] text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none">
              search
            </span>
            {searchQuery && (
              <button
                type="button"
                onClick={() => setSearchQuery('')}
                className="absolute right-2 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 cursor-pointer text-xs"
              >
                ✕
              </button>
            )}
          </div>
        </div>

        <div className="w-28">
          <label className="block text-[11.5px] font-medium text-slate-500 uppercase tracking-wider mb-1">
            Year
          </label>
          <select
            value={selectedYear}
            onChange={(e) => setSelectedYear(Number(e.target.value))}
            title="Filter leave calculations by year"
            className="w-full h-9 px-2.5 text-[13px] rounded-[6px] border border-slate-300 bg-white text-slate-800 font-semibold focus:outline-none focus:ring-1 focus:ring-slate-800 cursor-pointer shadow-2xs"
          >
            {yearOptions.map((yr) => (
              <option key={yr} value={yr}>
                {yr}
              </option>
            ))}
          </select>
        </div>

        <div className="w-48">
          <label className="block text-[11.5px] font-medium text-slate-500 uppercase tracking-wider mb-1">
            Branch
          </label>
          <select
            value={selectedBranch}
            disabled={isBranchLocked}
            onChange={(e) => setSelectedBranch(e.target.value)}
            title="Filter chauffeurs by branch"
            className="w-full h-9 px-3 text-[13px] rounded-[6px] border border-slate-300 bg-white text-slate-700 font-medium focus:outline-none focus:ring-1 focus:ring-slate-800 cursor-pointer shadow-2xs disabled:bg-slate-100 disabled:text-slate-500"
          >
            {!isBranchLocked && <option value="All">All Branches</option>}
            {branches.map((b) => (
              <option key={b.id} value={String(b.id)}>
                {b.name}
              </option>
            ))}
          </select>
        </div>

        <div className="w-52">
          <label className="block text-[11.5px] font-medium text-slate-500 uppercase tracking-wider mb-1">
            Category
          </label>
          <select
            value={selectedCategory}
            disabled={isCategoryLocked}
            onChange={(e) => setSelectedCategory(e.target.value)}
            title="Filter chauffeurs by ride category"
            className="w-full h-9 px-3 text-[13px] rounded-[6px] border border-slate-300 bg-white text-slate-700 font-medium focus:outline-none focus:ring-1 focus:ring-slate-800 cursor-pointer shadow-2xs disabled:bg-slate-100 disabled:text-slate-500"
          >
            {!isCategoryLocked && <option value="All">All Categories</option>}
            {filteredCategories.map((c) => (
              <option key={c.id} value={String(c.id)}>
                {c.name}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Full-width Flat Table */}
      <div className="flex-1 bg-white overflow-x-auto">
        <table className="w-full text-left border-collapse min-w-[850px]">
          <thead>
            <tr className="bg-slate-100/90 border-b border-slate-200 text-[12px] font-semibold text-slate-700 select-none">
              <th title="Chauffeur full name" className="py-2.5 px-4">Chauffeur Name</th>
              <th title="Months from joining date × monthly leave policy" className="py-2.5 px-4 text-center border-l border-slate-200/80">Opening Balance (O/B)</th>
              <th title="Leaves applied by the chauffeur via mobile app (pending)" className="py-2.5 px-4 text-center border-l border-slate-200/80">Applied</th>
              <th title="Leaves granted/approved by admin or operator" className="py-2.5 px-4 text-center border-l border-slate-200/80">Granted</th>
              <th title="Absent days recorded in Attendance" className="py-2.5 px-4 text-center border-l border-slate-200/80">Availed</th>
              <th title="Unpaid absent days not covered by granted leave (max(0, Availed - Granted))" className="py-2.5 px-4 text-center border-l border-slate-200/80">Leave Deduction</th>
              <th title="Opening balance exceeding the 45-day cap" className="py-2.5 px-4 text-center border-l border-slate-200/80">Lapsed</th>
              <th title="Remaining leave balance: (O/B after lapse) - Granted" className="py-2.5 px-4 text-center border-l border-slate-200/80">Balance</th>
            </tr>
          </thead>

          <tbody className="divide-y divide-slate-100 text-[13px]">
            {rows.map((row) => (
              <tr key={row.driver_id} className="hover:bg-slate-50/90 transition-colors">
                <td className="py-3 px-4 font-semibold text-slate-900">{row.driver_name}</td>
                <td className="py-3 px-4 text-center font-mono text-slate-700 border-l border-slate-100">{row.opening_balance}</td>
                <td className="py-3 px-4 text-center font-mono text-amber-700 font-semibold border-l border-slate-100">{row.applied}</td>
                <td className="py-3 px-4 text-center font-mono text-blue-700 font-semibold border-l border-slate-100">{row.granted}</td>
                <td className="py-3 px-4 text-center font-mono text-rose-700 font-semibold border-l border-slate-100">{row.availed}</td>
                <td className="py-3 px-4 text-center font-mono text-slate-700 border-l border-slate-100">{row.leave_deduction}</td>
                <td className="py-3 px-4 text-center font-mono text-slate-400 border-l border-slate-100">{row.lapsed}</td>
                <td className="py-3 px-4 text-center font-mono text-emerald-700 font-bold border-l border-slate-100">{row.balance}</td>
              </tr>
            ))}

            {rows.length === 0 && (
              <tr>
                <td colSpan={8} className="py-12 text-center text-slate-400">
                  {isRefreshing ? 'Loading employee leave records...' : 'No chauffeurs found for the selected filters.'}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}
