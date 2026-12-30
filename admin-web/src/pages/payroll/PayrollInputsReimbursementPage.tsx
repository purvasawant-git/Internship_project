import { useCallback, useEffect, useMemo, useState } from 'react'
import { apiClient } from '../../api/client'
import { useAuth } from '../../auth/AuthContext'
import { can } from '../../auth/rbac'
import { useScopedBranchesAndCategories } from '../../hooks/useScopedBranchesAndCategories'
import { useToast } from '../../components/common/Toast'
import { PageHelpBanner } from '../../components/common/PageHelpBanner'
import { PageTopBar, PageFilterBar } from '../../components/common/PageChrome'
import { Modal } from '../../components/common/Modal'
import { SearchableDriverSelect } from '../../components/common/SearchableDriverSelect'
import { DatePicker, MonthPicker } from '../../components/common/UnifiedCalendars'
import { getTodayIst } from '../../utils/dateUtils'

const EXPENSE_TYPES = [
  { value: 'TOLL', label: 'Toll' },
  { value: 'PARKING', label: 'Parking' },
  { value: 'FUEL', label: 'Fuel' },
  { value: 'OTHER', label: 'Other' },
]

export interface ReimbursementRecord {
  id: number
  claimCode: string
  driverId: number
  empCode: string
  name: string
  branchId: number | null
  branchName: string
  categoryId: number | null
  categoryName: string
  expenseType: string
  billDate: string
  claimedAmount: number
  approvedAmount: number
  payoutPayMonth: number
  hasReceipt: boolean
  receiptObjectKey: string
  status: 'PENDING' | 'APPROVED' | 'PAID' | 'REJECTED'
}

interface DriverOption {
  driver_id: number
  emp_code: string
  name: string
}

function formatYm(ym: number): string {
  if (!ym || Number.isNaN(ym)) return '—'
  const y = Math.floor(ym / 100)
  const m = ym % 100
  return `${y}-${String(m).padStart(2, '0')}`
}

function mapApiClaim(c: any): ReimbursementRecord {
  return {
    id: Number(c.id),
    claimCode: c.claim_code || `CLM-${c.id}`,
    driverId: Number(c.driver_id),
    empCode: c.emp_code || `DRV-${c.driver_id}`,
    name: c.driver_name || 'Driver',
    branchId: c.branch_id ?? null,
    branchName: c.branch_name || '',
    categoryId: c.category_id ?? null,
    categoryName: c.category_name || '',
    expenseType: c.expense_type || 'OTHER',
    billDate: c.bill_date || '',
    claimedAmount: Number(c.claimed_amount ?? 0),
    approvedAmount: Number(c.approved_amount ?? c.claimed_amount ?? 0),
    payoutPayMonth: Number(c.payout_pay_month),
    hasReceipt: Boolean(c.has_receipt || c.receipt_object_key),
    receiptObjectKey: String(c.receipt_object_key || ''),
    status: (String(c.status).toUpperCase() as ReimbursementRecord['status']) || 'APPROVED',
  }
}

