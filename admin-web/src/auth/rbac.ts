export type AdminRole =
  | 'super_admin'
  | 'admin'
  | 'operator'
  | 'branch_admin'
  | 'branch_operator'

export interface AdminPermissions {
  can_manage_admins?: boolean
  can_edit_drivers?: boolean
  can_view_drivers?: boolean
  can_edit_shifts?: boolean
  can_view_shifts?: boolean
  can_edit_attendance?: boolean
  can_view_attendance?: boolean
  can_edit_categories?: boolean
  can_view_categories?: boolean
  can_export?: boolean
}

export const PERMISSION_LABELS: Record<keyof AdminPermissions, string> = {
  can_manage_admins: 'Administrator Management',
  can_edit_drivers: 'Driver Registry Edit',
  can_view_drivers: 'Driver Registry View',
  can_edit_shifts: 'Operations & Shift Edit',
  can_view_shifts: 'Operations & Shift View',
  can_edit_attendance: 'Operations & Attendance Edit',
  can_view_attendance: 'Operations & Attendance View',
  can_edit_categories: 'Category Edit',
  can_view_categories: 'Category View',
  can_export: 'Data Exporting',
}

export interface AuthUser {
  id?: number
  name?: string
  username: string
  email?: string
  mobile?: string | null
  role: string
  branch_id?: number | null
  branch_name?: string | null
  allowed_branch_ids?: number[] | null
  allowed_branch_names?: string[] | null
  allowed_category_ids?: number[] | null
  permissions?: AdminPermissions | null
  must_change_password?: boolean
}

export type ActionType = 'view' | 'create' | 'edit' | 'update' | 'delete' | 'deactivate' | 'export'
export type ResourceType =
  | 'operations'
  | 'dashboard'
  | 'drivers'
  | 'shifts'
  | 'attendance'
  | 'payroll'
  | 'loans'
  | 'admins'
  | 'masters'
  | 'categories'
  | 'branches'
  | 'audit_logs'

export const DEFAULT_OPERATOR_PERMISSIONS: AdminPermissions = {
  can_manage_admins: false,
  can_edit_drivers: false,
  can_view_drivers: true,
  can_edit_shifts: false,
  can_view_shifts: true,
  can_edit_attendance: false,
  can_view_attendance: true,
  can_edit_categories: false,
  can_view_categories: true,
  can_export: true,
}

export function getUserPermissions(user: AuthUser | null | undefined): AdminPermissions {
  if (!user) return {}
  const perms = user.permissions || {}
  const role = (user.role || '').toLowerCase()
  if (Object.keys(perms).length === 0 && (role === 'operator' || role === 'branch_operator')) {
    return { ...DEFAULT_OPERATOR_PERMISSIONS }
  }
  return perms
}

export function canGrantPermission(
  creator: AuthUser | null | undefined,
  permKey: keyof AdminPermissions
): boolean {
  if (!creator) return false
  if (creator.role === 'super_admin') return true
  const perms = getUserPermissions(creator)
  return !!perms[permKey]
}

export function isScopedRole(role: string): boolean {
  return role === 'branch_admin' || role === 'branch_operator'
}

export function getAllowedBranchIds(user: AuthUser | null | undefined): number[] | null {
  if (!user) return []
  if (user.role === 'super_admin') return null

  const allowed = user.allowed_branch_ids
  if (user.role === 'admin' || user.role === 'operator') {
    // Empty array or null = nationwide
    if (!allowed || allowed.length === 0) return null
    return allowed
  }

  // Scoped roles
  if (allowed && allowed.length > 0) return allowed
  if (user.branch_id) return [user.branch_id]
  return []
}

export function isBranchAllowed(user: AuthUser | null | undefined, branchId: number | null | undefined): boolean {
  if (!user) return false
  const allowed = getAllowedBranchIds(user)
  if (allowed === null) return true // Nationwide
  if (branchId === null || branchId === undefined) return false
  return allowed.includes(Number(branchId))
}

export function getEffectiveBranches<T extends { id: number; name: string }>(
  user: AuthUser | null | undefined,
  allBranches: T[]
): T[] {
  if (!user) return []
  const allowed = getAllowedBranchIds(user)
  if (allowed === null) return allBranches // Nationwide
  return allBranches.filter((b) => allowed.includes(b.id))
}

