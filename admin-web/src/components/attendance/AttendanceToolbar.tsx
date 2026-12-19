import { PageTopBar } from '../common/PageChrome'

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
    <PageTopBar
      breadcrumbs={['Chauffeur Management', 'Attendance', 'Overview']}
      onRefresh={onRefresh}
      refreshing={isFetching}
      refreshTitle="Refresh attendance records"
      showHelp={showHelp}
      onToggleHelp={onToggleHelp}
      actions={
        <>
          {canEdit && (
            <div className="flex items-center gap-2 shrink-0">
              <button
                type="button"
                onClick={onSave}
                disabled={unsavedCount === 0 || isSaving}
                title={
                  unsavedCount > 0
                    ? `Save ${unsavedCount} pending attendance change(s) to database`
                    : 'No unsaved changes'
                }
                className={`h-9 px-3.5 text-[13px] font-semibold rounded-[6px] transition-all flex items-center gap-1.5 cursor-pointer ${
                  unsavedCount > 0
                    ? 'bg-emerald-600 hover:bg-emerald-700 text-white'
                    : 'bg-slate-100 text-slate-400 border border-slate-200 cursor-not-allowed opacity-70'
                }`}
              >
                <span className={`material-symbols-outlined text-[16px] ${isSaving ? 'animate-spin' : ''}`}>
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
                  className="h-9 px-3 text-[13px] font-medium text-rose-700 bg-rose-50 hover:bg-rose-100 border border-rose-200 rounded-[6px] transition-colors cursor-pointer"
                >
                  Discard
                </button>
              )}
            </div>
          )}

          <button
            type="button"
            onClick={onToggleExpandAll}
            title={isAllExpanded ? 'Collapse all month grids' : 'Expand all month grids'}
            className="h-9 px-3.5 text-[13px] font-medium text-slate-700 bg-white hover:bg-slate-50 border border-slate-300 rounded-[6px] transition-colors flex items-center gap-1.5 cursor-pointer shrink-0"
          >
            <span className="material-symbols-outlined text-[16px] text-slate-600">
              {isAllExpanded ? 'unfold_less' : 'unfold_more'}
            </span>
            <span>{isAllExpanded ? 'Collapse All' : 'Expand All'}</span>
          </button>

          {canExport && (
            <button
              type="button"
              onClick={onExport}
              disabled={isExporting}
              title="Download monthly attendance Excel report"
              className="h-9 px-3.5 text-[13px] font-medium text-slate-700 bg-white hover:bg-slate-50 disabled:opacity-60 border border-slate-300 rounded-[6px] transition-colors flex items-center gap-1.5 cursor-pointer shrink-0"
            >
              <span className={`material-symbols-outlined text-[16px] ${isExporting ? 'animate-spin' : ''}`}>
                {isExporting ? 'progress_activity' : 'download'}
              </span>
              <span>{isExporting ? 'Exporting...' : 'Export'}</span>
            </button>
          )}
        </>
      }
    />
  )
}
