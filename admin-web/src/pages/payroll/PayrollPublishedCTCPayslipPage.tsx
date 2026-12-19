import { useState } from 'react'
import { ShowHelpButton, PageHelpBanner } from '../../components/common/PageHelpBanner'
import { PayrollRefreshButton } from '../../components/common/PayrollRefreshButton'
import { PayrollDriverSelectorPanel } from '../../components/payroll/PayrollDriverSelectorPanel'
import { usePayrollDriverFilter } from '../../hooks/usePayrollDriverFilter'

export default function PayrollPublishedCTCPayslipPage() {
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

  const monthlyGross = driver.totalPackage
  const annualGross = monthlyGross * 12
  const employerPFAnnual = Math.round(driver.basic * 0.12) * 12
  const gratuityAnnual = Math.round((driver.basic * 15) / 26)
  const insuranceAnnual = 6000
  const totalAnnualCTC = annualGross + employerPFAnnual + gratuityAnnual + insuranceAnnual

  return (
    <div className="flex-1 flex flex-col min-h-[calc(100vh-3.75rem)] bg-slate-50">
      {/* ── Top Bar ── */}
      <div className="shrink-0 bg-white border-b border-slate-200 px-3 sm:px-6 py-2.5 shadow-2xs z-30 flex items-center justify-between">
        <div className="flex items-center gap-1.5 text-[13px] select-none">
          <span className="font-medium text-slate-500">Payroll</span>
          <span className="text-slate-300">/</span>
          <span className="font-medium text-slate-500">Published Info</span>
          <span className="text-slate-300">/</span>
          <span className="font-semibold text-slate-900 text-[17px]">CTC Payslip</span>
        </div>

        <div className="flex items-center gap-2">
          <PayrollRefreshButton label="CTC payslip refreshed" />
          <ShowHelpButton isOpen={showHelp} onToggle={() => setShowHelp((prev) => !prev)} />
        </div>
      </div>

      {/* Page Help Description */}
      <PageHelpBanner isOpen={showHelp}>
        On the <strong className="font-semibold text-slate-800">CTC Payslip</strong> page, review complete Cost-to-Company compensation packages including annual gross salary, statutory employer PF contributions, gratuity, and group insurances.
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

        {/* Right Side: Annual CTC Breakdown */}
        <div className="lg:col-span-8 bg-white rounded-xl border border-slate-200 shadow-2xs p-5 flex flex-col gap-4">
          <div className="border-b border-slate-100 pb-3 flex justify-between items-center">
            <div>
              <h3 className="text-sm font-bold text-slate-900">Annual CTC Breakdown</h3>
              <span className="text-xs text-slate-500">
                {driver.name} ({driver.empCode}) • {driver.designation}
              </span>
            </div>
            <div className="text-right">
              <span className="text-[10px] text-slate-400 block uppercase font-bold">Total Cost to Company</span>
              <span className="text-lg font-black font-mono text-blue-700">
                ₹{totalAnnualCTC.toLocaleString('en-IN')} / yr
              </span>
            </div>
          </div>

          <div className="overflow-x-auto border border-slate-200 rounded-lg">
            <table className="w-full text-left text-xs border-collapse">
              <thead className="bg-[#eef2f6] border-b border-slate-300 text-xs font-semibold text-slate-700 select-none">
                <tr>
                  <th className="py-3 px-5 border-r border-slate-300/80">Salary Component</th>
                  <th className="py-3 px-5 text-right border-r border-slate-300/80">Monthly (₹)</th>
                  <th className="py-3 px-5 text-right">Annualized (₹)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                <tr className="hover:bg-slate-50/80 transition-colors">
                  <td className="py-3.5 px-5 border-r border-slate-100 font-medium text-slate-800">Basic Salary</td>
                  <td className="py-3.5 px-5 text-right font-mono border-r border-slate-100">{driver.basic.toLocaleString('en-IN')}</td>
                  <td className="py-3.5 px-5 text-right font-mono">{(driver.basic * 12).toLocaleString('en-IN')}</td>
                </tr>
                <tr className="hover:bg-slate-50/80 transition-colors">
                  <td className="py-3.5 px-5 border-r border-slate-100 font-medium text-slate-800">HRA</td>
                  <td className="py-3.5 px-5 text-right font-mono border-r border-slate-100">{driver.hra.toLocaleString('en-IN')}</td>
                  <td className="py-3.5 px-5 text-right font-mono">{(driver.hra * 12).toLocaleString('en-IN')}</td>
                </tr>
                <tr className="hover:bg-slate-50/80 transition-colors">
                  <td className="py-3.5 px-5 border-r border-slate-100 font-medium text-slate-800">Conveyance Allowance</td>
                  <td className="py-3.5 px-5 text-right font-mono border-r border-slate-100">{driver.convenience.toLocaleString('en-IN')}</td>
                  <td className="py-3.5 px-5 text-right font-mono">{(driver.convenience * 12).toLocaleString('en-IN')}</td>
                </tr>
                <tr className="hover:bg-slate-50/80 transition-colors">
                  <td className="py-3.5 px-5 border-r border-slate-100 font-medium text-slate-800">Other Allowance</td>
                  <td className="py-3.5 px-5 text-right font-mono border-r border-slate-100">{driver.otherAllowance.toLocaleString('en-IN')}</td>
                  <td className="py-3.5 px-5 text-right font-mono">{(driver.otherAllowance * 12).toLocaleString('en-IN')}</td>
                </tr>
                <tr className="bg-slate-50 font-bold">
                  <td className="py-3.5 px-5 border-r border-slate-200">Total Gross Salary (A)</td>
                  <td className="py-3.5 px-5 text-right font-mono text-slate-900 border-r border-slate-200">₹{monthlyGross.toLocaleString('en-IN')}</td>
                  <td className="py-3.5 px-5 text-right font-mono text-slate-900">₹{annualGross.toLocaleString('en-IN')}</td>
                </tr>
                <tr className="hover:bg-slate-50/80 transition-colors">
                  <td className="py-3.5 px-5 border-r border-slate-100 font-medium text-slate-800">Employer PF Contribution (12%)</td>
                  <td className="py-3.5 px-5 text-right font-mono border-r border-slate-100">{Math.round(driver.basic * 0.12).toLocaleString('en-IN')}</td>
                  <td className="py-3.5 px-5 text-right font-mono">{employerPFAnnual.toLocaleString('en-IN')}</td>
                </tr>
                <tr className="hover:bg-slate-50/80 transition-colors">
                  <td className="py-3.5 px-5 border-r border-slate-100 font-medium text-slate-800">Statutory Gratuity Provision (15/26)</td>
                  <td className="py-3.5 px-5 text-right font-mono border-r border-slate-100">{Math.round(gratuityAnnual / 12).toLocaleString('en-IN')}</td>
                  <td className="py-3.5 px-5 text-right font-mono">{gratuityAnnual.toLocaleString('en-IN')}</td>
                </tr>
                <tr className="hover:bg-slate-50/80 transition-colors">
                  <td className="py-3.5 px-5 border-r border-slate-100 font-medium text-slate-800">Driver Group Medical Insurance</td>
                  <td className="py-3.5 px-5 text-right font-mono border-r border-slate-100">500</td>
                  <td className="py-3.5 px-5 text-right font-mono">{insuranceAnnual.toLocaleString('en-IN')}</td>
                </tr>
                <tr className="bg-blue-50 font-black text-blue-900 text-sm border-t-2 border-blue-200">
                  <td className="py-3.5 px-5 border-r border-blue-200">Total Annual CTC (A + Retirals)</td>
                  <td className="py-3.5 px-5 text-right font-mono border-r border-blue-200">₹{Math.round(totalAnnualCTC / 12).toLocaleString('en-IN')}</td>
                  <td className="py-3.5 px-5 text-right font-mono">₹{totalAnnualCTC.toLocaleString('en-IN')}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  )
}
