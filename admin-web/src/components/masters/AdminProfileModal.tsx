import { useState, useEffect } from 'react'
import { apiClient } from '../../api/client'
import { useAuth } from '../../auth/AuthContext'
import type { AdminPermissions, AdminRole } from '../../auth/rbac'
import {
  DEFAULT_OPERATOR_PERMISSIONS,
  can,
  canGrantPermission,
  getAllowedBranchIds,
  getEffectiveBranches,
} from '../../auth/rbac'
import { formatIstDate, formatIstFull } from '../../utils/dateUtils'
import { useToast } from '../common/Toast'
import { ChangePasswordModal } from '../common/ChangePasswordModal'

interface BranchItem {
  id: number
  name: string
}

interface CategoryItem {
  id: number
  name: string
}

interface AuditLogItem {
  id: number
  action: string
  target_type: string | null
  target_id: number | null
  details: Record<string, unknown> | null
  created_at: string
}

interface AdminDetailData {
  id: number
  name: string
  email: string
  mobile?: string | null
  role: string
  branch_id: number | null
  branch_name: string | null
  allowed_branch_ids: number[] | null
  allowed_branch_names?: string[] | null
  allowed_category_ids: number[] | null
  permissions: AdminPermissions | null
  is_active: boolean
  last_login_at: string | null
  created_at: string
  recent_logs: AuditLogItem[]
}

interface AdminProfileModalProps {
  adminId: number
  adminName?: string
  initialEditMode?: boolean
  branches?: BranchItem[]
  onClose: () => void
  onSuccess?: () => void
}

