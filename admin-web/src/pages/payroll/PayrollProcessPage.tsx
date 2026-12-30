import { useCallback, useEffect, useMemo, useState } from 'react'
import { apiClient } from '../../api/client'
import { useAuth } from '../../auth/AuthContext'
import { can } from '../../auth/rbac'
import { useScopedBranchesAndCategories } from '../../hooks/useScopedBranchesAndCategories'
import { useToast } from '../../components/common/Toast'
import { PageHelpBanner } from '../../components/common/PageHelpBanner'
import { PageTopBar, PageFilterBar } from '../../components/common/PageChrome'
import { MonthPicker } from '../../components/common/UnifiedCalendars'
import { getTodayIst } from '../../utils/dateUtils'

interface ApiPayrollLine {
  id: number
  driver_id: number
  emp_code: string
  driver_name: string
  doj: string | null
  pan_no: string | null
  pf_no: string | null
  branch_id: number | null
  branch_name: string
  category_id: number | null
  category_name: string
  days_pay: number | null
  att_gross_pay: number | null
  extra_allowances_total: number | null
  total_ot: number | null
  total_gross_payout: number | null
  total_deductions: number | null
  net_pay: number | null
  salary_missing: boolean
  tax_rule_missing?: boolean
  package_snapshot?: {
    salary_config?: {
      components?: {
        earnings?: {
          basic?: number
          hra?: number
          conveyance?: number
          other_allowance?: number
        }
        overtime?: {
          ot_rate_per_hour?: number
        }
      }
    }
    breakdown?: {
      att_salary?: { basic?: number; hra?: number; conv?: number; other?: number }
      allowances?: {
        reimbursement?: number
        arrears?: number
        extra_days?: number
        extra_days_amount?: number
        offday_allowance?: number
      }
      ot?: { current_ot?: number }
      deductions?: {
        pf_emp?: number
        pf_empr?: number | null
        esic_emp?: number
        esic_empr?: number | null
        pt?: number
        loan?: number
      }
      esic?: {
        working_days?: number
        basic_wages?: number
        total_wages?: number
        covered?: boolean
        employee_share?: number
        employer_share?: number | null
        total?: number
      }
    }
  }
  attendance_snapshot?: {
    days_in_month?: number
    paid_days?: number
    present_days?: number
    normal_present_days?: number
    worked_offday_count?: number
    half_day_count?: number
    paid_leave_days?: number
    granted_absent_days?: number
    unpaid_leave_days?: number
    ungranted_absent_days?: number
    paid_offs_count?: number
    holiday_days?: number
    sundays_count?: number
    absent_days?: number
    marked_count?: number
    marked_items?: Array<{ date: string; reason: string }>
    ot_hours?: number
    allowance?: number
    pending_flagged_count?: number
    pending_flagged_dates?: string[]
    pending_held_ot_hours?: number
    extra_days?: number
    offday_allowance_missing?: boolean
    offday_cap_breach?: boolean
  }
  is_stopped: boolean
  payment_status: string
  utr_reference: string | null
}

interface PostLockApproval {
  attendance_id: number
  driver_id: number
  driver_name: string
  emp_code: string
  date: string
  overtime_hours: number
  duty_hours_worked: number
  resolved_at: string | null
  resolved_by_email: string | null
  reason: string
}

interface ApiPayrollRunSummary {
  id: number
  pay_month: number
  branch_id: number | null
  status: string
  total_drivers: number
  total_gross: number
  total_deductions: number
  total_net_pay: number
  created_by_id: number | null
}

interface ApiPayrollRunDetail extends ApiPayrollRunSummary {
  lines: ApiPayrollLine[]
  post_lock_approvals?: PostLockApproval[]
}

function fmtMoney(val: number | null | undefined): string {
  if (val === null || val === undefined) return '-'
  return `₹${Number(val).toLocaleString('en-IN')}`
}

function fmtNum(val: number | null | undefined): string {
  if (val === null || val === undefined) return '-'
  return String(val)
}

function toPayMonthInt(ym: string): number {
  const [y, m] = (ym || '').split('-').map(Number)
  if (!y || !m) return 0
  return y * 100 + m
}

