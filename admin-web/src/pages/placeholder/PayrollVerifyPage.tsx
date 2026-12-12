import { useLocation } from 'react-router-dom'
import PayrollQuickSalaryPage from '../payroll/PayrollQuickSalaryPage'
import PayrollEmptyPage from '../payroll/PayrollEmptyPage'

export default function PayrollVerifyPage() {
  const location = useLocation()
  const path = location.pathname

  if (path.includes('/payroll-statement')) {
    return (
      <PayrollEmptyPage
        title="Payroll Statement"
        subCategory="Verify"
        description="Detailed comparative multi-cycle payroll statements will appear here after release."
      />
    )
  }

  return <PayrollQuickSalaryPage />
}
