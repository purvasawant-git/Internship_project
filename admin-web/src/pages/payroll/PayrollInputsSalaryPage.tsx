import { useState, useMemo } from 'react'
import {
  STEADY_DRIVERS,
  PAYROLL_BRANCHES,
  PAYROLL_CATEGORIES,
  type DriverPayrollProfile,
} from '../../data/payrollData'
import { useToast } from '../../components/common/Toast'
import { ShowHelpButton, PageHelpBanner } from '../../components/common/PageHelpBanner'
import { PayrollRefreshButton } from '../../components/common/PayrollRefreshButton'
import { EditableNumberCell } from '../../components/common/EditableNumberCell'
import { PayrollSuperAdminFilters } from '../../components/payroll/PayrollSuperAdminFilters'

type EditableField = 'basic' | 'hra' | 'convenience' | 'otherAllowance'

type SortColumn =
  | 'idx'
  | 'empCode'
  | 'name'
  | 'basic'
  | 'hra'
  | 'convenience'
  | 'otherAllowance'
  | 'totalPackage'

export default function PayrollInputsSalaryPage() {
  const { showToast } = useToast()
  const [drivers, setDrivers] = useState<DriverPayrollProfile[]>(STEADY_DRIVERS)
  const [search, setSearch] = useState('')
  const [selectedBranch, setSelectedBranch] = useState('All Branches')
  const [selectedCategory, setSelectedCategory] = useState('All Categories')
  const [showHelp, setShowHelp] = useState(false)
  const [showAddModal, setShowAddModal] = useState(false)
  const [addForm, setAddForm] = useState({
    empCode: '',
    name: '',
    branch: 'Mumbai',
    category: 'STR - Novotel',
    state: 'Maharashtra' as 'Maharashtra' | 'Gujarat' | 'Karnataka',
    gender: 'Male' as 'Male' | 'Female',
    basic: 11632,
    hra: 2326,
    convenience: 1600,
    otherAllowance: 8000,
  })

  // Save inline cell edit
  const handleUpdateSalaryField = (empCode: string, field: EditableField, numValue: number) => {
    setDrivers((prev) =>
      prev.map((d) => {
        if (d.empCode !== empCode) return d

        const updated = {
          ...d,
          [field]: numValue,
        }

        updated.totalPackage =
          Number(updated.basic) +
          Number(updated.hra) +
          Number(updated.convenience) +
          Number(updated.otherAllowance)

        return updated
      })
    )

    showToast(`Updated ${field.toUpperCase()} to ₹${numValue.toLocaleString('en-IN')}`, 'success')
  }

  // Sorting state
  const [sortField, setSortField] = useState<SortColumn | null>(null)
  const [sortDirection, setSortDirection] = useState<'asc' | 'desc'>('asc')

  // Filtered and Sorted Drivers
  const processedDrivers = useMemo(() => {
    let result = drivers.filter((d) => {
      const matchesSearch =
        d.name.toLowerCase().includes(search.toLowerCase()) ||
        d.empCode.toLowerCase().includes(search.toLowerCase())

      const matchesBranch =
        selectedBranch === 'All Branches' ||
        d.branch.toLowerCase() === selectedBranch.toLowerCase()

      const matchesCategory =
        selectedCategory === 'All Categories' ||
        d.category.toLowerCase() === selectedCategory.toLowerCase()

      return matchesSearch && matchesBranch && matchesCategory
    })

    if (sortField) {
      result = [...result].sort((a, b) => {
        let valA: string | number = ''
        let valB: string | number = ''

        switch (sortField) {
          case 'empCode':
            valA = a.empCode
            valB = b.empCode
            break
          case 'name':
            valA = a.name
            valB = b.name
            break
          case 'basic':
            valA = a.basic
            valB = b.basic
            break
          case 'hra':
            valA = a.hra
            valB = b.hra
            break
          case 'convenience':
            valA = a.convenience
            valB = b.convenience
            break
          case 'otherAllowance':
            valA = a.otherAllowance
            valB = b.otherAllowance
            break
          case 'totalPackage':
            valA = a.totalPackage
            valB = b.totalPackage
            break
          default:
            return 0
        }

        if (typeof valA === 'number' && typeof valB === 'number') {
          return sortDirection === 'asc' ? valA - valB : valB - valA
        }

        const comp = String(valA).localeCompare(String(valB))
        return sortDirection === 'asc' ? comp : -comp
      })
    }

    return result
  }, [drivers, search, selectedBranch, selectedCategory, sortField, sortDirection])

  // Sorting toggle
  const handleSort = (field: SortColumn) => {
    if (sortField === field) {
      setSortDirection((prev) => (prev === 'asc' ? 'desc' : 'asc'))
    } else {
      setSortField(field)
      setSortDirection('asc')
    }
  }

  const handleAddDriver = (e: React.FormEvent) => {
    e.preventDefault()
    const code = addForm.empCode.trim() || `AR-DRV-${Math.floor(1000 + Math.random() * 9000)}`
    const driverName = addForm.name.trim().toUpperCase()
    if (!driverName) return
    const totalPackage =
      Number(addForm.basic) +
      Number(addForm.hra) +
      Number(addForm.convenience) +
      Number(addForm.otherAllowance)

    const newDriver: DriverPayrollProfile = {
      empCode: code,
      name: driverName,
      designation: 'Driver',
      branch: addForm.branch,
      category: addForm.category,
      state: addForm.state,
      gender: addForm.gender,
      doj: '01/05/2026',
      pan: 'PENDING00A',
      pfNo: `MH/41246/${Math.floor(1000 + Math.random() * 9000)}`,
      esicNo: String(Math.floor(5000000 + Math.random() * 900000)),
      uan: String(Math.floor(100290810000 + Math.random() * 90000)),
      bankName: 'HDFC Bank',
      bankAccount: String(Math.floor(50100000000000 + Math.random() * 90000000000)),
      basic: Number(addForm.basic) || 0,
      hra: Number(addForm.hra) || 0,
      convenience: Number(addForm.convenience) || 0,
      otherAllowance: Number(addForm.otherAllowance) || 0,
      totalPackage,
    }

    setDrivers((prev) => [newDriver, ...prev])
    setShowAddModal(false)
    setAddForm({
      empCode: '',
      name: '',
      branch: 'Mumbai',
      category: 'STR - Novotel',
      state: 'Maharashtra',
      gender: 'Male',
      basic: 11632,
      hra: 2326,
      convenience: 1600,
      otherAllowance: 8000,
    })
    showToast(`Added driver ${newDriver.name} (${newDriver.empCode})`, 'success')
  }

  return (
    <div className="flex-1 flex flex-col min-h-[calc(100vh-3.75rem)] bg-white">
      {/* ── Top Bar ── */}
      <div className="shrink-0 bg-white border-b border-slate-200 px-3 sm:px-6 py-2.5 shadow-2xs z-30 flex items-center justify-between">
        <div className="flex items-center gap-1.5 text-xs select-none">
          <span className="font-medium text-slate-500">Payroll</span>
          <span className="text-slate-300">/</span>
          <span className="font-medium text-slate-500">Payroll Inputs</span>
          <span className="text-slate-300">/</span>
          <span className="font-bold text-slate-900">Salary</span>
        </div>
        <div className="flex items-center gap-3">
          <div className="text-xs text-slate-500">
            Showing <strong>{processedDrivers.length}</strong> drivers
          </div>
          <PayrollRefreshButton label="Salary data refreshed" />
          <ShowHelpButton isOpen={showHelp} onToggle={() => setShowHelp((prev) => !prev)} />
        </div>
      </div>

      {/* Page Help Description */}
      <PageHelpBanner isOpen={showHelp}>
        On the <strong className="font-semibold text-slate-800">Salary</strong> page, review and manage monthly compensation packages for all drivers. Inspect breakdown components including Basic, HRA, Convenience, and Other Allowance. <strong className="text-blue-700">Double-click any salary value to edit it directly</strong>.
      </PageHelpBanner>

      {/* ── Super Admin Branch & Category Filters + Search ── */}
      <PayrollSuperAdminFilters
        selectedBranch={selectedBranch}
        onBranchChange={setSelectedBranch}
        selectedCategory={selectedCategory}
        onCategoryChange={setSelectedCategory}
        search={search}
        onSearchChange={setSearch}
        searchPlaceholder="Search driver name, ID, category..."
        rightContent={
          <button
            type="button"
            onClick={() => setShowAddModal(true)}
            className="h-8 px-3 py-1 text-xs font-bold text-white bg-rose-600 hover:bg-rose-700 rounded-lg shadow-2xs transition-colors cursor-pointer flex items-center gap-1"
          >
            <span className="material-symbols-outlined text-[15px]">add</span>
            <span>Add Driver</span>
          </button>
        }
      />

      {/* ── Full-Width Edge-to-Edge Fluid Table matching img2 Theme ── */}
      <div className="flex-1 flex flex-col bg-white overflow-hidden">
        <div className="flex-1 overflow-auto">
          <table className="w-full text-left border-collapse min-w-[950px]">
            <thead>
              {/* Table Header matching Image 2 Theme: soft blue-gray background (#eef2f6) with subtle vertical borders */}
              <tr className="bg-[#eef2f6] border-b border-slate-300 text-xs font-semibold text-slate-700 select-none sticky top-0 z-20">
                {/* Driver ID */}
                <th
                  onClick={() => handleSort('empCode')}
                  className="bg-[#eef2f6] py-3 px-4 w-36 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group"
                >
                  <div className="flex items-center justify-between gap-1">
                    <span>Driver ID</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      {sortField === 'empCode' && sortDirection === 'desc'
                        ? 'arrow_downward'
                        : 'arrow_upward'}
                    </span>
                  </div>
                </th>

                {/* Name */}
                <th
                  onClick={() => handleSort('name')}
                  className="bg-[#eef2f6] py-3 px-4 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group"
                >
                  <div className="flex items-center justify-between gap-1">
                    <span>Name</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      {sortField === 'name' && sortDirection === 'desc'
                        ? 'arrow_downward'
                        : 'arrow_upward'}
                    </span>
                  </div>
                </th>

                {/* Basic */}
                <th
                  onClick={() => handleSort('basic')}
                  className="bg-[#eef2f6] py-3 px-4 text-right w-32 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group"
                >
                  <div className="flex items-center justify-end gap-1">
                    <span>Basic</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      {sortField === 'basic' && sortDirection === 'desc'
                        ? 'arrow_downward'
                        : 'arrow_upward'}
                    </span>
                  </div>
                </th>

                {/* HRA */}
                <th
                  onClick={() => handleSort('hra')}
                  className="bg-[#eef2f6] py-3 px-4 text-right w-32 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group"
                >
                  <div className="flex items-center justify-end gap-1">
                    <span>HRA</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      {sortField === 'hra' && sortDirection === 'desc'
                        ? 'arrow_downward'
                        : 'arrow_upward'}
                    </span>
                  </div>
                </th>

                {/* Convenience */}
                <th
                  onClick={() => handleSort('convenience')}
                  className="bg-[#eef2f6] py-3 px-4 text-right w-36 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group"
                >
                  <div className="flex items-center justify-end gap-1">
                    <span>Convenience</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      {sortField === 'convenience' && sortDirection === 'desc'
                        ? 'arrow_downward'
                        : 'arrow_upward'}
                    </span>
                  </div>
                </th>

                {/* Other Allowance */}
                <th
                  onClick={() => handleSort('otherAllowance')}
                  className="bg-[#eef2f6] py-3 px-4 text-right w-36 border-r border-slate-300/80 cursor-pointer hover:bg-[#e4ebf3] transition-colors group"
                >
                  <div className="flex items-center justify-end gap-1">
                    <span className="leading-tight">Other Allowance</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      {sortField === 'otherAllowance' && sortDirection === 'desc'
                        ? 'arrow_downward'
                        : 'arrow_upward'}
                    </span>
                  </div>
                </th>

                {/* Total */}
                <th
                  onClick={() => handleSort('totalPackage')}
                  className="bg-[#eef2f6] py-3 px-5 text-right w-36 cursor-pointer hover:bg-[#e4ebf3] transition-colors group font-bold text-slate-800"
                >
                  <div className="flex items-center justify-end gap-1">
                    <span>Total</span>
                    <span className="material-symbols-outlined text-[8px] opacity-0 group-hover:opacity-100 transition-opacity text-slate-700">
                      {sortField === 'totalPackage' && sortDirection === 'desc'
                        ? 'arrow_downward'
                        : 'arrow_upward'}
                    </span>
                  </div>
                </th>
              </tr>
            </thead>

            <tbody className="divide-y divide-slate-100 text-xs">
              {processedDrivers.map((d) => {
                return (
                  <tr
                    key={d.empCode}
                    className="hover:bg-slate-50/80 transition-colors"
                  >
                    {/* Driver ID */}
                    <td className="py-3.5 px-4 font-mono font-bold text-slate-800 border-r border-slate-100">
                      {d.empCode}
                    </td>

                    {/* Name (clean, with branch/category metadata removed) */}
                    <td className="py-3.5 px-4 font-semibold text-slate-900 border-r border-slate-100">
                      {d.name}
                    </td>

                    <EditableNumberCell
                      value={d.basic}
                      onSave={(v) => handleUpdateSalaryField(d.empCode, 'basic', v)}
                      prefix="₹"
                      title="Double-click to edit Basic salary"
                      className="font-mono border-r border-slate-100"
                    />
                    <EditableNumberCell
                      value={d.hra}
                      onSave={(v) => handleUpdateSalaryField(d.empCode, 'hra', v)}
                      prefix="₹"
                      title="Double-click to edit HRA"
                      className="font-mono border-r border-slate-100"
                    />
                    <EditableNumberCell
                      value={d.convenience}
                      onSave={(v) => handleUpdateSalaryField(d.empCode, 'convenience', v)}
                      prefix="₹"
                      title="Double-click to edit Convenience"
                      className="font-mono border-r border-slate-100"
                    />
                    <EditableNumberCell
                      value={d.otherAllowance}
                      onSave={(v) => handleUpdateSalaryField(d.empCode, 'otherAllowance', v)}
                      prefix="₹"
                      title="Double-click to edit Other Allowance"
                      className="font-mono border-r border-slate-100"
                    />

                    {/* TOTAL (Auto-computed) */}
                    <td className="py-3.5 px-5 text-right font-mono font-bold text-blue-700 bg-blue-50/20">
                      ₹{d.totalPackage.toLocaleString('en-IN')}
                    </td>
                  </tr>
                )
              })}

              {processedDrivers.length === 0 && (
                <tr>
                  <td colSpan={7} className="py-12 text-center text-slate-400 text-xs">
                    No drivers found matching the selected branch, category, or search query.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* ── Modal: Add Driver Salary Profile ── */}
      {showAddModal && (
        <div className="fixed inset-0 bg-slate-900/40 backdrop-blur-xs flex items-center justify-center p-4 z-50">
          <div className="bg-white rounded-2xl border border-slate-200 shadow-2xl w-full max-w-lg p-5 flex flex-col gap-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <h3 className="text-sm font-bold text-slate-900">Add Driver Salary Profile</h3>
              <button
                type="button"
                onClick={() => setShowAddModal(false)}
                className="text-slate-400 hover:text-slate-700 cursor-pointer"
              >
                ✕
              </button>
            </div>

            <form onSubmit={handleAddDriver} className="flex flex-col gap-3 text-xs">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Driver ID</label>
                  <input
                    type="text"
                    value={addForm.empCode}
                    onChange={(e) => setAddForm({ ...addForm, empCode: e.target.value })}
                    placeholder="e.g. AR-DRV-1055"
                    className="w-full h-8 px-2.5 rounded-lg border border-slate-200 bg-white font-mono"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Driver Name *</label>
                  <input
                    type="text"
                    required
                    value={addForm.name}
                    onChange={(e) => setAddForm({ ...addForm, name: e.target.value })}
                    placeholder="e.g. SURESH SHARMA"
                    className="w-full h-8 px-2.5 rounded-lg border border-slate-200 bg-white uppercase"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Branch</label>
                  <select
                    value={addForm.branch}
                    onChange={(e) => setAddForm({ ...addForm, branch: e.target.value })}
                    className="w-full h-8 px-2.5 rounded-lg border border-slate-200 bg-white"
                  >
                    {PAYROLL_BRANCHES.filter((b) => b !== 'All Branches').map((b) => (
                      <option key={b} value={b}>
                        {b}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Category</label>
                  <select
                    value={addForm.category}
                    onChange={(e) => setAddForm({ ...addForm, category: e.target.value })}
                    className="w-full h-8 px-2.5 rounded-lg border border-slate-200 bg-white"
                  >
                    {PAYROLL_CATEGORIES.filter((c) => c !== 'All Categories').map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Basic (₹)</label>
                  <input
                    type="number"
                    min="0"
                    value={addForm.basic}
                    onChange={(e) => setAddForm({ ...addForm, basic: Number(e.target.value) || 0 })}
                    className="w-full h-8 px-2 rounded-lg border border-slate-200 bg-white font-mono"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">HRA (₹)</label>
                  <input
                    type="number"
                    min="0"
                    value={addForm.hra}
                    onChange={(e) => setAddForm({ ...addForm, hra: Number(e.target.value) || 0 })}
                    className="w-full h-8 px-2 rounded-lg border border-slate-200 bg-white font-mono"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Conv (₹)</label>
                  <input
                    type="number"
                    min="0"
                    value={addForm.convenience}
                    onChange={(e) => setAddForm({ ...addForm, convenience: Number(e.target.value) || 0 })}
                    className="w-full h-8 px-2 rounded-lg border border-slate-200 bg-white font-mono"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Other Allw (₹)</label>
                  <input
                    type="number"
                    min="0"
                    value={addForm.otherAllowance}
                    onChange={(e) => setAddForm({ ...addForm, otherAllowance: Number(e.target.value) || 0 })}
                    className="w-full h-8 px-2 rounded-lg border border-slate-200 bg-white font-mono"
                  />
                </div>
              </div>

              <div className="flex items-center justify-between px-3 py-2 rounded-lg bg-slate-50 border border-slate-200">
                <span className="font-semibold text-slate-600">Total Monthly Package</span>
                <span className="font-mono font-bold text-slate-900">
                  ₹{(
                    Number(addForm.basic) +
                    Number(addForm.hra) +
                    Number(addForm.convenience) +
                    Number(addForm.otherAllowance)
                  ).toLocaleString('en-IN')}
                </span>
              </div>

              <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-100">
                <button
                  type="button"
                  onClick={() => setShowAddModal(false)}
                  className="px-3.5 py-1.5 font-semibold text-slate-700 bg-slate-100 hover:bg-slate-200 rounded-lg cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="px-4 py-1.5 font-bold text-white bg-rose-600 hover:bg-rose-700 rounded-lg cursor-pointer shadow-xs"
                >
                  Save Driver
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}
