import { useState, useRef, useEffect } from 'react'
import type { BranchItem, ShiftCounts } from '../../types/operations'
import { getTodayIst, validateDateRangeWithin6Months } from '../../utils/dateUtils'
import { apiClient } from '../../api/client'
import { useToast } from '../common/Toast'
import { useAuth } from '../../auth/AuthContext'
import { can, getEffectiveBranches, getAllowedBranchIds } from '../../auth/rbac'

interface FiltersBarProps {
  dateFrom: string
  dateTo: string
  branchId: string
  status: string
  search: string
  counts?: ShiftCounts
  branches: BranchItem[]
  onFilterChange: (updates: Partial<{
    dateFrom: string
    dateTo: string
    branchId: string
    status: string
    search: string
    page: number
  }>) => void
  isFetching?: boolean
  onRefresh?: () => void
  isAllExpanded?: boolean
  onToggleExpandAll?: () => void
}

export function FiltersBar({
  dateFrom,
  dateTo,
  branchId,
  status,
  search,
  counts,
  branches,
  onFilterChange,
  isFetching,
  onRefresh,
  isAllExpanded,
  onToggleExpandAll,
}: FiltersBarProps) {
  const { showToast } = useToast()
  const { user } = useAuth()

  const canExport = can(user, 'export', 'shifts')
  const effectiveBranches = getEffectiveBranches(user, branches)
  const allowedBranchIds = getAllowedBranchIds(user)
  const isSingleBranchLocked = allowedBranchIds !== null && allowedBranchIds.length === 1

  // Automatically lock branch selection if user is scoped to exactly one branch
  useEffect(() => {
    if (isSingleBranchLocked && branchId !== String(allowedBranchIds[0])) {
      onFilterChange({ branchId: String(allowedBranchIds[0]), page: 1 })
    }
  }, [isSingleBranchLocked, branchId, allowedBranchIds, onFilterChange])

  // Local search state for 300ms debounce
  const [localSearch, setLocalSearch] = useState(search)

  // Date popover states
  const [isDateOpen, setIsDateOpen] = useState(false)
  const datePopoverRef = useRef<HTMLDivElement>(null)

  // Custom date picker temporary inputs
  const [tempFrom, setTempFrom] = useState(dateFrom || getTodayIst())
  const [tempTo, setTempTo] = useState(dateTo || getTodayIst())

  // Keep temporary inputs in sync with props
  useEffect(() => {
    if (dateFrom) setTempFrom(dateFrom)
    if (dateTo) setTempTo(dateTo)
  }, [dateFrom, dateTo])

  // Export state (single primary export)
  const [exporting, setExporting] = useState(false)

  // Sync external search changes to local
  useEffect(() => {
    setLocalSearch(search)
  }, [search])

  // Debounce search by 300 ms
  useEffect(() => {
    const timer = setTimeout(() => {
      if (localSearch !== search) {
        onFilterChange({ search: localSearch, page: 1 })
      }
    }, 300)
    return () => clearTimeout(timer)
  }, [localSearch, search, onFilterChange])

  // Outside click & Escape key handler for calendar popover
  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (datePopoverRef.current && !datePopoverRef.current.contains(event.target as Node)) {
        setIsDateOpen(false)
      }
    }
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        setIsDateOpen(false)
      }
    }
    if (isDateOpen) {
      document.addEventListener('mousedown', handleClickOutside)
      document.addEventListener('keydown', handleKeyDown)
    }
    return () => {
      document.removeEventListener('mousedown', handleClickOutside)
      document.removeEventListener('keydown', handleKeyDown)
    }
  }, [isDateOpen])

  // Determine active preset based on current date range
  const getActivePreset = (from: string, to: string): 'today' | 'yesterday' | 'last7' | 'month' | 'custom' => {
    const today = getTodayIst()
    const [y, m, d] = today.split('-').map(Number)

    if (from === today && to === today) return 'today'

    const prev = new Date(y, m - 1, d - 1)
    const prevStr = `${prev.getFullYear()}-${String(prev.getMonth() + 1).padStart(2, '0')}-${String(prev.getDate()).padStart(2, '0')}`
    if (from === prevStr && to === prevStr) return 'yesterday'

    const past = new Date(y, m - 1, d - 6)
    const pastStr = `${past.getFullYear()}-${String(past.getMonth() + 1).padStart(2, '0')}-${String(past.getDate()).padStart(2, '0')}`
    if (from === pastStr && to === today) return 'last7'

    const monthStartStr = `${y}-${String(m).padStart(2, '0')}-01`
    if (from === monthStartStr && to === today) return 'month'

    return 'custom'
  }

  // Quick preset applicator
  const applyPreset = (preset: 'today' | 'yesterday' | 'last7' | 'month') => {
    const today = getTodayIst()
    const [y, m, d] = today.split('-').map(Number)

    let from = today
    let to = today

    if (preset === 'today') {
      from = today
      to = today
    } else if (preset === 'yesterday') {
      const prev = new Date(y, m - 1, d - 1)
      from = `${prev.getFullYear()}-${String(prev.getMonth() + 1).padStart(2, '0')}-${String(prev.getDate()).padStart(2, '0')}`
      to = from
    } else if (preset === 'last7') {
      const past = new Date(y, m - 1, d - 6)
      from = `${past.getFullYear()}-${String(past.getMonth() + 1).padStart(2, '0')}-${String(past.getDate()).padStart(2, '0')}`
      to = today
    } else if (preset === 'month') {
      from = `${y}-${String(m).padStart(2, '0')}-01`
      to = today
    }

    setTempFrom(from)
    setTempTo(to)
    onFilterChange({ dateFrom: from, dateTo: to, page: 1 })
    setIsDateOpen(false)
  }

  // Custom date range applicator with 6 months cap
  const handleApplyCustom = () => {
    if (!tempFrom || !tempTo) return

    if (tempFrom > tempTo) {
      showToast('Start date cannot be after end date.', 'error')
      return
    }

    const validation = validateDateRangeWithin6Months(tempFrom, tempTo)
    if (!validation.valid) {
      showToast(`Date range cannot exceed 6 months (requested ${validation.days} days).`, 'error')
      return
    }

    onFilterChange({ dateFrom: tempFrom, dateTo: tempTo, page: 1 })
    setIsDateOpen(false)
  }

  // Friendly date label
  const getDateLabel = () => {
    const today = getTodayIst()
    if (dateFrom === today && dateTo === today) return 'Today'

    const [y, m, d] = today.split('-').map(Number)
    const prev = new Date(y, m - 1, d - 1)
    const yStr = `${prev.getFullYear()}-${String(prev.getMonth() + 1).padStart(2, '0')}-${String(prev.getDate()).padStart(2, '0')}`
    if (dateFrom === yStr && dateTo === yStr) return 'Yesterday'

    const past = new Date(y, m - 1, d - 6)
    const pastStr = `${past.getFullYear()}-${String(past.getMonth() + 1).padStart(2, '0')}-${String(past.getDate()).padStart(2, '0')}`
    if (dateFrom === pastStr && dateTo === today) return 'Last 7 Days'

    const monthStartStr = `${y}-${String(m).padStart(2, '0')}-01`
    if (dateFrom === monthStartStr && dateTo === today) return 'This Month'

    if (dateFrom && dateTo) {
      if (dateFrom === dateTo) return dateFrom
      return `${dateFrom} to ${dateTo}`
    }
    return 'Select Date'
  }

  // Handle single primary export (formatted corporate XLSX report)
  const handleExport = async () => {
    setExporting(true)
    try {
      const params: Record<string, string | number> = {}
      if (dateFrom) params.date_from = dateFrom
      if (dateTo) params.date_to = dateTo
      if (branchId !== 'all') params.branch_id = Number(branchId)
      if (status !== 'all') params.status = status
      if (search.trim()) params.search = search.trim()

      const response = await apiClient.get('/v1/admin/reports/attendance.csv', {
        params,
        responseType: 'blob',
      })

      const blob = new Blob([response.data], {
        type: 'text/csv;charset=utf-8;',
      })
      const downloadUrl = window.URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = downloadUrl
      const timestamp = new Date().toISOString().replace(/[:.]/g, '-').slice(0, 19)
      link.download = `attendance_report_${timestamp}.csv`
      document.body.appendChild(link)
      link.click()
      link.remove()
      window.URL.revokeObjectURL(downloadUrl)
      showToast('Attendance report exported successfully', 'success')
    } catch {
      showToast('Failed to export report. Please verify backend connection.', 'error')
    } finally {
      setExporting(false)
    }
  }

  return (
    <div className="bg-white border-b border-slate-200 px-3 sm:px-6 py-2 sm:py-2.5 flex flex-col gap-2 relative z-20 shadow-2xs">
      {/* Top Header Row: Breadcrumbs on Left & Actions on Right (Unified Sleek Row) */}
      <div className="flex items-center justify-between gap-3 border-b border-slate-100 pb-1.5">
        {/* Breadcrumb Path Navigation */}
        <div className="flex items-center gap-1.5 text-xs select-none">
          <span className="font-medium text-slate-500">Duties</span>
          <span className="text-slate-300">/</span>
          <span className="font-bold text-slate-900">Shifts</span>
        </div>

        {/* Actions: Export + Expand All + Refresh */}
        <div className="flex items-center gap-2 shrink-0">
          {canExport && (
            <button
              type="button"
              onClick={handleExport}
              disabled={exporting}
              title="Download formatted attendance report with current filters and date range"
              className="h-7.5 px-2.5 py-1 text-xs font-semibold text-slate-700 bg-white hover:bg-slate-50 disabled:opacity-60 border border-slate-200 rounded-lg shadow-2xs transition-colors flex items-center gap-1.5 cursor-pointer shrink-0"
            >
              <span className={`material-symbols-outlined text-[15px] ${exporting ? 'animate-spin' : ''}`}>
                {exporting ? 'progress_activity' : 'download'}
              </span>
              <span>{exporting ? 'Exporting...' : 'Export'}</span>
            </button>
          )}

          {/* Expand / Collapse All Button */}
          {onToggleExpandAll && (
            <button
              type="button"
              onClick={onToggleExpandAll}
              title={isAllExpanded ? 'Collapse all rows' : 'Expand all rows'}
              className="h-7.5 px-2.5 py-1 text-xs font-semibold text-slate-700 bg-white hover:bg-slate-50 border border-slate-200 rounded-lg shadow-2xs transition-colors flex items-center gap-1.5 cursor-pointer shrink-0"
            >
              <span className="material-symbols-outlined text-[16px] text-slate-600">
                {isAllExpanded ? 'unfold_less' : 'unfold_more'}
              </span>
              <span>{isAllExpanded ? 'Collapse All' : 'Expand All'}</span>
            </button>
          )}

          {/* Refresh Button */}
          {onRefresh && (
            <button
              type="button"
              onClick={onRefresh}
              disabled={isFetching}
              title="Refresh shifts data"
              className="h-7.5 w-7.5 p-1 text-slate-600 hover:text-slate-900 bg-white hover:bg-slate-50 border border-slate-200 rounded-lg shadow-2xs transition-colors flex items-center justify-center cursor-pointer shrink-0"
            >
              <span className={`material-symbols-outlined text-[16px] ${isFetching ? 'animate-spin' : ''}`}>
                refresh
              </span>
            </button>
          )}
        </div>
      </div>

      {/* Bottom Filters Row: Compact and aligned in ONE row */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-12 gap-2.5 items-center">
        {/* Search Input: 4 cols */}
        <div className="lg:col-span-4 relative">
          <input
            type="text"
            value={localSearch}
            onChange={(e) => setLocalSearch(e.target.value)}
            placeholder="Search driver name, mobile, category, driver ID..."
            maxLength={50}
            className="w-full px-3.5 py-1.5 h-8 text-xs bg-slate-100/70 hover:bg-slate-100 border border-transparent rounded-lg focus:outline-none focus:ring-1 focus:ring-slate-800 focus:bg-white text-slate-900 placeholder:text-slate-400 transition-colors"
          />
          {localSearch && (
            <button
              onClick={() => {
                setLocalSearch('')
                onFilterChange({ search: '', page: 1 })
              }}
              className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 p-0.5 cursor-pointer"
            >
              <span className="material-symbols-outlined text-[15px]">close</span>
            </button>
          )}
        </div>

        {/* Status Dropdown Filter: 2 cols */}
        <div className="lg:col-span-2">
          <div className="relative">
            <select
              value={status}
              onChange={(e) => onFilterChange({ status: e.target.value, page: 1 })}
              className="w-full px-3 pr-8 py-1.5 h-8 text-xs rounded-lg focus:outline-none text-slate-800 appearance-none transition-colors border border-transparent bg-slate-100/70 hover:bg-slate-100 cursor-pointer focus:ring-1 focus:ring-slate-800 focus:bg-white font-medium"
            >
              <option value="all">All Shifts {counts?.all !== undefined ? `(${counts.all})` : ''}</option>
              <option value="open">On duty {counts?.open !== undefined ? `(${counts.open})` : ''}</option>
              <option value="completed">Completed {counts?.completed !== undefined ? `(${counts.completed})` : ''}</option>
              <option value="flagged">Flagged GPS {counts?.flagged !== undefined ? `(${counts.flagged})` : ''}</option>
            </select>
            <span className="material-symbols-outlined absolute right-2.5 top-1/2 -translate-y-1/2 text-[16px] text-slate-400 pointer-events-none">
              expand_more
            </span>
          </div>
        </div>

        {/* Branch Filter: 3 cols */}
        <div className="lg:col-span-3">
          <div className="relative">
            <select
              value={isSingleBranchLocked ? String(allowedBranchIds[0]) : branchId}
              disabled={isSingleBranchLocked}
              onChange={(e) => onFilterChange({ branchId: e.target.value, page: 1 })}
              className={`w-full px-3 pr-8 py-1.5 h-8 text-xs rounded-lg focus:outline-none text-slate-800 appearance-none transition-colors border border-transparent ${
                isSingleBranchLocked
                  ? 'bg-slate-100/90 cursor-not-allowed opacity-90 font-medium'
                  : 'bg-slate-100/70 hover:bg-slate-100 cursor-pointer focus:ring-1 focus:ring-slate-800 focus:bg-white'
              }`}
            >
              {allowedBranchIds === null && (
                <option value="all">All branches</option>
              )}
              {effectiveBranches.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name}
                </option>
              ))}
            </select>
            <span className="material-symbols-outlined absolute right-2.5 top-1/2 -translate-y-1/2 text-[16px] text-slate-400 pointer-events-none">
              {isSingleBranchLocked ? 'lock' : 'expand_more'}
            </span>
          </div>
        </div>

        {/* Date Filter Dropdown with Popover: 3 cols (4 + 2 + 3 + 3 = 12 total) */}
        <div className="lg:col-span-3 relative" ref={datePopoverRef}>
          <button
            type="button"
            onClick={() => setIsDateOpen(!isDateOpen)}
            className={`w-full px-3 py-1.5 h-8 text-xs rounded-lg flex items-center justify-between transition-colors cursor-pointer border border-transparent ${
              isDateOpen
                ? 'bg-white ring-1 ring-slate-800 text-slate-900 shadow-2xs'
                : 'bg-slate-100/70 hover:bg-slate-100 text-slate-800'
            }`}
          >
            <span className="font-normal text-slate-800 truncate">{getDateLabel()}</span>
            <span
              className={`material-symbols-outlined text-[16px] text-slate-400 transition-transform duration-150 ${
                isDateOpen ? 'rotate-180' : ''
              }`}
            >
              arrow_drop_down
            </span>
          </button>

          {isDateOpen && (
            <div className="absolute right-0 top-full mt-1.5 w-[330px] max-w-[calc(100vw-2rem)] bg-white border border-slate-200/90 rounded-xl shadow-2xl z-[100] p-3.5 animate-in fade-in zoom-in-95 duration-100 flex flex-col gap-2.5">
              {/* Quick Date Range */}
              <div>
                <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-1.5">
                  Quick Date Range
                </span>
                <div className="grid grid-cols-2 gap-1.5">
                  {[
                    { id: 'today', label: 'Today' },
                    { id: 'yesterday', label: 'Yesterday' },
                    { id: 'last7', label: 'Last 7 Days' },
                    { id: 'month', label: 'This Month' },
                  ].map((p) => {
                    const isActive = getActivePreset(dateFrom, dateTo) === p.id
                    return (
                      <button
                        key={p.id}
                        type="button"
                        onClick={() => applyPreset(p.id as any)}
                        className={`px-2.5 py-1.5 text-xs font-semibold rounded-lg border transition-all text-left flex items-center justify-between cursor-pointer ${
                          isActive
                            ? 'bg-slate-900 text-white border-slate-900 shadow-xs'
                            : 'bg-slate-50 text-slate-700 hover:bg-slate-100 hover:text-slate-900 border-slate-200/80'
                        }`}
                      >
                        <span>{p.label}</span>
                        {isActive && (
                          <span className="material-symbols-outlined text-[14px] text-white">check</span>
                        )}
                      </button>
                    )
                  })}
                </div>
              </div>

              {/* Custom Range (6-Month Loading Allowed) */}
              <div className="border-t border-slate-100 pt-2.5 flex flex-col gap-2">
                <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block">
                  Custom Range (Max 6 Months)
                </span>

                <div className="grid grid-cols-2 gap-2">
                  <div className="flex flex-col gap-1">
                    <label className="text-[10px] font-semibold text-slate-500">From</label>
                    <input
                      type="date"
                      value={tempFrom}
                      onChange={(e) => setTempFrom(e.target.value)}
                      className="w-full px-2 py-1.5 text-xs font-mono bg-slate-50 border border-slate-200 rounded-lg focus:outline-none focus:ring-1 focus:ring-slate-900 focus:bg-white text-slate-800"
                    />
                  </div>
                  <div className="flex flex-col gap-1">
                    <label className="text-[10px] font-semibold text-slate-500">To</label>
                    <input
                      type="date"
                      value={tempTo}
                      onChange={(e) => setTempTo(e.target.value)}
                      className="w-full px-2 py-1.5 text-xs font-mono bg-slate-50 border border-slate-200 rounded-lg focus:outline-none focus:ring-1 focus:ring-slate-900 focus:bg-white text-slate-800"
                    />
                  </div>
                </div>

                <div className="pt-2 border-t border-slate-100 flex items-center justify-end gap-2">
                  <button
                    type="button"
                    onClick={() => setIsDateOpen(false)}
                    className="px-3 py-1.5 text-xs font-medium text-slate-600 hover:text-slate-900 bg-slate-100 hover:bg-slate-200/70 rounded-lg transition-colors cursor-pointer"
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    onClick={handleApplyCustom}
                    className="px-4 py-1.5 bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold rounded-lg shadow-xs transition-colors cursor-pointer"
                  >
                    Apply
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Subtle background fetching indicator */}
      {isFetching && (
        <div className="h-0.5 w-full bg-slate-100 overflow-hidden rounded-full -mb-3">
          <div className="h-full bg-rose-600 animate-pulse w-2/3 mx-auto" />
        </div>
      )}
    </div>
  )
}
