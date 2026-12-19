import { useState } from 'react'
import { useToast } from '../../components/common/Toast'
import { ShowHelpButton, PageHelpBanner } from '../../components/common/PageHelpBanner'
import { PayrollRefreshButton } from '../../components/common/PayrollRefreshButton'
import { PayrollDriverSelectorPanel } from '../../components/payroll/PayrollDriverSelectorPanel'
import { usePayrollDriverFilter } from '../../hooks/usePayrollDriverFilter'
import { OVERTIME_HOURS_BY_EMP } from '../../data/payrollData'

export default function PayrollPublishedOTPayslipPage() {
  const { showToast } = useToast()
  const [showHelp, setShowHelp] = useState(false)
  const {
    selectedBranch,
    setSelectedBranch,
    selectedCategory,
    setSelectedCategory,
    selectedEmpCode,
    setSelectedEmpCode,
    filteredDrivers,
    selectedDriver: driver,
  } = usePayrollDriverFilter()

  const otEntry = OVERTIME_HOURS_BY_EMP[selectedEmpCode] || OVERTIME_HOURS_BY_EMP[driver?.empCode || ''] || { hours: 12, rate: 135 }
  const otRate = otEntry.rate
  const otHours = otEntry.hours
  const otAmount = otHours * otRate

  const handleDownload = () => {
    showToast(`Downloading Overtime Payslip for ${driver.name}`, 'info')
  }

  return (
    <div className="flex-1 flex flex-col min-h-[calc(100vh-3.75rem)] bg-slate-50">
      {/* ── Top Bar ── */}
      <div className="shrink-0 bg-white border-b border-slate-200 px-3 sm:px-6 py-2.5 shadow-2xs z-30 flex items-center justify-between">
        <div className="flex items-center gap-1.5 text-[13px] select-none">
          <span className="font-medium text-slate-500">Payroll</span>
          <span className="text-slate-300">/</span>
          <span className="font-medium text-slate-500">Published Info</span>
          <span className="text-slate-300">/</span>
          <span className="font-semibold text-slate-900 text-[17px]">Overtime Payslip</span>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={handleDownload}
            className="h-7.5 px-3 py-1 text-xs font-semibold text-slate-700 bg-white hover:bg-slate-50 border border-slate-200 rounded-lg shadow-2xs transition-colors flex items-center gap-1 cursor-pointer"
          >
            <span className="material-symbols-outlined text-[15px]">download</span>
            <span>Download OT Payslip</span>
          </button>
          <PayrollRefreshButton label="Overtime payslip refreshed" />
          <ShowHelpButton isOpen={showHelp} onToggle={() => setShowHelp((prev) => !prev)} />
        </div>
      </div>

      {/* Page Help Description */}
      <PageHelpBanner isOpen={showHelp}>
        On the <strong className="font-semibold text-slate-800">Overtime Payslip</strong> page, review chauffeur overtime hour logs, hourly rate multipliers, and disbursement statements.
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

        {/* Right Side: Overtime Payslip View */}
        <div className="lg:col-span-8 bg-white rounded-xl border border-slate-200 shadow-2xs p-5 flex flex-col gap-4">
          <div className="border-b border-slate-100 pb-3 flex justify-between items-center">
            <div>
              <h3 className="text-sm font-bold text-slate-900">Overtime Payslip • October 2026</h3>
              <span className="text-xs text-slate-500">
                {driver.name} ({driver.empCode}) • {driver.designation}
              </span>
            </div>
            <div className="text-right">
              <span className="text-[10px] text-slate-400 block uppercase font-bold">Total OT Disbursed</span>
              <span className="text-lg font-black font-mono text-purple-700">
                ₹{otAmount.toLocaleString('en-IN')}
              </span>
            </div>
          </div>

          <div className="grid grid-cols-3 gap-3">
            <div className="p-3 rounded-lg border border-slate-200 bg-slate-50/50">
              <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block">Total Approved OT</span>
              <span className="text-base font-bold font-mono text-slate-900">{otHours} Hours</span>
            </div>
            <div className="p-3 rounded-lg border border-slate-200 bg-slate-50/50">
              <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block">Standard OT Rate</span>
              <span className="text-base font-bold font-mono text-slate-900">₹{otRate} / hour</span>
            </div>
            <div className="p-3 rounded-lg border border-purple-200 bg-purple-50/60">
              <span className="text-[10px] font-bold text-purple-800 uppercase tracking-wider block">Net OT Payable</span>
              <span className="text-base font-black font-mono text-purple-900">₹{otAmount.toLocaleString('en-IN')}</span>
            </div>
          </div>

          <div className="text-xs text-slate-500 italic mt-2">
            Duty logs are synchronized from the Chauffeur Management GPS & shift punch-in telemetry.
          </div>
        </div>
      </div>
    </div>
  )
}
