import { Navigate, Outlet } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'
import { can, type ActionType, type ResourceType } from './rbac'

interface ProtectedRouteProps {
  allowedRoles?: string[]
  requiredAction?: ActionType
  requiredResource?: ResourceType
}

export default function ProtectedRoute({
  allowedRoles,
  requiredAction,
  requiredResource,
}: ProtectedRouteProps) {
  const { isAuthenticated, user } = useAuth()
  if (!isAuthenticated) return <Navigate to="/login" replace />

  // Central can(user, action, resource) permission check
  if (requiredAction && requiredResource) {
    if (!can(user, requiredAction, requiredResource)) {
      // Forbidden direct URL access: redirect to permissible fallback
      if (can(user, 'view', 'drivers')) {
        return <Navigate to="/drivers" replace />
      }
      return <Navigate to="/login" replace />
    }
  }

  if (allowedRoles && (!user?.role || !allowedRoles.includes(user.role))) {
    if (can(user, 'view', 'drivers')) {
      return <Navigate to="/drivers" replace />
    }
    return <Navigate to="/login" replace />
  }

  return <Outlet />
}
