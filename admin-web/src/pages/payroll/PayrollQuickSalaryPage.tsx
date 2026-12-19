import { useState } from 'react'
import { STEADY_DRIVERS, calculatePT } from '../../data/payrollData'
import { useToast } from '../../components/common/Toast'
import { ShowHelpButton, PageHelpBanner } from '../../components/common/PageHelpBanner'
import { PayrollRefreshButton } from '../../components/common/PayrollRefreshButton'
import { PayrollSuperAdminFilters } from '../../components/payroll/PayrollSuperAdminFilters'

export default function PayrollQuickSalaryPage() {
  const { showToast } = useToast()
  const [showHelp, setShowHelp] = useState(false)
  const [isLocked, setIsLocked] = useState(false)
  const [search, setSearch] = useState('')
  const [selectedBranch, setSelectedBranch] = useState('All Branches')
  const [selectedCategory, setSelectedCategory] = useState('All Categories')

  const handleLockAndPublish = () => {
    setIsLocked(true)
    showToast('Payroll locked and published! Payslips are now available for employee access.', 'success')
  }

  const handleDownload = () => {
    showToast('Downloading Quick Salary Statement as spreadsheet (.xlsx)', 'info')
  }

  const rows = STEADY_DRIVERS.filter((d) => {
    if (selectedBranch !== 'All Branches' && d.branch !== selectedBranch) return false
    if (selectedCategory !== 'All Categories' && d.category !== selectedCategory) return false
    return true
  }).map((d, idx) => {
    const gross = d.totalPackage
    const pf = Math.round(d.basic * 0.12)
    const esic = gross <= 21000 ? Math.round(gross * 0.0075) : 0
    const pt = calculatePT(gross, d.state, d.gender)
    const loan = idx === 0 ? 2650 : idx === 1 ? 2083 : 0
    const totalDeductions = pf + esic + pt + loan
    const net = gross - totalDeductions

    return {
      empCode: d.empCode,
      name: d.name,
      designation: d.designation,
      branch: d.branch,
      gross,
      totalDeductions,
      net,
      bank: d.bankName,
      account: d.bankAccount,
    }
  }).filter(
    (r) =>
      r.name.toLowerCase().includes(search.toLowerCase()) ||
      r.empCode.toLowerCase().includes(search.toLowerCase())
  )

  const totalGrossSum = rows.reduce((acc, r) => acc + r.gross, 0)
  const totalDeductionsSum = rows.reduce((acc, r) => acc + r.totalDeductions, 0)
  const totalNetSum = rows.reduce((acc, r) => acc + r.net, 0)

  return (
    <div className="flex-1 flex flex-col min-h-[calc(100vh-3.75rem)] bg-white">
      {/* ── Top Bar ── */}
      <div className="shrink-0 bg-white border-b border-slate-200 px-3 sm:px-6 py-2.5 shadow-2xs z-30 flex items-center justify-between">
        <div className="flex items-center gap-1.5 text-[13px] select-none">
          <span className="font-medium text-slate-500">Payroll</span>
          <span className="text-slate-300">/</span>
          <span className="font-medium text-slate-500">Verify</span>
          <span className="text-slate-300">/</span>
          <span className="font-semibold text-slate-900 text-[17px]">Quick Salary Statement</span>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={handleDownload}
            className="h-7.5 px-3 py-1 text-xs font-semibold text-slate-700 bg-white hover:bg-slate-50 border border-slate-200 rounded-lg shadow-2xs transition-colors flex items-center gap-1 cursor-pointer"
          >
            <span className="material-symbols-outlined text-[15px]">download</span>
            <span>Export</span>
          </button>

          {!isLocked ? (
            <button
              type="button"
              onClick={handleLockAndPublish}
              className="h-7.5 px-4 py-1 text-xs font-bold text-white bg-rose-600 hover:bg-rose-700 rounded-lg shadow-2xs transition-all cursor-pointer flex items-center gap-1.5"
            >
              <span className="material-symbols-outlined text-[15px]">lock</span>
              <span>Lock & Publish</span>
            </button>
          ) : (
            <span className="h-7.5 px-3 py-1 text-xs font-bold text-rose-800 bg-rose-100 rounded-lg flex items-center gap-1 border border-rose-300">
              <span className="material-symbols-outlined text-[15px]">verified</span>
              <span>Locked & Published</span>
            </span>
          )}

          <PayrollRefreshButton label="Quick salary statement refreshed" />
          <ShowHelpButton isOpen={showHelp} onToggle={() => setShowHelp((prev) => !prev)} />
        </div>
      </div>

      {/* Page Help Description */}
      <PageHelpBanner isOpen={showHelp}>
        On the <strong className="font-semibold text-slate-800">Quick Salary Statement</strong> page, review pre-disbursement gross vs net earnings summaries, inspect driver payout breakdowns, and execute final payroll lock and slip publication.
      </PageHelpBanner>

      {/* Super Admin Branch & Category Filters */}
      <PayrollSuperAdminFilters
        selectedBranch={selectedBranch}
        onBranchChange={setSelectedBranch}
        selectedCategory={selectedCategory}
        onCategoryChange={setSelectedCategory}
        search={search}
        onSearchChange={setSearch}
        searchPlaceholder="Search driver name or code..."
      />

      {/* ── Summary KPI Cards ── */}
      <div className="bg-white border-b border-slate-200 px-3 sm:px-6 py-3 grid grid-cols-2 sm:grid-cols-4 gap-3 shadow-2xs">
        <div className="p-2.5 rounded-lg border border-slate-200 bg-slate-50/50">
          <span className="text-[10px] font-bold text-slate-700 uppercase tracking-wider block">Processed Drivers</span>
          <span className="text-lg font-bold text-slate-900 font-mono">{rows.length}</span>
        </div>
        <div className="p-2.5 rounded-lg border border-slate-200 bg-slate-50/50">
          <span className="text-[10px] font-bold text-slate-700 uppercase tracking-wider block">Total Gross Amount</span>
          <span className="text-lg font-bold text-slate-900 font-mono">₹{totalGrossSum.toLocaleString('en-IN')}</span>
        </div>
        <div className="p-2.5 rounded-lg border border-slate-200 bg-slate-50/50">
          <span className="text-[10px] font-bold text-slate-700 uppercase tracking-wider block">Total Deductions</span>
          <span className="text-lg font-bold text-slate-900 font-mono">₹{totalDeductionsSum.toLocaleString('en-IN')}</span>
        </div>
        <div className="p-2.5 rounded-lg border border-slate-200 bg-slate-50/50">
          <span className="text-[10px] font-bold text-slate-700 uppercase tracking-wider block">Net Payout Disbursement</span>
          <span className="text-lg font-bold text-slate-900 font-mono">₹{totalNetSum.toLocaleString('en-IN')}</span>
        </div>
      </div>

      {/* ── Full-Width Edge-to-Edge Fluid Table matching Salary Theme ── */}
      <div className="flex-1 flex flex-col bg-white overflow-hidden">
        <div className="flex-1 overflow-auto">
          <table className="w-full text-left border-collapse min-w-[750px]">
            <thead>
              <tr className="bg-[#eef2f6] border-b border-slate-300 text-xs font-semibold text-slate-900 select-none sticky top-0 z-20">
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
                <th className="bg-[#eef2f6] py-3 px-4 w-36 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-between gap-1">
                    <span>Branch</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="bg-[#eef2f6] py-3 px-4 text-right w-40 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-end gap-1">
                    <span>Gross Pay</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="bg-[#eef2f6] py-3 px-4 text-right w-40 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-end gap-1">
                    <span>Total Deductions</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
                <th className="bg-[#eef2f6] py-3 px-4 text-right w-44 cursor-pointer hover:bg-[#e4ebf3] transition-colors group font-normal text-slate-900">
                  <div className="flex items-center justify-end gap-1">
                    <span>Net Payable</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-xs text-slate-900">
              {rows.map((r) => (
                <tr key={r.empCode} className="hover:bg-slate-50/80 transition-colors">
                  <td className="py-3.5 px-4 font-mono font-bold text-slate-900 border-r border-slate-100">{r.empCode}</td>
                  <td className="py-3.5 px-4 font-semibold text-slate-900 border-r border-slate-100">{r.name}</td>
                  <td className="py-3.5 px-4 text-slate-900 border-r border-slate-100">{r.branch}</td>
                  <td className="py-3.5 px-4 text-right font-mono text-slate-900 border-r border-slate-100">
                    ₹{r.gross.toLocaleString('en-IN')}
                  </td>
                  <td className="py-3.5 px-4 text-right font-mono text-slate-900 border-r border-slate-100">
                    -₹{r.totalDeductions.toLocaleString('en-IN')}
                  </td>
                  <td className="py-3.5 px-4 text-right font-mono font-normal text-slate-900">
                    ₹{r.net.toLocaleString('en-IN')}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
