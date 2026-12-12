import { useState } from 'react'
import { useNavigate, useLocation } from 'react-router-dom'
import { PageHelpBanner, ShowHelpButton } from '../common/PageHelpBanner'

export interface EmptyPagePlaceholderProps {
  title?: string
  category?: string
  description?: string
  icon?: string
  statusText?: string
}

// Map known path slugs to human-readable titles
const PATH_TITLE_MAP: Record<string, { category: string; title: string }> = {
  // Chauffeur Leave
  '/chauffeur/leave/calendar': { category: 'Chauffeur Management / Leave', title: 'Leave Calendar' },
  '/chauffeur/leave/employee': { category: 'Chauffeur Management / Leave', title: 'Employee Leave' },
  '/chauffeur/leave/granter': { category: 'Chauffeur Management / Leave', title: 'Leave Granter' },
  // Chauffeur Attendance
  '/chauffeur/attendance/who-is-in': { category: 'Chauffeur Management / Attendance', title: 'Who Is In' },
  '/chauffeur/attendance/overtime': { category: 'Chauffeur Management / Attendance', title: 'Overtime' },
  // Chauffeur Admin Tools
  '/chauffeur/admin-tools/holidays': { category: 'Chauffeur Management / Admin Tools', title: 'Holiday List' },
  // Payroll Inputs
  '/payroll/inputs/salary': { category: 'Payroll / Payroll Inputs', title: 'Salary' },
  '/payroll/inputs/loan': { category: 'Payroll / Payroll Inputs', title: 'Loan' },
  '/payroll/inputs/income-tax': { category: 'Payroll / Payroll Inputs', title: 'Income Tax' },
  '/payroll/inputs/reimbursement': { category: 'Payroll / Payroll Inputs', title: 'Reimbursement' },
  '/payroll/inputs/leave-tracker': { category: 'Payroll / Payroll Inputs', title: 'Leave Tracker' },
  '/payroll/inputs/stop-salary': { category: 'Payroll / Payroll Inputs', title: 'Stop Salary' },
  '/payroll/inputs/arrears': { category: 'Payroll / Payroll Inputs', title: 'Arrears' },
  '/payroll/inputs/final-settlement': { category: 'Payroll / Payroll Inputs', title: 'Final Settlement' },
  '/payroll/inputs/ot-register': { category: 'Payroll / Payroll Inputs', title: 'OT Register' },
  // Payroll Process
  '/payroll/process/run': { category: 'Payroll / Process', title: 'Payroll Process (single-click run)' },
  // Payroll Verify
  '/payroll/verify/quick-salary': { category: 'Payroll / Verify', title: 'Quick Salary Statement' },
  '/payroll/verify/payroll-statement': { category: 'Payroll / Verify', title: 'Payroll Statement' },
  // Payroll Published Info
  '/payroll/published-info/payslip': { category: 'Payroll / Published Info', title: 'Payslip' },
  '/payroll/published-info/payment-status': { category: 'Payroll / Published Info', title: 'Payment Status' },
  '/payroll/published-info/ctc-payslip': { category: 'Payroll / Published Info', title: 'CTC Payslip' },
  '/payroll/published-info/ot-payslip': { category: 'Payroll / Published Info', title: 'OT Payslip' },
  '/payroll/published-info/ytd-summary': { category: 'Payroll / Published Info', title: 'YTD Summary' },
  '/payroll/published-info/loan-statement': { category: 'Payroll / Published Info', title: 'Loan Statement' },
  '/payroll/published-info/it-statement': { category: 'Payroll / Published Info', title: 'IT Statement' },
}

const CHAUFFEUR_HELP_DESCRIPTIONS: Record<string, string> = {
  '/chauffeur/attendance/overtime':
    'The Overtime page displays all extra hours and overtime shifts clocked by chauffeurs beyond their scheduled duty hours. Operations and HR teams can verify, approve, and compute overtime allowances prior to monthly payroll processing.',
}

export function EmptyPagePlaceholder({
  title: defaultTitle,
  category: defaultCategory,
  description = 'This module is scheduled for implementation. Navigation and routing have been established.',
  icon = 'construction',
  statusText = 'Under Development',
}: EmptyPagePlaceholderProps) {
  const navigate = useNavigate()
  const location = useLocation()
  const [showHelp, setShowHelp] = useState(false)

  // Match path mapping if available
  const mapped = PATH_TITLE_MAP[location.pathname]
  const finalTitle = mapped?.title || defaultTitle || 'Module'
  const finalCategory = mapped?.category || defaultCategory || 'Navigation'

  const helpText =
    CHAUFFEUR_HELP_DESCRIPTIONS[location.pathname] ||
    (finalCategory.startsWith('Chauffeur Management')
      ? `On the ${finalTitle} page, view and manage operations and records under ${finalCategory}.`
      : null)

  return (
    <div className="flex-1 flex flex-col min-h-[calc(100vh-4rem)] bg-slate-50">
      {/* ── Sub-header / Breadcrumbs ── */}
      <div className="bg-white border-b border-slate-200 px-4 sm:px-6 py-3 flex items-center justify-between">
        <div className="flex items-center gap-2 text-xs">
          <span className="font-medium text-slate-500">{finalCategory}</span>
          <span className="text-slate-300">/</span>
          <span className="font-bold text-slate-900">{finalTitle}</span>
        </div>
        <div className="flex items-center gap-2">
          <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-rose-50 text-rose-700 border border-rose-200/60">
            <span className="w-1.5 h-1.5 rounded-full bg-rose-500 animate-pulse" />
            <span>{statusText}</span>
          </span>
          {helpText && (
            <ShowHelpButton isOpen={showHelp} onToggle={() => setShowHelp((prev) => !prev)} />
          )}
        </div>
      </div>

      {/* ── Help / Description Banner (Toggled via 'Show Help') ── */}
      {helpText && (
        <PageHelpBanner isOpen={showHelp} onClose={() => setShowHelp(false)}>
          <span dangerouslySetInnerHTML={{ __html: helpText.replace(finalTitle, `<strong>${finalTitle}</strong>`) }} />
        </PageHelpBanner>
      )}

      {/* ── Main Content Area ── */}
      <div className="flex-1 flex items-center justify-center p-6">
        <div className="max-w-md w-full bg-white rounded-2xl border border-slate-200/90 shadow-xs p-8 text-center flex flex-col items-center gap-4">
          <div className="w-12 h-12 rounded-xl bg-slate-100 flex items-center justify-center text-slate-600 shadow-inner">
            <span className="material-symbols-outlined text-[28px]">{icon}</span>
          </div>

          <div className="flex flex-col gap-1.5">
            <h2 className="text-sm font-bold text-slate-900">{finalTitle}</h2>
            <p className="text-xs text-slate-500 leading-relaxed">{description}</p>
          </div>

          <div className="pt-2 flex items-center gap-3">
            <button
              type="button"
              onClick={() => navigate('/duties/shifts')}
              className="px-3.5 py-1.5 text-xs font-semibold rounded-lg bg-slate-900 text-white hover:bg-slate-800 transition-colors shadow-xs cursor-pointer flex items-center gap-1.5"
            >
              <span>Go to Shifts</span>
            </button>
            <button
              type="button"
              onClick={() => navigate('/attendance')}
              className="px-3.5 py-1.5 text-xs font-semibold rounded-lg border border-slate-200 text-slate-700 hover:bg-slate-50 transition-colors cursor-pointer flex items-center gap-1.5"
            >
              <span>Go to Attendance</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
