import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'
import { apiClient } from '../api/client'
import {
  clearAutofillCred,
  getAutofillCred,
  saveAutofillCred,
} from '../utils/autofillCreds'

export default function Login() {
  const { login } = useAuth()
  const navigate = useNavigate()

  const [credential, setCredential] = useState('')
  const [password, setPassword] = useState('')
  const [usedAutofill, setUsedAutofill] = useState(false)
  const [savedAutofill, setSavedAutofill] = useState(() => getAutofillCred())
  const [showPassword, setShowPassword] = useState(false)
  const [rememberMe, setRememberMe] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setError('')

    const cleanCredential = credential.trim()
    if (/^\+?\d+$/.test(cleanCredential.replace(/[-\s]/g, '')) && cleanCredential.length <= 13) {
      setError('Mobile number login is only for drivers. Administrators must log in with their email or username.')
      return
    }

    setLoading(true)

    try {
      try {
        const res = await apiClient.post('/v1/admin/auth/login', {
          email: cleanCredential,
          password: password.trim(),
        })

        const { access_token, refresh_token, user: userData } = res.data
        const { id, name, role, email, mobile, branch_id, branch_name, allowed_branch_ids, allowed_category_ids, permissions, must_change_password } = userData || {}
        const userObj = {
          id,
          username: name || credential,
          email: email || cleanCredential,
          mobile,
          role: role || 'super_admin',
          branch_id,
          branch_name,
          allowed_branch_ids,
          allowed_category_ids,
          permissions,
          must_change_password: !!must_change_password,
        }
        login(access_token, userObj, refresh_token)
        // Reset 31-day autofill permit only when logging in manually (not via autofill)
        if (!usedAutofill) {
          saveAutofillCred(cleanCredential, password.trim())
        }

        if (role === 'branch_admin') {
          navigate('/categories/rides', { replace: true })
        } else if (role === 'payroll_manager') {
          navigate('/payroll', { replace: true })
        } else if (role === 'operator') {
          navigate('/duties/shifts', { replace: true })
        } else {
          navigate('/dashboard', { replace: true })
        }
        return
      } catch (backendErr: any) {
        if (!backendErr.response) {
          setError('Cannot connect to backend server. Please verify your server/tunnel is online and check VITE_API_URL.')
          return
        }
        const msg = backendErr.response?.data?.detail || 'Invalid email or password. Please try again.'
        setError(typeof msg === 'string' ? msg : 'Invalid credentials. Please try again.')
      }
    } catch {
      setError('Invalid credentials. Please try again.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen bg-[#faf8ff] flex flex-col items-center justify-center px-4 py-10">
      {/* Card */}
      <div className="relative w-full max-w-[460px] mx-auto">
        <div className="bg-white rounded-xl shadow-xl p-8 sm:p-10 flex flex-col items-center">

          {/* Logo + heading */}
          <div className="w-full flex flex-col items-center mb-5 text-center">
            <div className="h-16 flex items-center justify-center mb-3">
              <img
                src="/autoriders_logo.png"
                alt="AutoRiders Logo"
                className="h-14 w-auto object-contain"
              />
            </div>
            <h1 className="text-[#131b2e] text-xl font-bold tracking-tight">
              Admin Portal
            </h1>
            <p className="text-[#74777e] text-sm mt-1">
              Sign in to manage fleet attendance
            </p>
          </div>

          {/* Error banner */}
          {error && (
            <div className="w-full mb-4 px-4 py-3 rounded-lg bg-[#ffdad6] text-[#93000a] text-sm font-medium flex items-center gap-2">
              <span className="material-symbols-outlined text-[18px]">error</span>
              {error}
            </div>
          )}

          {/* Form */}
          <form className="w-full flex flex-col gap-3.5" onSubmit={handleSubmit}>
            {/* Username / Email */}
            <div className="flex flex-col gap-1 text-left">
              <label
                htmlFor="adminCredential"
                className="text-xs font-semibold text-[#131b2e] flex items-center gap-1 uppercase tracking-wide"
              >
                Official Corporate Email
                <span className="text-[#bb0017] font-bold">*</span>
              </label>
              <div className="relative flex items-center">
                <span className="material-symbols-outlined absolute left-3.5 text-[#74777e] text-[20px] pointer-events-none">
                  mail
                </span>
                <input
                  id="adminCredential"
                  type="email"
                  required
                  value={credential}
                  onChange={(e) => {
                    setCredential(e.target.value)
                    setUsedAutofill(false)
                  }}
                  placeholder="e.g. admin@autorider.in or admin@rentcarindia.com"
                  className="w-full h-12 pl-11 pr-4 bg-white text-[#131b2e] text-sm rounded-lg shadow-sm border border-[#c4c6ce] placeholder:text-[#c4c6ce] outline-none focus:bg-[#f2f3ff] focus:border-[#476080] transition-all"
                />
              </div>
            </div>

            {/* Password */}
            <div className="flex flex-col gap-1 text-left">
              <label
                htmlFor="adminPassword"
                className="text-xs font-semibold text-[#131b2e] flex items-center gap-1 uppercase tracking-wide"
              >
                Password
                <span className="text-[#bb0017] font-bold">*</span>
              </label>
              <div className="relative flex items-center">
                <span className="material-symbols-outlined absolute left-3.5 text-[#74777e] text-[20px] pointer-events-none">
                  lock
                </span>
                <input
                  id="adminPassword"
                  type={showPassword ? 'text' : 'password'}
                  required
                  value={password}
                  onChange={(e) => {
                    setPassword(e.target.value)
                    setUsedAutofill(false)
                  }}
                  placeholder="Enter admin password"
                  className="w-full h-12 pl-11 pr-11 bg-white text-[#131b2e] text-sm rounded-lg shadow-sm border border-[#c4c6ce] placeholder:text-[#c4c6ce] outline-none focus:bg-[#f2f3ff] focus:border-[#476080] transition-all"
                />
                <button
                  type="button"
                  aria-label="Toggle password visibility"
                  onClick={() => setShowPassword((v) => !v)}
                  className="absolute right-3 text-[#74777e] hover:text-[#131b2e] flex items-center justify-center p-1 focus:outline-none"
                >
                  <span className="material-symbols-outlined text-[20px]">
                    {showPassword ? 'visibility_off' : 'visibility'}
                  </span>
                </button>
              </div>
            </div>

            {/* Remember me + forgot */}
            <div className="flex items-center justify-between pt-1">
              <label className="flex items-center gap-2 cursor-pointer select-none group">
                <input
                  type="checkbox"
                  className="sr-only peer"
                  id="rememberMe"
                  checked={rememberMe}
                  onChange={(e) => setRememberMe(e.target.checked)}
                />
                <div className="w-4 h-4 rounded bg-[#e2e7ff] peer-checked:bg-[#bb0017] flex items-center justify-center transition-all shadow-sm">
                  <span className="material-symbols-outlined text-white text-[14px] opacity-0 peer-checked:opacity-100 font-bold leading-none select-none">
                    check
                  </span>
                </div>
                <span className="text-xs text-[#43474d] group-hover:text-[#131b2e] transition-colors">
                  Remember me
                </span>
              </label>
              <a
                href="#forgot-password"
                className="text-xs text-[#bb0017] hover:text-[#930010] transition-colors underline-offset-2 hover:underline"
              >
                Forgot Password?
              </a>
            </div>

            {/* Submit */}
            <button
              type="submit"
              disabled={loading}
              className="w-full h-12 mt-2 bg-[#bb0017] hover:bg-[#930010] disabled:opacity-60 text-white text-sm font-semibold rounded-lg shadow-md hover:shadow-lg flex items-center justify-center gap-2 transition-all active:scale-[0.98]"
            >
              {loading ? (
                <>
                  <span className="material-symbols-outlined text-[20px] animate-spin">
                    progress_activity
                  </span>
                  <span>Authenticating...</span>
                </>
              ) : (
                <>
                  <span>Sign In</span>
                  <span className="material-symbols-outlined text-[18px]">arrow_forward</span>
                </>
              )}
            </button>

            {/* Autofill Previous Password (31-day permit, resets on manual login or password change) */}
            {savedAutofill && (
              <div className="w-full mt-2 p-3 rounded-lg bg-slate-50 border border-slate-200 text-left text-xs text-slate-600 flex flex-col gap-1.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-slate-700 flex items-center gap-1">
                    <span className="material-symbols-outlined text-[16px] text-slate-500">key</span>
                    Saved Password ({savedAutofill.daysRemaining}d left)
                  </span>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => {
                        setCredential(savedAutofill.email)
                        setPassword(savedAutofill.password)
                        setUsedAutofill(true)
                      }}
                      className="text-[11px] text-[#bb0017] hover:underline font-semibold cursor-pointer"
                    >
                      Auto-fill
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        clearAutofillCred()
                        setSavedAutofill(null)
                      }}
                      className="text-[11px] text-slate-400 hover:text-slate-600 cursor-pointer"
                    >
                      Clear
                    </button>
                  </div>
                </div>
                <div className="text-[11px] font-mono bg-white px-2 py-1.5 rounded border border-slate-200 truncate">
                  Email: <strong className="text-slate-800">{savedAutofill.email}</strong>
                </div>
              </div>
            )}

            {/* Quick Demo Hint - Dev Mode Only when no saved autofill */}
            {import.meta.env.DEV && !savedAutofill && (
              <div className="w-full mt-2 p-3 rounded-lg bg-slate-50 border border-slate-200 text-left text-xs text-slate-600 flex flex-col gap-1.5">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-slate-700 flex items-center gap-1">
                    <span className="material-symbols-outlined text-[16px] text-slate-500">key</span>
                    Demo / Test Credentials
                  </span>
                  <button
                    type="button"
                    onClick={() => {
                      setCredential('admin@autoriders.in')
                      setPassword('Admin@2026')
                      setUsedAutofill(false)
                    }}
                    className="text-[11px] text-[#bb0017] hover:underline font-medium cursor-pointer"
                  >
                    Auto-fill
                  </button>
                </div>
                <div className="text-[11px] font-mono bg-white p-2 rounded border border-slate-200 flex flex-col gap-0.5">
                  <div>Email: <strong className="text-slate-800">admin@autoriders.in</strong></div>
                  <div>Password: <strong className="text-slate-800">Admin@2026</strong></div>
                </div>
              </div>
            )}
          </form>
        </div>
      </div>

      {/* Footer */}
      <footer className="mt-8 text-center">
        <p className="text-xs text-[#74777e]">
          © {new Date().getFullYear()} AutoRiders Chauffeur &amp; Fleet Logistics. All rights reserved.
        </p>
      </footer>
    </div>
  )
}