export function AdminProfileModal({
  adminId,
  adminName,
  initialEditMode = false,
  branches = [],
  onClose,
  onSuccess,
}: AdminProfileModalProps) {
  const { user, refreshUser } = useAuth()
  const { showToast } = useToast()

  const [detail, setDetail] = useState<AdminDetailData | null>(null)
  const [categories, setCategories] = useState<CategoryItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  // Edit Mode state
  const [isEditing, setIsEditing] = useState(initialEditMode)
  const [isSaving, setIsSaving] = useState(false)
  const [saveError, setSaveError] = useState<string | null>(null)

  // Edit fields
  const [editName, setEditName] = useState('')
  const [editMobile, setEditMobile] = useState('')
  const [editRole, setEditRole] = useState<AdminRole>('admin')
  const [editAllowedBranchIds, setEditAllowedBranchIds] = useState<number[]>([])
  const [editAllowedCategoryIds, setEditAllowedCategoryIds] = useState<number[]>([])
  const [editPermissions, setEditPermissions] = useState<AdminPermissions>({})

  // Ownership transfer confirmation modal
  const [showOwnershipConfirm, setShowOwnershipConfirm] = useState(false)

  // Password reset state
  const [isResetting, setIsResetting] = useState(false)
  const [tempPassword, setTempPassword] = useState<string | null>(null)
  const [copied, setCopied] = useState(false)
  const [showChangePassword, setShowChangePassword] = useState(false)

  // Check if viewing own profile
  const isSelf = Boolean(user?.id === adminId || (detail?.email && user?.email === detail?.email))

  // Effective branches allowed for creator
  const effectiveBranches = getEffectiveBranches(user, branches)
  const creatorAllowedBranches = getAllowedBranchIds(user)
  const isCreatorBranchScoped = creatorAllowedBranches !== null

  // Fetch categories
  useEffect(() => {
    async function loadCategories() {
      try {
        const res = await apiClient.get<CategoryItem[]>('/v1/categories')
        if (Array.isArray(res.data)) setCategories(res.data)
      } catch {
        // gracefully ignore
      }
    }
    loadCategories()
  }, [])

  useEffect(() => {
    let isMounted = true
    async function fetchDetail() {
      try {
        setLoading(true)
        setError(null)
        const res = await apiClient.get<AdminDetailData>(`/v1/admin/admins/${adminId}`)
        if (isMounted) {
          setDetail(res.data)
          setEditName(res.data.name || '')
          setEditMobile(res.data.mobile || '')
          setEditRole((res.data.role as AdminRole) || 'admin')
          setEditAllowedBranchIds(res.data.allowed_branch_ids || (res.data.branch_id ? [res.data.branch_id] : []))
          setEditAllowedCategoryIds(res.data.allowed_category_ids || [])
          setEditPermissions(res.data.permissions || {})
        }
      } catch (err: unknown) {
        if (isMounted) {
          const e = err as { response?: { data?: { detail?: string } } }
          setError(e.response?.data?.detail || 'Unable to load admin profile.')
        }
      } finally {
        if (isMounted) setLoading(false)
      }
    }
    fetchDetail()

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !showOwnershipConfirm) onClose()
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => {
      isMounted = false
      window.removeEventListener('keydown', handleKeyDown)
    }
  }, [adminId, onClose, showOwnershipConfirm])

  useEffect(() => {
    if (isSelf && isEditing) {
      setIsEditing(false)
    }
  }, [isSelf, isEditing])

  // Adjust permissions on editRole change
  useEffect(() => {
    if (editRole === 'operator' || editRole === 'branch_operator') {
      setEditPermissions((prev) => ({
        ...DEFAULT_OPERATOR_PERMISSIONS,
        ...prev,
      }))
    } else if (editRole === 'super_admin') {
      setEditPermissions({
        can_manage_admins: true,
        can_edit_drivers: true,
        can_view_drivers: true,
        can_edit_shifts: true,
        can_view_shifts: true,
        can_edit_attendance: true,
        can_view_attendance: true,
        can_edit_categories: true,
        can_view_categories: true,
        can_export: true,
      })
    }
  }, [editRole])

  const toggleBranch = (branchId: number) => {
    if (editAllowedBranchIds.includes(branchId)) {
      setEditAllowedBranchIds(editAllowedBranchIds.filter((id) => id !== branchId))
    } else {
      setEditAllowedBranchIds([...editAllowedBranchIds, branchId])
    }
  }

  const toggleCategory = (catId: number) => {
    if (editAllowedCategoryIds.includes(catId)) {
      setEditAllowedCategoryIds(editAllowedCategoryIds.filter((id) => id !== catId))
    } else {
      setEditAllowedCategoryIds([...editAllowedCategoryIds, catId])
    }
  }

  const togglePermission = (key: keyof AdminPermissions) => {
    if (isSelf || editRole === 'super_admin') return
    if (!canGrantPermission(user, key)) return

    setEditPermissions((prev) => {
      const nextVal = !prev[key]
      const updated = { ...prev, [key]: nextVal }

      // Ticking an Edit permission should automatically tick the matching View permission.
      // Unticking View should also untick Edit.
      if (key === 'can_edit_drivers' && nextVal) {
        updated.can_view_drivers = true
      } else if (key === 'can_view_drivers' && !nextVal) {
        updated.can_edit_drivers = false
      } else if (key === 'can_edit_shifts' && nextVal) {
        updated.can_view_shifts = true
      } else if (key === 'can_view_shifts' && !nextVal) {
        updated.can_edit_shifts = false
      } else if (key === 'can_edit_attendance' && nextVal) {
        updated.can_view_attendance = true
      } else if (key === 'can_view_attendance' && !nextVal) {
        updated.can_edit_attendance = false
      } else if (key === 'can_edit_categories' && nextVal) {
        updated.can_view_categories = true
      } else if (key === 'can_view_categories' && !nextVal) {
        updated.can_edit_categories = false
      }

      return updated
    })
  }

  const handleSaveEdit = async (e: React.FormEvent) => {
    e.preventDefault()
    setSaveError(null)

    const cleanName = editName.trim()
    const cleanMobile = editMobile.trim()

    if (!cleanName) {
      setSaveError('Admin name cannot be blank.')
      return
    }

    if (cleanMobile && !/^\d{10}$/.test(cleanMobile.replace(/[-\s]/g, ''))) {
      setSaveError('Mobile number must be a valid 10-digit number.')
      return
    }

    if ((editRole === 'branch_admin' || editRole === 'branch_operator' || isCreatorBranchScoped) && editAllowedBranchIds.length === 0) {
      setSaveError(
        isCreatorBranchScoped
          ? 'As a branch-scoped administrator, you must assign at least one branch within your authorized scope.'
          : 'Branch assignment is required for branch-scoped administrators.'
      )
      return
    }

    // Ownership transfer check
    if (editRole === 'super_admin' && detail?.role !== 'super_admin') {
      setShowOwnershipConfirm(true)
      return
    }

    executeSave()
  }

  const executeSave = async () => {
    setIsSaving(true)
    setSaveError(null)

    try {
      const payload: Record<string, unknown> = {
        name: editName.trim(),
        mobile: editMobile.trim() || null,
      }

      // Only include role & permissions if NOT self
      if (!isSelf) {
        payload.role = editRole
        payload.allowed_branch_ids =
          editRole === 'branch_admin' || editRole === 'branch_operator' || isCreatorBranchScoped
            ? editAllowedBranchIds
            : editAllowedBranchIds.length > 0
            ? editAllowedBranchIds
            : null
        payload.branch_id = editAllowedBranchIds.length > 0 ? editAllowedBranchIds[0] : null
        payload.allowed_category_ids = editAllowedCategoryIds.length > 0 ? editAllowedCategoryIds : null
        payload.permissions = editRole === 'super_admin' ? null : editPermissions
      }

      await apiClient.patch(`/v1/admin/admins/${adminId}`, payload)

      if (editRole === 'super_admin' && detail?.role !== 'super_admin') {
        showToast(`Ownership transferred to "${editName.trim()}"! Your role is now Admin.`, 'success')
        await refreshUser()
      } else {
        showToast('Administrator updated successfully!', 'success')
      }

      const refreshed = await apiClient.get<AdminDetailData>(`/v1/admin/admins/${adminId}`)
      setDetail(refreshed.data)
      setIsEditing(false)
      setShowOwnershipConfirm(false)
      onSuccess?.()
    } catch (err: unknown) {
      const error = err as { response?: { data?: { detail?: string } } }
      setSaveError(error.response?.data?.detail || 'Failed to update administrator.')
      setShowOwnershipConfirm(false)
    } finally {
      setIsSaving(false)
    }
  }

  const handleResetPassword = async () => {
    if (!window.confirm(`Reset password for administrator "${detail?.name || adminName}"? The password will be reset to the default "admin@autoriders".`)) return
    setIsResetting(true)
    setSaveError(null)
    try {
      const res = await apiClient.post<{ temp_password: string }>(
        `/v1/admin/admins/${adminId}/reset-password`
      )
      setTempPassword(res.data.temp_password)
      setCopied(false)
    } catch (err: unknown) {
      const error = err as { response?: { data?: { detail?: string } } }
      setSaveError(error.response?.data?.detail || 'Failed to reset password.')
    } finally {
      setIsResetting(false)
    }
  }

  // Available selectable roles
  const getSelectableRoles = (): { value: AdminRole; label: string }[] => {
    if (user?.role === 'super_admin') {
      return [
        { value: 'super_admin', label: 'Super Admin (Transfer Ownership)' },
        { value: 'admin', label: 'Admin (Nationwide)' },
        { value: 'operator', label: 'Operator (Nationwide Read-Only)' },
        { value: 'branch_admin', label: 'Branch Admin (Scoped)' },
        { value: 'branch_operator', label: 'Branch Operator (Scoped Read-Only)' },
      ]
    }
    if (user?.role === 'admin') {
      return [
        { value: 'admin', label: 'Admin (Nationwide)' },
        { value: 'operator', label: 'Operator (Nationwide Read-Only)' },
        { value: 'branch_admin', label: 'Branch Admin (Scoped)' },
        { value: 'branch_operator', label: 'Branch Operator (Scoped Read-Only)' },
      ]
    }
    return [{ value: 'branch_operator', label: 'Branch Operator (Scoped Read-Only)' }]
  }

  const isPermDisabled = (permKey: keyof AdminPermissions): boolean => {
    if (isSelf || editRole === 'super_admin') return true
    return !canGrantPermission(user, permKey)
  }

  return (
    <>
      <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 backdrop-blur-xs p-2.5 sm:p-4 animate-in fade-in duration-150">
        <div className="bg-white w-full max-w-[880px] rounded-2xl border border-slate-200 shadow-2xl overflow-hidden flex flex-col max-h-[92vh]">
          {/* Header */}
          <div className="px-4 sm:px-6 py-3.5 sm:py-4 border-b border-slate-100 flex items-center justify-between bg-slate-50/70 shrink-0">
            <div>
              <h3 className="text-base font-bold text-slate-900 leading-tight">
                {detail?.name || adminName || 'Admin Profile'}
              </h3>
              <p className="text-xs text-slate-500 font-mono mt-0.5">
                {detail?.email || `Admin #${adminId}`}
              </p>
            </div>
            <button
              onClick={onClose}
              title="Close (Esc)"
              className="p-1 text-slate-400 hover:text-slate-600 rounded-md hover:bg-slate-100 cursor-pointer"
            >
              <span className="material-symbols-outlined text-[18px]">close</span>
            </button>
          </div>

          {/* Content Body */}
          <div className="p-4 sm:p-6 overflow-y-auto flex flex-col gap-4 text-xs">
            {loading && (
              <div className="py-12 flex flex-col items-center justify-center gap-2 text-slate-400">
                <span className="material-symbols-outlined text-[28px] animate-spin">progress_activity</span>
                <span>Loading administrator details...</span>
              </div>
            )}

            {error && (
              <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-rose-700 flex items-center gap-2">
                <span className="material-symbols-outlined text-[18px] text-rose-500">error</span>
                <span>{error}</span>
              </div>
            )}

            {saveError && (
              <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-rose-700 flex items-center gap-2">
                <span className="material-symbols-outlined text-[18px] text-rose-500">error</span>
                <span>{saveError}</span>
              </div>
            )}

            {/* Temporary Password Notification */}
            {tempPassword && (
              <div className="p-3.5 bg-emerald-50 border border-emerald-200 rounded-xl flex items-center justify-between animate-in fade-in duration-100">
                <div>
                  <span className="text-[10px] font-bold text-emerald-800 uppercase tracking-wider block">
                    New Temporary Password
                  </span>
                  <span className="font-mono text-base font-bold text-slate-900 tracking-wider">
                    {tempPassword}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    navigator.clipboard.writeText(tempPassword)
                    setCopied(true)
                    setTimeout(() => setCopied(false), 2000)
                  }}
                  className="px-2.5 py-1 bg-white hover:bg-emerald-100/50 border border-emerald-300 rounded text-xs font-semibold text-emerald-800 flex items-center gap-1 cursor-pointer shadow-2xs"
                >
                  <span className="material-symbols-outlined text-[14px]">
                    {copied ? 'done' : 'content_copy'}
                  </span>
                  <span>{copied ? 'Copied!' : 'Copy'}</span>
                </button>
              </div>
            )}

            {!loading && detail && (
              <>
                {isEditing ? (
                  /* Edit Form */
                  <form id="admin-edit-form" onSubmit={handleSaveEdit} className="flex flex-col gap-4">
                    {/* Guard alert if editing self */}
                    {isSelf && (
                      <div className="p-3 bg-amber-50 border border-amber-200 rounded-xl text-xs text-amber-900 flex items-center gap-2">
                        <span className="material-symbols-outlined text-[18px] text-amber-600">lock</span>
                        <span>
                          You are viewing your own profile. You cannot modify your own role or permissions.
                        </span>
                      </div>
                    )}

                    {/* Name & Mobile */}
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      <div className="flex flex-col gap-1">
                        <label className="text-[11px] font-semibold text-slate-700 uppercase tracking-wider">
                          Admin Full Name <span className="text-rose-500">*</span>
                        </label>
                        <input
                          type="text"
                          required
                          value={editName}
                          onChange={(e) => setEditName(e.target.value)}
                          className="px-3 py-1.5 text-xs bg-slate-50 border border-slate-200 rounded-lg focus:outline-none focus:ring-1 focus:ring-slate-900 focus:bg-white"
                        />
                      </div>

                      <div className="flex flex-col gap-1">
                        <label className="text-[11px] font-semibold text-slate-700 uppercase tracking-wider">
                          Mobile Number
                        </label>
                        <input
                          type="tel"
                          value={editMobile}
                          maxLength={10}
                          onChange={(e) => setEditMobile(e.target.value)}
                          placeholder="e.g. 9876543210"
                          className="px-3 py-1.5 text-xs font-mono bg-slate-50 border border-slate-200 rounded-lg focus:outline-none focus:ring-1 focus:ring-slate-900 focus:bg-white"
                        />
                      </div>
                    </div>

                    {/* Role Selection */}
                    <div className="flex flex-col gap-1">
                      <label className="text-[11px] font-semibold text-slate-700 uppercase tracking-wider">
                        Access Role {isSelf && <span className="text-slate-400 font-normal">(Locked)</span>}
                      </label>
                      <select
                        disabled={isSelf}
                        value={editRole}
                        onChange={(e) => setEditRole(e.target.value as AdminRole)}
                        className="px-3 py-1.5 text-xs bg-slate-50 border border-slate-200 rounded-lg focus:outline-none focus:ring-1 focus:ring-slate-900 focus:bg-white disabled:opacity-60 cursor-pointer"
                      >
                        {getSelectableRoles().map((r) => (
                          <option key={r.value} value={r.value}>
                            {r.label}
                          </option>
                        ))}
                      </select>
                    </div>

                    {/* Ownership Transfer Warning in Edit Mode */}
                    {editRole === 'super_admin' && detail.role !== 'super_admin' && (
                      <div className="p-3 bg-amber-50 border border-amber-200 rounded-xl text-xs text-amber-900 flex items-start gap-2.5">
                        <span className="material-symbols-outlined text-[18px] text-amber-600 shrink-0 mt-0.5">
                          warning
                        </span>
                        <div>
                          <span className="font-bold block">Ownership Transfer Notice</span>
                          <span>
                            Promoting this user to Super Admin will transfer ownership and automatically
                            demote your account to Admin.
                          </span>
                        </div>
                      </div>
                    )}

                    {/* Branch Assignment */}
                    <div className="flex flex-col gap-2 pt-1">
                      <div className="flex items-center justify-between">
                        <label className="text-[11px] font-bold text-slate-800 uppercase tracking-wider">
                          BRANCHES
                        </label>
                        {!isSelf && editAllowedBranchIds.length > 0 && (
                          <div className="flex items-center gap-1.5 text-xs text-teal-800">
                            <button
                              type="button"
                              onClick={() => setEditAllowedBranchIds([])}
                              className="font-medium hover:underline cursor-pointer"
                            >
                              Clear
                            </button>
                            <span>·</span>
                            <span className="font-medium">
                              {editAllowedBranchIds.length} of {effectiveBranches.length}
                            </span>
                          </div>
                        )}
                      </div>

                      <div className="grid grid-cols-3 gap-x-4 gap-y-2.5 pt-1">
                        {effectiveBranches.map((b) => {
                          const isSelected = editAllowedBranchIds.includes(b.id)
                          const displayName = b.name.length <= 3
                            ? b.name.toUpperCase()
                            : b.name
                                .toLowerCase()
                                .split(' ')
                                .map((w) => ['scb', 'bkc', 'goa', 'hq'].includes(w) ? w.toUpperCase() : w.charAt(0).toUpperCase() + w.slice(1))
                                .join(' ')

                          return (
                            <label
                              key={b.id}
                              onClick={() => !isSelf && toggleBranch(b.id)}
                              className={`flex items-center gap-2.5 py-0.5 group ${
                                isSelf ? 'cursor-not-allowed opacity-60' : 'cursor-pointer'
                              }`}
                            >
                              <span
                                className={`w-4 h-4 rounded-[4px] flex items-center justify-center transition-colors shrink-0 ${
                                  isSelected
                                    ? 'bg-[#185c54] text-white'
                                    : 'bg-slate-200/90 group-hover:bg-slate-300'
                                }`}
                              >
                                {isSelected && (
                                  <span className="material-symbols-outlined text-[13px] font-bold leading-none">
                                    check
                                  </span>
                                )}
                              </span>
                              <span className={`text-xs ${isSelected ? 'text-slate-900 font-medium' : 'text-slate-700'}`}>
                                {displayName}
                              </span>
                            </label>
                          )
                        })}
                      </div>
                    </div>

                    {/* Category Scope */}
                    {categories.length > 0 && (
                      <div className="flex flex-col gap-2 pt-2">
                        <div className="flex items-center justify-between">
                          <label className="text-[11px] font-bold text-slate-800 uppercase tracking-wider">
                            CATEGORIES <span className="text-slate-400 font-normal lowercase">(optional)</span>
                          </label>
                          {!isSelf && editAllowedCategoryIds.length > 0 && (
                            <div className="flex items-center gap-1.5 text-xs text-teal-800">
                              <button
                                type="button"
                                onClick={() => setEditAllowedCategoryIds([])}
                                className="font-medium hover:underline cursor-pointer"
                              >
                                Clear
                              </button>
                              <span>·</span>
                              <span className="font-medium">
                                {editAllowedCategoryIds.length} of {categories.length}
                              </span>
                            </div>
                          )}
                        </div>

                        <div className="grid grid-cols-2 gap-x-8 gap-y-2.5 pt-1 max-h-48 overflow-y-auto pr-2">
                          {categories.map((c) => {
                            const isSelected = editAllowedCategoryIds.includes(c.id)
                            return (
                              <label
                                key={c.id}
                                onClick={() => !isSelf && toggleCategory(c.id)}
                                className={`flex items-start gap-2.5 py-1 group min-w-0 ${
                                  isSelf ? 'cursor-not-allowed opacity-60' : 'cursor-pointer'
                                }`}
                              >
                                <span
                                  className={`w-4 h-4 rounded-[4px] flex items-center justify-center transition-colors shrink-0 mt-0.5 ${
                                    isSelected
                                      ? 'bg-[#185c54] text-white'
                                      : 'bg-slate-200/90 group-hover:bg-slate-300'
                                  }`}
                                >
                                  {isSelected && (
                                    <span className="material-symbols-outlined text-[13px] font-bold leading-none">
                                      check
                                    </span>
                                  )}
                                </span>
                                <span
                                  className={`text-xs leading-snug break-words ${
                                    isSelected ? 'text-slate-900 font-medium' : 'text-slate-700'
                                  }`}
                                >
                                  {c.name}
                                </span>
                              </label>
                            )
                          })}
                        </div>
                      </div>
                    )}

                    {/* Permissions Toggles */}
                    <div className="flex flex-col gap-2">
                      <label className="text-[11px] font-semibold text-slate-700 uppercase tracking-wider">
                        Configured Permissions {isSelf && <span className="text-slate-400 font-normal">(Locked)</span>}
                      </label>
                      <div className="flex flex-col divide-y divide-slate-100 border border-slate-200 rounded-xl overflow-hidden bg-white">
                        {/* 1. Administrator Management */}
                        <div className="p-2.5 flex items-center justify-between">
                          <span className="font-semibold text-slate-800">Administrator Management</span>
                          <input
                            type="checkbox"
                            checked={editRole === 'super_admin' ? true : !!editPermissions.can_manage_admins}
                            disabled={isPermDisabled('can_manage_admins')}
                            onChange={() => togglePermission('can_manage_admins')}
                            className="w-4 h-4 text-slate-900 rounded border-slate-300 focus:ring-0 cursor-pointer disabled:opacity-50"
                          />
                        </div>

                        {/* 2. Driver Registry Edit */}
                        <div className="p-2.5 flex items-center justify-between">
                          <span className="font-semibold text-slate-800">Driver Registry Edit</span>
                          <input
                            type="checkbox"
                            checked={editRole === 'super_admin' ? true : !!editPermissions.can_edit_drivers}
                            disabled={isPermDisabled('can_edit_drivers')}
                            onChange={() => togglePermission('can_edit_drivers')}
                            className="w-4 h-4 text-slate-900 rounded border-slate-300 focus:ring-0 cursor-pointer disabled:opacity-50"
                          />
                        </div>

                        {/* 3. Driver Registry View */}
                        <div className="p-2.5 flex items-center justify-between">
                          <span className="font-semibold text-slate-800">Driver Registry View</span>
                          <input
                            type="checkbox"
                            checked={editRole === 'super_admin' ? true : (!!editPermissions.can_view_drivers || !!editPermissions.can_edit_drivers)}
                            disabled={isPermDisabled('can_view_drivers')}
                            onChange={() => togglePermission('can_view_drivers')}
                            className="w-4 h-4 text-slate-900 rounded border-slate-300 focus:ring-0 cursor-pointer disabled:opacity-50"
                          />
                        </div>

                        {/* 4. Operations & Shift Edit */}
                        <div className="p-2.5 flex items-center justify-between">
                          <span className="font-semibold text-slate-800">Operations & Shift Edit</span>
                          <input
                            type="checkbox"
                            checked={editRole === 'super_admin' ? true : !!editPermissions.can_edit_shifts}
                            disabled={isPermDisabled('can_edit_shifts')}
                            onChange={() => togglePermission('can_edit_shifts')}
                            className="w-4 h-4 text-slate-900 rounded border-slate-300 focus:ring-0 cursor-pointer disabled:opacity-50"
                          />
                        </div>

                        {/* 5. Operations & Shift View */}
                        <div className="p-2.5 flex items-center justify-between">
                          <span className="font-semibold text-slate-800">Operations & Shift View</span>
                          <input
                            type="checkbox"
                            checked={editRole === 'super_admin' ? true : (!!editPermissions.can_view_shifts || !!editPermissions.can_edit_shifts)}
                            disabled={isPermDisabled('can_view_shifts')}
                            onChange={() => togglePermission('can_view_shifts')}
                            className="w-4 h-4 text-slate-900 rounded border-slate-300 focus:ring-0 cursor-pointer disabled:opacity-50"
                          />
                        </div>

                        {/* 6. Operations & Attendance Edit */}
                        <div className="p-2.5 flex items-center justify-between">
                          <span className="font-semibold text-slate-800">Operations & Attendance Edit</span>
                          <input
                            type="checkbox"
                            checked={editRole === 'super_admin' ? true : !!editPermissions.can_edit_attendance}
                            disabled={isPermDisabled('can_edit_attendance')}
                            onChange={() => togglePermission('can_edit_attendance')}
                            className="w-4 h-4 text-slate-900 rounded border-slate-300 focus:ring-0 cursor-pointer disabled:opacity-50"
                          />
                        </div>

                        {/* 7. Operations & Attendance View */}
                        <div className="p-2.5 flex items-center justify-between">
                          <span className="font-semibold text-slate-800">Operations & Attendance View</span>
                          <input
                            type="checkbox"
                            checked={editRole === 'super_admin' ? true : (!!editPermissions.can_view_attendance || !!editPermissions.can_edit_attendance)}
                            disabled={isPermDisabled('can_view_attendance')}
                            onChange={() => togglePermission('can_view_attendance')}
                            className="w-4 h-4 text-slate-900 rounded border-slate-300 focus:ring-0 cursor-pointer disabled:opacity-50"
                          />
                        </div>

                        {/* 8. Category Edit */}
                        <div className="p-2.5 flex items-center justify-between">
                          <span className="font-semibold text-slate-800">Category Edit</span>
                          <input
                            type="checkbox"
                            checked={editRole === 'super_admin' ? true : !!editPermissions.can_edit_categories}
                            disabled={isPermDisabled('can_edit_categories')}
                            onChange={() => togglePermission('can_edit_categories')}
                            className="w-4 h-4 text-slate-900 rounded border-slate-300 focus:ring-0 cursor-pointer disabled:opacity-50"
                          />
                        </div>

                        {/* 9. Category View */}
                        <div className="p-2.5 flex items-center justify-between">
                          <span className="font-semibold text-slate-800">Category View</span>
                          <input
                            type="checkbox"
                            checked={editRole === 'super_admin' ? true : (!!editPermissions.can_view_categories || !!editPermissions.can_edit_categories)}
                            disabled={isPermDisabled('can_view_categories')}
                            onChange={() => togglePermission('can_view_categories')}
                            className="w-4 h-4 text-slate-900 rounded border-slate-300 focus:ring-0 cursor-pointer disabled:opacity-50"
                          />
                        </div>

                        {/* 10. Data Exporting */}
                        <div className="p-2.5 flex items-center justify-between">
                          <span className="font-semibold text-slate-800">Data Exporting</span>
                          <input
                            type="checkbox"
                            checked={editRole === 'super_admin' ? true : !!editPermissions.can_export}
                            disabled={isPermDisabled('can_export')}
                            onChange={() => togglePermission('can_export')}
                            className="w-4 h-4 text-slate-900 rounded border-slate-300 focus:ring-0 cursor-pointer disabled:opacity-50"
                          />
                        </div>
                      </div>
                    </div>
                  </form>
                ) : (
                  /* View Mode */
                  <>
                    {/* Section 1: Credentials & Profile Details */}
                    <div className="grid grid-cols-[1.4fr_1fr_0.8fr] gap-x-4 gap-y-3.5 p-4 rounded-xl bg-slate-50/80">
                      {/* Email */}
                      <div className="min-w-0">
                        <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-0.5">
                          Official Email (Login ID)
                        </span>
                        <span className="font-semibold font-mono text-slate-800 text-xs block truncate" title={detail.email}>
                          {detail.email}
                        </span>
                      </div>

                      {/* Role */}
                      <div className="min-w-0">
                        <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-0.5">
                          Access Role
                        </span>
                        <span className="text-xs font-semibold text-slate-800 capitalize block truncate">
                          {detail.role.replace('_', ' ')}
                        </span>
                      </div>

                      {/* Status */}
                      <div>
                        <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-0.5">
                          Status
                        </span>
                        <span
                          className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                            detail.is_active
                              ? 'bg-emerald-100 text-emerald-800'
                              : 'bg-slate-200 text-slate-700'
                          }`}
                        >
                          <span className={`w-1.5 h-1.5 rounded-full ${detail.is_active ? 'bg-emerald-500' : 'bg-slate-400'}`} />
                          <span>{detail.is_active ? 'Active' : 'Inactive'}</span>
                        </span>
                      </div>

                      {/* Mobile */}
                      <div className="min-w-0">
                        <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-0.5">
                          Mobile
                        </span>
                        <span className="text-xs font-mono font-semibold text-slate-800 block">
                          {detail.mobile || '—'}
                        </span>
                      </div>

                      {/* Branch Scope */}
                      <div className="min-w-0 sm:col-span-2">
                        <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-0.5">
                          Branch / Scope
                        </span>
                        {detail.role === 'super_admin' || (!detail.allowed_branch_ids || detail.allowed_branch_ids.length === 0) ? (
                          <span className="text-xs font-semibold text-slate-800 block truncate" title="Nationwide / Central HQ">
                            Nationwide / Central HQ
                          </span>
                        ) : (
                          <div className="flex flex-wrap gap-1 mt-0.5">
                            {(detail.allowed_branch_names || detail.allowed_branch_ids.map(bid => branches.find(b => b.id === bid)?.name || `Branch #${bid}`)).map((bName, idx) => (
                              <span
                                key={idx}
                                className="px-2 py-0.5 rounded text-[10px] font-semibold bg-teal-50 text-teal-800 border border-teal-200"
                              >
                                {bName}
                              </span>
                            ))}
                          </div>
                        )}
                      </div>

                      {/* Last Login */}
                      <div className="min-w-0">
                        <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-0.5">
                          Last Login
                        </span>
                        <span className="text-xs font-semibold text-slate-800 block">
                          {detail.last_login_at ? formatIstDate(detail.last_login_at) : 'Never'}
                        </span>
                      </div>
                    </div>

                    {/* Section 2: Administrative Permissions Badges */}
                    <div className="pt-1 flex flex-col gap-2">
                      <span className="text-xs font-bold text-slate-800 flex items-center gap-1.5">
                        <span className="material-symbols-outlined text-[16px] text-slate-400">security</span>
                        Configured Privileges
                      </span>

                      <div className="flex flex-wrap gap-2 p-3 rounded-xl bg-slate-50/80">
                        {detail.role === 'super_admin' ? (
                          <span className="px-2.5 py-1 rounded-md text-xs font-semibold bg-purple-100 text-purple-800">
                            Full System Access (Super Admin)
                          </span>
                        ) : (
                          <>
                            {detail.permissions?.can_manage_admins && (
                              <span className="px-2.5 py-1 rounded-md text-[11px] font-semibold bg-blue-100 text-blue-800">
                                Administrator Management
                              </span>
                            )}
                            {detail.permissions?.can_edit_drivers ? (
                              <span className="px-2.5 py-1 rounded-md text-[11px] font-semibold bg-emerald-100 text-emerald-800">
                                Driver Registry Edit
                              </span>
                            ) : detail.permissions?.can_view_drivers ? (
                              <span className="px-2.5 py-1 rounded-md text-[11px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
                                Driver Registry View
                              </span>
                            ) : null}
                            {detail.permissions?.can_edit_shifts ? (
                              <span className="px-2.5 py-1 rounded-md text-[11px] font-semibold bg-amber-100 text-amber-800">
                                Operations & Shift Edit
                              </span>
                            ) : detail.permissions?.can_view_shifts ? (
                              <span className="px-2.5 py-1 rounded-md text-[11px] font-semibold bg-amber-50 text-amber-700 border border-amber-200">
                                Operations & Shift View
                              </span>
                            ) : null}
                            {detail.permissions?.can_edit_attendance ? (
                              <span className="px-2.5 py-1 rounded-md text-[11px] font-semibold bg-teal-100 text-teal-800">
                                Operations & Attendance Edit
                              </span>
                            ) : detail.permissions?.can_view_attendance ? (
                              <span className="px-2.5 py-1 rounded-md text-[11px] font-semibold bg-teal-50 text-teal-700 border border-teal-200">
                                Operations & Attendance View
                              </span>
                            ) : null}
                            {detail.permissions?.can_edit_categories ? (
                              <span className="px-2.5 py-1 rounded-md text-[11px] font-semibold bg-indigo-100 text-indigo-800">
                                Category Edit
                              </span>
                            ) : detail.permissions?.can_view_categories ? (
                              <span className="px-2.5 py-1 rounded-md text-[11px] font-semibold bg-indigo-50 text-indigo-700 border border-indigo-200">
                                Category View
                              </span>
                            ) : null}
                            {detail.permissions?.can_export && (
                              <span className="px-2.5 py-1 rounded-md text-[11px] font-semibold bg-slate-200 text-slate-800">
                                Data Exporting
                              </span>
                            )}
                            {!detail.permissions?.can_manage_admins &&
                              !detail.permissions?.can_edit_drivers &&
                              !detail.permissions?.can_view_drivers &&
                              !detail.permissions?.can_edit_shifts &&
                              !detail.permissions?.can_view_shifts &&
                              !detail.permissions?.can_edit_attendance &&
                              !detail.permissions?.can_view_attendance &&
                              !detail.permissions?.can_edit_categories &&
                              !detail.permissions?.can_view_categories && (
                                <span className="text-[11px] text-slate-500 italic">
                                  No granted privileges
                                </span>
                              )}
                          </>
                        )}
                      </div>
                    </div>

                    {/* Section 3: Recent Activity Logs */}
                    <div className="pt-1 flex flex-col gap-2">
                      <span className="text-xs font-bold text-slate-800 flex items-center gap-1.5">
                        <span className="material-symbols-outlined text-[16px] text-slate-400">history</span>
                        Recent Operations ({detail.recent_logs?.length || 0})
                      </span>

                      {detail.recent_logs && detail.recent_logs.length > 0 ? (
                        <div className="flex flex-col gap-2">
                          {detail.recent_logs.map((log) => (
                            <div
                              key={log.id}
                              className="p-3 rounded-lg bg-slate-50/80 text-xs flex flex-col gap-1"
                            >
                              <div className="flex items-center justify-between text-[11px]">
                                <span className="font-semibold text-slate-800">{log.action}</span>
                                <span className="text-slate-400 font-mono text-[10px]">
                                  {formatIstFull(log.created_at)}
                                </span>
                              </div>
                              {log.details && (
                                <span className="text-[11px] text-slate-500 font-mono truncate">
                                  {JSON.stringify(log.details)}
                                </span>
                              )}
                            </div>
                          ))}
                        </div>
                      ) : (
                        <div className="p-3 rounded-lg bg-slate-50/80 text-[11px] text-slate-500 text-center">
                          No recent administrative audit records recorded.
                        </div>
                      )}
                    </div>
                  </>
                )}
              </>
            )}
          </div>

          {/* Footer: Reset Password on left, Edit/Save on right */}
          <div className="px-4 sm:px-6 py-3 border-t border-slate-100 bg-slate-50/70 flex flex-wrap items-center justify-between gap-2 shrink-0">
            {can(user, 'edit', 'admins') && !isSelf ? (
              <button
                type="button"
                onClick={handleResetPassword}
                disabled={isResetting || loading}
                title="Generate Temporary Password"
                className="px-3 py-1.5 text-xs font-semibold text-rose-700 hover:text-rose-800 bg-white hover:bg-rose-50 rounded-lg border border-rose-200/80 shadow-2xs flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
              >
                <span className="material-symbols-outlined text-[15px]">lock_reset</span>
                <span>{isResetting ? 'Resetting...' : 'Reset Password'}</span>
              </button>
            ) : isSelf ? (
              <button
                type="button"
                onClick={() => setShowChangePassword(true)}
                className="px-3 py-1.5 text-xs font-semibold text-indigo-700 hover:text-indigo-800 bg-white hover:bg-indigo-50 rounded-lg border border-indigo-200/80 shadow-2xs flex items-center gap-1.5 cursor-pointer"
                title="Change your account password"
              >
                <span className="material-symbols-outlined text-[15px]">key</span>
                <span>Change Password</span>
              </button>
            ) : <div />}

            <div className="flex items-center gap-2">
              {isEditing ? (
                <>
                  <button
                    type="button"
                    onClick={() => setIsEditing(false)}
                    disabled={isSaving}
                    className="px-3.5 py-1.5 text-xs font-medium text-slate-700 bg-white hover:bg-slate-100 rounded-lg border border-slate-200 cursor-pointer disabled:opacity-50"
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    onClick={handleSaveEdit}
                    disabled={isSaving}
                    className="px-4 py-1.5 text-xs font-semibold text-white bg-slate-900 hover:bg-slate-800 rounded-lg shadow-xs cursor-pointer disabled:opacity-50 flex items-center gap-1"
                  >
                    {isSaving ? 'Saving...' : 'Save Changes'}
                  </button>
                </>
              ) : (
                <>
                  {can(user, 'edit', 'admins') && !isSelf && (
                    <button
                      type="button"
                      onClick={() => setIsEditing(true)}
                      className="px-3.5 py-1.5 text-xs font-semibold text-slate-800 bg-white hover:bg-slate-50 rounded-lg border border-slate-200 shadow-2xs flex items-center gap-1 cursor-pointer"
                    >
                      <span className="material-symbols-outlined text-[14px]">edit</span>
                      <span>Edit</span>
                    </button>
                  )}
                  <button
                    onClick={onClose}
                    className="px-4 py-1.5 text-xs font-semibold text-slate-700 bg-white hover:bg-slate-100 rounded-lg border border-slate-200 shadow-xs cursor-pointer"
                  >
                    Close
                  </button>
                </>
              )}
            </div>
          </div>
        </div>
      </div>

      {/* Super Admin Ownership Transfer Modal */}
      {showOwnershipConfirm && (
        <div className="fixed inset-0 z-60 flex items-center justify-center bg-slate-900/60 backdrop-blur-xs p-4 animate-in fade-in duration-100">
          <div className="bg-white w-full max-w-md rounded-2xl border border-amber-200 shadow-2xl p-6 flex flex-col gap-4">
            <div className="w-12 h-12 rounded-full bg-amber-100 text-amber-600 flex items-center justify-center mx-auto">
              <span className="material-symbols-outlined text-[28px]">shield_person</span>
            </div>
            <div className="text-center">
              <h4 className="text-base font-bold text-slate-900">Confirm Ownership Transfer</h4>
              <p className="text-xs text-slate-600 mt-2 leading-relaxed">
                You are promoting <strong className="text-slate-900">{editName}</strong> ({detail?.email}) to
                sole <strong>Super Admin</strong>.
              </p>
              <p className="text-xs text-amber-800 bg-amber-50 p-2.5 rounded-lg border border-amber-200 mt-3 text-left">
                ⚠️ Your account will be demoted to <strong>Admin</strong>. Exactly ONE Super Admin can exist at
                any time. This cannot be undone unless the new Super Admin promotes you back.
              </p>
            </div>
            <div className="flex items-center justify-end gap-2.5 pt-2">
              <button
                type="button"
                onClick={() => setShowOwnershipConfirm(false)}
                disabled={isSaving}
                className="px-4 py-2 text-xs font-semibold text-slate-700 bg-white hover:bg-slate-100 rounded-lg border border-slate-200 cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={executeSave}
                disabled={isSaving}
                className="px-4 py-2 text-xs font-semibold text-white bg-amber-600 hover:bg-amber-700 rounded-lg shadow-xs flex items-center gap-1.5 cursor-pointer"
              >
                {isSaving && (
                  <span className="material-symbols-outlined text-[16px] animate-spin">
                    progress_activity
                  </span>
                )}
                <span>Confirm & Transfer Ownership</span>
              </button>
            </div>
          </div>
        </div>
      )}

      {showChangePassword && (
        <ChangePasswordModal onClose={() => setShowChangePassword(false)} />
      )}
    </>
  )
}
