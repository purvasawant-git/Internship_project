import type { ShiftRecord } from '../../types/operations'
import { ShiftRow } from './ShiftRow'
import { TablePagination } from '../common/TablePagination'

interface ShiftsTableProps {
  shifts: ShiftRecord[]
  total: number
  page: number
  pageSize: number
  totalPages?: number
  isLoading: boolean
  isFetching: boolean
  onPageChange: (newPage: number) => void
  onPageSizeChange: (newSize: number) => void
  onReview: (shift: ShiftRecord) => void
  onCorrect: (shift: ShiftRecord) => void
  expandedShiftIds?: Set<number>
  onToggleExpandRow?: (id: number) => void
}

export function ShiftsTable({
  shifts,
  total,
  page,
  pageSize,
  isLoading,
  isFetching,
  onPageChange,
  onPageSizeChange,
  onReview,
  onCorrect,
  expandedShiftIds,
  onToggleExpandRow,
}: ShiftsTableProps) {
  return (
    <div className="flex-1 flex flex-col bg-white min-h-[460px]">
      {/* Table Container */}
      <div className="flex-1 overflow-auto">
        <table className="w-full text-left border-collapse min-w-[950px]">
          <thead>
            <tr className="bg-white border-b border-slate-200 text-[11px] font-semibold text-slate-400 uppercase tracking-wider sticky top-0 z-10">
              <th className="px-5 py-3">DRIVER</th>
              <th className="px-5 py-3">BRANCH</th>
              <th className="px-5 py-3">CATEGORY</th>
              <th className="px-5 py-3">DATE &amp; SHIFT</th>
              <th className="px-5 py-3">STATUS</th>
              <th className="px-5 py-3">PUNCHES (IST)</th>
              <th className="px-5 py-3">DURATION</th>
              <th className="px-5 py-3">GPS</th>
              <th className="px-5 py-3 text-right sticky right-0 bg-white z-20 shadow-[-4px_0_8px_rgba(0,0,0,0.04)]">ACTIONS</th>
            </tr>
          </thead>
          <tbody className={`divide-y divide-slate-100 ${isFetching ? 'opacity-70 transition-opacity' : ''}`}>
            {isLoading && shifts.length === 0 ? (
              <tr>
                <td colSpan={9} className="py-20 text-center">
                  <div className="flex flex-col items-center justify-center gap-2 text-slate-400">
                    <span className="material-symbols-outlined text-[32px] animate-spin text-[#bb0017]">
                      progress_activity
                    </span>
                    <span className="text-xs font-medium">Querying shift records...</span>
                  </div>
                </td>
              </tr>
            ) : shifts.length === 0 ? (
              <tr>
                <td colSpan={9} className="py-16 text-center">
                  <div className="flex flex-col items-center justify-center gap-2 text-slate-400">
                    <span className="material-symbols-outlined text-[36px] text-slate-300">
                      folder_off
                    </span>
                    <span className="text-xs font-semibold text-slate-600">No Shift Records Found</span>
                    <span className="text-[11px] text-slate-400 max-w-sm">
                      No shift activity matches the selected date range, branch, or search criteria.
                    </span>
                  </div>
                </td>
              </tr>
            ) : (
              shifts.map((shift) => (
                <ShiftRow
                  key={shift.id}
                  shift={shift}
                  onReview={onReview}
                  onCorrect={onCorrect}
                  isExpanded={expandedShiftIds ? expandedShiftIds.has(shift.id) : undefined}
                  onToggleExpand={onToggleExpandRow}
                />
              ))
            )}
          </tbody>
        </table>
      </div>

      {/* Pagination Footer */}
      <TablePagination
        page={page}
        pageSize={pageSize}
        total={total}
        itemLabel="shifts"
        onPageChange={onPageChange}
        onPageSizeChange={onPageSizeChange}
      />
    </div>
  )
}
