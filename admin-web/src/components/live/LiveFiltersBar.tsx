import { memo, type ReactNode } from 'react'
import {
  LIVE_BRANCH_OPTIONS,
  LIVE_CATEGORY_OPTIONS,
  LIVE_STATUS_OPTIONS,
} from '../../data/liveDriversData'

interface LiveFiltersBarProps {
  search: string
  onSearchChange: (val: string) => void
  branch: string
  onBranchChange: (val: string) => void
  category: string
  onCategoryChange: (val: string) => void
  status: string
  onStatusChange: (val: string) => void
  rightContent?: ReactNode
}

export const LiveFiltersBar = memo(function LiveFiltersBar({
  search,
  onSearchChange,
  branch,
  onBranchChange,
  category,
  onCategoryChange,
  status,
  onStatusChange,
  rightContent,
}: LiveFiltersBarProps) {
  return (
    <div className="shrink-0 bg-white border-b border-slate-200 px-3 sm:px-6 py-2.5 flex flex-wrap items-center justify-between gap-2.5 shadow-2xs">
      <div className="flex flex-wrap items-center gap-2.5">
        {/* Search Input */}
        <div className="relative w-56 sm:w-64">
          <input
            type="text"
            value={search}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder="Search driver, ID, vehicle, location..."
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
              aria-label="Clear search"
            >
              <span className="material-symbols-outlined text-[14px]">close</span>
            </button>
          )}
        </div>

        {/* Branch Select */}
        <div className="relative">
          <select
            value={branch}
            onChange={(e) => onBranchChange(e.target.value)}
            className="h-8 px-3 pr-7 text-xs rounded-lg border border-slate-200 bg-white text-slate-700 hover:border-slate-300 focus:outline-none focus:ring-1 focus:ring-slate-800 cursor-pointer shadow-2xs appearance-none"
          >
            {LIVE_BRANCH_OPTIONS.map((b) => (
              <option key={b} value={b}>
                {b}
              </option>
            ))}
          </select>
          <span className="material-symbols-outlined text-[15px] text-slate-500 absolute right-2 top-1/2 -translate-y-1/2 pointer-events-none select-none">
            expand_more
          </span>
        </div>

        {/* Category Select */}
        <div className="relative">
          <select
            value={category}
            onChange={(e) => onCategoryChange(e.target.value)}
            className="h-8 px-3 pr-7 text-xs rounded-lg border border-slate-200 bg-white text-slate-700 hover:border-slate-300 focus:outline-none focus:ring-1 focus:ring-slate-800 cursor-pointer shadow-2xs appearance-none"
          >
            {LIVE_CATEGORY_OPTIONS.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
          <span className="material-symbols-outlined text-[15px] text-slate-500 absolute right-2 top-1/2 -translate-y-1/2 pointer-events-none select-none">
            expand_more
          </span>
        </div>

        {/* Status Select */}
        <div className="relative">
          <select
            value={status}
            onChange={(e) => onStatusChange(e.target.value)}
            className="h-8 px-3 pr-7 text-xs rounded-lg border border-slate-200 bg-white text-slate-700 hover:border-slate-300 focus:outline-none focus:ring-1 focus:ring-slate-800 cursor-pointer shadow-2xs appearance-none"
          >
            {LIVE_STATUS_OPTIONS.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
          <span className="material-symbols-outlined text-[15px] text-slate-500 absolute right-2 top-1/2 -translate-y-1/2 pointer-events-none select-none">
            expand_more
          </span>
        </div>
      </div>

      {rightContent && <div className="flex items-center gap-2 ml-auto">{rightContent}</div>}
    </div>
  )
})
