import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { AuthProvider } from './auth/AuthContext'
import ProtectedRoute from './auth/ProtectedRoute'
import AppLayout from './layouts/AppLayout'
import Login from './pages/Login'
import Dashboard from './pages/Dashboard'
import AnalyticsDashboardPage from './pages/AnalyticsDashboardPage'
import LiveListPage from './pages/LiveListPage'
import LiveMapPage from './pages/LiveMapPage'
import AttendancePage from './pages/AttendancePage'
import DriversRegistry from './pages/DriversRegistry'
import AdminsRegistry from './pages/AdminsRegistry'
import CategoriesManager from './pages/CategoriesManager'
import ChauffeurAttendanceLeafPage from './pages/placeholder/ChauffeurAttendanceLeafPage'
import WhoIsInPage from './pages/WhoIsInPage'
import ChauffeurLeavePage from './pages/placeholder/ChauffeurLeavePage'
import LeaveCalendarPage from './pages/LeaveCalendarPage'
import EmployeeLeavePage from './pages/EmployeeLeavePage'
import LeaveGranterPage from './pages/LeaveGranterPage'
import ChauffeurAdminToolsPage from './pages/placeholder/ChauffeurAdminToolsPage'
import HolidayListPage from './pages/HolidayListPage'
import AdminToolsLeavePage from './pages/AdminToolsLeavePage'
import PayrollInputsPage from './pages/placeholder/PayrollInputsPage'
import PayrollProcessPage from './pages/placeholder/PayrollProcessPage'
import PayrollVerifyPage from './pages/placeholder/PayrollVerifyPage'
import PayrollPublishedPage from './pages/placeholder/PayrollPublishedPage'
import { ErrorBoundary } from './components/common/ErrorBoundary'
import { ToastProvider } from './components/common/Toast'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      refetchOnWindowFocus: false,
      retry: 1,
    },
  },
})

export default function App() {
  return (
    <ErrorBoundary>
      <QueryClientProvider client={queryClient}>
        <AuthProvider>
          <ToastProvider>
            <BrowserRouter>
              <Routes>
                {/* Public */}
                <Route path="/login" element={<Login />} />

                {/* Protected */}
                <Route element={<ProtectedRoute />}>
                  <Route element={<AppLayout />}>
                    {/* Tier 1 Dashboard Route */}
                    <Route element={<ProtectedRoute requiredAction="view" requiredResource="operations" />}>
                      <Route path="/dashboard" element={<AnalyticsDashboardPage />} />

                      {/* Tier 1 Live Routes */}
                      <Route path="/live" element={<Navigate to="/live/list" replace />} />
                      <Route path="/live/list" element={<LiveListPage />} />
                      <Route path="/live/map" element={<LiveMapPage />} />
                    </Route>

                    {/* Duties (Shifts) Route */}
                    <Route element={<ProtectedRoute requiredAction="view" requiredResource="operations" />}>
                      <Route path="/duties" element={<Navigate to="/duties/shifts" replace />} />
                      <Route path="/duties/shifts" element={<Dashboard />} />
                    </Route>

                    {/* Masters Routes */}
                    <Route element={<ProtectedRoute requiredAction="view" requiredResource="drivers" />}>
                      <Route path="/drivers" element={<DriversRegistry />} />
                    </Route>
                    <Route element={<ProtectedRoute requiredAction="view" requiredResource="admins" />}>
                      <Route path="/admins" element={<AdminsRegistry />} />
                    </Route>

                    {/* Categories Route */}
                    <Route element={<ProtectedRoute requiredAction="view" requiredResource="masters" />}>
                      <Route path="/categories" element={<CategoriesManager />} />
                      <Route path="/categories/:type" element={<CategoriesManager />} />
                    </Route>

                    {/* Chauffeur Management Routes */}
                    <Route element={<ProtectedRoute requiredAction="view" requiredResource="attendance" />}>
                      <Route path="/chauffeur" element={<Navigate to="/attendance" replace />} />
                      <Route path="/attendance" element={<AttendancePage />} />
                      <Route path="/chauffeur/attendance/who-is-in" element={<WhoIsInPage />} />
                      <Route path="/chauffeur/attendance/*" element={<ChauffeurAttendanceLeafPage />} />
                      <Route path="/chauffeur/leave" element={<Navigate to="/chauffeur/leave/calendar" replace />} />
                      <Route path="/chauffeur/leave/calendar" element={<LeaveCalendarPage />} />
                      <Route path="/chauffeur/leave/employee" element={<EmployeeLeavePage />} />
                      <Route path="/chauffeur/leave/granter" element={<LeaveGranterPage />} />
                      <Route path="/chauffeur/leave/*" element={<ChauffeurLeavePage />} />
                      <Route path="/chauffeur/admin-tools" element={<Navigate to="/chauffeur/admin-tools/holidays" replace />} />
                      <Route path="/chauffeur/admin-tools/holidays" element={<HolidayListPage />} />
                      <Route path="/chauffeur/admin-tools/leave" element={<AdminToolsLeavePage />} />
                      <Route path="/chauffeur/admin-tools/*" element={<ChauffeurAdminToolsPage />} />
                    </Route>

                    {/* Payroll Routes */}
                    <Route element={<ProtectedRoute requiredAction="view" requiredResource="payroll" />}>
                      <Route path="/payroll" element={<Navigate to="/payroll/inputs/salary" replace />} />
                      <Route path="/payroll/inputs" element={<PayrollInputsPage />} />
                      <Route path="/payroll/inputs/*" element={<PayrollInputsPage />} />
                      <Route path="/payroll/process" element={<PayrollProcessPage />} />
                      <Route path="/payroll/process/*" element={<PayrollProcessPage />} />
                      <Route path="/payroll/verify" element={<PayrollVerifyPage />} />
                      <Route path="/payroll/verify/*" element={<PayrollVerifyPage />} />
                      <Route path="/payroll/published-info" element={<PayrollPublishedPage />} />
                      <Route path="/payroll/published-info/*" element={<PayrollPublishedPage />} />
                    </Route>
                  </Route>
                </Route>

                {/* Fallback */}
                <Route path="*" element={<Navigate to="/duties/shifts" replace />} />
              </Routes>
            </BrowserRouter>
          </ToastProvider>
        </AuthProvider>
      </QueryClientProvider>
    </ErrorBoundary>
  )
}
