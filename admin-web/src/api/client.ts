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

// Attach JWT token automatically
apiClient.interceptors.request.use((config) => {
  const token = localStorage.getItem('admin_token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

// Auto-logout on 401 via event dispatch (AuthContext handles navigation)
apiClient.interceptors.response.use(
  (res) => res,
  (err) => {
    if (err.response?.status === 401) {
      localStorage.removeItem('admin_token')
      localStorage.removeItem('admin_user')
      window.dispatchEvent(new CustomEvent('auth:unauthorized'))
    }
    return Promise.reject(err)
  }
)
