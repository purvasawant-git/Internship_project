import { useState, useEffect, useMemo, useCallback } from 'react'
import { apiClient } from '../api/client'
import { useParams, useNavigate } from 'react-router-dom'
import { useToast } from '../components/common/Toast'
import { TablePagination } from '../components/common/TablePagination'
import { useAuth } from '../auth/AuthContext'
import { can, getAllowedBranchIds, getEffectiveBranches } from '../auth/rbac'
import { RideCategoryIcon, BranchCategoryIcon } from '../components/common/CategoryIcons'

export interface AllowanceItem {
  id: string
  name: string
  fromTime: string
  toTime: string
  amount: number
}

export interface RideCategoryItem {
  id: number
  name: string
  type: 'Corporate' | 'STR'
  branch_name: string
  reporting_from: string
  reporting_to: string
  working_hours_display: string
  allowances: AllowanceItem[]
  is_active: boolean
}

export interface BranchItem {
  id: number
  name: string
  is_active: boolean
}

// Parse working hours input (e.g. "9.5", "12", "24", "9 h 30 m", "24 hrs") into total minutes
export function parseWorkingHoursToMinutes(val: string | number): number {
  if (typeof val === 'number') {
    return Math.round(val * 60)
  }
  if (!val) return 0
  const s = String(val).trim()

  // Format 1: "9 h 30 m" or "9h 30m" or "24 h 00 m" or "24h"
  const hm = s.match(/^(\d+(?:\.\d+)?)\s*h(?:ours?)?(?:\s*(\d+(?:\.\d+)?)\s*m(?:in(?:ute)?s?)?)?$/i)
  if (hm) {
    const h = parseFloat(hm[1]) || 0
    const m = parseFloat(hm[2]) || 0
    return Math.round(h * 60 + m)
  }

  // Format 2: "9:30" or "24:00"
  const colon = s.match(/^(\d+):(\d{1,2})$/)
  if (colon) {
    const h = parseInt(colon[1], 10)
    const m = parseInt(colon[2], 10)
    return h * 60 + m
  }

  // Format 3: Raw numeric decimal or integer e.g. "9.5", "12", "24"
  const num = parseFloat(s)
  if (!isNaN(num) && num > 0) {
    return Math.round(num * 60)
  }

  return 0
}

// Format working hours into standard display string e.g. "9 h 30 m", "24 h 00 m"
export function formatWorkingHoursDisplay(totalMinutes: number): string {
  if (totalMinutes <= 0) return ''
  const h = Math.floor(totalMinutes / 60)
  const m = totalMinutes % 60
  return `${h} h ${m > 0 ? `${m} m` : '00 m'}`
}

// Auto-calculate Reporting To from manual Reporting From and manual Working Hours.
// Handles 24hr duty cycles and overnight wraps cleanly: (startMin + dutyMin) % 1440
export function calculateReportingTo(reportingFrom: string, workingHours: string | number): string {
  if (!reportingFrom) return ''
  const [fh, fm] = reportingFrom.split(':').map(Number)
  if (isNaN(fh) || isNaN(fm)) return ''

  const dutyMins = parseWorkingHoursToMinutes(workingHours)
  if (dutyMins <= 0) return ''

  const startMin = fh * 60 + fm
  const endMin = (startMin + dutyMins) % 1440
  const endH = Math.floor(endMin / 60)
  const endM = endMin % 60
  return `${String(endH).padStart(2, '0')}:${String(endM).padStart(2, '0')}`
}

