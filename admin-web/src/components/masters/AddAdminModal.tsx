import { useState, useEffect } from 'react'
import { apiClient } from '../../api/client'
import { useAuth } from '../../auth/AuthContext'
import type { AdminPermissions, AdminRole } from '../../auth/rbac'
import {
  DEFAULT_OPERATOR_PERMISSIONS,
  canGrantPermission,
  getAllowedBranchIds,
  getAllowedCreationRoles,
  getEffectiveBranches,
} from '../../auth/rbac'
import { useToast } from '../common/Toast'

interface BranchItem {
  id: number
  name: string
}

interface CategoryItem {
  id: number
  name: string
}

interface AddAdminModalProps {
  branches: BranchItem[]
  onClose: () => void
  onSuccess: () => void
}

export function AddAdminModal({ branches, onClose, onSuccess }: AddAdminModalProps) {
  const { user, refreshUser } = useAuth()
  const { showToast } = useToast()

  const [categories, setCategories] = useState<CategoryItem[]>([])
  const [name, setName] = useState('')
  const [mobile, setMobile] = useState('')
  const [loginId, setLoginId] = useState('')
  const [password, setPassword] = useState('admin@autoriders')

  // Creation roles allowed for this user
  const allowedRoles = getAllowedCreationRoles(user)
  const [role, setRole] = useState<AdminRole>(
    allowedRoles[0]?.value || 'admin'
  )

  // Branch assignment
  const effectiveBranches = getEffectiveBranches(user, branches)
  const creatorAllowedBranches = getAllowedBranchIds(user)
  const isCreatorBranchScoped = creatorAllowedBranches !== null
  const [selectedBranchIds, setSelectedBranchIds] = useState<number[]>([])

  // Category scope
  const [selectedCategoryIds, setSelectedCategoryIds] = useState<number[]>([])

  // Permission toggles
  const [permissions, setPermissions] = useState<AdminPermissions>({
    can_manage_admins: false,
    can_edit_drivers: true,
    can_view_drivers: true,
    can_edit_shifts: true,
    can_view_shifts: true,
    can_edit_attendance: true,
    can_view_attendance: true,
    can_edit_categories: false,
    can_view_categories: false,
    can_export: true,
  })

  // Ownership transfer confirmation dialog
  const [showOwnershipConfirm, setShowOwnershipConfirm] = useState(false)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)

  // Fetch categories
  useEffect(() => {
    async function loadCategories() {
      try {
        const res = await apiClient.get<CategoryItem[]>('/v1/categories')
        if (Array.isArray(res.data)) {
          setCategories(res.data)
        }
      } catch {
        // gracefully ignore
      }
    }
    loadCategories()
  }, [])

  // Auto-adjust default branches/permissions when role changes
  useEffect(() => {
    if (role === 'branch_admin' || role === 'branch_operator') {
      if (selectedBranchIds.length === 0 && effectiveBranches.length > 0) {
        setSelectedBranchIds([effectiveBranches[0].id])
      }
    }

    if (role === 'operator' || role === 'branch_operator') {
      setPermissions({ ...DEFAULT_OPERATOR_PERMISSIONS })
    } else if (role === 'super_admin') {
      setPermissions({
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
  }, [role, effectiveBranches])

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !showOwnershipConfirm) onClose()
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [onClose, showOwnershipConfirm])

  const toggleBranch = (branchId: number) => {
    if (selectedBranchIds.includes(branchId)) {
      setSelectedBranchIds(selectedBranchIds.filter((id) => id !== branchId))
    } else {
      setSelectedBranchIds([...selectedBranchIds, branchId])
    }
  }

  const toggleCategory = (catId: number) => {
    if (selectedCategoryIds.includes(catId)) {
      setSelectedCategoryIds(selectedCategoryIds.filter((id) => id !== catId))
    } else {
      setSelectedCategoryIds([...selectedCategoryIds, catId])
    }
  }

  const togglePermission = (key: keyof AdminPermissions) => {
    if (role === 'super_admin') return
    // Guard against granting permissions creator doesn't have
    if (!canGrantPermission(user, key)) return

    setPermissions((prev) => {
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

  const validateAndProceed = (e: React.FormEvent) => {
    e.preventDefault()
    setErrorMessage(null)

    const cleanName = name.trim()
    const cleanEmail = loginId.trim().toLowerCase()
    const cleanPassword = password.trim() || 'admin@autoriders'
    const cleanMobile = mobile.trim()

    if (!cleanName) {
      setErrorMessage('Admin name is required.')
      return
    }

    if (cleanMobile && !/^\d{10}$/.test(cleanMobile.replace(/[-\s]/g, ''))) {
      setErrorMessage('Mobile number must be a valid 10-digit number.')
      return
    }

    if (!cleanEmail) {
      setErrorMessage('Official corporate email ID is required.')
      return
    }

    if (/^\+?\d+$/.test(cleanEmail.replace(/[-\s]/g, '')) || !cleanEmail.includes('@')) {
      setErrorMessage('Mobile number login is not allowed for administrators. Please enter an official corporate email ID.')
      return
    }

    const ALLOWED_DOMAINS = ['@autorider.in', '@autoriders.in', '@rentcarindia.com']
    const hasValidDomain = ALLOWED_DOMAINS.some((d) => cleanEmail.endsWith(d))
    if (!hasValidDomain) {
      setErrorMessage('Admin email must belong to an authorized corporate domain: @autorider.in or @rentcarindia.com')
      return
    }

    if (!cleanPassword || cleanPassword.length < 8) {
      setErrorMessage('Password must be at least 8 characters long.')
      return
    }

    if ((role === 'branch_admin' || role === 'branch_operator' || isCreatorBranchScoped) && selectedBranchIds.length === 0) {
      setErrorMessage(
        isCreatorBranchScoped
          ? 'As a branch-scoped administrator, you must assign at least one branch within your authorized scope.'
          : 'At least one assigned branch is required for branch-scoped roles.'
      )
      return
    }

    // If role is super_admin, trigger confirmation dialog
    if (role === 'super_admin') {
      setShowOwnershipConfirm(true)
      return
    }

    executeCreate()
  }

  const executeCreate = async () => {
    setIsSubmitting(true)
    setErrorMessage(null)

    try {
      const cleanPassword = password.trim() || 'admin@autoriders'
      const payload: Record<string, unknown> = {
        name: name.trim(),
        email: loginId.trim().toLowerCase(),
        password: cleanPassword,
        role,
        mobile: mobile.trim() || null,
        allowed_branch_ids:
          role === 'branch_admin' || role === 'branch_operator' || isCreatorBranchScoped
            ? selectedBranchIds
            : selectedBranchIds.length > 0
            ? selectedBranchIds
            : null,
        branch_id: selectedBranchIds.length > 0 ? selectedBranchIds[0] : null,
        allowed_category_ids: selectedCategoryIds.length > 0 ? selectedCategoryIds : null,
        permissions: role === 'super_admin' ? null : permissions,
      }

      await apiClient.post('/v1/admin/admins', payload)

      if (role === 'super_admin') {
        showToast('Ownership transferred! Account created and your role updated to Admin.', 'success')
        await refreshUser()
      } else {
        showToast(`Admin account "${name.trim()}" created successfully!`, 'success')
      }

      onSuccess()
      onClose()
    } catch (err: unknown) {
      const error = err as { response?: { data?: { detail?: string } } }
      const detailMsg = error.response?.data?.detail
      setErrorMessage(typeof detailMsg === 'string' ? detailMsg : 'Failed to create admin.')
      setShowOwnershipConfirm(false)
    } finally {
      setIsSubmitting(false)
    }
  }

  const isPermDisabled = (permKey: keyof AdminPermissions): boolean => {
    if (role === 'super_admin') return true
    return !canGrantPermission(user, permKey)
  }

  return (
    <>
      <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 backdrop-blur-xs p-2.5 sm:p-4 animate-in fade-in duration-150">
        <div className="bg-white w-full max-w-[880px] rounded-2xl border border-slate-200 shadow-2xl overflow-hidden flex flex-col max-h-[92vh]">
          {/* Header */}
          <div className="px-4 sm:px-6 py-3.5 sm:py-4 border-b border-slate-100 flex items-center justify-between bg-slate-50/70 shrink-0">
            <div>
              <h3 className="text-base font-bold text-slate-900 leading-tight">Add Administrator</h3>
            </div>
            <button
              onClick={onClose}
              title="Close (Esc)"
              className="p-1 text-slate-400 hover:text-slate-600 rounded-md hover:bg-slate-100 cursor-pointer"
            >
              <span className="material-symbols-outlined text-[18px]">close</span>
            </button>
          </div>

          {/* Content Form */}
          <form onSubmit={validateAndProceed} className="p-4 sm:p-6 overflow-y-auto flex flex-col gap-4 text-xs">
            {errorMessage && (
              <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-rose-700 flex items-center gap-2">
                <span className="material-symbols-outlined text-[18px] text-rose-500 shrink-0">error</span>
                <span>{errorMessage}</span>
              </div>
            )}

            {/* Basic Info: Name & Mobile */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="flex flex-col gap-1.5">
                <label className="text-[11px] font-semibold text-slate-700 uppercase tracking-wider">
                  Admin Name <span className="text-rose-500">*</span>
                </label>
                <input
                  type="text"
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="e.g. Priya Sharma"
                  className="px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-lg focus:outline-none focus:ring-1 focus:ring-slate-900 focus:bg-white"
                />
              </div>

              <div className="flex flex-col gap-1.5">
                <label className="text-[11px] font-semibold text-slate-700 uppercase tracking-wider">
                  Mobile Number <span className="text-slate-400 font-normal">(Optional)</span>
                </label>
                <input
                  type="tel"
                  value={mobile}
                  onChange={(e) => setMobile(e.target.value)}
                  placeholder="e.g. 9876543210"
                  maxLength={10}
                  className="px-3 py-2 text-xs font-mono bg-slate-50 border border-slate-200 rounded-lg focus:outline-none focus:ring-1 focus:ring-slate-900 focus:bg-white"
                />
              </div>
            </div>

            {/* Official Corporate Email */}
            <div className="flex flex-col gap-1.5">
              <label className="text-[11px] font-semibold text-slate-700 uppercase tracking-wider">
                Official Corporate Email <span className="text-rose-500">*</span>
              </label>
              <input
                type="email"
                required
                value={loginId}
                onChange={(e) => setLoginId(e.target.value)}
                placeholder="name@autorider.in or name@rentcarindia.com"
                className="px-3 py-2 text-xs font-mono bg-slate-50 border border-slate-200 rounded-lg focus:outline-none focus:ring-1 focus:ring-slate-900 focus:bg-white"
              />
            </div>

            {/* Role Selection */}
            <div className="flex flex-col gap-1.5">
              <label className="text-[11px] font-semibold text-slate-700 uppercase tracking-wider">
                Admin Role <span className="text-rose-500">*</span>
              </label>
              <select
                value={role}
                onChange={(e) => setRole(e.target.value as AdminRole)}
                className="px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-lg focus:outline-none focus:ring-1 focus:ring-slate-900 focus:bg-white cursor-pointer"
              >
                {allowedRoles.map((r) => (
                  <option key={r.value} value={r.value}>
                    {r.label}
                  </option>
                ))}
              </select>
            </div>

            {/* Super Admin Ownership Warning Banner */}
            {role === 'super_admin' && (
              <div className="p-3 bg-amber-50 border border-amber-200 rounded-xl text-xs text-amber-900 flex items-start gap-2.5">
                <span className="material-symbols-outlined text-[18px] text-amber-600 shrink-0 mt-0.5">
                  warning
                </span>
                <div>
                  <span className="font-bold block">Ownership Transfer Notice</span>
                  <span>
                    Exactly ONE Super Admin is permitted. Creating this account will automatically demote
                    your account to Admin with full delegated permissions.
                  </span>
                </div>
              </div>
            )}

            {/* Branches Selection (Inspo Design: 3-column grid with custom square checkboxes & Clear counter) */}
            <div className="flex flex-col gap-2 pt-1">
              <div className="flex items-center justify-between">
                <label className="text-[11px] font-bold text-slate-800 uppercase tracking-wider">
                  BRANCHES{' '}
                  {(role === 'branch_admin' || role === 'branch_operator') && (
                    <span className="text-rose-500">*</span>
                  )}
                </label>
                {selectedBranchIds.length > 0 && (
                  <div className="flex items-center gap-1.5 text-xs text-teal-800">
                    <button
                      type="button"
                      onClick={() => setSelectedBranchIds([])}
                      className="font-medium hover:underline cursor-pointer"
                    >
                      Clear
                    </button>
                    <span>·</span>
                    <span className="font-medium">
                      {selectedBranchIds.length} of {effectiveBranches.length}
                    </span>
                  </div>
                )}
              </div>

              {effectiveBranches.length === 0 ? (
                <div className="p-2.5 text-slate-400 text-xs">
                  No branches available for your account scope.
                </div>
              ) : (
                <div className="grid grid-cols-3 gap-x-4 gap-y-2.5 pt-1">
                  {effectiveBranches.map((b) => {
                    const isSelected = selectedBranchIds.includes(b.id)
                    // Friendly Title Case display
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
                        onClick={() => toggleBranch(b.id)}
                        className="flex items-center gap-2.5 cursor-pointer py-0.5 group"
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
              )}
            </div>

            {/* Categories (optional) - 2 Columns */}
            {categories.length > 0 && (
              <div className="flex flex-col gap-2 pt-2">
                <div className="flex items-center justify-between">
                  <label className="text-[11px] font-bold text-slate-800 uppercase tracking-wider">
                    CATEGORIES <span className="text-slate-400 font-normal lowercase">(optional)</span>
                  </label>
                  {selectedCategoryIds.length > 0 && (
                    <div className="flex items-center gap-1.5 text-xs text-teal-800">
                      <button
                        type="button"
                        onClick={() => setSelectedCategoryIds([])}
                        className="font-medium hover:underline cursor-pointer"
                      >
                        Clear
                      </button>
                      <span>·</span>
                      <span className="font-medium">
                        {selectedCategoryIds.length} of {categories.length}
                      </span>
                    </div>
                  )}
                </div>

                <div className="grid grid-cols-2 gap-x-8 gap-y-2.5 pt-1 max-h-48 overflow-y-auto pr-2">
                  {categories.map((c) => {
                    const isSelected = selectedCategoryIds.includes(c.id)
                    return (
                      <label
                        key={c.id}
                        onClick={() => toggleCategory(c.id)}
                        className="flex items-start gap-2.5 cursor-pointer py-1 group min-w-0"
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

            {/* Permissions Matrix */}
            <div className="flex flex-col gap-2">
              <label className="text-[11px] font-semibold text-slate-700 uppercase tracking-wider">
                Granted Privileges & Permissions
              </label>

              <div className="flex flex-col divide-y divide-slate-100 border border-slate-200 rounded-xl overflow-hidden bg-white">
                {/* 1. Administrator Management */}
                <div className="p-3 flex items-center justify-between">
                  <div className="flex flex-col">
                    <span className="font-semibold text-slate-800">Administrator Management</span>
                    <span className="text-[10px] text-slate-500">Create & configure administrative accounts</span>
                  </div>
                  <input
                    type="checkbox"
                    checked={role === 'super_admin' ? true : !!permissions.can_manage_admins}
                    disabled={isPermDisabled('can_manage_admins')}
                    onChange={() => togglePermission('can_manage_admins')}
                    className="w-4 h-4 text-slate-900 rounded border-slate-300 focus:ring-0 cursor-pointer disabled:opacity-50"
                  />
                </div>

                {/* 2. Driver Registry Edit */}
                <div className="p-3 flex items-center justify-between">
                  <div className="flex flex-col">
                    <span className="font-semibold text-slate-800">Driver Registry Edit</span>
                    <span className="text-[10px] text-slate-500">Add, edit, deactivate driver profiles</span>
                  </div>
                  <input
                    type="checkbox"
                    checked={role === 'super_admin' ? true : !!permissions.can_edit_drivers}
                    disabled={isPermDisabled('can_edit_drivers')}
                    onChange={() => togglePermission('can_edit_drivers')}
                    className="w-4 h-4 text-slate-900 rounded border-slate-300 focus:ring-0 cursor-pointer disabled:opacity-50"
                  />
                </div>

                {/* 3. Driver Registry View */}
                <div className="p-3 flex items-center justify-between">
                  <div className="flex flex-col">
                    <span className="font-semibold text-slate-800">Driver Registry View</span>
                    <span className="text-[10px] text-slate-500">View driver panel without editing</span>
                  </div>
                  <input
                    type="checkbox"
                    checked={role === 'super_admin' ? true : (!!permissions.can_view_drivers || !!permissions.can_edit_drivers)}
                    disabled={isPermDisabled('can_view_drivers')}
                    onChange={() => togglePermission('can_view_drivers')}
                    className="w-4 h-4 text-slate-900 rounded border-slate-300 focus:ring-0 cursor-pointer disabled:opacity-50"
                  />
                </div>

                {/* 4. Operations & Shift Edit */}
                <div className="p-3 flex items-center justify-between">
                  <div className="flex flex-col">
                    <span className="font-semibold text-slate-800">Operations & Shift Edit</span>
                    <span className="text-[10px] text-slate-500">Change, edit, deactivate and add operations and shifts</span>
                  </div>
                  <input
                    type="checkbox"
                    checked={role === 'super_admin' ? true : !!permissions.can_edit_shifts}
                    disabled={isPermDisabled('can_edit_shifts')}
                    onChange={() => togglePermission('can_edit_shifts')}
                    className="w-4 h-4 text-slate-900 rounded border-slate-300 focus:ring-0 cursor-pointer disabled:opacity-50"
                  />
                </div>

                {/* 5. Operations & Shift View */}
                <div className="p-3 flex items-center justify-between">
                  <div className="flex flex-col">
                    <span className="font-semibold text-slate-800">Operations & Shift View</span>
                    <span className="text-[10px] text-slate-500">View operations and shifts data without editing</span>
                  </div>
                  <input
                    type="checkbox"
                    checked={role === 'super_admin' ? true : (!!permissions.can_view_shifts || !!permissions.can_edit_shifts)}
                    disabled={isPermDisabled('can_view_shifts')}
                    onChange={() => togglePermission('can_view_shifts')}
                    className="w-4 h-4 text-slate-900 rounded border-slate-300 focus:ring-0 cursor-pointer disabled:opacity-50"
                  />
                </div>

                {/* 6. Operations & Attendance Edit */}
                <div className="p-3 flex items-center justify-between">
                  <div className="flex flex-col">
                    <span className="font-semibold text-slate-800">Operations & Attendance Edit</span>
                    <span className="text-[10px] text-slate-500">View monthly grid, edit/mark attendance, add manual shifts, and export reports</span>
                  </div>
                  <input
                    type="checkbox"
                    checked={role === 'super_admin' ? true : !!permissions.can_edit_attendance}
                    disabled={isPermDisabled('can_edit_attendance')}
                    onChange={() => togglePermission('can_edit_attendance')}
                    className="w-4 h-4 text-slate-900 rounded border-slate-300 focus:ring-0 cursor-pointer disabled:opacity-50"
                  />
                </div>

                {/* 7. Operations & Attendance View */}
                <div className="p-3 flex items-center justify-between">
                  <div className="flex flex-col">
                    <span className="font-semibold text-slate-800">Operations & Attendance View</span>
                    <span className="text-[10px] text-slate-500">View monthly attendance grid and export reports without editing</span>
                  </div>
                  <input
                    type="checkbox"
                    checked={role === 'super_admin' ? true : (!!permissions.can_view_attendance || !!permissions.can_edit_attendance)}
                    disabled={isPermDisabled('can_view_attendance')}
                    onChange={() => togglePermission('can_view_attendance')}
                    className="w-4 h-4 text-slate-900 rounded border-slate-300 focus:ring-0 cursor-pointer disabled:opacity-50"
                  />
                </div>

                {/* 8. Category Edit */}
                <div className="p-3 flex items-center justify-between">
                  <div className="flex flex-col">
                    <span className="font-semibold text-slate-800">Category Edit</span>
                    <span className="text-[10px] text-slate-500">Add, edit, and deactivate categories</span>
                  </div>
                  <input
                    type="checkbox"
                    checked={role === 'super_admin' ? true : !!permissions.can_edit_categories}
                    disabled={isPermDisabled('can_edit_categories')}
                    onChange={() => togglePermission('can_edit_categories')}
                    className="w-4 h-4 text-slate-900 rounded border-slate-300 focus:ring-0 cursor-pointer disabled:opacity-50"
                  />
                </div>

                {/* 9. Category View */}
                <div className="p-3 flex items-center justify-between">
                  <div className="flex flex-col">
                    <span className="font-semibold text-slate-800">Category View</span>
                    <span className="text-[10px] text-slate-500">View category panel and totals without editing</span>
                  </div>
                  <input
                    type="checkbox"
                    checked={role === 'super_admin' ? true : (!!permissions.can_view_categories || !!permissions.can_edit_categories)}
                    disabled={isPermDisabled('can_view_categories')}
                    onChange={() => togglePermission('can_view_categories')}
                    className="w-4 h-4 text-slate-900 rounded border-slate-300 focus:ring-0 cursor-pointer disabled:opacity-50"
                  />
                </div>

                {/* 10. Data Exporting */}
                <div className="p-3 flex items-center justify-between">
                  <div className="flex flex-col">
                    <span className="font-semibold text-slate-800">Data Exporting</span>
                    <span className="text-[10px] text-slate-500">Download CSV/Excel data exports for permitted panels</span>
                  </div>
                  <input
                    type="checkbox"
                    checked={role === 'super_admin' ? true : !!permissions.can_export}
                    disabled={isPermDisabled('can_export')}
                    onChange={() => togglePermission('can_export')}
                    className="w-4 h-4 text-slate-900 rounded border-slate-300 focus:ring-0 cursor-pointer disabled:opacity-50"
                  />
                </div>
              </div>
            </div>

            {/* Initial Password */}
            <div className="flex flex-col gap-1.5">
              <label className="text-[11px] font-semibold text-slate-700 uppercase tracking-wider">
                Initial Password <span className="text-rose-500">*</span>
              </label>
              <input
                type="text"
                required
                minLength={8}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Minimum 8 characters (e.g. AutoWorks@2026)"
                className="px-3 py-2 text-xs font-mono bg-slate-50 border border-slate-200 rounded-lg focus:outline-none focus:ring-1 focus:ring-slate-900 focus:bg-white"
              />
            </div>

            {/* Footer */}
            <div className="pt-4 border-t border-slate-100 flex items-center justify-end gap-2.5 mt-2">
              <button
                type="button"
                onClick={onClose}
                disabled={isSubmitting}
                className="px-4 py-2 text-xs font-semibold text-slate-700 bg-white hover:bg-slate-100 rounded-lg border border-slate-200 shadow-xs cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={isSubmitting}
                className="px-4 py-2 text-xs font-semibold text-white bg-slate-900 hover:bg-slate-800 disabled:opacity-60 rounded-lg shadow-xs flex items-center gap-1.5 cursor-pointer"
              >
                {isSubmitting && (
                  <span className="material-symbols-outlined text-[16px] animate-spin">
                    progress_activity
                  </span>
                )}
                <span>{isSubmitting ? 'Creating...' : role === 'super_admin' ? 'Transfer & Create' : 'Create Admin'}</span>
              </button>
            </div>
          </form>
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
                You are designating <strong className="text-slate-900">{name}</strong> ({loginId}) as the
                sole <strong>Super Admin</strong>.
              </p>
              <p className="text-xs text-amber-800 bg-amber-50 p-2.5 rounded-lg border border-amber-200 mt-3 text-left">
                ⚠️ Transferring ownership will update the Super Admin email ID to <strong>{loginId}</strong>. Only one active Super Admin
                can exist at any time. This action cannot be reversed without the new Super Admin transferring ownership back.
              </p>
            </div>
            <div className="flex items-center justify-end gap-2.5 pt-2">
              <button
                type="button"
                onClick={() => setShowOwnershipConfirm(false)}
                disabled={isSubmitting}
                className="px-4 py-2 text-xs font-semibold text-slate-700 bg-white hover:bg-slate-100 rounded-lg border border-slate-200 cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={executeCreate}
                disabled={isSubmitting}
                className="px-4 py-2 text-xs font-semibold text-white bg-amber-600 hover:bg-amber-700 rounded-lg shadow-xs flex items-center gap-1.5 cursor-pointer"
              >
                {isSubmitting && (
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
    </>
  )
}
