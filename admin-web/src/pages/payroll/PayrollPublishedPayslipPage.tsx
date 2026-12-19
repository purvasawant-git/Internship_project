import { useState } from 'react'
import { calculatePT } from '../../data/payrollData'
import { useToast } from '../../components/common/Toast'
import { ShowHelpButton, PageHelpBanner } from '../../components/common/PageHelpBanner'
import { PayrollRefreshButton } from '../../components/common/PayrollRefreshButton'
import { PayrollDriverSelectorPanel } from '../../components/payroll/PayrollDriverSelectorPanel'
import { usePayrollDriverFilter } from '../../hooks/usePayrollDriverFilter'

export default function PayrollPublishedPayslipPage() {
  const { showToast } = useToast()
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

  // Financial Computations matching Payslip PDF
  const basic = driver.basic
  const hra = driver.hra
  const conv = driver.convenience
  const other = driver.otherAllowance
  const totalEarnings = basic + hra + conv + other

  const pf = Math.round(basic * 0.12)
  const pt = calculatePT(totalEarnings, driver.state, driver.gender)
  const totalDeductions = pf + pt
  const netPay = totalEarnings - totalDeductions

  const handlePrint = () => {
    window.print()
  }

  const handleDownloadPdf = () => {
    showToast(`Downloading Payslip for ${driver.name} (October 2026)`, 'success')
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
          <span className="font-semibold text-slate-900 text-[17px]">Payslip</span>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={handleDownloadPdf}
            className="h-7.5 px-3 py-1 text-xs font-semibold text-slate-700 bg-white hover:bg-slate-50 border border-slate-200 rounded-lg shadow-2xs transition-colors flex items-center gap-1 cursor-pointer"
          >
            <span className="material-symbols-outlined text-[15px]">download</span>
            <span>Download PDF</span>
          </button>
          <button
            type="button"
            onClick={handlePrint}
            className="h-7.5 px-3 py-1 text-xs font-bold text-white bg-blue-600 hover:bg-blue-700 rounded-lg shadow-2xs transition-colors flex items-center gap-1 cursor-pointer"
          >
            <span className="material-symbols-outlined text-[15px]">print</span>
            <span>Print Slip</span>
          </button>
          <PayrollRefreshButton label="Payslips refreshed" />
          <ShowHelpButton isOpen={showHelp} onToggle={() => setShowHelp((prev) => !prev)} />
        </div>
      </div>

      {/* Page Help Description */}
      <PageHelpBanner isOpen={showHelp}>
        On the <strong className="font-semibold text-slate-800">Payslip</strong> page, view, print, or download authenticated salary slips for chauffeurs featuring detailed earnings breakdowns, deductions, and banking telemetry.
      </PageHelpBanner>

      {/* ── Main Workspace: Split Selector & Real PDF Preview ── */}
      <div className="flex-1 p-3 sm:p-6 grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        <PayrollDriverSelectorPanel
          title="Select Employee"
          drivers={filteredDrivers}
          activeEmpCode={driver.empCode}
          onSelect={setSelectedEmpCode}
          selectedBranch={selectedBranch}
          onBranchChange={setSelectedBranch}
          selectedCategory={selectedCategory}
          onCategoryChange={setSelectedCategory}
        />

        {/* Right Side: Exact Autoriders Payslip Layout from PDF */}
        <div className="lg:col-span-8 bg-white rounded-xl border border-slate-300 shadow-md p-6 text-slate-800 font-sans print:border-none print:shadow-none">
          {/* Header */}
          <div className="text-center pb-3 border-b-2 border-slate-800">
            <h1 className="text-lg font-black tracking-widest text-slate-900 uppercase">
              AUTORIDERS
            </h1>
            <h2 className="text-xs font-bold tracking-wider text-slate-700 uppercase">
              Autoriders International Ltd
            </h2>
            <div className="text-[10px] text-slate-500 tracking-widest uppercase font-semibold">
              R E N T - A - C A R
            </div>
            <p className="text-[10px] text-slate-500 mt-0.5">
              104, Vikas Centre, S.V. Road, Santacruz (West), Mumbai, 400054, Maharashtra, India
            </p>
            <div className="text-xs font-bold text-slate-900 mt-2 uppercase tracking-wide bg-slate-100 py-1 rounded">
              Payslip for the month of October 2026
            </div>
          </div>

          {/* Employee Metadata Grid */}
          <div className="grid grid-cols-2 gap-x-6 gap-y-1 py-3 text-xs border-b border-slate-200">
            <div className="flex justify-between">
              <span className="font-semibold text-slate-600">Emp Code :</span>
              <span className="font-mono font-bold text-slate-900">{driver.empCode}</span>
            </div>
            <div className="flex justify-between">
              <span className="font-semibold text-slate-600">UAN No :</span>
              <span className="font-mono text-slate-900">{driver.uan}</span>
            </div>

            <div className="flex justify-between">
              <span className="font-semibold text-slate-600">Name :</span>
              <span className="font-bold text-slate-900 truncate">{driver.name}</span>
            </div>
            <div className="flex justify-between">
              <span className="font-semibold text-slate-600">PF No. :</span>
              <span className="font-mono text-slate-900">{driver.pfNo}</span>
            </div>

            <div className="flex justify-between">
              <span className="font-semibold text-slate-600">Designation :</span>
              <span className="font-semibold text-slate-900">{driver.designation}</span>
            </div>
            <div className="flex justify-between">
              <span className="font-semibold text-slate-600">ESIC No. :</span>
              <span className="font-mono text-slate-900">{driver.esicNo}</span>
            </div>

            <div className="flex justify-between">
              <span className="font-semibold text-slate-600">Branch :</span>
              <span className="text-slate-900">{driver.branch}</span>
            </div>
            <div className="flex justify-between">
              <span className="font-semibold text-slate-600">PAN :</span>
              <span className="font-mono text-slate-900">{driver.pan}</span>
            </div>
          </div>

          {/* Attendance & Leave Details Bar */}
          <div className="grid grid-cols-4 gap-2 py-2 text-[11px] border-b border-slate-200 bg-slate-50/60 px-2 rounded my-2">
            <div>Total Days: <strong>31.00</strong></div>
            <div>Days Present: <strong>30.50</strong></div>
            <div>LWP/Absent: <strong>0.50</strong></div>
            <div>Balance EL: <strong className="text-emerald-700">45.00</strong></div>
          </div>

          {/* Earnings vs Deductions Table */}
          <div className="grid grid-cols-2 divide-x divide-slate-200 border border-slate-200 rounded my-3 text-xs">
            {/* Earnings Side */}
            <div>
              <div className="bg-white px-3 py-2 text-[11px] font-semibold text-slate-400 uppercase tracking-wider border-b border-slate-200 flex justify-between select-none">
                <span>EARNINGS</span>
                <span>AMOUNT (₹)</span>
              </div>
              <div className="divide-y divide-slate-100 p-2">
                <div className="flex justify-between py-1">
                  <span>Basic Salary</span>
                  <span className="font-mono">{basic.toFixed(2)}</span>
                </div>
                <div className="flex justify-between py-1">
                  <span>HRA</span>
                  <span className="font-mono">{hra.toFixed(2)}</span>
                </div>
                <div className="flex justify-between py-1">
                  <span>Conveyance Allowance</span>
                  <span className="font-mono">{conv.toFixed(2)}</span>
                </div>
                <div className="flex justify-between py-1">
                  <span>Other Allowance</span>
                  <span className="font-mono">{other.toFixed(2)}</span>
                </div>
                <div className="flex justify-between py-1.5 font-bold text-slate-900 border-t border-slate-200 mt-2">
                  <span>Total Earnings :</span>
                  <span className="font-mono">₹{totalEarnings.toFixed(2)}</span>
                </div>
              </div>
            </div>

            {/* Deductions Side */}
            <div>
              <div className="bg-white px-3 py-2 text-[11px] font-semibold text-slate-400 uppercase tracking-wider border-b border-slate-200 flex justify-between select-none">
                <span>DEDUCTIONS</span>
                <span>AMOUNT (₹)</span>
              </div>
              <div className="divide-y divide-slate-100 p-2">
                <div className="flex justify-between py-1">
                  <span>Provident Fund</span>
                  <span className="font-mono">{pf.toFixed(2)}</span>
                </div>
                <div className="flex justify-between py-1">
                  <span>Profession Tax</span>
                  <span className="font-mono">{pt.toFixed(2)}</span>
                </div>
                <div className="flex justify-between py-1 text-slate-300">
                  <span>—</span>
                  <span>0.00</span>
                </div>
                <div className="flex justify-between py-1 text-slate-300">
                  <span>—</span>
                  <span>0.00</span>
                </div>
                <div className="flex justify-between py-1.5 font-bold text-rose-800 border-t border-slate-200 mt-2">
                  <span>Total Deductions :</span>
                  <span className="font-mono">₹{totalDeductions.toFixed(2)}</span>
                </div>
              </div>
            </div>
          </div>

          {/* Net Pay Box */}
          <div className="p-3 bg-emerald-50/80 border border-emerald-300 rounded-lg flex items-center justify-between mb-3">
            <div>
              <span className="text-xs font-bold text-emerald-950 uppercase tracking-wider block">Net Pay :</span>
              <span className="text-[11px] text-emerald-900 font-semibold italic">
                RUPEES : TWENTY THOUSAND FOUR HUNDRED EIGHTY-NINE ONLY
              </span>
            </div>
            <div className="text-lg font-black font-mono text-emerald-900">
              ₹{netPay.toFixed(2)}
            </div>
          </div>

          {/* Payment Details */}
          <div className="border border-slate-200 rounded p-2.5 text-xs bg-slate-50/40">
            <span className="font-bold text-slate-800 block mb-1">Payment Details :</span>
            <div className="grid grid-cols-4 gap-2 text-[11px]">
              <div>Mode: <strong>BANK TRANSFER</strong></div>
              <div>Disbursement Date: <strong>31/10/2026</strong></div>
              <div>Bank: <strong>{driver.bankName}</strong></div>
              <div>Account: <strong className="font-mono">{driver.bankAccount}</strong></div>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
