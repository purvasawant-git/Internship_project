import type { AttendanceDriverItem, AttendanceStatus } from '../../types/attendance'
import { AttendanceDriverBlock } from './AttendanceDriverBlock'

interface AttendanceTableProps {
  drivers: AttendanceDriverItem[]
  total: number
  page: number
  limit: number
  totalPages: number
  isLoading: boolean
  isFetching: boolean
  onPageChange: (newPage: number) => void
  onLimitChange: (newLimit: number) => void
  expandedDriverIds: Set<number>
  onToggleExpandDriver: (id: number) => void
  canEdit: boolean
  selectedDaysMap: Record<number, string>
  onSelectDay: (driverId: number, dateStr: string) => void
  onStatusSlotClick: (driverId: number, dateStr: string, nextStatus: AttendanceStatus | null) => void
  onOpenAddShift?: (driver: AttendanceDriverItem, dateStr: string) => void
}

export function AttendanceTable({
  drivers,
  total,
  page,
  limit,
  totalPages,
  isLoading,
  isFetching,
  onPageChange,
  onLimitChange,
  expandedDriverIds,
  onToggleExpandDriver,
  canEdit,
  selectedDaysMap,
  onSelectDay,
  onStatusSlotClick,
  onOpenAddShift,
}: AttendanceTableProps) {
  return (
    <div className="flex-1 min-h-0 flex flex-col bg-white overflow-hidden">
      {/* Table Header Row: Has ONLY the "DRIVER" header */}
      <div className="shrink-0 bg-slate-100/90 border-b border-slate-200 px-4 sm:px-6 py-2.5 flex items-center justify-between text-xs font-bold text-slate-700 uppercase tracking-wider">
        <div>DRIVER</div>
        <div className="text-[11px] font-medium text-slate-500 capitalize tracking-normal">
          {isFetching && !isLoading && (
            <span className="flex items-center gap-1.5 text-slate-600 font-semibold">
              <span className="w-1.5 h-1.5 rounded-full bg-slate-600 animate-pulse" />
              Updating...
            </span>
          )}
        </div>
      </div>

      {/* Main Content Area */}
      {isLoading ? (
        <div className="flex-1 overflow-y-auto p-8 space-y-4">
          {[1, 2, 3, 4, 5].map((i) => (
            <div key={i} className="animate-pulse flex flex-col gap-2 p-4 border border-slate-200 rounded-xl bg-slate-50/50">
              <div className="flex items-center justify-between">
                <div className="h-4 bg-slate-200 rounded w-48" />
                <div className="h-4 bg-slate-200 rounded w-32" />
              </div>
              <div className="h-3 bg-slate-200 rounded w-72" />
            </div>
          ))}
        </div>
      ) : drivers.length === 0 ? (
        <div className="flex-1 flex flex-col items-center justify-center p-12 text-center text-slate-500">
          <span className="material-symbols-outlined text-[48px] text-slate-300 mb-2">
            calendar_today
          </span>
          <h3 className="text-sm font-bold text-slate-800 mb-1">
            No Attendance Records Found
          </h3>
          <p className="text-xs text-slate-500 max-w-sm">
            Try adjusting your search criteria, branch selection, or change the selected month.
          </p>
        </div>
      ) : (
        <div className="flex-1 min-h-0 overflow-y-auto divide-y divide-slate-100">
          {drivers.map((driver) => (
            <AttendanceDriverBlock
              key={driver.id}
              driver={driver}
              isExpanded={expandedDriverIds.has(driver.id)}
              onToggleExpand={() => onToggleExpandDriver(driver.id)}
              canEdit={canEdit}
              selectedDayDate={selectedDaysMap[driver.id] || null}
              onSelectDay={onSelectDay}
              onStatusSlotClick={onStatusSlotClick}
              onOpenAddShift={onOpenAddShift}
            />
          ))}
        </div>
      )}

      {/* Pagination Footer */}
      {!isLoading && total > 0 && (
        <div className="shrink-0 px-4 sm:px-6 py-3 border-t border-slate-200 bg-white flex flex-col sm:flex-row items-center justify-between gap-3 text-xs text-slate-600">
          {/* Left: Showing items summary */}
          <div>
            Showing{' '}
            <strong className="text-slate-900 font-semibold">
              {(page - 1) * limit + 1}
            </strong>{' '}
            to{' '}
            <strong className="text-slate-900 font-semibold">
              {Math.min(page * limit, total)}
            </strong>{' '}
            of{' '}
            <strong className="text-slate-900 font-semibold">{total}</strong>{' '}
            drivers
          </div>

          {/* Right: Page Navigation & Limit Selector */}
          <div className="flex items-center gap-3">
            {/* Rows Per Page */}
            <div className="flex items-center gap-1.5">
              <span>Per page:</span>
              <select
                value={limit}
                onChange={(e) => onLimitChange(Number(e.target.value))}
                className="px-2 py-1 text-xs rounded border border-slate-200 bg-white text-slate-800 font-medium focus:outline-none"
              >
                <option value={10}>10</option>
                <option value={25}>25</option>
                <option value={50}>50</option>
                <option value={100}>100</option>
              </select>
            </div>

            {/* Page Buttons */}
            <div className="flex items-center gap-1">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => onPageChange(page - 1)}
                className="p-1 rounded border border-slate-200 disabled:opacity-40 disabled:cursor-not-allowed hover:bg-slate-50 cursor-pointer"
              >
                <span className="material-symbols-outlined text-[16px] leading-none">
                  chevron_left
                </span>
              </button>

              <span className="px-2 py-0.5 font-semibold text-slate-800">
                Page {page} of {totalPages}
              </span>

              <button
                type="button"
                disabled={page >= totalPages}
                onClick={() => onPageChange(page + 1)}
                className="p-1 rounded border border-slate-200 disabled:opacity-40 disabled:cursor-not-allowed hover:bg-slate-50 cursor-pointer"
              >
                <span className="material-symbols-outlined text-[16px] leading-none">
                  chevron_right
                </span>
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
