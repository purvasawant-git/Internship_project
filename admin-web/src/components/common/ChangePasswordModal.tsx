import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { apiClient } from '../../api/client'
import { useAuth } from '../../auth/AuthContext'
import { useToast } from './Toast'
import { saveAutofillCred } from '../../utils/autofillCreds'

interface ChangePasswordModalProps {
  onClose?: () => void
}

export function ChangePasswordModal({ onClose }: ChangePasswordModalProps = {}) {
  const { user, refreshUser, logout } = useAuth()
  const { showToast } = useToast()
  const navigate = useNavigate()

  const isForced = Boolean(user?.must_change_password)

  const [oldPassword, setOldPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [showOld, setShowOld] = useState(false)
  const [showNew, setShowNew] = useState(false)
  const [showConfirm, setShowConfirm] = useState(false)

  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  // Live condition checks matching requirements list
  const hasMinLength = newPassword.length >= 8
  const isDifferent = Boolean(newPassword && oldPassword && newPassword !== oldPassword)
  const isMatching = Boolean(newPassword && confirmPassword && newPassword === confirmPassword)
  const canSubmit = hasMinLength && isDifferent && isMatching && Boolean(oldPassword)

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setError(null)

    if (!oldPassword) {
      setError('Current password is required.')
      return
    }

    if (!hasMinLength) {
      setError('New password must be at least 8 characters long.')
      return
    }

    if (newPassword === oldPassword) {
      setError(isForced ? 'New password must be different from the default password.' : 'New password must be different from current password.')
      return
    }

    if (newPassword !== confirmPassword) {
      setError('Passwords do not match.')
      return
    }

    setLoading(true)
    try {
      await apiClient.post('/v1/admin/auth/change-password', {
        old_password: oldPassword,
        new_password: newPassword,
      })

      // Update stored session user object & grant 31-day autofill permit for the new password
      if (user) {
        const updatedUser = { ...user, must_change_password: false }
        sessionStorage.setItem('admin_user', JSON.stringify(updatedUser))
        saveAutofillCred(user.email || user.username, newPassword)
      }
      await refreshUser()

      showToast(isForced ? 'Password updated successfully! Welcome to the portal.' : 'Password updated successfully!', 'success')
      if (onClose) {
        onClose()
      }
    } catch (err: unknown) {
      const apiErr = err as { response?: { data?: { detail?: string } } }
      const msg = apiErr.response?.data?.detail || 'Failed to update password. Please check your current password.'
      setError(typeof msg === 'string' ? msg : JSON.stringify(msg))
    } finally {
      setLoading(false)
    }
  }

  const handleBackToLogin = () => {
    logout()
    navigate('/login', { replace: true })
  }

  return (
    <div className="fixed inset-0 z-[9999] flex items-center justify-center bg-slate-900/50 backdrop-blur-xs p-4 animate-in fade-in duration-150">
      <div className="bg-white w-full max-w-[580px] rounded-2xl border border-slate-200 shadow-2xl overflow-hidden flex flex-col animate-in zoom-in-95 duration-150">
        {/* Uniform Header matching portal cards */}
        <div className="px-6 sm:px-7 py-4 border-b border-slate-100 flex items-center justify-between bg-slate-50/70 shrink-0 gap-3">
          <div>
            <h3 className="text-base font-bold text-slate-900 leading-tight">
              {isForced ? 'Set a new password' : 'Change Password'}
            </h3>
            <p className="text-xs text-slate-500 mt-0.5">
              {isForced
                ? 'Your account was reset or created with a default password. Set a personal one to continue to the portal.'
                : 'Update your account password to keep your account secure.'}
            </p>
          </div>
          {isForced ? (
            <button
              type="button"
              onClick={handleBackToLogin}
              className="shrink-0 flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold text-slate-600 hover:text-slate-900 hover:bg-slate-200/70 border border-slate-200 bg-white shadow-2xs transition-colors cursor-pointer"
              title="Log out and return to login page"
            >
              <span className="material-symbols-outlined text-[16px]">arrow_back</span>
              <span>Back to Login</span>
            </button>
          ) : (
            <button
              type="button"
              onClick={onClose}
              className="p-1 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition-colors"
              title="Close"
            >
              <span className="material-symbols-outlined text-[20px]">close</span>
            </button>
          )}
        </div>

        {/* Content Form Body */}
        <form onSubmit={handleSubmit} className="p-6 sm:p-7 space-y-4">
          {error && (
            <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-rose-700 text-xs flex items-center gap-2">
              <span className="material-symbols-outlined text-[18px] shrink-0">error</span>
              <span>{error}</span>
            </div>
          )}

          {/* Current password */}
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              {isForced ? 'Current password (default or temp)' : 'Current password'}
            </label>
            <div className="relative">
              <input
                type={showOld ? 'text' : 'password'}
                autoComplete="current-password"
                value={oldPassword}
                onChange={(e) => setOldPassword(e.target.value)}
                placeholder="Enter current password"
                className="w-full px-3 py-2 text-xs rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-slate-900/10 focus:border-slate-900 pr-9 transition-colors"
              />
              <button
                type="button"
                onClick={() => setShowOld(!showOld)}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 cursor-pointer"
              >
                <span className="material-symbols-outlined text-[18px]">
                  {showOld ? 'visibility_off' : 'visibility'}
                </span>
              </button>
            </div>
          </div>

          {/* New password */}
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              New password
            </label>
            <div className="relative">
              <input
                type={showNew ? 'text' : 'password'}
                autoComplete="new-password"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                placeholder="At least 8 characters"
                className="w-full px-3 py-2 text-xs rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-slate-900/10 focus:border-slate-900 pr-9 transition-colors"
              />
              <button
                type="button"
                onClick={() => setShowNew(!showNew)}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 cursor-pointer"
              >
                <span className="material-symbols-outlined text-[18px]">
                  {showNew ? 'visibility_off' : 'visibility'}
                </span>
              </button>
            </div>
          </div>

          {/* Confirm new password */}
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Confirm new password
            </label>
            <div className="relative">
              <input
                type={showConfirm ? 'text' : 'password'}
                autoComplete="new-password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                placeholder="Re-enter new password"
                className="w-full px-3 py-2 text-xs rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-slate-900/10 focus:border-slate-900 pr-9 transition-colors"
              />
              <button
                type="button"
                onClick={() => setShowConfirm(!showConfirm)}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 cursor-pointer"
              >
                <span className="material-symbols-outlined text-[18px]">
                  {showConfirm ? 'visibility_off' : 'visibility'}
                </span>
              </button>
            </div>
          </div>

          {/* Dynamic Requirements Checklist */}
          <div className="p-3 bg-slate-50 border border-slate-100 rounded-lg text-[11px] space-y-1 text-slate-600">
            <div className="font-semibold text-slate-700 mb-1">Password requirements:</div>
            <div className={`flex items-center gap-1.5 transition-colors ${hasMinLength ? 'text-emerald-700 font-medium' : 'text-slate-500'}`}>
              <span>—</span>
              <span>At least 8 characters</span>
            </div>
            <div className={`flex items-center gap-1.5 transition-colors ${isDifferent ? 'text-emerald-700 font-medium' : 'text-slate-500'}`}>
              <span>—</span>
              <span>{isForced ? 'Different from the default password' : 'Different from current password'}</span>
            </div>
            <div className={`flex items-center gap-1.5 transition-colors ${isMatching ? 'text-emerald-700 font-medium' : 'text-slate-500'}`}>
              <span>—</span>
              <span>Both entries match</span>
            </div>
          </div>

          {/* Submit & Back Buttons */}
          <div className="pt-2 flex flex-col gap-2">
            <button
              type="submit"
              disabled={loading || !canSubmit}
              className="w-full py-2.5 px-4 bg-slate-900 hover:bg-slate-800 disabled:opacity-50 disabled:cursor-not-allowed text-white text-xs font-semibold rounded-lg shadow-xs transition-colors cursor-pointer flex items-center justify-center gap-2"
            >
              {loading ? 'Updating password...' : 'Update password'}
            </button>
            {isForced ? (
              <button
                type="button"
                onClick={handleBackToLogin}
                className="w-full py-2 px-4 text-xs font-medium text-slate-500 hover:text-slate-800 hover:bg-slate-100 rounded-lg transition-colors cursor-pointer flex items-center justify-center gap-1.5"
              >
                <span className="material-symbols-outlined text-[15px]">arrow_back</span>
                <span>Cancel & Back to Login</span>
              </button>
            ) : (
              <button
                type="button"
                onClick={onClose}
                className="w-full py-2 px-4 text-xs font-medium text-slate-500 hover:text-slate-800 hover:bg-slate-100 rounded-lg transition-colors cursor-pointer flex items-center justify-center"
              >
                Cancel
              </button>
            )}
          </div>
        </form>
      </div>
    </div>
  )
}
