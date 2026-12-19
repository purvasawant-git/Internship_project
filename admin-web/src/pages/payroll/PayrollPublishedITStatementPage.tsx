import { useState } from 'react'
import { ShowHelpButton, PageHelpBanner } from '../../components/common/PageHelpBanner'
import { PayrollRefreshButton } from '../../components/common/PayrollRefreshButton'
import { PayrollDriverSelectorPanel } from '../../components/payroll/PayrollDriverSelectorPanel'
import { usePayrollDriverFilter } from '../../hooks/usePayrollDriverFilter'

export default function PayrollPublishedITStatementPage() {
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

  const annualGross = driver.totalPackage * 12
  const standardDeduction = 75000 // Under FY 2025-26 New Regime
  const taxableIncome = Math.max(annualGross - standardDeduction, 0)
  const taxPayable = taxableIncome <= 700000 ? 0 : Math.round((taxableIncome - 700000) * 0.1)

  return (
    <div className="flex-1 flex flex-col min-h-[calc(100vh-3.75rem)] bg-slate-50">
      {/* ── Top Bar ── */}
      <div className="shrink-0 bg-white border-b border-slate-200 px-3 sm:px-6 py-2.5 shadow-2xs z-30 flex items-center justify-between">
        <div className="flex items-center gap-1.5 text-[13px] select-none">
          <span className="font-medium text-slate-500">Payroll</span>
          <span className="text-slate-300">/</span>
          <span className="font-medium text-slate-500">Published Info</span>
          <span className="text-slate-300">/</span>
          <span className="font-semibold text-slate-900 text-[17px]">IT Statement</span>
        </div>

        <div className="flex items-center gap-2">
          <PayrollRefreshButton label="IT statement refreshed" />
          <ShowHelpButton isOpen={showHelp} onToggle={() => setShowHelp((prev) => !prev)} />
        </div>
      </div>

      {/* Page Help Description */}
      <PageHelpBanner isOpen={showHelp}>
        On the <strong className="font-semibold text-slate-800">IT Statement</strong> page, inspect annual projected income tax computations, standard deductions, tax slab breakdowns, and TDS calculations under the current income tax regime.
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

        {/* Right Side: Tax Calculation Worksheet */}
        <div className="lg:col-span-8 bg-white rounded-xl border border-slate-200 shadow-2xs p-5 flex flex-col gap-4">
          <div className="border-b border-slate-100 pb-3 flex justify-between items-center">
            <div>
              <h3 className="text-sm font-bold text-slate-900">Income Tax Computation Worksheet</h3>
              <span className="text-xs text-slate-500">
                {driver.name} ({driver.empCode}) • PAN: {driver.pan} • New Tax Regime
              </span>
            </div>
            <div className="text-right">
              <span className="text-[10px] text-slate-400 block uppercase font-bold">Annual TDS Deducted</span>
              <span className="text-lg font-black font-mono text-emerald-700">₹{taxPayable}</span>
            </div>
          </div>

          <div className="overflow-x-auto border border-slate-200 rounded-lg">
            <table className="w-full text-left text-xs border-collapse">
              <thead className="bg-[#eef2f6] border-b border-slate-300 text-xs font-semibold text-slate-700 select-none">
                <tr>
                  <th className="py-3 px-4 border-r border-slate-300/80">Tax Computation Head</th>
                  <th className="py-3 px-4 text-right">Amount (₹)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 font-mono">
                <tr className="hover:bg-slate-50/80 transition-colors">
                  <td className="py-3.5 px-4 font-sans border-r border-slate-100">Gross Salary Income (Projected Annual)</td>
                  <td className="py-3.5 px-4 text-right">₹{annualGross.toLocaleString('en-IN')}</td>
                </tr>
                <tr className="hover:bg-slate-50/80 transition-colors">
                  <td className="py-3.5 px-4 font-sans border-r border-slate-100">Less: Standard Deduction (Section 16(ia))</td>
                  <td className="py-3.5 px-4 text-right text-rose-700">-₹{standardDeduction.toLocaleString('en-IN')}</td>
                </tr>
                <tr className="bg-slate-50 font-bold">
                  <td className="py-3.5 px-4 font-sans border-r border-slate-100">Net Taxable Income</td>
                  <td className="py-3.5 px-4 text-right text-slate-900">₹{taxableIncome.toLocaleString('en-IN')}</td>
                </tr>
                <tr className="hover:bg-slate-50/80 transition-colors">
                  <td className="py-3.5 px-4 font-sans border-r border-slate-100">Tax on Total Income (New Slab Rates)</td>
                  <td className="py-3.5 px-4 text-right">₹{taxPayable}</td>
                </tr>
                <tr className="hover:bg-slate-50/80 transition-colors">
                  <td className="py-3.5 px-4 font-sans border-r border-slate-100">Less: Rebate u/s 87A (Taxable Income &le; ₹7L)</td>
                  <td className="py-3.5 px-4 text-right text-emerald-700">-₹{taxPayable}</td>
                </tr>
                <tr className="bg-emerald-50 font-bold text-emerald-950">
                  <td className="py-3.5 px-4 font-sans border-r border-slate-100">Net Annual Tax Payable</td>
                  <td className="py-3.5 px-4 text-right">₹0.00</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  )
}
