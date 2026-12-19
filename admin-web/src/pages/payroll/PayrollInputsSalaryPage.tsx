import { useCallback, useEffect, useMemo, useState } from 'react'
import { apiClient } from '../../api/client'
import { useAuth } from '../../auth/AuthContext'
import { can } from '../../auth/rbac'
import { useScopedBranchesAndCategories } from '../../hooks/useScopedBranchesAndCategories'
import { useToast } from '../../components/common/Toast'
import { PageHelpBanner } from '../../components/common/PageHelpBanner'
import { PageTopBar, PageFilterBar } from '../../components/common/PageChrome'
import { EditableNumberCell } from '../../components/common/EditableNumberCell'

interface DriverSalaryRow {
  driver_id: number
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

  const [drivers, setDrivers] = useState<DriverSalaryRow[]>([])
  const [loading, setLoading] = useState(true)
  const [search, setSearch] = useState('')
  const [showHelp, setShowHelp] = useState(false)
  const [sortField, setSortField] = useState<SortColumn | null>(null)
  const [sortDirection, setSortDirection] = useState<'asc' | 'desc'>('asc')

  const fetchSalaries = useCallback(async () => {
    setLoading(true)
    try {
      const res = await apiClient.get<{ items: DriverSalaryRow[]; total: number }>(
        '/v1/admin/payroll/salaries'
      )
      setDrivers(Array.isArray(res.data?.items) ? res.data.items : [])
    } catch {
      showToast('Failed to load driver salary packages', 'error')
      setDrivers([])
    } finally {
      setLoading(false)
    }
  }, [showToast])

  useEffect(() => {
    void fetchSalaries()
  }, [fetchSalaries])

  const handleUpdateSalaryField = async (
    driverId: number,
    field: EditableField,
    numValue: number
  ) => {
    try {
      const res = await apiClient.put<DriverSalaryRow>(
        `/v1/admin/payroll/salaries/${driverId}`,
        { [field]: numValue }
      )
      const updated = res.data
      setDrivers((prev) =>
        prev.map((d) => (d.driver_id === driverId ? updated : d))
      )
      const labelMap: Record<EditableField, string> = {
        basic: 'Basic',
        hra: 'HRA',
        convenience: 'Convenience',
        other_allowance: 'Other Allowance',
      }
      showToast(
        `Updated ${labelMap[field]} to ${formatINR(numValue)}`,
        'success'
      )
    } catch {
      showToast('Failed to update salary package', 'error')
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
          <li>Changes save immediately to PostgreSQL and sync to salary_configs.</li>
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
      />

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
                  <td colSpan={9} className="py-12 text-center text-slate-500">
                    Loading salary packages...
                  </td>
                </tr>
              ) : processedDrivers.length === 0 ? (
                <tr>
                  <td colSpan={9} className="py-12 text-center text-slate-500">
                    No drivers found for the selected filters.
                  </td>
                </tr>
              ) : (
                processedDrivers.map((d) => (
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
                    <td className="py-2.5 px-4 border-r border-slate-200/80 text-right tabular-nums">
                      {canEdit ? (
                        <EditableNumberCell
                          value={d.basic}
                          onSave={(v) => void handleUpdateSalaryField(d.driver_id, 'basic', v)}
                          prefix="₹"
                          className="justify-end"
                        />
                      ) : (
                        <span>{formatINR(d.basic)}</span>
                      )}
                    </td>
                    <td className="py-2.5 px-4 border-r border-slate-200/80 text-right tabular-nums">
                      {canEdit ? (
                        <EditableNumberCell
                          value={d.hra}
                          onSave={(v) => void handleUpdateSalaryField(d.driver_id, 'hra', v)}
                          prefix="₹"
                          className="justify-end"
                        />
                      ) : (
                        <span>{formatINR(d.hra)}</span>
                      )}
                    </td>
                    <td className="py-2.5 px-4 border-r border-slate-200/80 text-right tabular-nums">
                      {canEdit ? (
                        <EditableNumberCell
                          value={d.convenience}
                          onSave={(v) =>
                            void handleUpdateSalaryField(d.driver_id, 'convenience', v)
                          }
                          prefix="₹"
                          className="justify-end"
                        />
                      ) : (
                        <span>{formatINR(d.convenience)}</span>
                      )}
                    </td>
                    <td className="py-2.5 px-4 border-r border-slate-200/80 text-right tabular-nums">
                      {canEdit ? (
                        <EditableNumberCell
                          value={d.other_allowance}
                          onSave={(v) =>
                            void handleUpdateSalaryField(d.driver_id, 'other_allowance', v)
                          }
                          prefix="₹"
                          className="justify-end"
                        />
                      ) : (
                        <span>{formatINR(d.other_allowance)}</span>
                      )}
                    </td>
                    <td className="py-2.5 px-4 text-right font-semibold text-blue-600 tabular-nums">
                      {formatINR(d.total_package)}
                    </td>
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

export default PayrollInputsSalaryPage
