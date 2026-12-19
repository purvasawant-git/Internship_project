import { useState, useEffect } from 'react'
import { apiClient } from '../api/client'
import { useToast } from '../components/common/Toast'
import { DriverProfileModal } from '../components/masters/DriverProfileModal'
import { AddDriverModal } from '../components/masters/AddDriverModal'
import { TablePagination } from '../components/common/TablePagination'
import { useAuth } from '../auth/AuthContext'
import { can, getEffectiveBranches, getAllowedBranchIds } from '../auth/rbac'

interface DriverItem {
  id: number
  name: string
  branch_id?: number | null
  branch_name?: string | null
  login_id_masked: string
  login_type: string
  mobile?: string | null
  default_category?: string | null
  ride_category?: string | null
  ride_category_id?: number | null
  reporting_from?: string | null
  reporting_to?: string | null
  working_hours_display?: string | null
  default_duty_hours?: number | null
  is_active: boolean
  must_change_password: boolean
  source_company?: string | null
  created_at: string
}

interface PaginatedDriversResponse {
  items: DriverItem[]
  total: number
  page: number
  page_size: number
  total_pages: number
}

interface BranchItem {
  id: number
  name: string
}



export default function DriversRegistry() {
  const { showToast } = useToast()
  const { user } = useAuth()

  const canCreateDriver = can(user, 'create', 'drivers')
  const canEditDriver = can(user, 'edit', 'drivers')
  const canExportDrivers = can(user, 'export', 'drivers')

  const [drivers, setDrivers] = useState<DriverItem[]>([])
  const [branches, setBranches] = useState<BranchItem[]>([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)

  // Filters
  const [search, setSearch] = useState('')
  const [filterStatus, setFilterStatus] = useState<'all' | 'active' | 'inactive'>('active')
  const [selectedBranchId, setSelectedBranchId] = useState<string>('all')
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(25)

  const effectiveBranches = getEffectiveBranches(user, branches)
  const allowedBranchIds = getAllowedBranchIds(user)
  const isSingleBranchLocked = allowedBranchIds !== null && allowedBranchIds.length === 1

  useEffect(() => {
    if (isSingleBranchLocked && selectedBranchId !== String(allowedBranchIds[0])) {
      setSelectedBranchId(String(allowedBranchIds[0]))
    }
  }, [isSingleBranchLocked, selectedBranchId, allowedBranchIds])

  // Action states
  const [selectedDriverId, setSelectedDriverId] = useState<number | null>(null)
  const [selectedDriverName, setSelectedDriverName] = useState<string>('')
  const [driverEditMode, setDriverEditMode] = useState(false)
  const [showAddModal, setShowAddModal] = useState(false)
  const [isExporting, setIsExporting] = useState(false)
  const [processingId, setProcessingId] = useState<number | null>(null)

  // Load branches
  useEffect(() => {
    async function loadBranches() {
      try {
        const res = await apiClient.get<BranchItem[]>('/v1/admin/branches')
        if (Array.isArray(res.data)) setBranches(res.data)
      } catch {
        // gracefully handle
      }
    }
    loadBranches()
  }, [])

  // Load drivers
  const fetchDrivers = async () => {
    setLoading(true)
    setErrorMessage(null)
    try {
      const params: Record<string, string | number | boolean> = {
        page,
        page_size: pageSize,
      }

      if (search.trim()) params.search = search.trim()
      if (selectedBranchId !== 'all') params.branch_id = Number(selectedBranchId)
      if (filterStatus === 'active') params.is_active = true
      if (filterStatus === 'inactive') params.is_active = false

      const res = await apiClient.get<PaginatedDriversResponse>('/v1/admin/drivers', { params })
      setDrivers(res.data.items || [])
      setTotal(res.data.total || 0)
    } catch (err: unknown) {
      const error = err as { response?: { data?: { detail?: string } } }
      const msg = error.response?.data?.detail || 'Failed to fetch driver records from backend.'
      setErrorMessage(typeof msg === 'string' ? msg : 'Error loading drivers.')
      setDrivers([])
      setTotal(0)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchDrivers()
  }, [page, pageSize, filterStatus, selectedBranchId])

  // Search debounce / on submit
  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    setPage(1)
    fetchDrivers()
  }

  // Toggle active/inactive
  const handleToggleStatus = async (driver: DriverItem) => {
    const action = driver.is_active ? 'deactivate' : 'activate'
    const confirmText = driver.is_active
      ? `Are you sure you want to deactivate ${driver.name}? Their active mobile session will be terminated.`
      : `Activate driver ${driver.name}?`

    if (!window.confirm(confirmText)) return

    setProcessingId(driver.id)
    try {
      await apiClient.post(`/v1/admin/drivers/${driver.id}/${action}`)
      fetchDrivers()
    } catch {
      alert(`Failed to ${action} driver. Please try again.`)
    } finally {
      setProcessingId(null)
    }
  }

  // Reset driver password to standard driver@autoriders
  const handleResetPassword = async (driver: DriverItem) => {
    const confirmText = `Reset password for driver "${driver.name}" (Mobile: ${driver.mobile || driver.login_id_masked})?\n\nThe password will be reset to the default "driver@autoriders". Existing active sessions will be terminated.`
    if (!window.confirm(confirmText)) return

    setProcessingId(driver.id)
    try {
      const res = await apiClient.post<{ temp_password: string; login_id: string; driver_name: string }>(
        `/v1/admin/drivers/${driver.id}/reset-password`
      )
      showToast(`Password for ${driver.name} reset to: ${res.data.temp_password}`, 'success')
    } catch (err: unknown) {
      const error = err as { response?: { data?: { detail?: string } } }
      showToast(error.response?.data?.detail || 'Failed to reset driver password.', 'error')
    } finally {
      setProcessingId(null)
    }
  }

  const handleExport = async () => {
    setIsExporting(true)
    try {
      const params: Record<string, string | number | boolean> = {}
      if (search.trim()) params.search = search.trim()
      if (selectedBranchId !== 'all') params.branch_id = Number(selectedBranchId)
      if (filterStatus === 'active') params.is_active = true
      if (filterStatus === 'inactive') params.is_active = false

      const response = await apiClient.get('/v1/admin/drivers/export', {
        params,
        responseType: 'blob',
      })

      const blob = new Blob([response.data], { type: 'text/csv;charset=utf-8;' })
      const url = window.URL.createObjectURL(blob)
      const link = document.createElement('a')
      const today = new Date().toISOString().slice(0, 10)
      link.href = url
      link.setAttribute('download', `drivers_${today}.csv`)
      document.body.appendChild(link)
      link.click()
      link.parentNode?.removeChild(link)
      window.URL.revokeObjectURL(url)

      showToast('Drivers registry exported successfully!', 'success')
    } catch {
      showToast('Failed to export drivers data. Please try again.', 'error')
    } finally {
      setIsExporting(false)
    }
  }

  return (
    <div className="flex-1 flex flex-col min-h-[calc(100vh-4rem)] bg-slate-50">
      {/* ── Top Controls / Filters Bar (Full Width, matching Operations page) ─── */}
      <div className="bg-white border-b border-slate-200 px-4 sm:px-6 pt-3 pb-4 flex flex-col gap-3 relative z-20">
        {/* Top Header Row: Title & Action Buttons */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-slate-100 pb-2">
          <div className="flex items-center gap-2.5">
            <span className="text-xs font-semibold text-slate-800">Drivers Registry</span>
            <span className="text-[11px] bg-slate-100 text-slate-600 px-2 py-0.5 rounded-full font-medium">
              {total} total drivers
            </span>
          </div>

          <div className="flex items-center gap-2.5 self-end sm:self-auto">
            {/* Export Button (Hidden if !can(user, 'export', 'drivers')) */}
            {canExportDrivers && (
              <button
                type="button"
                onClick={handleExport}
                disabled={isExporting || loading}
                title="Export drivers list to CSV"
                className="px-3 py-2 text-xs font-semibold text-slate-700 bg-white hover:bg-slate-50 disabled:opacity-60 border border-slate-200 rounded-lg shadow-2xs transition-colors flex items-center gap-1.5 cursor-pointer"
              >
                <span className={`material-symbols-outlined text-[16px] ${isExporting ? 'animate-spin' : ''}`}>
                  {isExporting ? 'progress_activity' : 'download'}
                </span>
                <span>{isExporting ? 'Exporting...' : 'Export'}</span>
              </button>
            )}

            {/* Refresh Button */}
            <button
              type="button"
              onClick={fetchDrivers}
              disabled={loading}
              title="Refresh driver list"
              className="p-2 text-slate-600 hover:text-slate-900 bg-white hover:bg-slate-50 border border-slate-200 rounded-lg shadow-2xs transition-colors flex items-center justify-center cursor-pointer"
            >
              <span className={`material-symbols-outlined text-[18px] ${loading ? 'animate-spin' : ''}`}>
                refresh
              </span>
            </button>

            {/* Add Driver Button in Red Autoriders Style */}
            {canCreateDriver && (
              <button
                type="button"
                onClick={() => setShowAddModal(true)}
                className="px-5 py-2 text-xs font-semibold text-white bg-[#bb0017] hover:bg-[#a00014] rounded-lg shadow-xs transition-all flex items-center gap-1.5 cursor-pointer"
              >
                <span className="material-symbols-outlined text-[16px]">add</span>
                <span>Add Driver</span>
              </button>
            )}
          </div>
        </div>

        {/* Second Row: Soft Rounded Inputs */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-12 gap-3 items-center pt-1">
          {/* Search Input Form */}
          <form onSubmit={handleSearchSubmit} className="lg:col-span-5 relative">
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search driver name, mobile, DL number..."
              className="w-full px-4 py-2.5 text-xs bg-slate-100/70 hover:bg-slate-100 border border-transparent rounded-xl focus:outline-none focus:ring-1 focus:ring-slate-800 focus:bg-white text-slate-900 placeholder:text-slate-400 transition-colors"
            />
            {search && (
              <button
                type="button"
                onClick={() => {
                  setSearch('')
                  setPage(1)
                }}
                className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 p-0.5 cursor-pointer"
              >
                <span className="material-symbols-outlined text-[16px]">close</span>
              </button>
            )}
          </form>

          {/* Status Dropdown Filter */}
          <div className="lg:col-span-3 relative">
            <select
              value={filterStatus}
              onChange={(e) => {
                setFilterStatus(e.target.value as 'all' | 'active' | 'inactive')
                setPage(1)
              }}
              className="w-full px-4 pr-9 py-2.5 text-xs rounded-xl focus:outline-none text-slate-800 appearance-none transition-colors border border-transparent bg-slate-100/70 hover:bg-slate-100 cursor-pointer focus:ring-1 focus:ring-slate-800 focus:bg-white font-medium"
            >
              <option value="active">Active Drivers</option>
              <option value="inactive">Inactive Drivers</option>
              <option value="all">All Drivers</option>
            </select>
            <span className="material-symbols-outlined absolute right-3 top-1/2 -translate-y-1/2 text-[18px] text-slate-400 pointer-events-none">
              expand_more
            </span>
          </div>

          {/* Branch Filter */}
          <div className="lg:col-span-4 relative">
            <select
              value={isSingleBranchLocked ? String(allowedBranchIds[0]) : selectedBranchId}
              disabled={isSingleBranchLocked}
              onChange={(e) => {
                setSelectedBranchId(e.target.value)
                setPage(1)
              }}
              className={`w-full px-4 pr-9 py-2.5 text-xs rounded-xl focus:outline-none text-slate-800 appearance-none transition-colors border border-transparent ${
                isSingleBranchLocked
                  ? 'bg-slate-100/90 cursor-not-allowed opacity-90 font-medium'
                  : 'bg-slate-100/70 hover:bg-slate-100 cursor-pointer focus:ring-1 focus:ring-slate-800 focus:bg-white'
              }`}
            >
              {allowedBranchIds === null && (
                <option value="all">All branches (Nationwide)</option>
              )}
              {effectiveBranches.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name}
                </option>
              ))}
            </select>
            <span className="material-symbols-outlined absolute right-3 top-1/2 -translate-y-1/2 text-[18px] text-slate-400 pointer-events-none">
              {isSingleBranchLocked ? 'lock' : 'expand_more'}
            </span>
          </div>
        </div>
      </div>

      {/* ── Driver Table Container (Full Width Edge to Edge) ─── */}
      <div className="flex-1 flex flex-col bg-white min-h-[460px]">
        {/* Error Notice */}
        {errorMessage && (
          <div className="mx-6 mt-4 p-3.5 bg-rose-50 border border-rose-200 rounded-xl text-xs text-rose-700 flex items-center justify-between shadow-xs">
            <span className="flex items-center gap-2">
              <span className="material-symbols-outlined text-[18px] text-rose-500">error</span>
              {errorMessage}
            </span>
            <button type="button" onClick={fetchDrivers} className="text-xs font-semibold underline text-rose-800 cursor-pointer">
              Retry
            </button>
          </div>
        )}

        {/* Table */}
        <div className="flex-1 overflow-auto">
          <table className="w-full text-left border-collapse min-w-[950px]">
            <thead>
              <tr className="bg-white border-b border-slate-200 text-[11px] font-semibold text-slate-400 uppercase tracking-wider sticky top-0 z-10">
                <th title="Chauffeur full name and ID" className="py-3 px-6">DRIVER</th>
                <th title="Registered 10-digit mobile / login username" className="py-3 px-6">MOBILE</th>
                <th title="Assigned depot / branch" className="py-3 px-6">BRANCH</th>
                <th title="Assigned ride category (Corporate or STR)" className="py-3 px-6">CATEGORY</th>
                <th title="Locked duty reporting window and working hours" className="py-3 px-6">TIMINGS & WORKING HOURS</th>
                <th title="Active or Inactive account status" className="py-3 px-6">STATUS</th>
                <th title="View, edit, reset password, or activate/deactivate driver" className="py-3 px-6 text-right sticky right-0 bg-white z-20 shadow-[-4px_0_8px_rgba(0,0,0,0.04)]">ACTIONS</th>
              </tr>
            </thead>
            <tbody className="text-xs divide-y divide-slate-100">
              {loading ? (
                Array.from({ length: 5 }).map((_, i) => (
                  <tr key={i} className="animate-pulse">
                    <td className="py-3.5 px-6"><div className="h-3.5 w-32 bg-slate-200 rounded" /></td>
                    <td className="py-3.5 px-6"><div className="h-3 w-20 bg-slate-200 rounded" /></td>
                    <td className="py-3.5 px-6"><div className="h-3 w-24 bg-slate-200 rounded" /></td>
                    <td className="py-3.5 px-6"><div className="h-3 w-24 bg-slate-200 rounded" /></td>
                    <td className="py-3.5 px-6"><div className="h-3 w-28 bg-slate-200 rounded" /></td>
                    <td className="py-3.5 px-6"><div className="h-4 w-14 bg-slate-200 rounded-full" /></td>
                    <td className="py-3.5 px-6 text-right sticky right-0 bg-white"><div className="h-6 w-20 bg-slate-200 rounded ml-auto" /></td>
                  </tr>
                ))
              ) : drivers.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-12 text-center text-slate-400">
                    <div className="flex flex-col items-center justify-center gap-2">
                      <span className="material-symbols-outlined text-[36px]">no_accounts</span>
                      <p className="text-sm font-semibold text-slate-600">No drivers found</p>
                      <p className="text-xs text-slate-400">No driver records matching your filters.</p>
                    </div>
                  </td>
                </tr>
              ) : (
                drivers.map((driver) => (
                  <tr
                    key={driver.id}
                    onClick={() => {
                      setSelectedDriverId(driver.id)
                      setSelectedDriverName(driver.name)
                      setDriverEditMode(false)
                    }}
                    className="group hover:bg-slate-50/80 transition-colors cursor-pointer"
                  >
                    {/* Name */}
                    <td className="py-3.5 px-6">
                      <div>
                        <div className="font-semibold text-slate-900 leading-tight hover:text-indigo-600 transition-colors">
                          {driver.name}
                        </div>
                        <div className="text-[10px] text-slate-400 mt-0.5">
                          ID #{driver.id}
                        </div>
                      </div>
                    </td>

                    {/* Mobile */}
                    <td className="py-3.5 px-6 font-mono text-[11px] text-slate-700">
                      {driver.mobile || driver.login_id_masked || '—'}
                    </td>

                    {/* Branch */}
                    <td className="py-3.5 px-6 text-slate-700">
                      <span className="font-medium text-slate-800">{driver.branch_name}</span>
                    </td>

                    {/* Default Category */}
                    <td className="py-3.5 px-6">
                      <span className="text-slate-600">
                        {driver.default_category || '—'}
                      </span>
                    </td>

                    {/* Timings & Working Hours (Locked to Category) */}
                    <td className="py-3.5 px-6">
                      <div className="flex flex-col gap-0.5">
                        <div className="flex items-center gap-1.5 font-medium text-slate-800">
                          {driver.reporting_from && driver.reporting_to ? (
                            <span className="font-mono text-[11px]">
                              {driver.reporting_from} – {driver.reporting_to}
                            </span>
                          ) : (
                            <span className="text-slate-400 font-mono text-[11px]">—</span>
                          )}
                          <span
                            className="inline-flex items-center gap-0.5 text-[9px] font-semibold text-slate-500 bg-slate-100 border border-slate-200 px-1 py-0.2 rounded"
                            title="Timings are locked to the assigned Ride Category (Single Source of Truth)"
                          >
                            <span className="material-symbols-outlined text-[10px]">lock</span>
                            Category
                          </span>
                        </div>
                        <div className="text-[11px] text-slate-500">
                          {driver.working_hours_display || (driver.default_duty_hours ? `${driver.default_duty_hours} hrs` : '—')}
                        </div>
                      </div>
                    </td>

                    {/* Status */}
                    <td className="py-3.5 px-6">
                      {driver.is_active ? (
                        <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-[11px] font-medium bg-emerald-50 text-emerald-700 border border-emerald-200/60">
                          <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />
                          <span>Active</span>
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-[11px] font-medium bg-slate-100 text-slate-500">
                          <span className="w-1.5 h-1.5 rounded-full bg-slate-400" />
                          <span>Inactive</span>
                        </span>
                      )}
                    </td>

                    {/* Actions */}
                    <td className="py-3.5 px-6 text-right sticky right-0 bg-white group-hover:bg-slate-50 transition-colors z-10 shadow-[-4px_0_8px_rgba(0,0,0,0.04)]" onClick={(e) => e.stopPropagation()}>
                      <div className="flex items-center justify-end gap-1.5">
                        {/* Edit Button (Calendar plus pencil icon) */}
                        {canEditDriver && (
                          <button
                            type="button"
                            onClick={() => {
                              setSelectedDriverId(driver.id)
                              setSelectedDriverName(driver.name)
                              setDriverEditMode(true)
                            }}
                            title="Edit Driver Details"
                            className="p-1.5 text-slate-500 hover:text-slate-900 hover:bg-slate-100 rounded-md transition-colors cursor-pointer"
                          >
                            <span className="material-symbols-outlined text-[18px]">edit_calendar</span>
                          </button>
                        )}

                        {/* Reset Password Button */}
                        {canEditDriver && (
                          <button
                            type="button"
                            onClick={() => handleResetPassword(driver)}
                            disabled={processingId === driver.id}
                            title="Reset password to driver@autoriders"
                            className="p-1.5 text-slate-500 hover:text-rose-700 hover:bg-rose-50 rounded-md transition-colors cursor-pointer disabled:opacity-50"
                          >
                            <span className="material-symbols-outlined text-[18px]">lock_reset</span>
                          </button>
                        )}

                        {/* Toggle Active/Inactive Button */}
                        {canEditDriver && (
                          <button
                            type="button"
                            onClick={() => handleToggleStatus(driver)}
                            disabled={processingId === driver.id}
                            className={`text-xs font-semibold px-2.5 py-1 rounded-md border transition-colors cursor-pointer disabled:opacity-50 ${
                              driver.is_active
                                ? 'text-rose-600 hover:text-rose-800 hover:bg-rose-50 border-rose-200'
                                : 'text-emerald-600 hover:text-emerald-800 hover:bg-emerald-50 border-emerald-200'
                            }`}
                          >
                            {driver.is_active ? 'Deactivate' : 'Activate'}
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination Footer */}
        <TablePagination
          page={page}
          pageSize={pageSize}
          total={total}
          itemLabel="drivers"
          onPageChange={(p) => setPage(p)}
          onPageSizeChange={(s) => {
            setPageSize(s)
            setPage(1)
          }}
        />
      </div>



      {/* ── Driver Profile / Edit Modal on Row Click / Edit Click ─── */}
      {selectedDriverId && (
        <DriverProfileModal
          driverId={selectedDriverId}
          driverName={selectedDriverName}
          initialEditMode={driverEditMode}
          branches={branches}
          onClose={() => {
            setSelectedDriverId(null)
            setDriverEditMode(false)
          }}
          onSuccess={fetchDrivers}
        />
      )}

      {/* ── Add Driver Modal ─── */}
      {showAddModal && (
        <AddDriverModal
          branches={branches}
          onClose={() => setShowAddModal(false)}
          onSuccess={fetchDrivers}
        />
      )}
    </div>
  )
}
