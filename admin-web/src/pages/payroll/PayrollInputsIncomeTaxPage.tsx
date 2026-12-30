import { useCallback, useEffect, useMemo, useState } from 'react'
import { apiClient } from '../../api/client'
import { useAuth } from '../../auth/AuthContext'
import { can } from '../../auth/rbac'
import { useScopedBranchesAndCategories } from '../../hooks/useScopedBranchesAndCategories'
import { useToast } from '../../components/common/Toast'
import { PageHelpBanner } from '../../components/common/PageHelpBanner'
import { PageTopBar, PageFilterBar } from '../../components/common/PageChrome'
import { MonthPicker } from '../../components/common/UnifiedCalendars'
import { getTodayIst } from '../../utils/dateUtils'

export type DeductionBase = 'Gross' | 'Basic'
export type PtSlabGender = 'all' | 'male' | 'female' | 'disabled'

export interface PtSlabRow {
  min_inr: number
  max_inr: number | null
  amount_inr: number
  feb_amount_inr: number | null
  gender: PtSlabGender
}

export interface PtMetaConfig {
  frequency?: 'Monthly' | 'Half-Yearly' | 'Yearly'
  extra_month?: 'February' | 'March' | 'None'
}

export interface TaxRegimeRow {
  id: number
  branch_id: number | null
  branch_name: string
  branch_state: string
  regime: string
  pf: {
    rate: number
    empr_rate?: number | null
    wage_ceiling?: number | null
    base: DeductionBase
  }
  esic: {
    rate: number
    empr_rate?: number | null
    wage_ceiling?: number | null
    disabled_ceiling?: number | null
    min_daily_wage_exempt?: number | null
    base: DeductionBase
  }
  pt?: PtMetaConfig
  pt_slabs: PtSlabRow[]
  custom_cols: Record<string, { rate: number; base: DeductionBase }>
  version: number
}

export interface PtUiSlab {
  min: string
  max: string
  amt: string
  extraAmt: string
}

export interface PtUiCategory {
  id: string
  label: 'Male' | 'Female' | 'Disabled'
  slabs: PtUiSlab[]
}

export interface PtUiConfig {
  frequency: 'Monthly' | 'Half-Yearly' | 'Yearly'
  extraMonth: 'February' | 'March' | 'None'
  categories: PtUiCategory[]
}

