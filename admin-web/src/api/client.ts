import axios from 'axios'

function getApiBaseUrl(): string {
  const envUrl = import.meta.env.VITE_API_URL
  if (envUrl && envUrl.trim()) {
    return envUrl.trim()
  }
  if (import.meta.env.DEV) {
    return 'http://localhost:8000'
  }
  throw new Error(
    'CRITICAL CONFIG ERROR: VITE_API_URL environment variable is missing in production build. ' +
    'Please set VITE_API_URL (e.g. https://api.autoriders.in) before building.'
  )
}

const API_BASE = getApiBaseUrl()

export const apiClient = axios.create({
  baseURL: API_BASE,
  headers: { 'Content-Type': 'application/json' },
  withCredentials: true,
})

apiClient.interceptors.request.use((config) => {
  const token = sessionStorage.getItem('admin_token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

let refreshPromise: Promise<string | null> | null = null

apiClient.interceptors.response.use(
  (res) => res,
  async (err) => {
    const originalRequest = err.config
    const status = err.response?.status
    const url = originalRequest?.url || ''

    if (
      status === 401 &&
      originalRequest &&
      !originalRequest._retry &&
      !url.includes('/v1/admin/auth/login') &&
      !url.includes('/v1/admin/auth/refresh')
    ) {
      const refreshToken = sessionStorage.getItem('admin_refresh_token')
      if (refreshToken) {
        originalRequest._retry = true
        try {
          if (!refreshPromise) {
            refreshPromise = axios
              .post(`${API_BASE}/v1/admin/auth/refresh`, { refresh: refreshToken })
              .then((r) => {
                const newAccess = r.data?.access
                const newRefresh = r.data?.refresh
                if (newAccess) sessionStorage.setItem('admin_token', newAccess)
                if (newRefresh) sessionStorage.setItem('admin_refresh_token', newRefresh)
                return newAccess || null
              })
              .finally(() => {
                refreshPromise = null
              })
          }
          const newAccess = await refreshPromise
          if (newAccess) {
            originalRequest.headers.Authorization = `Bearer ${newAccess}`
            return apiClient(originalRequest)
          }
        } catch {
          // Fall through to logout
        }
      }

      sessionStorage.removeItem('admin_token')
      sessionStorage.removeItem('admin_refresh_token')
      sessionStorage.removeItem('admin_user')
      localStorage.removeItem('admin_token')
      localStorage.removeItem('admin_refresh_token')
      localStorage.removeItem('admin_user')
      window.dispatchEvent(new CustomEvent('auth:unauthorized'))
    }
    return Promise.reject(err)
  }
)
