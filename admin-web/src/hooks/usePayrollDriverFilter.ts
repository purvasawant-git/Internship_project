import { useMemo, useState } from 'react'
import { useAuth } from '../auth/AuthContext'
import { STEADY_DRIVERS, type DriverPayrollProfile } from '../data/payrollData'

export function usePayrollDriverFilter(drivers: DriverPayrollProfile[] = STEADY_DRIVERS) {
  const { user } = useAuth()
  const [selectedBranch, setSelectedBranch] = useState('All Branches')
  const [selectedCategory, setSelectedCategory] = useState('All Categories')
  const [selectedEmpCode, setSelectedEmpCode] = useState(drivers[0]?.empCode || '')

  const scopedDrivers = useMemo(() => {
    if (!user || user.role === 'super_admin') return drivers
    const allowedNames = user.allowed_branch_names?.length
      ? user.allowed_branch_names.map((n) => n.toLowerCase())
      : user.branch_name
        ? [user.branch_name.toLowerCase()]
        : null
    if (!allowedNames) return drivers
    return drivers.filter((d) => allowedNames.includes(d.branch.toLowerCase()))
  }, [drivers, user])

  const filteredDrivers = useMemo(
    () =>
      scopedDrivers.filter((d) => {
        const matchesBranch =
          selectedBranch === 'All Branches' ||
          d.branch.toLowerCase() === selectedBranch.toLowerCase()
        const matchesCategory =
          selectedCategory === 'All Categories' ||
          d.category.toLowerCase() === selectedCategory.toLowerCase()
        return matchesBranch && matchesCategory
      }),
    [scopedDrivers, selectedBranch, selectedCategory]
  )

  const selectedDriver = useMemo(
    () => filteredDrivers.find((d) => d.empCode === selectedEmpCode) || filteredDrivers[0] || scopedDrivers[0],
    [filteredDrivers, selectedEmpCode, scopedDrivers]
  )

  return {
    selectedBranch,
    setSelectedBranch,
    selectedCategory,
    setSelectedCategory,
    selectedEmpCode,
    setSelectedEmpCode,
    filteredDrivers,
    selectedDriver,
  }
}