export function can(
  user: AuthUser | null | undefined,
  action: ActionType,
  resource: ResourceType,
  context?: { branch_id?: number }
): boolean {
  if (!user || !user.role) return false

  const role = user.role.toLowerCase()
  const act = action.toLowerCase()
  let res = resource.toLowerCase()

  if (res === 'dashboard') res = 'operations'
  if (res === 'categories' || res === 'branches' || res === 'masters') res = 'categories'

  // 1. super_admin: Full access to everything
  if (role === 'super_admin') {
    return true
  }

  const perms = getUserPermissions(user)

  // 2. Dynamic permission-based roles: admin, branch_admin, operator, branch_operator
  if (role === 'admin' || role === 'branch_admin' || role === 'operator' || role === 'branch_operator') {
    if ((role === 'branch_admin' || role === 'branch_operator') && context?.branch_id !== undefined && !isBranchAllowed(user, context.branch_id)) {
      return false
    }

    if (act === 'view') {
      if (res === 'admins') return !!perms.can_manage_admins
      if (res === 'drivers') return !!perms.can_view_drivers || !!perms.can_edit_drivers
      if (res === 'shifts') return !!perms.can_view_shifts || !!perms.can_edit_shifts
      if (res === 'attendance') return !!perms.can_view_attendance || !!perms.can_edit_attendance
      if (res === 'operations') {
        return (
          !!perms.can_view_shifts ||
          !!perms.can_edit_shifts ||
          !!perms.can_view_attendance ||
          !!perms.can_edit_attendance
        )
      }
      if (res === 'categories') return !!perms.can_view_categories || !!perms.can_edit_categories
      if (res === 'payroll' || res === 'loans') return !!perms.can_view_attendance || !!perms.can_edit_attendance || !!perms.can_manage_admins
      if (res === 'audit_logs') return !!perms.can_manage_admins && role === 'admin'
      return false
    }

    if (act === 'export') {
      // EXPORT RULE:
      // - Export works ONLY if "Data Exporting" is checked.
      // - A View permission gives view access only. If Data Exporting is not checked, hide/disable Export.
      // - If Data Exporting is checked but person has no view access to panel, cannot export.
      if (!perms.can_export) return false
      if (res === 'attendance') return !!perms.can_view_attendance || !!perms.can_edit_attendance
      if (res === 'drivers') return !!perms.can_view_drivers || !!perms.can_edit_drivers
      if (res === 'operations' || res === 'shifts') return !!perms.can_view_shifts || !!perms.can_edit_shifts
      if (res === 'categories') return !!perms.can_view_categories || !!perms.can_edit_categories
      if (res === 'admins') return !!perms.can_manage_admins
      return false
    }

    if (act === 'create' || act === 'edit' || act === 'update' || act === 'delete' || act === 'deactivate') {
      if (res === 'admins') return !!perms.can_manage_admins
      if (res === 'drivers') return !!perms.can_edit_drivers
      if (res === 'operations' || res === 'shifts') return !!perms.can_edit_shifts
      if (res === 'attendance') return !!perms.can_edit_attendance
      if (res === 'categories') return !!perms.can_edit_categories
      return false
    }

    return false
  }

  return false
}

export function getAllowedCreationRoles(user: AuthUser | null | undefined): {
  value: AdminRole
  label: string
  description: string
}[] {
  if (!user) return []
  const role = user.role.toLowerCase()

  if (role === 'super_admin') {
    return [
      {
        value: 'super_admin',
        label: 'Super Admin (Transfer Ownership)',
        description: 'Designate a new primary Super Admin (your account will be auto-demoted to Admin).',
      },
      {
        value: 'admin',
        label: 'Admin',
        description: 'Full nationwide administrative portal access with configurable permissions.',
      },
      {
        value: 'operator',
        label: 'Operator',
        description: 'Nationwide read-only access with driver & shift export capabilities. Operations hidden.',
      },
      {
        value: 'branch_admin',
        label: 'Branch Admin',
        description: 'Scoped administrative access restricted to specific branch categories / depots.',
      },
      {
        value: 'branch_operator',
        label: 'Branch Operator',
        description: 'Read-only access strictly limited to assigned branches. Operations hidden.',
      },
    ]
  }

  if (role === 'admin' && can(user, 'create', 'admins')) {
    return [
      {
        value: 'admin',
        label: 'Admin',
        description: 'Administrative portal access with permissions up to your own granted scope.',
      },
      {
        value: 'operator',
        label: 'Operator',
        description: 'Nationwide read-only access with export capabilities.',
      },
      {
        value: 'branch_admin',
        label: 'Branch Admin',
        description: 'Scoped administrative access restricted to assigned branch categories.',
      },
      {
        value: 'branch_operator',
        label: 'Branch Operator',
        description: 'Read-only access strictly limited to assigned branches.',
      },
    ]
  }

  if (role === 'branch_admin' && can(user, 'create', 'admins')) {
    return [
      {
        value: 'branch_operator',
        label: 'Branch Operator',
        description: 'Read-only access strictly within your assigned branch depot scope.',
      },
      {
        value: 'operator',
        label: 'Operator',
        description: 'Operator access within your branch scope.',
      },
    ]
  }

  if ((role === 'operator' || role === 'branch_operator') && can(user, 'create', 'admins')) {
    return [
      {
        value: 'operator',
        label: 'Operator',
        description: 'Operator with configurable permissions within your scope.',
      },
      {
        value: 'branch_operator',
        label: 'Branch Operator',
        description: 'Branch Operator with configurable permissions within your scope.',
      },
    ]
  }

  return []
}
