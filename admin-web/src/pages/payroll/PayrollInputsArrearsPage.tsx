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

export interface ArrearRecord {
  id: number
  driverId: number
  empCode: string
  name: string
  branchId: number | null
  branchName: string
  categoryId: number | null
  arrearForMonth: number
  payoutPayMonth: number
  basicDiff: number
  hraDiff: number
  convDiff: number
  otherAllowanceDiff: number
  grandTotal: number
  status: 'PENDING' | 'CALCULATED' | 'DISBURSED'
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

function mapApiArrear(a: any): ArrearRecord {
  return {
    id: Number(a.id),
    driverId: Number(a.driver_id),
    empCode: a.emp_code || `DRV-${a.driver_id}`,
    name: a.driver_name || 'Driver',
    branchId: a.branch_id ?? null,
    branchName: a.branch_name || '',
    categoryId: a.category_id ?? null,
    arrearForMonth: Number(a.arrear_for_month),
    payoutPayMonth: Number(a.payout_pay_month),
    basicDiff: Number(a.basic_diff ?? 0),
    hraDiff: Number(a.hra_diff ?? 0),
    convDiff: Number(a.conv_diff ?? 0),
    otherAllowanceDiff: Number(a.other_diff ?? 0),
    grandTotal: Number(a.grand_total ?? 0),
    status: (String(a.status).toUpperCase() as ArrearRecord['status']) || 'PENDING',
  }
}

export default function PayrollInputsArrearsPage() {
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
  const [arrears, setArrears] = useState<ArrearRecord[]>([])
  const [driverOptions, setDriverOptions] = useState<DriverOption[]>([])

  const [showModal, setShowModal] = useState(false)
  const [editingId, setEditingId] = useState<number | null>(null)
  const [form, setForm] = useState({
    driverId: '',
    arrearForMonth: getTodayIst().slice(0, 7),
    payoutPayMonth: getTodayIst().slice(0, 7),
    basicDiff: 1200,
    hraDiff: 0,
    convDiff: 0,
    otherAllowanceDiff: 0,
    status: 'PENDING' as ArrearRecord['status'],
  })

  const fetchArrears = useCallback(async () => {
    setLoading(true)
    try {
      const [arrRes, drvRes] = await Promise.all([
        apiClient.get<any[]>('/v1/admin/payroll/arrears'),
        apiClient.get<{ items: DriverOption[] }>('/v1/admin/payroll/salaries'),
      ])
      setArrears(Array.isArray(arrRes.data) ? arrRes.data.map(mapApiArrear) : [])
      const drvs = Array.isArray(drvRes.data?.items) ? drvRes.data.items : []
      setDriverOptions(drvs)
      setForm((prev) => ({
        ...prev,
        driverId: prev.driverId || (drvs[0] ? String(drvs[0].driver_id) : ''),
      }))
    } catch {
      showToast('Failed to load arrears', 'error')
      setArrears([])
    } finally {
      setLoading(false)
    }
  }, [showToast])

  useEffect(() => {
    void fetchArrears()
  }, [fetchArrears])

  const computedGross =
    Number(form.basicDiff || 0) +
    Number(form.hraDiff || 0) +
    Number(form.convDiff || 0) +
    Number(form.otherAllowanceDiff || 0)

  const handleOpenAddModal = () => {
    setEditingId(null)
    const cur = getTodayIst().slice(0, 7)
    setForm({
      driverId: driverOptions[0] ? String(driverOptions[0].driver_id) : '',
      arrearForMonth: cur,
      payoutPayMonth: cur,
      basicDiff: 1200,
      hraDiff: 0,
      convDiff: 0,
      otherAllowanceDiff: 0,
      status: 'PENDING',
    })
    setShowModal(true)
  }

  const handleOpenEditModal = (a: ArrearRecord) => {
    setEditingId(a.id)
    setForm({
      driverId: String(a.driverId),
      arrearForMonth: formatYm(a.arrearForMonth),
      payoutPayMonth: formatYm(a.payoutPayMonth),
      basicDiff: a.basicDiff,
      hraDiff: a.hraDiff,
      convDiff: a.convDiff,
      otherAllowanceDiff: a.otherAllowanceDiff,
      status: a.status,
    })
    setShowModal(true)
  }

  const handleSaveArrear = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!form.driverId || submitting) return
    setSubmitting(true)
    const payload = {
      driver_id: Number(form.driverId),
      arrear_for_month: Number(form.arrearForMonth.replace('-', '')),
      payout_pay_month: Number(form.payoutPayMonth.replace('-', '')),
      basic_diff: Number(form.basicDiff || 0),
      hra_diff: Number(form.hraDiff || 0),
      conv_diff: Number(form.convDiff || 0),
      other_diff: Number(form.otherAllowanceDiff || 0),
      status: form.status,
    }
    try {
      if (editingId) {
        const res = await apiClient.patch(`/v1/admin/payroll/arrears/${editingId}`, payload)
        const updated = mapApiArrear(res.data)
        setArrears((prev) => prev.map((x) => (x.id === editingId ? updated : x)))
        showToast(`Updated arrear for ${updated.name}`, 'success')
      } else {
        const res = await apiClient.post('/v1/admin/payroll/arrears', payload)
        const created = mapApiArrear(res.data)
        setArrears((prev) => [created, ...prev])
        showToast(`Created arrear for ${created.name}`, 'success')
      }
      setShowModal(false)
      setEditingId(null)
    } catch (err: any) {
      showToast(err?.response?.data?.detail || 'Failed to save arrear', 'error')
    } finally {
      setSubmitting(false)
    }
  }

  const handleDelete = async (a: ArrearRecord) => {
    try {
      await apiClient.delete(`/v1/admin/payroll/arrears/${a.id}`)
      setArrears((prev) => prev.filter((x) => x.id !== a.id))
      showToast(`Deleted arrear for ${a.name}`, 'info')
    } catch (err: any) {
      showToast(err?.response?.data?.detail || 'Failed to delete arrear', 'error')
    }
  }

  const filteredList = useMemo(() => {
    const q = search.trim().toLowerCase()
    return arrears.filter((a) => {
      if (selectedBranch !== 'All' && String(a.branchId ?? '') !== selectedBranch) return false
      if (selectedCategory !== 'All' && String(a.categoryId ?? '') !== selectedCategory) return false
      if (q) {
        return a.name.toLowerCase().includes(q) || a.empCode.toLowerCase().includes(q)
      }
      return true
    })
  }, [arrears, selectedBranch, selectedCategory, search])

  return (
    <div className="flex-1 flex flex-col min-h-[calc(100vh-3.75rem)] bg-white font-['Inter',sans-serif]">
      <PageTopBar
        breadcrumbs={['Payroll', 'Payroll Inputs', 'Arrears']}
        countText={
          <>
            Showing <strong className="text-slate-800">{filteredList.length}</strong> arrears
          </>
        }
        onRefresh={() => void fetchArrears()}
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
              <span>Add Arrear</span>
            </button>
          ) : undefined
        }
      />

      <PageHelpBanner isOpen={showHelp}>
        Add retroactive salary or attendance adjustments (<strong>PENDING</strong>) to be included in a target payout month. Once that payroll run is locked, included arrears are automatically marked <strong>DISBURSED</strong>.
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
          <table className="w-full text-left border-collapse min-w-[920px]">
            <thead>
              <tr className="bg-[#eef2f6] border-b border-slate-300 text-[12px] font-semibold text-slate-700 select-none sticky top-0 z-20">
                <th className="py-3 px-4 w-28 border-r border-slate-300/80">Driver ID</th>
                <th className="py-3 px-4 border-r border-slate-300/80">Name</th>
                <th className="py-3 px-4 w-28 border-r border-slate-300/80">For Month</th>
                <th className="py-3 px-4 w-28 border-r border-slate-300/80">Payout Month</th>
                <th className="py-3 px-4 text-right w-28 border-r border-slate-300/80">Basic Diff</th>
                <th className="py-3 px-4 text-right w-24 border-r border-slate-300/80">HRA Diff</th>
                <th className="py-3 px-4 text-right w-24 border-r border-slate-300/80">Conv Diff</th>
                <th className="py-3 px-4 text-right w-28 border-r border-slate-300/80">Other Diff</th>
                <th className="py-3 px-4 text-right w-32 border-r border-slate-300/80">Grand Total</th>
                <th className="py-3 px-4 text-center w-28 border-r border-slate-300/80">Status</th>
                {canEdit && <th className="py-3 px-4 text-center w-28">Actions</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 text-[13px] text-slate-800">
              {loading ? (
                <tr>
                  <td colSpan={canEdit ? 11 : 10} className="py-12 text-center text-slate-500">
                    Loading arrears...
                  </td>
                </tr>
              ) : filteredList.length === 0 ? (
                <tr>
                  <td colSpan={canEdit ? 11 : 10} className="py-12 text-center text-slate-400">
                    No arrears found.
                  </td>
                </tr>
              ) : (
                filteredList.map((a) => (
                  <tr key={a.id} className="hover:bg-slate-50/80 transition-colors">
                    <td className="py-2.5 px-4 font-mono text-[12px] text-slate-600 border-r border-slate-200/80">
                      {a.empCode}
                    </td>
                    <td className="py-2.5 px-4 font-semibold text-slate-900 border-r border-slate-200/80">
                      {a.name}
                    </td>
                    <td className="py-2.5 px-4 font-mono text-[12px] border-r border-slate-200/80">
                      {formatYm(a.arrearForMonth)}
                    </td>
                    <td className="py-2.5 px-4 font-mono text-[12px] border-r border-slate-200/80">
                      {formatYm(a.payoutPayMonth)}
                    </td>
                    <td className="py-2.5 px-4 text-right tabular-nums border-r border-slate-200/80">
                      ₹{a.basicDiff.toLocaleString('en-IN')}
                    </td>
                    <td className="py-2.5 px-4 text-right tabular-nums border-r border-slate-200/80">
                      ₹{a.hraDiff.toLocaleString('en-IN')}
                    </td>
                    <td className="py-2.5 px-4 text-right tabular-nums border-r border-slate-200/80">
                      ₹{a.convDiff.toLocaleString('en-IN')}
                    </td>
                    <td className="py-2.5 px-4 text-right tabular-nums border-r border-slate-200/80">
                      ₹{a.otherAllowanceDiff.toLocaleString('en-IN')}
                    </td>
                    <td className="py-2.5 px-4 text-right font-semibold text-slate-900 tabular-nums border-r border-slate-200/80">
                      ₹{a.grandTotal.toLocaleString('en-IN')}
                    </td>
                    <td className="py-2.5 px-4 text-center border-r border-slate-200/80">
                      <span
                        className={`inline-flex px-2 py-0.5 text-[11px] font-semibold rounded-[5px] ${
                          a.status === 'DISBURSED'
                            ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                            : 'bg-amber-50 text-amber-800 border border-amber-200'
                        }`}
                      >
                        {a.status}
                      </span>
                    </td>
                    {canEdit && (
                      <td className="py-2.5 px-4 text-center">
                        {a.status !== 'DISBURSED' ? (
                          <div className="inline-flex items-center gap-2">
                            <button
                              type="button"
                              onClick={() => handleOpenEditModal(a)}
                              className="text-slate-600 hover:text-slate-900 text-[12px] font-medium cursor-pointer"
                            >
                              Edit
                            </button>
                            <button
                              type="button"
                              onClick={() => void handleDelete(a)}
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
          title={editingId ? 'Edit Arrear' : 'Add Arrear'}
        >
          <form onSubmit={handleSaveArrear} className="space-y-4">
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
                <label className="block text-[12px] font-medium text-slate-700 mb-1">Arrear For Month</label>
                <MonthPicker
                  value={form.arrearForMonth}
                  onChange={(v) => setForm((p) => ({ ...p, arrearForMonth: v }))}
                />
              </div>
              <div>
                <label className="block text-[12px] font-medium text-slate-700 mb-1">Payout Month</label>
                <MonthPicker
                  value={form.payoutPayMonth}
                  onChange={(v) => setForm((p) => ({ ...p, payoutPayMonth: v }))}
                />
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-[12px] font-medium text-slate-700 mb-1">Basic Diff (₹)</label>
                <input
                  type="number"
                  value={form.basicDiff}
                  onChange={(e) => setForm((p) => ({ ...p, basicDiff: Number(e.target.value) }))}
                  className="w-full h-9 px-3 border border-slate-300 rounded-[6px] text-[13px]"
                />
              </div>
              <div>
                <label className="block text-[12px] font-medium text-slate-700 mb-1">HRA Diff (₹)</label>
                <input
                  type="number"
                  value={form.hraDiff}
                  onChange={(e) => setForm((p) => ({ ...p, hraDiff: Number(e.target.value) }))}
                  className="w-full h-9 px-3 border border-slate-300 rounded-[6px] text-[13px]"
                />
              </div>
              <div>
                <label className="block text-[12px] font-medium text-slate-700 mb-1">Conv Diff (₹)</label>
                <input
                  type="number"
                  value={form.convDiff}
                  onChange={(e) => setForm((p) => ({ ...p, convDiff: Number(e.target.value) }))}
                  className="w-full h-9 px-3 border border-slate-300 rounded-[6px] text-[13px]"
                />
              </div>
              <div>
                <label className="block text-[12px] font-medium text-slate-700 mb-1">Other Diff (₹)</label>
                <input
                  type="number"
                  value={form.otherAllowanceDiff}
                  onChange={(e) => setForm((p) => ({ ...p, otherAllowanceDiff: Number(e.target.value) }))}
                  className="w-full h-9 px-3 border border-slate-300 rounded-[6px] text-[13px]"
                />
              </div>
            </div>
            <div className="p-3 bg-slate-50 rounded-[6px] border border-slate-200 flex justify-between items-center text-[13px]">
              <span className="font-medium text-slate-600">Grand Total</span>
              <span className="font-bold text-slate-900">₹{computedGross.toLocaleString('en-IN')}</span>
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
                {submitting ? 'Saving...' : 'Save Arrear'}
              </button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  )
}
