import { useLocation } from 'react-router-dom'
import WhoIsInPage from '../WhoIsInPage'
import OvertimePage from '../OvertimePage'
import { EmptyPagePlaceholder } from '../../components/navigation/EmptyPagePlaceholder'

export default function ChauffeurAttendanceLeafPage() {
  const location = useLocation()

  if (location.pathname.includes('/who-is-in')) {
    return <WhoIsInPage />
  }

  if (location.pathname.includes('/overtime')) {
    return <OvertimePage />
  }

  return (
    <EmptyPagePlaceholder
      category="Chauffeur Management / Attendance"
      title="Attendance Details"
      icon="how_to_reg"
      description="Chauffeur real-time presence telemetry, punch anomalies, and overtime details will appear here."
    />
  )
}

