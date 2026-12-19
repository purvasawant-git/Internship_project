import { useState, useEffect } from 'react'
import { apiClient } from '../api/client'
import { useAuth } from '../auth/AuthContext'
import { can } from '../auth/rbac'
import { useToast } from '../components/common/Toast'

export default function AdminToolsLeavePage() {
  const { user } = useAuth()
  const { showToast } = useToast()
  const canEdit = can(user, 'edit', 'leaves') || user?.role === 'super_admin'

  const [monthlyLeave, setMonthlyLeave] = useState<string>('2.5')
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    let active = true
    async function loadPolicy() {
      setLoading(true)
      try {
        const res = await apiClient.get<{ leave_granted_per_month: number }>('/v1/admin/leave-config')
        if (active && res.data?.leave_granted_per_month !== undefined) {
          setMonthlyLeave(String(res.data.leave_granted_per_month))
        }
      } catch (err: any) {
        if (active) {
          showToast(err.response?.data?.detail || 'Failed to load leave policy setting.', 'error')
        }
      } finally {
        if (active) setLoading(false)
      }
    }
    loadPolicy()
    return () => {
      active = false
    }
  }, [showToast])

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!canEdit) return
    const num = Number(monthlyLeave)
    if (Number.isNaN(num) || num < 0 || num > 31) {
      showToast('Please enter a valid number between 0 and 31.', 'error')
      return
    }
    setSaving(true)
    try {
      const res = await apiClient.put<{ leave_granted_per_month: number }>('/v1/admin/leave-config', {
        leave_granted_per_month: num,
      })
      setMonthlyLeave(String(res.data.leave_granted_per_month))
      showToast('Leave policy setting saved.', 'success')
    } catch (err: any) {
      showToast(err.response?.data?.detail || 'Failed to save leave policy setting.', 'error')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="flex-1 flex flex-col min-h-[calc(100vh-3.75rem)] bg-slate-50 font-sans">
      {/* Top Bar */}
      <div className="shrink-0 bg-white border-b border-slate-200 px-3 sm:px-6 py-2.5 shadow-2xs">
        <div className="flex items-center gap-1.5 text-xs select-none">
          <span className="font-medium text-slate-500">Chauffeur Management</span>
          <span className="text-slate-300">/</span>
          <span className="font-medium text-slate-500">Admin Tools</span>
          <span className="text-slate-300">/</span>
          <span className="font-bold text-slate-900">Leave</span>
        </div>
      </div>

      {/* Single Global Setting Form */}
      <div className="p-4 sm:p-6">
        <form
          onSubmit={handleSave}
          className="max-w-md bg-white border border-slate-200 rounded-xl p-5 shadow-2xs space-y-4"
        >
          <div>
            <label
              htmlFor="leave-granted-per-month"
              className="block text-xs font-semibold text-slate-700 mb-1.5"
            >
              Leave granted per month per user
            </label>
            <input
              id="leave-granted-per-month"
              type="number"
              step="0.5"
              min="0"
              max="31"
              disabled={loading || !canEdit}
              value={monthlyLeave}
              onChange={(e) => setMonthlyLeave(e.target.value)}
              placeholder="2.5"
              className="w-full h-9 px-3 text-sm rounded-lg border border-slate-300 bg-white text-slate-900 font-semibold focus:outline-none focus:ring-1 focus:ring-slate-800 disabled:bg-slate-100"
            />
          </div>

          <div className="flex justify-end">
            <button
              type="submit"
              disabled={loading || saving || !canEdit}
              title="Save global monthly leave grant policy"
              className="h-8 px-4 text-xs font-semibold text-white bg-[#c8102e] hover:bg-[#a60d26] disabled:opacity-60 rounded-lg shadow-2xs transition-colors cursor-pointer"
            >
              {saving ? 'Saving...' : 'Save'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
