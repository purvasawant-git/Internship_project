import { useState } from 'react'
import { STEADY_DRIVERS, calculatePT, PAYROLL_BRANCHES, PAYROLL_CATEGORIES } from '../../data/payrollData'
import { useToast } from '../../components/common/Toast'
import { ShowHelpButton, PageHelpBanner } from '../../components/common/PageHelpBanner'
import { useAuth } from '../../auth/AuthContext'

export interface ProcessRow {
  // 1. Employee Details
  srNo: number
  empCode: string
  doj: string
  pan: string
  pfNo: string
  name: string
  branch: string
  category: string
  state: string
  gender: 'Male' | 'Female' | 'M' | 'F'

  // 2. Salary Package
  pkgBasic: number
  pkgHra: number
  pkgConv: number
  pkgOth: number
  pkgTotal: number

  // 3. Current Salary (Editable on double-click)
  daysInMonth: number
  lvePaid: number
  abs: number
  presentDays: number
  hfDay: number
  paidOffs: number
  paidHolidays: number
  sundays: number
  actualDutyDay: number
  daysPay: number

  // 4. Attendance based Salary (Auto-calculated)
  attBasic: number
  attHra: number
  attConv: number
  attOth: number
  attGrossPay: number

  // 5. Extra Allowances
  extraDays: number
  extraDaysAmt: number
  reimbursementAmt: number
  mobileAllw: number
  outStationAllw: number
  bonus: number
  travelAllw: number
  cleaningAllw: number
  strAllw: number
  otherAllw: number

  // 6. OT (Overtime)
  otHours: number
  otRate: number
  currentOtAmt: number
  otArrears: number
  totalOt: number

  // 7. Total Gross Payout
  totalGrossPayout: number

  // 8. Deductions
  pfEmp: number
  pfEmpr: number
  esicEmp: number
  esicEmpr: number
  pt: number
  fines: number
  penalty: number
  loanAdvance: number
  extraAdjustments: number
  totalDeductions: number

  // 9. Net Pay
  netPay: number
}

function computeDerivedValues(
  row: Omit<ProcessRow, 'attBasic' | 'attHra' | 'attConv' | 'attOth' | 'attGrossPay' | 'totalOt' | 'totalGrossPayout' | 'pfEmp' | 'pfEmpr' | 'esicEmp' | 'esicEmpr' | 'pt' | 'totalDeductions' | 'netPay'>
): ProcessRow {
  const daysInMonth = row.daysInMonth || 31
  const daysPay = row.daysPay || 0

  // 4. Attendance based Salary
  const ratio = daysInMonth > 0 ? daysPay / daysInMonth : 1
  const attBasic = Math.round(row.pkgBasic * ratio)
  const attHra = Math.round(row.pkgHra * ratio)
  const attConv = Math.round(row.pkgConv * ratio)
  const attOth = Math.round(row.pkgOth * ratio)
  const attGrossPay = attBasic + attHra + attConv + attOth

  // 6. OT
  const totalOt = row.currentOtAmt + row.otArrears

  // 7. Total Gross Payout
  const totalExtraAllowances =
    row.extraDaysAmt +
    row.reimbursementAmt +
    row.mobileAllw +
    row.outStationAllw +
    row.bonus +
    row.travelAllw +
    row.cleaningAllw +
    row.strAllw +
    row.otherAllw

  const totalGrossPayout = attGrossPay + totalExtraAllowances + totalOt

  // 8. Deductions
  const pfEmp = Math.round(attBasic * 0.12)
  const pfEmpr = Math.round(attBasic * 0.12)
  const esicEmp = attGrossPay <= 21000 ? Math.round(attGrossPay * 0.0075) : 0
  const esicEmpr = attGrossPay <= 21000 ? Math.round(attGrossPay * 0.0325) : 0
  const pt = calculatePT(attGrossPay, row.state, row.gender)

  const totalDeductions =
    pfEmp +
    esicEmp +
    pt +
    row.fines +
    row.penalty +
    row.loanAdvance +
    row.extraAdjustments

  // 9. Net Pay
  const netPay = totalGrossPayout - totalDeductions

  return {
    ...row,
    attBasic,
    attHra,
    attConv,
    attOth,
    attGrossPay,
    totalOt,
    totalGrossPayout,
    pfEmp,
    pfEmpr,
    esicEmp,
    esicEmpr,
    pt,
    totalDeductions,
    netPay,
  }
}

