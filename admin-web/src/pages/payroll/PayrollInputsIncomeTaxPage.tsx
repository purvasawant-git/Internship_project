import { useState } from 'react'
import { useToast } from '../../components/common/Toast'
import { ShowHelpButton, PageHelpBanner } from '../../components/common/PageHelpBanner'
import { PayrollRefreshButton } from '../../components/common/PayrollRefreshButton'
import { PayrollSuperAdminFilters } from '../../components/payroll/PayrollSuperAdminFilters'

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
  id: string
  branchState: string
  regime: string
  pf: { rate: number; base: DeductionBase }
  esic: { rate: number; base: DeductionBase }
  pt: PtSlabConfig
  customCols: Record<string, { rate: number; base: DeductionBase }>
}

export interface CustomColumn {
  id: string
  title: string
  defaultRate: number
  defaultBase: DeductionBase
}

const INITIAL_ROWS: TaxRegimeRow[] = [
  {
    id: 'row-1',
    branchState: 'Ahmedabad (Gujarat)',
    regime: 'New Regime (Sec 115BAC)',
    pf: { rate: 12.0, base: 'Gross' },
    esic: { rate: 0.75, base: 'Gross' },
    pt: { operator: 'Greater than', threshold: 7500, rate: 2.0, gender: 'Male' },
    customCols: {},
  },
  {
    id: 'row-2',
    branchState: 'Mumbai (Maharashtra)',
    regime: 'New Regime (Sec 115BAC)',
    pf: { rate: 12.0, base: 'Gross' },
    esic: { rate: 0.75, base: 'Gross' },
    pt: { operator: 'Greater than', threshold: 7500, rate: 2.5, gender: 'Male' },
    customCols: {},
  },
  {
    id: 'row-3',
    branchState: 'Delhi (Delhi)',
    regime: 'New Regime (Sec 115BAC)',
    pf: { rate: 12.0, base: 'Gross' },
    esic: { rate: 0.75, base: 'Gross' },
    pt: { operator: 'Less than', threshold: 7500, rate: 0.0, gender: 'Female' },
    customCols: {},
  },
  {
    id: 'row-4',
    branchState: 'Bangalore (Karnataka)',
    regime: 'New Regime (Sec 115BAC)',
    pf: { rate: 12.0, base: 'Gross' },
    esic: { rate: 0.75, base: 'Gross' },
    pt: { operator: 'Greater than', threshold: 15000, rate: 2.0, gender: 'Male' },
    customCols: {},
  },
  {
    id: 'row-5',
    branchState: 'Pune (Maharashtra)',
    regime: 'New Regime (Sec 115BAC)',
    pf: { rate: 12.0, base: 'Gross' },
    esic: { rate: 0.75, base: 'Gross' },
    pt: { operator: 'Greater than', threshold: 25000, rate: 2.5, gender: 'Female' },
    customCols: {},
  },
  {
    id: 'row-6',
    branchState: 'Hyderabad (Telangana)',
    regime: 'New Regime (Sec 115BAC)',
    pf: { rate: 12.0, base: 'Gross' },
    esic: { rate: 0.75, base: 'Gross' },
    pt: { operator: 'Equal to', threshold: 7500, rate: 1.5, gender: 'Male' },
    customCols: {},
  },
]

const BRANCH_STATE_OPTIONS = [
  'Ahmedabad (Gujarat)',
  'Mumbai (Maharashtra)',
  'Delhi (Delhi)',
  'Bangalore (Karnataka)',
  'Pune (Maharashtra)',
  'Hyderabad (Telangana)',
  'Chennai (Tamil Nadu)',
  'Kolkata (West Bengal)',
]

