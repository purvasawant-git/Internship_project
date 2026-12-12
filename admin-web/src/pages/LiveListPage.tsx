import { useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { LivePageHeader } from '../components/live/LivePageHeader'
import { LiveFiltersBar } from '../components/live/LiveFiltersBar'
import { LiveDriversTable } from '../components/live/LiveDriversTable'
import { useLiveDriversFilter } from '../hooks/useLiveDriversFilter'
import type { LiveDriverRecord } from '../data/liveDriversData'

export default function LiveListPage() {
  const navigate = useNavigate()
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

  const handleLocateOnMap = useCallback(
    (driver: LiveDriverRecord) => {
      navigate(`/live/map?driver=${driver.id}`)
    },
    [navigate]
  )

  return (
    <div className="flex-1 flex flex-col min-h-[calc(100vh-3.75rem)] bg-white">
      <LivePageHeader
        activeTab="List"
        totalCount={filteredDrivers.length}
        helpText="View all active drivers with their current GPS location address, latitude/longitude coordinates, shift status, and last ping timestamp. Click the location pin icon on any driver row to inspect them directly on the Live Map."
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
          <button
            type="button"
            onClick={() => navigate('/live/map')}
            className="h-8 px-3 py-1 text-xs font-semibold text-slate-700 bg-white hover:bg-slate-50 border border-slate-200 rounded-lg shadow-2xs transition-colors cursor-pointer flex items-center gap-1.5"
          >
            <span className="material-symbols-outlined text-[15px] text-rose-600">map</span>
            <span>Open Map View</span>
          </button>
        }
      />

      <LiveDriversTable
        drivers={filteredDrivers}
        variant="full"
        onActionLocate={handleLocateOnMap}
      />
    </div>
  )
}
