import { memo } from 'react'
import {
  PAYROLL_BRANCHES,
  PAYROLL_CATEGORIES,
  type DriverPayrollProfile,
} from '../../data/payrollData'

interface PayrollDriverSelectorPanelProps {
  title?: string
  drivers: DriverPayrollProfile[]
  activeEmpCode: string
  onSelect: (empCode: string) => void
  selectedBranch: string
  onBranchChange: (branch: string) => void
  selectedCategory: string
  onCategoryChange: (category: string) => void
  maxHeightClass?: string
}

export const PayrollDriverSelectorPanel = memo(function PayrollDriverSelectorPanel({
  title = 'Select Chauffeur',
  drivers,
  activeEmpCode,
  onSelect,
  selectedBranch,
  onBranchChange,
  selectedCategory,
  onCategoryChange,
  maxHeightClass = 'max-h-[520px]',
}: PayrollDriverSelectorPanelProps) {
  return (
    <div className="lg:col-span-4 bg-white rounded-xl border border-slate-200 shadow-2xs p-3 flex flex-col gap-2">
      <div className="flex items-center justify-between pb-1 border-b border-slate-100">
        <span className="text-xs font-bold text-slate-800">
          {title} ({drivers.length})
        </span>
      </div>

      {/* Super Admin Filters */}
      <div className="grid grid-cols-2 gap-2 pb-1 border-b border-slate-100">
        <div>
          <label className="block text-[10px] font-semibold text-slate-400 uppercase mb-0.5">
            Branch
          </label>
          <select
            value={selectedBranch}
            onChange={(e) => onBranchChange(e.target.value)}
            className="w-full h-7 px-2 text-[11px] rounded-md border border-slate-200 bg-white text-slate-700 font-medium focus:outline-none cursor-pointer"
          >
            {PAYROLL_BRANCHES.map((b) => (
              <option key={b} value={b}>
                {b}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className="block text-[10px] font-semibold text-slate-400 uppercase mb-0.5">
            Category
          </label>
          <select
            value={selectedCategory}
            onChange={(e) => onCategoryChange(e.target.value)}
            className="w-full h-7 px-2 text-[11px] rounded-md border border-slate-200 bg-white text-slate-700 font-medium focus:outline-none cursor-pointer"
          >
            {PAYROLL_CATEGORIES.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className={`flex flex-col gap-1.5 ${maxHeightClass} overflow-y-auto`}>
        {drivers.map((d) => {
          const isSelected = activeEmpCode === d.empCode
          return (
            <button
              key={d.empCode}
              type="button"
              onClick={() => onSelect(d.empCode)}
              className={`p-2.5 rounded-lg border text-left transition-all cursor-pointer ${
                isSelected
                  ? 'bg-blue-50/90 border-blue-300 text-blue-900 shadow-2xs font-semibold'
                  : 'bg-white border-slate-200 text-slate-700 hover:bg-slate-50'
              }`}
            >
              <div className="flex items-center justify-between text-xs">
                <span className="font-bold truncate">{d.name}</span>
                <span className="font-mono text-[10px] text-slate-500">{d.empCode}</span>
              </div>
              <div className="text-[11px] text-slate-500 mt-0.5">
                {d.branch} • {d.category}
              </div>
            </button>
          )
        })}
        {drivers.length === 0 && (
          <div className="py-8 text-center text-xs text-slate-400">
            No drivers match current filters.
          </div>
        )}
      </div>
    </div>
  )
})
