import { useCallback, useEffect, useMemo, useState } from 'react'
import { apiClient } from '../../api/client'
import { useAuth } from '../../auth/AuthContext'
import { can } from '../../auth/rbac'
import { useScopedBranchesAndCategories } from '../../hooks/useScopedBranchesAndCategories'
import { useToast } from '../../components/common/Toast'
import { PageHelpBanner } from '../../components/common/PageHelpBanner'
import { PageTopBar, PageFilterBar } from '../../components/common/PageChrome'
import { Modal } from '../../components/common/Modal'
import { MonthPicker } from '../../components/common/UnifiedCalendars'
import { getTodayIst } from '../../utils/dateUtils'

export interface StopSalaryRecord {
  id: number
  driverId: number
  empCode: string
  name: string
  branchId: number | null
  branchName: string
  categoryId: number | null
  reason: string
  effectivePayMonth: number
  status: 'HELD' | 'RESUMED'
  addedOn: string
}

interface DriverOption {
  driver_id: number
  emp_code: string
  name: string
}

function formatYm(ym: number): string {
  const y = Math.floor(ym / 100)
  const m = ym % 100
  return `${y}-${String(m).padStart(2, '0')}`
}

function mapApiHold(h: any): StopSalaryRecord {
  return {
    id: Number(h.id),
    driverId: Number(h.driver_id),
    empCode: h.emp_code || `DRV-${h.driver_id}`,
    name: h.driver_name || 'Driver',
    branchId: h.branch_id ?? null,
    branchName: h.branch_name || '',
    categoryId: h.category_id ?? null,
    reason: h.reason || '',
    effectivePayMonth: Number(h.effective_pay_month),
    status: String(h.status).toUpperCase() === 'RESUMED' ? 'RESUMED' : 'HELD',
    addedOn: h.added_at ? String(h.added_at).slice(0, 10) : '—',
  }
}

