import { useCallback, useEffect, useMemo, useState } from 'react'
import { apiClient } from '../../api/client'
import { useAuth } from '../../auth/AuthContext'
import { can } from '../../auth/rbac'
import { useScopedBranchesAndCategories } from '../../hooks/useScopedBranchesAndCategories'
import { useToast } from '../../components/common/Toast'
import { PageHelpBanner } from '../../components/common/PageHelpBanner'
import { PageTopBar, PageFilterBar } from '../../components/common/PageChrome'
import { Modal } from '../../components/common/Modal'
import { DatePicker } from '../../components/common/UnifiedCalendars'
import { getTodayIst } from '../../utils/dateUtils'

export interface SettlementRecord {
  id: number
  driverId: number
  empCode: string
  name: string
  branchId: number | null
  branchName: string
  categoryId: number | null
  leavingDate: string
  settlementDate: string
  earnedSalary: number
  gratuity: number
  leaveEncashment: number
  deductions: number
  netPay: number
  isLocked: boolean
  processedAt: string
}

interface DriverOption {
  driver_id: number
  emp_code: string
  name: string
}

function mapApiSettlement(s: any): SettlementRecord {
  return {
    id: Number(s.id),
    driverId: Number(s.driver_id),
    empCode: s.emp_code || `DRV-${s.driver_id}`,
    name: s.driver_name || 'Driver',
    branchId: s.branch_id ?? null,
    branchName: s.branch_name || '',
    categoryId: s.category_id ?? null,
    leavingDate: s.leaving_date || '',
    settlementDate: s.settlement_date || '',
    earnedSalary: Number(s.earned_salary ?? 0),
    gratuity: Number(s.gratuity ?? 0),
    leaveEncashment: Number(s.leave_encashment ?? 0),
    deductions: Number(s.deductions ?? 0),
    netPay: Number(s.net_pay ?? 0),
    isLocked: Boolean(s.is_locked),
    processedAt: s.processed_at ? String(s.processed_at).slice(0, 10) : '—',
  }
}

