import { Fragment, memo, useState } from 'react'
import {
  LIVE_CATEGORY_STYLES,
  LIVE_STATUS_STYLES,
  type LiveDriverRecord,
} from '../../data/liveDriversData'

interface LiveDriversTableProps {
  drivers: LiveDriverRecord[]
  variant?: 'full' | 'compact'
  selectedDriverId?: string | null
  onSelectDriver?: (driver: LiveDriverRecord) => void
  onActionLocate?: (driver: LiveDriverRecord) => void
}

/**
 * Reusable Live Drivers table matching img2 row & header design.
 * Supports 'full' mode (Live -> List) and 'compact' mode (Live -> Map left pane).
 */
export const LiveDriversTable = memo(function LiveDriversTable({
  drivers,
  variant = 'full',
  selectedDriverId,
  onSelectDriver,
  onActionLocate,
}: LiveDriversTableProps) {
  const [expandedId, setExpandedId] = useState<string | null>(null)
  const isCompact = variant === 'compact'
  const colSpan = isCompact ? 5 : 7

  const toggleExpand = (e: React.MouseEvent, id: string) => {
    e.stopPropagation()
    setExpandedId((prev) => (prev === id ? null : id))
  }

  return (
    <div className="flex-1 overflow-auto bg-white">
      <table className={`w-full text-left border-collapse ${isCompact ? 'min-w-[540px]' : 'min-w-[980px]'}`}>
        <thead>
          <tr className="bg-[#eef2f6] border-b border-slate-200 text-[11px] font-bold text-slate-500 uppercase tracking-wider sticky top-0 z-10 select-none">
            <th className="bg-[#eef2f6] py-3 px-4">Driver</th>
            <th className="bg-[#eef2f6] py-3 px-3">Branch</th>
            {!isCompact && <th className="bg-[#eef2f6] py-3 px-3">Category</th>}
            <th className="bg-[#eef2f6] py-3 px-3">
              {isCompact ? 'Location' : 'Current Location (Address & Co-ordinates)'}
            </th>
            <th className="bg-[#eef2f6] py-3 px-3">Status</th>
            {!isCompact && <th className="bg-[#eef2f6] py-3 px-3">Punch / Ping</th>}
            <th className="bg-[#eef2f6] py-3 px-4 text-right">Actions</th>
          </tr>
        </thead>

        <tbody className="divide-y divide-slate-100 text-xs">
          {drivers.map((d) => {
            const statusStyle = LIVE_STATUS_STYLES[d.status]
            const isSelected = selectedDriverId === d.id
            const isExpanded = expandedId === d.id

            return (
              <Fragment key={d.id}>
                <tr
                  onClick={() => onSelectDriver?.(d)}
                  className={`transition-colors ${
                    onSelectDriver ? 'cursor-pointer' : ''
                  } ${isSelected ? 'bg-rose-50/70' : 'hover:bg-slate-50/90'}`}
                >
                  {/* Driver: + Expand icon, Initials Avatar, Name, Flag badge, #ID • Mobile */}
                  <td className="py-3 px-4">
                    <div className="flex items-center gap-2.5">
                      <button
                        type="button"
                        onClick={(e) => toggleExpand(e, d.id)}
                        title={isExpanded ? 'Collapse details' : 'Expand live telemetry'}
                        className="w-5 h-5 rounded-full border border-slate-300 text-slate-500 hover:text-slate-800 hover:border-slate-400 flex items-center justify-center shrink-0 cursor-pointer transition-colors"
                      >
                        <span className="material-symbols-outlined text-[13px]">
                          {isExpanded ? 'remove' : 'add'}
                        </span>
                      </button>

                      <div className="w-8 h-8 rounded-full bg-slate-100 border border-slate-200 text-slate-700 font-bold text-[11px] flex items-center justify-center shrink-0">
                        {d.initials}
                      </div>

                      <div className="min-w-0">
                        <div className="flex items-center gap-1.5 flex-wrap">
                          <span className="font-semibold text-slate-900 truncate">{d.name}</span>
                          {d.flagged && (
                            <span className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded bg-rose-50 text-rose-700 border border-rose-200 text-[9px] font-bold uppercase tracking-wide">
                              <span className="material-symbols-outlined text-[11px]">warning</span>
                              FLAG
                            </span>
                          )}
                        </div>
                        <div className="text-[11px] text-slate-400">
                          #{d.id} • {d.mobile}
                        </div>
                      </div>
                    </div>
                  </td>

                  {/* Branch */}
                  <td className="py-3 px-3 text-slate-700 uppercase font-medium whitespace-nowrap">
                    {d.branch}
                  </td>

                  {/* Category Pill (Full List View) */}
                  {!isCompact && (
                    <td className="py-3 px-3 whitespace-nowrap">
                      <span
                        className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-[11px] font-medium ${LIVE_CATEGORY_STYLES}`}
                      >
                        {d.category}
                      </span>
                    </td>
                  )}

                  {/* Current Location: Address + Lat/Lng Coordinates */}
                  <td className="py-3 px-3">
                    <div className="max-w-[240px]">
                      <div className="text-slate-800 font-medium truncate" title={d.address}>
                        {d.address}
                      </div>
                      <div className="text-[11px] text-slate-400 font-mono">
                        {typeof d.lat === 'number' && typeof d.lng === 'number' && Number.isFinite(d.lat) && Number.isFinite(d.lng)
                          ? `${d.lat.toFixed(4)}, ${d.lng.toFixed(4)}`
                          : 'No GPS ping'}
                      </div>
                    </div>
                  </td>

                  {/* Status Pill */}
                  <td className="py-3 px-3 whitespace-nowrap">
                    <span
                      className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-medium ${statusStyle.badge}`}
                    >
                      <span className={`w-1.5 h-1.5 rounded-full ${statusStyle.dot}`} />
                      {d.status}
                    </span>
                  </td>

                  {/* Punch & Last Ping (Full List View) */}
                  {!isCompact && (
                    <td className="py-3 px-3 whitespace-nowrap">
                      <div className="text-[11px] text-slate-600">
                        <span className="text-slate-400 font-semibold mr-1">IN:</span>
                        {d.punchIn}
                      </div>
                      <div className="text-[11px] text-slate-400">Ping: {d.lastUpdated}</div>
                    </td>
                  )}

                  {/* Actions */}
                  <td className="py-3 px-4 text-right whitespace-nowrap">
                    <div className="inline-flex items-center gap-1.5">
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation()
                          onActionLocate?.(d)
                        }}
                        title={isCompact ? 'Focus on map' : 'View on Live Map'}
                        className="p-1.5 rounded-lg text-slate-500 hover:text-rose-600 hover:bg-rose-50 transition-colors cursor-pointer"
                      >
                        <span className="material-symbols-outlined text-[17px]">location_on</span>
                      </button>
                      <button
                        type="button"
                        onClick={(e) => toggleExpand(e, d.id)}
                        title="View driver telemetry"
                        className="p-1.5 rounded-lg text-slate-500 hover:text-slate-900 hover:bg-slate-100 transition-colors cursor-pointer"
                      >
                        <span className="material-symbols-outlined text-[17px]">fact_check</span>
                      </button>
                    </div>
                  </td>
                </tr>

                {/* Expandable Live Telemetry Row */}
                {isExpanded && (
                  <tr className="bg-slate-50/80">
                    <td colSpan={colSpan} className="px-12 py-2.5 border-b border-slate-200">
                      <div className="flex flex-wrap items-center gap-x-6 gap-y-1.5 text-[11px] text-slate-600">
                        <span>
                          <strong className="text-slate-800">Vehicle:</strong> {d.vehicleNo}
                        </span>
                        <span>
                          <strong className="text-slate-800">Category:</strong> {d.category}
                        </span>
                        <span>
                          <strong className="text-slate-800">Shift:</strong> {d.dateLabel} ({d.shiftLabel})
                        </span>
                        <span>
                          <strong className="text-slate-800">Speed:</strong> {d.speedKmh} km/h
                        </span>
                        <span>
                          <strong className="text-slate-800">Co-ordinates:</strong>{' '}
                          {typeof d.lat === 'number' && typeof d.lng === 'number' && Number.isFinite(d.lat) && Number.isFinite(d.lng)
                            ? `Lat ${d.lat.toFixed(4)}, Lng ${d.lng.toFixed(4)}`
                            : 'No GPS ping'}
                        </span>
                        <span>
                          <strong className="text-slate-800">Last Updated:</strong> {d.lastUpdated}
                        </span>
                      </div>
                    </td>
                  </tr>
                )}
              </Fragment>
            )
          })}

          {drivers.length === 0 && (
            <tr>
              <td colSpan={colSpan} className="py-12 text-center text-slate-400 text-xs">
                No live drivers found matching the selected filters.
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  )
})
