import { useCallback, useEffect, useMemo, useState } from 'react'
import { apiClient } from '../../api/client'
import { useAuth } from '../../auth/AuthContext'
import { can } from '../../auth/rbac'
import { useScopedBranchesAndCategories } from '../../hooks/useScopedBranchesAndCategories'
import { useToast } from '../../components/common/Toast'
import { PageHelpBanner } from '../../components/common/PageHelpBanner'
import { PageTopBar, PageFilterBar } from '../../components/common/PageChrome'
import { EditableNumberCell } from '../../components/common/EditableNumberCell'
import { MonthPicker } from '../../components/common/UnifiedCalendars'
import { getTodayIst } from '../../utils/dateUtils'

interface DriverSalaryRow {
  driver_id: number
  wage_type: 'monthly' | 'daily'
  emp_code: string
  name: string
  mobile: string
  branch_id: number | null
  branch_name: string
  category_id: number | null
  category_name: string
  basic: number
  hra: number
  convenience: number
  other_allowance: number
  total_package: number
}

type EditableField = 'basic' | 'hra' | 'convenience' | 'other_allowance'
type PendingDriverEdits = Partial<Record<EditableField, number>> & { wage_type?: 'monthly' | 'daily' }
type SortColumn =
  | 'emp_code'
  | 'name'
  | 'basic'
  | 'hra'
  | 'convenience'
  | 'other_allowance'
  | 'total_package'

function formatINR(value: number): string {
  return `₹${Number(value || 0).toLocaleString('en-IN')}`
}

