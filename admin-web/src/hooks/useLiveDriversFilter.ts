import { useEffect, useMemo, useState } from 'react'
import { apiClient } from '../api/client'
import {
  INITIAL_LIVE_DRIVERS,
  filterLiveDrivers,
  type LiveDriverRecord,
} from '../data/liveDriversData'

export function useLiveDriversFilter() {
  const [drivers, setDrivers] = useState<LiveDriverRecord[]>(INITIAL_LIVE_DRIVERS)
  const [search, setSearch] = useState('')
  const [branch, setBranch] = useState('All Branches')
  const [category, setCategory] = useState('All Categories')
  const [status, setStatus] = useState('All Statuses')

  useEffect(() => {
    let active = true
    const fetchLive = () => {
      apiClient
        .get('/v1/admin/live/drivers')
        .then((res) => {
          if (active && Array.isArray(res.data?.items)) {
            setDrivers(res.data.items)
          }
        })
        .catch(() => {
          // Keep initial empty/fallback state on network error
        })
    }
    fetchLive()
    const timer = window.setInterval(fetchLive, 15000)
    return () => {
      active = false
      window.clearInterval(timer)
    }
  }, [])

  const filteredDrivers = useMemo(
    () => filterLiveDrivers(drivers, { search, branch, category, status }),
    [drivers, search, branch, category, status]
  )

  return {
    drivers,
    filteredDrivers,
    search,
    setSearch,
    branch,
    setBranch,
    category,
    setCategory,
    status,
    setStatus,
  }
}
