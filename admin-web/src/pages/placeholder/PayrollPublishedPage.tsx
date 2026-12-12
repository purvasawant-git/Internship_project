import { useLocation } from 'react-router-dom'
import PayrollPublishedPayslipPage from '../payroll/PayrollPublishedPayslipPage'
import PayrollPublishedCTCPayslipPage from '../payroll/PayrollPublishedCTCPayslipPage'
import PayrollPublishedOTPayslipPage from '../payroll/PayrollPublishedOTPayslipPage'
import PayrollPublishedLoanStatementPage from '../payroll/PayrollPublishedLoanStatementPage'
import PayrollPublishedITStatementPage from '../payroll/PayrollPublishedITStatementPage'
import PayrollEmptyPage from '../payroll/PayrollEmptyPage'

export default function PayrollPublishedPage() {
  const location = useLocation()
  const path = location.pathname

  if (path.includes('/ctc-payslip')) {
    return <PayrollPublishedCTCPayslipPage />
  }
  if (path.includes('/ot-payslip')) {
    return <PayrollPublishedOTPayslipPage />
  }
  if (path.includes('/loan-statement')) {
    return <PayrollPublishedLoanStatementPage />
  }
  if (path.includes('/it-statement')) {
    return <PayrollPublishedITStatementPage />
  }
  if (path.includes('/payment-status') || path.includes('/ytd-summary')) {
    return (
      <PayrollEmptyPage
        title="Payment Status / Summary"
        subCategory="Published Info"
        description="Bank disbursement transaction reconciliation and YTD summary figures will be populated here."
      />
    )
  }

  return <PayrollPublishedPayslipPage />
}
