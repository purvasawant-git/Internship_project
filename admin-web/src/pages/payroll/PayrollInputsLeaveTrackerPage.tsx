import { useState, useRef, useEffect } from 'react'
import { STEADY_DRIVERS, INITIAL_LEAVE_TRACKER } from '../../data/payrollData'
import { ShowHelpButton, PageHelpBanner } from '../../components/common/PageHelpBanner'
import { PayrollRefreshButton } from '../../components/common/PayrollRefreshButton'
import { DualRangeSlider } from '../../components/common/DualRangeSlider'
import { PayrollSuperAdminFilters } from '../../components/payroll/PayrollSuperAdminFilters'

export interface LeaveTrackerRecord {
  empCode: string
  name: string
  designation: 'Driver'
  monthlyAccrual: number // 2.5 days
  fullDays: number // 2
  halfDays: number // 1
  storedLifetime: number // max 45
  availedThisYear: number
  currentBalance: number
  status: 'Accruing' | 'Capped at 45 Days'
}

export default function PayrollInputsLeaveTrackerPage() {
  const [showHelp, setShowHelp] = useState(false)
  const [search, setSearch] = useState('')
  const [selectedBranch, setSelectedBranch] = useState('All Branches')
  const [selectedCategory, setSelectedCategory] = useState('All Categories')

  // Advanced Filter Card state
  const [showFilterCard, setShowFilterCard] = useState(false)
  const [storedRange, setStoredRange] = useState<[number, number]>([0, 45])
  const [availedRange, setAvailedRange] = useState<[number, number]>([0, 45])
  const [balanceRange, setBalanceRange] = useState<[number, number]>([0, 45])
  const [capStatusFilter, setCapStatusFilter] = useState<'All' | 'Accruing' | 'Capped at 45 Days'>('All')
  const filterPopoverRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    function handleOutsideClick(e: MouseEvent) {
      if (filterPopoverRef.current && !filterPopoverRef.current.contains(e.target as Node)) {
        setShowFilterCard(false)
      }
    }
    if (showFilterCard) {
      document.addEventListener('mousedown', handleOutsideClick)
    }
    return () => document.removeEventListener('mousedown', handleOutsideClick)
  }, [showFilterCard])

  const hasActiveFilters =
    storedRange[0] > 0 ||
    storedRange[1] < 45 ||
    availedRange[0] > 0 ||
    availedRange[1] < 45 ||
    balanceRange[0] > 0 ||
    balanceRange[1] < 45 ||
    capStatusFilter !== 'All'

  const handleResetFilters = () => {
    setStoredRange([0, 45])
    setAvailedRange([0, 45])
    setBalanceRange([0, 45])
    setCapStatusFilter('All')
  }

  const [records] = useState<LeaveTrackerRecord[]>(INITIAL_LEAVE_TRACKER)

  const filteredRecords = records.filter((r) => {
    const driver = STEADY_DRIVERS.find((d) => d.empCode === r.empCode)
    const matchesSearch =
      r.name.toLowerCase().includes(search.toLowerCase()) ||
      r.empCode.toLowerCase().includes(search.toLowerCase())
    const matchesBranch =
      selectedBranch === 'All Branches' ||
      (driver && driver.branch.toLowerCase() === selectedBranch.toLowerCase())
    const matchesCategory =
      selectedCategory === 'All Categories' ||
      (driver && driver.category.toLowerCase() === selectedCategory.toLowerCase())
    const matchesStored =
      r.storedLifetime >= storedRange[0] && r.storedLifetime <= storedRange[1]
    const matchesAvailed =
      r.availedThisYear >= availedRange[0] && r.availedThisYear <= availedRange[1]
    const matchesBalance =
      r.currentBalance >= balanceRange[0] && r.currentBalance <= balanceRange[1]
    const matchesCapStatus =
      capStatusFilter === 'All' || r.status === capStatusFilter

    return (
      matchesSearch &&
      matchesBranch &&
      matchesCategory &&
      matchesStored &&
      matchesAvailed &&
      matchesBalance &&
      matchesCapStatus
    )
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
          <span className="font-semibold text-slate-900 text-[17px]">Leave Tracker</span>
        </div>

        <div className="flex items-center gap-3">
          <div className="text-[12px] text-slate-500">
            Showing <strong>{filteredRecords.length}</strong> chauffeurs
          </div>
          <PayrollRefreshButton label="Leave tracker refreshed" />
          <ShowHelpButton isOpen={showHelp} onToggle={() => setShowHelp((prev) => !prev)} />
        </div>
      </div>

      {/* Page Help Description */}
      <PageHelpBanner isOpen={showHelp}>
        On the <strong className="font-semibold text-slate-800">Leave Tracker</strong> page, monitor paid leave accruals (+2.5 days/month), full-day and half-day splits, lifetime accumulation balances, and automatic 45-day statutory cap enforcement across all chauffeurs.
      </PageHelpBanner>

      {/* ── Super Admin Branch & Category Filters + Search + Filter Popover Button ── */}
      <PayrollSuperAdminFilters
        selectedBranch={selectedBranch}
        onBranchChange={setSelectedBranch}
        selectedCategory={selectedCategory}
        onCategoryChange={setSelectedCategory}
        search={search}
        onSearchChange={setSearch}
        searchPlaceholder="Search driver name, employee code..."
        rightContent={
          <div ref={filterPopoverRef} className="relative">
            <button
              type="button"
              onClick={() => setShowFilterCard((prev) => !prev)}
              title="Filter leave balances and cap status"
              className={`relative h-8 w-8 flex items-center justify-center rounded-lg border transition-colors cursor-pointer shadow-2xs ${
                showFilterCard || hasActiveFilters
                  ? 'border-blue-600 bg-blue-50 text-blue-700'
                  : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50 hover:border-slate-300'
              }`}
            >
              {/* Clean Funnel Outline Icon matching attached img4 */}
              <svg
                className="w-4 h-4"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <polygon points="22 3 2 3 10 12.46 10 19 14 21 14 12.46 22 3" />
              </svg>
              {hasActiveFilters && (
                <span className="absolute -top-1 -right-1 w-2 h-2 rounded-full bg-rose-600 ring-2 ring-white" />
              )}
            </button>

            {/* Single Filter Card Popover */}
            {showFilterCard && (
              <div className="absolute right-0 top-10 w-80 sm:w-96 bg-white rounded-xl border border-slate-200 shadow-2xl p-4 z-40 flex flex-col gap-4 animate-in fade-in slide-in-from-top-1 duration-150">
                <div className="flex items-center justify-between border-b border-slate-100 pb-2.5">
                  <span className="text-xs font-bold text-slate-900">Filter Leave Records</span>
                  <button
                    type="button"
                    onClick={handleResetFilters}
                    className="text-[11px] font-semibold text-rose-600 hover:text-rose-700 cursor-pointer"
                  >
                    Reset All
                  </button>
                </div>

                {/* Range Sliders */}
                <DualRangeSlider
                  label="Lifetime Stored (Max 45)"
                  min={0}
                  max={45}
                  step={0.5}
                  value={storedRange}
                  onChange={setStoredRange}
                />

                <DualRangeSlider
                  label="Availed (YTD)"
                  min={0}
                  max={45}
                  step={0.5}
                  value={availedRange}
                  onChange={setAvailedRange}
                  unit="d"
                />

                <DualRangeSlider
                  label="Current Balance"
                  min={0}
                  max={45}
                  step={0.5}
                  value={balanceRange}
                  onChange={setBalanceRange}
                  unit="d"
                />

                {/* Cap Status Dropdown */}
                <div className="flex flex-col gap-1.5 pt-1 border-t border-slate-100">
                  <label className="text-xs font-semibold text-slate-700">Cap Status</label>
                  <select
                    value={capStatusFilter}
                    onChange={(e) =>
                      setCapStatusFilter(e.target.value as 'All' | 'Accruing' | 'Capped at 45 Days')
                    }
                    className="h-8 px-2.5 text-xs rounded-lg border border-slate-200 bg-white font-medium text-slate-800 focus:outline-none focus:ring-1 focus:ring-slate-800 cursor-pointer"
                  >
                    <option value="All">All Statuses</option>
                    <option value="Accruing">Accruing</option>
                    <option value="Capped at 45 Days">Capped at 45 Days</option>
                  </select>
                </div>
              </div>
            )}
          </div>
        }
      />

      {/* ── Full-Width Edge-to-Edge Fluid Table matching Salary Theme ── */}
      <div className="flex-1 flex flex-col bg-white overflow-hidden">
        <div className="flex-1 overflow-auto">
          <table className="w-full text-left border-collapse min-w-[950px]">
            <thead>
              <tr className="bg-[#eef2f6] border-b border-slate-300 text-xs font-semibold text-slate-700 select-none sticky top-0 z-20">
                <th className="bg-[#eef2f6] py-3 px-4 w-32 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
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
                <th className="bg-[#eef2f6] py-3 px-4 text-center w-40 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-center gap-1">
                    <span>Lifetime Stored (Max 45)</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="bg-[#eef2f6] py-3 px-4 text-center w-32 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-center gap-1">
                    <span>Availed (YTD)</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="bg-[#eef2f6] py-3 px-4 text-center w-36 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group font-bold text-slate-800">
                  <div className="flex items-center justify-center gap-1">
                    <span>Current Balance</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="bg-[#eef2f6] py-3 px-4 text-center w-40">Cap Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-xs">
              {filteredRecords.map((r) => (
                <tr key={r.empCode} className="hover:bg-slate-50/80 transition-colors">
                  <td className="py-3.5 px-4 font-mono font-bold text-slate-800 border-r border-slate-100">{r.empCode}</td>
                  <td className="py-3.5 px-4 font-semibold text-slate-900 border-r border-slate-100">{r.name}</td>
                  <td className="py-3.5 px-4 text-center font-mono font-semibold text-slate-800 border-r border-slate-100">
                    {r.storedLifetime} / 45.0
                  </td>
                  <td className="py-3.5 px-4 text-center font-mono text-slate-900 border-r border-slate-100">
                    {r.availedThisYear} days
                  </td>
                  <td className="py-3.5 px-4 text-center font-mono text-slate-900 border-r border-slate-100">
                    {r.currentBalance} days
                  </td>
                  <td className="py-3.5 px-4 text-center">
                    <span
                      className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                        r.status === 'Capped at 45 Days'
                          ? 'bg-amber-50 text-amber-800 border border-amber-200'
                          : 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                      }`}
                    >
                      {r.status}
                    </span>
                  </td>
                </tr>
              ))}
              {filteredRecords.length === 0 && (
                <tr>
                  <td colSpan={6} className="py-12 text-center text-slate-400 text-xs">
                    No leave records found matching current filters.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