export function PayrollInputsSalaryPage() {
  const { user } = useAuth()
  const { showToast } = useToast()
  const hasEditRole = can(user, 'edit', 'payroll')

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

  const [drivers, setDrivers] = useState<DriverSalaryRow[]>([])
  const [pendingEdits, setPendingEdits] = useState<Record<number, PendingDriverEdits>>({})
  const [showConfirmModal, setShowConfirmModal] = useState(false)
  const [isSaving, setIsSaving] = useState(false)
  const [loading, setLoading] = useState(true)
  const [search, setSearch] = useState('')
  const [effectiveMonth, setEffectiveMonth] = useState(() => getTodayIst().slice(0, 7))
  const currentMonth = getTodayIst().slice(0, 7)
  const isPastMonth = effectiveMonth < currentMonth
  const canEdit = hasEditRole && !isPastMonth
  const [showHelp, setShowHelp] = useState(false)
  const [sortField, setSortField] = useState<SortColumn | null>(null)
  const [sortDirection, setSortDirection] = useState<'asc' | 'desc'>('asc')

  const fetchSalaries = useCallback(async () => {
    setLoading(true)
    try {
      const res = await apiClient.get<{ items: DriverSalaryRow[]; total: number }>(
        '/v1/admin/payroll/salaries',
        { params: { effective_from: effectiveMonth } }
      )
      setDrivers(Array.isArray(res.data?.items) ? res.data.items : [])
      setPendingEdits({})
    } catch {
      showToast('Failed to load driver salary packages', 'error')
      setDrivers([])
    } finally {
      setLoading(false)
    }
  }, [effectiveMonth, showToast])

  useEffect(() => {
    void fetchSalaries()
  }, [fetchSalaries])

  const handleMonthChange = (nextMonth: string) => {
    if (nextMonth === effectiveMonth) return
    if (Object.keys(pendingEdits).length > 0) {
      const ok = window.confirm('You have unsaved salary changes. Discard them and switch month?')
      if (!ok) return
    }
    setPendingEdits({})
    setEffectiveMonth(nextMonth)
  }

  const stageSalaryField = (driverId: number, field: EditableField, numValue: number) => {
    const orig = drivers.find((d) => d.driver_id === driverId)
    if (!orig) return
    setPendingEdits((prev) => {
      const nextDriverEdits = { ...(prev[driverId] || {}) }
      if (Number(orig[field]) === Number(numValue)) {
        delete nextDriverEdits[field]
      } else {
        nextDriverEdits[field] = numValue
      }
      const next = { ...prev }
      if (Object.keys(nextDriverEdits).length === 0) {
        delete next[driverId]
      } else {
        next[driverId] = nextDriverEdits
      }
      return next
    })
  }

  const stageWageType = (driverId: number, wageType: 'monthly' | 'daily') => {
    const orig = drivers.find((d) => d.driver_id === driverId)
    if (!orig) return
    setPendingEdits((prev) => {
      const nextDriverEdits = { ...(prev[driverId] || {}) }
      if ((orig.wage_type || 'monthly') === wageType) {
        delete nextDriverEdits.wage_type
      } else {
        nextDriverEdits.wage_type = wageType
      }
      const next = { ...prev }
      if (Object.keys(nextDriverEdits).length === 0) {
        delete next[driverId]
      } else {
        next[driverId] = nextDriverEdits
      }
      return next
    })
  }

  const pendingChangesList = useMemo(() => {
    return Object.entries(pendingEdits)
      .map(([idStr, edits]) => {
        const orig = drivers.find((d) => d.driver_id === Number(idStr))
        if (!orig) return null
        const basic = edits.basic ?? orig.basic
        const hra = edits.hra ?? orig.hra
        const convenience = edits.convenience ?? orig.convenience
        const other_allowance = edits.other_allowance ?? orig.other_allowance
        return {
          driver_id: orig.driver_id,
          emp_code: orig.emp_code,
          name: orig.name,
          orig,
          edits,
          newTotal: basic + hra + convenience + other_allowance,
        }
      })
      .filter((x): x is NonNullable<typeof x> => x !== null)
  }, [pendingEdits, drivers])

  const handleConfirmSaveAll = async () => {
    if (pendingChangesList.length === 0 || isSaving) return
    setIsSaving(true)
    const updatedMap = new Map<number, DriverSalaryRow>()
    const failed: string[] = []

    for (const item of pendingChangesList) {
      try {
        const res = await apiClient.put<DriverSalaryRow>(
          `/v1/admin/payroll/salaries/${item.driver_id}`,
          { ...item.edits, effective_from: effectiveMonth }
        )
        updatedMap.set(item.driver_id, res.data)
      } catch (err: any) {
        failed.push(`${item.name}: ${err?.response?.data?.detail || 'Save failed'}`)
      }
    }

    if (updatedMap.size > 0) {
      setDrivers((prev) =>
        prev.map((d) => updatedMap.get(d.driver_id) || d)
      )
      setPendingEdits((prev) => {
        const next = { ...prev }
        updatedMap.forEach((_, id) => delete next[id])
        return next
      })
    }

    setIsSaving(false)
    setShowConfirmModal(false)

    if (failed.length > 0) {
      showToast(failed[0], 'error')
    } else {
      showToast(
        `Saved salary updates for ${updatedMap.size} driver(s) (effective ${effectiveMonth})`,
        'success'
      )
    }
  }

  const processedDrivers = useMemo(() => {
    const q = search.trim().toLowerCase()
    const filtered = drivers.filter((d) => {
      if (selectedBranch !== 'All' && String(d.branch_id ?? '') !== selectedBranch) {
        return false
      }
      if (selectedCategory !== 'All' && String(d.category_id ?? '') !== selectedCategory) {
        return false
      }
      if (q) {
        const match =
          d.name.toLowerCase().includes(q) ||
          d.emp_code.toLowerCase().includes(q) ||
          d.mobile.toLowerCase().includes(q) ||
          d.category_name.toLowerCase().includes(q)
        if (!match) return false
      }
      return true
    })

    if (!sortField) return filtered
    return [...filtered].sort((a, b) => {
      const valA = a[sortField]
      const valB = b[sortField]
      if (typeof valA === 'number' && typeof valB === 'number') {
        return sortDirection === 'asc' ? valA - valB : valB - valA
      }
      const comp = String(valA).localeCompare(String(valB))
      return sortDirection === 'asc' ? comp : -comp
    })
  }, [drivers, selectedBranch, selectedCategory, search, sortField, sortDirection])

  const handleSort = (field: SortColumn) => {
    if (sortField === field) {
      setSortDirection((prev) => (prev === 'asc' ? 'desc' : 'asc'))
    } else {
      setSortField(field)
      setSortDirection('asc')
    }
  }

  const renderSortIcon = (field: SortColumn) => (
    <span className="material-symbols-outlined text-[12px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-600">
      {sortField === field && sortDirection === 'desc' ? 'arrow_downward' : 'arrow_upward'}
    </span>
  )

  return (
    <div className="flex-1 flex flex-col min-h-[calc(100vh-3.75rem)] bg-white font-['Inter',sans-serif]">
      <PageTopBar
        breadcrumbs={['Payroll', 'Payroll Inputs', 'Salary']}
        countText={
          <>
            Showing <strong className="text-slate-800">{processedDrivers.length}</strong> drivers
          </>
        }
        onRefresh={() => void fetchSalaries()}
        refreshing={loading}
        showHelp={showHelp}
        onToggleHelp={() => setShowHelp((prev) => !prev)}
        actions={
          canEdit && pendingChangesList.length > 0 ? (
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setPendingEdits({})}
                className="h-9 px-3 text-[13px] font-medium text-slate-700 bg-white border border-slate-300 hover:bg-slate-50 rounded-[6px] transition-colors cursor-pointer"
              >
                Discard
              </button>
              <button
                type="button"
                onClick={() => setShowConfirmModal(true)}
                className="h-9 px-4 text-[13px] font-semibold text-white bg-[#e11d48] hover:bg-[#be123c] rounded-[6px] transition-colors cursor-pointer"
              >
                Save Changes ({pendingChangesList.length})
              </button>
            </div>
          ) : undefined
        }
      />

      <PageHelpBanner isOpen={showHelp}>
        <p className="font-semibold text-slate-800 mb-1">Driver Salary Packages</p>
        <p className="mb-1.5">
          Configure each chauffeur&apos;s monthly salary structure (Basic, HRA, Convenience, Other
          Allowance). Total Package is computed automatically. Double-click any amount cell to
          edit.
        </p>
        <ul className="list-disc pl-4 space-y-0.5 text-slate-600">
          <li>
            Single source of truth: drivers, branches, and ride categories come directly from
            Master.
          </li>
          <li>Branch and Ride Category filters follow your RBAC scope automatically.</li>
          <li>Edits are staged locally until you click Save Changes and confirm in the modal.</li>
        </ul>
      </PageHelpBanner>

      <PageFilterBar
        search={search}
        onSearchChange={setSearch}
        searchPlaceholder="Search driver name, ID, mobile..."
        branches={branches}
        selectedBranch={selectedBranch}
        onBranchChange={setSelectedBranch}
        isBranchLocked={isBranchLocked}
        categories={filteredCategories}
        selectedCategory={selectedCategory}
        onCategoryChange={setSelectedCategory}
        isCategoryLocked={isCategoryLocked}
      >
        <div className="flex items-center gap-2">
          <span className="text-[12px] font-medium text-slate-600 whitespace-nowrap">Effective from:</span>
          <div className="w-40">
            <MonthPicker value={effectiveMonth} onChange={handleMonthChange} />
          </div>
          {isPastMonth && (
            <span className="px-2.5 py-1 text-[11px] font-medium rounded-[5px] bg-amber-50 text-amber-800 border border-amber-200 whitespace-nowrap">
              Past month (read-only)
            </span>
          )}
        </div>
      </PageFilterBar>

      {/* Full-Width Edge-to-Edge Table */}
      <div className="flex-1 flex flex-col bg-white overflow-hidden">
        <div className="flex-1 overflow-auto">
          <table className="w-full text-left border-collapse min-w-[960px]">
            <thead>
              <tr className="bg-[#eef2f6] border-b border-slate-300 text-[12px] font-semibold text-slate-700 select-none sticky top-0 z-20">
                <th
                  onClick={() => handleSort('emp_code')}
                  className="bg-[#eef2f6] py-3 px-4 w-32 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group"
                >
                  <div className="flex items-center justify-between gap-1">
                    <span>Driver ID</span>
                    {renderSortIcon('emp_code')}
                  </div>
                </th>

                <th
                  onClick={() => handleSort('name')}
                  className="bg-[#eef2f6] py-3 px-4 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group"
                >
                  <div className="flex items-center justify-between gap-1">
                    <span>Name</span>
                    {renderSortIcon('name')}
                  </div>
                </th>

                <th className="bg-[#eef2f6] py-3 px-4 border-r border-slate-300/80">
                  <span>Branch</span>
                </th>

                <th className="bg-[#eef2f6] py-3 px-4 border-r border-slate-300/80">
                  <span>Category</span>
                </th>

                <th className="bg-[#eef2f6] py-3 px-4 w-28 border-r border-slate-300/80">
                  <span>Wage Type</span>
                </th>

                <th
                  onClick={() => handleSort('basic')}
                  className="bg-[#eef2f6] py-3 px-4 text-right w-32 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group"
                >
                  <div className="flex items-center justify-end gap-1">
                    <span>Basic</span>
                    {renderSortIcon('basic')}
                  </div>
                </th>

                <th
                  onClick={() => handleSort('hra')}
                  className="bg-[#eef2f6] py-3 px-4 text-right w-32 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group"
                >
                  <div className="flex items-center justify-end gap-1">
                    <span>HRA</span>
                    {renderSortIcon('hra')}
                  </div>
                </th>

                <th
                  onClick={() => handleSort('convenience')}
                  className="bg-[#eef2f6] py-3 px-4 text-right w-36 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group"
                >
                  <div className="flex items-center justify-end gap-1">
                    <span>Convenience</span>
                    {renderSortIcon('convenience')}
                  </div>
                </th>

                <th
                  onClick={() => handleSort('other_allowance')}
                  className="bg-[#eef2f6] py-3 px-4 text-right w-40 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group"
                >
                  <div className="flex items-center justify-end gap-1">
                    <span>Other Allowance</span>
                    {renderSortIcon('other_allowance')}
                  </div>
                </th>

                <th
                  onClick={() => handleSort('total_package')}
                  className="bg-[#eef2f6] py-3 px-4 text-right w-36 cursor-pointer hover:bg-[#e4ebf3] transition-colors group"
                >
                  <div className="flex items-center justify-end gap-1">
                    <span>Total</span>
                    {renderSortIcon('total_package')}
                  </div>
                </th>
              </tr>
            </thead>

            <tbody className="divide-y divide-slate-200 text-[13px] text-slate-800">
              {loading ? (
                <tr>
                  <td colSpan={10} className="py-12 text-center text-slate-500">
                    Loading salary packages...
                  </td>
                </tr>
              ) : processedDrivers.length === 0 ? (
                <tr>
                  <td colSpan={10} className="py-12 text-center text-slate-500">
                    No drivers found for the selected filters.
                  </td>
                </tr>
              ) : (
                processedDrivers.map((d) => {
                  const edits = pendingEdits[d.driver_id] || {}
                  const dispWageType: 'monthly' | 'daily' = edits.wage_type ?? (d.wage_type || 'monthly')
                  const dispBasic = edits.basic ?? d.basic
                  const dispHra = edits.hra ?? d.hra
                  const dispConv = edits.convenience ?? d.convenience
                  const dispOther = edits.other_allowance ?? d.other_allowance
                  const dispTotal = dispBasic + dispHra + dispConv + dispOther

                  return (
                  <tr key={d.driver_id} className="hover:bg-slate-50/80 transition-colors">
                    <td className="py-2.5 px-4 border-r border-slate-200/80 font-mono text-[12px] text-slate-600">
                      {d.emp_code}
                    </td>
                    <td className="py-2.5 px-4 border-r border-slate-200/80 font-semibold text-slate-900">
                      {d.name}
                    </td>
                    <td className="py-2.5 px-4 border-r border-slate-200/80 text-slate-600">
                      {d.branch_name || '—'}
                    </td>
                    <td className="py-2.5 px-4 border-r border-slate-200/80 text-slate-600">
                      {d.category_name || '—'}
                    </td>
                    <td className={`py-2.5 px-3 border-r border-slate-200/80 ${edits.wage_type !== undefined ? 'bg-amber-50/80' : ''}`}>
                      {canEdit ? (
                        <select
                          aria-label={`Wage type for ${d.name}`}
                          value={dispWageType}
                          onChange={(e) => stageWageType(d.driver_id, e.target.value as 'monthly' | 'daily')}
                          className="h-8 px-2 text-[12px] bg-white border border-slate-300 rounded-[5px] text-slate-800 focus:outline-none focus:border-slate-500"
                        >
                          <option value="monthly">Monthly</option>
                          <option value="daily">Daily</option>
                        </select>
                      ) : (
                        <span className="capitalize">{dispWageType}</span>
                      )}
                    </td>
                    <td className={`py-2.5 px-4 border-r border-slate-200/80 text-right tabular-nums ${edits.basic !== undefined ? 'bg-amber-50/80' : ''}`}>
                      {canEdit ? (
                        <EditableNumberCell
                          value={dispBasic}
                          onSave={(v) => stageSalaryField(d.driver_id, 'basic', v)}
                          prefix="₹"
                          className="justify-end"
                        />
                      ) : (
                        <span>{formatINR(dispBasic)}</span>
                      )}
                    </td>
                    <td className={`py-2.5 px-4 border-r border-slate-200/80 text-right tabular-nums ${edits.hra !== undefined ? 'bg-amber-50/80' : ''}`}>
                      {canEdit ? (
                        <EditableNumberCell
                          value={dispHra}
                          onSave={(v) => stageSalaryField(d.driver_id, 'hra', v)}
                          prefix="₹"
                          className="justify-end"
                        />
                      ) : (
                        <span>{formatINR(dispHra)}</span>
                      )}
                    </td>
                    <td className={`py-2.5 px-4 border-r border-slate-200/80 text-right tabular-nums ${edits.convenience !== undefined ? 'bg-amber-50/80' : ''}`}>
                      {canEdit ? (
                        <EditableNumberCell
                          value={dispConv}
                          onSave={(v) => stageSalaryField(d.driver_id, 'convenience', v)}
                          prefix="₹"
                          className="justify-end"
                        />
                      ) : (
                        <span>{formatINR(dispConv)}</span>
                      )}
                    </td>
                    <td className={`py-2.5 px-4 border-r border-slate-200/80 text-right tabular-nums ${edits.other_allowance !== undefined ? 'bg-amber-50/80' : ''}`}>
                      {canEdit ? (
                        <EditableNumberCell
                          value={dispOther}
                          onSave={(v) => stageSalaryField(d.driver_id, 'other_allowance', v)}
                          prefix="₹"
                          className="justify-end"
                        />
                      ) : (
                        <span>{formatINR(dispOther)}</span>
                      )}
                    </td>
                    <td className="py-2.5 px-4 text-right font-semibold text-blue-600 tabular-nums">
                      {formatINR(dispTotal)}
                    </td>
                  </tr>
                  )
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Confirmation Modal */}
      {showConfirmModal && (
        <div className="fixed inset-0 bg-slate-900/40 z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-[8px] border border-slate-200 shadow-xl w-full max-w-lg overflow-hidden">
            <div className="px-5 py-3.5 border-b border-slate-200 flex items-center justify-between">
              <h3 className="text-[15px] font-semibold text-slate-900">
                Confirm Salary Changes (Effective {effectiveMonth})
              </h3>
              <button
                type="button"
                onClick={() => setShowConfirmModal(false)}
                className="text-slate-400 hover:text-slate-600 cursor-pointer"
              >
                <span className="material-symbols-outlined text-[18px]">close</span>
              </button>
            </div>
            <div className="p-5 max-h-[60vh] overflow-auto space-y-3 text-[13px]">
              <p className="text-slate-600">
                Review the pending salary updates below. Changes will take effect from{' '}
                <strong className="text-slate-900">{effectiveMonth}</strong>:
              </p>
              <div className="divide-y divide-slate-200 border border-slate-200 rounded-[6px]">
                {pendingChangesList.map((item) => (
                  <div key={item.driver_id} className="p-3 space-y-1">
                    <div className="flex items-center justify-between font-semibold text-slate-900">
                      <span>
                        {item.name} <span className="font-mono text-xs text-slate-500">({item.emp_code})</span>
                      </span>
                      <span className="text-blue-600 text-xs">
                        Total: {formatINR(item.orig.total_package)} → {formatINR(item.newTotal)}
                      </span>
                    </div>
                    <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-600">
                      {item.edits.basic !== undefined && (
                        <span>Basic: {formatINR(item.orig.basic)} → <strong className="text-slate-900">{formatINR(item.edits.basic)}</strong></span>
                      )}
                      {item.edits.hra !== undefined && (
                        <span>HRA: {formatINR(item.orig.hra)} → <strong className="text-slate-900">{formatINR(item.edits.hra)}</strong></span>
                      )}
                      {item.edits.convenience !== undefined && (
                        <span>Conv: {formatINR(item.orig.convenience)} → <strong className="text-slate-900">{formatINR(item.edits.convenience)}</strong></span>
                      )}
                      {item.edits.other_allowance !== undefined && (
                        <span>Other: {formatINR(item.orig.other_allowance)} → <strong className="text-slate-900">{formatINR(item.edits.other_allowance)}</strong></span>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>
            <div className="px-5 py-3 bg-slate-50 border-t border-slate-200 flex items-center justify-end gap-2">
              <button
                type="button"
                onClick={() => setShowConfirmModal(false)}
                className="h-9 px-3.5 text-[13px] font-medium text-slate-700 bg-white border border-slate-300 rounded-[6px] hover:bg-slate-50 cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={isSaving}
                onClick={() => void handleConfirmSaveAll()}
                className="h-9 px-4 text-[13px] font-semibold text-white bg-[#e11d48] hover:bg-[#be123c] rounded-[6px] disabled:opacity-50 cursor-pointer"
              >
                {isSaving ? 'Saving...' : 'Confirm & Save'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

export default PayrollInputsSalaryPage
