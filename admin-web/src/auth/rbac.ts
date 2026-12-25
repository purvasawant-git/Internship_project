export type AdminRole =
  | 'super_admin'
  | 'branch_admin'
  | 'operator'
  | 'payroll_manager'
  | 'viewer'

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
  permissions?: string[] | AdminPermissions | null
  must_change_password?: boolean
}

export type ActionType = 'view' | 'create' | 'edit' | 'update' | 'delete' | 'deactivate' | 'export' | 'approve_flagged'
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
  | 'leaves'
  | 'holidays'
  | 'live'

const RESOURCE_ACTION_TO_CODENAME: Record<string, string> = {
  'shifts:view': 'view_shifts',
  'shifts:create': 'edit_shifts',
  'shifts:edit': 'edit_shifts',
  'shifts:update': 'edit_shifts',
  'shifts:delete': 'edit_shifts',
  'shifts:export': 'export_data',
  'operations:view': 'view_shifts',
  'operations:edit': 'edit_shifts',
  'operations:export': 'export_data',
  'attendance:view': 'view_attendance',
  'attendance:create': 'edit_attendance',
  'attendance:edit': 'edit_attendance',
  'attendance:update': 'edit_attendance',
  'attendance:delete': 'edit_attendance',
  'attendance:export': 'export_data',
  'drivers:view': 'view_drivers',
  'drivers:create': 'edit_drivers',
  'drivers:edit': 'edit_drivers',
  'drivers:update': 'edit_drivers',
  'drivers:delete': 'edit_drivers',
  'drivers:deactivate': 'edit_drivers',
  'drivers:export': 'export_data',
  'categories:view': 'view_categories',
  'categories:create': 'edit_categories',
  'categories:edit': 'edit_categories',
  'categories:update': 'edit_categories',
  'categories:delete': 'edit_categories',
  'categories:export': 'export_data',
  'admins:view': 'manage_admins',
  'admins:create': 'manage_admins',
  'admins:edit': 'manage_admins',
  'admins:update': 'manage_admins',
  'admins:delete': 'manage_admins',
  'admins:deactivate': 'manage_admins',
  'admins:export': 'export_data',
  'payroll:view': 'view_payroll_inputs',
  'payroll:create': 'edit_payroll_inputs',
  'payroll:edit': 'edit_payroll_inputs',
  'payroll:export': 'export_payroll',
  'loans:view': 'view_payroll_inputs',
  'loans:create': 'edit_payroll_inputs',
  'loans:edit': 'edit_payroll_inputs',
  'leaves:view': 'view_leave',
  'leaves:edit': 'approve_leave',
  'holidays:edit': 'manage_holidays',
  'attendance:approve_flagged': 'approve_flagged_attendance',
  'live:view': 'view_live',
  'audit_logs:view': 'view_audit_logs',
}

export function hasCodename(user: AuthUser | null | undefined, codename: string): boolean {
  if (!user) return false
  if ((user.role || '').toLowerCase() === 'super_admin') return true
  if (Array.isArray(user.permissions)) {
    return user.permissions.includes(codename)
  }
  return false
}

export function getUserPermissions(user: AuthUser | null | undefined): AdminPermissions {
  if (!user || Array.isArray(user.permissions)) return {}
  return user.permissions || {}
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
  return (role || '').toLowerCase() !== 'super_admin'
}

export function getAllowedBranchIds(user: AuthUser | null | undefined): number[] | null {
  if (!user) return []
  if ((user.role || '').toLowerCase() === 'super_admin') return null
  const allowed = user.allowed_branch_ids
  if (allowed && allowed.length > 0) return allowed
  if (user.branch_id) return [user.branch_id]
  return []
}

export function isBranchAllowed(user: AuthUser | null | undefined, branchId: number | null | undefined): boolean {
  if (!user) return false
  const allowed = getAllowedBranchIds(user)
  if (allowed === null) return true
  if (branchId === null || branchId === undefined) return false
  return allowed.includes(Number(branchId))
}

export function getEffectiveBranches<T extends { id: number; name: string }>(
  user: AuthUser | null | undefined,
  allBranches: T[]
): T[] {
  if (!user) return []
  const allowed = getAllowedBranchIds(user)
  if (allowed === null) return allBranches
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
  if (role === 'super_admin') return true

  if (context?.branch_id !== undefined && !isBranchAllowed(user, context.branch_id)) {
    return false
  }

  const act = action.toLowerCase()
  let res = resource.toLowerCase()
  if (res === 'dashboard') res = 'operations'
  if (res === 'branches' || res === 'masters') res = 'categories'

  const codename = RESOURCE_ACTION_TO_CODENAME[`${res}:${act}`]
  if (codename && Array.isArray(user.permissions)) {
    return user.permissions.includes(codename)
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
        description: 'Designate a new primary Super Admin (your account will be demoted to Branch Admin).',
      },
      {
        value: 'branch_admin',
        label: 'Branch Admin',
        description: 'Scoped administrative access for assigned branches & categories.',
      },
      {
        value: 'operator',
        label: 'Operator',
        description: 'Scoped shift & operations management for assigned branches.',
      },
      {
        value: 'payroll_manager',
        label: 'Payroll Manager',
        description: 'Scoped payroll inputs, processing, verification, and sensitive KYC access.',
      },
      {
        value: 'viewer',
        label: 'Viewer',
        description: 'Scoped read-only and export access (sensitive KYC stripped).',
      },
    ]
  }

  if (role === 'branch_admin') {
    return [
      {
        value: 'branch_admin',
        label: 'Branch Admin',
        description: 'Scoped administrative access for assigned branches.',
      },
      {
        value: 'operator',
        label: 'Operator',
        description: 'Scoped shift & operations management for assigned branches.',
      },
      {
        value: 'payroll_manager',
        label: 'Payroll Manager',
        description: 'Scoped payroll access for assigned branches.',
      },
      {
        value: 'viewer',
        label: 'Viewer',
        description: 'Scoped read-only access for assigned branches.',
      },
    ]
  }

  return []
}
