import { useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { LivePageHeader } from '../components/live/LivePageHeader'
import { LiveFiltersBar } from '../components/live/LiveFiltersBar'
import { LiveDriversTable } from '../components/live/LiveDriversTable'
import { LiveMapCanvas } from '../components/live/LiveMapCanvas'
import { useLiveDriversFilter } from '../hooks/useLiveDriversFilter'
import type { LiveDriverRecord } from '../data/liveDriversData'

export default function LiveMapPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const initialDriverId = searchParams.get('driver')

  const {
    filteredDrivers,
    search,
    setSearch,
    branch,
    setBranch,
    category,
    setCategory,
    status,
    setStatus,
  } = useLiveDriversFilter()

  const [selectedId, setSelectedId] = useState<string | null>(initialDriverId || '101')

  const selectedDriver = useMemo<LiveDriverRecord | null>(() => {
    if (filteredDrivers.length === 0) return null
    return filteredDrivers.find((d) => d.id === selectedId) || filteredDrivers[0]
  }, [filteredDrivers, selectedId])

  const handleSelectDriver = (driver: LiveDriverRecord) => {
    setSelectedId(driver.id)
    setSearchParams({ driver: driver.id }, { replace: true })
  }

  return (
    <div className="flex-1 flex flex-col h-[calc(100vh-3.75rem)] bg-white overflow-hidden">
      <LivePageHeader
        activeTab="Map"
        totalCount={filteredDrivers.length}
        helpText="Monitor live chauffeur positions across regions in a split table-and-map view. Click any driver in the left table or any vehicle pin on the map to view real-time coordinates, vehicle number, and last ping time."
      />

      <LiveFiltersBar
        search={search}
        onSearchChange={setSearch}
        branch={branch}
        onBranchChange={setBranch}
        category={category}
        onCategoryChange={setCategory}
        status={status}
        onStatusChange={setStatus}
        rightContent={
          <span className="px-2.5 py-1 rounded-full bg-slate-100 border border-slate-200 text-xs font-semibold text-slate-700">
            Total: {filteredDrivers.length}
          </span>
        }
      />

      {/* ── Split 2-Tab Layout: Left Drivers Table + Right Sharp-Edged Map ── */}
      <div className="flex-1 flex flex-col lg:flex-row min-h-0 overflow-hidden">
        {/* Left Pane: Drivers Table */}
        <div className="w-full lg:w-[46%] xl:w-[44%] flex flex-col border-b lg:border-b-0 lg:border-r border-slate-200 bg-white min-h-0">
          <div className="shrink-0 px-4 py-2.5 bg-white border-b border-slate-200 flex items-center justify-between">
            <span className="text-xs font-bold text-slate-900">Drivers</span>
            <span className="px-2.5 py-0.5 rounded-full bg-blue-50 text-blue-700 border border-blue-200 text-[11px] font-semibold">
              Total: {filteredDrivers.length}
            </span>
          </div>

          <LiveDriversTable
            drivers={filteredDrivers}
            variant="compact"
            selectedDriverId={selectedDriver?.id}
            onSelectDriver={handleSelectDriver}
            onActionLocate={handleSelectDriver}
          />
        </div>

        {/* Right Pane: Sharp-Edged Map View (no rounded corners) */}
        <div className="flex-1 min-h-[380px] lg:min-h-0 bg-slate-100 rounded-none overflow-hidden">
          <LiveMapCanvas
            drivers={filteredDrivers}
            selectedDriver={selectedDriver}
            onSelectDriver={handleSelectDriver}
          />
        </div>
      </div>
    </div>
  )
}
