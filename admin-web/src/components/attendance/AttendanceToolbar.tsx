import { ShowHelpButton } from '../common/PageHelpBanner'

interface AttendanceToolbarProps {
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
  showHelp?: boolean
  onToggleHelp?: () => void
}

export function AttendanceToolbar({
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
  showHelp = false,
  onToggleHelp,
}: AttendanceToolbarProps) {
  return (
    <div className="flex items-center justify-between gap-3 border-b border-slate-100 pb-1.5">
      {/* Breadcrumb Path on Left (Replacing 'Attendance' in bold as requested) */}
      <div className="flex items-center gap-1.5 text-xs select-none">
        <span className="font-medium text-slate-500">Chauffeur Management</span>
        <span className="text-slate-300">/</span>
        <span className="font-medium text-slate-500">Attendance</span>
        <span className="text-slate-300">/</span>
        <span className="font-bold text-slate-900">Overview</span>
      </div>

      {/* Toolbar Actions: Save -> Discard -> Expand All -> Export -> Refresh -> Show Help */}
      <div className="flex items-center gap-2 flex-wrap sm:flex-nowrap shrink-0">

        {/* Save Button for Confirming Writes to Database */}
        {canEdit && (
          <div className="flex items-center gap-1.5 shrink-0">
            <button
              type="button"
              onClick={onSave}
              disabled={unsavedCount === 0 || isSaving}
              title={
                unsavedCount > 0
                  ? `Save ${unsavedCount} pending attendance change(s) to database`
                  : 'No unsaved changes'
              }
              className={`h-7.5 px-2.5 py-1 text-xs font-bold rounded-lg transition-all flex items-center gap-1.5 cursor-pointer shadow-2xs ${
                unsavedCount > 0
                  ? 'bg-emerald-600 hover:bg-emerald-700 text-white ring-2 ring-emerald-500/30'
                  : 'bg-slate-100 text-slate-400 border border-slate-200 cursor-not-allowed opacity-60'
              }`}
            >
              <span className={`material-symbols-outlined text-[15px] ${isSaving ? 'animate-spin' : ''}`}>
                {isSaving ? 'progress_activity' : 'save'}
              </span>
              <span>{isSaving ? 'Saving...' : unsavedCount > 0 ? `Save (${unsavedCount})` : 'Saved'}</span>
            </button>

            {unsavedCount > 0 && onDiscard && (
              <button
                type="button"
                onClick={onDiscard}
                disabled={isSaving}
                title="Discard unsaved changes and reload from database"
                className="h-7.5 px-2 py-1 text-xs font-semibold text-rose-700 bg-rose-50 hover:bg-rose-100 border border-rose-200 rounded-lg transition-colors cursor-pointer"
              >
                Discard
              </button>
            )}
          </div>
        )}

        {/* Expand All / Collapse All Button */}
        <button
          type="button"
          onClick={onToggleExpandAll}
          title={isAllExpanded ? 'Collapse all month grids' : 'Expand all month grids'}
          className="h-7.5 px-2.5 py-1 text-xs font-semibold text-slate-700 bg-white hover:bg-slate-50 border border-slate-200 rounded-lg shadow-2xs transition-colors flex items-center gap-1.5 cursor-pointer shrink-0"
        >
          <span className="material-symbols-outlined text-[16px] text-slate-600">
            {isAllExpanded ? 'unfold_less' : 'unfold_more'}
          </span>
          <span>{isAllExpanded ? 'Collapse All' : 'Expand All'}</span>
        </button>

        {/* Export Button */}
        {canExport && (
          <button
            type="button"
            onClick={onExport}
            disabled={isExporting}
            title="Download monthly attendance Excel report"
            className="h-7.5 px-2.5 py-1 text-xs font-semibold text-slate-700 bg-white hover:bg-slate-50 disabled:opacity-60 border border-slate-200 rounded-lg shadow-2xs transition-colors flex items-center gap-1.5 cursor-pointer shrink-0"
          >
            <span className={`material-symbols-outlined text-[15px] ${isExporting ? 'animate-spin' : ''}`}>
              {isExporting ? 'progress_activity' : 'download'}
            </span>
            <span>{isExporting ? 'Exporting...' : 'Export'}</span>
          </button>
        )}

        {/* Refresh Button */}
        <button
          type="button"
          onClick={onRefresh}
          disabled={isFetching}
          title="Refresh attendance records"
          className="h-7.5 w-7.5 p-1 text-slate-600 hover:text-slate-900 bg-white hover:bg-slate-50 border border-slate-200 rounded-lg shadow-2xs transition-colors flex items-center justify-center cursor-pointer shrink-0"
        >
          <span className={`material-symbols-outlined text-[16px] ${isFetching ? 'animate-spin' : ''}`}>
            refresh
          </span>
        </button>

        {onToggleHelp && (
          <ShowHelpButton isOpen={showHelp} onToggle={onToggleHelp} />
        )}
      </div>
    </div>
  )
}
