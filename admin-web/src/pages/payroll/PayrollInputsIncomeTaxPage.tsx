import { useCallback, useEffect, useMemo, useState } from 'react'
import { apiClient } from '../../api/client'
import { useAuth } from '../../auth/AuthContext'
import { can } from '../../auth/rbac'
import { useScopedBranchesAndCategories } from '../../hooks/useScopedBranchesAndCategories'
import { useToast } from '../../components/common/Toast'
import { PageHelpBanner } from '../../components/common/PageHelpBanner'
import { PageTopBar, PageFilterBar } from '../../components/common/PageChrome'

export type DeductionBase = 'Gross' | 'Net' | 'Basic'
export type PtOperator = 'Greater than' | 'Less than' | 'Equal to'
export type PtGender = 'Male' | 'Female'

export interface PtSlabConfig {
  operator: PtOperator
  threshold: number
  rate: number
  gender: PtGender
}

export interface TaxRegimeRow {
  id: number
  branch_id: number | null
  branch_name: string
  branch_state: string
  regime: string
  pf: { rate: number; base: DeductionBase }
  esic: { rate: number; base: DeductionBase }
  pt: PtSlabConfig
  custom_cols: Record<string, { rate: number; base: DeductionBase }>
  version: number
}

export interface CustomColumn {
  id: string
  title: string
  defaultRate: number
  defaultBase: DeductionBase
}

