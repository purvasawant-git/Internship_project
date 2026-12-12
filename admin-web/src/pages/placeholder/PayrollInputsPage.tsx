import { useLocation } from 'react-router-dom'
import PayrollInputsSalaryPage from '../payroll/PayrollInputsSalaryPage'
import PayrollInputsLoanPage from '../payroll/PayrollInputsLoanPage'
import PayrollInputsIncomeTaxPage from '../payroll/PayrollInputsIncomeTaxPage'
import PayrollInputsLeaveTrackerPage from '../payroll/PayrollInputsLeaveTrackerPage'
import PayrollInputsStopSalaryPage from '../payroll/PayrollInputsStopSalaryPage'
import PayrollInputsArrearsPage from '../payroll/PayrollInputsArrearsPage'
import PayrollInputsSettlementPage from '../payroll/PayrollInputsSettlementPage'
import PayrollInputsReimbursementPage from '../payroll/PayrollInputsReimbursementPage'
import PayrollInputsOvertimeRatePage from '../payroll/PayrollInputsOvertimeRatePage'

export default function PayrollInputsPage() {
  const location = useLocation()
  const path = location.pathname

  if (path.includes('/loan')) {
    return <PayrollInputsLoanPage />
  }
  if (path.includes('/income-tax')) {
    return <PayrollInputsIncomeTaxPage />
  }
  if (path.includes('/reimbursement')) {
    return <PayrollInputsReimbursementPage />
  }
  if (path.includes('/leave-tracker')) {
    return <PayrollInputsLeaveTrackerPage />
  }
  if (path.includes('/stop-salary')) {
    return <PayrollInputsStopSalaryPage />
  }
  if (path.includes('/arrears')) {
    return <PayrollInputsArrearsPage />
  }
  if (path.includes('/final-settlement')) {
    return <PayrollInputsSettlementPage />
  }
  if (path.includes('/overtime-rate') || path.includes('/ot-register')) {
    return <PayrollInputsOvertimeRatePage />
  }

  return <PayrollInputsSalaryPage />
}
