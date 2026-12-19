import type { ReactNode } from 'react'
import { ShowHelpButton } from './PageHelpBanner'

export interface PageTopBarProps {
  breadcrumbs: string[]
  countText?: ReactNode
  onRefresh?: () => void
  refreshing?: boolean
  refreshTitle?: string
  showHelp?: boolean
  onToggleHelp?: () => void
  actions?: ReactNode
}

export function PageTopBar({
  breadcrumbs,
  countText,
  onRefresh,
  refreshing = false,
  refreshTitle = 'Refresh page data',
  showHelp,
  onToggleHelp,
  actions,
}: PageTopBarProps) {
  return (
    <div className="shrink-0 bg-white border-b border-slate-200 px-3 sm:px-6 py-2.5 z-30 flex flex-wrap items-center justify-between gap-3 font-['Inter',sans-serif]">
      <div className="flex items-center gap-1.5 text-[13px] select-none">
        {breadcrumbs.map((label, idx) => {
          const isLast = idx === breadcrumbs.length - 1
          return (
            <span key={`${label}-${idx}`} className="flex items-center gap-1.5">
              {idx > 0 && <span className="text-slate-300">/</span>}
              <span
                className={
                  isLast
                    ? 'font-semibold text-slate-900 text-[17px] leading-tight'
                    : 'font-medium text-slate-500'
                }
              >
                {label}
              </span>
            </span>
          )
        })}
      </div>

      <div className="flex flex-wrap items-center gap-2.5">
        {countText && <div className="text-[12px] text-slate-500">{countText}</div>}
        {actions}
        {onRefresh && (
          <button
            type="button"
            onClick={onRefresh}
            disabled={refreshing}
            title={refreshTitle}
            className="h-9 w-9 p-1 text-slate-600 hover:text-slate-900 bg-white hover:bg-slate-50 border border-slate-300 rounded-[6px] transition-colors flex items-center justify-center cursor-pointer shrink-0 disabled:opacity-60"
          >
            <span
              className={`material-symbols-outlined text-[18px] ${
                refreshing ? 'animate-spin text-rose-600' : ''
              }`}
            >
              refresh
            </span>
          </button>
        )}
        {typeof showHelp === 'boolean' && onToggleHelp && (
          <ShowHelpButton isOpen={showHelp} onToggle={onToggleHelp} />
        )}
      </div>
    </div>
  )
}

export interface PageFilterBarProps {
  search?: string
  onSearchChange?: (value: string) => void
  searchPlaceholder?: string
  branches?: { id: number | string; name: string }[]
  selectedBranch?: string
  onBranchChange?: (value: string) => void
  isBranchLocked?: boolean
  allBranchesLabel?: string
  categories?: { id: number | string; name: string }[]
  selectedCategory?: string
  onCategoryChange?: (value: string) => void
  isCategoryLocked?: boolean
  allCategoriesLabel?: string
  children?: ReactNode
  rightContent?: ReactNode
}

export function PageFilterBar({
  search,
  onSearchChange,
  searchPlaceholder = 'Search...',
  branches,
  selectedBranch,
  onBranchChange,
  isBranchLocked = false,
  allBranchesLabel = 'All Branches',
  categories,
  selectedCategory,
  onCategoryChange,
  isCategoryLocked = false,
  allCategoriesLabel = 'All Ride Categories',
  children,
  rightContent,
}: PageFilterBarProps) {
  return (
    <div className="shrink-0 bg-slate-50/70 border-b border-slate-200 px-3 sm:px-6 py-2.5 flex flex-wrap items-center justify-between gap-3 font-['Inter',sans-serif]">
      <div className="flex flex-wrap items-center gap-2.5 flex-1">
        {onSearchChange !== undefined && (
          <div className="relative flex-1 min-w-[220px] max-w-xs">
            <span className="material-symbols-outlined text-[16px] text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none">
              search
            </span>
            <input
              type="text"
              value={search ?? ''}
              onChange={(e) => onSearchChange(e.target.value)}
              placeholder={searchPlaceholder}
              className="w-full h-9 pl-9 pr-8 bg-white border border-slate-300 rounded-[6px] text-[13px] text-slate-800 placeholder:text-slate-400 focus:outline-none focus:border-rose-500"
            />
            {search && (
              <button
                type="button"
                onClick={() => onSearchChange('')}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 cursor-pointer"
              >
                <span className="material-symbols-outlined text-[15px]">close</span>
              </button>
            )}
          </div>
        )}

        {/* Branch (Always First) */}
        {branches && onBranchChange && (
          <div className="relative min-w-[180px]">
            <select
              value={selectedBranch ?? 'All'}
              disabled={isBranchLocked}
              onChange={(e) => onBranchChange(e.target.value)}
              className={`w-full h-9 px-3 bg-white border border-slate-300 rounded-[6px] text-[13px] text-slate-800 focus:outline-none focus:border-rose-500 ${
                isBranchLocked ? 'bg-slate-100 text-slate-600 cursor-not-allowed pr-8' : 'cursor-pointer'
              }`}
            >
              {!isBranchLocked && <option value="All">{allBranchesLabel}</option>}
              {branches.map((b) => (
                <option key={b.id} value={String(b.id)}>
                  {b.name}
                </option>
              ))}
            </select>
            {isBranchLocked && (
              <span className="material-symbols-outlined text-[14px] text-slate-400 absolute right-7 top-1/2 -translate-y-1/2 pointer-events-none">
                lock
              </span>
            )}
          </div>
        )}

        {/* Ride Category (Always Second) */}
        {categories && onCategoryChange && (
          <div className="relative min-w-[200px]">
            <select
              value={selectedCategory ?? 'All'}
              disabled={isCategoryLocked}
              onChange={(e) => onCategoryChange(e.target.value)}
              className={`w-full h-9 px-3 bg-white border border-slate-300 rounded-[6px] text-[13px] text-slate-800 focus:outline-none focus:border-rose-500 ${
                isCategoryLocked ? 'bg-slate-100 text-slate-600 cursor-not-allowed pr-8' : 'cursor-pointer'
              }`}
            >
              {!isCategoryLocked && <option value="All">{allCategoriesLabel}</option>}
              {categories.map((c) => (
                <option key={c.id} value={String(c.id)}>
                  {c.name}
                </option>
              ))}
            </select>
            {isCategoryLocked && (
              <span className="material-symbols-outlined text-[14px] text-slate-400 absolute right-7 top-1/2 -translate-y-1/2 pointer-events-none">
                lock
              </span>
            )}
          </div>
        )}

        {children}
      </div>

      {rightContent && <div className="flex flex-wrap items-center gap-2.5">{rightContent}</div>}
    </div>
  )
}
