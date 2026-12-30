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

export interface OvertimeRateRecord {
  driver_id: number
  emp_code: string
  name: string
  mobile: string
  branch_id: number | null
  branch_name: string
  category_id: number | null
  category_name: string
  doj: string | null
  salary_missing: boolean
  overtime_rate: number | null
}

function formatTenureFromIso(doj: string | null): string {
  if (!doj) return '—'
  const parts = doj.split('-').map(Number)
  if (parts.length !== 3 || parts.some(isNaN)) return '—'
  const start = new Date(parts[0], parts[1] - 1, parts[2])
  const now = new Date()
  let months = (now.getFullYear() - start.getFullYear()) * 12 + (now.getMonth() - start.getMonth())
  if (now.getDate() < start.getDate()) months -= 1
  if (months < 0) months = 0
  const yrs = Math.floor(months / 12)
  const mos = months % 12
  return `${yrs} ${yrs === 1 ? 'Yr' : 'Yrs'} ${mos} ${mos === 1 ? 'Mo' : 'Mos'}`
}

export default function PayrollInputsOvertimeRatePage() {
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

  const [showHelp, setShowHelp] = useState(false)
  const [search, setSearch] = useState('')
  const [effectiveMonth, setEffectiveMonth] = useState(() => getTodayIst().slice(0, 7))
  const currentMonth = getTodayIst().slice(0, 7)
  const isPastMonth = effectiveMonth < currentMonth
  const canEdit = hasEditRole && !isPastMonth
  const [loading, setLoading] = useState(true)
  const [records, setRecords] = useState<OvertimeRateRecord[]>([])

  const fetchRates = useCallback(async () => {
    setLoading(true)
    try {
      const res = await apiClient.get<{ items: OvertimeRateRecord[]; total: number }>(
        '/v1/admin/payroll/overtime-rates',
        { params: { effective_from: effectiveMonth } }
      )
      setRecords(Array.isArray(res.data?.items) ? res.data.items : [])
    } catch (err: any) {
      showToast(err?.response?.data?.detail || 'Failed to load overtime rates', 'error')
      setRecords([])
    } finally {
      setLoading(false)
    }
  }, [effectiveMonth, showToast])

  useEffect(() => {
    void fetchRates()
  }, [fetchRates])

  const filteredRecords = useMemo(() => {
    const q = search.trim().toLowerCase()
    return records.filter((r) => {
      if (selectedBranch !== 'All' && String(r.branch_id ?? '') !== selectedBranch) {
        return false
      }
      if (selectedCategory !== 'All' && String(r.category_id ?? '') !== selectedCategory) {
        return false
      }
      if (q) {
        const tenure = formatTenureFromIso(r.doj).toLowerCase()
        return (
          r.name.toLowerCase().includes(q) ||
          r.emp_code.toLowerCase().includes(q) ||
          r.mobile.toLowerCase().includes(q) ||
          tenure.includes(q)
        )
      }
      return true
    })
  }, [records, search, selectedBranch, selectedCategory])

  const handleUpdateRate = async (driverId: number, nextRate: number) => {
    try {
      const res = await apiClient.put<OvertimeRateRecord>(
        `/v1/admin/payroll/overtime-rates/${driverId}`,
        { overtime_rate: nextRate, effective_from: effectiveMonth }
      )
      setRecords((prev) =>
        prev.map((r) => (r.driver_id === driverId ? res.data : r))
      )
      showToast(`Updated Over Time Rate to ₹${nextRate}/hr (effective ${effectiveMonth})`, 'success')
    } catch (err: any) {
      showToast(err?.response?.data?.detail || 'Failed to update Over Time Rate', 'error')
    }
  }

  return (
    <div className="flex-1 flex flex-col min-h-[calc(100vh-3.75rem)] bg-white font-['Inter',sans-serif]">
      <PageTopBar
        breadcrumbs={['Payroll', 'Payroll Inputs', 'Over Time']}
        countText={
          <>
            Showing <strong className="text-slate-800">{filteredRecords.length}</strong> drivers
          </>
        }
        onRefresh={() => void fetchRates()}
        refreshing={loading}
        showHelp={showHelp}
        onToggleHelp={() => setShowHelp((prev) => !prev)}
      />

      <PageHelpBanner isOpen={showHelp} onClose={() => setShowHelp(false)}>
        On the <strong className="font-semibold text-slate-800">Over Time</strong> page, review and configure hourly overtime compensation rates for each active chauffeur. Drivers without a configured salary package show <strong className="text-slate-800">Salary package missing</strong> and must have their salary configured first. Double-click any rate to update it.
      </PageHelpBanner>

      <PageFilterBar
        search={search}
        onSearchChange={setSearch}
        searchPlaceholder="Search driver ID, name, mobile..."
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
            <MonthPicker value={effectiveMonth} onChange={setEffectiveMonth} />
          </div>
          {isPastMonth && (
            <span className="px-2.5 py-1 text-[11px] font-medium rounded-[5px] bg-amber-50 text-amber-800 border border-amber-200 whitespace-nowrap">
              Past month (read-only)
            </span>
          )}
        </div>
      </PageFilterBar>

      <div className="flex-1 flex flex-col bg-white overflow-hidden">
        <div className="flex-1 overflow-auto">
          <table className="w-full text-left border-collapse min-w-[820px]">
            <thead>
              <tr className="bg-[#eef2f6] border-b border-slate-300 text-[12px] font-semibold text-slate-700 select-none sticky top-0 z-20">
                <th className="bg-[#eef2f6] py-3 px-4 w-16 text-center text-slate-600 border-r border-slate-300/80">
                  #
                </th>
                <th className="bg-[#eef2f6] py-3 px-4 w-32 border-r border-slate-300/80">
                  Driver ID
                </th>
                <th className="bg-[#eef2f6] py-3 px-4 border-r border-slate-300/80">
                  Name
                </th>
                <th className="bg-[#eef2f6] py-3 px-4 border-r border-slate-300/80">
                  Branch
                </th>
                <th className="bg-[#eef2f6] py-3 px-4 border-r border-slate-300/80">
                  Category
                </th>
                <th className="bg-[#eef2f6] py-3 px-4 w-44 border-r border-slate-300/80">
                  Working Years/Months
                </th>
                <th className="bg-[#eef2f6] py-3 px-4 text-right w-48">
                  Over Time Rate
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 text-[13px] text-slate-800">
              {loading ? (
                <tr>
                  <td colSpan={7} className="py-12 text-center text-slate-500">
                    Loading overtime rates...
                  </td>
                </tr>
              ) : filteredRecords.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-12 text-center text-slate-400">
                    No drivers found matching the selected filters.
                  </td>
                </tr>
              ) : (
                filteredRecords.map((r, idx) => (
                  <tr key={r.driver_id} className="hover:bg-slate-50/80 transition-colors">
                    <td className="py-2.5 px-4 text-center text-slate-500 border-r border-slate-200/80">
                      {idx + 1}
                    </td>
                    <td className="py-2.5 px-4 font-mono text-[12px] text-slate-600 border-r border-slate-200/80">
                      {r.emp_code}
                    </td>
                    <td className="py-2.5 px-4 font-semibold text-slate-900 border-r border-slate-200/80">
                      {r.name}
                    </td>
                    <td className="py-2.5 px-4 text-slate-600 border-r border-slate-200/80">
                      {r.branch_name || '—'}
                    </td>
                    <td className="py-2.5 px-4 text-slate-600 border-r border-slate-200/80">
                      {r.category_name || '—'}
                    </td>
                    <td className="py-2.5 px-4 text-slate-700 border-r border-slate-200/80">
                      {formatTenureFromIso(r.doj)}
                    </td>
                    {r.salary_missing ? (
                      <td className="py-2.5 px-4 text-right">
                        <span className="inline-flex px-2 py-0.5 text-[11px] font-medium rounded-[6px] bg-amber-50 text-amber-800 border border-amber-200">
                          Salary package missing
                        </span>
                      </td>
                    ) : canEdit ? (
                      <EditableNumberCell
                        value={r.overtime_rate ?? 0}
                        onSave={(nextRate) => void handleUpdateRate(r.driver_id, nextRate)}
                        prefix="₹"
                        suffix="/hr"
                        allowDecimal
                        title="Double-click to edit Over Time Rate"
                      />
                    ) : (
                      <td className="py-2.5 px-4 text-right tabular-nums">
                        ₹{Number(r.overtime_rate ?? 0).toLocaleString('en-IN')}/hr
                      </td>
                    )}
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
