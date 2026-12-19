import { useState, useEffect } from 'react'
import { apiClient } from '../api/client'
import { useAuth } from '../auth/AuthContext'
import {
  can,
  getEffectiveBranches,
  isScopedRole,
} from '../auth/rbac'
import { TablePagination } from '../components/common/TablePagination'
import { useToast } from '../components/common/Toast'
import { AddAdminModal } from '../components/masters/AddAdminModal'
import { AdminProfileModal } from '../components/masters/AdminProfileModal'
import TransferOwnershipModal from '../components/masters/TransferOwnershipModal'

interface AdminItem {
  id: number
  name: string
  email: string
  mobile?: string | null
  role: string
  branch_id: number | null
  branch_name: string | null
  allowed_branch_ids?: number[] | null
  allowed_branch_names?: string[] | null
  allowed_category_ids?: number[] | null
  permissions?: Record<string, boolean> | null
  is_active: boolean
  last_login_at: string | null
  created_at: string
}

interface BranchItem {
  id: number
  name: string
}

export default function AdminsRegistry() {
  const { user } = useAuth()
  const { showToast } = useToast()
  const [admins, setAdmins] = useState<AdminItem[]>([])
  const [branches, setBranches] = useState<BranchItem[]>([])
  const [loading, setLoading] = useState(true)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)

  // Filters & Pagination
  const [search, setSearch] = useState('')
  const [filterStatus, setFilterStatus] = useState<'all' | 'active' | 'inactive'>('active')
  const [selectedBranchId, setSelectedBranchId] = useState<string>('all')
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(25)

  // Modals & Action states
  const [selectedAdminId, setSelectedAdminId] = useState<number | null>(null)
  const [selectedAdminName, setSelectedAdminName] = useState<string>('')
  const [adminEditMode, setAdminEditMode] = useState(false)
  const [showAddModal, setShowAddModal] = useState(false)
  const [showTransferModal, setShowTransferModal] = useState(false)
  const [isExporting, setIsExporting] = useState(false)
  const [processingId, setProcessingId] = useState<number | null>(null)

  // Effective branches allowed for the current logged-in user
  const effectiveBranches = getEffectiveBranches(user, branches)
  const isBranchScoped = isScopedRole(user?.role || '')
  const isSingleBranchLocked = isBranchScoped && effectiveBranches.length === 1

  // Load branches
  useEffect(() => {
    async function loadBranches() {
      try {
        const res = await apiClient.get<BranchItem[]>('/v1/admin/branches')
        if (Array.isArray(res.data)) {
          setBranches(res.data)
          // Lock to single branch if scoped to one
          const eff = getEffectiveBranches(user, res.data)
          if (isBranchScoped && eff.length === 1) {
            setSelectedBranchId(String(eff[0].id))
          }
        }
      } catch {
        // gracefully handle
      }
    }
    loadBranches()
  }, [user, isBranchScoped])

  // Load admins
  const fetchAdmins = async () => {
    setLoading(true)
    setErrorMessage(null)
    try {
      const params: Record<string, string | number | boolean> = {}
      if (search.trim()) params.search = search.trim()
      if (selectedBranchId !== 'all') params.branch_id = Number(selectedBranchId)
      if (filterStatus === 'active') params.is_active = true
      if (filterStatus === 'inactive') params.is_active = false

      const res = await apiClient.get<AdminItem[]>('/v1/admin/admins', { params })
      setAdmins(res.data || [])
    } catch (err: unknown) {
      const error = err as { response?: { data?: { detail?: string } } }
      const msg = error.response?.data?.detail || 'Failed to fetch administrator records.'
      setErrorMessage(typeof msg === 'string' ? msg : 'Error loading admins.')
      setAdmins([])
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    setPage(1)
    fetchAdmins()
  }, [filterStatus, selectedBranchId])

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    setPage(1)
    fetchAdmins()
  }

  // Export handlers
  const handleExport = async () => {
    setIsExporting(true)
    try {
      const params: Record<string, string | number | boolean> = {}
      if (search.trim()) params.search = search.trim()
      if (selectedBranchId !== 'all') params.branch_id = Number(selectedBranchId)
      if (filterStatus === 'active') params.is_active = true
      if (filterStatus === 'inactive') params.is_active = false

      const response = await apiClient.get('/v1/admin/admins/export', {
        params,
        responseType: 'blob',
      })

      const blob = new Blob([response.data], { type: 'text/csv;charset=utf-8;' })
      const url = window.URL.createObjectURL(blob)
      const link = document.createElement('a')
      const today = new Date().toISOString().slice(0, 10)
      link.href = url
      link.setAttribute('download', `admins_${today}.csv`)
      document.body.appendChild(link)
      link.click()
      link.parentNode?.removeChild(link)
      window.URL.revokeObjectURL(url)

      showToast('Admin directory exported successfully!', 'success')
    } catch {
      showToast('Failed to export admin data. Ensure you have proper permissions.', 'error')
    } finally {
      setIsExporting(false)
    }
  }

  // Toggle active / inactive
  const handleToggleActive = async (admin: AdminItem) => {
    if (admin.role === 'super_admin' && admin.is_active) {
      showToast('Cannot deactivate the active Super Admin. Transfer ownership first.', 'error')
      return
    }

    if (user?.id === admin.id || user?.email === admin.email) {
      showToast('You cannot deactivate your own account.', 'error')
      return
    }

    setProcessingId(admin.id)
    try {
      const endpoint = admin.is_active
        ? `/v1/admin/admins/${admin.id}/deactivate`
        : `/v1/admin/admins/${admin.id}/activate`
      await apiClient.post(endpoint)
      showToast(
        `Admin "${admin.name}" ${admin.is_active ? 'deactivated' : 'activated'} successfully!`,
        'success'
      )
      await fetchAdmins()
    } catch (err: unknown) {
      const error = err as { response?: { data?: { detail?: string } } }
      showToast(error.response?.data?.detail || 'Failed to update admin status.', 'error')
    } finally {
      setProcessingId(null)
    }
  }

  const paginatedAdmins = admins.slice((page - 1) * pageSize, page * pageSize)

  const getRoleBadge = (role: string) => {
    switch (role) {
      case 'super_admin':
        return (
          <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-semibold bg-purple-100 text-purple-800">
            Super Admin
          </span>
        )
      case 'admin':
        return (
          <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-semibold bg-blue-100 text-blue-800">
            Admin
          </span>
        )
      case 'operator':
        return (
          <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-semibold bg-cyan-100 text-cyan-800">
            Operator
          </span>
        )
      case 'branch_admin':
        return (
          <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-semibold bg-amber-100 text-amber-800">
            Branch Admin
          </span>
        )
      case 'branch_operator':
        return (
          <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-semibold bg-teal-100 text-teal-800">
            Branch Operator
          </span>
        )
      default:
        return (
          <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-semibold bg-slate-100 text-slate-700 capitalize">
            {role.replace('_', ' ')}
          </span>
        )
    }
  }

  return (
    <div className="flex-1 flex flex-col min-h-[calc(100vh-4rem)] bg-slate-50">
      {/* ── Top Controls / Filters Bar (Full Width, matching Operations page) ─── */}
      <div className="bg-white border-b border-slate-200 px-4 sm:px-6 pt-3 pb-4 flex flex-col gap-3 relative z-20">
        {/* Top Header Row: Title & Action Buttons */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-slate-100 pb-2">
          <div className="flex items-center gap-2.5">
            <span className="text-xs font-semibold text-slate-800">Admin Users</span>
            <span className="text-[11px] bg-slate-100 text-slate-600 px-2 py-0.5 rounded-full font-medium">
              {admins.length} total admins
            </span>
          </div>

          <div className="flex items-center gap-2.5 self-end sm:self-auto">
            {/* Export Button */}
            {can(user, 'export', 'admins') && (
              <button
                type="button"
                onClick={handleExport}
                disabled={isExporting || loading}
                title="Export admins list to CSV"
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
              onClick={fetchAdmins}
              disabled={loading}
              title="Refresh admins list"
              className="p-2 text-slate-600 hover:text-slate-900 bg-white hover:bg-slate-50 border border-slate-200 rounded-lg shadow-2xs transition-colors flex items-center justify-center cursor-pointer"
            >
              <span className={`material-symbols-outlined text-[18px] ${loading ? 'animate-spin' : ''}`}>
                refresh
              </span>
            </button>

            {/* Transfer Ownership Button for Super Admin */}
            {user?.role === 'super_admin' && (
              <button
                type="button"
                onClick={() => setShowTransferModal(true)}
                title="Transfer Super Admin ownership & email ID"
                className="px-3.5 py-2 text-xs font-semibold text-purple-700 bg-purple-50 hover:bg-purple-100 border border-purple-200 rounded-lg shadow-2xs transition-colors flex items-center gap-1.5 cursor-pointer"
              >
                <span className="material-symbols-outlined text-[16px]">vpn_key</span>
                <span>Transfer Ownership</span>
              </button>
            )}

            {/* Add Admin Button in Red Autoriders Style */}
            {can(user, 'create', 'admins') && (
              <button
                type="button"
                onClick={() => setShowAddModal(true)}
                className="px-5 py-2 text-xs font-semibold text-white bg-[#bb0017] hover:bg-[#a00014] rounded-lg shadow-xs transition-all flex items-center gap-1.5 cursor-pointer"
              >
                <span className="material-symbols-outlined text-[16px]">add</span>
                <span>Add Admin</span>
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
              placeholder="Search admin name, email, mobile..."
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
              <option value="active">Active Admins ({admins.filter((a) => a.is_active).length})</option>
              <option value="inactive">Inactive Admins ({admins.filter((a) => !a.is_active).length})</option>
              <option value="all">All Admins ({admins.length})</option>
            </select>
            <span className="material-symbols-outlined absolute right-3 top-1/2 -translate-y-1/2 text-[18px] text-slate-400 pointer-events-none">
              expand_more
            </span>
          </div>

          {/* Branch / Depot Filter */}
          <div className="lg:col-span-4 relative">
            <select
              disabled={isSingleBranchLocked}
              value={selectedBranchId}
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
              {!isSingleBranchLocked && (
                <option value="all">
                  All Depots {effectiveBranches.length > 0 ? `(${effectiveBranches.length})` : ''}
                </option>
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

      {/* ── Table Container (Full Width Edge to Edge) ─── */}
      <div className="flex-1 flex flex-col bg-white min-h-[460px]">
        {/* Error Notice */}
        {errorMessage && (
          <div className="mx-6 mt-4 p-3.5 bg-rose-50 border border-rose-200 rounded-xl text-xs text-rose-700 flex items-center justify-between shadow-xs">
            <span className="flex items-center gap-2">
              <span className="material-symbols-outlined text-[18px] text-rose-500">error</span>
              {errorMessage}
            </span>
            <button
              type="button"
              onClick={fetchAdmins}
              className="text-xs font-semibold underline text-rose-800 cursor-pointer"
            >
              Retry
            </button>
          </div>
        )}

        {/* Table */}
        <div className="flex-1 overflow-auto">
          <table className="w-full text-left border-collapse min-w-[950px]">
            <thead>
              <tr className="bg-white border-b border-slate-200 text-[11px] font-semibold text-slate-400 uppercase tracking-wider sticky top-0 z-10">
                <th title="Administrator full name" className="py-3 px-6">ADMIN</th>
                <th title="Corporate email address used for portal login" className="py-3 px-6">OFFICIAL EMAIL</th>
                <th title="Contact mobile number" className="py-3 px-6">MOBILE</th>
                <th title="Assigned branch / depot scope" className="py-3 px-6">BRANCH / DEPOT</th>
                <th title="RBAC role (Super Admin, Branch Admin, Operator, Payroll Manager, Viewer)" className="py-3 px-6">ROLE</th>
                <th title="Active or Inactive account status" className="py-3 px-6">STATUS</th>
                <th title="View, edit permissions/scope, or activate/deactivate admin" className="py-3 px-6 text-right sticky right-0 bg-white z-20 shadow-[-4px_0_8px_rgba(0,0,0,0.04)]">ACTIONS</th>
              </tr>
            </thead>
            <tbody className="text-xs divide-y divide-slate-100">
              {loading ? (
                Array.from({ length: 4 }).map((_, i) => (
                  <tr key={i} className="animate-pulse">
                    <td className="py-3.5 px-6"><div className="h-3.5 w-32 bg-slate-200 rounded" /></td>
                    <td className="py-3.5 px-6"><div className="h-3 w-28 bg-slate-200 rounded" /></td>
                    <td className="py-3.5 px-6"><div className="h-3 w-20 bg-slate-200 rounded" /></td>
                    <td className="py-3.5 px-6"><div className="h-3 w-24 bg-slate-200 rounded" /></td>
                    <td className="py-3.5 px-6"><div className="h-3 w-20 bg-slate-200 rounded" /></td>
                    <td className="py-3.5 px-6"><div className="h-4 w-14 bg-slate-200 rounded-full" /></td>
                    <td className="py-3.5 px-6 text-right sticky right-0 bg-white"><div className="h-6 w-20 bg-slate-200 rounded ml-auto" /></td>
                  </tr>
                ))
              ) : paginatedAdmins.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-12 text-center text-slate-400">
                    <div className="flex flex-col items-center justify-center gap-2">
                      <span className="material-symbols-outlined text-[36px]">shield_person</span>
                      <p className="text-sm font-semibold text-slate-600">No administrators found</p>
                      <p className="text-xs text-slate-400">No admin records matching your active filters.</p>
                    </div>
                  </td>
                </tr>
              ) : (
                paginatedAdmins.map((adm) => (
                  <tr
                    key={adm.id}
                    onClick={() => {
                      setSelectedAdminId(adm.id)
                      setSelectedAdminName(adm.name)
                      setAdminEditMode(false)
                    }}
                    className="group hover:bg-slate-50/80 transition-colors cursor-pointer"
                  >
                    {/* Name */}
                    <td className="py-3.5 px-6">
                      <div className="flex flex-col">
                        <div className="flex items-center gap-1.5">
                          <span className="font-semibold text-slate-900 hover:text-indigo-600 transition-colors">
                            {adm.name}
                          </span>
                          {(adm.id === user?.id || adm.email === user?.email) && (
                            <span className="px-1.5 py-0.5 rounded text-[10px] font-bold bg-slate-100 text-slate-600 border border-slate-200">
                              You
                            </span>
                          )}
                        </div>
                        <span className="text-[10px] text-slate-400">ID #{adm.id}</span>
                      </div>
                    </td>

                    {/* Email */}
                    <td className="py-3.5 px-6 font-mono text-slate-700">
                      {adm.email}
                    </td>

                    {/* Mobile */}
                    <td className="py-3.5 px-6 font-mono text-slate-600">
                      {adm.mobile || '—'}
                    </td>

                    {/* Branch */}
                    <td className="py-3.5 px-6 text-slate-700">
                      {adm.role === 'super_admin' || (!adm.allowed_branch_ids || adm.allowed_branch_ids.length === 0) ? (
                        <span className="text-slate-500 font-medium">All Branches (HQ)</span>
                      ) : adm.allowed_branch_ids.length > 1 ? (
                        <div className="flex flex-col gap-0.5">
                          <span className="font-semibold text-slate-800">
                            {adm.allowed_branch_names ? adm.allowed_branch_names.join(', ') : adm.branch_name}
                          </span>
                          <span className="inline-flex items-center gap-1 text-[10px] text-teal-700 font-medium bg-teal-50 px-1.5 py-0.2 rounded border border-teal-200/60 w-fit">
                            {adm.allowed_branch_ids.length} branches
                          </span>
                        </div>
                      ) : (
                        <span className="font-medium text-slate-800">
                          {(adm.allowed_branch_names && adm.allowed_branch_names[0]) || adm.branch_name || '—'}
                        </span>
                      )}
                    </td>

                    {/* Role */}
                    <td className="py-3.5 px-6">
                      {getRoleBadge(adm.role)}
                    </td>

                    {/* Status */}
                    <td className="py-3.5 px-6">
                      <span
                        className={`inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                          adm.is_active
                            ? 'bg-emerald-50 text-emerald-700 border border-emerald-200/60'
                            : 'bg-slate-100 text-slate-600 border border-slate-200'
                        }`}
                      >
                        <span
                          className={`w-1.5 h-1.5 rounded-full mr-1.5 ${
                            adm.is_active ? 'bg-emerald-500' : 'bg-slate-400'
                          }`}
                        />
                        {adm.is_active ? 'Active' : 'Inactive'}
                      </span>
                    </td>

                    {/* Actions */}
                    <td className="py-3.5 px-6 text-right sticky right-0 bg-white group-hover:bg-slate-50 transition-colors z-10 shadow-[-4px_0_8px_rgba(0,0,0,0.04)]" onClick={(e) => e.stopPropagation()}>
                      <div className="flex items-center justify-end gap-1">
                        {/* Transfer Ownership button for Super Admin row */}
                        {user?.role === 'super_admin' && adm.role === 'super_admin' && (
                          <button
                            type="button"
                            onClick={() => setShowTransferModal(true)}
                            title="Transfer Super Admin ownership & change email ID"
                            className="p-1.5 text-purple-600 hover:text-purple-900 hover:bg-purple-50 rounded-md transition-colors cursor-pointer"
                          >
                            <span className="material-symbols-outlined text-[18px]">vpn_key</span>
                          </button>
                        )}

                        {/* Edit Button */}
                        {can(user, 'edit', 'admins') && adm.id !== user?.id && adm.email !== user?.email && (
                          <button
                            type="button"
                            onClick={() => {
                              setSelectedAdminId(adm.id)
                              setSelectedAdminName(adm.name)
                              setAdminEditMode(true)
                            }}
                            title="Edit administrator"
                            className="p-1.5 text-slate-500 hover:text-slate-900 hover:bg-slate-100 rounded-md transition-colors cursor-pointer"
                          >
                            <span className="material-symbols-outlined text-[18px]">edit_calendar</span>
                          </button>
                        )}

                        {/* Deactivate/Activate Button */}
                        {can(user, 'deactivate', 'admins') && (
                          <button
                            type="button"
                            onClick={() => handleToggleActive(adm)}
                            disabled={
                              processingId === adm.id ||
                              user?.email === adm.email ||
                              user?.id === adm.id ||
                              (adm.role === 'super_admin' && adm.is_active)
                            }
                            title={adm.id === user?.id || adm.email === user?.email ? "Cannot deactivate your own account" : undefined}
                            className={`text-xs font-semibold px-2.5 py-1 rounded-md border transition-colors cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed ${
                              adm.is_active
                                ? 'text-rose-600 hover:text-rose-800 hover:bg-rose-50 border-rose-200'
                                : 'text-emerald-600 hover:text-emerald-800 hover:bg-emerald-50 border-emerald-200'
                            }`}
                          >
                            {adm.is_active ? 'Deactivate' : 'Activate'}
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
          total={admins.length}
          itemLabel="admins"
          onPageChange={(p) => setPage(p)}
          onPageSizeChange={(s) => {
            setPageSize(s)
            setPage(1)
          }}
        />
      </div>

      {/* Profile Detail / Edit Modal */}
      {selectedAdminId && (
        <AdminProfileModal
          adminId={selectedAdminId}
          adminName={selectedAdminName}
          initialEditMode={adminEditMode}
          branches={branches}
          onClose={() => {
            setSelectedAdminId(null)
            setAdminEditMode(false)
          }}
          onSuccess={fetchAdmins}
        />
      )}

      {/* Add Admin Modal */}
      {showAddModal && (
        <AddAdminModal
          branches={branches}
          onClose={() => setShowAddModal(false)}
          onSuccess={fetchAdmins}
        />
      )}

      {/* Transfer Super Admin Ownership Modal */}
      {showTransferModal && (
        <TransferOwnershipModal
          onClose={() => setShowTransferModal(false)}
          onSuccess={fetchAdmins}
        />
      )}
    </div>
  )
}
