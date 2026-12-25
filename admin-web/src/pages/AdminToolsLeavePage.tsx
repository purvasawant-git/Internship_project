import { useState, useEffect, useCallback } from 'react'
import { apiClient } from '../api/client'
import { useAuth } from '../auth/AuthContext'
import { can } from '../auth/rbac'
import { useToast } from '../components/common/Toast'
import { PageTopBar } from '../components/common/PageChrome'
import { MonthPicker } from '../components/common/UnifiedCalendars'
import { getTodayIst } from '../utils/dateUtils'

interface OffdayAllowanceItem {
  branch_id: number
  branch_name: string
  offday_special_allowance: number | null
  effective_from: string
}

export default function AdminToolsLeavePage() {
  const { user } = useAuth()
  const { showToast } = useToast()
  const canEdit = can(user, 'edit', 'leaves') || user?.role === 'super_admin'

  const [monthlyLeave, setMonthlyLeave] = useState<string>('2.5')
  const [effectiveMonth, setEffectiveMonth] = useState<string>(() => getTodayIst().slice(0, 7))
  const [allowances, setAllowances] = useState<OffdayAllowanceItem[]>([])
  const [draftAmounts, setDraftAmounts] = useState<Record<number, string>>({})
  const [savingBranchId, setSavingBranchId] = useState<number | null>(null)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)

  const loadPolicy = useCallback(async () => {
    setLoading(true)
    try {
      const res = await apiClient.get<{
        leave_granted_per_month: number
        offday_allowances?: OffdayAllowanceItem[]
      }>('/v1/admin/leave-config', { params: { effective_from: effectiveMonth } })
      if (res.data?.leave_granted_per_month !== undefined) {
        setMonthlyLeave(String(res.data.leave_granted_per_month))
      }
      const list = Array.isArray(res.data?.offday_allowances) ? res.data.offday_allowances : []
      setAllowances(list)
      const drafts: Record<number, string> = {}
      list.forEach((a) => {
        drafts[a.branch_id] = a.offday_special_allowance !== null ? String(a.offday_special_allowance) : ''
      })
      setDraftAmounts(drafts)
    } catch (err: any) {
      showToast(err.response?.data?.detail || 'Failed to load leave policy setting.', 'error')
    } finally {
      setLoading(false)
    }
  }, [effectiveMonth, showToast])

  useEffect(() => {
    void loadPolicy()
  }, [loadPolicy])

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

  const handleSaveOffdayAllowance = async (branchId: number) => {
    if (!canEdit) return
    const raw = (draftAmounts[branchId] ?? '').trim()
    const num = Number(raw)
    if (raw === '' || Number.isNaN(num) || num < 0) {
      showToast('Please enter a valid non-negative rupee amount.', 'error')
      return
    }
    setSavingBranchId(branchId)
    try {
      const res = await apiClient.put<OffdayAllowanceItem>('/v1/admin/leave-config', {
        branch_id: branchId,
        offday_special_allowance: num,
        effective_from: effectiveMonth,
      })
      setAllowances((prev) => prev.map((a) => (a.branch_id === branchId ? res.data : a)))
      showToast(`Saved off-day allowance for ${res.data.branch_name}.`, 'success')
    } catch (err: any) {
      showToast(err.response?.data?.detail || 'Failed to save off-day allowance.', 'error')
    } finally {
      setSavingBranchId(null)
    }
  }

  return (
    <div className="flex-1 flex flex-col min-h-[calc(100vh-3.75rem)] bg-slate-50 font-['Inter',sans-serif]">
      <PageTopBar breadcrumbs={['Chauffeur Management', 'Admin Tools', 'Leave']} />

      <div className="p-4 sm:p-6 space-y-6">
        {/* Global Monthly Leave Grant Setting */}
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
              className="h-9 px-4 text-[13px] font-semibold text-white bg-[#c8102e] hover:bg-[#a60d26] disabled:opacity-60 rounded-[6px] transition-colors cursor-pointer"
            >
              {saving ? 'Saving...' : 'Save'}
            </button>
          </div>
        </form>

        {/* Effective-Dated Per-Branch Off-day Special Allowance */}
        <div className="max-w-2xl bg-white border border-slate-200 rounded-xl p-5 shadow-2xs space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">Off-day Special Allowance (₹ per worked holiday / weekly off)</h2>
              <p className="text-xs text-slate-500">Effective-dated per branch. Paid once per approved worked off-day.</p>
            </div>
            <div className="flex items-center gap-2">
              <span className="text-xs font-medium text-slate-600">Effective from:</span>
              <div className="w-40">
                <MonthPicker value={effectiveMonth} onChange={setEffectiveMonth} />
              </div>
            </div>
          </div>

          <div className="divide-y divide-slate-200 border border-slate-200 rounded-lg">
            {allowances.length === 0 ? (
              <div className="p-4 text-xs text-slate-500 text-center">No branches in scope.</div>
            ) : (
              allowances.map((a) => (
                <div key={a.branch_id} className="flex items-center justify-between gap-3 px-4 py-2.5">
                  <div className="text-sm font-medium text-slate-800">{a.branch_name}</div>
                  <div className="flex items-center gap-2">
                    <span className="text-xs text-slate-500">₹</span>
                    <input
                      type="number"
                      min="0"
                      step="1"
                      placeholder="Not set"
                      disabled={loading || !canEdit}
                      value={draftAmounts[a.branch_id] ?? ''}
                      onChange={(e) =>
                        setDraftAmounts((prev) => ({ ...prev, [a.branch_id]: e.target.value }))
                      }
                      className="w-28 h-9 px-2.5 text-sm rounded-[6px] border border-slate-300 text-right font-mono disabled:bg-slate-100"
                    />
                    {canEdit && (
                      <button
                        type="button"
                        disabled={loading || savingBranchId === a.branch_id}
                        onClick={() => void handleSaveOffdayAllowance(a.branch_id)}
                        className="h-9 px-3.5 text-[12px] font-semibold text-white bg-[#c8102e] hover:bg-[#a60d26] disabled:opacity-60 rounded-[6px] cursor-pointer"
                      >
                        {savingBranchId === a.branch_id ? 'Saving...' : 'Save'}
                      </button>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