export default function PayrollInputsIncomeTaxPage() {
  const { showToast } = useToast()
  const [search, setSearch] = useState('')
  const [selectedBranch, setSelectedBranch] = useState('All Branches')
  const [selectedCategory, setSelectedCategory] = useState('All Categories')
  const [showHelp, setShowHelp] = useState(false)

  // Rows state: Fully editable in-table
  const [rows, setRows] = useState<TaxRegimeRow[]>(INITIAL_ROWS)

  // Top header values: Manually editable directly within the table
  const [pfHeader, setPfHeader] = useState('PF (Provident Fund)')
  const [esicHeader, setEsicHeader] = useState('ESIC')
  const [ptHeader, setPtHeader] = useState('PT (Professional Tax)')

  // Dynamic custom columns added via top right "+ Add Column" button
  const [customColumns, setCustomColumns] = useState<CustomColumn[]>([])

  // ── Handlers for In-Cell Editing ──
  const updateRowRate = (
    rowId: string,
    field: 'pf' | 'esic',
    newRate: number
  ) => {
    setRows((prev) =>
      prev.map((r) =>
        r.id === rowId
          ? { ...r, [field]: { ...r[field], rate: newRate } }
          : r
      )
    )
  }

  const updateRowBase = (
    rowId: string,
    field: 'pf' | 'esic',
    newBase: DeductionBase
  ) => {
    setRows((prev) =>
      prev.map((r) =>
        r.id === rowId
          ? { ...r, [field]: { ...r[field], base: newBase } }
          : r
      )
    )
  }

  const updateRowPt = (rowId: string, patch: Partial<PtSlabConfig>) => {
    setRows((prev) =>
      prev.map((r) =>
        r.id === rowId ? { ...r, pt: { ...r.pt, ...patch } } : r
      )
    )
  }

  const updateRowCustomRate = (rowId: string, colId: string, newRate: number) => {
    setRows((prev) =>
      prev.map((r) => {
        if (r.id !== rowId) return r
        const existing = r.customCols[colId] || { rate: 0, base: 'Gross' }
        return {
          ...r,
          customCols: {
            ...r.customCols,
            [colId]: { ...existing, rate: newRate },
          },
        }
      })
    )
  }

  const updateRowCustomBase = (
    rowId: string,
    colId: string,
    newBase: DeductionBase
  ) => {
    setRows((prev) =>
      prev.map((r) => {
        if (r.id !== rowId) return r
        const existing = r.customCols[colId] || { rate: 0, base: 'Gross' }
        return {
          ...r,
          customCols: {
            ...r.customCols,
            [colId]: { ...existing, base: newBase },
          },
        }
      })
    )
  }

  const updateBranchState = (rowId: string, val: string) => {
    setRows((prev) =>
      prev.map((r) => (r.id === rowId ? { ...r, branchState: val } : r))
    )
  }

  const handleDeleteRow = (rowId: string) => {
    setRows((prev) => prev.filter((r) => r.id !== rowId))
    showToast('State tax configuration row removed', 'info')
  }

  // ── In-Table Add New State Row ──
  const handleAddNewRow = () => {
    const newId = `row-${Date.now()}`
    const newRow: TaxRegimeRow = {
      id: newId,
      branchState: 'Mumbai (Maharashtra)',
      regime: 'New Regime (Sec 115BAC)',
      pf: { rate: 12.0, base: 'Gross' },
      esic: { rate: 0.75, base: 'Gross' },
      pt: { operator: 'Greater than', threshold: 7500, rate: 2.0, gender: 'Male' },
      customCols: {},
    }
    setRows((prev) => [...prev, newRow])
    showToast('New state tax configuration row added', 'success')
  }

  // ── Top Right Button to Add Column to Table ──
  const handleAddColumn = () => {
    const colId = `col-${Date.now()}`
    const colNum = customColumns.length + 1
    const newCol: CustomColumn = {
      id: colId,
      title: colNum === 1 ? 'LWF (Labor Welfare)' : `Custom Deduction ${colNum}`,
      defaultRate: 0.2,
      defaultBase: 'Gross',
    }

    setCustomColumns((prev) => [...prev, newCol])

    // Pre-populate existing rows with default
    setRows((prev) =>
      prev.map((r) => ({
        ...r,
        customCols: {
          ...r.customCols,
          [colId]: { rate: newCol.defaultRate, base: newCol.defaultBase },
        },
      }))
    )

    showToast(`Column "${newCol.title}" added to table`, 'success')
  }

  const handleUpdateColumnTitle = (colId: string, newTitle: string) => {
    setCustomColumns((prev) =>
      prev.map((c) => (c.id === colId ? { ...c, title: newTitle } : c))
    )
  }

  const handleDeleteColumn = (colId: string) => {
    setCustomColumns((prev) => prev.filter((c) => c.id !== colId))
    showToast('Column removed from table', 'info')
  }

  // Filtered rows by search and branch
  const filteredRows = rows.filter((r) => {
    const matchesSearch =
      r.branchState.toLowerCase().includes(search.toLowerCase()) ||
      r.regime.toLowerCase().includes(search.toLowerCase())
    const matchesBranch =
      selectedBranch === 'All Branches' ||
      r.branchState.toLowerCase().includes(selectedBranch.toLowerCase())
    return matchesSearch && matchesBranch
  })

  return (
    <div className="flex-1 flex flex-col min-h-[calc(100vh-3.75rem)] bg-white font-sans">
      {/* ── Top Bar ── */}
      <div className="shrink-0 bg-white border-b border-slate-200 px-3 sm:px-6 py-2.5 shadow-2xs z-30 flex items-center justify-between">
        <div className="flex items-center gap-1.5 text-xs select-none">
          <span className="font-medium text-slate-500">Payroll</span>
          <span className="text-slate-300">/</span>
          <span className="font-medium text-slate-500">Payroll Inputs</span>
          <span className="text-slate-300">/</span>
          <span className="font-bold text-slate-900">Income Tax</span>
        </div>
        <div className="flex items-center gap-2">
          <PayrollRefreshButton label="Income tax rules refreshed" />
          <ShowHelpButton isOpen={showHelp} onToggle={() => setShowHelp((prev) => !prev)} />
        </div>
      </div>

      {/* Page Help Description */}
      <PageHelpBanner isOpen={showHelp}>
        On the <strong className="font-semibold text-slate-800">Income Tax & Statutory Computations</strong> page, configure state-level tax regimes and statutory contribution rules. Update formula rates (% × Gross/Net) for PF, ESIC, and PT directly within cells, customize column names, or add new columns.
      </PageHelpBanner>

      {/* ── Super Admin Branch & Category Filters + Search & Add Column ── */}
      <PayrollSuperAdminFilters
        selectedBranch={selectedBranch}
        onBranchChange={setSelectedBranch}
        selectedCategory={selectedCategory}
        onCategoryChange={setSelectedCategory}
        search={search}
        onSearchChange={setSearch}
        searchPlaceholder="Search branch or state..."
        rightContent={
          <button
            type="button"
            onClick={handleAddColumn}
            className="h-8 px-3 py-1 text-xs font-bold text-white bg-rose-600 hover:bg-rose-700 rounded-lg shadow-2xs transition-colors cursor-pointer flex items-center gap-1.5"
            title="Add a new statutory computation column to the table"
          >
            <span className="material-symbols-outlined text-[15px]">view_column</span>
            <span>+ Add Column</span>
          </button>
        }
      />

      {/* ── Full-Width Edge-to-Edge Fluid Table ── */}
      <div className="flex-1 flex flex-col bg-white overflow-hidden">
        <div className="flex-1 overflow-auto">
          <table className="w-full text-left border-collapse min-w-[980px]">
            <thead>
              <tr className="bg-[#eef2f6] border-b border-slate-300 text-xs font-semibold text-slate-700 select-none sticky top-0 z-20">
                <th className="py-3 px-4 w-14 text-center text-slate-600 border-r border-slate-300/80">#</th>

                {/* Branch / State */}
                <th className="py-3 px-4 w-56 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group">
                  <div className="flex items-center justify-between gap-1">
                    <span>Branch / State</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      arrow_upward
                    </span>
                  </div>
                </th>

                {/* PF Header */}
                <th className="py-3 px-4 text-center w-52 border-r border-slate-300/80">
                  <div className="flex items-center justify-center gap-1">
                    <input
                      type="text"
                      value={pfHeader}
                      onChange={(e) => setPfHeader(e.target.value)}
                      title="Click to edit header name"
                      className="text-xs font-semibold text-slate-700 bg-transparent border-b border-transparent hover:border-slate-400 focus:border-slate-600 focus:bg-transparent text-center px-1 rounded transition-colors focus:outline-none"
                    />
                  </div>
                </th>

                {/* ESIC Header */}
                <th className="py-3 px-4 text-center w-52 border-r border-slate-300/80">
                  <div className="flex items-center justify-center gap-1">
                    <input
                      type="text"
                      value={esicHeader}
                      onChange={(e) => setEsicHeader(e.target.value)}
                      title="Click to edit header name"
                      className="text-xs font-semibold text-slate-700 bg-transparent border-b border-transparent hover:border-slate-400 focus:border-slate-600 focus:bg-transparent text-center px-1 rounded transition-colors focus:outline-none"
                    />
                  </div>
                </th>

                {/* PT Header */}
                <th className="py-3 px-4 text-center min-w-[350px] border-r border-slate-300/80">
                  <div className="flex items-center justify-center gap-1">
                    <input
                      type="text"
                      value={ptHeader}
                      onChange={(e) => setPtHeader(e.target.value)}
                      title="Click to edit header name"
                      className="text-xs font-semibold text-slate-700 bg-transparent border-b border-transparent hover:border-slate-400 focus:border-slate-600 focus:bg-transparent text-center px-1 rounded transition-colors focus:outline-none"
                    />
                  </div>
                </th>

                {/* Dynamic Custom Added Columns (Manually editable within table) */}
                {customColumns.map((col) => (
                  <th
                    key={col.id}
                    className="py-3 px-3 text-center w-56 border-r border-slate-300/80 bg-blue-50/40"
                  >
                    <div className="flex items-center justify-center gap-1">
                      <input
                        type="text"
                        value={col.title}
                        onChange={(e) => handleUpdateColumnTitle(col.id, e.target.value)}
                        title="Click to edit column title"
                        className="text-xs font-semibold text-blue-900 bg-transparent border-b border-blue-200 hover:border-blue-400 focus:border-blue-600 focus:bg-transparent text-center px-1 rounded transition-colors focus:outline-none"
                      />
                      <button
                        type="button"
                        onClick={() => handleDeleteColumn(col.id)}
                        title="Delete column"
                        className="text-slate-400 hover:text-rose-600 cursor-pointer p-0.5 ml-1"
                      >
                        ✕
                      </button>
                    </div>
                  </th>
                ))}

                {/* Action Column */}
                <th className="py-3 px-3 text-center w-16 text-slate-600">
                  <span>Action</span>
                </th>
              </tr>
            </thead>

            <tbody className="divide-y divide-slate-100 text-xs">
              {filteredRows.map((r, idx) => (
                <tr key={r.id} className="hover:bg-slate-50/80 transition-colors">
                  {/* Row index */}
                  <td className="py-3.5 px-3 text-center text-slate-400 font-mono text-xs border-r border-slate-100">
                    {idx + 1}
                  </td>

                  {/* Branch / State (Editable selector) */}
                  <td className="py-3.5 px-4 border-r border-slate-100">
                    <select
                      value={r.branchState}
                      onChange={(e) => updateBranchState(r.id, e.target.value)}
                      className="w-full h-7 px-2 text-xs font-semibold rounded border border-slate-200 bg-white text-slate-800 hover:border-slate-400 focus:outline-none focus:ring-1 focus:ring-slate-800 cursor-pointer shadow-2xs"
                    >
                      {BRANCH_STATE_OPTIONS.map((opt) => (
                        <option key={opt} value={opt}>
                          {opt}
                        </option>
                      ))}
                    </select>
                  </td>

                  {/* PF: (__% x dropdown(gross / net)) */}
                  <td className="py-3.5 px-3 border-r border-slate-100">
                    <div className="flex items-center justify-center gap-1.5">
                      <div className="relative flex items-center">
                        <input
                          type="number"
                          step="0.1"
                          min="0"
                          max="100"
                          value={r.pf.rate}
                          onChange={(e) => updateRowRate(r.id, 'pf', parseFloat(e.target.value) || 0)}
                          className="w-14 h-7 text-center rounded border border-slate-300 bg-white font-mono text-xs font-bold text-slate-800 focus:outline-none focus:ring-1 focus:ring-slate-800 pr-3.5 shadow-2xs"
                        />
                        <span className="absolute right-1 text-[10px] text-slate-400 font-bold pointer-events-none">%</span>
                      </div>
                      <span className="text-slate-400 font-semibold text-xs">×</span>
                      <select
                        value={r.pf.base}
                        onChange={(e) => updateRowBase(r.id, 'pf', e.target.value as DeductionBase)}
                        className="h-7 px-2 text-xs rounded border border-slate-300 bg-white font-semibold text-slate-700 hover:border-slate-400 focus:outline-none focus:ring-1 focus:ring-slate-800 cursor-pointer shadow-2xs"
                      >
                        <option value="Gross">Gross</option>
                        <option value="Net">Net</option>
                        <option value="Basic">Basic</option>
                      </select>
                    </div>
                  </td>

                  {/* ESIC: (__% x dropdown(gross / net)) */}
                  <td className="py-3.5 px-3 border-r border-slate-100">
                    <div className="flex items-center justify-center gap-1.5">
                      <div className="relative flex items-center">
                        <input
                          type="number"
                          step="0.05"
                          min="0"
                          max="100"
                          value={r.esic.rate}
                          onChange={(e) => updateRowRate(r.id, 'esic', parseFloat(e.target.value) || 0)}
                          className="w-14 h-7 text-center rounded border border-slate-300 bg-white font-mono text-xs font-bold text-slate-800 focus:outline-none focus:ring-1 focus:ring-slate-800 pr-3.5 shadow-2xs"
                        />
                        <span className="absolute right-1 text-[10px] text-slate-400 font-bold pointer-events-none">%</span>
                      </div>
                      <span className="text-slate-400 font-semibold text-xs">×</span>
                      <select
                        value={r.esic.base}
                        onChange={(e) => updateRowBase(r.id, 'esic', e.target.value as DeductionBase)}
                        className="h-7 px-2 text-xs rounded border border-slate-300 bg-white font-semibold text-slate-700 hover:border-slate-400 focus:outline-none focus:ring-1 focus:ring-slate-800 cursor-pointer shadow-2xs"
                      >
                        <option value="Gross">Gross</option>
                        <option value="Net">Net</option>
                        <option value="Basic">Basic</option>
                      </select>
                    </div>
                  </td>

                  {/* PT: (greater than/less than/equal to - 7500 - __% - for - male/female) */}
                  <td className="py-3.5 px-3 border-r border-slate-100">
                    <div className="flex items-center justify-center gap-1.5 flex-nowrap">
                      <select
                        value={r.pt.operator}
                        onChange={(e) => updateRowPt(r.id, { operator: e.target.value as PtOperator })}
                        className="h-7 px-1.5 text-[11px] rounded border border-slate-300 bg-white font-semibold text-slate-700 hover:border-slate-400 focus:outline-none focus:ring-1 focus:ring-slate-800 cursor-pointer shadow-2xs"
                      >
                        <option value="Greater than">Greater than</option>
                        <option value="Less than">Less than</option>
                        <option value="Equal to">Equal to</option>
                      </select>

                      <input
                        type="number"
                        min="0"
                        value={r.pt.threshold}
                        onChange={(e) => updateRowPt(r.id, { threshold: parseInt(e.target.value, 10) || 0 })}
                        className="w-16 h-7 px-1.5 text-center rounded border border-slate-300 bg-white font-mono text-xs font-bold text-slate-800 focus:outline-none focus:ring-1 focus:ring-slate-800 shadow-2xs"
                      />

                      <div className="relative flex items-center">
                        <input
                          type="number"
                          step="0.1"
                          min="0"
                          max="100"
                          value={r.pt.rate}
                          onChange={(e) => updateRowPt(r.id, { rate: parseFloat(e.target.value) || 0 })}
                          className="w-14 h-7 text-center rounded border border-slate-300 bg-white font-mono text-xs font-bold text-slate-800 focus:outline-none focus:ring-1 focus:ring-slate-800 pr-3.5 shadow-2xs"
                        />
                        <span className="absolute right-1 text-[10px] text-slate-400 font-bold pointer-events-none">%</span>
                      </div>

                      <span className="text-[11px] font-medium text-slate-500">for</span>

                      <select
                        value={r.pt.gender}
                        onChange={(e) => updateRowPt(r.id, { gender: e.target.value as PtGender })}
                        className="h-7 px-1.5 text-[11px] rounded border border-slate-300 bg-white font-semibold text-slate-700 hover:border-slate-400 focus:outline-none focus:ring-1 focus:ring-slate-800 cursor-pointer shadow-2xs"
                      >
                        <option value="Male">Male</option>
                        <option value="Female">Female</option>
                      </select>
                    </div>
                  </td>

                  {/* Dynamic Custom Column Cells */}
                  {customColumns.map((col) => {
                    const cellVal = r.customCols[col.id] || {
                      rate: col.defaultRate,
                      base: col.defaultBase,
                    }
                    return (
                      <td
                        key={col.id}
                        className="py-3.5 px-3 bg-blue-50/10 border-r border-slate-100"
                      >
                        <div className="flex items-center justify-center gap-1.5">
                          <div className="relative flex items-center">
                            <input
                              type="number"
                              step="0.05"
                              min="0"
                              max="100"
                              value={cellVal.rate}
                              onChange={(e) =>
                                updateRowCustomRate(
                                  r.id,
                                  col.id,
                                  parseFloat(e.target.value) || 0
                                )
                              }
                              className="w-14 h-7 text-center rounded border border-slate-300 bg-white font-mono text-xs font-bold text-slate-800 focus:outline-none focus:ring-1 focus:ring-slate-800 pr-3.5 shadow-2xs"
                            />
                            <span className="absolute right-1 text-[10px] text-slate-400 font-bold pointer-events-none">%</span>
                          </div>
                          <span className="text-slate-400 font-semibold text-xs">×</span>
                          <select
                            value={cellVal.base}
                            onChange={(e) =>
                              updateRowCustomBase(
                                r.id,
                                col.id,
                                e.target.value as DeductionBase
                              )
                            }
                            className="h-7 px-2 text-xs rounded border border-slate-300 bg-white font-semibold text-slate-700 hover:border-slate-400 focus:outline-none focus:ring-1 focus:ring-slate-800 cursor-pointer shadow-2xs"
                          >
                            <option value="Gross">Gross</option>
                            <option value="Net">Net</option>
                            <option value="Basic">Basic</option>
                          </select>
                        </div>
                      </td>
                    )
                  })}

                  {/* Action Column: Delete Row */}
                  <td className="py-3 px-3 text-center">
                    <button
                      type="button"
                      onClick={() => handleDeleteRow(r.id)}
                      title="Remove state rule"
                      className="p-1 rounded text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition-colors cursor-pointer"
                    >
                      <span className="material-symbols-outlined text-[16px]">delete</span>
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>

          {/* Table Footer: Total State Rules + Add State / Branch Row */}
          <div className="px-5 py-3 border-t border-slate-200 bg-white flex items-center justify-between text-xs text-slate-600">
            <span className="font-semibold select-none">
              Total State Configurations: {filteredRows.length}
            </span>

            <button
              type="button"
              onClick={handleAddNewRow}
              className="text-xs text-rose-600 hover:text-rose-700 font-semibold flex items-center gap-1 cursor-pointer"
            >
              <span className="material-symbols-outlined text-[15px]">add</span>
              <span>Add New Branch/State</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