export default function CategoriesManager() {
  const { type } = useParams<{ type?: string }>()
  const navigate = useNavigate()
  const { showToast } = useToast()
  const { user } = useAuth()
  const canEditCategories = can(user, 'edit', 'categories')
  const canExportCategories = can(user, 'export', 'categories')
  const isBranchScoped = user?.role === 'branch_admin' || user?.role === 'branch_operator'

  // If a branch admin attempts to access branch depot management, redirect to ride categories
  useEffect(() => {
    if (isBranchScoped && (type === 'branches' || !type)) {
      navigate('/categories/rides', { replace: true })
    }
  }, [isBranchScoped, type, navigate])

  // Active Category Kind: 'branches' | 'rides'
  const activeKind: 'branches' | 'rides' =
    isBranchScoped || type === 'rides' || type === 'ride' ? 'rides' : 'branches'

  // Loading & Data State
  const [loading, setLoading] = useState(false)
  const [branches, setBranches] = useState<BranchItem[]>([])
  const [rideCategories, setRideCategories] = useState<RideCategoryItem[]>([])

  const loadData = useCallback(async () => {
    setLoading(true)
    try {
      const [bRes, cRes] = await Promise.allSettled([
        apiClient.get<BranchItem[]>('/v1/admin/branches'),
        apiClient.get<RideCategoryItem[]>('/v1/admin/categories')
      ])
      if (bRes.status === 'fulfilled' && Array.isArray(bRes.value.data)) {
        setBranches(bRes.value.data)
      }
      if (cRes.status === 'fulfilled' && Array.isArray(cRes.value.data)) {
        setRideCategories(cRes.value.data)
      }
    } catch {
      // Fallback
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadData()
  }, [loadData])

  // Filtering & Pagination
  const [search, setSearch] = useState('')
  const [tab, setTab] = useState<'all' | 'active' | 'inactive'>('all')
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(25)

  // ─── Add Modal State ────────────────────────────────────────────────────────
  const [showAddModal, setShowAddModal] = useState(false)
  const [addCardStep, setAddCardStep] = useState<1 | 2>(1)
  const [formType, setFormType] = useState<'Corporate' | 'STR'>('Corporate')
  const [formBranch, setFormBranch] = useState('AHMEDABAD')
  const [formCategoryName, setFormCategoryName] = useState('Corporate')
  const [formStrClient, setFormStrClient] = useState('')
  const [formReportingFrom, setFormReportingFrom] = useState('')
  const [formWorkingHours, setFormWorkingHours] = useState('9.5')
  const [formAllowances, setFormAllowances] = useState<AllowanceItem[]>([
    { id: '1', name: 'Dinner', fromTime: '21:00', toTime: '23:00', amount: 150 }
  ])

  // ─── Edit Modal State ───────────────────────────────────────────────────────
  const [editingCategory, setEditingCategory] = useState<RideCategoryItem | null>(null)
  const [editCategoryName, setEditCategoryName] = useState('')
  const [editStrClient, setEditStrClient] = useState('')
  const [editReportingFrom, setEditReportingFrom] = useState('')
  const [editWorkingHours, setEditWorkingHours] = useState('')
  const [editAllowances, setEditAllowances] = useState<AllowanceItem[]>([])

  // Branch Modal State (for Branches tab)
  const [showBranchModal, setShowBranchModal] = useState(false)
  const [branchInputName, setBranchInputName] = useState('')

  // Live Auto-calculated Reporting To & Duty Minutes
  const addCalculatedReportingTo = useMemo(() => {
    return calculateReportingTo(formReportingFrom, formWorkingHours)
  }, [formReportingFrom, formWorkingHours])

  const editCalculatedReportingTo = useMemo(() => {
    return calculateReportingTo(editReportingFrom, editWorkingHours)
  }, [editReportingFrom, editWorkingHours])

  const addDutyMinutes = useMemo(() => {
    return parseWorkingHoursToMinutes(formWorkingHours)
  }, [formWorkingHours])

  const editDutyMinutes = useMemo(() => {
    return parseWorkingHoursToMinutes(editWorkingHours)
  }, [editWorkingHours])

  // Effective branches allowed for current user
  const effectiveBranches = useMemo(() => {
    return getEffectiveBranches(user, branches)
  }, [user, branches])

  const allowedBranchIds = useMemo(() => {
    return getAllowedBranchIds(user)
  }, [user])

  // Filtered ride categories (scoped by admin's allowed branches if restricted)
  const filteredRides = useMemo(() => {
    return rideCategories.filter((item) => {
      if (allowedBranchIds !== null) {
        const matchBranch = branches.find((b) => b.name.toUpperCase() === item.branch_name.toUpperCase())
        const itemBranchId = (item as any).branch_id || (matchBranch ? matchBranch.id : null)
        if (itemBranchId && !allowedBranchIds.includes(itemBranchId)) {
          return false
        }
      }
      if (tab === 'active' && !item.is_active) return false
      if (tab === 'inactive' && item.is_active) return false
      if (search) {
        const query = search.toLowerCase()
        const matchesName = item.name.toLowerCase().includes(query)
        const matchesBranch = item.branch_name.toLowerCase().includes(query)
        const matchesType = item.type.toLowerCase().includes(query)
        if (!matchesName && !matchesBranch && !matchesType) return false
      }
      return true
    })
  }, [rideCategories, tab, search, allowedBranchIds, branches])

  // Filtered branches
  const filteredBranches = useMemo(() => {
    return branches.filter((item) => {
      if (allowedBranchIds !== null && !allowedBranchIds.includes(item.id)) {
        return false
      }
      if (tab === 'active' && !item.is_active) return false
      if (tab === 'inactive' && item.is_active) return false
      if (search && !item.name.toLowerCase().includes(search.toLowerCase())) return false
      return true
    })
  }, [branches, tab, search, allowedBranchIds])

  const currentListLength = activeKind === 'rides' ? filteredRides.length : filteredBranches.length
  
  const paginatedRides = useMemo(() => {
    return filteredRides.slice((page - 1) * pageSize, page * pageSize)
  }, [filteredRides, page, pageSize])

  const paginatedBranches = useMemo(() => {
    return filteredBranches.slice((page - 1) * pageSize, page * pageSize)
  }, [filteredBranches, page, pageSize])

  // ─── Add Category Handlers ──────────────────────────────────────────────────
  const handleOpenAddModal = () => {
    if (activeKind === 'branches') {
      setBranchInputName('')
      setShowBranchModal(true)
      return
    }
    setAddCardStep(1)
    setFormType('Corporate')
    const defaultBranch =
      effectiveBranches[0]?.name || (branches[0]?.name || 'AHMEDABAD')
    setFormBranch(defaultBranch)
    setFormCategoryName('Corporate')
    setFormStrClient('')
    setFormReportingFrom('')
    setFormWorkingHours('9.5')
    setFormAllowances([
      { id: '1', name: 'Dinner', fromTime: '21:00', toTime: '23:00', amount: 150 }
    ])
    setShowAddModal(true)
  }

  const handleAddAllowanceRow = () => {
    setFormAllowances((prev) => [
      ...prev,
      { id: Date.now().toString(), name: '', fromTime: '', toTime: '', amount: 0 },
    ])
  }

  const handleUpdateAllowance = (id: string, field: keyof AllowanceItem, value: any) => {
    setFormAllowances((prev) =>
      prev.map((a) => (a.id === id ? { ...a, [field]: value } : a))
    )
  }

  const handleRemoveAllowance = (id: string) => {
    setFormAllowances((prev) => prev.filter((a) => a.id !== id))
  }

  const handleCreateCategorySubmit = async (e: React.FormEvent) => {
    e.preventDefault()

    let finalName = ''
    let reportingFrom = '—'
    let reportingTo = '—'
    let workingHours = ''

    if (formType === 'Corporate') {
      finalName = formCategoryName.trim() || 'Corporate'
      const dutyMins = parseWorkingHoursToMinutes(formWorkingHours || '9.5')
      workingHours = formatWorkingHoursDisplay(dutyMins) || (formWorkingHours.trim() ? `${formWorkingHours} hrs` : '9 h 30 m')
    } else {
      const client = formStrClient.trim()
      if (!client) {
        showToast('Please enter the client name for STR category', 'error')
        return
      }
      finalName = `STR- ${client}`
      reportingFrom = formReportingFrom || '09:00'
      const dutyMins = parseWorkingHoursToMinutes(formWorkingHours || '9.5')
      workingHours = formatWorkingHoursDisplay(dutyMins) || '9 h 30 m'
      reportingTo = addCalculatedReportingTo || calculateReportingTo(reportingFrom, formWorkingHours) || '18:30'
    }

    const selectedBranch = branches.find((b) => b.name === formBranch)
    if (!selectedBranch) {
      showToast('Please select a valid branch. If no branches exist yet, create a branch first.', 'error')
      return
    }

    const validAllowances = formAllowances.filter((a) => a.name.trim() !== '')

    try {
      const res = await apiClient.post<RideCategoryItem>('/v1/admin/categories', {
        name: finalName,
        type: formType,
        branch_id: selectedBranch.id,
        reporting_from: formType === 'STR' ? reportingFrom : null,
        reporting_to: formType === 'STR' ? reportingTo : null,
        working_hours_display: workingHours,
        allowances: validAllowances,
      })
      setRideCategories((prev) => [res.data, ...prev])
      showToast(`Ride Category "${finalName}" created!`, 'success')
      setShowAddModal(false)
      loadData()
    } catch (err: any) {
      showToast(err.response?.data?.detail || 'Failed to create category', 'error')
    }
  }

  // ─── Edit Category Handlers ─────────────────────────────────────────────────
  const handleOpenEditModal = (cat: RideCategoryItem) => {
    setEditingCategory(cat)
    if (cat.type === 'STR') {
      const strippedClient = cat.name.replace(/^STR-\s*/i, '')
      setEditStrClient(strippedClient)
      setEditCategoryName(cat.name)
      setEditReportingFrom(cat.reporting_from === '—' ? '09:00' : (cat.reporting_from || '09:00'))
      setEditWorkingHours(cat.working_hours_display || '9 h 30 m')
    } else {
      setEditCategoryName(cat.name)
      setEditStrClient('')
      setEditReportingFrom('')
      setEditWorkingHours(cat.working_hours_display || '9.5')
    }
    setEditAllowances([...cat.allowances])
  }

  const handleAddEditAllowanceRow = () => {
    setEditAllowances((prev) => [
      ...prev,
      { id: Date.now().toString(), name: '', fromTime: '', toTime: '', amount: 0 },
    ])
  }

  const handleUpdateEditAllowance = (id: string, field: keyof AllowanceItem, value: any) => {
    setEditAllowances((prev) =>
      prev.map((a) => (a.id === id ? { ...a, [field]: value } : a))
    )
  }

  const handleRemoveEditAllowance = (id: string) => {
    setEditAllowances((prev) => prev.filter((a) => a.id !== id))
  }

  const handleSaveEditSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!editingCategory) return

    let finalName = editingCategory.name
    let reportingFrom = '—'
    let reportingTo = '—'
    let workingHours = ''

    if (editingCategory.type === 'Corporate') {
      finalName = editCategoryName.trim() || 'Corporate'
      const dutyMins = parseWorkingHoursToMinutes(editWorkingHours)
      workingHours = dutyMins > 0 ? formatWorkingHoursDisplay(dutyMins) : (editWorkingHours.trim() || editingCategory.working_hours_display)
    } else {
      const client = editStrClient.trim()
      if (!client) {
        showToast('Please enter the client name for STR category', 'error')
        return
      }
      finalName = `STR- ${client}`
      reportingFrom = editReportingFrom || '09:00'
      const dutyMins = parseWorkingHoursToMinutes(editWorkingHours || '9.5')
      workingHours = formatWorkingHoursDisplay(dutyMins) || editingCategory.working_hours_display || '9 h 30 m'
      reportingTo = editCalculatedReportingTo || calculateReportingTo(reportingFrom, editWorkingHours) || '18:30'
    }

    const validAllowances = editAllowances.filter((a) => a.name.trim() !== '')
    try {
      const res = await apiClient.put<RideCategoryItem>(`/v1/admin/categories/${editingCategory.id}`, {
        name: finalName,
        reporting_from: editingCategory.type === 'STR' ? reportingFrom : null,
        reporting_to: editingCategory.type === 'STR' ? reportingTo : null,
        working_hours_display: workingHours,
        allowances: validAllowances,
      })
      setRideCategories((prev) =>
        prev.map((c) => (c.id === editingCategory.id ? res.data : c))
      )
      showToast(`Category "${finalName}" updated!`, 'success')
      setEditingCategory(null)
    } catch (err: any) {
      showToast(err.response?.data?.detail || 'Failed to update category', 'error')
    }
  }

  // Toggle active/inactive
  const handleToggleActive = async (cat: RideCategoryItem) => {
    const nextStatus = !cat.is_active
    if (cat.is_active) {
      const confirmed = window.confirm(
        `Are you sure you want to deactivate category "${cat.name}"?\n\nDeactivating this category will automatically deactivate all drivers assigned to it and revoke their mobile app sessions.`
      )
      if (!confirmed) return
    }
    try {
      await apiClient.put(`/v1/admin/categories/${cat.id}`, { is_active: nextStatus })
      setRideCategories((prev) =>
        prev.map((c) => (c.id === cat.id ? { ...c, is_active: nextStatus } : c))
      )
      showToast(
        `Category "${cat.name}" ${nextStatus ? 'activated' : 'deactivated'}!`,
        'success'
      )
      loadData()
    } catch (err: any) {
      showToast(err.response?.data?.detail || 'Failed to update category status', 'error')
    }
  }

  // Toggle branch active
  const handleToggleBranchActive = async (branch: BranchItem) => {
    const nextStatus = !branch.is_active
    if (branch.is_active) {
      const confirmed = window.confirm(
        `Are you sure you want to deactivate branch "${branch.name}"?\n\nDeactivating this branch will automatically deactivate all ride categories and drivers assigned to it, and revoke their mobile app sessions.`
      )
      if (!confirmed) return
    } else {
      const confirmed = window.confirm(
        `Activating branch "${branch.name}" will also restore the categories and drivers that were deactivated with it.`
      )
      if (!confirmed) return
    }
    try {
      const res = await apiClient.put(`/v1/admin/branches/${branch.id}`, { is_active: nextStatus })
      setBranches((prev) =>
        prev.map((b) => (b.id === branch.id ? { ...b, is_active: nextStatus } : b))
      )
      const rc = res.data?.restored_categories ?? 0
      const rd = res.data?.restored_drivers ?? 0
      const restoreNote = nextStatus && (rc > 0 || rd > 0)
        ? ` Restored ${rc} categories and ${rd} drivers.`
        : ''
      showToast(
        `Branch "${branch.name}" ${nextStatus ? 'activated' : 'deactivated'}!${restoreNote}`,
        'success'
      )
      loadData()
    } catch (err: any) {
      showToast(err.response?.data?.detail || 'Failed to update branch status', 'error')
    }
  }

  // Create branch submit
  const handleCreateBranchSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    const clean = branchInputName.trim().toUpperCase()
    if (!clean) return
    try {
      const res = await apiClient.post<BranchItem>('/v1/admin/branches', { name: clean })
      setBranches((prev) => [...prev, res.data])
      showToast(`Branch "${clean}" created!`, 'success')
      setShowBranchModal(false)
      loadData()
    } catch (err: any) {
      showToast(err.response?.data?.detail || 'Failed to create branch', 'error')
    }
  }

  // Export CSV
  const handleExport = () => {
    if (activeKind === 'rides') {
      const headers = ['Category ID', 'Category Name', 'Type', 'Branch', 'Reporting', 'Working Hours', 'Allowances', 'Status']
      const rows = filteredRides.map((r) => [
        r.id,
        `"${r.name.replace(/"/g, '""')}"`,
        r.type,
        r.branch_name,
        `${r.reporting_from} - ${r.reporting_to}`,
        r.working_hours_display,
        `"${(Array.isArray(r.allowances) ? r.allowances.map((a) => `${a.name} ₹${a.amount}`) : r.allowances && typeof r.allowances === 'object' ? Object.entries(r.allowances).map(([k, v]) => `${k} ₹${v}`) : []).join(', ')}"`,
        r.is_active ? 'Active' : 'Inactive',
      ])
      const csvContent = [headers.join(','), ...rows.map((r) => r.join(','))].join('\n')
      const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `ride_categories_${new Date().toISOString().slice(0, 10)}.csv`
      a.click()
      URL.revokeObjectURL(url)
    } else {
      const headers = ['Branch ID', 'Branch Name', 'Status']
      const rows = filteredBranches.map((b) => [
        b.id,
        `"${b.name.replace(/"/g, '""')}"`,
        b.is_active ? 'Active' : 'Inactive',
      ])
      const csvContent = [headers.join(','), ...rows.map((r) => r.join(','))].join('\n')
      const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `branches_${new Date().toISOString().slice(0, 10)}.csv`
      a.click()
      URL.revokeObjectURL(url)
    }
  }

  return (
    <div className="flex-1 flex flex-col min-h-[calc(100vh-4rem)] bg-slate-50">
      {/* ── Top Controls / Filters Bar ─── */}
      <div className="bg-white border-b border-slate-200 px-4 sm:px-6 pt-3 pb-4 flex flex-col gap-3 relative z-20">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-slate-100 pb-2">
          <div className="flex items-center gap-2.5">
            <span className="text-sm font-bold text-slate-900 tracking-tight">
              {activeKind === 'branches' ? 'Branch Depots' : 'Ride Categories'}
            </span>
            <span className="text-xs bg-slate-100 text-slate-700 px-2.5 py-0.5 rounded-full font-semibold border border-slate-200">
              {currentListLength} total
            </span>
          </div>

          <div className="flex items-center gap-2.5 self-end sm:self-auto">
            {canExportCategories && (
              <button
                type="button"
                onClick={handleExport}
                title="Export to CSV"
                className="border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 text-xs px-3.5 py-2 rounded-lg shadow-2xs transition-colors flex items-center gap-1.5 cursor-pointer font-medium"
              >
                <span className="material-symbols-outlined text-[16px]">download</span>
                <span>Export</span>
              </button>
            )}

            <button
              type="button"
              onClick={() => {
                loadData()
                showToast('Refreshed', 'info')
              }}
              title="Refresh list"
              className="p-2 text-slate-600 hover:text-slate-900 bg-white hover:bg-slate-50 border border-slate-200 rounded-lg shadow-2xs transition-colors flex items-center justify-center cursor-pointer"
            >
              <span className={`material-symbols-outlined text-[18px] ${loading ? 'animate-spin' : ''}`}>refresh</span>
            </button>

            {canEditCategories && (
              <button
                type="button"
                onClick={handleOpenAddModal}
                className="px-4 py-2 text-xs font-semibold text-white bg-[#bb0017] hover:bg-[#a00014] rounded-lg shadow-xs transition-all flex items-center gap-1.5 cursor-pointer"
              >
                <span className="material-symbols-outlined text-[18px]">add</span>
                <span>{activeKind === 'branches' ? 'Add Branch' : 'Add Category'}</span>
              </button>
            )}
          </div>
        </div>

        {/* Row 2: Search & Status Filter */}
        <div className="grid grid-cols-1 sm:grid-cols-12 gap-3 pt-1">
          <div className="sm:col-span-8 relative">
            <span className="material-symbols-outlined absolute left-3 top-1/2 -translate-y-1/2 text-[18px] text-slate-400 pointer-events-none">
              search
            </span>
            <input
              type="text"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value)
                setPage(1)
              }}
              placeholder={
                activeKind === 'branches'
                  ? 'Search branch depots...'
                  : 'Search ride categories...'
              }
              className="w-full pl-9 pr-9 py-2.5 text-xs rounded-xl focus:outline-none placeholder-slate-400 text-slate-800 transition-colors border border-transparent bg-slate-100/70 hover:bg-slate-100 focus:ring-1 focus:ring-slate-800 focus:bg-white"
            />
            {search && (
              <button
                type="button"
                onClick={() => setSearch('')}
                className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 p-0.5 cursor-pointer"
              >
                <span className="material-symbols-outlined text-[16px]">close</span>
              </button>
            )}
          </div>

          <div className="sm:col-span-4 relative">
            <select
              value={tab}
              onChange={(e) => {
                setTab(e.target.value as typeof tab)
                setPage(1)
              }}
              className="w-full px-4 pr-9 py-2.5 text-xs rounded-xl focus:outline-none text-slate-800 appearance-none transition-colors border border-transparent bg-slate-100/70 hover:bg-slate-100 cursor-pointer focus:ring-1 focus:ring-slate-800 focus:bg-white font-medium"
            >
              <option value="all">All Statuses ({currentListLength})</option>
              <option value="active">Active Only</option>
              <option value="inactive">Inactive Only</option>
            </select>
            <span className="material-symbols-outlined absolute right-3 top-1/2 -translate-y-1/2 text-[18px] text-slate-400 pointer-events-none">
              expand_more
            </span>
          </div>
        </div>
      </div>

      {/* ── Main Table ─── */}
      <div className="flex-1 flex flex-col bg-white min-h-[460px]">
        <div className="flex-1 overflow-auto">
          {activeKind === 'rides' ? (
            <table className="w-full text-left border-collapse min-w-[850px]">
              <thead>
                <tr className="bg-slate-50 border-b border-slate-200 text-[11px] font-semibold text-slate-500 uppercase tracking-wider sticky top-0 z-10">
                  <th title="Row serial number" className="py-3 px-6 w-14">#</th>
                  <th title="Ride category name (Corporate or STR- Client)" className="py-3 px-6">CATEGORY NAME</th>
                  <th title="Category type: Corporate or STR (Short Term Rental)" className="py-3 px-6">TYPE</th>
                  <th title="Depot / branch this category belongs to" className="py-3 px-6">BRANCH</th>
                  <th title="Scheduled reporting window (for STR categories)" className="py-3 px-6">REPORTING</th>
                  <th title="Standard daily duty hours" className="py-3 px-6">WORKING HOURS</th>
                  <th title="Configured duty / overtime allowances" className="py-3 px-6">ALLOWANCES</th>
                  <th title="Active or Inactive category status" className="py-3 px-6">STATUS</th>
                  <th title="Edit or activate/deactivate category" className="py-3 px-6 text-right sticky right-0 bg-slate-50 z-20 shadow-[-4px_0_8px_rgba(0,0,0,0.04)]">
                    ACTIONS
                  </th>
                </tr>
              </thead>
              <tbody className="text-xs divide-y divide-slate-100">
                {loading ? (
                  <tr>
                    <td colSpan={9} className="py-14 text-center text-slate-400">
                      <div className="flex flex-col items-center justify-center gap-2">
                        <span className="material-symbols-outlined text-2xl animate-spin text-slate-500">progress_activity</span>
                        <p className="text-xs font-semibold text-slate-600">Loading categories...</p>
                      </div>
                    </td>
                  </tr>
                ) : paginatedRides.length === 0 ? (
                  <tr>
                    <td colSpan={9} className="py-14 text-center text-slate-400">
                      <p className="text-sm font-semibold text-slate-600">No ride categories yet</p>
                      <p className="text-xs text-slate-400 mt-1">
                        Click <span className="font-semibold text-slate-700">+ Add Category</span> above to create your first category.
                      </p>
                    </td>
                  </tr>
                ) : (
                  paginatedRides.map((item, idx) => (
                    <tr key={item.id} className="group hover:bg-slate-50/80 transition-colors">
                      <td className="py-3.5 px-6 font-mono text-slate-400 text-[11px]">
                        {(page - 1) * pageSize + idx + 1}
                      </td>

                      <td className="py-3.5 px-6">
                        <div className="flex items-center gap-2">
                          <RideCategoryIcon className="w-4 h-4 text-slate-500 shrink-0" />
                          <span className="font-bold text-slate-900">{item.name}</span>
                        </div>
                      </td>

                      <td className="py-3.5 px-6">
                        <span
                          className={`inline-flex items-center px-2 py-0.5 rounded text-[11px] font-bold ${
                            item.type === 'Corporate'
                              ? 'bg-purple-50 text-purple-700 border border-purple-200/60'
                              : 'bg-blue-50 text-blue-700 border border-blue-200/60'
                          }`}
                        >
                          {item.type}
                        </span>
                      </td>

                      <td className="py-3.5 px-6">
                        <span className="inline-flex items-center gap-1 text-slate-700 font-semibold bg-slate-100 px-2 py-0.5 rounded text-[11px]">
                          {item.branch_name}
                        </span>
                      </td>

                      <td className="py-3.5 px-6 font-medium text-slate-700">
                        {item.reporting_from && item.reporting_to && item.reporting_from !== '—' ? (
                          <span className="font-mono text-slate-800 font-medium">
                            {item.reporting_from} – {item.reporting_to}
                          </span>
                        ) : (
                          <span className="text-slate-400 italic">—</span>
                        )}
                      </td>

                      <td className="py-3.5 px-6 font-semibold text-slate-900">
                        {item.working_hours_display || '—'}
                      </td>

                      <td className="py-3.5 px-6">
                        {item.allowances && item.allowances.length > 0 ? (
                          <div className="flex flex-wrap gap-1.5 max-w-xs">
                            {item.allowances.map((a) => (
                              <span
                                key={a.id}
                                className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] font-medium bg-slate-100 text-slate-800 border border-slate-200"
                              >
                                <span>{a.name}</span>
                                <span className="font-bold">₹{a.amount}</span>
                              </span>
                            ))}
                          </div>
                        ) : (
                          <span className="text-slate-400 text-[11px]">—</span>
                        )}
                      </td>

                      <td className="py-3.5 px-6">
                        {item.is_active ? (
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

                      <td className="py-3.5 px-6 text-right sticky right-0 bg-white group-hover:bg-slate-50 transition-colors z-10 shadow-[-4px_0_8px_rgba(0,0,0,0.04)]">
                        <div className="inline-flex items-center gap-2 justify-end">
                          <button
                            type="button"
                            onClick={() => handleOpenEditModal(item)}
                            className="inline-flex items-center gap-1 text-xs font-semibold px-3 py-1 rounded-md border border-slate-300 text-slate-700 hover:bg-slate-100 transition-colors cursor-pointer"
                          >
                            <span>Edit</span>
                          </button>

                          <button
                            type="button"
                            onClick={() => handleToggleActive(item)}
                            className={`text-xs font-semibold px-2.5 py-1 rounded-md border transition-colors cursor-pointer ${
                              item.is_active
                                ? 'text-rose-600 hover:text-rose-800 hover:bg-rose-50 border-rose-200'
                                : 'text-emerald-600 hover:text-emerald-800 hover:bg-emerald-50 border-emerald-200'
                            }`}
                          >
                            {item.is_active ? 'Deactivate' : 'Activate'}
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          ) : (
            /* ── Branches Table ── */
            <table className="w-full text-left border-collapse min-w-[750px]">
              <thead>
                <tr className="bg-slate-50 border-b border-slate-200 text-[11px] font-semibold text-slate-500 uppercase tracking-wider sticky top-0 z-10">
                  <th title="Row serial number" className="py-3 px-6 w-16">#</th>
                  <th title="Branch / depot name (stored uppercase)" className="py-3 px-6">BRANCH NAME</th>
                  <th title="Active or Inactive branch status" className="py-3 px-6">STATUS</th>
                  <th title="Edit or activate/deactivate branch (cascades to categories & drivers)" className="py-3 px-6 text-right sticky right-0 bg-slate-50 z-20 shadow-[-4px_0_8px_rgba(0,0,0,0.04)]">
                    ACTIONS
                  </th>
                </tr>
              </thead>
              <tbody className="text-xs divide-y divide-slate-100">
                {paginatedBranches.map((item, idx) => (
                  <tr key={item.id} className="group hover:bg-slate-50/80 transition-colors">
                    <td className="py-3.5 px-6 font-mono text-slate-400 text-[11px]">
                      {(page - 1) * pageSize + idx + 1}
                    </td>
                    <td className="py-3.5 px-6 font-bold text-slate-900 flex items-center gap-2">
                      <BranchCategoryIcon className="w-4 h-4 text-slate-500 shrink-0" />
                      <span>{item.name}</span>
                    </td>
                    <td className="py-3.5 px-6">
                      {item.is_active ? (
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
                    <td className="py-3.5 px-6 text-right sticky right-0 bg-white group-hover:bg-slate-50 transition-colors z-10 shadow-[-4px_0_8px_rgba(0,0,0,0.04)]">
                      <button
                        type="button"
                        onClick={() => handleToggleBranchActive(item)}
                        className={`text-xs font-semibold px-2.5 py-1 rounded-md border transition-colors cursor-pointer ${
                          item.is_active
                            ? 'text-rose-600 hover:text-rose-800 hover:bg-rose-50 border-rose-200'
                            : 'text-emerald-600 hover:text-emerald-800 hover:bg-emerald-50 border-emerald-200'
                        }`}
                      >
                        {item.is_active ? 'Deactivate' : 'Activate'}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        {/* Pagination Footer */}
        <TablePagination
          page={page}
          pageSize={pageSize}
          total={currentListLength}
          itemLabel={activeKind === 'branches' ? 'branches' : 'categories'}
          onPageChange={(p) => setPage(p)}
          onPageSizeChange={(s) => {
            setPageSize(s)
            setPage(1)
          }}
        />
      </div>

      {/* ─────────────────────────────────────────────────────────────────────────
          ADD RIDE CATEGORY MODAL (Card 1: Choose Type -> Card 2: Configure Rules)
          Matches Lane 2 & Exact UI in Image 8 and Image 9
      ────────────────────────────────────────────────────────────────────────── */}
      {showAddModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-3 sm:p-4 overflow-y-auto animate-in fade-in duration-150">
          <div className="bg-white w-full max-w-xl rounded-2xl border border-slate-200 shadow-2xl overflow-hidden p-6 sm:p-7 flex flex-col gap-6 my-auto">
            
            {/* ── CARD 1: Choose the category type (Image 8) ── */}
            {addCardStep === 1 && (
              <>
                {/* Header */}
                <div className="flex items-start justify-between">
                  <div>
                    <h3 className="text-xl font-bold text-slate-900">Add Ride Category</h3>
                    <p className="text-xs text-slate-500 font-medium mt-0.5">
                      Card 1: Choose the category type
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => setShowAddModal(false)}
                    className="text-slate-400 hover:text-slate-600 p-1 rounded-lg transition-colors cursor-pointer"
                  >
                    <span className="material-symbols-outlined text-[20px]">close</span>
                  </button>
                </div>

                {/* Selection Cards */}
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  {/* Option 1: Corporate */}
                  <div
                    onClick={() => {
                      setFormType('Corporate')
                      setFormCategoryName('Corporate')
                      setFormReportingFrom('')
                      setFormWorkingHours('9.5')
                    }}
                    className={`cursor-pointer rounded-2xl p-4 sm:p-5 flex flex-col justify-between transition-all border-2 ${
                      formType === 'Corporate'
                        ? 'border-purple-600 bg-purple-50/20 shadow-xs'
                        : 'border-slate-200 hover:border-slate-300 bg-white'
                    }`}
                  >
                    <div>
                      <div className="flex items-center justify-between mb-2">
                        <span className="text-base font-bold text-slate-900">Corporate</span>
                        <div
                          className={`w-5 h-5 rounded-full border-2 flex items-center justify-center transition-colors ${
                            formType === 'Corporate'
                              ? 'border-purple-600'
                              : 'border-slate-300'
                          }`}
                        >
                          {formType === 'Corporate' && (
                            <span className="w-2.5 h-2.5 rounded-full bg-purple-600" />
                          )}
                        </div>
                      </div>
                      <p className="text-xs text-slate-500 leading-relaxed">
                        Fixed daily shift. Only total hours are entered. Reporting from/to timing is disabled.
                      </p>
                    </div>

                    <div className="mt-5">
                      <span className="inline-flex items-center px-2.5 py-1 rounded text-[11px] font-semibold bg-purple-100 text-purple-700">
                        Fixed Shift
                      </span>
                    </div>
                  </div>

                  {/* Option 2: STR */}
                  <div
                    onClick={() => {
                      setFormType('STR')
                      setFormStrClient('')
                      setFormReportingFrom('09:00')
                      setFormWorkingHours('9.5')
                    }}
                    className={`cursor-pointer rounded-2xl p-4 sm:p-5 flex flex-col justify-between transition-all border-2 ${
                      formType === 'STR'
                        ? 'border-purple-600 bg-purple-50/20 shadow-xs'
                        : 'border-slate-200 hover:border-slate-300 bg-white'
                    }`}
                  >
                    <div>
                      <div className="flex items-center justify-between mb-2">
                        <span className="text-base font-bold text-slate-900">STR (Short Term Rental)</span>
                        <div
                          className={`w-5 h-5 rounded-full border-2 flex items-center justify-center transition-colors ${
                            formType === 'STR'
                              ? 'border-purple-600'
                              : 'border-slate-300'
                          }`}
                        >
                          {formType === 'STR' && (
                            <span className="w-2.5 h-2.5 rounded-full bg-purple-600" />
                          )}
                        </div>
                      </div>
                      <p className="text-xs text-slate-500 leading-relaxed">
                        Custom client shift. Reporting from and to timings drive the auto-calculated working hours.
                      </p>
                    </div>

                    <div className="mt-5">
                      <span className="inline-flex items-center px-2.5 py-1 rounded text-[11px] font-semibold bg-blue-100 text-blue-700">
                        STR- Prefix Locked
                      </span>
                    </div>
                  </div>
                </div>

                {/* Footer Buttons */}
                <div className="flex items-center justify-end gap-3 pt-2">
                  <button
                    type="button"
                    onClick={() => setShowAddModal(false)}
                    className="px-5 py-2.5 text-xs font-semibold text-slate-600 hover:text-slate-900 border border-slate-200 rounded-xl transition-colors cursor-pointer"
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    onClick={() => setAddCardStep(2)}
                    className="px-6 py-2.5 text-xs font-bold text-white bg-[#0f172a] hover:bg-[#1e293b] rounded-xl shadow-xs transition-all cursor-pointer"
                  >
                    Continue
                  </button>
                </div>
              </>
            )}

            {/* ── CARD 2: Configure shift rules & allowances (Image 9) ── */}
            {addCardStep === 2 && (
              <>
                {/* Header */}
                <div className="flex items-start justify-between">
                  <div>
                    <h3 className="text-xl font-bold text-slate-900">Add Ride Category</h3>
                    <p className="text-xs text-slate-500 font-medium mt-0.5">
                      Card 2: Configure {formType} shift rules & allowances
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => setShowAddModal(false)}
                    className="text-slate-400 hover:text-slate-600 p-1 rounded-lg transition-colors cursor-pointer"
                  >
                    <span className="material-symbols-outlined text-[20px]">close</span>
                  </button>
                </div>

                {/* Type & Branch Control Bar */}
                <div className="bg-slate-50/80 border border-slate-200 rounded-xl p-3 sm:px-4 flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-medium text-slate-500">Type:</span>
                    <span
                      className={`inline-flex items-center px-3 py-1 rounded-full text-xs font-bold ${
                        formType === 'Corporate'
                          ? 'bg-purple-100 text-purple-700'
                          : 'bg-blue-100 text-blue-700'
                      }`}
                    >
                      {formType}
                    </span>
                  </div>

                  <div className="flex items-center gap-2.5">
                    <span className="text-xs font-medium text-slate-500">Branch</span>
                    {effectiveBranches.length === 1 ? (
                      <span className="px-3.5 py-1.5 text-xs font-bold text-slate-900 bg-white border border-slate-300 rounded-xl">
                        {effectiveBranches[0].name}
                      </span>
                    ) : (
                      <div className="relative">
                        <select
                          value={formBranch}
                          onChange={(e) => setFormBranch(e.target.value)}
                          className="px-3.5 py-1.5 text-xs font-bold text-slate-900 bg-white border border-slate-300 rounded-xl pr-8 focus:outline-none focus:ring-1 focus:ring-slate-900 appearance-none cursor-pointer"
                        >
                          {effectiveBranches.map((b) => (
                            <option key={b.id} value={b.name}>
                              {b.name}
                            </option>
                          ))}
                        </select>
                        <span className="material-symbols-outlined absolute right-2 top-1/2 -translate-y-1/2 text-[16px] text-slate-500 pointer-events-none">
                          expand_more
                        </span>
                      </div>
                    )}
                  </div>
                </div>

                <form onSubmit={handleCreateCategorySubmit} className="flex flex-col gap-5">
                  {/* Shift Inputs Grid: Clean spacing without label overlapping */}
                  <div className="grid grid-cols-1 sm:grid-cols-12 gap-3.5">
                    {/* Category Name */}
                    <div className="sm:col-span-4 flex flex-col">
                      <label className="text-xs font-semibold text-slate-700 mb-1.5 whitespace-nowrap">
                        Ride category name
                      </label>
                      {formType === 'Corporate' ? (
                        <input
                          type="text"
                          value={formCategoryName}
                          onChange={(e) => setFormCategoryName(e.target.value)}
                          placeholder="Corporate"
                          className="w-full px-3.5 py-2.5 text-xs font-semibold text-slate-900 border border-slate-300 rounded-xl focus:outline-none focus:ring-1 focus:ring-slate-900"
                          required
                        />
                      ) : (
                        <div className="flex rounded-xl border border-slate-300 overflow-hidden focus-within:ring-1 focus-within:ring-slate-900">
                          <span className="px-3 py-2.5 bg-slate-100 text-xs font-bold text-slate-700 border-r border-slate-300 flex items-center select-none shrink-0">
                            STR-
                          </span>
                          <input
                            type="text"
                            value={formStrClient}
                            onChange={(e) => setFormStrClient(e.target.value.toUpperCase())}
                            placeholder="e.g. EXXON"
                            className="w-full px-3 py-2.5 text-xs font-semibold text-slate-900 focus:outline-none placeholder:text-slate-400"
                            required
                          />
                        </div>
                      )}
                    </div>

                    {/* Reporting From (Manual) */}
                    <div className="sm:col-span-2 flex flex-col">
                      <label className="text-xs font-semibold text-slate-700 mb-1.5 whitespace-nowrap">
                        Reporting from
                      </label>
                      {formType === 'Corporate' ? (
                        <div className="w-full h-[38px] flex items-center justify-center text-xs text-slate-400 bg-slate-100/70 border border-slate-200 rounded-xl select-none font-medium">
                          —
                        </div>
                      ) : (
                        <div className="relative">
                          <input
                            type="time"
                            value={formReportingFrom}
                            onChange={(e) => setFormReportingFrom(e.target.value)}
                            className="w-full px-2.5 py-2 text-xs font-mono font-medium text-slate-900 border border-slate-300 rounded-xl focus:outline-none focus:ring-1 focus:ring-slate-900"
                            required
                          />
                        </div>
                      )}
                    </div>

                    {/* Total Working Hours (Manual) */}
                    <div className="sm:col-span-3 flex flex-col">
                      <label className="text-xs font-semibold text-slate-700 mb-1.5 whitespace-nowrap">
                        Total working hours
                      </label>
                      <div className="relative">
                        <input
                          type="text"
                          value={formWorkingHours}
                          onChange={(e) => setFormWorkingHours(e.target.value)}
                          placeholder="e.g. 9.5 or 24"
                          className="w-full px-3 py-2 text-xs font-bold text-slate-900 border border-slate-300 rounded-xl focus:outline-none focus:ring-1 focus:ring-slate-900"
                          required
                        />
                        {addDutyMinutes === 1440 && (
                          <span className="absolute right-2.5 top-1/2 -translate-y-1/2 text-[10px] font-bold px-1.5 py-0.5 bg-purple-100 text-purple-700 rounded border border-purple-200">
                            24h Duty
                          </span>
                        )}
                      </div>
                    </div>

                    {/* Reporting To (Auto-calculated) */}
                    <div className="sm:col-span-3 flex flex-col">
                      <label className="text-xs font-semibold text-slate-700 mb-1.5 whitespace-nowrap">
                        Reporting to
                      </label>
                      {formType === 'Corporate' ? (
                        <div className="w-full h-[38px] flex items-center justify-center text-xs text-slate-400 bg-slate-100/70 border border-slate-200 rounded-xl select-none font-medium">
                          —
                        </div>
                      ) : (
                        <div className="w-full h-[38px] px-3 text-xs font-mono font-bold text-slate-900 bg-slate-50 border border-slate-200 rounded-xl flex items-center justify-between">
                          <span className="flex items-center gap-1.5">
                            {addCalculatedReportingTo || '—'}
                            {addDutyMinutes === 1440 && (
                              <span className="text-[10px] text-purple-600 font-sans font-semibold">(24h cycle)</span>
                            )}
                          </span>
                          <span className="text-[10px] uppercase font-semibold text-slate-400">Auto-calc</span>
                        </div>
                      )}
                    </div>
                  </div>

                  {/* Allowances Container */}
                  <div className="border border-slate-200/90 rounded-2xl p-4 sm:p-5 bg-white min-h-[160px] flex flex-col">
                    <div className="flex items-center justify-between mb-3">
                      <div className="flex items-center gap-2">
                        <span className="text-xs font-bold text-slate-800">Allowances</span>
                        <span className="text-xs text-slate-400 font-medium">
                          ({formAllowances.length} configured)
                        </span>
                      </div>
                      <button
                        type="button"
                        onClick={handleAddAllowanceRow}
                        className="w-8 h-8 rounded-xl border border-slate-300 hover:bg-slate-50 flex items-center justify-center text-slate-700 transition-colors cursor-pointer"
                        title="Add allowance"
                      >
                        <span className="material-symbols-outlined text-[20px]">add</span>
                      </button>
                    </div>

                    {formAllowances.length === 0 ? (
                      <div className="flex-1 flex items-center justify-center text-slate-400 text-xs py-8">
                        No allowances added. Click + to add an allowance.
                      </div>
                    ) : (
                      <div className="overflow-x-auto">
                        <table className="w-full min-w-[560px] text-left text-xs">
                          <thead>
                            <tr className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider pb-2 border-b border-slate-100">
                              <th className="py-2 px-3 font-semibold text-slate-500 min-w-[170px]">NAME</th>
                              <th className="py-2 px-3 font-semibold text-slate-500 w-28">FROM</th>
                              <th className="py-2 px-3 font-semibold text-slate-500 w-28">TO</th>
                              <th className="py-2 px-3 font-semibold text-slate-500 w-28">AMOUNT (₹)</th>
                              <th className="py-2 px-2 w-10 text-center"></th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-100">
                            {formAllowances.map((allowance) => (
                              <tr key={allowance.id}>
                                <td className="py-2.5 px-3 min-w-[170px]">
                                  <input
                                    type="text"
                                    value={allowance.name}
                                    onChange={(e) =>
                                      handleUpdateAllowance(allowance.id, 'name', e.target.value)
                                    }
                                    placeholder="e.g. Dinner"
                                    className="w-full min-w-[150px] px-1 py-2 text-xs font-medium text-slate-900 bg-transparent border-0 border-b border-slate-300 rounded-none focus:outline-none focus:border-slate-900"
                                    required
                                  />
                                </td>
                                <td className="py-2.5 px-3 w-28">
                                  <input
                                    type="time"
                                    value={allowance.fromTime}
                                    onChange={(e) =>
                                      handleUpdateAllowance(allowance.id, 'fromTime', e.target.value)
                                    }
                                    className="w-full px-1 py-2 text-xs font-mono font-medium text-slate-900 bg-transparent border-0 border-b border-slate-300 rounded-none focus:outline-none focus:border-slate-900 cursor-pointer"
                                    required
                                  />
                                </td>
                                <td className="py-2.5 px-3">
                                  <input
                                    type="time"
                                    value={allowance.toTime}
                                    onChange={(e) =>
                                      handleUpdateAllowance(allowance.id, 'toTime', e.target.value)
                                    }
                                    className="w-full px-1 py-2 text-xs font-mono font-medium text-slate-900 bg-transparent border-0 border-b border-slate-300 rounded-none focus:outline-none focus:border-slate-900 cursor-pointer"
                                    required
                                  />
                                </td>
                                <td className="py-2.5 px-3 w-28">
                                  <div className="relative">
                                    <span className="absolute left-1 top-1/2 -translate-y-1/2 text-xs font-bold text-slate-500 pointer-events-none">
                                      ₹
                                    </span>
                                    <input
                                      type="number"
                                      min="0"
                                      value={allowance.amount || ''}
                                      onChange={(e) =>
                                        handleUpdateAllowance(
                                          allowance.id,
                                          'amount',
                                          parseFloat(e.target.value) || 0
                                        )
                                      }
                                      placeholder="150"
                                      className="w-full pl-5 pr-1 py-2 text-xs font-bold text-slate-900 bg-transparent border-0 border-b border-slate-300 rounded-none focus:outline-none focus:border-slate-900"
                                      required
                                    />
                                  </div>
                                </td>
                                <td className="py-2.5 px-2 text-center">
                                  <button
                                    type="button"
                                    onClick={() => handleRemoveAllowance(allowance.id)}
                                    className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition-colors cursor-pointer"
                                    title="Remove allowance"
                                  >
                                    <span className="material-symbols-outlined text-[18px]">close</span>
                                  </button>
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </div>

                  {/* Bottom Actions: Back on left, Cancel & Create on right */}
                  <div className="flex items-center justify-between pt-2">
                    <button
                      type="button"
                      onClick={() => setAddCardStep(1)}
                      className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-600 hover:text-slate-900 transition-colors cursor-pointer"
                    >
                      <span className="material-symbols-outlined text-[16px]">arrow_back</span>
                      <span>Back</span>
                    </button>

                    <div className="flex items-center gap-3">
                      <button
                        type="button"
                        onClick={() => setShowAddModal(false)}
                        className="px-5 py-2.5 text-xs font-semibold text-slate-600 hover:text-slate-900 border border-slate-200 rounded-xl transition-colors cursor-pointer"
                      >
                        Cancel
                      </button>
                      <button
                        type="submit"
                        className="px-6 py-2.5 text-xs font-bold text-white bg-[#0f172a] hover:bg-[#1e293b] rounded-xl shadow-xs transition-all cursor-pointer"
                      >
                        Create Category
                      </button>
                    </div>
                  </div>
                </form>
              </>
            )}

          </div>
        </div>
      )}

      {/* ─────────────────────────────────────────────────────────────────────────
          EDIT RIDE CATEGORY MODAL (Matches Lane 3)
      ────────────────────────────────────────────────────────────────────────── */}
      {editingCategory && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-3 sm:p-4 overflow-y-auto animate-in fade-in duration-150">
          <div className="bg-white w-full max-w-3xl rounded-2xl border border-slate-200 shadow-2xl overflow-hidden p-6 sm:p-7 flex flex-col gap-6 my-auto">
            {/* Top Bar: Title on left, locked Type & Branch on right */}
            <div className="flex items-start justify-between">
              <div>
                <h3 className="text-xl font-bold text-slate-900">Edit Ride Category</h3>
                <p className="text-xs text-slate-500 font-medium mt-0.5">
                  Configure {editingCategory.type} shift rules & allowances
                </p>
              </div>
              <button
                type="button"
                onClick={() => setEditingCategory(null)}
                className="text-slate-400 hover:text-slate-600 p-1 rounded-lg transition-colors cursor-pointer"
              >
                <span className="material-symbols-outlined text-[20px]">close</span>
              </button>
            </div>

            {/* Type & Branch Control Bar (Locked as per Lane 3) */}
            <div className="bg-slate-50/80 border border-slate-200 rounded-xl p-3 sm:px-4 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <span className="text-xs font-medium text-slate-500">Type:</span>
                <span
                  className={`inline-flex items-center px-3 py-1 rounded-full text-xs font-bold ${
                    editingCategory.type === 'Corporate'
                      ? 'bg-purple-100 text-purple-700'
                      : 'bg-blue-100 text-blue-700'
                  }`}
                >
                  {editingCategory.type}
                </span>
                <span className="text-[10px] text-slate-400 font-medium">(locked)</span>
              </div>

              <div className="flex items-center gap-2">
                <span className="text-xs font-medium text-slate-500">Branch:</span>
                <span className="px-3.5 py-1 text-xs font-bold text-slate-800 bg-white border border-slate-300 rounded-xl">
                  {editingCategory.branch_name}
                </span>
              </div>
            </div>

            <form onSubmit={handleSaveEditSubmit} className="flex flex-col gap-5">
              <div className="grid grid-cols-1 sm:grid-cols-12 gap-3.5">
                {/* 1. Category Name */}
                <div className="sm:col-span-4 flex flex-col">
                  <label className="text-xs font-semibold text-slate-700 mb-1.5 whitespace-nowrap">
                    Ride category name
                  </label>
                  {editingCategory.type === 'Corporate' ? (
                    <input
                      type="text"
                      value={editCategoryName}
                      onChange={(e) => setEditCategoryName(e.target.value)}
                      className="w-full px-3.5 py-2.5 text-xs font-semibold text-slate-900 border border-slate-300 rounded-xl focus:outline-none focus:ring-1 focus:ring-slate-900"
                      required
                    />
                  ) : (
                    <div className="flex rounded-xl border border-slate-300 overflow-hidden focus-within:ring-1 focus-within:ring-slate-900">
                      <span className="px-3 py-2.5 bg-slate-100 text-xs font-bold text-slate-700 border-r border-slate-300 flex items-center select-none shrink-0">
                        STR-
                      </span>
                      <input
                        type="text"
                        value={editStrClient}
                        onChange={(e) => setEditStrClient(e.target.value.toUpperCase())}
                        placeholder="e.g. EXXON"
                        className="w-full px-3.5 py-2.5 text-xs font-semibold text-slate-900 focus:outline-none"
                        required
                      />
                    </div>
                  )}
                </div>

                {/* 2. Reporting From (Manual) */}
                <div className="sm:col-span-3 flex flex-col">
                  <label className="text-xs font-semibold text-slate-700 mb-1.5 whitespace-nowrap">
                    Reporting from
                  </label>
                  {editingCategory.type === 'Corporate' ? (
                    <div className="w-full h-[38px] flex items-center justify-center text-xs text-slate-400 bg-slate-100/70 border border-slate-200 rounded-xl select-none font-medium">
                      —
                    </div>
                  ) : (
                    <div className="relative">
                      <input
                        type="time"
                        value={editReportingFrom}
                        onChange={(e) => setEditReportingFrom(e.target.value)}
                        className="w-full px-2.5 py-2 text-xs font-mono font-medium text-slate-900 border border-slate-300 rounded-xl focus:outline-none focus:ring-1 focus:ring-slate-900"
                        required
                      />
                    </div>
                  )}
                </div>

                {/* 3. Total Working Hours (Manual) */}
                <div className="sm:col-span-2 flex flex-col">
                  <label className="text-xs font-semibold text-slate-700 mb-1.5 whitespace-nowrap">
                    Total working hours
                  </label>
                  <div className="relative">
                    <input
                      type="text"
                      value={editWorkingHours}
                      onChange={(e) => setEditWorkingHours(e.target.value)}
                      placeholder="e.g. 9.5 or 24"
                      className="w-full px-3 py-2 text-xs font-bold text-slate-900 border border-slate-300 rounded-xl focus:outline-none focus:ring-1 focus:ring-slate-900"
                      required
                    />
                    {editDutyMinutes === 1440 && (
                      <span className="absolute right-2.5 top-1/2 -translate-y-1/2 text-[10px] font-bold px-1.5 py-0.5 bg-purple-100 text-purple-700 rounded border border-purple-200">
                        24h Duty
                      </span>
                    )}
                  </div>
                </div>

                {/* 4. Reporting To (Auto-calculated) */}
                <div className="sm:col-span-3 flex flex-col">
                  <label className="text-xs font-semibold text-slate-700 mb-1.5 whitespace-nowrap">
                    Reporting to
                  </label>
                  {editingCategory.type === 'Corporate' ? (
                    <div className="w-full h-[38px] flex items-center justify-center text-xs text-slate-400 bg-slate-100/70 border border-slate-200 rounded-xl select-none font-medium">
                      —
                    </div>
                  ) : (
                    <div className="w-full h-[38px] px-3 text-xs font-mono font-bold text-slate-900 bg-slate-50 border border-slate-200 rounded-xl flex items-center justify-between">
                      <span className="flex items-center gap-1.5">
                        {editCalculatedReportingTo || '—'}
                        {editDutyMinutes === 1440 && (
                          <span className="text-[10px] text-purple-600 font-sans font-semibold">(24h cycle)</span>
                        )}
                      </span>
                      <span className="text-[10px] uppercase font-semibold text-slate-400">Auto-calc</span>
                    </div>
                  )}
                </div>
              </div>

              {/* Allowances Section */}
              <div className="border border-slate-200/90 rounded-2xl p-4 sm:p-5 bg-white min-h-[160px] flex flex-col">
                <div className="flex items-center justify-between mb-3">
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-bold text-slate-800">Allowances</span>
                    <span className="text-xs text-slate-400 font-medium">
                      ({editAllowances.length} configured)
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={handleAddEditAllowanceRow}
                    className="w-8 h-8 rounded-xl border border-slate-300 hover:bg-slate-50 flex items-center justify-center text-slate-700 transition-colors cursor-pointer"
                    title="Add allowance"
                  >
                    <span className="material-symbols-outlined text-[20px]">add</span>
                  </button>
                </div>

                {editAllowances.length === 0 ? (
                  <div className="flex-1 flex items-center justify-center text-slate-400 text-xs py-8">
                    No allowances added. Click + to add an allowance.
                  </div>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider pb-2 border-b border-slate-100">
                          <th className="py-2 px-2.5 font-semibold text-slate-500">NAME</th>
                          <th className="py-2 px-2.5 font-semibold text-slate-500 w-32">FROM</th>
                          <th className="py-2 px-2.5 font-semibold text-slate-500 w-32">TO</th>
                          <th className="py-2 px-2.5 font-semibold text-slate-500 w-28">AMOUNT (₹)</th>
                          <th className="py-2 px-2 w-10 text-center"></th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {editAllowances.map((allowance) => (
                          <tr key={allowance.id}>
                            <td className="py-2.5 px-2.5">
                              <input
                                type="text"
                                value={allowance.name}
                                onChange={(e) =>
                                  handleUpdateEditAllowance(allowance.id, 'name', e.target.value)
                                }
                                placeholder="e.g. Dinner"
                                className="w-full px-1 py-2 text-xs font-medium text-slate-900 bg-transparent border-0 border-b border-slate-300 rounded-none focus:outline-none focus:border-slate-900"
                                required
                              />
                            </td>
                            <td className="py-2.5 px-2.5 w-32">
                              <input
                                type="time"
                                value={allowance.fromTime}
                                onChange={(e) =>
                                  handleUpdateEditAllowance(allowance.id, 'fromTime', e.target.value)
                                }
                                className="w-full px-1 py-2 text-xs font-mono font-medium text-slate-900 bg-transparent border-0 border-b border-slate-300 rounded-none focus:outline-none focus:border-slate-900 cursor-pointer"
                                required
                              />
                            </td>
                            <td className="py-2.5 px-2.5">
                              <input
                                type="time"
                                value={allowance.toTime}
                                onChange={(e) =>
                                  handleUpdateEditAllowance(allowance.id, 'toTime', e.target.value)
                                }
                                className="w-full px-1 py-2 text-xs font-mono font-medium text-slate-900 bg-transparent border-0 border-b border-slate-300 rounded-none focus:outline-none focus:border-slate-900 cursor-pointer"
                                required
                              />
                            </td>
                            <td className="py-2.5 px-2.5 w-28">
                              <div className="relative">
                                <span className="absolute left-1 top-1/2 -translate-y-1/2 text-xs font-bold text-slate-500 pointer-events-none">
                                  ₹
                                </span>
                                <input
                                  type="number"
                                  min="0"
                                  value={allowance.amount || ''}
                                  onChange={(e) =>
                                    handleUpdateEditAllowance(
                                      allowance.id,
                                      'amount',
                                      parseFloat(e.target.value) || 0
                                    )
                                  }
                                  placeholder="150"
                                  className="w-full pl-5 pr-1 py-2 text-xs font-bold text-slate-900 bg-transparent border-0 border-b border-slate-300 rounded-none focus:outline-none focus:border-slate-900"
                                  required
                                />
                              </div>
                            </td>
                            <td className="py-2.5 px-2 text-center">
                              <button
                                type="button"
                                onClick={() => handleRemoveEditAllowance(allowance.id)}
                                className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition-colors cursor-pointer"
                                title="Remove allowance"
                              >
                                <span className="material-symbols-outlined text-[18px]">close</span>
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>

              {/* Bottom Actions: Cancel & Save Changes */}
              <div className="flex items-center justify-end gap-3 pt-2">
                <button
                  type="button"
                  onClick={() => setEditingCategory(null)}
                  className="px-5 py-2.5 text-xs font-semibold text-slate-600 hover:text-slate-900 border border-slate-200 rounded-xl transition-colors cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="px-6 py-2.5 text-xs font-bold text-white bg-[#0f172a] hover:bg-[#1e293b] rounded-xl shadow-xs transition-all cursor-pointer"
                >
                  Save Changes
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ── Add Branch Modal ── */}
      {showBranchModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-3 sm:p-4 animate-in fade-in duration-150">
          <div className="bg-white w-full max-w-sm rounded-2xl border border-slate-200 shadow-2xl overflow-hidden p-6 flex flex-col gap-4">
            <h3 className="text-base font-bold text-slate-900">Add Branch Depot</h3>
            <form onSubmit={handleCreateBranchSubmit} className="flex flex-col gap-4">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Branch Name
                </label>
                <input
                  type="text"
                  autoFocus
                  value={branchInputName}
                  onChange={(e) => setBranchInputName(e.target.value)}
                  placeholder="e.g. MUMBAI CENTRAL"
                  className="w-full px-3 py-2 text-xs font-bold text-slate-900 uppercase border border-slate-300 rounded-lg focus:outline-none focus:ring-1 focus:ring-slate-900"
                  required
                />
              </div>

              <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
                <button
                  type="button"
                  onClick={() => setShowBranchModal(false)}
                  className="px-3.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 rounded-lg border border-slate-200 cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={!branchInputName.trim()}
                  className="px-4 py-1.5 text-xs font-bold text-white bg-slate-900 hover:bg-slate-800 disabled:opacity-50 rounded-lg cursor-pointer"
                >
                  Create Branch
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}
