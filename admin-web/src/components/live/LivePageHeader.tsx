import { memo, useState } from 'react'
import { ShowHelpButton, PageHelpBanner } from '../common/PageHelpBanner'
import { PayrollRefreshButton } from '../common/PayrollRefreshButton'

interface LivePageHeaderProps {
  activeTab: 'List' | 'Map'
  totalCount: number
  helpText: string
  onRefresh?: () => void
}

export const LivePageHeader = memo(function LivePageHeader({
  activeTab,
  totalCount,
  helpText,
  onRefresh,
}: LivePageHeaderProps) {
  const [showHelp, setShowHelp] = useState(false)

  return (
    <>
      <div className="shrink-0 bg-white border-b border-slate-200 px-3 sm:px-6 py-2.5 shadow-2xs z-30 flex items-center justify-between gap-3">
        {/* Path Bar */}
        <div className="flex items-center gap-1.5 text-xs select-none min-w-0">
          <span className="font-medium text-slate-500">Live</span>
          <span className="text-slate-300">/</span>
          <span className="font-bold text-slate-900 truncate">{activeTab}</span>
        </div>

        {/* Right Actions: Count, Refresh, Show Help */}
        <div className="flex items-center gap-2.5 shrink-0">
          <span className="hidden sm:inline-flex items-center gap-1.5 text-xs text-slate-500">
            <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
            Showing <strong className="text-slate-800">{totalCount}</strong> live drivers
          </span>
          <PayrollRefreshButton onRefresh={onRefresh} label={`Live ${activeTab.toLowerCase()} refreshed`} />
          <ShowHelpButton isOpen={showHelp} onToggle={() => setShowHelp((prev) => !prev)} />
        </div>
      </div>

      <PageHelpBanner isOpen={showHelp} onClose={() => setShowHelp(false)}>
        {helpText}
      </PageHelpBanner>
    </>
  )
})
