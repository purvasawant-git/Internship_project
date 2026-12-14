import { createContext, useContext, useState, useEffect, useCallback, type ReactNode } from 'react'
import type { AuthUser } from './rbac'
import { apiClient } from '../api/client'

export type { AuthUser }

function isTokenExpired(tokenStr: string): boolean {
  try {
    const parts = tokenStr.split('.')
    if (parts.length !== 3) return true
    const payload = JSON.parse(atob(parts[1]))
    if (!payload.exp) return false
    return Date.now() >= payload.exp * 1000
  } catch {
    return true
  }
}

interface AuthContextType {
  user: AuthUser | null
  token: string | null
  login: (token: string, user: AuthUser, refreshToken?: string) => void
  logout: () => void
  refreshUser: () => Promise<void>
  isAuthenticated: boolean
}

const AuthContext = createContext<AuthContextType | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(() => {
    const saved = localStorage.getItem('admin_token')
    if (saved && isTokenExpired(saved)) {
      localStorage.removeItem('admin_token')
      localStorage.removeItem('admin_user')
      return null
    }
    return saved
  })

  const [user, setUser] = useState<AuthUser | null>(() => {
    const savedToken = localStorage.getItem('admin_token')
    if (savedToken && isTokenExpired(savedToken)) {
      return null
    }
    const saved = localStorage.getItem('admin_user')
    return saved ? JSON.parse(saved) : null
  })

  const login = (newToken: string, newUser: AuthUser, refreshToken?: string) => {
    localStorage.setItem('admin_token', newToken)
    if (refreshToken) {
      localStorage.setItem('admin_refresh_token', refreshToken)
    }
    localStorage.setItem('admin_user', JSON.stringify(newUser))
    setToken(newToken)
    setUser(newUser)
  }

  const logout = useCallback(() => {
    const refreshToken = localStorage.getItem('admin_refresh_token')
    const currentAccess = localStorage.getItem('admin_token')
    if (refreshToken && currentAccess && !isTokenExpired(currentAccess)) {
      apiClient.post('/v1/admin/auth/logout', { refresh_token: refreshToken }).catch(() => {})
    }
    localStorage.removeItem('admin_token')
    localStorage.removeItem('admin_refresh_token')
    localStorage.removeItem('admin_user')
    setToken(null)
    setUser(null)
  }, [])

  const refreshUser = useCallback(async () => {
    const currentToken = localStorage.getItem('admin_token')
    if (!currentToken || isTokenExpired(currentToken)) {
      return
    }
    try {
      const res = await apiClient.get<AuthUser>('/v1/admin/auth/me')
      if (res.data) {
        const updated: AuthUser = {
          ...res.data,
          username: res.data.name || res.data.username || 'Admin User',
        }
        localStorage.setItem('admin_user', JSON.stringify(updated))
        setUser(updated)
      }
    } catch {
      // Interceptors handle 401 + refresh
    }
  }, [])

  useEffect(() => {
    const handleUnauthorized = () => {
      logout()
    }
    window.addEventListener('auth:unauthorized', handleUnauthorized)
    return () => window.removeEventListener('auth:unauthorized', handleUnauthorized)
  }, [logout])

  useEffect(() => {
    if (token && !isTokenExpired(token)) {
      refreshUser()
    }
    const handleFocus = () => {
      const savedToken = localStorage.getItem('admin_token')
      if (savedToken && !isTokenExpired(savedToken)) {
        refreshUser()
      }
    }
    window.addEventListener('focus', handleFocus)
    return () => window.removeEventListener('focus', handleFocus)
  }, [token, refreshUser])

  return (
    <AuthContext.Provider value={{ user, token, login, logout, refreshUser, isAuthenticated: !!token }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}