export default function PayrollInputsIncomeTaxPage() {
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

  const [search, setSearch] = useState('')
  const [showHelp, setShowHelp] = useState(false)
  const [loading, setLoading] = useState(true)
  const [rows, setRows] = useState<TaxRegimeRow[]>([])

  const [pfHeader, setPfHeader] = useState('PF (Provident Fund)')
  const [esicHeader, setEsicHeader] = useState('ESIC')
  const [ptHeader, setPtHeader] = useState('PT (Professional Tax)')
  const [customColumns, setCustomColumns] = useState<CustomColumn[]>([])

  // Add Column modal
  const [showAddColModal, setShowAddColModal] = useState(false)
  const [newColTitle, setNewColTitle] = useState('')
  const [newColRate, setNewColRate] = useState(1)
  const [newColBase, setNewColBase] = useState<DeductionBase>('Gross')

  const fetchRules = useCallback(async () => {
    setLoading(true)
    try {
      const res = await apiClient.get<{
        settings: {
          pf_header: string
          esic_header: string
          pt_header: string
          custom_columns: CustomColumn[]
        }
        items: TaxRegimeRow[]
      }>('/v1/admin/payroll/tax-rules')
      if (res.data?.settings) {
        setPfHeader(res.data.settings.pf_header || 'PF (Provident Fund)')
        setEsicHeader(res.data.settings.esic_header || 'ESIC')
        setPtHeader(res.data.settings.pt_header || 'PT (Professional Tax)')
        setCustomColumns(
          Array.isArray(res.data.settings.custom_columns) ? res.data.settings.custom_columns : []
        )
      }
      setRows(Array.isArray(res.data?.items) ? res.data.items : [])
    } catch {
      showToast('Failed to load statutory / income tax rules', 'error')
      setRows([])
    } finally {
      setLoading(false)
    }
  }, [showToast])

  useEffect(() => {
    void fetchRules()
  }, [fetchRules])

  const saveRowUpdate = async (row: TaxRegimeRow, patch: Partial<TaxRegimeRow>) => {
    const nextRow = { ...row, ...patch }
    setRows((prev) => prev.map((r) => (r.id === row.id ? nextRow : r)))
    try {
      const res = await apiClient.patch<TaxRegimeRow>(`/v1/admin/payroll/tax-rules/${row.id}`, {
        ...patch,
        version: row.version,
      })
      setRows((prev) => prev.map((r) => (r.id === row.id ? res.data : r)))
    } catch (err: any) {
      if (err?.response?.status === 409) {
        showToast(err.response.data?.detail || 'Conflict detected; reloading latest rules', 'error')
        void fetchRules()
      } else {
        showToast(err?.response?.data?.detail || 'Failed to save rule update', 'error')
      }
    }
  }

  const handleAddBranchRow = async () => {
    const firstBranch =
      selectedBranch !== 'All'
        ? branches.find((b) => String(b.id) === selectedBranch)
        : branches[0]
    try {
      const res = await apiClient.post<TaxRegimeRow>('/v1/admin/payroll/tax-rules', {
        branch_id: firstBranch?.id ?? null,
        branch_state: firstBranch ? firstBranch.name : 'New Branch / State',
      })
      setRows((prev) => [...prev, res.data])
      showToast('Added statutory rule row', 'success')
    } catch (err: any) {
      showToast(err?.response?.data?.detail || 'Failed to add row', 'error')
    }
  }

  const handleDeleteRow = async (row: TaxRegimeRow) => {
    if (!window.confirm(`Remove statutory rule for ${row.branch_state}?`)) return
    try {
      await apiClient.delete(`/v1/admin/payroll/tax-rules/${row.id}`)
      setRows((prev) => prev.filter((r) => r.id !== row.id))
      showToast(`Removed ${row.branch_state}`, 'info')
    } catch (err: any) {
      showToast(err?.response?.data?.detail || 'Failed to delete rule', 'error')
    }
  }

  const handleAddCustomColumn = async (e: React.FormEvent) => {
    e.preventDefault()
    const title = newColTitle.trim()
    if (!title) return
    const nextCols = [
      ...customColumns,
      { id: `col-${Date.now()}`, title, defaultRate: newColRate, defaultBase: newColBase },
    ]
    try {
      await apiClient.post('/v1/admin/payroll/tax-rules', {
        action: 'update_settings',
        pf_header: pfHeader,
        esic_header: esicHeader,
        pt_header: ptHeader,
        custom_columns: nextCols,
      })
      setCustomColumns(nextCols)
      setNewColTitle('')
      setShowAddColModal(false)
      showToast(`Added column "${title}"`, 'success')
    } catch {
      showToast('Failed to add custom column', 'error')
    }
  }

  const filteredRows = useMemo(() => {
    const q = search.trim().toLowerCase()
    return rows.filter((r) => {
      if (selectedBranch !== 'All' && r.branch_id !== null && String(r.branch_id) !== selectedBranch) {
        return false
      }
      if (q && !r.branch_state.toLowerCase().includes(q) && !r.branch_name.toLowerCase().includes(q)) {
        return false
      }
      return true
    })
  }, [rows, selectedBranch, search])

  return (
    <div className="flex-1 flex flex-col min-h-[calc(100vh-3.75rem)] bg-white font-['Inter',sans-serif]">
      <PageTopBar
        breadcrumbs={['Payroll', 'Payroll Inputs', 'Income Tax']}
        onRefresh={() => void fetchRules()}
        refreshing={loading}
        showHelp={showHelp}
        onToggleHelp={() => setShowHelp((prev) => !prev)}
        actions={
          canEdit && (
            <button
              type="button"
              onClick={() => setShowAddColModal(true)}
              className="h-9 px-4 text-[13px] font-semibold text-white bg-[#e11d48] hover:bg-[#be123c] rounded-[6px] transition-colors flex items-center gap-1.5 cursor-pointer"
            >
              <span className="material-symbols-outlined text-[16px]">view_column</span>
              <span>+ Add Column</span>
            </button>
          )
        }
      />

      <PageHelpBanner isOpen={showHelp} onClose={() => setShowHelp(false)}>
        <p className="font-semibold text-slate-800 mb-1">Statutory &amp; Income Tax Rules</p>
        <p>
          Configure branch/state PF, ESIC, and Professional Tax (PT) slabs. Every edit saves to PostgreSQL with optimistic version locking (`version`) so concurrent sessions cannot overwrite newer changes, and mirrors to `tax_regime_rules`.
        </p>
      </PageHelpBanner>

      <PageFilterBar
        search={search}
        onSearchChange={setSearch}
        searchPlaceholder="Search branch or state..."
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
          <table className="w-full text-left border-collapse min-w-[1000px]">
            <thead>
              <tr className="bg-[#eef2f6] border-b border-slate-300 text-[12px] font-semibold text-slate-700 select-none sticky top-0 z-20">
                <th className="py-3 px-4 w-12 border-r border-slate-300/80">#</th>
                <th className="py-3 px-4 border-r border-slate-300/80">Branch / State</th>
                <th className="py-3 px-4 border-r border-slate-300/80">{pfHeader}</th>
                <th className="py-3 px-4 border-r border-slate-300/80">{esicHeader}</th>
                <th className="py-3 px-4 border-r border-slate-300/80">{ptHeader}</th>
                {customColumns.map((col) => (
                  <th key={col.id} className="py-3 px-4 border-r border-slate-300/80">
                    {col.title}
                  </th>
                ))}
                {canEdit && <th className="py-3 px-4 text-center w-16">Action</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 text-[13px] text-slate-800">
              {loading ? (
                <tr>
                  <td colSpan={6 + customColumns.length} className="py-12 text-center text-slate-500">
                    Loading tax rules...
                  </td>
                </tr>
              ) : filteredRows.length === 0 ? (
                <tr>
                  <td colSpan={6 + customColumns.length} className="py-12 text-center text-slate-500">
                    No statutory rules found.
                  </td>
                </tr>
              ) : (
                filteredRows.map((row, idx) => (
                  <tr key={row.id} className="hover:bg-slate-50/70">
                    <td className="py-2.5 px-4 border-r border-slate-200/80 text-slate-500">{idx + 1}</td>
                    <td className="py-2.5 px-4 border-r border-slate-200/80">
                      <select
                        disabled={!canEdit}
                        value={row.branch_id ? String(row.branch_id) : ''}
                        onChange={(e) => {
                          const bid = e.target.value ? Number(e.target.value) : null
                          const bObj = branches.find((b) => b.id === bid)
                          const label = bObj ? bObj.name : row.branch_state
                          void saveRowUpdate(row, { branch_id: bid, branch_state: label })
                        }}
                        className="h-9 px-3 border border-slate-300 rounded-[6px] bg-white text-[13px] font-medium text-slate-800 min-w-[190px] disabled:bg-slate-100"
                      >
                        {!row.branch_id && <option value="">{row.branch_state}</option>}
                        {branches.map((b) => (
                          <option key={b.id} value={String(b.id)}>
                            {b.name}
                          </option>
                        ))}
                      </select>
                    </td>
                    <td className="py-2.5 px-4 border-r border-slate-200/80">
                      <div className="flex items-center gap-1.5">
                        <input
                          type="number"
                          step="0.05"
                          disabled={!canEdit}
                          value={row.pf.rate}
                          onChange={(e) =>
                            void saveRowUpdate(row, {
                              pf: { ...row.pf, rate: Number(e.target.value) },
                            })
                          }
                          className="w-16 h-9 px-2 border border-slate-300 rounded-[6px] text-[13px] text-right disabled:bg-slate-100"
                        />
                        <span className="text-slate-400 text-[12px]">% ×</span>
                        <select
                          disabled={!canEdit}
                          value={row.pf.base}
                          onChange={(e) =>
                            void saveRowUpdate(row, {
                              pf: { ...row.pf, base: e.target.value as DeductionBase },
                            })
                          }
                          className="h-9 px-2 border border-slate-300 rounded-[6px] bg-white text-[13px] disabled:bg-slate-100"
                        >
                          <option value="Gross">Gross</option>
                          <option value="Basic">Basic</option>
                          <option value="Net">Net</option>
                        </select>
                      </div>
                    </td>
                    <td className="py-2.5 px-4 border-r border-slate-200/80">
                      <div className="flex items-center gap-1.5">
                        <input
                          type="number"
                          step="0.05"
                          disabled={!canEdit}
                          value={row.esic.rate}
                          onChange={(e) =>
                            void saveRowUpdate(row, {
                              esic: { ...row.esic, rate: Number(e.target.value) },
                            })
                          }
                          className="w-16 h-9 px-2 border border-slate-300 rounded-[6px] text-[13px] text-right disabled:bg-slate-100"
                        />
                        <span className="text-slate-400 text-[12px]">% ×</span>
                        <select
                          disabled={!canEdit}
                          value={row.esic.base}
                          onChange={(e) =>
                            void saveRowUpdate(row, {
                              esic: { ...row.esic, base: e.target.value as DeductionBase },
                            })
                          }
                          className="h-9 px-2 border border-slate-300 rounded-[6px] bg-white text-[13px] disabled:bg-slate-100"
                        >
                          <option value="Gross">Gross</option>
                          <option value="Basic">Basic</option>
                          <option value="Net">Net</option>
                        </select>
                      </div>
                    </td>
                    <td className="py-2.5 px-4 border-r border-slate-200/80">
                      <div className="flex items-center gap-1.5">
                        <select
                          disabled={!canEdit}
                          value={row.pt.operator}
                          onChange={(e) =>
                            void saveRowUpdate(row, {
                              pt: { ...row.pt, operator: e.target.value as PtOperator },
                            })
                          }
                          className="h-9 px-2 border border-slate-300 rounded-[6px] bg-white text-[13px] disabled:bg-slate-100"
                        >
                          <option value="Greater than">Greater than</option>
                          <option value="Less than">Less than</option>
                          <option value="Equal to">Equal to</option>
                        </select>
                        <input
                          type="number"
                          disabled={!canEdit}
                          value={row.pt.threshold}
                          onChange={(e) =>
                            void saveRowUpdate(row, {
                              pt: { ...row.pt, threshold: Number(e.target.value) },
                            })
                          }
                          className="w-20 h-9 px-2 border border-slate-300 rounded-[6px] text-[13px] text-right disabled:bg-slate-100"
                        />
                        <input
                          type="number"
                          step="0.5"
                          disabled={!canEdit}
                          value={row.pt.rate}
                          onChange={(e) =>
                            void saveRowUpdate(row, {
                              pt: { ...row.pt, rate: Number(e.target.value) },
                            })
                          }
                          className="w-14 h-9 px-2 border border-slate-300 rounded-[6px] text-[13px] text-right disabled:bg-slate-100"
                        />
                        <span className="text-slate-400 text-[12px]">% for</span>
                        <select
                          disabled={!canEdit}
                          value={row.pt.gender}
                          onChange={(e) =>
                            void saveRowUpdate(row, {
                              pt: { ...row.pt, gender: e.target.value as PtGender },
                            })
                          }
                          className="h-9 px-2 border border-slate-300 rounded-[6px] bg-white text-[13px] disabled:bg-slate-100"
                        >
                          <option value="Male">Male</option>
                          <option value="Female">Female</option>
                        </select>
                      </div>
                    </td>
                    {customColumns.map((col) => {
                      const cell = row.custom_cols?.[col.id] || {
                        rate: col.defaultRate,
                        base: col.defaultBase,
                      }
                      return (
                        <td key={col.id} className="py-2.5 px-4 border-r border-slate-200/80">
                          <div className="flex items-center gap-1.5">
                            <input
                              type="number"
                              step="0.1"
                              disabled={!canEdit}
                              value={cell.rate}
                              onChange={(e) =>
                                void saveRowUpdate(row, {
                                  custom_cols: {
                                    ...row.custom_cols,
                                    [col.id]: { ...cell, rate: Number(e.target.value) },
                                  },
                                })
                              }
                              className="w-16 h-9 px-2 border border-slate-300 rounded-[6px] text-[13px] text-right disabled:bg-slate-100"
                            />
                            <span className="text-slate-400 text-[12px]">% ×</span>
                            <select
                              disabled={!canEdit}
                              value={cell.base}
                              onChange={(e) =>
                                void saveRowUpdate(row, {
                                  custom_cols: {
                                    ...row.custom_cols,
                                    [col.id]: { ...cell, base: e.target.value as DeductionBase },
                                  },
                                })
                              }
                              className="h-9 px-2 border border-slate-300 rounded-[6px] bg-white text-[13px] disabled:bg-slate-100"
                            >
                              <option value="Gross">Gross</option>
                              <option value="Basic">Basic</option>
                              <option value="Net">Net</option>
                            </select>
                          </div>
                        </td>
                      )
                    })}
                    {canEdit && (
                      <td className="py-2.5 px-4 text-center">
                        <button
                          type="button"
                          onClick={() => void handleDeleteRow(row)}
                          title="Delete rule"
                          className="p-1.5 text-slate-500 hover:text-rose-600 hover:bg-rose-50 rounded-[6px] cursor-pointer"
                        >
                          <span className="material-symbols-outlined text-[16px]">delete</span>
                        </button>
                      </td>
                    )}
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        <div className="shrink-0 bg-white border-t border-slate-200 px-4 sm:px-6 py-2.5 flex items-center justify-between text-[12px] text-slate-600">
          <span>
            Total State Configurations: <strong className="text-slate-900">{filteredRows.length}</strong>
          </span>
          {canEdit && (
            <button
              type="button"
              onClick={() => void handleAddBranchRow()}
              className="text-[#e11d48] hover:text-[#be123c] font-semibold flex items-center gap-1 cursor-pointer"
            >
              <span className="material-symbols-outlined text-[16px]">add</span>
              <span>Add New Branch/State</span>
            </button>
          )}
        </div>
      </div>

      {showAddColModal && (
        <div className="fixed inset-0 bg-slate-900/40 z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-[8px] border border-slate-200 shadow-xl w-full max-w-sm overflow-hidden">
            <div className="px-5 py-3.5 border-b border-slate-200 flex items-center justify-between">
              <h3 className="text-[15px] font-semibold text-slate-900">Add Statutory Column</h3>
              <button
                type="button"
                onClick={() => setShowAddColModal(false)}
                className="text-slate-400 hover:text-slate-700 cursor-pointer"
              >
                <span className="material-symbols-outlined text-[20px]">close</span>
              </button>
            </div>
            <form onSubmit={handleAddCustomColumn} className="p-5 space-y-3.5 text-[13px]">
              <div>
                <label className="block text-[12px] font-medium text-slate-600 mb-1">Column Title</label>
                <input
                  type="text"
                  required
                  value={newColTitle}
                  onChange={(e) => setNewColTitle(e.target.value)}
                  placeholder="e.g. LWF (Labour Welfare)"
                  className="w-full h-9 px-3 border border-slate-300 rounded-[6px] text-[13px]"
                />
              </div>
              <div className="grid grid-cols-2 gap-2.5">
                <div>
                  <label className="block text-[12px] font-medium text-slate-600 mb-1">Default %</label>
                  <input
                    type="number"
                    step="0.1"
                    value={newColRate}
                    onChange={(e) => setNewColRate(Number(e.target.value))}
                    className="w-full h-9 px-3 border border-slate-300 rounded-[6px] text-[13px]"
                  />
                </div>
                <div>
                  <label className="block text-[12px] font-medium text-slate-600 mb-1">Base</label>
                  <select
                    value={newColBase}
                    onChange={(e) => setNewColBase(e.target.value as DeductionBase)}
                    className="w-full h-9 px-3 border border-slate-300 rounded-[6px] bg-white text-[13px]"
                  >
                    <option value="Gross">Gross</option>
                    <option value="Basic">Basic</option>
                    <option value="Net">Net</option>
                  </select>
                </div>
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowAddColModal(false)}
                  className="h-9 px-4 text-[13px] font-medium text-slate-700 bg-white border border-slate-300 rounded-[6px] cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="h-9 px-4 text-[13px] font-semibold text-white bg-[#e11d48] hover:bg-[#be123c] rounded-[6px] cursor-pointer"
                >
                  Add Column
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}
