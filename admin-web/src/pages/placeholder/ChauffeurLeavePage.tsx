import { useLocation } from 'react-router-dom'
import LeaveCalendarPage from '../LeaveCalendarPage'
import EmployeeLeavePage from '../EmployeeLeavePage'
import LeaveGranterPage from '../LeaveGranterPage'

export default function ChauffeurLeavePage() {
  const location = useLocation()

  if (location.pathname.includes('/employee')) {
    return <EmployeeLeavePage />
  }

  if (location.pathname.includes('/granter')) {
    return <LeaveGranterPage />
  }

  return <LeaveCalendarPage />
}