export default function PayrollInputsStopSalaryPage() {
  const { user } = useAuth()
  const { showToast } = useToast()
  const canEdit = can(user, 'edit', 'payroll')

  const {
    branches,
    filteredCategories,
    selectedBranch,
    setSelectedBranch,
    selectedCategory,
    setSelectedCategory,
    isBranchLocked,
    isCategoryLocked,
  } = useScopedBranchesAndCategories()

  const [showHelp, setShowHelp] = useState(false)
  const [search, setSearch] = useState('')
  const [loading, setLoading] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [stoppedList, setStoppedList] = useState<StopSalaryRecord[]>([])
  const [driverOptions, setDriverOptions] = useState<DriverOption[]>([])

  const [showModal, setShowModal] = useState(false)
  const [editingId, setEditingId] = useState<number | null>(null)
  const [form, setForm] = useState({
    driverId: '',
    reason: 'Absconding / Unreported absence',
    effectiveMonth: getTodayIst().slice(0, 7),
  })

  const fetchHolds = useCallback(async () => {
    setLoading(true)
    try {
      const [holdsRes, drvRes] = await Promise.all([
        apiClient.get<any[]>('/v1/admin/payroll/holds'),
        apiClient.get<{ items: DriverOption[] }>('/v1/admin/payroll/salaries'),
      ])
      setStoppedList(Array.isArray(holdsRes.data) ? holdsRes.data.map(mapApiHold) : [])
      const drvs = Array.isArray(drvRes.data?.items) ? drvRes.data.items : []
      setDriverOptions(drvs)
      setForm((prev) => ({
        ...prev,
        driverId: prev.driverId || (drvs[0] ? String(drvs[0].driver_id) : ''),
      }))
    } catch {
      showToast('Failed to load stop salary holds', 'error')
      setStoppedList([])
    } finally {
      setLoading(false)
    }
  }, [showToast])

  useEffect(() => {
    void fetchHolds()
  }, [fetchHolds])

  const handleOpenAddModal = () => {
    setEditingId(null)
    setForm({
      driverId: driverOptions[0] ? String(driverOptions[0].driver_id) : '',
      reason: 'Absconding / Unreported absence',
      effectiveMonth: getTodayIst().slice(0, 7),
    })
    setShowModal(true)
  }

  const handleOpenEditModal = (rec: StopSalaryRecord) => {
    setEditingId(rec.id)
    setForm({
      driverId: String(rec.driverId),
      reason: rec.reason,
      effectiveMonth: formatYm(rec.effectivePayMonth),
    })
    setShowModal(true)
  }

  const handleSaveHold = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!form.driverId || submitting) return
    const ym = Number(form.effectiveMonth.replace('-', ''))
    setSubmitting(true)
    try {
      if (editingId) {
        const res = await apiClient.patch(`/v1/admin/payroll/holds/${editingId}`, {
          reason: form.reason,
          effective_pay_month: ym,
        })
        const updated = mapApiHold(res.data)
        setStoppedList((prev) => prev.map((x) => (x.id === editingId ? updated : x)))
        showToast(`Updated stop salary hold for ${updated.name}`, 'success')
      } else {
        const res = await apiClient.post('/v1/admin/payroll/holds', {
          driver_id: Number(form.driverId),
          reason: form.reason,
          effective_pay_month: ym,
        })
        const created = mapApiHold(res.data)
        setStoppedList((prev) => [created, ...prev])
        showToast(`Salary processing stopped for ${created.name}`, 'warning')
      }
      setShowModal(false)
      setEditingId(null)
    } catch (err: any) {
      showToast(err?.response?.data?.detail || 'Failed to save stop salary hold', 'error')
    } finally {
      setSubmitting(false)
    }
  }

  const handleResume = async (rec: StopSalaryRecord) => {
    try {
      const res = await apiClient.patch(`/v1/admin/payroll/holds/${rec.id}`, { status: 'RESUMED' })
      const updated = mapApiHold(res.data)
      setStoppedList((prev) => prev.map((x) => (x.id === rec.id ? updated : x)))
      showToast(`Salary processing resumed for ${rec.name}`, 'info')
    } catch (err: any) {
      showToast(err?.response?.data?.detail || 'Failed to resume salary', 'error')
    }
  }

  const handleDelete = async (rec: StopSalaryRecord) => {
    try {
      await apiClient.delete(`/v1/admin/payroll/holds/${rec.id}`)
      setStoppedList((prev) => prev.filter((x) => x.id !== rec.id))
      showToast(`Deleted hold for ${rec.name}`, 'info')
    } catch (err: any) {
      showToast(err?.response?.data?.detail || 'Failed to delete hold', 'error')
    }
  }

  const filteredList = useMemo(() => {
    const q = search.trim().toLowerCase()
    return stoppedList.filter((s) => {
      if (selectedBranch !== 'All' && String(s.branchId ?? '') !== selectedBranch) return false
      if (selectedCategory !== 'All' && String(s.categoryId ?? '') !== selectedCategory) return false
      if (q) {
        return (
          s.name.toLowerCase().includes(q) ||
          s.empCode.toLowerCase().includes(q) ||
          s.reason.toLowerCase().includes(q)
        )
      }
      return true
    })
  }, [stoppedList, selectedBranch, selectedCategory, search])

  return (
    <div className="flex-1 flex flex-col min-h-[calc(100vh-3.75rem)] bg-white font-['Inter',sans-serif]">
      <PageTopBar
        breadcrumbs={['Payroll', 'Payroll Inputs', 'Stop Salary']}
        countText={
          <>
            Showing <strong className="text-slate-800">{filteredList.length}</strong> holds
          </>
        }
        onRefresh={() => void fetchHolds()}
        refreshing={loading}
        showHelp={showHelp}
        onToggleHelp={() => setShowHelp((prev) => !prev)}
        actions={
          canEdit ? (
            <button
              type="button"
              onClick={handleOpenAddModal}
              className="h-9 px-3.5 text-[13px] font-semibold text-white bg-[#e11d48] hover:bg-[#be123c] rounded-[6px] transition-colors cursor-pointer flex items-center gap-1"
            >
              <span className="material-symbols-outlined text-[16px]">add</span>
              <span>Add Driver Hold</span>
            </button>
          ) : undefined
        }
      />

      <PageHelpBanner isOpen={showHelp}>
        Configure salary withholdings for drivers undergoing disciplinary review or clearance checks. Drivers with an active <strong>HELD</strong> status receive ₹0 net payout and their loan EMIs are deferred during payroll computation.
      </PageHelpBanner>

      <PageFilterBar
        search={search}
        onSearchChange={setSearch}
        searchPlaceholder="Search driver name, ID, reason..."
        branches={branches}
        selectedBranch={selectedBranch}
        onBranchChange={setSelectedBranch}
        isBranchLocked={isBranchLocked}
        categories={filteredCategories}
        selectedCategory={selectedCategory}
        onCategoryChange={setSelectedCategory}
        isCategoryLocked={isCategoryLocked}
      />

      <div className="flex-1 flex flex-col bg-white overflow-hidden">
        <div className="flex-1 overflow-auto">
          <table className="w-full text-left border-collapse min-w-[850px]">
            <thead>
              <tr className="bg-[#eef2f6] border-b border-slate-300 text-[12px] font-semibold text-slate-700 select-none sticky top-0 z-20">
                <th className="py-3 px-4 w-32 border-r border-slate-300/80">Driver ID</th>
                <th className="py-3 px-4 border-r border-slate-300/80">Name</th>
                <th className="py-3 px-4 border-r border-slate-300/80">Branch</th>
                <th className="py-3 px-4 border-r border-slate-300/80">Reason</th>
                <th className="py-3 px-4 w-36 border-r border-slate-300/80">Effective From</th>
                <th className="py-3 px-4 w-28 border-r border-slate-300/80 text-center">Status</th>
                <th className="py-3 px-4 w-32 border-r border-slate-300/80">Added On</th>
                {canEdit && <th className="py-3 px-4 w-36 text-center">Actions</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 text-[13px] text-slate-800">
              {loading ? (
                <tr>
                  <td colSpan={canEdit ? 8 : 7} className="py-12 text-center text-slate-500">
                    Loading stop salary records...
                  </td>
                </tr>
              ) : filteredList.length === 0 ? (
                <tr>
                  <td colSpan={canEdit ? 8 : 7} className="py-12 text-center text-slate-400">
                    No stop salary holds found.
                  </td>
                </tr>
              ) : (
                filteredList.map((s) => (
                  <tr key={s.id} className="hover:bg-slate-50/80 transition-colors">
                    <td className="py-2.5 px-4 font-mono text-[12px] text-slate-600 border-r border-slate-200/80">
                      {s.empCode}
                    </td>
                    <td className="py-2.5 px-4 font-semibold text-slate-900 border-r border-slate-200/80">
                      {s.name}
                    </td>
                    <td className="py-2.5 px-4 text-slate-600 border-r border-slate-200/80">
                      {s.branchName || '—'}
                    </td>
                    <td className="py-2.5 px-4 text-slate-700 border-r border-slate-200/80">
                      {s.reason}
                    </td>
                    <td className="py-2.5 px-4 font-mono text-[12px] text-slate-700 border-r border-slate-200/80">
                      {formatYm(s.effectivePayMonth)}
                    </td>
                    <td className="py-2.5 px-4 text-center border-r border-slate-200/80">
                      <span
                        className={`inline-flex px-2 py-0.5 text-[11px] font-semibold rounded-[5px] ${
                          s.status === 'HELD'
                            ? 'bg-rose-50 text-rose-700 border border-rose-200'
                            : 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                        }`}
                      >
                        {s.status}
                      </span>
                    </td>
                    <td className="py-2.5 px-4 text-slate-500 border-r border-slate-200/80">
                      {s.addedOn}
                    </td>
                    {canEdit && (
                      <td className="py-2.5 px-4 text-center">
                        <div className="inline-flex items-center gap-2">
                          <button
                            type="button"
                            onClick={() => handleOpenEditModal(s)}
                            className="text-slate-600 hover:text-slate-900 text-[12px] font-medium cursor-pointer"
                          >
                            Edit
                          </button>
                          {s.status === 'HELD' && (
                            <button
                              type="button"
                              onClick={() => void handleResume(s)}
                              className="text-emerald-700 hover:text-emerald-900 text-[12px] font-medium cursor-pointer"
                            >
                              Resume
                            </button>
                          )}
                          <button
                            type="button"
                            onClick={() => void handleDelete(s)}
                            className="text-rose-600 hover:text-rose-800 text-[12px] font-medium cursor-pointer"
                          >
                            Delete
                          </button>
                        </div>
                      </td>
                    )}
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {showModal && (
        <Modal
          isOpen={showModal}
          onClose={() => setShowModal(false)}
          title={editingId ? 'Edit Stop Salary Hold' : 'Stop Salary Processing'}
        >
          <form onSubmit={handleSaveHold} className="space-y-4">
            {!editingId && (
              <div>
                <label className="block text-[12px] font-medium text-slate-700 mb-1">Driver</label>
                <select
                  value={form.driverId}
                  onChange={(e) => setForm((p) => ({ ...p, driverId: e.target.value }))}
                  className="w-full h-9 px-3 border border-slate-300 rounded-[6px] text-[13px]"
                >
                  {driverOptions.map((d) => (
                    <option key={d.driver_id} value={d.driver_id}>
                      {d.emp_code} — {d.name}
                    </option>
                  ))}
                </select>
              </div>
            )}
            <div>
              <label className="block text-[12px] font-medium text-slate-700 mb-1">Effective From Month</label>
              <MonthPicker
                value={form.effectiveMonth}
                onChange={(v) => setForm((p) => ({ ...p, effectiveMonth: v }))}
              />
            </div>
            <div>
              <label className="block text-[12px] font-medium text-slate-700 mb-1">Reason</label>
              <input
                type="text"
                required
                value={form.reason}
                onChange={(e) => setForm((p) => ({ ...p, reason: e.target.value }))}
                className="w-full h-9 px-3 border border-slate-300 rounded-[6px] text-[13px]"
              />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setShowModal(false)}
                className="h-9 px-4 text-[13px] font-medium text-slate-700 bg-white border border-slate-300 rounded-[6px] cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={submitting}
                className="h-9 px-4 text-[13px] font-semibold text-white bg-[#e11d48] hover:bg-[#be123c] rounded-[6px] cursor-pointer disabled:opacity-50"
              >
                {submitting ? 'Saving...' : 'Save Hold'}
              </button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  )
}
