import React, { useState } from 'react'
import { apiClient } from '../../api/client'
import { useAuth } from '../../auth/AuthContext'
import { useToast } from '../common/Toast'

interface TransferOwnershipModalProps {
  onClose: () => void
  onSuccess: () => void
}

export default function TransferOwnershipModal({ onClose, onSuccess }: TransferOwnershipModalProps) {
  const { user, refreshUser } = useAuth()
  const { showToast } = useToast()
  const [newEmail, setNewEmail] = useState('')
  const [newName, setNewName] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const [step, setStep] = useState<'form' | 'confirm'>('form')

  const handleProceed = (e: React.FormEvent) => {
    e.preventDefault()
    setErrorMessage(null)
    const clean = newEmail.trim().toLowerCase()
    if (!clean) {
      setErrorMessage('Please enter a valid email address.')
      return
    }
    if (!clean.includes('@') || clean.replace(/[+-]/g, '').split('@')[0].match(/^\d+$/)) {
      setErrorMessage('Mobile numbers are not permitted. Must be an official corporate email ID.')
      return
    }
    if (user?.email && clean === user.email.toLowerCase()) {
      setErrorMessage('Target email cannot be the same as the current Super Admin email.')
      return
    }
    if (newPassword && newPassword.length < 8) {
      setErrorMessage('Password must be at least 8 characters long.')
      return
    }
    setStep('confirm')
  }

  const handleExecuteTransfer = async () => {
    setIsSubmitting(true)
    setErrorMessage(null)

    try {
      const payload: Record<string, string> = {
        email: newEmail.trim().toLowerCase(),
      }
      if (newName.trim()) {
        payload.name = newName.trim()
      }
      if (newPassword.trim()) {
        payload.password = newPassword.trim()
      }

      await apiClient.post('/v1/admin/admins/transfer-ownership', payload)

      showToast(`Super Admin ownership transferred! Email ID changed to "${newEmail.trim().toLowerCase()}".`, 'success')
      await refreshUser()
      onSuccess()
      onClose()
    } catch (err: unknown) {
      const error = err as { response?: { data?: { detail?: string } } }
      const detailMsg = error.response?.data?.detail
      setErrorMessage(typeof detailMsg === 'string' ? detailMsg : 'Failed to transfer ownership.')
      setStep('form')
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 backdrop-blur-xs p-3 sm:p-4 animate-in fade-in duration-150">
      <div className="bg-white w-full max-w-md rounded-2xl border border-slate-200 shadow-2xl overflow-hidden flex flex-col">
        {/* Header */}
        <div className="px-5 py-4 border-b border-slate-100 flex items-center justify-between bg-purple-50/60">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-purple-100 text-purple-700 flex items-center justify-center">
              <span className="material-symbols-outlined text-[18px]">vpn_key</span>
            </div>
            <div>
              <h3 className="text-sm font-bold text-slate-900 leading-tight">Transfer Super Admin Ownership</h3>
              <p className="text-[11px] text-slate-500">Update Super Admin email ID & account owner</p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1 text-slate-400 hover:text-slate-600 rounded-md hover:bg-slate-100 cursor-pointer"
          >
            <span className="material-symbols-outlined text-[18px]">close</span>
          </button>
        </div>

        {/* Form Body */}
        {step === 'form' ? (
          <form onSubmit={handleProceed} className="p-5 flex flex-col gap-4 text-xs">
            {errorMessage && (
              <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-rose-700 flex items-center gap-2">
                <span className="material-symbols-outlined text-[16px] shrink-0">error</span>
                <span>{errorMessage}</span>
              </div>
            )}

            <div className="p-3 bg-slate-50 rounded-lg border border-slate-200 text-slate-600 space-y-1">
              <div className="text-[11px] text-slate-500">Current Super Admin Email:</div>
              <div className="font-semibold text-slate-800">{user?.email || 'admin@autoriders.in'}</div>
            </div>

            <div>
              <label className="block font-semibold text-slate-700 mb-1">
                New Super Admin Email ID <span className="text-rose-500">*</span>
              </label>
              <input
                type="email"
                required
                value={newEmail}
                onChange={(e) => setNewEmail(e.target.value)}
                placeholder="newowner@autoriders.in"
                className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-purple-500/20 focus:border-purple-500 text-xs"
              />
              <p className="text-[10px] text-slate-400 mt-1">
                Must end with @autoriders.in, @autorider.in, or @rentcarindia.com.
              </p>
            </div>

            <div>
              <label className="block font-semibold text-slate-700 mb-1">
                New Full Name (Optional)
              </label>
              <input
                type="text"
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                placeholder="e.g. John Doe"
                className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-purple-500/20 focus:border-purple-500 text-xs"
              />
            </div>

            <div>
              <label className="block font-semibold text-slate-700 mb-1">
                New Password (Optional, min 8 characters)
              </label>
              <input
                type="password"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                placeholder="Leave blank to retain or reset on login"
                className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-purple-500/20 focus:border-purple-500 text-xs"
              />
            </div>

            <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-100">
              <button
                type="button"
                onClick={onClose}
                className="px-3.5 py-2 font-semibold text-slate-600 hover:bg-slate-100 rounded-lg border border-slate-200 cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="px-4 py-2 font-semibold text-white bg-purple-600 hover:bg-purple-700 rounded-lg shadow-xs flex items-center gap-1.5 cursor-pointer"
              >
                <span>Continue</span>
                <span className="material-symbols-outlined text-[16px]">arrow_forward</span>
              </button>
            </div>
          </form>
        ) : (
          /* Confirmation Step */
          <div className="p-5 flex flex-col gap-4 text-xs">
            <div className="p-3.5 bg-amber-50 rounded-xl border border-amber-200 text-amber-900 flex flex-col gap-2">
              <div className="flex items-center gap-2 font-bold text-amber-800">
                <span className="material-symbols-outlined text-[18px]">warning</span>
                <span>Confirm Email ID & Ownership Change</span>
              </div>
              <p className="text-[11px] leading-relaxed">
                You are transferring Super Admin ownership to{' '}
                <strong className="text-slate-900">{newEmail.trim().toLowerCase()}</strong>.
              </p>
              <p className="text-[11px] leading-relaxed">
                The Super Admin email ID will be permanently updated to this new address. Exactly one Super Admin can exist in the system.
              </p>
            </div>

            {errorMessage && (
              <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-rose-700 flex items-center gap-2">
                <span className="material-symbols-outlined text-[16px] shrink-0">error</span>
                <span>{errorMessage}</span>
              </div>
            )}

            <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-100">
              <button
                type="button"
                onClick={() => setStep('form')}
                disabled={isSubmitting}
                className="px-3.5 py-2 font-semibold text-slate-600 hover:bg-slate-100 rounded-lg border border-slate-200 cursor-pointer"
              >
                Back
              </button>
              <button
                type="button"
                onClick={handleExecuteTransfer}
                disabled={isSubmitting}
                className="px-4 py-2 font-semibold text-white bg-amber-600 hover:bg-amber-700 rounded-lg shadow-xs flex items-center gap-1.5 cursor-pointer"
              >
                {isSubmitting && (
                  <span className="material-symbols-outlined text-[16px] animate-spin">
                    progress_activity
                  </span>
                )}
                <span>Confirm & Change Email</span>
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
