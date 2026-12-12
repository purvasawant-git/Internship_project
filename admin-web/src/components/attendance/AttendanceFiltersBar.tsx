import { useState } from 'react'
import { useAuth } from '../../auth/AuthContext'
import { getEffectiveBranches } from '../../auth/rbac'
import type { BranchItem } from '../../types/operations'
import { AttendanceToolbar } from './AttendanceToolbar'
import { MonthPicker } from '../common/MonthPicker'
import { PageHelpBanner } from '../common/PageHelpBanner'

interface AttendanceFiltersBarProps {
  // Navigation & Toolbar
  canEdit: boolean
  canExport: boolean
  isAllExpanded: boolean
  onToggleExpandAll: () => void
  onExport: () => void
  isExporting: boolean
  onRefresh: () => void
  isFetching: boolean
  unsavedCount: number
  isSaving: boolean
  onSave: () => void
  onDiscard?: () => void

  // Filters State
  search: string
  status: string
  branchId: string
  selectedMonth: string
  branches: BranchItem[]
  onFilterChange: (updates: Partial<{
    search: string
    status: string
    branchId: string
    selectedMonth: string
  }>) => void
}

export function AttendanceFiltersBar({
  canEdit,
  canExport,
  isAllExpanded,
  onToggleExpandAll,
  onExport,
  isExporting,
  onRefresh,
  isFetching,
  unsavedCount,
  isSaving,
  onSave,
  onDiscard,
  search,
  status,
  branchId,
  selectedMonth,
  branches,
  onFilterChange,
}: AttendanceFiltersBarProps) {
  const [showHelp, setShowHelp] = useState(false)

  return (
    <div className="shrink-0 bg-white border-b border-slate-200 px-3 sm:px-6 py-2 sm:py-2.5 flex flex-col gap-2 relative z-30 shadow-2xs">
      {/* ── Page Header Toolbar with Breadcrumbs on Left & Actions on Right (Unified Row) ── */}
      <AttendanceToolbar
        canEdit={canEdit}
        canExport={canExport}
        isAllExpanded={isAllExpanded}
        onToggleExpandAll={onToggleExpandAll}
        onExport={onExport}
        isExporting={isExporting}
        onRefresh={onRefresh}
        isFetching={isFetching}
        unsavedCount={unsavedCount}
        isSaving={isSaving}
        onSave={onSave}
        onDiscard={onDiscard}
        showHelp={showHelp}
        onToggleHelp={() => setShowHelp((prev) => !prev)}
      />

      {/* ── Help / Description Banner (Toggled via 'Show Help') ── */}
      <PageHelpBanner
        isOpen={showHelp}
        onClose={() => setShowHelp(false)}
        className="-mx-3 sm:-mx-6 -my-1 rounded-none border-t border-b border-slate-200 shadow-inner"
      >
        On the <strong className="font-semibold text-slate-800">Attendance Overview</strong> page, get an overview of your teams' attendance information. Get quick answers to questions such as the number of work hours completed by the team in a month, shift compliance, and real-time punch telemetry.
      </PageHelpBanner>

      {/* ── Compact Filters Row: Search + Status + Branch + Month Calendar (without dates) ── */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-12 gap-2.5 items-center">
        {/* Search Input: 4 cols */}
        <div className="lg:col-span-4 relative">
          <span className="material-symbols-outlined text-[16px] text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none">
            search
          </span>
          <input
            type="text"
            value={search}
            onChange={(e) => onFilterChange({ search: e.target.value })}
            placeholder="Search driver name, mobile, driver ID, category..."
            className="w-full pl-8 pr-7 py-1.5 h-8 text-xs rounded-lg border border-slate-200 bg-white placeholder-slate-400 text-slate-800 focus:outline-none focus:ring-1 focus:ring-slate-900/10 focus:border-slate-400 transition-all"
          />
          {search && (
            <button
              type="button"
              onClick={() => onFilterChange({ search: '' })}
              aria-label="Clear search"
              className="absolute right-2 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 cursor-pointer p-0.5"
            >
              <span className="material-symbols-outlined text-[14px] leading-none">close</span>
            </button>
          )}
        </div>

        {/* Status Dropdown: 2 cols */}
        <div className="lg:col-span-2">
          <select
            value={status}
            onChange={(e) => onFilterChange({ status: e.target.value })}
            className="w-full px-2.5 py-1.5 h-8 text-xs rounded-lg border border-slate-200 bg-white text-slate-700 font-medium focus:outline-none focus:ring-1 focus:ring-slate-900/10 focus:border-slate-400 cursor-pointer"
          >
            <option value="all">All statuses</option>
            <option value="active">Active drivers</option>
            <option value="inactive">Inactive drivers</option>
          </select>
        </div>

        {/* Branch Dropdown: 3 cols */}
        <div className="lg:col-span-3">
          {(() => {
            const { user } = useAuth()
            const effectiveBranches = getEffectiveBranches(user, branches)
            const locked = user?.role !== 'super_admin' && effectiveBranches.length === 1
            return (
              <select
                value={locked && effectiveBranches[0] ? String(effectiveBranches[0].id) : branchId}
                disabled={locked}
                onChange={(e) => onFilterChange({ branchId: e.target.value })}
                className="w-full px-2.5 py-1.5 h-8 text-xs rounded-lg border border-slate-200 bg-white text-slate-700 font-medium focus:outline-none focus:ring-1 focus:ring-slate-900/10 focus:border-slate-400 cursor-pointer disabled:opacity-60"
              >
                {!locked && <option value="all">All branches</option>}
                {effectiveBranches.map((b) => (
                  <option key={b.id} value={String(b.id)}>
                    {b.name}
                  </option>
                ))}
              </select>
            )
          })()}
        </div>

        {/* Calendar Picker: 3 cols */}
        <div className="lg:col-span-3">
          <MonthPicker
            value={selectedMonth}
            onChange={(val) => onFilterChange({ selectedMonth: val })}
          />
        </div>
      </div>
    </div>
  )
}
