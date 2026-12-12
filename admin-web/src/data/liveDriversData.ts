export type LiveDriverStatus = 'Online' | 'On Trip' | 'Offline'

export interface LiveDriverRecord {
  id: string
  initials: string
  name: string
  mobile: string
  vehicleNo: string
  branch: string
  category: string
  status: LiveDriverStatus
  flagged?: boolean
  dateLabel: string
  shiftLabel: string
  punchIn: string
  punchOut?: string
  lastUpdated: string
  lat: number
  lng: number
  address: string
  speedKmh: number
  mapX: number
  mapY: number
}

export interface LiveClusterNode {
  id: string
  count: number
  x: number
  y: number
  area: string
}

export const LIVE_STATUS_STYLES: Record<
  LiveDriverStatus,
  { badge: string; dot: string; marker: string }
> = {
  Online: {
    badge: 'bg-emerald-50 text-emerald-700 border border-emerald-200',
    dot: 'bg-emerald-500',
    marker: '#16a34a',
  },
  'On Trip': {
    badge: 'bg-blue-50 text-blue-700 border border-blue-200',
    dot: 'bg-blue-500',
    marker: '#2563eb',
  },
  Offline: {
    badge: 'bg-slate-100 text-slate-600 border border-slate-200',
    dot: 'bg-slate-400',
    marker: '#64748b',
  },
}

export const LIVE_CATEGORY_STYLES = 'bg-violet-50 text-violet-700 border border-violet-200'

export const LIVE_BRANCH_OPTIONS = [
  'All Branches',
  'Airoli STR',
  'Ahmedabad',
  'Mumbai',
  'Delhi',
  'Bangalore',
  'Pune',
]

export const LIVE_CATEGORY_OPTIONS = [
  'All Categories',
  'Standard STR',
  'Executive Corporate',
  'Daily Corporate 10H',
  'Luxury Chauffeur',
  'Local On-Demand',
]

export const LIVE_STATUS_OPTIONS: Array<'All Statuses' | LiveDriverStatus> = [
  'All Statuses',
  'Online',
  'On Trip',
  'Offline',
]

export const INITIAL_LIVE_DRIVERS: LiveDriverRecord[] = []

export const LIVE_CLUSTER_NODES: LiveClusterNode[] = []

export function filterLiveDrivers(
  drivers: LiveDriverRecord[],
  filters: {
    search: string
    branch: string
    category: string
    status: string
  }
): LiveDriverRecord[] {
  const q = filters.search.trim().toLowerCase()
  return drivers.filter((d) => {
    if (filters.branch !== 'All Branches' && d.branch.toLowerCase() !== filters.branch.toLowerCase()) {
      return false
    }
    if (
      filters.category !== 'All Categories' &&
      d.category.toLowerCase() !== filters.category.toLowerCase()
    ) {
      return false
    }
    if (filters.status !== 'All Statuses' && d.status !== filters.status) {
      return false
    }
    if (q) {
      const hay = `${d.name} ${d.id} ${d.mobile} ${d.vehicleNo} ${d.address} ${d.branch}`.toLowerCase()
      if (!hay.includes(q)) return false
    }
    return true
  })
}
