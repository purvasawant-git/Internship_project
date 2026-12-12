import React from 'react'
import { useAuth } from '../../auth/AuthContext'
import { PAYROLL_BRANCHES, PAYROLL_CATEGORIES } from '../../data/payrollData'

interface PayrollSuperAdminFiltersProps {
  selectedBranch: string
  onBranchChange: (branch: string) => void
  selectedCategory: string
  onCategoryChange: (category: string) => void
  search?: string
  onSearchChange?: (search: string) => void
  searchPlaceholder?: string
  rightContent?: React.ReactNode
  children?: React.ReactNode
  className?: string
}

export function PayrollSuperAdminFilters({
  selectedBranch,
  onBranchChange,
  selectedCategory,
  onCategoryChange,
  search,
  onSearchChange,
  searchPlaceholder = 'Search by name or ID...',
  rightContent,
  children,
  className = '',
}: PayrollSuperAdminFiltersProps) {
  const { user } = useAuth()
  const isSuperAdmin = !user?.role || user?.role === 'super_admin'

  return (
    <div
      className={`bg-white border-b border-slate-200 px-3 sm:px-6 py-2.5 flex flex-wrap items-center justify-between gap-3 shadow-2xs ${className}`}
    >
      {/* Left side: Search bar at extreme left, followed by Branch & Category Dropdowns */}
      <div className="flex flex-wrap items-center gap-3">
        {/* Optional Search Input on extreme left */}
        {onSearchChange !== undefined && (
          <div className="relative w-56 sm:w-64">
            <input
              type="text"
              value={search ?? ''}
              onChange={(e) => onSearchChange(e.target.value)}
              placeholder={searchPlaceholder}
              className="w-full h-8 pl-8 pr-7 text-xs rounded-lg border border-slate-200 bg-slate-50/70 focus:bg-white text-slate-800 placeholder:text-slate-400 focus:outline-none focus:ring-1 focus:ring-slate-800 transition-colors shadow-2xs"
            />
            <span className="material-symbols-outlined text-[15px] text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none">
              search
            </span>
            {search && (
              <button
                type="button"
                onClick={() => onSearchChange('')}
                className="absolute right-2 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 p-0.5 cursor-pointer"
              >
                <span className="material-symbols-outlined text-[14px]">close</span>
              </button>
            )}
          </div>
        )}

        {isSuperAdmin && (
          <>
            {/* Branch Filter matching attached img style */}
            <div className="relative">
              <select
                value={selectedBranch}
                onChange={(e) => onBranchChange(e.target.value)}
                className="h-8 px-3 pr-7 text-xs rounded-lg border border-slate-200 font-normal bg-white text-slate-700 hover:border-slate-300 focus:outline-none focus:ring-1 focus:ring-slate-800 cursor-pointer shadow-2xs appearance-none transition-colors"
              >
                {PAYROLL_BRANCHES.map((b) => (
                  <option key={b} value={b}>
                    {b}
                  </option>
                ))}
              </select>
              <span className="material-symbols-outlined text-[15px] text-slate-500 absolute right-2 top-1/2 -translate-y-1/2 pointer-events-none select-none">
                expand_more
              </span>
            </div>

            {/* Category Filter matching attached img style */}
            <div className="relative">
              <select
                value={selectedCategory}
                onChange={(e) => onCategoryChange(e.target.value)}
                className="h-8 px-3 pr-7 text-xs rounded-lg border border-slate-200 font-normal bg-white text-slate-700 hover:border-slate-300 focus:outline-none focus:ring-1 focus:ring-slate-800 cursor-pointer shadow-2xs appearance-none transition-colors"
              >
                {PAYROLL_CATEGORIES.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
              <span className="material-symbols-outlined text-[15px] text-slate-500 absolute right-2 top-1/2 -translate-y-1/2 pointer-events-none select-none">
                expand_more
              </span>
            </div>
          </>
        )}

        {children}
      </div>

      {/* Right side: optional rightContent */}
      {rightContent && <div className="flex items-center gap-2 ml-auto">{rightContent}</div>}
    </div>
  )
}
