interface TablePaginationProps {
  page: number
  pageSize: number
  total: number
  itemLabel?: string
  pageSizeOptions?: number[]
  onPageChange: (newPage: number) => void
  onPageSizeChange?: (newPageSize: number) => void
}

export function TablePagination({
  page,
  pageSize,
  total,
  itemLabel = 'items',
  pageSizeOptions = [15, 25, 50, 100],
  onPageChange,
  onPageSizeChange,
}: TablePaginationProps) {
  const totalPages = Math.max(1, Math.ceil(total / pageSize))
  const from = total > 0 ? (page - 1) * pageSize + 1 : 0
  const to = Math.min(page * pageSize, total)

  return (
    <div className="border-t border-slate-200 px-4 sm:px-6 py-3 bg-slate-50/70 flex flex-col sm:flex-row items-center justify-between gap-3 shrink-0">
      <div className="flex flex-wrap items-center justify-center sm:justify-start gap-2.5 sm:gap-4 text-xs text-slate-600 text-center sm:text-left">
        <span>
          Showing <strong className="text-slate-900">{from}</strong> to{' '}
          <strong className="text-slate-900">{to}</strong> of{' '}
          <strong className="text-slate-900">{total}</strong> {itemLabel}
        </span>

        {/* Page Size Selector */}
        {onPageSizeChange && (
          <div className="flex items-center gap-1.5 border-l border-slate-200 pl-3 sm:pl-4">
            <span className="text-[11px] text-slate-500">Rows:</span>
            <select
              value={pageSize}
              onChange={(e) => onPageSizeChange(Number(e.target.value))}
              className="px-2 py-1 text-xs bg-white border border-slate-200 rounded-md text-slate-700 cursor-pointer focus:outline-none focus:ring-1 focus:ring-slate-900"
            >
              {pageSizeOptions.map((size) => (
                <option key={size} value={size}>
                  {size}
                </option>
              ))}
            </select>
          </div>
        )}
      </div>

      {/* Page Navigation */}
      <div className="flex items-center justify-center gap-2 w-full sm:w-auto">
        <button
          type="button"
          onClick={() => onPageChange(page - 1)}
          disabled={page <= 1}
          className="px-3 py-1.5 text-xs font-medium text-slate-700 bg-white border border-slate-200 hover:bg-slate-100 disabled:opacity-40 disabled:cursor-not-allowed rounded-lg shadow-xs transition-colors cursor-pointer flex items-center gap-1"
        >
          <span className="material-symbols-outlined text-[16px]">chevron_left</span>
          <span>Previous</span>
        </button>

        <span className="text-xs font-semibold text-slate-700 px-2 font-mono">
          Page {page} of {totalPages}
        </span>

        <button
          type="button"
          onClick={() => onPageChange(page + 1)}
          disabled={page >= totalPages}
          className="px-3 py-1.5 text-xs font-medium text-slate-700 bg-white border border-slate-200 hover:bg-slate-100 disabled:opacity-40 disabled:cursor-not-allowed rounded-lg shadow-xs transition-colors cursor-pointer flex items-center gap-1"
        >
          <span>Next</span>
          <span className="material-symbols-outlined text-[16px]">chevron_right</span>
        </button>
      </div>
    </div>
  )
}