export default function PayrollProcessPage() {
  const { user } = useAuth()
  const { showToast } = useToast()

  const canRun = can(user, 'edit', 'payroll') || user?.role === 'super_admin' || user?.role === 'payroll_manager'
  const canVerify = can(user, 'edit', 'payroll') || user?.role === 'super_admin' || user?.role === 'branch_admin'
  const canLock = can(user, 'edit', 'payroll') || user?.role === 'super_admin' || user?.role === 'branch_admin'
  const canExport = can(user, 'export', 'payroll')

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

  const [selectedMonth, setSelectedMonth] = useState(() => getTodayIst().slice(0, 7))
  const [search, setSearch] = useState('')
  const [showHelp, setShowHelp] = useState(false)
  const [loading, setLoading] = useState(false)
  const [isRunning, setIsRunning] = useState(false)
  const [isActing, setIsActing] = useState(false)
  const [runDetail, setRunDetail] = useState<ApiPayrollRunDetail | null>(null)
  const [showReopenModal, setShowReopenModal] = useState(false)
  const [reopenReason, setReopenReason] = useState('')

  const payMonthInt = useMemo(() => toPayMonthInt(selectedMonth), [selectedMonth])
  const requestedBranchId = selectedBranch === 'All' ? null : Number(selectedBranch)

  const fetchRunForSelection = useCallback(async () => {
    if (!payMonthInt) return
    setLoading(true)
    try {
      const listRes = await apiClient.get<ApiPayrollRunSummary[]>('/v1/admin/payroll/runs')
      const runs = Array.isArray(listRes.data) ? listRes.data : []
      const match = runs.find(
        (r) => r.pay_month === payMonthInt && (r.branch_id ?? null) === requestedBranchId
      )
      if (!match) {
        setRunDetail(null)
        return
      }
      const detailRes = await apiClient.get<ApiPayrollRunDetail>(`/v1/admin/payroll/runs/${match.id}`)
      setRunDetail(detailRes.data)
    } catch (err: any) {
      showToast(err?.response?.data?.detail || 'Failed to load payroll run', 'error')
      setRunDetail(null)
    } finally {
      setLoading(false)
    }
  }, [payMonthInt, requestedBranchId, showToast])

  useEffect(() => {
    void fetchRunForSelection()
  }, [fetchRunForSelection])

  const handleRunProcess = async () => {
    if (!payMonthInt) return
    setIsRunning(true)
    try {
      const postRes = await apiClient.post<ApiPayrollRunSummary>('/v1/admin/payroll/runs', {
        pay_month: payMonthInt,
        branch_id: requestedBranchId,
      })
      const detailRes = await apiClient.get<ApiPayrollRunDetail>(
        `/v1/admin/payroll/runs/${postRes.data.id}`
      )
      setRunDetail(detailRes.data)
      showToast(
        `Payroll computed for ${selectedMonth} (${detailRes.data.lines.length} drivers)`,
        'success'
      )
    } catch (err: any) {
      showToast(err?.response?.data?.detail || 'Failed to run payroll', 'error')
    } finally {
      setIsRunning(false)
    }
  }

  const handleVerifyRun = async () => {
    if (!runDetail) return
    setIsActing(true)
    try {
      await apiClient.post(`/v1/admin/payroll/runs/${runDetail.id}/verify`)
      await fetchRunForSelection()
      showToast('Payroll run verified', 'success')
    } catch (err: any) {
      showToast(err?.response?.data?.detail || 'Failed to verify payroll run', 'error')
    } finally {
      setIsActing(false)
    }
  }

  const handleReopenRun = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!runDetail) return
    const reason = reopenReason.trim()
    if (!reason) {
      showToast('Please enter a reason to reopen this verified run', 'error')
      return
    }
    setIsActing(true)
    try {
      await apiClient.post(`/v1/admin/payroll/runs/${runDetail.id}/reopen`, { reason })
      setShowReopenModal(false)
      setReopenReason('')
      await fetchRunForSelection()
      showToast('Payroll run reopened to COMPUTED. Verify again before locking.', 'info')
    } catch (err: any) {
      showToast(err?.response?.data?.detail || 'Failed to reopen payroll run', 'error')
    } finally {
      setIsActing(false)
    }
  }

  const handleLockRun = async () => {
    if (!runDetail) return
    const missingRows = runDetail.lines.filter((l) => l.salary_missing || l.tax_rule_missing)
    const pendingFlaggedRows = runDetail.lines.filter(
      (l) => (l.attendance_snapshot?.pending_flagged_count ?? 0) > 0
    )
    const warnings: string[] = []
    if (missingRows.length > 0) {
      const names = missingRows.map((m) => m.driver_name).join(', ')
      warnings.push(`${missingRows.length} driver(s) have missing salary/tax rules (${names}).`)
    }
    if (pendingFlaggedRows.length > 0) {
      const details = pendingFlaggedRows
        .map(
          (p) =>
            `${p.driver_name} (${p.attendance_snapshot?.pending_flagged_count} day(s), ${p.attendance_snapshot?.pending_held_ot_hours ?? 0}h OT held)`
        )
        .join(', ')
      warnings.push(`${pendingFlaggedRows.length} driver(s) have pending flagged attendance days: ${details}.`)
    }
    if (warnings.length > 0) {
      const ok = window.confirm(`${warnings.join('\n')}\nLock payroll anyway?`)
      if (!ok) return
    }
    setIsActing(true)
    try {
      await apiClient.post(`/v1/admin/payroll/runs/${runDetail.id}/lock`)
      await fetchRunForSelection()
      showToast('Payroll run locked', 'success')
    } catch (err: any) {
      showToast(err?.response?.data?.detail || 'Failed to lock payroll run', 'error')
    } finally {
      setIsActing(false)
    }
  }

  const handleExportCsv = async () => {
    if (!runDetail) return
    try {
      const params: Record<string, string> = { export_format: 'xlsx' }
      if (selectedBranch !== 'All') params.branch_id = selectedBranch
      if (selectedCategory !== 'All') params.category_id = selectedCategory
      const res = await apiClient.get(`/v1/admin/payroll/runs/${runDetail.id}/export`, {
        params,
        responseType: 'blob',
      })
      const blob = new Blob([res.data], {
        type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
      })
      const url = window.URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = `payroll_${runDetail.pay_month}_run_${runDetail.id}.xlsx`
      document.body.appendChild(link)
      link.click()
      link.remove()
      window.URL.revokeObjectURL(url)
    } catch (err: any) {
      showToast(err?.response?.data?.detail || 'Failed to export payroll Excel', 'error')
    }
  }

  const filteredLines = useMemo(() => {
    const lines = runDetail?.lines || []
    const q = search.trim().toLowerCase()
    return lines.filter((li) => {
      if (selectedBranch !== 'All' && String(li.branch_id ?? '') !== selectedBranch) return false
      if (selectedCategory !== 'All' && String(li.category_id ?? '') !== selectedCategory) return false
      if (q) {
        const nameMatch = (li.driver_name || '').toLowerCase().includes(q)
        const codeMatch = (li.emp_code || '').toLowerCase().includes(q)
        if (!nameMatch && !codeMatch) return false
      }
      return true
    })
  }, [runDetail, selectedBranch, selectedCategory, search])

  // Totals strictly exclude salary_missing = true rows
  const totals = useMemo(() => {
    return filteredLines.reduce(
      (acc, r) => {
        if (r.salary_missing) return acc
        const earn = r.package_snapshot?.salary_config?.components?.earnings
        const basic = earn?.basic ?? 0
        const hra = earn?.hra ?? 0
        const conv = earn?.conveyance ?? 0
        const oth = earn?.other_allowance ?? 0
        return {
          pkgBasic: acc.pkgBasic + basic,
          pkgHra: acc.pkgHra + hra,
          pkgConv: acc.pkgConv + conv,
          pkgOth: acc.pkgOth + oth,
          pkgTotal: acc.pkgTotal + (basic + hra + conv + oth),
          daysPay: acc.daysPay + (r.days_pay ?? 0),
          attGrossPay: acc.attGrossPay + (r.att_gross_pay ?? 0),
          extraAllowances: acc.extraAllowances + (r.extra_allowances_total ?? 0),
          totalOt: acc.totalOt + (r.total_ot ?? 0),
          totalGrossPayout: acc.totalGrossPayout + (r.total_gross_payout ?? 0),
          totalDeductions: acc.totalDeductions + (r.total_deductions ?? 0),
          netPay: acc.netPay + (r.net_pay ?? 0),
          validCount: acc.validCount + 1,
        }
      },
      {
        pkgBasic: 0,
        pkgHra: 0,
        pkgConv: 0,
        pkgOth: 0,
        pkgTotal: 0,
        daysPay: 0,
        attGrossPay: 0,
        extraAllowances: 0,
        totalOt: 0,
        totalGrossPayout: 0,
        totalDeductions: 0,
        netPay: 0,
        validCount: 0,
      }
    )
  }, [filteredLines])

  const isLockedOrPublished =
    runDetail?.status === 'LOCKED' ||
    runDetail?.status === 'PUBLISHED' ||
    runDetail?.status === 'PAID'

  const canRerun = canRun && !isLockedOrPublished && runDetail?.status !== 'VERIFIED'
  const canReopen = (canRun || canVerify || canLock) && runDetail?.status === 'VERIFIED'

  const missingCount = filteredLines.filter((l) => l.salary_missing).length

  return (
    <div className="flex-1 flex flex-col min-h-[calc(100vh-3.75rem)] bg-white font-['Inter',sans-serif]">
      <PageTopBar
        breadcrumbs={['Payroll', 'Process', 'Payroll Process']}
        countText={
          runDetail ? (
            <span>
              Status: <strong className="text-slate-900">{runDetail.status}</strong> ·{' '}
              <strong className="text-slate-800">{filteredLines.length}</strong> rows
              {missingCount > 0 && (
                <span className="ml-1.5 text-amber-700 font-semibold">
                  ({missingCount} missing salary)
                </span>
              )}
            </span>
          ) : (
            <span>No run computed for {selectedMonth}</span>
          )
        }
        onRefresh={() => void fetchRunForSelection()}
        refreshing={loading || isRunning}
        showHelp={showHelp}
        onToggleHelp={() => setShowHelp((prev) => !prev)}
        actions={
          <div className="flex items-center gap-2">
            {canRerun && (
              <button
                type="button"
                onClick={() => void handleRunProcess()}
                disabled={isRunning || loading}
                className="h-9 px-3.5 text-[13px] font-semibold text-white bg-[#e11d48] hover:bg-[#be123c] rounded-[6px] transition-colors flex items-center gap-1.5 cursor-pointer disabled:opacity-60"
              >
                <span className="material-symbols-outlined text-[16px]">play_arrow</span>
                <span>{isRunning ? 'Running...' : runDetail ? 'Re-run Payroll' : 'Run Payroll'}</span>
              </button>
            )}
            {canVerify && runDetail?.status === 'COMPUTED' && (() => {
              const monthNotEnded = selectedMonth >= getTodayIst().slice(0, 7)
              return (
                <button
                  type="button"
                  onClick={() => void handleVerifyRun()}
                  disabled={isActing || monthNotEnded}
                  title={
                    monthNotEnded
                      ? 'Verification is only allowed after the pay month has ended'
                      : 'Verify payroll run'
                  }
                  className="h-9 px-3.5 text-[13px] font-semibold text-blue-700 bg-blue-50 hover:bg-blue-100 border border-blue-200 rounded-[6px] cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  Verify
                </button>
              )
            })()}
            {canReopen && (
              <button
                type="button"
                onClick={() => {
                  setReopenReason('')
                  setShowReopenModal(true)
                }}
                disabled={isActing}
                className="h-9 px-3.5 text-[13px] font-semibold text-amber-800 bg-amber-50 hover:bg-amber-100 border border-amber-200 rounded-[6px] cursor-pointer disabled:opacity-60"
              >
                Reopen
              </button>
            )}
            {canLock && runDetail?.status === 'VERIFIED' && (
              <button
                type="button"
                onClick={() => void handleLockRun()}
                disabled={isActing}
                className="h-9 px-3.5 text-[13px] font-semibold text-emerald-700 bg-emerald-50 hover:bg-emerald-100 border border-emerald-200 rounded-[6px] cursor-pointer disabled:opacity-60"
              >
                Lock
              </button>
            )}
            {canExport && runDetail && (
              <button
                type="button"
                onClick={() => void handleExportCsv()}
                className="h-9 px-3.5 text-[13px] font-medium text-slate-700 bg-white hover:bg-slate-50 border border-slate-300 rounded-[6px] transition-colors flex items-center gap-1.5 cursor-pointer"
              >
                <span className="material-symbols-outlined text-[16px]">download</span>
                <span>Export</span>
              </button>
            )}
          </div>
        }
      />

      <PageHelpBanner isOpen={showHelp} onClose={() => setShowHelp(false)}>
        On <strong className="font-semibold text-slate-800">Payroll Process</strong>, run or inspect monthly payroll from live PostgreSQL salary packages, attendance, overtime, loans, and statutory deductions. Drivers without a configured salary package appear with <strong className="text-amber-800">Salary package missing</strong>, &quot;-&quot; for money fields, and are excluded from run totals.
      </PageHelpBanner>

      <PageFilterBar
        search={search}
        onSearchChange={setSearch}
        searchPlaceholder="Search driver..."
        branches={branches}
        selectedBranch={selectedBranch}
        onBranchChange={setSelectedBranch}
        isBranchLocked={isBranchLocked}
        categories={filteredCategories}
        selectedCategory={selectedCategory}
        onCategoryChange={setSelectedCategory}
        isCategoryLocked={isCategoryLocked}
      >
        <div className="w-44">
          <MonthPicker value={selectedMonth} onChange={setSelectedMonth} />
        </div>
      </PageFilterBar>

      {/* Post-lock attendance approvals banner (arrear candidates) */}
      {runDetail?.post_lock_approvals && runDetail.post_lock_approvals.length > 0 && (
        <div className="mx-6 mt-3 mb-1 rounded-[7px] border border-amber-300 bg-amber-50 px-4 py-2.5 text-xs text-amber-950">
          <div className="font-semibold">
            Post-Lock Attendance Approvals ({runDetail.post_lock_approvals.length}) — Locked run is unchanged; process as arrears:
          </div>
          <ul className="mt-1 list-disc pl-5 space-y-0.5">
            {runDetail.post_lock_approvals.map((a) => (
              <li key={`${a.attendance_id}-${a.date}`}>
                <span className="font-semibold">{a.driver_name}</span> ({a.emp_code}) on {a.date} — {a.overtime_hours}h OT
                {a.reason ? ` • Reason: ${a.reason}` : ''}
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Full-Width Edge-to-Edge Master Salary Table */}
      <div className="flex-1 flex flex-col bg-white overflow-hidden">
        <div className="flex-1 overflow-auto">
          <table className="w-full text-left border-collapse text-xs whitespace-nowrap">
            <thead>
              <tr className="bg-white border-b border-slate-300 text-[10px] font-bold uppercase tracking-wider select-none text-center sticky top-0 z-30">
                <th colSpan={6} className="py-2.5 px-4 bg-slate-100 text-slate-800 border-r-2 border-slate-400">
                  1. Employee Details
                </th>
                <th colSpan={5} className="py-2.5 px-4 bg-blue-50/70 text-blue-900 border-r-2 border-slate-400">
                  2. Salary Package
                </th>
                <th colSpan={10} className="py-2.5 px-4 bg-emerald-50/70 text-emerald-950 border-r-2 border-slate-400">
                  3. Attendance
                </th>
                <th colSpan={5} className="py-2.5 px-4 bg-teal-50/70 text-teal-950 border-r-2 border-slate-400">
                  4. Attendance based Salary
                </th>
                <th colSpan={11} className="py-2.5 px-4 bg-amber-50/70 text-amber-950 border-r-2 border-slate-400">
                  5. Extra Allowances
                </th>
                <th colSpan={5} className="py-2.5 px-4 bg-purple-50/70 text-purple-950 border-r-2 border-slate-400">
                  6. OT (Overtime)
                </th>
                <th className="py-2.5 px-5 bg-indigo-100 text-indigo-950 font-bold border-r-2 border-slate-400">
                  7. Total Gross Payout
                </th>
                <th colSpan={10} className="py-2.5 px-4 bg-rose-50/70 text-rose-950 border-r-2 border-slate-400">
                  8. Deductions
                </th>
                <th className="py-2.5 px-6 bg-emerald-200 text-emerald-950 font-black sticky right-0 z-40 text-right">
                  9. Net Pay
                </th>
              </tr>

              <tr className="bg-[#eef2f6] border-b border-slate-300 text-xs font-semibold text-slate-700 select-none sticky top-8 z-20">
                <th className="py-3 px-3 w-14 sticky left-0 bg-[#eef2f6] z-20 border-r border-slate-300/80 text-center">Sr.No.</th>
                <th className="py-3 px-3.5 border-r border-slate-300/80">Driver ID</th>
                <th className="py-3 px-3.5 border-r border-slate-300/80">D.O.J</th>
                <th className="py-3 px-3.5 border-r border-slate-300/80">PAN NO</th>
                <th className="py-3 px-3.5 border-r border-slate-300/80">PF NO</th>
                <th className="py-3 px-4 sticky left-14 bg-[#eef2f6] z-20 border-r-2 border-slate-400">Name</th>

                <th className="py-3 px-3.5 text-right border-r border-slate-300/80">Basic</th>
                <th className="py-3 px-3.5 text-right border-r border-slate-300/80">HRA</th>
                <th className="py-3 px-3.5 text-right border-r border-slate-300/80">Conv</th>
                <th className="py-3 px-3.5 text-right border-r border-slate-300/80">Oth Allw</th>
                <th className="py-3 px-4 text-right font-bold text-slate-900 border-r-2 border-slate-400">Total</th>

                <th className="py-3 px-3 text-center border-r border-slate-300/80">Days month</th>
                <th className="py-3 px-3 text-center border-r border-slate-300/80">Present</th>
                <th className="py-3 px-3 text-center border-r border-slate-300/80">Worked on Off Day</th>
                <th className="py-3 px-3 text-center border-r border-slate-300/80">Paid Offs</th>
                <th className="py-3 px-3 text-center border-r border-slate-300/80">Paid Holidays</th>
                <th className="py-3 px-3 text-center border-r border-slate-300/80">Marked</th>
                <th className="py-3 px-3 text-center border-r border-slate-300/80">Ungranted Absent</th>
                <th className="py-3 px-3 text-center border-r border-slate-300/80">Granted Absent</th>
                <th className="py-3 px-3 text-center border-r border-slate-300/80">Actual Duty day</th>
                <th className="py-3 px-3.5 text-center font-bold text-slate-900 border-r-2 border-slate-400">Days Pay</th>

                <th className="py-3 px-3.5 text-right border-r border-slate-300/80">Basic</th>
                <th className="py-3 px-3.5 text-right border-r border-slate-300/80">H.R.A.</th>
                <th className="py-3 px-3.5 text-right border-r border-slate-300/80">Conv</th>
                <th className="py-3 px-3.5 text-right border-r border-slate-300/80">Other allow</th>
                <th className="py-3 px-4 text-right font-bold text-teal-950 border-r-2 border-slate-400">Gross Pay</th>

                <th className="py-3 px-3 text-center border-r border-slate-300/80">EXTRA DAYS</th>
                <th className="py-3 px-3.5 text-right border-r border-slate-300/80">EXTRA DAYS AMOUNT</th>
                <th className="py-3 px-3.5 text-right border-r border-slate-300/80">Off-day Allowance</th>
                <th className="py-3 px-3.5 text-right border-r border-slate-300/80">Reimbursement Amount</th>
                <th className="py-3 px-3.5 text-right border-r border-slate-300/80">Mobile</th>
                <th className="py-3 px-3.5 text-right border-r border-slate-300/80">Out-Station Driver</th>
                <th className="py-3 px-3.5 text-right border-r border-slate-300/80">Bonus</th>
                <th className="py-3 px-3.5 text-right border-r border-slate-300/80">Travel</th>
                <th className="py-3 px-3.5 text-right border-r border-slate-300/80">Cleaning</th>
                <th className="py-3 px-3.5 text-right border-r border-slate-300/80">STR</th>
                <th className="py-3 px-3.5 text-right border-r-2 border-slate-400">Any other</th>

                <th className="py-3 px-3 text-center border-r border-slate-300/80">OT Hours</th>
                <th className="py-3 px-3 text-center border-r border-slate-300/80">Rate</th>
                <th className="py-3 px-3.5 text-right border-r border-slate-300/80">Current OT Amount</th>
                <th className="py-3 px-3.5 text-right border-r border-slate-300/80">OT Arrears</th>
                <th className="py-3 px-4 text-right font-bold text-purple-950 border-r-2 border-slate-400">Total OT</th>

                <th className="py-3 px-5 text-right font-bold text-indigo-950 bg-indigo-50/60 border-r-2 border-slate-400">
                  Total Gross Payout
                </th>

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

                <th className="py-3 px-6 text-right font-black text-emerald-950 bg-emerald-100 sticky right-0 z-20">
                  Net Pay
                </th>
              </tr>
            </thead>

            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={53} className="py-12 text-center text-slate-500">
                    Loading payroll run...
                  </td>
                </tr>
              ) : filteredLines.length === 0 ? (
                <tr>
                  <td colSpan={53} className="py-12 text-center text-slate-500">
                    No payroll lines for {selectedMonth}. Click &quot;Run Payroll&quot; to compute.
                  </td>
                </tr>
              ) : (
                filteredLines.map((r, idx) => {
                  const missing = r.salary_missing || r.tax_rule_missing
                  const earn = r.package_snapshot?.salary_config?.components?.earnings
                  const otRate = r.package_snapshot?.salary_config?.components?.overtime?.ot_rate_per_hour
                  const bd = r.package_snapshot?.breakdown
                  const att = r.attendance_snapshot
                  const pkgTotal =
                    !missing && earn
                      ? (earn.basic ?? 0) + (earn.hra ?? 0) + (earn.conveyance ?? 0) + (earn.other_allowance ?? 0)
                      : null

                  return (
                    <tr key={r.id} className="hover:bg-slate-50/80 transition-colors">
                      {/* 1. Employee Details */}
                      <td className="py-3 px-3 font-mono text-slate-400 sticky left-0 bg-white z-10 border-r border-slate-100 text-center">
                        {idx + 1}
                      </td>
                      <td className="py-3 px-3.5 font-mono font-bold text-slate-800 border-r border-slate-100">
                        {r.emp_code}
                      </td>
                      <td className="py-3 px-3.5 text-slate-600 border-r border-slate-100">{r.doj || '-'}</td>
                      <td className="py-3 px-3.5 font-mono text-slate-600 border-r border-slate-100">
                        {r.pan_no || '-'}
                      </td>
                      <td className="py-3 px-3.5 font-mono text-slate-600 border-r border-slate-100">
                        {r.pf_no || '-'}
                      </td>
                      <td className="py-3 px-4 font-semibold text-slate-900 sticky left-14 bg-white z-10 border-r-2 border-slate-300">
                        <div className="flex flex-col gap-0.5">
                          <div className="flex items-center gap-2">
                            <span>{r.driver_name}</span>
                            {missing && (
                              <span className="inline-flex px-2 py-0.5 text-[10px] font-semibold rounded-[6px] bg-amber-50 text-amber-800 border border-amber-200">
                                {r.salary_missing && r.tax_rule_missing
                                  ? 'Salary & Tax rule missing'
                                  : r.tax_rule_missing
                                    ? 'Tax rule missing'
                                    : 'Salary package missing'}
                              </span>
                            )}
                          </div>
                          {(att?.pending_flagged_count ?? 0) > 0 && (
                            <span className="text-[10px] font-medium text-rose-700">
                              {att?.pending_flagged_count} flagged ({(att?.pending_flagged_dates || []).join(', ')}) ·{' '}
                              {att?.pending_held_ot_hours ?? 0}h OT held
                            </span>
                          )}
                          {att?.offday_allowance_missing && (
                            <span className="inline-flex self-start px-1.5 py-0.5 text-[10px] font-semibold rounded-[5px] bg-amber-50 text-amber-800 border border-amber-200">
                              Off-day allowance not set
                            </span>
                          )}
                          {att?.offday_cap_breach && (
                            <span className="inline-flex self-start px-1.5 py-0.5 text-[10px] font-semibold rounded-[5px] bg-rose-50 text-rose-800 border border-rose-200">
                              Off-day cap breached
                            </span>
                          )}
                        </div>
                      </td>

                      {/* 2. Salary Package */}
                      <td className="py-3 px-3.5 text-right font-mono text-slate-700 border-r border-slate-100">
                        {missing ? '-' : fmtMoney(earn?.basic)}
                      </td>
                      <td className="py-3 px-3.5 text-right font-mono text-slate-700 border-r border-slate-100">
                        {missing ? '-' : fmtMoney(earn?.hra)}
                      </td>
                      <td className="py-3 px-3.5 text-right font-mono text-slate-700 border-r border-slate-100">
                        {missing ? '-' : fmtMoney(earn?.conveyance)}
                      </td>
                      <td className="py-3 px-3.5 text-right font-mono text-slate-700 border-r border-slate-100">
                        {missing ? '-' : fmtMoney(earn?.other_allowance)}
                      </td>
                      <td className="py-3 px-4 text-right font-mono font-bold text-slate-900 border-r-2 border-slate-300">
                        {missing ? '-' : fmtMoney(pkgTotal)}
                      </td>

                      {/* 3. Attendance Breakdown */}
                      <td className="py-3 px-3 text-center font-mono text-slate-700 border-r border-slate-100">
                        {fmtNum(att?.days_in_month)}
                      </td>
                      <td className="py-3 px-3 text-center font-mono text-slate-800 border-r border-slate-100">
                        {fmtNum(att?.normal_present_days ?? att?.present_days)}
                      </td>
                      <td className="py-3 px-3 text-center font-mono text-emerald-700 border-r border-slate-100">
                        {fmtNum(att?.worked_offday_count ?? att?.extra_days ?? 0)}
                      </td>
                      <td className="py-3 px-3 text-center font-mono text-slate-700 border-r border-slate-100">
                        {fmtNum(att?.paid_offs_count ?? 0)}
                      </td>
                      <td className="py-3 px-3 text-center font-mono text-slate-700 border-r border-slate-100">
                        {fmtNum(att?.holiday_days)}
                      </td>
                      <td className="py-3 px-3 text-center font-mono border-r border-slate-100 relative group">
                        <span
                          className={`inline-flex items-center justify-center px-2 py-0.5 rounded-[5px] text-xs font-semibold ${
                            (att?.marked_count ?? 0) > 0
                              ? 'bg-amber-50 text-amber-800 border border-amber-200 cursor-pointer'
                              : 'text-slate-500'
                          }`}
                        >
                          {fmtNum(att?.marked_count ?? 0)}
                        </span>
                        {(att?.marked_items?.length ?? 0) > 0 && (
                          <div className="hidden group-hover:block absolute left-1/2 -translate-x-1/2 top-full mt-1 w-72 max-h-56 overflow-y-auto bg-white border border-slate-200 shadow-xl rounded-[6px] p-2.5 text-left z-50 whitespace-normal">
                            <div className="text-[11px] font-semibold text-slate-800 border-b border-slate-100 pb-1 mb-1.5">
                              Marked Dates ({att?.marked_count})
                            </div>
                            <div className="space-y-1 text-[11px] text-slate-700">
                              {att?.marked_items?.map((mi) => (
                                <div key={`${mi.date}-${mi.reason}`} className="leading-snug">
                                  <span className="font-mono font-semibold text-slate-900">{mi.date}</span>
                                  <span> : {mi.reason}</span>
                                </div>
                              ))}
                            </div>
                          </div>
                        )}
                      </td>
                      <td className="py-3 px-3 text-center font-mono text-rose-700 border-r border-slate-100">
                        {fmtNum(att?.ungranted_absent_days ?? att?.absent_days)}
                      </td>
                      <td className="py-3 px-3 text-center font-mono text-blue-700 border-r border-slate-100">
                        {fmtNum(att?.granted_absent_days ?? att?.paid_leave_days ?? 0)}
                      </td>
                      <td className="py-3 px-3 text-center font-mono text-slate-800 border-r border-slate-100">
                        {fmtNum(att?.paid_days)}
                      </td>
                      <td className="py-3 px-3.5 text-center font-mono font-bold text-slate-900 border-r-2 border-slate-300">
                        {missing ? '-' : fmtMoney(r.days_pay)}
                      </td>

                      {/* 4. Attendance based Salary */}
                      <td className="py-3 px-3.5 text-right font-mono text-slate-700 border-r border-slate-100">
                        {missing ? '-' : fmtMoney(bd?.att_salary?.basic)}
                      </td>
                      <td className="py-3 px-3.5 text-right font-mono text-slate-700 border-r border-slate-100">
                        {missing ? '-' : fmtMoney(bd?.att_salary?.hra)}
                      </td>
                      <td className="py-3 px-3.5 text-right font-mono text-slate-700 border-r border-slate-100">
                        {missing ? '-' : fmtMoney(bd?.att_salary?.conv)}
                      </td>
                      <td className="py-3 px-3.5 text-right font-mono text-slate-700 border-r border-slate-100">
                        {missing ? '-' : fmtMoney(bd?.att_salary?.other)}
                      </td>
                      <td className="py-3 px-4 text-right font-mono font-bold text-teal-900 border-r-2 border-slate-300">
                        {missing ? '-' : fmtMoney(r.att_gross_pay)}
                      </td>

                      {/* 5. Extra Allowances */}
                      <td className="py-3 px-3 text-center font-mono text-slate-700 border-r border-slate-100">
                        {missing ? '-' : fmtNum(bd?.allowances?.extra_days ?? att?.extra_days)}
                      </td>
                      <td className="py-3 px-3.5 text-right font-mono text-slate-700 border-r border-slate-100">
                        {missing ? '-' : fmtMoney(bd?.allowances?.extra_days_amount)}
                      </td>
                      <td className="py-3 px-3.5 text-right font-mono text-slate-700 border-r border-slate-100">
                        {missing ? '-' : fmtMoney(bd?.allowances?.offday_allowance)}
                      </td>
                      <td className="py-3 px-3.5 text-right font-mono text-slate-700 border-r border-slate-100">
                        {missing ? '-' : fmtMoney(bd?.allowances?.reimbursement)}
                      </td>
                      <td className="py-3 px-3.5 text-right text-slate-500 border-r border-slate-100">-</td>
                      <td className="py-3 px-3.5 text-right text-slate-500 border-r border-slate-100">-</td>
                      <td className="py-3 px-3.5 text-right text-slate-500 border-r border-slate-100">-</td>
                      <td className="py-3 px-3.5 text-right text-slate-500 border-r border-slate-100">-</td>
                      <td className="py-3 px-3.5 text-right text-slate-500 border-r border-slate-100">-</td>
                      <td className="py-3 px-3.5 text-right text-slate-500 border-r border-slate-100">-</td>
                      <td className="py-3 px-3.5 text-right font-mono text-slate-700 border-r-2 border-slate-300">
                        {missing ? '-' : fmtMoney(bd?.allowances?.arrears)}
                      </td>

                      {/* 6. OT (Overtime) */}
                      <td className="py-3 px-3 text-center font-mono text-slate-800 border-r border-slate-100">
                        {fmtNum(att?.ot_hours)}
                      </td>
                      <td className="py-3 px-3 text-center font-mono text-slate-700 border-r border-slate-100">
                        {missing ? '-' : fmtMoney(otRate)}
                      </td>
                      <td className="py-3 px-3.5 text-right font-mono text-slate-700 border-r border-slate-100">
                        {missing ? '-' : fmtMoney(bd?.ot?.current_ot)}
                      </td>
                      <td className="py-3 px-3.5 text-right text-slate-500 border-r border-slate-100">-</td>
                      <td className="py-3 px-4 text-right font-mono font-bold text-purple-900 border-r-2 border-slate-300">
                        {missing ? '-' : fmtMoney(r.total_ot)}
                      </td>

                      {/* 7. Total Gross Payout */}
                      <td className="py-3 px-5 text-right font-mono font-bold text-indigo-950 bg-indigo-50/40 border-r-2 border-slate-300">
                        {missing ? '-' : fmtMoney(r.total_gross_payout)}
                      </td>

                      {/* 8. Deductions */}
                      <td className="py-3 px-3.5 text-right font-mono text-slate-700 border-r border-slate-100">
                        {missing ? '-' : fmtMoney(bd?.deductions?.pf_emp)}
                      </td>
                      <td className="py-3 px-3.5 text-right font-mono text-slate-700 border-r border-slate-100">
                        {missing || bd?.deductions?.pf_empr == null ? '-' : fmtMoney(bd.deductions.pf_empr)}
                      </td>
                      <td className="py-3 px-3.5 text-right font-mono text-slate-700 border-r border-slate-100">
                        {missing ? '-' : fmtMoney(bd?.deductions?.esic_emp)}
                      </td>
                      <td className="py-3 px-3.5 text-right font-mono text-slate-700 border-r border-slate-100">
                        {missing || bd?.deductions?.esic_empr == null ? '-' : fmtMoney(bd.deductions.esic_empr)}
                      </td>
                      <td className="py-3 px-3 text-right font-mono text-slate-700 border-r border-slate-100">
                        {missing ? '-' : fmtMoney(bd?.deductions?.pt)}
                      </td>
                      <td className="py-3 px-3 text-right text-slate-500 border-r border-slate-100">-</td>
                      <td className="py-3 px-3 text-right text-slate-500 border-r border-slate-100">-</td>
                      <td className="py-3 px-3.5 text-right font-mono text-slate-700 border-r border-slate-100">
                        {missing ? '-' : fmtMoney(bd?.deductions?.loan)}
                      </td>
                      <td className="py-3 px-3.5 text-right text-slate-500 border-r border-slate-100">-</td>
                      <td className="py-3 px-4 text-right font-mono font-bold text-rose-900 border-r-2 border-slate-300">
                        {missing ? '-' : fmtMoney(r.total_deductions)}
                      </td>

                      {/* 9. Net Pay */}
                      <td className="py-3 px-6 text-right font-mono font-black text-emerald-950 bg-emerald-50 sticky right-0 z-10">
                        {missing ? '-' : fmtMoney(r.net_pay)}
                      </td>
                    </tr>
                  )
                })
              )}
            </tbody>

            {filteredLines.length > 0 && (
              <tfoot>
                <tr className="bg-slate-100 border-t-2 border-slate-300 font-bold text-slate-900">
                  <td colSpan={6} className="py-3 px-4 sticky left-0 bg-slate-100 z-10 border-r-2 border-slate-300">
                    Totals ({totals.validCount} valid drivers, excluding {missingCount} missing)
                  </td>
                  <td className="py-3 px-3.5 text-right font-mono border-r border-slate-200">{fmtMoney(totals.pkgBasic)}</td>
                  <td className="py-3 px-3.5 text-right font-mono border-r border-slate-200">{fmtMoney(totals.pkgHra)}</td>
                  <td className="py-3 px-3.5 text-right font-mono border-r border-slate-200">{fmtMoney(totals.pkgConv)}</td>
                  <td className="py-3 px-3.5 text-right font-mono border-r border-slate-200">{fmtMoney(totals.pkgOth)}</td>
                  <td className="py-3 px-4 text-right font-mono border-r-2 border-slate-300">{fmtMoney(totals.pkgTotal)}</td>
                  <td colSpan={9} className="border-r border-slate-200" />
                  <td className="py-3 px-3.5 text-center font-mono border-r-2 border-slate-300">{fmtMoney(totals.daysPay)}</td>
                  <td colSpan={4} className="border-r border-slate-200" />
                  <td className="py-3 px-4 text-right font-mono border-r-2 border-slate-300">{fmtMoney(totals.attGrossPay)}</td>
                  <td colSpan={10} className="border-r border-slate-200" />
                  <td className="py-3 px-3.5 text-right font-mono border-r-2 border-slate-300">{fmtMoney(totals.extraAllowances)}</td>
                  <td colSpan={4} className="border-r border-slate-200" />
                  <td className="py-3 px-4 text-right font-mono border-r-2 border-slate-300">{fmtMoney(totals.totalOt)}</td>
                  <td className="py-3 px-5 text-right font-mono border-r-2 border-slate-300">{fmtMoney(totals.totalGrossPayout)}</td>
                  <td colSpan={9} className="border-r border-slate-200" />
                  <td className="py-3 px-4 text-right font-mono border-r-2 border-slate-300">{fmtMoney(totals.totalDeductions)}</td>
                  <td className="py-3 px-6 text-right font-mono bg-emerald-100 sticky right-0 z-10">
                    {fmtMoney(totals.netPay)}
                  </td>
                </tr>
              </tfoot>
            )}
          </table>
        </div>
      </div>

      {showReopenModal && (
        <div className="fixed inset-0 bg-slate-900/40 z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-[8px] border border-slate-200 shadow-xl w-full max-w-md overflow-hidden">
            <div className="px-5 py-3.5 border-b border-slate-200 flex items-center justify-between">
              <h3 className="text-[15px] font-semibold text-slate-900">
                Reopen Verified Payroll Run
              </h3>
              <button
                type="button"
                onClick={() => setShowReopenModal(false)}
                className="text-slate-400 hover:text-slate-700 cursor-pointer"
              >
                <span className="material-symbols-outlined text-[20px]">close</span>
              </button>
            </div>
            <form onSubmit={handleReopenRun} className="p-5 space-y-3.5 text-[13px]">
              <p className="text-slate-600 text-[12px]">
                Reopening returns this run to <strong>COMPUTED</strong> so it can be re-run. It must be verified again before locking.
              </p>
              <div>
                <label className="block text-[12px] font-medium text-slate-700 mb-1">
                  Reason for reopening <span className="text-rose-600">*</span>
                </label>
                <textarea
                  rows={3}
                  required
                  value={reopenReason}
                  onChange={(e) => setReopenReason(e.target.value)}
                  placeholder="Enter reason (e.g. Updated driver attendance or salary package)..."
                  className="w-full px-3 py-2 border border-slate-300 rounded-[6px] text-[13px] focus:outline-none focus:border-rose-500"
                />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowReopenModal(false)}
                  className="h-9 px-4 text-[13px] font-medium text-slate-700 bg-white border border-slate-300 rounded-[6px] hover:bg-slate-50 cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={isActing || !reopenReason.trim()}
                  className="h-9 px-4 text-[13px] font-semibold text-white bg-[#e11d48] hover:bg-[#be123c] rounded-[6px] cursor-pointer disabled:opacity-60"
                >
                  {isActing ? 'Reopening...' : 'Confirm Reopen'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}