const DEFAULT_PT_UI: PtUiConfig = {
  frequency: 'Monthly',
  extraMonth: 'February',
  categories: [
    {
      id: 'male',
      label: 'Male',
      slabs: [
        { min: '0', max: '7500', amt: '0', extraAmt: '' },
        { min: '7501', max: '10000', amt: '175', extraAmt: '' },
        { min: '10001', max: '', amt: '200', extraAmt: '300' },
      ],
    },
  ],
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

  const [search, setSearch] = useState('')
  const [effectiveMonth, setEffectiveMonth] = useState(() => getTodayIst().slice(0, 7))
  const currentMonth = getTodayIst().slice(0, 7)
  const isPastMonth = effectiveMonth < currentMonth
  const canEdit = hasEditRole && !isPastMonth
  const [showHelp, setShowHelp] = useState(false)
  const [loading, setLoading] = useState(true)
  const [rows, setRows] = useState<TaxRegimeRow[]>([])
  const [pendingRowPatches, setPendingRowPatches] = useState<Record<number, Partial<TaxRegimeRow>>>({})
  const [showConfirmModal, setShowConfirmModal] = useState(false)
  const [isSaving, setIsSaving] = useState(false)
  const [branchSort, setBranchSort] = useState<'asc' | 'desc' | null>(null)
  const [esicExtraRows, setEsicExtraRows] = useState<Record<number, boolean>>({})

  const getPtUi = (row: TaxRegimeRow): PtUiConfig => {
    const frequency = row.pt?.frequency || DEFAULT_PT_UI.frequency
    const extraMonth = row.pt?.extra_month || DEFAULT_PT_UI.extraMonth
    const slabs = Array.isArray(row.pt_slabs) ? row.pt_slabs : []
    if (slabs.length === 0) {
      return { ...DEFAULT_PT_UI, frequency, extraMonth }
    }
    const grouped = new Map<PtUiCategory['label'], PtSlabRow[]>()
    for (const s of slabs) {
      const g = (s.gender || 'male').toLowerCase()
      const label: PtUiCategory['label'] =
        g === 'female' ? 'Female' : g === 'disabled' ? 'Disabled' : 'Male'
      if (!grouped.has(label)) grouped.set(label, [])
      grouped.get(label)!.push(s)
    }
    const categories: PtUiCategory[] = Array.from(grouped.entries()).map(([label, list]) => ({
      id: label.toLowerCase(),
      label,
      slabs: list.map((x) => ({
        min: String(x.min_inr ?? 0),
        max: x.max_inr !== null && x.max_inr !== undefined ? String(x.max_inr) : '',
        amt: String(x.amount_inr ?? 0),
        extraAmt: x.feb_amount_inr !== null && x.feb_amount_inr !== undefined ? String(x.feb_amount_inr) : '',
      })),
    }))
    return { frequency, extraMonth, categories }
  }

  const updatePtUi = (row: TaxRegimeRow, updater: (prev: PtUiConfig) => PtUiConfig) => {
    const nextUi = updater(getPtUi(row))
    const pt_slabs: PtSlabRow[] = []
    for (const cat of nextUi.categories) {
      const g = cat.label.toLowerCase() as PtSlabGender
      for (const s of cat.slabs) {
        const extraVal =
          nextUi.extraMonth !== 'None' && s.extraAmt.trim() !== '' && !Number.isNaN(Number(s.extraAmt))
            ? Number(s.extraAmt)
            : null
        pt_slabs.push({
          min_inr: Number(s.min || 0),
          max_inr: s.max.trim() === '' ? null : Number(s.max),
          amount_inr: Number(s.amt || 0),
          feb_amount_inr: extraVal,
          gender: g,
        })
      }
    }
    saveRowUpdate(row, {
      pt: { frequency: nextUi.frequency, extra_month: nextUi.extraMonth },
      pt_slabs,
    })
  }
  const [duplicateBranches, setDuplicateBranches] = useState<{ branch_id: number; branch_name: string; rule_ids: number[] }[]>([])
  const [netBaseRules, setNetBaseRules] = useState<{ id: number; branch_state: string; pf_base: string; esic_base: string }[]>([])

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
        duplicate_branches?: { branch_id: number; branch_name: string; rule_ids: number[] }[]
        net_base_rules?: { id: number; branch_state: string; pf_base: string; esic_base: string }[]
      }>('/v1/admin/payroll/tax-rules', { params: { effective_from: effectiveMonth } })
      if (res.data?.settings) {
        setPfHeader(res.data.settings.pf_header || 'PF (Provident Fund)')
        setEsicHeader(res.data.settings.esic_header || 'ESIC')
        setPtHeader(res.data.settings.pt_header || 'PT (Professional Tax)')
        setCustomColumns(
          Array.isArray(res.data.settings.custom_columns) ? res.data.settings.custom_columns : []
        )
      }
      setRows(Array.isArray(res.data?.items) ? res.data.items : [])
      setPendingRowPatches({})
      setDuplicateBranches(Array.isArray(res.data?.duplicate_branches) ? res.data.duplicate_branches : [])
      setNetBaseRules(Array.isArray(res.data?.net_base_rules) ? res.data.net_base_rules : [])
    } catch {
      showToast('Failed to load statutory / income tax rules', 'error')
      setRows([])
    } finally {
      setLoading(false)
    }
  }, [effectiveMonth, showToast])

  useEffect(() => {
    void fetchRules()
  }, [fetchRules])

  const handleMonthChange = (nextMonth: string) => {
    if (nextMonth === effectiveMonth) return
    if (Object.keys(pendingRowPatches).length > 0) {
      const ok = window.confirm('You have unsaved tax rule changes. Discard them and switch month?')
      if (!ok) return
    }
    setPendingRowPatches({})
    setEffectiveMonth(nextMonth)
  }

  const saveRowUpdate = (row: TaxRegimeRow, patch: Partial<TaxRegimeRow>) => {
    setPendingRowPatches((prev) => ({
      ...prev,
      [row.id]: {
        ...(prev[row.id] || {}),
        ...patch,
      },
    }))
  }

  const pendingChangesList = useMemo(() => {
    return Object.entries(pendingRowPatches)
      .map(([idStr, patch]) => {
        const orig = rows.find((r) => r.id === Number(idStr))
        if (!orig) return null
        return { row: orig, patch }
      })
      .filter((x): x is NonNullable<typeof x> => x !== null)
  }, [pendingRowPatches, rows])

  const handleConfirmSaveAll = async () => {
    if (pendingChangesList.length === 0 || isSaving) return
    setIsSaving(true)
    const updatedMap = new Map<number, TaxRegimeRow>()
    const failed: string[] = []

    for (const item of pendingChangesList) {
      try {
        const res = await apiClient.patch<TaxRegimeRow>(`/v1/admin/payroll/tax-rules/${item.row.id}`, {
          ...item.patch,
          effective_from: effectiveMonth,
          version: item.row.version,
        })
        updatedMap.set(item.row.id, res.data)
      } catch (err: any) {
        failed.push(`${item.row.branch_state}: ${err?.response?.data?.detail || 'Save failed'}`)
      }
    }

    if (updatedMap.size > 0) {
      setRows((prev) => prev.map((r) => updatedMap.get(r.id) || r))
      setPendingRowPatches((prev) => {
        const next = { ...prev }
        updatedMap.forEach((_, id) => delete next[id])
        return next
      })
    }

    setIsSaving(false)
    setShowConfirmModal(false)

    if (failed.length > 0) {
      showToast(failed[0], 'error')
      void fetchRules()
    } else {
      showToast(
        `Saved statutory rules for ${updatedMap.size} branch(es) (effective ${effectiveMonth})`,
        'success'
      )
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
        effective_from: effectiveMonth,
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

  const handleDeleteCustomColumn = async (col: CustomColumn) => {
    if (!window.confirm(`Delete custom column "${col.title}"? This will remove it from all branches.`)) return
    const nextCols = customColumns.filter((c) => c.id !== col.id)
    try {
      await apiClient.post('/v1/admin/payroll/tax-rules', {
        action: 'update_settings',
        pf_header: pfHeader,
        esic_header: esicHeader,
        pt_header: ptHeader,
        custom_columns: nextCols,
      })
      setCustomColumns(nextCols)
      showToast(`Deleted column "${col.title}"`, 'info')
    } catch {
      showToast('Failed to delete custom column', 'error')
    }
  }

  const filteredRows = useMemo(() => {
    const q = search.trim().toLowerCase()
    const merged = rows.map((r) => ({ ...r, ...(pendingRowPatches[r.id] || {}) }))
    const filtered = merged.filter((r) => {
      if (selectedBranch !== 'All' && r.branch_id !== null && String(r.branch_id) !== selectedBranch) {
        return false
      }
      if (q && !r.branch_state.toLowerCase().includes(q) && !r.branch_name.toLowerCase().includes(q)) {
        return false
      }
      return true
    })
    if (!branchSort) return filtered
    return [...filtered].sort((a, b) => {
      const nameA = (a.branch_name || a.branch_state || '').toLowerCase()
      const nameB = (b.branch_name || b.branch_state || '').toLowerCase()
      return branchSort === 'asc' ? nameA.localeCompare(nameB) : nameB.localeCompare(nameA)
    })
  }, [rows, pendingRowPatches, selectedBranch, search, branchSort])

  return (
    <div className="flex-1 flex flex-col h-[calc(100vh-3.75rem)] overflow-hidden bg-white font-['Inter',sans-serif]">
      <PageTopBar
        breadcrumbs={['Payroll', 'Payroll Inputs', 'Income Tax']}
        onRefresh={() => void fetchRules()}
        refreshing={loading}
        showHelp={showHelp}
        onToggleHelp={() => setShowHelp((prev) => !prev)}
        actions={
          canEdit && (
            <div className="flex items-center gap-2">
              {pendingChangesList.length > 0 && (
                <>
                  <button
                    type="button"
                    onClick={() => setPendingRowPatches({})}
                    className="h-9 px-3 text-[13px] font-medium text-slate-700 bg-white border border-slate-300 hover:bg-slate-50 rounded-[6px] transition-colors cursor-pointer"
                  >
                    Discard
                  </button>
                  <button
                    type="button"
                    onClick={() => setShowConfirmModal(true)}
                    className="h-9 px-4 text-[13px] font-semibold text-white bg-emerald-600 hover:bg-emerald-700 rounded-[6px] transition-colors cursor-pointer"
                  >
                    Save Changes ({pendingChangesList.length})
                  </button>
                </>
              )}
              <button
                type="button"
                onClick={() => setShowAddColModal(true)}
                className="h-9 px-4 text-[13px] font-semibold text-white bg-[#e11d48] hover:bg-[#be123c] rounded-[6px] transition-colors flex items-center gap-1.5 cursor-pointer"
              >
                <span className="material-symbols-outlined text-[16px]">view_column</span>
                <span>+ Add Column</span>
              </button>
            </div>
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

      {(duplicateBranches.length > 0 || netBaseRules.length > 0) && (
        <div className="mx-6 mt-3 mb-1 space-y-1.5 text-xs">
          {duplicateBranches.length > 0 && (
            <div className="rounded-[7px] border border-rose-300 bg-rose-50 px-4 py-2 text-rose-900">
              <span className="font-semibold">Duplicate active rules detected:</span>{' '}
              {duplicateBranches.map((d) => `${d.branch_name} (IDs: ${d.rule_ids.join(', ')})`).join('; ')}. Deactivate duplicates below; payroll treats these branches as &quot;Tax rule missing&quot; until resolved.
            </div>
          )}
          {netBaseRules.length > 0 && (
            <div className="rounded-[7px] border border-amber-300 bg-amber-50 px-4 py-2 text-amber-900">
              <span className="font-semibold">Rules using Net base (only Gross or Basic allowed):</span>{' '}
              {netBaseRules.map((n) => `${n.branch_state} (PF: ${n.pf_base}, ESIC: ${n.esic_base})`).join('; ')}.
            </div>
          )}
        </div>
      )}

      <div className="flex-1 flex flex-col bg-white overflow-hidden">
        <div className="flex-1 overflow-auto">
          <table className="w-full text-left border-collapse min-w-[1000px]">
            <thead>
              <tr className="bg-[#eef2f6] border-b border-slate-300 text-[12px] font-semibold text-slate-700 select-none sticky top-0 z-20">
                <th className="bg-[#eef2f6] py-3 px-4 w-12 border-r border-slate-300/80 sticky left-0 z-30">#</th>
                <th
                  onClick={() =>
                    setBranchSort((prev) => (prev === 'asc' ? 'desc' : prev === 'desc' ? null : 'asc'))
                  }
                  className="bg-[#eef2f6] py-3 px-4 min-w-[210px] border-r-2 border-slate-300 sticky left-12 z-30 cursor-pointer hover:bg-[#e4ebf3] transition-colors"
                  title="Click to sort Branch / State alphabetically"
                >
                  <div className="flex items-center justify-between gap-1">
                    <span>Branch / State</span>
                    <span className="material-symbols-outlined text-[14px] text-slate-500">
                      {branchSort === 'asc'
                        ? 'arrow_upward'
                        : branchSort === 'desc'
                          ? 'arrow_downward'
                          : 'swap_vert'}
                    </span>
                  </div>
                </th>
                <th className="py-3 px-4 border-r border-slate-300/80">{pfHeader}</th>
                <th className="py-3 px-4 border-r border-slate-300/80">{esicHeader}</th>
                <th className="py-3 px-4 border-r border-slate-300/80">{ptHeader}</th>
                {customColumns.map((col) => (
                  <th key={col.id} className="py-3 px-4 border-r border-slate-300/80">
                    <div className="flex items-center justify-between gap-2">
                      <span>{col.title}</span>
                      {canEdit && (
                        <button
                          type="button"
                          onClick={() => void handleDeleteCustomColumn(col)}
                          title={`Delete ${col.title}`}
                          className="text-slate-400 hover:text-rose-600 px-1 rounded cursor-pointer"
                        >
                          ×
                        </button>
                      )}
                    </div>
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
                  <tr
                    key={row.id}
                    className={`hover:bg-slate-50/70 ${pendingRowPatches[row.id] ? 'bg-amber-50/40' : ''}`}
                  >
                    <td className="py-2.5 px-4 border-r border-slate-200/80 text-slate-500 sticky left-0 z-10 bg-white">
                      {idx + 1}
                    </td>
                    <td className="py-2.5 px-4 border-r-2 border-slate-300 sticky left-12 z-10 bg-white">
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
                      <div className="flex items-stretch gap-3 min-w-[390px]">
                        {/* Left column: Category + Salary Cap */}
                        <div className="flex flex-col gap-2 pr-3 border-r border-slate-300">
                          <div className="flex items-center justify-between gap-2 text-[12px]">
                            <span className="text-slate-600 whitespace-nowrap">Category</span>
                            <select
                              disabled={!canEdit}
                              value={row.pf.wage_ceiling !== null && row.pf.wage_ceiling !== undefined ? 'Capped' : 'Uncapped'}
                              onChange={(e) => {
                                const isCapped = e.target.value === 'Capped'
                                void saveRowUpdate(row, {
                                  pf: {
                                    ...row.pf,
                                    wage_ceiling: isCapped ? (row.pf.wage_ceiling ?? 15000) : null,
                                  },
                                })
                              }}
                              className="w-28 h-8 px-2.5 border border-slate-300 rounded-[6px] bg-white text-[12px] text-slate-800 disabled:bg-slate-100"
                            >
                              <option value="Capped">Capped</option>
                              <option value="Uncapped">Uncapped</option>
                            </select>
                          </div>
                          <div className="flex items-center justify-between gap-2 text-[12px]">
                            <span className="text-slate-600 whitespace-nowrap">Salary Cap</span>
                            <input
                              type="number"
                              placeholder="Amount"
                              disabled={!canEdit || row.pf.wage_ceiling === null || row.pf.wage_ceiling === undefined}
                              value={row.pf.wage_ceiling ?? ''}
                              onChange={(e) =>
                                void saveRowUpdate(row, {
                                  pf: {
                                    ...row.pf,
                                    wage_ceiling: e.target.value === '' ? null : Number(e.target.value),
                                  },
                                })
                              }
                              className="w-24 h-8 px-2 border border-slate-300 rounded-[6px] text-[12px] text-slate-800 disabled:bg-slate-100"
                            />
                          </div>
                        </div>

                        {/* Right column: Emp % / Empr % + Salary type */}
                        <div className="flex flex-col gap-2">
                          <div className="flex items-center gap-1.5 text-[12px]">
                            <span className="text-slate-600">Emp</span>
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
                              className="w-16 h-8 px-2 border border-slate-300 rounded-[6px] text-[12px] text-center text-slate-800 disabled:bg-slate-100"
                            />
                            <span className="text-slate-500">%</span>
                            <span className="text-slate-600 ml-1">Empr</span>
                            <input
                              type="number"
                              step="0.05"
                              placeholder="-"
                              disabled={!canEdit}
                              value={row.pf.empr_rate ?? ''}
                              onChange={(e) =>
                                void saveRowUpdate(row, {
                                  pf: {
                                    ...row.pf,
                                    empr_rate: e.target.value === '' ? null : Number(e.target.value),
                                  },
                                })
                              }
                              className="w-16 h-8 px-2 border border-slate-300 rounded-[6px] text-[12px] text-center text-slate-800 disabled:bg-slate-100"
                            />
                            <span className="text-slate-500">%</span>
                          </div>
                          <div className="flex items-center gap-2 text-[12px]">
                            <span className="text-slate-600 whitespace-nowrap">Salary type</span>
                            <select
                              disabled={!canEdit}
                              value={row.pf.base}
                              onChange={(e) =>
                                void saveRowUpdate(row, {
                                  pf: { ...row.pf, base: e.target.value as DeductionBase },
                                })
                              }
                              className="flex-1 h-8 px-2.5 border border-slate-300 rounded-[6px] bg-white text-[12px] text-slate-800 disabled:bg-slate-100"
                            >
                              <option value="Gross">Gross</option>
                              <option value="Basic">Basic</option>
                            </select>
                          </div>
                        </div>
                      </div>
                    </td>
                    <td className="py-2.5 px-4 border-r border-slate-200/80">
                      <div className="flex flex-col gap-2 min-w-[490px]">
                        <div className="grid grid-cols-6 gap-2 text-[11px] font-medium text-slate-600 border-b border-slate-200 pb-1">
                          <span>Category</span>
                          <span>Salary type</span>
                          <span>Salary cap ₹</span>
                          <span>Exempt</span>
                          <span>Emp %</span>
                          <span>Empr %</span>
                        </div>
                        {/* Row 1: General */}
                        <div className="grid grid-cols-6 gap-2 items-center">
                          <div className="h-8 px-2.5 border border-slate-300 rounded-[6px] bg-slate-50 text-[12px] text-slate-800 flex items-center">
                            General
                          </div>
                          <select
                            disabled={!canEdit}
                            value={row.esic.base}
                            onChange={(e) =>
                              void saveRowUpdate(row, {
                                esic: { ...row.esic, base: e.target.value as DeductionBase },
                              })
                            }
                            className="h-8 px-2 border border-slate-300 rounded-[6px] bg-white text-[12px] text-slate-800 disabled:bg-slate-100"
                          >
                            <option value="Gross">Gross</option>
                            <option value="Basic">Basic</option>
                          </select>
                          <input
                            type="number"
                            placeholder="Amount"
                            disabled={!canEdit}
                            value={row.esic.wage_ceiling ?? ''}
                            onChange={(e) =>
                              void saveRowUpdate(row, {
                                esic: { ...row.esic, wage_ceiling: e.target.value === '' ? null : Number(e.target.value) },
                              })
                            }
                            className="h-8 px-2 border border-slate-300 rounded-[6px] text-[12px] text-slate-800 disabled:bg-slate-100"
                          />
                          <input
                            type="number"
                            placeholder="176"
                            disabled={!canEdit}
                            value={row.esic.min_daily_wage_exempt ?? ''}
                            onChange={(e) =>
                              void saveRowUpdate(row, {
                                esic: { ...row.esic, min_daily_wage_exempt: e.target.value === '' ? null : Number(e.target.value) },
                              })
                            }
                            className="h-8 px-2 border border-slate-300 rounded-[6px] text-[12px] text-slate-800 disabled:bg-slate-100"
                          />
                          <input
                            type="number"
                            step="0.05"
                            placeholder="-"
                            disabled={!canEdit}
                            value={row.esic.rate}
                            onChange={(e) =>
                              void saveRowUpdate(row, {
                                esic: { ...row.esic, rate: Number(e.target.value) },
                              })
                            }
                            className="h-8 px-2 border border-slate-300 rounded-[6px] text-[12px] text-center text-slate-800 disabled:bg-slate-100"
                          />
                          <input
                            type="number"
                            step="0.05"
                            placeholder="-"
                            disabled={!canEdit}
                            value={row.esic.empr_rate ?? ''}
                            onChange={(e) =>
                              void saveRowUpdate(row, {
                                esic: { ...row.esic, empr_rate: e.target.value === '' ? null : Number(e.target.value) },
                              })
                            }
                            className="h-8 px-2 border border-slate-300 rounded-[6px] text-[12px] text-center text-slate-800 disabled:bg-slate-100"
                          />
                        </div>

                        {/* Optional Row 2: Disabled ceiling */}
                        {(esicExtraRows[row.id] || (row.esic.disabled_ceiling !== null && row.esic.disabled_ceiling !== undefined)) ? (
                          <div className="grid grid-cols-6 gap-2 items-center">
                            <div className="h-8 px-2.5 border border-slate-300 rounded-[6px] bg-slate-50 text-[12px] text-slate-800 flex items-center">
                              Disabled
                            </div>
                            <span className="text-[11px] text-slate-400 px-1">{row.esic.base}</span>
                            <input
                              type="number"
                              placeholder="25000"
                              disabled={!canEdit}
                              value={row.esic.disabled_ceiling ?? ''}
                              onChange={(e) =>
                                void saveRowUpdate(row, {
                                  esic: { ...row.esic, disabled_ceiling: e.target.value === '' ? null : Number(e.target.value) },
                                })
                              }
                              className="h-8 px-2 border border-slate-300 rounded-[6px] text-[12px] text-slate-800 disabled:bg-slate-100"
                            />
                            <span className="text-[11px] text-slate-400 px-1">{row.esic.min_daily_wage_exempt ?? 176}</span>
                            <span className="text-[11px] text-slate-400 text-center">{row.esic.rate}%</span>
                            <div className="flex items-center justify-between pl-1">
                              <span className="text-[11px] text-slate-400">{row.esic.empr_rate ?? '-'}%</span>
                              {canEdit && (
                                <button
                                  type="button"
                                  onClick={() => {
                                    setEsicExtraRows((prev) => ({ ...prev, [row.id]: false }))
                                    if (row.esic.disabled_ceiling != null) {
                                      void saveRowUpdate(row, { esic: { ...row.esic, disabled_ceiling: null } })
                                    }
                                  }}
                                  className="text-rose-600 hover:bg-rose-50 px-1.5 py-0.5 rounded-[4px] text-xs cursor-pointer"
                                  title="Remove Disabled slab"
                                >
                                  ×
                                </button>
                              )}
                            </div>
                          </div>
                        ) : (
                          canEdit && (
                            <button
                              type="button"
                              onClick={() => {
                                setEsicExtraRows((prev) => ({ ...prev, [row.id]: true }))
                                void saveRowUpdate(row, { esic: { ...row.esic, disabled_ceiling: 25000 } })
                              }}
                              className="self-start text-[12px] font-medium text-blue-600 hover:underline cursor-pointer"
                            >
                              + Add slab
                            </button>
                          )
                        )}
                      </div>
                    </td>
                    <td className="py-2.5 px-4 border-r border-slate-200/80 align-top">
                      {(() => {
                        const ptUi = getPtUi(row)
                        return (
                          <div className="flex flex-col gap-3">
                            {/* Top bar: Deduction frequency + Extra month PT */}
                            <div className="flex items-center gap-4 text-[12px] border-b border-slate-200 pb-2.5">
                              <div className="flex items-center gap-2">
                                <span className="text-slate-600 whitespace-nowrap">Deduction frequency</span>
                                <select
                                  disabled={!canEdit}
                                  value={ptUi.frequency}
                                  onChange={(e) =>
                                    updatePtUi(row, (prev) => ({
                                      ...prev,
                                      frequency: e.target.value as PtUiConfig['frequency'],
                                    }))
                                  }
                                  className="h-8 px-2.5 border border-slate-300 rounded-[6px] bg-white text-[12px] text-slate-800 disabled:bg-slate-100"
                                >
                                  <option value="Monthly">Monthly</option>
                                  <option value="Half-Yearly">Half-Yearly</option>
                                  <option value="Yearly">Yearly</option>
                                </select>
                              </div>
                              <div className="flex items-center gap-2">
                                <span className="text-slate-600 whitespace-nowrap">Extra month PT</span>
                                <select
                                  disabled={!canEdit}
                                  value={ptUi.extraMonth}
                                  onChange={(e) =>
                                    updatePtUi(row, (prev) => ({
                                      ...prev,
                                      extraMonth: e.target.value as PtUiConfig['extraMonth'],
                                    }))
                                  }
                                  className="h-8 px-2.5 border border-slate-300 rounded-[6px] bg-white text-[12px] text-slate-800 disabled:bg-slate-100"
                                >
                                  <option value="February">February</option>
                                  <option value="March">March</option>
                                  <option value="None">None</option>
                                </select>
                              </div>
                            </div>

                            {/* Side-by-side category columns */}
                            <div className="flex items-stretch gap-4">
                              {ptUi.categories.map((cat, cIdx) => (
                                <div
                                  key={cat.id}
                                  className={`flex flex-col gap-2 min-w-[290px] ${
                                    cIdx > 0 ? 'pl-4 border-l border-slate-200' : ''
                                  }`}
                                >
                                  {/* Category header: Category | × */}
                                  <div className="flex items-center justify-between gap-2 text-[12px]">
                                    <div className="flex items-center gap-1.5">
                                      <span className="text-slate-600">Category</span>
                                      <select
                                        disabled={!canEdit}
                                        value={cat.label}
                                        onChange={(e) =>
                                          updatePtUi(row, (prev) => ({
                                            ...prev,
                                            categories: prev.categories.map((c) =>
                                              c.id === cat.id
                                                ? { ...c, label: e.target.value as PtUiCategory['label'] }
                                                : c
                                            ),
                                          }))
                                        }
                                        className="h-8 px-2 border border-slate-300 rounded-[6px] bg-white text-[12px] text-slate-800 disabled:bg-slate-100"
                                      >
                                        <option value="Male">Male</option>
                                        <option value="Female">Female</option>
                                        <option value="Disabled">Disabled</option>
                                      </select>
                                    </div>
                                    {canEdit && ptUi.categories.length > 1 && (
                                      <button
                                        type="button"
                                        onClick={() =>
                                          updatePtUi(row, (prev) => ({
                                            ...prev,
                                            categories: prev.categories.filter((c) => c.id !== cat.id),
                                          }))
                                        }
                                        className="text-rose-600 hover:bg-rose-50 px-1.5 py-0.5 rounded-[4px] text-xs cursor-pointer"
                                        title="Remove category"
                                      >
                                        ×
                                      </button>
                                    )}
                                  </div>

                                  {/* Sub-headers: Range | Amt | Extra ₹ */}
                                  <div className="grid grid-cols-[1fr_64px_64px_20px] gap-1.5 text-[11px] font-medium text-slate-500 text-center">
                                    <span>Range</span>
                                    <span>Amt</span>
                                    <span>Extra ₹</span>
                                    <span />
                                  </div>

                                  {/* Slabs */}
                                  <div className="flex flex-col gap-1.5">
                                    {cat.slabs.map((slab, sIdx) => (
                                      <div
                                        key={sIdx}
                                        className="grid grid-cols-[1fr_64px_64px_20px] gap-1.5 items-center"
                                      >
                                        <div className="flex items-center gap-1">
                                          <input
                                            type="number"
                                            disabled={!canEdit}
                                            value={slab.min}
                                            onChange={(e) =>
                                              updatePtUi(row, (prev) => ({
                                                ...prev,
                                                categories: prev.categories.map((c) =>
                                                  c.id === cat.id
                                                    ? {
                                                        ...c,
                                                        slabs: c.slabs.map((s, i) =>
                                                          i === sIdx ? { ...s, min: e.target.value } : s
                                                        ),
                                                      }
                                                    : c
                                                ),
                                              }))
                                            }
                                            className="w-20 h-8 px-2 border border-slate-300 rounded-[6px] bg-white text-[12px] text-slate-800 disabled:bg-slate-100"
                                          />
                                          <span className="text-slate-400">–</span>
                                          <input
                                            type="text"
                                            placeholder="∞"
                                            disabled={!canEdit}
                                            value={slab.max}
                                            onChange={(e) =>
                                              updatePtUi(row, (prev) => ({
                                                ...prev,
                                                categories: prev.categories.map((c) =>
                                                  c.id === cat.id
                                                    ? {
                                                        ...c,
                                                        slabs: c.slabs.map((s, i) =>
                                                          i === sIdx ? { ...s, max: e.target.value } : s
                                                        ),
                                                      }
                                                    : c
                                                ),
                                              }))
                                            }
                                            className="w-20 h-8 px-2 border border-slate-300 rounded-[6px] bg-white text-[12px] text-slate-800 disabled:bg-slate-100"
                                          />
                                        </div>
                                        <input
                                          type="number"
                                          disabled={!canEdit}
                                          value={slab.amt}
                                          onChange={(e) =>
                                            updatePtUi(row, (prev) => ({
                                              ...prev,
                                              categories: prev.categories.map((c) =>
                                                c.id === cat.id
                                                  ? {
                                                      ...c,
                                                      slabs: c.slabs.map((s, i) =>
                                                        i === sIdx ? { ...s, amt: e.target.value } : s
                                                      ),
                                                    }
                                                  : c
                                              ),
                                            }))
                                          }
                                          className="w-16 h-8 px-2 border border-slate-300 rounded-[6px] bg-white text-[12px] text-slate-800 disabled:bg-slate-100"
                                        />
                                        <input
                                          type="number"
                                          placeholder="-"
                                          disabled={!canEdit || ptUi.extraMonth === 'None'}
                                          value={slab.extraAmt}
                                          onChange={(e) =>
                                            updatePtUi(row, (prev) => ({
                                              ...prev,
                                              categories: prev.categories.map((c) =>
                                                c.id === cat.id
                                                  ? {
                                                      ...c,
                                                      slabs: c.slabs.map((s, i) =>
                                                        i === sIdx ? { ...s, extraAmt: e.target.value } : s
                                                      ),
                                                    }
                                                  : c
                                              ),
                                            }))
                                          }
                                          className="w-16 h-8 px-2 border border-slate-300 rounded-[6px] bg-white text-[12px] text-slate-800 disabled:bg-slate-100"
                                        />
                                        {canEdit ? (
                                          <button
                                            type="button"
                                            onClick={() =>
                                              updatePtUi(row, (prev) => ({
                                                ...prev,
                                                categories: prev.categories.map((c) =>
                                                  c.id === cat.id
                                                    ? { ...c, slabs: c.slabs.filter((_, i) => i !== sIdx) }
                                                    : c
                                                ),
                                              }))
                                            }
                                            className="text-rose-600 hover:bg-rose-50 rounded-[4px] text-xs cursor-pointer"
                                            title="Remove slab"
                                          >
                                            ×
                                          </button>
                                        ) : (
                                          <span />
                                        )}
                                      </div>
                                    ))}
                                  </div>

                                  {/* Footer: + Add slab | + Add category */}
                                  {canEdit && (
                                    <div className="flex items-center justify-between pt-1 text-[12px]">
                                      <button
                                        type="button"
                                        onClick={() =>
                                          updatePtUi(row, (prev) => ({
                                            ...prev,
                                            categories: prev.categories.map((c) => {
                                              if (c.id !== cat.id) return c
                                              const prevMax =
                                                c.slabs.length > 0 ? Number(c.slabs[c.slabs.length - 1].max || 0) : -1
                                              const nextMin =
                                                Number.isFinite(prevMax) && prevMax >= 0 ? String(prevMax + 1) : '0'
                                              return {
                                                ...c,
                                                slabs: [...c.slabs, { min: nextMin, max: '', amt: '200', extraAmt: '' }],
                                              }
                                            }),
                                          }))
                                        }
                                        className="font-medium text-blue-600 hover:underline cursor-pointer"
                                      >
                                        + Add slab
                                      </button>
                                      {cIdx === ptUi.categories.length - 1 && ptUi.categories.length < 3 && (
                                        <button
                                          type="button"
                                          onClick={() =>
                                            updatePtUi(row, (prev) => {
                                              const used = new Set(prev.categories.map((c) => c.label))
                                              const nextLabel = (['Male', 'Female', 'Disabled'] as const).find(
                                                (l) => !used.has(l)
                                              )
                                              if (!nextLabel) return prev
                                              return {
                                                ...prev,
                                                categories: [
                                                  ...prev.categories,
                                                  {
                                                    id: nextLabel.toLowerCase(),
                                                    label: nextLabel,
                                                    slabs:
                                                      nextLabel === 'Female'
                                                        ? [
                                                            { min: '0', max: '25000', amt: '0', extraAmt: '' },
                                                            { min: '25001', max: '', amt: '200', extraAmt: '300' },
                                                          ]
                                                        : [{ min: '0', max: '', amt: '0', extraAmt: '' }],
                                                  },
                                                ],
                                              }
                                            })
                                          }
                                          className="font-medium text-blue-600 hover:underline cursor-pointer"
                                        >
                                          + Add category
                                        </button>
                                      )}
                                    </div>
                                  )}
                                </div>
                              ))}
                            </div>
                          </div>
                        )
                      })()}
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

      {showConfirmModal && (
        <div className="fixed inset-0 bg-slate-900/40 z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-[8px] border border-slate-200 shadow-xl w-full max-w-md overflow-hidden">
            <div className="px-5 py-3.5 border-b border-slate-200 flex items-center justify-between">
              <h3 className="text-[15px] font-semibold text-slate-900">
                Confirm Statutory Rule Changes (Effective {effectiveMonth})
              </h3>
              <button
                type="button"
                onClick={() => setShowConfirmModal(false)}
                className="text-slate-400 hover:text-slate-700 cursor-pointer"
              >
                <span className="material-symbols-outlined text-[20px]">close</span>
              </button>
            </div>
            <div className="p-5 space-y-2.5 text-[13px] max-h-[60vh] overflow-auto">
              <p className="text-slate-600">
                Save changes for the following branch(es) effective from{' '}
                <strong className="text-slate-900">{effectiveMonth}</strong>?
              </p>
              <ul className="list-disc pl-5 space-y-1 text-slate-800">
                {pendingChangesList.map((item) => (
                  <li key={item.row.id} className="font-medium">
                    {item.row.branch_name || item.row.branch_state}
                  </li>
                ))}
              </ul>
            </div>
            <div className="px-5 py-3 bg-slate-50 border-t border-slate-200 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setShowConfirmModal(false)}
                className="h-9 px-3.5 text-[13px] font-medium text-slate-700 bg-white border border-slate-300 rounded-[6px] cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={isSaving}
                onClick={() => void handleConfirmSaveAll()}
                className="h-9 px-4 text-[13px] font-semibold text-white bg-emerald-600 hover:bg-emerald-700 rounded-[6px] disabled:opacity-50 cursor-pointer"
              >
                {isSaving ? 'Saving...' : 'Confirm & Save'}
              </button>
            </div>
          </div>
        </div>
      )}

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
