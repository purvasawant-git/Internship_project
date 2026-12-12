import { useMemo, useState } from 'react'
import {
  INITIAL_LIVE_DRIVERS,
  filterLiveDrivers,
  type LiveDriverRecord,
} from '../data/liveDriversData'

export function useLiveDriversFilter() {
  const [drivers] = useState<LiveDriverRecord[]>(INITIAL_LIVE_DRIVERS)
  const [search, setSearch] = useState('')
  const [branch, setBranch] = useState('All Branches')
  const [category, setCategory] = useState('All Categories')
  const [status, setStatus] = useState('All Statuses')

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