export default function PayrollProcessPage() {
  const { user } = useAuth()
  const isSuperAdmin = !user || user.role === 'super_admin'
  const { showToast } = useToast()
  const [showHelp, setShowHelp] = useState(false)
  const [isRunning, setIsRunning] = useState(false)
  const [selectedMonth, setSelectedMonth] = useState("May'26")
  const [selectedBranch, setSelectedBranch] = useState('All Branches')
  const [selectedCategory, setSelectedCategory] = useState('All Categories')

  // Inline editing state for "Current Salary" section
  const [editingCell, setEditingCell] = useState<{
    empCode: string
    field: keyof ProcessRow
  } | null>(null)
  const [editValue, setEditValue] = useState<string>('')

  // Initial rows from STEADY_DRIVERS
  const [rows, setRows] = useState<ProcessRow[]>(() => {
    return STEADY_DRIVERS.map((d, idx) => {
      const daysInMonth = 31
      const lvePaid = idx === 0 ? 3 : idx === 1 ? 2 : 1
      const abs = idx === 0 ? 0.5 : 0
      const presentDays = daysInMonth - abs - lvePaid
      const hfDay = abs > 0 ? 1 : 0
      const paidOffs = 4
      const paidHolidays = 2
      const sundays = 4
      const actualDutyDay = presentDays
      const daysPay = daysInMonth - abs

      const extraDays = idx === 1 ? 2 : 0
      const extraDaysAmt = extraDays * Math.round(d.totalPackage / 30)
      const reimbursementAmt = idx === 0 ? 850 : idx === 1 ? 1200 : 0
      const mobileAllw = 500
      const outStationAllw = idx === 1 ? 1200 : 0
      const bonus = 0
      const travelAllw = 0
      const cleaningAllw = 300
      const strAllw = idx === 0 || idx === 3 ? 500 : 0
      const otherAllw = 0

      const otHours = idx === 0 ? 18 : idx === 1 ? 24 : 10
      const otRate = 95
      const currentOtAmt = otHours * otRate
      const otArrears = 0

      const loanAdvance = idx === 0 ? 2650 : idx === 1 ? 2083 : 0
      const fines = 0
      const penalty = 0
      const extraAdjustments = 0

      const raw = {
        srNo: idx + 1,
        empCode: d.empCode,
        doj: d.doj,
        pan: d.pan,
        pfNo: d.pfNo,
        name: d.name,
        branch: d.branch,
        category: d.category,
        state: d.state,
        gender: d.gender,

        pkgBasic: d.basic,
        pkgHra: d.hra,
        pkgConv: d.convenience,
        pkgOth: d.otherAllowance,
        pkgTotal: d.totalPackage,

        daysInMonth,
        lvePaid,
        abs,
        presentDays,
        hfDay,
        paidOffs,
        paidHolidays,
        sundays,
        actualDutyDay,
        daysPay,

        extraDays,
        extraDaysAmt,
        reimbursementAmt,
        mobileAllw,
        outStationAllw,
        bonus,
        travelAllw,
        cleaningAllw,
        strAllw,
        otherAllw,

        otHours,
        otRate,
        currentOtAmt,
        otArrears,

        fines,
        penalty,
        loanAdvance,
        extraAdjustments,
      }

      return computeDerivedValues(raw)
    })
  })

  const handleRunProcess = () => {
    setIsRunning(true)
    setTimeout(() => {
      setIsRunning(false)
      showToast(`Payroll computation completed for ${selectedMonth} (${filteredRows.length} drivers)`, 'success')
    }, 800)
  }

  const handleExportExcel = () => {
    showToast('Exporting master salary sheet to Excel (.xlsx)', 'info')
  }

  // Double-click to edit cell in Current Salary
  const handleDoubleClick = (empCode: string, field: keyof ProcessRow, currentVal: number | string) => {
    setEditingCell({ empCode, field })
    setEditValue(String(currentVal))
  }

  const handleSaveInlineEdit = () => {
    if (!editingCell) return
    const { empCode, field } = editingCell
    const numValue = parseFloat(editValue) || 0

    setRows((prev) =>
      prev.map((r) => {
        if (r.empCode !== empCode) return r
        const updated = { ...r, [field]: numValue }
        return computeDerivedValues(updated)
      })
    )

    setEditingCell(null)
    showToast(`Updated ${String(field)} to ${numValue}`, 'success')
  }

  // Filter drivers based on branch and category
  const filteredRows = rows.filter((r) => {
    if (selectedBranch !== 'All Branches' && r.branch !== selectedBranch) return false
    if (selectedCategory !== 'All Categories' && r.category !== selectedCategory) return false
    return true
  })

  // Compute footer totals
  const totals = filteredRows.reduce(
    (acc, r) => ({
      // Salary Package
      pkgBasic: acc.pkgBasic + r.pkgBasic,
      pkgHra: acc.pkgHra + r.pkgHra,
      pkgConv: acc.pkgConv + r.pkgConv,
      pkgOth: acc.pkgOth + r.pkgOth,
      pkgTotal: acc.pkgTotal + r.pkgTotal,

      // Current Salary
      lvePaid: acc.lvePaid + r.lvePaid,
      abs: acc.abs + r.abs,
      presentDays: acc.presentDays + r.presentDays,
      hfDay: acc.hfDay + r.hfDay,
      paidOffs: acc.paidOffs + r.paidOffs,
      paidHolidays: acc.paidHolidays + r.paidHolidays,
      sundays: acc.sundays + r.sundays,
      actualDutyDay: acc.actualDutyDay + r.actualDutyDay,
      daysPay: acc.daysPay + r.daysPay,

      // Attendance based Salary
      attBasic: acc.attBasic + r.attBasic,
      attHra: acc.attHra + r.attHra,
      attConv: acc.attConv + r.attConv,
      attOth: acc.attOth + r.attOth,
      attGrossPay: acc.attGrossPay + r.attGrossPay,

      // Extra Allowances
      extraDays: acc.extraDays + r.extraDays,
      extraDaysAmt: acc.extraDaysAmt + r.extraDaysAmt,
      reimbursementAmt: acc.reimbursementAmt + r.reimbursementAmt,
      mobileAllw: acc.mobileAllw + r.mobileAllw,
      outStationAllw: acc.outStationAllw + r.outStationAllw,
      bonus: acc.bonus + r.bonus,
      travelAllw: acc.travelAllw + r.travelAllw,
      cleaningAllw: acc.cleaningAllw + r.cleaningAllw,
      strAllw: acc.strAllw + r.strAllw,
      otherAllw: acc.otherAllw + r.otherAllw,

      // OT
      otHours: acc.otHours + r.otHours,
      currentOtAmt: acc.currentOtAmt + r.currentOtAmt,
      otArrears: acc.otArrears + r.otArrears,
      totalOt: acc.totalOt + r.totalOt,

      // Total Gross Payout
      totalGrossPayout: acc.totalGrossPayout + r.totalGrossPayout,

      // Deductions
      pfEmp: acc.pfEmp + r.pfEmp,
      pfEmpr: acc.pfEmpr + r.pfEmpr,
      esicEmp: acc.esicEmp + r.esicEmp,
      esicEmpr: acc.esicEmpr + r.esicEmpr,
      pt: acc.pt + r.pt,
      fines: acc.fines + r.fines,
      penalty: acc.penalty + r.penalty,
      loanAdvance: acc.loanAdvance + r.loanAdvance,
      extraAdjustments: acc.extraAdjustments + r.extraAdjustments,
      totalDeductions: acc.totalDeductions + r.totalDeductions,

      // Net Pay
      netPay: acc.netPay + r.netPay,
    }),
    {
      pkgBasic: 0,
      pkgHra: 0,
      pkgConv: 0,
      pkgOth: 0,
      pkgTotal: 0,

      lvePaid: 0,
      abs: 0,
      presentDays: 0,
      hfDay: 0,
      paidOffs: 0,
      paidHolidays: 0,
      sundays: 0,
      actualDutyDay: 0,
      daysPay: 0,

      attBasic: 0,
      attHra: 0,
      attConv: 0,
      attOth: 0,
      attGrossPay: 0,

      extraDays: 0,
      extraDaysAmt: 0,
      reimbursementAmt: 0,
      mobileAllw: 0,
      outStationAllw: 0,
      bonus: 0,
      travelAllw: 0,
      cleaningAllw: 0,
      strAllw: 0,
      otherAllw: 0,

      otHours: 0,
      currentOtAmt: 0,
      otArrears: 0,
      totalOt: 0,

      totalGrossPayout: 0,

      pfEmp: 0,
      pfEmpr: 0,
      esicEmp: 0,
      esicEmpr: 0,
      pt: 0,
      fines: 0,
      penalty: 0,
      loanAdvance: 0,
      extraAdjustments: 0,
      totalDeductions: 0,

      netPay: 0,
    }
  )

  // Helper to render editable cell in Current Salary
  const renderEditableCell = (r: ProcessRow, field: keyof ProcessRow, value: number) => {
    const isEditing = editingCell?.empCode === r.empCode && editingCell?.field === field
    return (
      <td
        className="py-3.5 px-3 text-center font-mono border-r border-slate-100 cursor-pointer select-none transition-colors hover:bg-amber-50/50"
        onDoubleClick={() => handleDoubleClick(r.empCode, field, value)}
        title="Double-click to edit value"
      >
        {isEditing ? (
          <input
            type="text"
            autoFocus
            value={editValue}
            onChange={(e) => setEditValue(e.target.value)}
            onBlur={handleSaveInlineEdit}
            onKeyDown={(e) => {
              if (e.key === 'Enter') handleSaveInlineEdit()
              if (e.key === 'Escape') setEditingCell(null)
            }}
            className="w-full text-center bg-transparent border-0 p-0 m-0 font-mono text-xs text-slate-900 focus:outline-none focus:ring-0 select-all"
          />
        ) : (
          <span className="inline-block border-b border-slate-300 pb-0.5 text-slate-800">{value}</span>
        )}
      </td>
    )
  }

  return (
    <div className="flex-1 flex flex-col min-h-[calc(100vh-3.75rem)] bg-white font-sans">
      {/* ── Top Bar ── */}
      <div className="shrink-0 bg-white border-b border-slate-200 px-3 sm:px-6 py-2.5 shadow-2xs z-30 flex items-center justify-between">
        <div className="flex items-center gap-1.5 text-[13px] select-none">
          <span className="font-medium text-slate-500">Payroll</span>
          <span className="text-slate-300">/</span>
          <span className="font-medium text-slate-500">Process</span>
          <span className="text-slate-300">/</span>
          <span className="font-semibold text-slate-900 text-[17px]">Payroll Process</span>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={handleExportExcel}
            className="h-7.5 px-3 py-1 text-xs font-semibold text-slate-700 bg-white hover:bg-slate-50 border border-slate-300 rounded-lg shadow-2xs transition-colors flex items-center gap-1.5 cursor-pointer"
          >
            <span className="material-symbols-outlined text-[15px] text-slate-600">download</span>
            <span>Export</span>
          </button>

          <button
            type="button"
            onClick={handleRunProcess}
            disabled={isRunning}
            title="Refresh / Run Payroll Process"
            className={`h-7.5 w-7.5 flex items-center justify-center rounded-lg border border-slate-300 bg-white text-slate-600 hover:bg-slate-50 hover:text-slate-900 transition-colors shadow-2xs cursor-pointer disabled:opacity-50 ${
              isRunning ? 'animate-spin text-rose-600' : ''
            }`}
          >
            <span className="material-symbols-outlined text-[17px]">refresh</span>
          </button>

          <ShowHelpButton isOpen={showHelp} onToggle={() => setShowHelp((prev) => !prev)} />
        </div>
      </div>

      {/* Page Help Description */}
      <PageHelpBanner isOpen={showHelp}>
        On the <strong className="font-semibold text-slate-800">Payroll Process</strong> page, execute automated monthly wage calculations across attendance, overtime, statutory deductions (PF, ESIC, PT, LWF), and produce comprehensive 55-column Master Sheets. <strong className="text-blue-700">Double-click any value in Current Salary to adjust attendance factors directly</strong>.
      </PageHelpBanner>

      {/* ── Filters & Processing Summary Bar ── */}
      <div className="bg-white border-b border-slate-200 px-3 sm:px-6 py-2.5 flex flex-wrap items-center justify-between gap-3 shadow-2xs">
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2">
            <label className="text-xs font-semibold text-slate-500">Month:</label>
            <select
              value={selectedMonth}
              onChange={(e) => setSelectedMonth(e.target.value)}
              className="h-8 px-2.5 text-xs rounded-lg border border-slate-200 font-bold bg-white text-slate-800 shadow-2xs cursor-pointer focus:outline-none focus:ring-1 focus:ring-slate-800"
            >
              <option value="May'26">May 2026</option>
              <option value="Oct'26">October 2026</option>
              <option value="Nov'26">November 2026</option>
            </select>
          </div>

          {/* Branch Filter */}
          <div className="relative">
            <select
              value={selectedBranch}
              onChange={(e) => setSelectedBranch(e.target.value)}
              className="h-8 px-3 pr-7 text-xs rounded-lg border border-slate-200 font-normal bg-white text-slate-700 hover:border-slate-300 focus:outline-none focus:ring-1 focus:ring-slate-800 cursor-pointer shadow-2xs appearance-none transition-colors"
            >
              {PAYROLL_BRANCHES.map((b) => (
                <option key={b} value={b}>
                  {b}
                </option>
              ))}
            </select>
            <span className="material-symbols-outlined text-[15px] text-slate-500 absolute right-2 top-1/2 -translate-y-1/2 pointer-events-none select-none">
              expand_more
            </span>
          </div>

          {isSuperAdmin && (
            <div className="relative">
              <select
                value={selectedCategory}
                onChange={(e) => setSelectedCategory(e.target.value)}
                className="h-8 px-3 pr-7 text-xs rounded-lg border border-slate-200 font-normal bg-white text-slate-700 hover:border-slate-300 focus:outline-none focus:ring-1 focus:ring-slate-800 cursor-pointer shadow-2xs appearance-none transition-colors"
              >
                {PAYROLL_CATEGORIES.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
              <span className="material-symbols-outlined text-[15px] text-slate-500 absolute right-2 top-1/2 -translate-y-1/2 pointer-events-none select-none">
                expand_more
              </span>
            </div>
          )}
        </div>

        <div className="flex items-center gap-2 text-xs">
          <span className="text-slate-500 font-mono font-semibold">
            {filteredRows.length} Drivers Processed
          </span>
        </div>
      </div>

      {/* ── Full-Width Edge-to-Edge Fluid Master Salary Table ── */}
      <div className="flex-1 flex flex-col bg-white overflow-hidden">
        <div className="flex-1 overflow-auto">
          <table className="w-full text-left border-collapse text-xs whitespace-nowrap">
            {/* ── Main Section Group Headers ── */}
            <thead>
              <tr className="bg-white border-b border-slate-300 text-[10px] font-bold uppercase tracking-wider select-none text-center sticky top-0 z-30">
                {/* 1. Employee Details (6 cols) */}
                <th colSpan={6} className="py-2.5 px-4 bg-slate-100 text-slate-800 border-r-2 border-slate-400">
                  1. Employee Details
                </th>

                {/* 2. Salary Package (5 cols) */}
                <th colSpan={5} className="py-2.5 px-4 bg-blue-50/70 text-blue-900 border-r-2 border-slate-400">
                  2. Salary Package
                </th>

                {/* 3. Current Salary (10 cols) */}
                <th colSpan={10} className="py-2.5 px-4 bg-emerald-50/70 text-emerald-950 border-r-2 border-slate-400">
                  3. Current Salary (Double-click to edit)
                </th>

                {/* 4. Attendance based Salary (5 cols) */}
                <th colSpan={5} className="py-2.5 px-4 bg-teal-50/70 text-teal-950 border-r-2 border-slate-400">
                  4. Attendance based Salary (Auto-calculated)
                </th>

                {/* 5. Extra Allowances (10 cols) */}
                <th colSpan={10} className="py-2.5 px-4 bg-amber-50/70 text-amber-950 border-r-2 border-slate-400">
                  5. Extra Allowances
                </th>

                {/* 6. OT (Overtime) (5 cols) */}
                <th colSpan={5} className="py-2.5 px-4 bg-purple-50/70 text-purple-950 border-r-2 border-slate-400">
                  6. OT (Overtime)
                </th>

                {/* 7. Total Gross Payout (1 col) */}
                <th className="py-2.5 px-5 bg-indigo-100 text-indigo-950 font-bold border-r-2 border-slate-400">
                  7. Total Gross Payout
                </th>

                {/* 8. Deductions (10 cols) */}
                <th colSpan={10} className="py-2.5 px-4 bg-rose-50/70 text-rose-950 border-r-2 border-slate-400">
                  8. Deductions
                </th>

                {/* 9. Net Pay (1 col, Sticky Right) */}
                <th className="py-2.5 px-6 bg-emerald-200 text-emerald-950 font-black sticky right-0 z-40 text-right">
                  9. Net Pay
                </th>
              </tr>

              {/* ── Sub-column Headers ── */}
              <tr className="bg-[#eef2f6] border-b border-slate-300 text-xs font-semibold text-slate-700 select-none sticky top-8 z-20">
                {/* 1. Employee Details */}
                <th className="py-3 px-3 w-14 sticky left-0 bg-[#eef2f6] z-20 border-r border-slate-300/80 text-center">Sr.No.</th>
                <th className="py-3 px-3.5 border-r border-slate-300/80">Driver ID</th>
                <th className="py-3 px-3.5 border-r border-slate-300/80">D.O.J</th>
                <th className="py-3 px-3.5 border-r border-slate-300/80">PAN NO</th>
                <th className="py-3 px-3.5 border-r border-slate-300/80">PF NO</th>
                <th className="py-3 px-4 sticky left-14 bg-[#eef2f6] z-20 border-r-2 border-slate-400">Name</th>

                {/* 2. Salary Package */}
                <th className="py-3 px-3.5 text-right border-r border-slate-300/80">Basic</th>
                <th className="py-3 px-3.5 text-right border-r border-slate-300/80">HRA</th>
                <th className="py-3 px-3.5 text-right border-r border-slate-300/80">Conv</th>
                <th className="py-3 px-3.5 text-right border-r border-slate-300/80">Oth Allw</th>
                <th className="py-3 px-4 text-right font-bold text-slate-900 border-r-2 border-slate-400">Total</th>

                {/* 3. Current Salary */}
                <th className="py-3 px-3 text-center border-r border-slate-300/80">Days month</th>
                <th className="py-3 px-3 text-center border-r border-slate-300/80">Paid Leave</th>
                <th className="py-3 px-3 text-center border-r border-slate-300/80">Absent</th>
                <th className="py-3 px-3 text-center border-r border-slate-300/80">Present</th>
                <th className="py-3 px-3 text-center border-r border-slate-300/80">Half Day</th>
                <th className="py-3 px-3 text-center border-r border-slate-300/80">Paid Offs</th>
                <th className="py-3 px-3 text-center border-r border-slate-300/80">Paid Holidays</th>
                <th className="py-3 px-3 text-center border-r border-slate-300/80">Sundays</th>
                <th className="py-3 px-3 text-center border-r border-slate-300/80">Actual Duty day</th>
                <th className="py-3 px-3.5 text-center font-bold text-slate-900 border-r-2 border-slate-400">Days Pay</th>

                {/* 4. Attendance based Salary */}
                <th className="py-3 px-3.5 text-right border-r border-slate-300/80">Basic</th>
                <th className="py-3 px-3.5 text-right border-r border-slate-300/80">H.R.A.</th>
                <th className="py-3 px-3.5 text-right border-r border-slate-300/80">Conv</th>
                <th className="py-3 px-3.5 text-right border-r border-slate-300/80">Other allow</th>
                <th className="py-3 px-4 text-right font-bold text-teal-950 border-r-2 border-slate-400">Gross Pay</th>

                {/* 5. Extra Allowances */}
                <th className="py-3 px-3 text-center border-r border-slate-300/80">EXTRA DAYS</th>
                <th className="py-3 px-3.5 text-right border-r border-slate-300/80">EXTRA DAYS AMOUNT</th>
                <th className="py-3 px-3.5 text-right border-r border-slate-300/80">Reimbursement Amount</th>
                <th className="py-3 px-3.5 text-right border-r border-slate-300/80">Mobile</th>
                <th className="py-3 px-3.5 text-right border-r border-slate-300/80">Out-Station Driver</th>
                <th className="py-3 px-3 text-right border-r border-slate-300/80">Bonus</th>
                <th className="py-3 px-3 text-right border-r border-slate-300/80">Travel</th>
                <th className="py-3 px-3.5 text-right border-r border-slate-300/80">Cleaning</th>
                <th className="py-3 px-3 text-right border-r border-slate-300/80">STR</th>
                <th className="py-3 px-3.5 text-right border-r-2 border-slate-400">Any other</th>

                {/* 6. OT (Overtime) */}
                <th className="py-3 px-3 text-center border-r border-slate-300/80">OT Hours</th>
                <th className="py-3 px-3 text-center border-r border-slate-300/80">Rate</th>
                <th className="py-3 px-3.5 text-right border-r border-slate-300/80">Current OT Amount</th>
                <th className="py-3 px-3.5 text-right border-r border-slate-300/80">OT Arrears</th>
                <th className="py-3 px-4 text-right font-bold text-purple-950 border-r-2 border-slate-400">Total OT</th>

                {/* 7. Total Gross Payout */}
                <th className="py-3 px-5 text-right font-bold text-indigo-950 bg-indigo-50/60 border-r-2 border-slate-400">
                  Total Gross Payout
                </th>

                {/* 8. Deductions */}
                <th className="py-3 px-3.5 text-right border-r border-slate-300/80">PF EMP</th>
                <th className="py-3 px-3.5 text-right border-r border-slate-300/80">PF EMPR</th>
                <th className="py-3 px-3.5 text-right border-r border-slate-300/80">ESIC EMP</th>
                <th className="py-3 px-3.5 text-right border-r border-slate-300/80">ESIC EMPR</th>
                <th className="py-3 px-3 text-right border-r border-slate-300/80">PT</th>
                <th className="py-3 px-3 text-right border-r border-slate-300/80">FINES</th>
                <th className="py-3 px-3 text-right border-r border-slate-300/80">PENALTY</th>
                <th className="py-3 px-3.5 text-right border-r border-slate-300/80">LOAN / ADVANCE</th>
                <th className="py-3 px-3.5 text-right border-r border-slate-300/80">EXTRA ADJUSTMENTS</th>
                <th className="py-3 px-4 text-right font-bold text-rose-950 border-r-2 border-slate-400">TOTAL DEDUCTIONS</th>

                {/* 9. Net Pay */}
                <th className="py-3 px-6 text-right font-black text-emerald-950 bg-emerald-100 sticky right-0 z-20">
                  Net Pay
                </th>
              </tr>
            </thead>

            {/* ── Table Body ── */}
            <tbody className="divide-y divide-slate-100">
              {filteredRows.map((r) => (
                <tr key={r.empCode} className="hover:bg-slate-50/80 transition-colors">
                  {/* 1. Employee Details */}
                  <td className="py-3.5 px-3 font-mono text-slate-400 sticky left-0 bg-white z-10 border-r border-slate-100 text-center">{r.srNo}</td>
                  <td className="py-3.5 px-3.5 font-mono font-bold text-slate-800 border-r border-slate-100">{r.empCode}</td>
                  <td className="py-3.5 px-3.5 text-slate-600 border-r border-slate-100">{r.doj}</td>
                  <td className="py-3.5 px-3.5 font-mono text-slate-600 border-r border-slate-100">{r.pan}</td>
                  <td className="py-3.5 px-3.5 font-mono text-slate-600 border-r border-slate-100">{r.pfNo}</td>
                  <td className="py-3.5 px-4 font-semibold text-slate-900 sticky left-14 bg-white z-10 border-r-2 border-slate-300">{r.name}</td>

                  {/* 2. Salary Package */}
                  <td className="py-3.5 px-3.5 text-right font-mono text-slate-700 border-r border-slate-100">₹{r.pkgBasic.toLocaleString('en-IN')}</td>
                  <td className="py-3.5 px-3.5 text-right font-mono text-slate-700 border-r border-slate-100">₹{r.pkgHra.toLocaleString('en-IN')}</td>
                  <td className="py-3.5 px-3.5 text-right font-mono text-slate-700 border-r border-slate-100">₹{r.pkgConv.toLocaleString('en-IN')}</td>
                  <td className="py-3.5 px-3.5 text-right font-mono text-slate-700 border-r border-slate-100">₹{r.pkgOth.toLocaleString('en-IN')}</td>
                  <td className="py-3.5 px-4 text-right font-mono font-bold text-slate-900 border-r-2 border-slate-300">₹{r.pkgTotal.toLocaleString('en-IN')}</td>

                  {/* 3. Current Salary (Double-click editable) */}
                  {renderEditableCell(r, 'daysInMonth', r.daysInMonth)}
                  {renderEditableCell(r, 'lvePaid', r.lvePaid)}
                  {renderEditableCell(r, 'abs', r.abs)}
                  {renderEditableCell(r, 'presentDays', r.presentDays)}
                  {renderEditableCell(r, 'hfDay', r.hfDay)}
                  {renderEditableCell(r, 'paidOffs', r.paidOffs)}
                  {renderEditableCell(r, 'paidHolidays', r.paidHolidays)}
                  {renderEditableCell(r, 'sundays', r.sundays)}
                  {renderEditableCell(r, 'actualDutyDay', r.actualDutyDay)}
                  <td
                    className="py-3.5 px-3.5 text-center font-mono font-bold text-slate-900 border-r-2 border-slate-300 cursor-pointer hover:bg-amber-50/50"
                    onDoubleClick={() => handleDoubleClick(r.empCode, 'daysPay', r.daysPay)}
                    title="Double-click to edit Days Pay"
                  >
                    {editingCell?.empCode === r.empCode && editingCell?.field === 'daysPay' ? (
                      <input
                        type="text"
                        autoFocus
                        value={editValue}
                        onChange={(e) => setEditValue(e.target.value)}
                        onBlur={handleSaveInlineEdit}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter') handleSaveInlineEdit()
                          if (e.key === 'Escape') setEditingCell(null)
                        }}
                        className="w-full text-center bg-transparent border-0 p-0 m-0 font-mono text-xs font-bold text-slate-900 focus:outline-none focus:ring-0 select-all"
                      />
                    ) : (
                      <span className="inline-block border-b border-slate-300 pb-0.5">{r.daysPay}</span>
                    )}
                  </td>

                  {/* 4. Attendance based Salary */}
                  <td className="py-3.5 px-3.5 text-right font-mono text-slate-700 border-r border-slate-100">₹{r.attBasic.toLocaleString('en-IN')}</td>
                  <td className="py-3.5 px-3.5 text-right font-mono text-slate-700 border-r border-slate-100">₹{r.attHra.toLocaleString('en-IN')}</td>
                  <td className="py-3.5 px-3.5 text-right font-mono text-slate-700 border-r border-slate-100">₹{r.attConv.toLocaleString('en-IN')}</td>
                  <td className="py-3.5 px-3.5 text-right font-mono text-slate-700 border-r border-slate-100">₹{r.attOth.toLocaleString('en-IN')}</td>
                  <td className="py-3.5 px-4 text-right font-mono font-bold text-teal-900 border-r-2 border-slate-300">₹{r.attGrossPay.toLocaleString('en-IN')}</td>

                  {/* 5. Extra Allowances */}
                  <td className="py-3.5 px-3 text-center font-mono border-r border-slate-100">{r.extraDays}</td>
                  <td className="py-3.5 px-3.5 text-right font-mono border-r border-slate-100">₹{r.extraDaysAmt.toLocaleString('en-IN')}</td>
                  <td className="py-3.5 px-3.5 text-right font-mono border-r border-slate-100">₹{r.reimbursementAmt.toLocaleString('en-IN')}</td>
                  <td className="py-3.5 px-3.5 text-right font-mono border-r border-slate-100">₹{r.mobileAllw.toLocaleString('en-IN')}</td>
                  <td className="py-3.5 px-3.5 text-right font-mono border-r border-slate-100">₹{r.outStationAllw.toLocaleString('en-IN')}</td>
                  <td className="py-3.5 px-3 text-right font-mono border-r border-slate-100">₹{r.bonus.toLocaleString('en-IN')}</td>
                  <td className="py-3.5 px-3 text-right font-mono border-r border-slate-100">₹{r.travelAllw.toLocaleString('en-IN')}</td>
                  <td className="py-3.5 px-3.5 text-right font-mono border-r border-slate-100">₹{r.cleaningAllw.toLocaleString('en-IN')}</td>
                  <td className="py-3.5 px-3 text-right font-mono border-r border-slate-100">₹{r.strAllw.toLocaleString('en-IN')}</td>
                  <td className="py-3.5 px-3.5 text-right font-mono border-r-2 border-slate-300">₹{r.otherAllw.toLocaleString('en-IN')}</td>

                  {/* 6. OT (Overtime) */}
                  <td className="py-3.5 px-3 text-center font-mono border-r border-slate-100">{r.otHours}h</td>
                  <td className="py-3.5 px-3 text-center font-mono border-r border-slate-100">₹{r.otRate}</td>
                  <td className="py-3.5 px-3.5 text-right font-mono border-r border-slate-100">₹{r.currentOtAmt.toLocaleString('en-IN')}</td>
                  <td className="py-3.5 px-3.5 text-right font-mono border-r border-slate-100">₹{r.otArrears.toLocaleString('en-IN')}</td>
                  <td className="py-3.5 px-4 text-right font-mono font-bold text-purple-900 border-r-2 border-slate-300">₹{r.totalOt.toLocaleString('en-IN')}</td>

                  {/* 7. Total Gross Payout */}
                  <td className="py-3.5 px-5 text-right font-mono font-black text-indigo-950 bg-indigo-50/40 border-r-2 border-slate-300">
                    ₹{r.totalGrossPayout.toLocaleString('en-IN')}
                  </td>

                  {/* 8. Deductions */}
                  <td className="py-3.5 px-3.5 text-right font-mono text-slate-700 border-r border-slate-100">₹{r.pfEmp.toLocaleString('en-IN')}</td>
                  <td className="py-3.5 px-3.5 text-right font-mono text-slate-700 border-r border-slate-100">₹{r.pfEmpr.toLocaleString('en-IN')}</td>
                  <td className="py-3.5 px-3.5 text-right font-mono text-slate-700 border-r border-slate-100">₹{r.esicEmp.toLocaleString('en-IN')}</td>
                  <td className="py-3.5 px-3.5 text-right font-mono text-slate-700 border-r border-slate-100">₹{r.esicEmpr.toLocaleString('en-IN')}</td>
                  <td className="py-3.5 px-3 text-right font-mono text-slate-700 border-r border-slate-100">₹{r.pt.toLocaleString('en-IN')}</td>
                  <td className="py-3.5 px-3 text-right font-mono text-slate-700 border-r border-slate-100">₹{r.fines.toLocaleString('en-IN')}</td>
                  <td className="py-3.5 px-3 text-right font-mono text-slate-700 border-r border-slate-100">₹{r.penalty.toLocaleString('en-IN')}</td>
                  <td className="py-3.5 px-3.5 text-right font-mono text-slate-700 border-r border-slate-100">₹{r.loanAdvance.toLocaleString('en-IN')}</td>
                  <td className="py-3.5 px-3.5 text-right font-mono text-slate-700 border-r border-slate-100">₹{r.extraAdjustments.toLocaleString('en-IN')}</td>
                  <td className="py-3.5 px-4 text-right font-mono font-bold text-rose-700 border-r-2 border-slate-300">
                    ₹{r.totalDeductions.toLocaleString('en-IN')}
                  </td>

                  {/* 9. Net Pay Sticky */}
                  <td className="py-3.5 px-6 text-right font-mono font-black text-emerald-900 bg-emerald-50 sticky right-0 z-20">
                    ₹{r.netPay.toLocaleString('en-IN')}
                  </td>
                </tr>
              ))}
            </tbody>

            {/* ── Table Footer Summary Totals ── */}
            <tfoot>
              <tr className="bg-[#eef2f6] border-t-2 border-slate-300 text-xs font-bold text-slate-800 select-none sticky bottom-0 z-20">
                {/* 1. Employee Details */}
                <td colSpan={5} className="py-3 px-3 text-center border-r border-slate-300/80 font-bold uppercase tracking-wider text-slate-700 sticky left-0 bg-[#eef2f6] z-20">
                  TOTAL
                </td>
                <td className="py-3 px-4 sticky left-14 bg-[#eef2f6] z-20 border-r-2 border-slate-400 font-mono text-[11px] text-slate-600">
                  {filteredRows.length} Drivers
                </td>

                {/* 2. Salary Package Totals */}
                <td className="py-3 px-3.5 text-right font-mono border-r border-slate-300/80">₹{totals.pkgBasic.toLocaleString('en-IN')}</td>
                <td className="py-3 px-3.5 text-right font-mono border-r border-slate-300/80">₹{totals.pkgHra.toLocaleString('en-IN')}</td>
                <td className="py-3 px-3.5 text-right font-mono border-r border-slate-300/80">₹{totals.pkgConv.toLocaleString('en-IN')}</td>
                <td className="py-3 px-3.5 text-right font-mono border-r border-slate-300/80">₹{totals.pkgOth.toLocaleString('en-IN')}</td>
                <td className="py-3 px-4 text-right font-mono font-bold text-slate-900 border-r-2 border-slate-400">₹{totals.pkgTotal.toLocaleString('en-IN')}</td>

                {/* 3. Current Salary Totals */}
                <td className="py-3 px-3 text-center font-mono border-r border-slate-300/80">-</td>
                <td className="py-3 px-3 text-center font-mono border-r border-slate-300/80">{totals.lvePaid}</td>
                <td className="py-3 px-3 text-center font-mono border-r border-slate-300/80">{totals.abs}</td>
                <td className="py-3 px-3 text-center font-mono border-r border-slate-300/80">{totals.presentDays}</td>
                <td className="py-3 px-3 text-center font-mono border-r border-slate-300/80">{totals.hfDay}</td>
                <td className="py-3 px-3 text-center font-mono border-r border-slate-300/80">{totals.paidOffs}</td>
                <td className="py-3 px-3 text-center font-mono border-r border-slate-300/80">{totals.paidHolidays}</td>
                <td className="py-3 px-3 text-center font-mono border-r border-slate-300/80">{totals.sundays}</td>
                <td className="py-3 px-3 text-center font-mono border-r border-slate-300/80">{totals.actualDutyDay}</td>
                <td className="py-3 px-3.5 text-center font-mono font-bold text-slate-900 border-r-2 border-slate-400">{totals.daysPay}</td>

                {/* 4. Attendance based Salary Totals */}
                <td className="py-3 px-3.5 text-right font-mono border-r border-slate-300/80">₹{totals.attBasic.toLocaleString('en-IN')}</td>
                <td className="py-3 px-3.5 text-right font-mono border-r border-slate-300/80">₹{totals.attHra.toLocaleString('en-IN')}</td>
                <td className="py-3 px-3.5 text-right font-mono border-r border-slate-300/80">₹{totals.attConv.toLocaleString('en-IN')}</td>
                <td className="py-3 px-3.5 text-right font-mono border-r border-slate-300/80">₹{totals.attOth.toLocaleString('en-IN')}</td>
                <td className="py-3 px-4 text-right font-mono font-bold text-teal-950 border-r-2 border-slate-400">₹{totals.attGrossPay.toLocaleString('en-IN')}</td>

                {/* 5. Extra Allowances Totals */}
                <td className="py-3 px-3 text-center font-mono border-r border-slate-300/80">{totals.extraDays}</td>
                <td className="py-3 px-3.5 text-right font-mono border-r border-slate-300/80">₹{totals.extraDaysAmt.toLocaleString('en-IN')}</td>
                <td className="py-3 px-3.5 text-right font-mono border-r border-slate-300/80">₹{totals.reimbursementAmt.toLocaleString('en-IN')}</td>
                <td className="py-3 px-3.5 text-right font-mono border-r border-slate-300/80">₹{totals.mobileAllw.toLocaleString('en-IN')}</td>
                <td className="py-3 px-3.5 text-right font-mono border-r border-slate-300/80">₹{totals.outStationAllw.toLocaleString('en-IN')}</td>
                <td className="py-3 px-3 text-right font-mono border-r border-slate-300/80">₹{totals.bonus.toLocaleString('en-IN')}</td>
                <td className="py-3 px-3 text-right font-mono border-r border-slate-300/80">₹{totals.travelAllw.toLocaleString('en-IN')}</td>
                <td className="py-3 px-3.5 text-right font-mono border-r border-slate-300/80">₹{totals.cleaningAllw.toLocaleString('en-IN')}</td>
                <td className="py-3 px-3 text-right font-mono border-r border-slate-300/80">₹{totals.strAllw.toLocaleString('en-IN')}</td>
                <td className="py-3 px-3.5 text-right font-mono border-r-2 border-slate-400">₹{totals.otherAllw.toLocaleString('en-IN')}</td>

                {/* 6. OT Totals */}
                <td className="py-3 px-3 text-center font-mono border-r border-slate-300/80">{totals.otHours}h</td>
                <td className="py-3 px-3 text-center font-mono border-r border-slate-300/80">-</td>
                <td className="py-3 px-3.5 text-right font-mono border-r border-slate-300/80">₹{totals.currentOtAmt.toLocaleString('en-IN')}</td>
                <td className="py-3 px-3.5 text-right font-mono border-r border-slate-300/80">₹{totals.otArrears.toLocaleString('en-IN')}</td>
                <td className="py-3 px-4 text-right font-mono font-bold text-purple-950 border-r-2 border-slate-400">₹{totals.totalOt.toLocaleString('en-IN')}</td>

                {/* 7. Total Gross Payout Total */}
                <td className="py-3 px-5 text-right font-mono font-black text-indigo-950 bg-indigo-50/50 border-r-2 border-slate-400">
                  ₹{totals.totalGrossPayout.toLocaleString('en-IN')}
                </td>

                {/* 8. Deductions Totals */}
                <td className="py-3 px-3.5 text-right font-mono border-r border-slate-300/80">₹{totals.pfEmp.toLocaleString('en-IN')}</td>
                <td className="py-3 px-3.5 text-right font-mono border-r border-slate-300/80">₹{totals.pfEmpr.toLocaleString('en-IN')}</td>
                <td className="py-3 px-3.5 text-right font-mono border-r border-slate-300/80">₹{totals.esicEmp.toLocaleString('en-IN')}</td>
                <td className="py-3 px-3.5 text-right font-mono border-r border-slate-300/80">₹{totals.esicEmpr.toLocaleString('en-IN')}</td>
                <td className="py-3 px-3 text-right font-mono border-r border-slate-300/80">₹{totals.pt.toLocaleString('en-IN')}</td>
                <td className="py-3 px-3 text-right font-mono border-r border-slate-300/80">₹{totals.fines.toLocaleString('en-IN')}</td>
                <td className="py-3 px-3 text-right font-mono border-r border-slate-300/80">₹{totals.penalty.toLocaleString('en-IN')}</td>
                <td className="py-3 px-3.5 text-right font-mono border-r border-slate-300/80">₹{totals.loanAdvance.toLocaleString('en-IN')}</td>
                <td className="py-3 px-3.5 text-right font-mono border-r border-slate-300/80">₹{totals.extraAdjustments.toLocaleString('en-IN')}</td>
                <td className="py-3 px-4 text-right font-mono font-bold text-rose-800 border-r-2 border-slate-400">
                  ₹{totals.totalDeductions.toLocaleString('en-IN')}
                </td>

                {/* 9. Net Pay Total */}
                <td className="py-3 px-6 text-right font-mono font-black text-emerald-950 bg-emerald-100 sticky right-0 z-20">
                  ₹{totals.netPay.toLocaleString('en-IN')}
                </td>
              </tr>
            </tfoot>
          </table>
        </div>
      </div>
    </div>
  )
}
