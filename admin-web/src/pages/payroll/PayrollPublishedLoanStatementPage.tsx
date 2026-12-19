import { useState } from 'react'
import { ShowHelpButton, PageHelpBanner } from '../../components/common/PageHelpBanner'
import { PayrollRefreshButton } from '../../components/common/PayrollRefreshButton'
import { PayrollDriverSelectorPanel } from '../../components/payroll/PayrollDriverSelectorPanel'
import { usePayrollDriverFilter } from '../../hooks/usePayrollDriverFilter'
import { INITIAL_LOAN_SCHEDULES } from '../../data/payrollData'

export interface LoanRepaymentItem {
  installmentNo: number
  date: string
  principalDeducted: number
  interestDeducted: number
  totalDeduction: number
  balanceRemaining: number
}

export default function PayrollPublishedLoanStatementPage() {
  const [showHelp, setShowHelp] = useState(false)
  const {
    selectedBranch,
    setSelectedBranch,
    selectedCategory,
    setSelectedCategory,
    setSelectedEmpCode,
    filteredDrivers,
    selectedDriver: driver,
  } = usePayrollDriverFilter()

  const schedule: LoanRepaymentItem[] = INITIAL_LOAN_SCHEDULES[driver?.empCode || ''] || []

  return (
    <div className="flex-1 flex flex-col min-h-[calc(100vh-3.75rem)] bg-slate-50">
      {/* ── Top Bar ── */}
      <div className="shrink-0 bg-white border-b border-slate-200 px-3 sm:px-6 py-2.5 shadow-2xs z-30 flex items-center justify-between">
        <div className="flex items-center gap-1.5 text-[13px] select-none">
          <span className="font-medium text-slate-500">Payroll</span>
          <span className="text-slate-300">/</span>
          <span className="font-medium text-slate-500">Published Info</span>
          <span className="text-slate-300">/</span>
          <span className="font-semibold text-slate-900 text-[17px]">Loan Statement</span>
        </div>

        <div className="flex items-center gap-2">
          <PayrollRefreshButton label="Loan statement refreshed" />
          <ShowHelpButton isOpen={showHelp} onToggle={() => setShowHelp((prev) => !prev)} />
        </div>
      </div>

      {/* Page Help Description */}
      <PageHelpBanner isOpen={showHelp}>
        On the <strong className="font-semibold text-slate-800">Loan Statement</strong> page, track chauffeur active loans, EMI amortization schedules, monthly principal/interest recoveries, and remaining ledger balances.
      </PageHelpBanner>

      <div className="flex-1 p-3 sm:p-6 grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        <PayrollDriverSelectorPanel
          drivers={filteredDrivers}
          activeEmpCode={driver.empCode}
          onSelect={setSelectedEmpCode}
          selectedBranch={selectedBranch}
          onBranchChange={setSelectedBranch}
          selectedCategory={selectedCategory}
          onCategoryChange={setSelectedCategory}
        />

        {/* Right Side: Loan Repayment Ledger */}
        <div className="lg:col-span-8 bg-white rounded-xl border border-slate-200 shadow-2xs p-5 flex flex-col gap-4">
          <div className="border-b border-slate-100 pb-3 flex justify-between items-center">
            <div>
              <h3 className="text-sm font-bold text-slate-900">Loan Ledger & Repayment Schedule</h3>
              <span className="text-xs text-slate-500">
                {driver.name} ({driver.empCode}) • Loan ID: LN-101
              </span>
            </div>
            <div className="text-right">
              <span className="text-[10px] text-slate-400 block uppercase font-bold">Outstanding Balance</span>
              <span className="text-lg font-black font-mono text-rose-700">₹19,400</span>
            </div>
          </div>

          <div className="overflow-x-auto border border-slate-200 rounded-lg">
            <table className="w-full text-left text-xs border-collapse">
              <thead className="bg-[#eef2f6] border-b border-slate-300 text-xs font-semibold text-slate-700 select-none">
                <tr>
                  <th className="py-3 px-4 border-r border-slate-300/80 text-center w-20">Inst. #</th>
                  <th className="py-3 px-4 border-r border-slate-300/80">Deduction Date</th>
                  <th className="py-3 px-4 text-right border-r border-slate-300/80">Principal Paid</th>
                  <th className="py-3 px-4 text-right border-r border-slate-300/80">Interest Paid</th>
                  <th className="py-3 px-4 text-right font-bold text-slate-800 border-r border-slate-300/80">Total EMI</th>
                  <th className="py-3 px-4 text-right">Remaining Balance</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 font-mono">
                {schedule.map((item) => (
                  <tr key={item.installmentNo} className="hover:bg-slate-50/80 transition-colors">
                    <td className="py-3.5 px-4 text-slate-400 text-center border-r border-slate-100">{item.installmentNo}</td>
                    <td className="py-3.5 px-4 text-slate-700 font-sans font-medium border-r border-slate-100">{item.date}</td>
                    <td className="py-3.5 px-4 text-right text-slate-800 border-r border-slate-100">₹{item.principalDeducted.toLocaleString('en-IN')}</td>
                    <td className="py-3.5 px-4 text-right text-slate-600 border-r border-slate-100">₹{item.interestDeducted.toLocaleString('en-IN')}</td>
                    <td className="py-3.5 px-4 text-right font-bold text-blue-700 bg-blue-50/20 border-r border-slate-100">₹{item.totalDeduction.toLocaleString('en-IN')}</td>
                    <td className="py-3.5 px-4 text-right font-semibold text-rose-700">₹{item.balanceRemaining.toLocaleString('en-IN')}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  )
}