export default function PayrollInputsReimbursementPage() {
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
  const [records, setRecords] = useState<ReimbursementRecord[]>([])
  const [driverOptions, setDriverOptions] = useState<DriverOption[]>([])

  const [showModal, setShowModal] = useState(false)
  const [editingId, setEditingId] = useState<number | null>(null)
  const [receiptPreview, setReceiptPreview] = useState<{
    claimCode: string
    url: string
    contentType: string
  } | null>(null)
  const [form, setForm] = useState({
    driverId: '',
    expenseType: 'TOLL',
    billDate: getTodayIst(),
    claimedAmount: 500,
    approvedAmount: 500,
    payoutMonth: getTodayIst().slice(0, 7),
    status: 'APPROVED' as ReimbursementRecord['status'],
  })

  const fetchClaims = useCallback(async () => {
    setLoading(true)
    try {
      const [clmRes, drvRes] = await Promise.all([
        apiClient.get<any[]>('/v1/admin/payroll/reimbursements'),
        apiClient.get<{ items: DriverOption[] }>('/v1/admin/payroll/salaries'),
      ])
      setRecords(Array.isArray(clmRes.data) ? clmRes.data.map(mapApiClaim) : [])
      const drvs = Array.isArray(drvRes.data?.items) ? drvRes.data.items : []
      setDriverOptions(drvs)
      setForm((prev) => ({
        ...prev,
        driverId: prev.driverId || (drvs[0] ? String(drvs[0].driver_id) : ''),
      }))
    } catch {
      showToast('Failed to load reimbursements', 'error')
      setRecords([])
    } finally {
      setLoading(false)
    }
  }, [showToast])

  useEffect(() => {
    void fetchClaims()
  }, [fetchClaims])

  const handleOpenAddModal = () => {
    setEditingId(null)
    const today = getTodayIst()
    setForm({
      driverId: driverOptions[0] ? String(driverOptions[0].driver_id) : '',
      expenseType: 'TOLL',
      billDate: today,
      claimedAmount: 500,
      approvedAmount: 500,
      payoutMonth: today.slice(0, 7),
      status: 'APPROVED',
    })
    setShowModal(true)
  }

  const handleOpenEditModal = (r: ReimbursementRecord) => {
    setEditingId(r.id)
    setForm({
      driverId: String(r.driverId),
      expenseType: r.expenseType,
      billDate: r.billDate || getTodayIst(),
      claimedAmount: r.claimedAmount,
      approvedAmount: r.approvedAmount,
      payoutMonth: formatYm(r.payoutPayMonth),
      status: r.status,
    })
    setShowModal(true)
  }

  const handleSaveClaim = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!form.driverId || submitting) return
    setSubmitting(true)
    const payload = {
      driver_id: Number(form.driverId),
      expense_type: form.expenseType,
      bill_date: form.billDate,
      claimed_amount: Number(form.claimedAmount || 0),
      approved_amount: Number(form.approvedAmount || form.claimedAmount || 0),
      payout_pay_month: Number(form.payoutMonth.replace('-', '')),
      status: form.status,
    }
    try {
      if (editingId) {
        const res = await apiClient.patch(`/v1/admin/payroll/reimbursements/${editingId}`, payload)
        const updated = mapApiClaim(res.data)
        setRecords((prev) => prev.map((x) => (x.id === editingId ? updated : x)))
        showToast(`Updated claim ${updated.claimCode}`, 'success')
      } else {
        const res = await apiClient.post('/v1/admin/payroll/reimbursements', payload)
        const created = mapApiClaim(res.data)
        setRecords((prev) => [created, ...prev])
        showToast(`Created claim ${created.claimCode}`, 'success')
      }
      setShowModal(false)
      setEditingId(null)
    } catch (err: any) {
      showToast(err?.response?.data?.detail || 'Failed to save reimbursement', 'error')
    } finally {
      setSubmitting(false)
    }
  }

  const handleDelete = async (r: ReimbursementRecord) => {
    try {
      await apiClient.delete(`/v1/admin/payroll/reimbursements/${r.id}`)
      setRecords((prev) => prev.filter((x) => x.id !== r.id))
      showToast(`Deleted claim ${r.claimCode}`, 'info')
    } catch (err: any) {
      showToast(err?.response?.data?.detail || 'Failed to delete claim', 'error')
    }
  }

  const handleQuickStatus = async (r: ReimbursementRecord, nextStatus: 'APPROVED' | 'REJECTED') => {
    try {
      const res = await apiClient.patch(`/v1/admin/payroll/reimbursements/${r.id}`, {
        status: nextStatus,
        approved_amount: nextStatus === 'APPROVED' ? (r.approvedAmount || r.claimedAmount) : 0,
      })
      const updated = mapApiClaim(res.data)
      setRecords((prev) => prev.map((x) => (x.id === r.id ? updated : x)))
      showToast(`${updated.claimCode} marked ${nextStatus}`, 'success')
    } catch (err: any) {
      showToast(err?.response?.data?.detail || 'Failed to update claim status', 'error')
    }
  }

  const handleViewReceipt = async (r: ReimbursementRecord) => {
    try {
      const res = await apiClient.get(`/v1/admin/payroll/reimbursements/${r.id}/receipt`, {
        responseType: 'blob',
      })
      const contentType = String(res.headers['content-type'] || 'application/octet-stream')
      const url = window.URL.createObjectURL(new Blob([res.data], { type: contentType }))
      setReceiptPreview({ claimCode: r.claimCode, url, contentType })
    } catch (err: any) {
      showToast(err?.response?.data?.detail || 'Receipt file not available', 'error')
    }
  }

  const closeReceiptPreview = () => {
    if (receiptPreview?.url) {
      window.URL.revokeObjectURL(receiptPreview.url)
    }
    setReceiptPreview(null)
  }

  const filteredList = useMemo(() => {
    const q = search.trim().toLowerCase()
    return records.filter((r) => {
      if (selectedBranch !== 'All' && String(r.branchId ?? '') !== selectedBranch) return false
      if (selectedCategory !== 'All' && String(r.categoryId ?? '') !== selectedCategory) return false
      if (q) {
        return (
          r.name.toLowerCase().includes(q) ||
          r.empCode.toLowerCase().includes(q) ||
          r.claimCode.toLowerCase().includes(q) ||
          r.expenseType.toLowerCase().includes(q)
        )
      }
      return true
    })
  }, [records, selectedBranch, selectedCategory, search])

  return (
    <div className="flex-1 flex flex-col min-h-[calc(100vh-3.75rem)] bg-white font-['Inter',sans-serif]">
      <PageTopBar
        breadcrumbs={['Payroll', 'Payroll Inputs', 'Reimbursement']}
        countText={
          <>
            Showing <strong className="text-slate-800">{filteredList.length}</strong> claims
          </>
        }
        onRefresh={() => void fetchClaims()}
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
              <span>Add Claim</span>
            </button>
          ) : undefined
        }
      />

      <PageHelpBanner isOpen={showHelp}>
        Manage driver expense reimbursements (Toll, Parking, Fuel, Other). Claims with status <strong>APPROVED</strong> are automatically included in the target payout month and marked <strong>PAID</strong> when the payroll run is locked.
      </PageHelpBanner>

      <PageFilterBar
        search={search}
        onSearchChange={setSearch}
        searchPlaceholder="Search claim code, driver, expense..."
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
                <th className="py-3 px-4 w-32 border-r border-slate-300/80">Claim ID</th>
                <th className="py-3 px-4 w-28 border-r border-slate-300/80">Driver ID</th>
                <th className="py-3 px-4 border-r border-slate-300/80">Name</th>
                <th className="py-3 px-4 w-28 border-r border-slate-300/80">Expense</th>
                <th className="py-3 px-4 w-28 border-r border-slate-300/80">Bill Date</th>
                <th className="py-3 px-4 text-right w-28 border-r border-slate-300/80">Claimed</th>
                <th className="py-3 px-4 text-right w-28 border-r border-slate-300/80">Approved</th>
                <th className="py-3 px-4 w-28 border-r border-slate-300/80">Payout</th>
                <th className="py-3 px-4 text-center w-28 border-r border-slate-300/80">Status</th>
                <th className="py-3 px-4 text-center w-72">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 text-[13px] text-slate-800">
              {loading ? (
                <tr>
                  <td colSpan={canEdit ? 10 : 9} className="py-12 text-center text-slate-500">
                    Loading reimbursements...
                  </td>
                </tr>
              ) : filteredList.length === 0 ? (
                <tr>
                  <td colSpan={canEdit ? 10 : 9} className="py-12 text-center text-slate-400">
                    No reimbursement claims found.
                  </td>
                </tr>
              ) : (
                filteredList.map((r) => (
                  <tr key={r.id} className="hover:bg-slate-50/80 transition-colors">
                    <td className="py-2.5 px-4 font-mono text-[12px] text-slate-700 border-r border-slate-200/80">
                      {r.claimCode}
                    </td>
                    <td className="py-2.5 px-4 font-mono text-[12px] text-slate-600 border-r border-slate-200/80">
                      {r.empCode}
                    </td>
                    <td className="py-2.5 px-4 font-semibold text-slate-900 border-r border-slate-200/80">
                      {r.name}
                    </td>
                    <td className="py-2.5 px-4 border-r border-slate-200/80">{r.expenseType}</td>
                    <td className="py-2.5 px-4 font-mono text-[12px] border-r border-slate-200/80">
                      {r.billDate || '—'}
                    </td>
                    <td className="py-2.5 px-4 text-right tabular-nums border-r border-slate-200/80">
                      ₹{r.claimedAmount.toLocaleString('en-IN')}
                    </td>
                    <td className="py-2.5 px-4 text-right font-semibold tabular-nums border-r border-slate-200/80">
                      ₹{r.approvedAmount.toLocaleString('en-IN')}
                    </td>
                    <td className="py-2.5 px-4 font-mono text-[12px] border-r border-slate-200/80">
                      {formatYm(r.payoutPayMonth)}
                    </td>
                    <td className="py-2.5 px-4 text-center border-r border-slate-200/80">
                      <span
                        className={`inline-flex px-2 py-0.5 text-[11px] font-semibold rounded-[5px] ${
                          r.status === 'PAID'
                            ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                            : r.status === 'APPROVED'
                            ? 'bg-blue-50 text-blue-700 border border-blue-200'
                            : r.status === 'REJECTED'
                            ? 'bg-rose-50 text-rose-700 border border-rose-200'
                            : 'bg-amber-50 text-amber-800 border border-amber-200'
                        }`}
                      >
                        {r.status}
                      </span>
                    </td>
                    <td className="py-2.5 px-4 text-center">
                      <div className="inline-flex flex-wrap items-center justify-center gap-1.5">
                        {r.hasReceipt && (
                          <button
                            type="button"
                            onClick={() => void handleViewReceipt(r)}
                            className="px-2.5 py-1 text-[12px] font-semibold rounded-[6px] bg-sky-50 text-sky-700 border border-sky-200 hover:bg-sky-100 cursor-pointer"
                          >
                            Receipt
                          </button>
                        )}
                        {canEdit && r.status !== 'PAID' && (
                          <>
                            {(r.status === 'PENDING' || r.status === 'REJECTED') && (
                              <button
                                type="button"
                                onClick={() => void handleQuickStatus(r, 'APPROVED')}
                                className="px-2.5 py-1 text-[12px] font-semibold rounded-[6px] bg-emerald-600 text-white hover:bg-emerald-700 cursor-pointer"
                              >
                                Approve
                              </button>
                            )}
                            {r.status === 'PENDING' && (
                              <button
                                type="button"
                                onClick={() => void handleQuickStatus(r, 'REJECTED')}
                                className="px-2.5 py-1 text-[12px] font-semibold rounded-[6px] bg-amber-50 text-amber-800 border border-amber-300 hover:bg-amber-100 cursor-pointer"
                              >
                                Reject
                              </button>
                            )}
                            <button
                              type="button"
                              onClick={() => handleOpenEditModal(r)}
                              className="px-2.5 py-1 text-[12px] font-semibold rounded-[6px] bg-slate-100 text-slate-700 border border-slate-300 hover:bg-slate-200 cursor-pointer"
                            >
                              Edit
                            </button>
                            <button
                              type="button"
                              onClick={() => void handleDelete(r)}
                              className="px-2.5 py-1 text-[12px] font-semibold rounded-[6px] bg-rose-50 text-rose-700 border border-rose-200 hover:bg-rose-100 cursor-pointer"
                            >
                              Delete
                            </button>
                          </>
                        )}
                        {r.status === 'PAID' && !r.hasReceipt && (
                          <span className="text-[11px] text-slate-400">Paid</span>
                        )}
                      </div>
                    </td>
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
          title={editingId ? 'Edit Reimbursement Claim' : 'Add Reimbursement Claim'}
        >
          <form onSubmit={handleSaveClaim} className="space-y-4">
            {!editingId && (
              <div>
                <label className="block text-[12px] font-medium text-slate-700 mb-1">Driver</label>
                <SearchableDriverSelect
                  drivers={driverOptions}
                  value={form.driverId}
                  onChange={(id) => setForm((p) => ({ ...p, driverId: id }))}
                  placeholder="Type driver name or initials..."
                  required
                />
              </div>
            )}
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-[12px] font-medium text-slate-700 mb-1">Expense Type</label>
                <select
                  value={form.expenseType}
                  onChange={(e) => setForm((p) => ({ ...p, expenseType: e.target.value }))}
                  className="w-full h-9 px-3 border border-slate-300 rounded-[6px] text-[13px]"
                >
                  {EXPENSE_TYPES.map((t) => (
                    <option key={t.value} value={t.value}>
                      {t.label}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-[12px] font-medium text-slate-700 mb-1">Bill Date</label>
                <DatePicker
                  value={form.billDate}
                  onChange={(v) => setForm((p) => ({ ...p, billDate: v }))}
                />
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-[12px] font-medium text-slate-700 mb-1">Claimed Amount (₹)</label>
                <input
                  type="number"
                  required
                  min={0}
                  value={form.claimedAmount}
                  onChange={(e) => {
                    const val = Number(e.target.value)
                    setForm((p) => ({ ...p, claimedAmount: val, approvedAmount: val }))
                  }}
                  className="w-full h-9 px-3 border border-slate-300 rounded-[6px] text-[13px]"
                />
              </div>
              <div>
                <label className="block text-[12px] font-medium text-slate-700 mb-1">Approved Amount (₹)</label>
                <input
                  type="number"
                  required
                  min={0}
                  value={form.approvedAmount}
                  onChange={(e) => setForm((p) => ({ ...p, approvedAmount: Number(e.target.value) }))}
                  className="w-full h-9 px-3 border border-slate-300 rounded-[6px] text-[13px]"
                />
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-[12px] font-medium text-slate-700 mb-1">Payout Month</label>
                <MonthPicker
                  value={form.payoutMonth}
                  onChange={(v) => setForm((p) => ({ ...p, payoutMonth: v }))}
                />
              </div>
              <div>
                <label className="block text-[12px] font-medium text-slate-700 mb-1">Status</label>
                <select
                  value={form.status}
                  onChange={(e) => setForm((p) => ({ ...p, status: e.target.value as ReimbursementRecord['status'] }))}
                  className="w-full h-9 px-3 border border-slate-300 rounded-[6px] text-[13px]"
                >
                  <option value="PENDING">PENDING</option>
                  <option value="APPROVED">APPROVED</option>
                  <option value="REJECTED">REJECTED</option>
                </select>
              </div>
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
                {submitting ? 'Saving...' : 'Save Claim'}
              </button>
            </div>
          </form>
        </Modal>
      )}
      {receiptPreview && (
        <Modal
          isOpen={Boolean(receiptPreview)}
          onClose={closeReceiptPreview}
          title={`Receipt — ${receiptPreview.claimCode}`}
        >
          <div className="space-y-3">
            {receiptPreview.contentType.includes('pdf') ? (
              <iframe
                src={receiptPreview.url}
                title={receiptPreview.claimCode}
                className="w-full h-[65vh] border border-slate-200 rounded-[6px]"
              />
            ) : (
              <img
                src={receiptPreview.url}
                alt={`Receipt for ${receiptPreview.claimCode}`}
                className="max-h-[65vh] w-full object-contain rounded-[6px] border border-slate-200 bg-slate-50"
              />
            )}
            <div className="flex justify-end gap-2">
              <a
                href={receiptPreview.url}
                download={`${receiptPreview.claimCode}_receipt`}
                className="h-9 px-3.5 inline-flex items-center text-[13px] font-medium text-slate-700 bg-white border border-slate-300 rounded-[6px] hover:bg-slate-50"
              >
                Download
              </a>
              <button
                type="button"
                onClick={closeReceiptPreview}
                className="h-9 px-4 text-[13px] font-semibold text-white bg-[#e11d48] hover:bg-[#be123c] rounded-[6px] cursor-pointer"
              >
                Close
              </button>
            </div>
          </div>
        </Modal>
      )}
    </div>
  )
}