export default function PayrollInputsSettlementPage() {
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
  const [settlements, setSettlements] = useState<SettlementRecord[]>([])
  const [driverOptions, setDriverOptions] = useState<DriverOption[]>([])

  const [showModal, setShowModal] = useState(false)
  const [editingId, setEditingId] = useState<number | null>(null)
  const [form, setForm] = useState({
    driverId: '',
    leavingDate: getTodayIst(),
    settlementDate: getTodayIst(),
    earnedSalary: 0,
    gratuity: 0,
    leaveEncashment: 0,
    deductions: 0,
    isLocked: false,
  })

  const fetchSettlements = useCallback(async () => {
    setLoading(true)
    try {
      const [setRes, drvRes] = await Promise.all([
        apiClient.get<any[]>('/v1/admin/payroll/settlements'),
        apiClient.get<{ items: DriverOption[] }>('/v1/admin/payroll/salaries'),
      ])
      setSettlements(Array.isArray(setRes.data) ? setRes.data.map(mapApiSettlement) : [])
      const drvs = Array.isArray(drvRes.data?.items) ? drvRes.data.items : []
      setDriverOptions(drvs)
      setForm((prev) => ({
        ...prev,
        driverId: prev.driverId || (drvs[0] ? String(drvs[0].driver_id) : ''),
      }))
    } catch {
      showToast('Failed to load final settlements', 'error')
      setSettlements([])
    } finally {
      setLoading(false)
    }
  }, [showToast])

  useEffect(() => {
    void fetchSettlements()
  }, [fetchSettlements])

  const computedNet =
    Number(form.earnedSalary || 0) +
    Number(form.gratuity || 0) +
    Number(form.leaveEncashment || 0) -
    Number(form.deductions || 0)

  const handleOpenAddModal = () => {
    setEditingId(null)
    const today = getTodayIst()
    setForm({
      driverId: driverOptions[0] ? String(driverOptions[0].driver_id) : '',
      leavingDate: today,
      settlementDate: today,
      earnedSalary: 0,
      gratuity: 0,
      leaveEncashment: 0,
      deductions: 0,
      isLocked: false,
    })
    setShowModal(true)
  }

  const handleOpenEditModal = (s: SettlementRecord) => {
    setEditingId(s.id)
    setForm({
      driverId: String(s.driverId),
      leavingDate: s.leavingDate || getTodayIst(),
      settlementDate: s.settlementDate || getTodayIst(),
      earnedSalary: s.earnedSalary,
      gratuity: s.gratuity,
      leaveEncashment: s.leaveEncashment,
      deductions: s.deductions,
      isLocked: s.isLocked,
    })
    setShowModal(true)
  }

  const handleSaveSettlement = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!form.driverId || submitting) return
    setSubmitting(true)
    const payload = {
      driver_id: Number(form.driverId),
      leaving_date: form.leavingDate,
      settlement_date: form.settlementDate || null,
      earned_salary: Number(form.earnedSalary || 0),
      gratuity: Number(form.gratuity || 0),
      leave_encashment: Number(form.leaveEncashment || 0),
      deductions: Number(form.deductions || 0),
      is_locked: form.isLocked,
    }
    try {
      if (editingId) {
        const res = await apiClient.patch(`/v1/admin/payroll/settlements/${editingId}`, payload)
        const updated = mapApiSettlement(res.data)
        setSettlements((prev) => prev.map((x) => (x.id === editingId ? updated : x)))
        showToast(`Updated settlement for ${updated.name}`, 'success')
      } else {
        const res = await apiClient.post('/v1/admin/payroll/settlements', payload)
        const created = mapApiSettlement(res.data)
        setSettlements((prev) => [created, ...prev])
        showToast(`Created settlement for ${created.name}`, 'success')
      }
      setShowModal(false)
      setEditingId(null)
    } catch (err: any) {
      showToast(err?.response?.data?.detail || 'Failed to save settlement', 'error')
    } finally {
      setSubmitting(false)
    }
  }

  const handleDelete = async (s: SettlementRecord) => {
    try {
      await apiClient.delete(`/v1/admin/payroll/settlements/${s.id}`)
      setSettlements((prev) => prev.filter((x) => x.id !== s.id))
      showToast(`Deleted settlement for ${s.name}`, 'info')
    } catch (err: any) {
      showToast(err?.response?.data?.detail || 'Failed to delete settlement', 'error')
    }
  }

  const filteredList = useMemo(() => {
    const q = search.trim().toLowerCase()
    return settlements.filter((s) => {
      if (selectedBranch !== 'All' && String(s.branchId ?? '') !== selectedBranch) return false
      if (selectedCategory !== 'All' && String(s.categoryId ?? '') !== selectedCategory) return false
      if (q) {
        return s.name.toLowerCase().includes(q) || s.empCode.toLowerCase().includes(q)
      }
      return true
    })
  }, [settlements, selectedBranch, selectedCategory, search])

  return (
    <div className="flex-1 flex flex-col min-h-[calc(100vh-3.75rem)] bg-white font-['Inter',sans-serif]">
      <PageTopBar
        breadcrumbs={['Payroll', 'Payroll Inputs', 'Final Settlement']}
        countText={
          <>
            Showing <strong className="text-slate-800">{filteredList.length}</strong> settlements
          </>
        }
        onRefresh={() => void fetchSettlements()}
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
              <span>Add Settlement</span>
            </button>
          ) : undefined
        }
      />

      <PageHelpBanner isOpen={showHelp}>
        Calculate Full &amp; Final Settlements for departing chauffeurs (earned salary, gratuity, leave encashment, minus deductions). Locked settlements are immutable.
      </PageHelpBanner>

      <PageFilterBar
        search={search}
        onSearchChange={setSearch}
        searchPlaceholder="Search driver name, ID..."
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
          <table className="w-full text-left border-collapse min-w-[960px]">
            <thead>
              <tr className="bg-[#eef2f6] border-b border-slate-300 text-[12px] font-semibold text-slate-700 select-none sticky top-0 z-20">
                <th className="py-3 px-4 w-28 border-r border-slate-300/80">Driver ID</th>
                <th className="py-3 px-4 border-r border-slate-300/80">Name</th>
                <th className="py-3 px-4 w-28 border-r border-slate-300/80">Leaving Date</th>
                <th className="py-3 px-4 w-28 border-r border-slate-300/80">Settlement Date</th>
                <th className="py-3 px-4 text-right w-28 border-r border-slate-300/80">Earned</th>
                <th className="py-3 px-4 text-right w-24 border-r border-slate-300/80">Gratuity</th>
                <th className="py-3 px-4 text-right w-28 border-r border-slate-300/80">Leave Enc.</th>
                <th className="py-3 px-4 text-right w-28 border-r border-slate-300/80">Deductions</th>
                <th className="py-3 px-4 text-right w-32 border-r border-slate-300/80">Net Pay</th>
                <th className="py-3 px-4 text-center w-24 border-r border-slate-300/80">Status</th>
                {canEdit && <th className="py-3 px-4 text-center w-28">Actions</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 text-[13px] text-slate-800">
              {loading ? (
                <tr>
                  <td colSpan={canEdit ? 11 : 10} className="py-12 text-center text-slate-500">
                    Loading final settlements...
                  </td>
                </tr>
              ) : filteredList.length === 0 ? (
                <tr>
                  <td colSpan={canEdit ? 11 : 10} className="py-12 text-center text-slate-400">
                    No final settlements found.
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
                    <td className="py-2.5 px-4 font-mono text-[12px] border-r border-slate-200/80">
                      {s.leavingDate || '—'}
                    </td>
                    <td className="py-2.5 px-4 font-mono text-[12px] border-r border-slate-200/80">
                      {s.settlementDate || '—'}
                    </td>
                    <td className="py-2.5 px-4 text-right tabular-nums border-r border-slate-200/80">
                      ₹{s.earnedSalary.toLocaleString('en-IN')}
                    </td>
                    <td className="py-2.5 px-4 text-right tabular-nums border-r border-slate-200/80">
                      ₹{s.gratuity.toLocaleString('en-IN')}
                    </td>
                    <td className="py-2.5 px-4 text-right tabular-nums border-r border-slate-200/80">
                      ₹{s.leaveEncashment.toLocaleString('en-IN')}
                    </td>
                    <td className="py-2.5 px-4 text-right tabular-nums text-rose-700 border-r border-slate-200/80">
                      ₹{s.deductions.toLocaleString('en-IN')}
                    </td>
                    <td className="py-2.5 px-4 text-right font-semibold text-slate-900 tabular-nums border-r border-slate-200/80">
                      ₹{s.netPay.toLocaleString('en-IN')}
                    </td>
                    <td className="py-2.5 px-4 text-center border-r border-slate-200/80">
                      <span
                        className={`inline-flex px-2 py-0.5 text-[11px] font-semibold rounded-[5px] ${
                          s.isLocked
                            ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                            : 'bg-amber-50 text-amber-800 border border-amber-200'
                        }`}
                      >
                        {s.isLocked ? 'Settled' : 'Draft'}
                      </span>
                    </td>
                    {canEdit && (
                      <td className="py-2.5 px-4 text-center">
                        {!s.isLocked ? (
                          <div className="inline-flex items-center gap-2">
                            <button
                              type="button"
                              onClick={() => handleOpenEditModal(s)}
                              className="text-slate-600 hover:text-slate-900 text-[12px] font-medium cursor-pointer"
                            >
                              Edit
                            </button>
                            <button
                              type="button"
                              onClick={() => void handleDelete(s)}
                              className="text-rose-600 hover:text-rose-800 text-[12px] font-medium cursor-pointer"
                            >
                              Delete
                            </button>
                          </div>
                        ) : (
                          <span className="text-[11px] text-slate-400">Locked</span>
                        )}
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
          title={editingId ? 'Edit Final Settlement' : 'Add Final Settlement'}
        >
          <form onSubmit={handleSaveSettlement} className="space-y-4">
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
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-[12px] font-medium text-slate-700 mb-1">Leaving Date</label>
                <DatePicker
                  value={form.leavingDate}
                  onChange={(v) => setForm((p) => ({ ...p, leavingDate: v }))}
                />
              </div>
              <div>
                <label className="block text-[12px] font-medium text-slate-700 mb-1">Settlement Date</label>
                <DatePicker
                  value={form.settlementDate}
                  onChange={(v) => setForm((p) => ({ ...p, settlementDate: v }))}
                />
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-[12px] font-medium text-slate-700 mb-1">Earned Salary (₹)</label>
                <input
                  type="number"
                  value={form.earnedSalary}
                  onChange={(e) => setForm((p) => ({ ...p, earnedSalary: Number(e.target.value) }))}
                  className="w-full h-9 px-3 border border-slate-300 rounded-[6px] text-[13px]"
                />
              </div>
              <div>
                <label className="block text-[12px] font-medium text-slate-700 mb-1">Gratuity (₹)</label>
                <input
                  type="number"
                  value={form.gratuity}
                  onChange={(e) => setForm((p) => ({ ...p, gratuity: Number(e.target.value) }))}
                  className="w-full h-9 px-3 border border-slate-300 rounded-[6px] text-[13px]"
                />
              </div>
              <div>
                <label className="block text-[12px] font-medium text-slate-700 mb-1">Leave Encashment (₹)</label>
                <input
                  type="number"
                  value={form.leaveEncashment}
                  onChange={(e) => setForm((p) => ({ ...p, leaveEncashment: Number(e.target.value) }))}
                  className="w-full h-9 px-3 border border-slate-300 rounded-[6px] text-[13px]"
                />
              </div>
              <div>
                <label className="block text-[12px] font-medium text-slate-700 mb-1">Deductions (₹)</label>
                <input
                  type="number"
                  value={form.deductions}
                  onChange={(e) => setForm((p) => ({ ...p, deductions: Number(e.target.value) }))}
                  className="w-full h-9 px-3 border border-slate-300 rounded-[6px] text-[13px]"
                />
              </div>
            </div>
            <label className="flex items-center gap-2 text-[13px] text-slate-700 cursor-pointer">
              <input
                type="checkbox"
                checked={form.isLocked}
                onChange={(e) => setForm((p) => ({ ...p, isLocked: e.target.checked }))}
              />
              <span>Lock settlement (mark as Settled)</span>
            </label>
            <div className="p-3 bg-slate-50 rounded-[6px] border border-slate-200 flex justify-between items-center text-[13px]">
              <span className="font-medium text-slate-600">Net Payable</span>
              <span className="font-bold text-slate-900">₹{computedNet.toLocaleString('en-IN')}</span>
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
                {submitting ? 'Saving...' : 'Save Settlement'}
              </button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  )
}
