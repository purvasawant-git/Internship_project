import { useState, useMemo, useRef, useEffect, useCallback } from 'react'
import { apiClient } from '../api/client'
import { useAuth } from '../auth/AuthContext'
import { can } from '../auth/rbac'
import { useToast } from '../components/common/Toast'
import { getTodayIst } from '../utils/dateUtils'
import type { BranchItem } from '../types/operations'

interface LeaveTypeOption {
  value: string
  label: string
  backendType: string
  durationType: 'full_day' | 'first_half'
  units: number
}

const DEFAULT_LEAVE_TYPE_OPTIONS: LeaveTypeOption[] = [
  { value: 'CL', label: 'Casual Leave', backendType: 'CL', durationType: 'full_day', units: 1.0 },
  { value: 'SL', label: 'Sick Leave', backendType: 'SL', durationType: 'full_day', units: 1.0 },
  { value: 'HALF_DAY', label: 'Half Day (0.5d)', backendType: 'CL', durationType: 'first_half', units: 0.5 },
]

function resolveLeaveTypeOption(rawType: string, durationType?: string): string {
  const upper = (rawType || 'CL').trim().toUpperCase()
  const isHalf = durationType && durationType !== 'full_day'
  if (isHalf || upper.includes('HALF')) return 'HALF_DAY'
  if (upper === 'SL' || upper.includes('SICK')) return 'SL'
  return 'CL'
}

function getLeaveOptionMeta(value: string, options: LeaveTypeOption[] = DEFAULT_LEAVE_TYPE_OPTIONS): LeaveTypeOption {
  return options.find((o) => o.value === value) || options[0]
}

function getLeaveDeductionUnits(value: string, options: LeaveTypeOption[] = DEFAULT_LEAVE_TYPE_OPTIONS): number {
  return getLeaveOptionMeta(value, options).units
}

import { PageHelpBanner, ShowHelpButton } from '../components/common/PageHelpBanner'

// Helper to format date strictly to DD-MM-YYYY
function formatDateDDMMYYYY(dateStr: string): string {
  if (!dateStr) return ''
  const parts = dateStr.split('-')
  if (parts.length === 3) {
    return `${parts[2]}-${parts[1]}-${parts[0]}`
  }
  return dateStr
}

// Helper to format date as D/M/YYYY matching date picker input (img2)
function formatSlashDate(dateStr: string | null): string {
  if (!dateStr) return ''
  const parts = dateStr.split('-')
  if (parts.length === 3) {
    return `${parseInt(parts[2], 10)}/${parseInt(parts[1], 10)}/${parts[0]}`
  }
  return dateStr
}

const DAYS_SHORT_HEADER = ['Su', 'Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa']

export interface ChauffeurProfile {
  id: number
  employeeNo: string
  name: string
  mobile: string
  branchId: number | null
  branch: string
  categoryId: number | null
  category: string
  basePaidLeave: number
}

interface CategoryItem {
  id: number
  name: string
  branch_id?: number | null
  is_active?: boolean
}

interface ApiLeaveItem {
  id: number
  driver_id: number
  driver_name: string
  mobile?: string
  branch_id?: number | null
  branch_name: string
  category_id?: number | null
  category_name?: string
  leave_type: string
  from_date: string
  to_date: string
  days: number
  duration_type: string
  status: string
  reason: string
}

export interface DriverLeaveRecord {
  id: string
  leaveId: number
  driverId: number
  name: string
  employeeNo: string
  date: string // "YYYY-MM-DD"
  fromDate: string
  toDate: string
  branchId: number | null
  branch: string
  categoryId: number | null
  category: string
  leaveType: string
  durationType: string
  days: number
  status: string
  description: string
}

const DAYS_OF_WEEK = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']

export default function LeaveCalendarPage() {
  const { user } = useAuth()
  const { showToast } = useToast()
  const canEdit = can(user, 'edit', 'leaves')

  const todayIst = useMemo(() => getTodayIst(), [])
  const initialYear = Number(todayIst.slice(0, 4))
  const initialMonth = Number(todayIst.slice(5, 7)) - 1

  const yearOptions = useMemo(
    () => [initialYear - 2, initialYear - 1, initialYear, initialYear + 1],
    [initialYear]
  )

  // ── Calendar Navigation State (Defaults to today IST) ──
  const [currentYear, setCurrentYear] = useState<number>(initialYear)
  const [currentMonth, setCurrentMonth] = useState<number>(initialMonth)
  const [selectedDateStr, setSelectedDateStr] = useState<string>(todayIst)

  // ── Single-Source-of-Truth Master Data ──
  const [branches, setBranches] = useState<BranchItem[]>([])
  const [categories, setCategories] = useState<CategoryItem[]>([])
  const [chauffeurs, setChauffeurs] = useState<ChauffeurProfile[]>([])
  const [leaveRecords, setLeaveRecords] = useState<DriverLeaveRecord[]>([])
  const [holidays, setHolidays] = useState<Array<{
    id: number
    date: string
    name: string
    branch_id: number | null
    ride_category_id: number | null
    ride_category_name?: string
    is_national: boolean
  }>>([])
  const [leaveTypeOptions, setLeaveTypeOptions] = useState<LeaveTypeOption[]>(DEFAULT_LEAVE_TYPE_OPTIONS)
  const [dirtyDescriptions, setDirtyDescriptions] = useState<Record<number, string>>({})
  const [isSaving, setIsSaving] = useState(false)

  // ── Filters State ──
  const [selectedCategory, setSelectedCategory] = useState<string>('All')
  const [selectedLeaveTypeFilter, setSelectedLeaveTypeFilter] = useState<string>('All')
  const [selectedBranch, setSelectedBranch] = useState<string>('All')
  const [searchQuery, setSearchQuery] = useState<string>('')
  const [sortAsc, setSortAsc] = useState<boolean>(true)
  const [viewScope, setViewScope] = useState<'selected-date' | 'whole-month'>('selected-date')
  const [isRefreshing, setIsRefreshing] = useState(false)
  const [showHelp, setShowHelp] = useState(false)

  // Carousel ref for Category side carousel
  const categoryCarouselRef = useRef<HTMLDivElement>(null)

  // ── Modal State for Add Leave Transaction ──
  const [showAddModal, setShowAddModal] = useState<boolean>(false)
  const [newLeaveDriverId, setNewLeaveDriverId] = useState<string>('')
  const [newLeaveType, setNewLeaveType] = useState<string>('CL')
  const [newLeaveDesc, setNewLeaveDesc] = useState<string>('')

  // ── Date Range State for Modal ──
  const [rangeStartDate, setRangeStartDate] = useState<string>(todayIst)
  const [rangeEndDate, setRangeEndDate] = useState<string | null>(todayIst)
  const [activeDateInput, setActiveDateInput] = useState<'start' | 'end'>('start')
  const [isPickerOpen, setIsPickerOpen] = useState<boolean>(false)
  const [hoverDate, setHoverDate] = useState<string | null>(null)
  const [pickerBaseMonth, setPickerBaseMonth] = useState<number>(initialMonth)
  const [pickerBaseYear, setPickerBaseYear] = useState<number>(initialYear)
  const pickerDropdownRef = useRef<HTMLDivElement>(null)

  // Load master data (branches, categories, active drivers) from single-source-of-truth APIs
  useEffect(() => {
    let active = true
    async function loadMasters() {
      try {
        const [branchRes, catRes, drvRes, typesRes] = await Promise.all([
          apiClient.get<BranchItem[]>('/v1/admin/branches'),
          apiClient.get<CategoryItem[] | { items: CategoryItem[] }>('/v1/admin/categories'),
          apiClient.get<{ items: Array<{
            id: number
            name: string
            mobile: string
            branch_id: number | null
            branch_name?: string
            ride_category_id: number | null
            category_name?: string
            default_category?: string
          }> }>('/v1/admin/drivers', { params: { page: 1, page_size: 200, is_active: true } }),
          apiClient.get<Array<{ value: string; label: string; backend_type: string; duration_type: 'full_day' | 'first_half'; units: number }>>('/v1/admin/leaves/types').catch(() => ({ data: [] })),
        ])
        if (!active) return

        if (Array.isArray(typesRes.data) && typesRes.data.length > 0) {
          setLeaveTypeOptions(
            typesRes.data.map((t) => ({
              value: t.value,
              label: t.label,
              backendType: t.backend_type,
              durationType: t.duration_type,
              units: t.units,
            }))
          )
        }

        const isSuper = (user?.role || '').toLowerCase() === 'super_admin'
        if (Array.isArray(branchRes.data)) {
          setBranches(branchRes.data)
          if (!isSuper && branchRes.data.length === 1) {
            setSelectedBranch(String(branchRes.data[0].id))
          }
        }

        const rawCats = Array.isArray(catRes.data) ? catRes.data : catRes.data?.items || []
        const activeCats = rawCats.filter((c) => c.is_active !== false)
        setCategories(activeCats)
        if (
          !isSuper &&
          Array.isArray(user?.allowed_category_ids) &&
          user.allowed_category_ids.length > 0 &&
          activeCats.length === 1
        ) {
          setSelectedCategory(activeCats[0].name)
        }

        const rawDrivers = drvRes.data?.items || []
        const mappedDrivers: ChauffeurProfile[] = rawDrivers.map((d) => ({
          id: d.id,
          employeeNo: String(d.id),
          name: d.name,
          mobile: d.mobile || '',
          branchId: d.branch_id ?? null,
          branch: d.branch_name || '',
          categoryId: d.ride_category_id ?? null,
          category: d.category_name || d.default_category || '',
          basePaidLeave: 18,
        }))
        setChauffeurs(mappedDrivers)
        if (mappedDrivers.length > 0) {
          setNewLeaveDriverId((prev) => prev || String(mappedDrivers[0].id))
        }
      } catch {
        showToast('Failed to load master drivers/branches/categories.', 'error')
      }
    }
    loadMasters()
    return () => {
      active = false
    }
  }, [showToast])

  // Fetch leave records for active month from backend
  const fetchLeaveCalendar = useCallback(async () => {
    setIsRefreshing(true)
    const monthStr = `${currentYear}-${String(currentMonth + 1).padStart(2, '0')}`
    try {
      const params: Record<string, string | number> = { month: monthStr }
      if (selectedBranch !== 'All') {
        params.branch_id = Number(selectedBranch)
      }
      const [res, holRes] = await Promise.all([
        apiClient.get<ApiLeaveItem[]>('/v1/admin/leaves/calendar', { params }),
        apiClient.get('/v1/admin/attendance-config/holidays').catch(() => ({ data: [] })),
      ])
      setHolidays(Array.isArray(holRes.data) ? holRes.data : [])
      const items = Array.isArray(res.data) ? res.data : []
      const expanded: DriverLeaveRecord[] = []
      items.forEach((item) => {
        const start = new Date(`${item.from_date}T00:00:00`)
        const end = new Date(`${item.to_date}T00:00:00`)
        const resolvedType = resolveLeaveTypeOption(item.leave_type, item.duration_type)
        const cur = new Date(start)
        while (cur <= end) {
          const y = cur.getFullYear()
          const m = String(cur.getMonth() + 1).padStart(2, '0')
          const d = String(cur.getDate()).padStart(2, '0')
          const dateStr = `${y}-${m}-${d}`
          expanded.push({
            id: `${item.id}-${dateStr}`,
            leaveId: item.id,
            driverId: item.driver_id,
            name: item.driver_name,
            employeeNo: String(item.driver_id),
            date: dateStr,
            fromDate: item.from_date,
            toDate: item.to_date,
            branchId: item.branch_id ?? null,
            branch: item.branch_name || '',
            categoryId: item.category_id ?? null,
            category: item.category_name || '',
            leaveType: resolvedType,
            durationType: item.duration_type,
            days: item.days,
            status: item.status,
            description: item.reason || '',
          })
          cur.setDate(cur.getDate() + 1)
        }
      })
      setLeaveRecords(expanded)
      setDirtyDescriptions({})
    } catch (err: any) {
      showToast(err.response?.data?.detail || 'Failed to load leave calendar.', 'error')
    } finally {
      setIsRefreshing(false)
    }
  }, [currentYear, currentMonth, selectedBranch, showToast])

  useEffect(() => {
    fetchLeaveCalendar()
  }, [fetchLeaveCalendar])

  useEffect(() => {
    const onTabActivated = (e: Event) => {
      const detail = (e as CustomEvent<{ pathname?: string }>).detail
      if (detail?.pathname === '/chauffeur/leave/calendar') {
        fetchLeaveCalendar()
      }
    }
    window.addEventListener('tab:activated', onTabActivated)
    return () => window.removeEventListener('tab:activated', onTabActivated)
  }, [fetchLeaveCalendar])

  const categoryCarouselOptions = useMemo(() => {
    const filtered =
      selectedBranch === 'All'
        ? categories
        : categories.filter((c) => String(c.branch_id ?? '') === selectedBranch)
    return ['All', ...Array.from(new Set(filtered.map((c) => c.name)))]
  }, [categories, selectedBranch])

  useEffect(() => {
    if (selectedCategory !== 'All' && !categoryCarouselOptions.includes(selectedCategory)) {
      setSelectedCategory('All')
    }
  }, [categoryCarouselOptions, selectedCategory])

  // Close floating calendar when clicking outside
  useEffect(() => {
    const handleOutsideClick = (e: MouseEvent) => {
      if (pickerDropdownRef.current && !pickerDropdownRef.current.contains(e.target as Node)) {
        setIsPickerOpen(false)
      }
    }
    if (isPickerOpen) {
      document.addEventListener('mousedown', handleOutsideClick)
    }
    return () => {
      document.removeEventListener('mousedown', handleOutsideClick)
    }
  }, [isPickerOpen])

  // ── Month Label ──
  const monthNames = [
    'January', 'February', 'March', 'April', 'May', 'June',
    'July', 'August', 'September', 'October', 'November', 'December',
  ]
  const currentMonthName = monthNames[currentMonth]

  // Dual Month Picker navigation & calculations (matching img2)
  const leftMonthIndex = pickerBaseMonth
  const leftYear = pickerBaseYear
  const leftFirstDay = new Date(leftYear, leftMonthIndex, 1).getDay()
  const leftDaysCount = new Date(leftYear, leftMonthIndex + 1, 0).getDate()

  let rightMonthIndex = pickerBaseMonth + 1
  let rightYear = pickerBaseYear
  if (rightMonthIndex > 11) {
    rightMonthIndex = 0
    rightYear += 1
  }
  const rightFirstDay = new Date(rightYear, rightMonthIndex, 1).getDay()
  const rightDaysCount = new Date(rightYear, rightMonthIndex + 1, 0).getDate()

  const handlePickerPrevMonth = () => {
    setPickerBaseMonth((prev) => {
      if (prev === 0) {
        setPickerBaseYear((y) => y - 1)
        return 11
      }
      return prev - 1
    })
  }

  const handlePickerNextMonth = () => {
    setPickerBaseMonth((prev) => {
      if (prev === 11) {
        setPickerBaseYear((y) => y + 1)
        return 0
      }
      return prev + 1
    })
  }

  const handlePickerCellClick = (dateStr: string) => {
    if (activeDateInput === 'start') {
      setRangeStartDate(dateStr)
      if (rangeEndDate && dateStr > rangeEndDate) {
        setRangeEndDate(dateStr)
      }
      setActiveDateInput('end')
    } else {
      if (!rangeStartDate) {
        setRangeStartDate(dateStr)
        setRangeEndDate(dateStr)
        setIsPickerOpen(false)
      } else if (dateStr < rangeStartDate) {
        setRangeStartDate(dateStr)
        setActiveDateInput('end')
      } else {
        setRangeEndDate(dateStr)
        setIsPickerOpen(false)
      }
    }
  }

  // Count of days in selected range
  const selectedRangeDatesCount = useMemo(() => {
    if (!rangeStartDate) return 0
    const start = new Date(rangeStartDate)
    const end = new Date(rangeEndDate || rangeStartDate)
    const actualStart = start <= end ? start : end
    const actualEnd = start <= end ? end : start
    const diffTime = Math.abs(actualEnd.getTime() - actualStart.getTime())
    return Math.ceil(diffTime / (1000 * 60 * 60 * 24)) + 1
  }, [rangeStartDate, rangeEndDate])

  // Month navigation
  const handlePrevMonth = () => {
    setCurrentMonth((prev) => {
      if (prev === 0) {
        setCurrentYear((y) => y - 1)
        return 11
      }
      return prev - 1
    })
  }

  const handleNextMonth = () => {
    setCurrentMonth((prev) => {
      if (prev === 11) {
        setCurrentYear((y) => y + 1)
        return 0
      }
      return prev + 1
    })
  }

  const handleToday = () => {
    setCurrentYear(initialYear)
    setCurrentMonth(initialMonth)
    setSelectedDateStr(todayIst)
  }

  const handleDateClick = (dateStr: string) => {
    setSelectedDateStr(dateStr)
    setRangeStartDate(dateStr)
    setRangeEndDate(dateStr)
  }

  // Scroll Category Carousel
  const handleScrollCategories = (direction: 'left' | 'right') => {
    if (categoryCarouselRef.current) {
      categoryCarouselRef.current.scrollBy({
        left: direction === 'left' ? -120 : 120,
        behavior: 'smooth',
      })
    }
  }

  // ── Automatic Accrual Engine (+2.5 Days/Month, Capped at 45.0 Days) ───────────
  // For each chauffeur, calculates Opening Balance (incorporating +2.5 days added per month capped at 45)
  // and Current Closing Balance after all leaves taken.
  const driverBalances = useMemo(() => {
    const balances = new Map<string, { opening: number; availed: number; closing: number }>()

    chauffeurs.forEach((driver) => {
      const accruedBonus = (currentMonth + 1) * 2.5
      const calculatedOpening = Math.min(45.0, driver.basePaidLeave + accruedBonus * 0.1)
      const opening = Math.min(45.0, Math.round(calculatedOpening * 10) / 10)

      const currentMonthStr = `${currentYear}-${String(currentMonth + 1).padStart(2, '0')}`
      const availed = leaveRecords
        .filter((rec) => rec.employeeNo === driver.employeeNo && rec.date.startsWith(currentMonthStr))
        .reduce((sum, rec) => sum + getLeaveDeductionUnits(rec.leaveType), 0)

      const closing = Math.max(0, Math.round((opening - availed) * 10) / 10)

      balances.set(driver.employeeNo, {
        opening,
        availed,
        closing,
      })
    })

    return balances
  }, [chauffeurs, currentYear, currentMonth, leaveRecords])

  // ── Calendar Days Calculation (42 Cells: 6 Rows x 7 Columns) ────────────────
  const calendarDays = useMemo(() => {
    const firstDayOfMonth = new Date(currentYear, currentMonth, 1).getDay()
    const daysInCurrentMonth = new Date(currentYear, currentMonth + 1, 0).getDate()
    const daysInPrevMonth = new Date(currentYear, currentMonth, 0).getDate()

    const cells: {
      dayNumber: number
      dateStr: string
      isCurrentMonth: boolean
      isPrevMonth: boolean
      isNextMonth: boolean
    }[] = []

    // Prev month padding
    for (let i = firstDayOfMonth - 1; i >= 0; i--) {
      const day = daysInPrevMonth - i
      const prevMonth = currentMonth === 0 ? 11 : currentMonth - 1
      const prevYear = currentMonth === 0 ? currentYear - 1 : currentYear
      const mStr = String(prevMonth + 1).padStart(2, '0')
      const dStr = String(day).padStart(2, '0')
      cells.push({
        dayNumber: day,
        dateStr: `${prevYear}-${mStr}-${dStr}`,
        isCurrentMonth: false,
        isPrevMonth: true,
        isNextMonth: false,
      })
    }

    // Current month days
    for (let day = 1; day <= daysInCurrentMonth; day++) {
      const mStr = String(currentMonth + 1).padStart(2, '0')
      const dStr = String(day).padStart(2, '0')
      cells.push({
        dayNumber: day,
        dateStr: `${currentYear}-${mStr}-${dStr}`,
        isCurrentMonth: true,
        isPrevMonth: false,
        isNextMonth: false,
      })
    }

    // Next month padding to fill out 35 or 42 cells
    const totalCellsNeeded = cells.length > 35 ? 42 : 35
    const remaining = totalCellsNeeded - cells.length
    for (let day = 1; day <= remaining; day++) {
      const nextMonth = currentMonth === 11 ? 0 : currentMonth + 1
      const nextYear = currentMonth === 11 ? currentYear + 1 : currentYear
      const mStr = String(nextMonth + 1).padStart(2, '0')
      const dStr = String(day).padStart(2, '0')
      cells.push({
        dayNumber: day,
        dateStr: `${nextYear}-${mStr}-${dStr}`,
        isCurrentMonth: false,
        isPrevMonth: false,
        isNextMonth: true,
      })
    }

    return cells
  }, [currentYear, currentMonth])

  const holidaysByDate = useMemo(() => {
    const map = new Map<string, typeof holidays>()
    holidays.forEach((h) => {
      if (selectedBranch !== 'All' && h.branch_id !== null && String(h.branch_id) !== selectedBranch) return
      if (
        selectedCategory !== 'All' &&
        h.ride_category_id !== null &&
        h.ride_category_name !== selectedCategory
      ) {
        return
      }
      const existing = map.get(h.date) || []
      existing.push(h)
      map.set(h.date, existing)
    })
    return map
  }, [holidays, selectedBranch, selectedCategory])

  // ── Leaves Count Map per Date (Determines Red Highlight on Calendar) ─────────
  const leavesByDate = useMemo(() => {
    const map = new Map<string, DriverLeaveRecord[]>()
    leaveRecords.forEach((rec) => {
      if (selectedBranch !== 'All' && String(rec.branchId ?? '') !== selectedBranch) return
      if (selectedCategory !== 'All' && rec.category !== selectedCategory) return

      const existing = map.get(rec.date) || []
      existing.push(rec)
      map.set(rec.date, existing)
    })
    return map
  }, [leaveRecords, selectedBranch, selectedCategory])

  // ── Filtered Records for Table with Live Computed Balances ────────────────────
  const displayedRecords = useMemo(() => {
    return leaveRecords
      .filter((rec) => {
        if (viewScope === 'selected-date') {
          if (rec.date !== selectedDateStr) return false
        } else {
          const recMonth = rec.date.slice(0, 7)
          const curMonthStr = `${currentYear}-${String(currentMonth + 1).padStart(2, '0')}`
          if (recMonth !== curMonthStr) return false
        }

        if (selectedCategory !== 'All' && rec.category !== selectedCategory) return false
        if (selectedLeaveTypeFilter !== 'All' && rec.leaveType !== selectedLeaveTypeFilter) return false
        if (selectedBranch !== 'All' && String(rec.branchId ?? '') !== selectedBranch) return false

        if (searchQuery.trim()) {
          const q = searchQuery.toLowerCase()
          const matchName = rec.name.toLowerCase().includes(q)
          const matchNo = rec.employeeNo.toLowerCase().includes(q)
          const matchDesc = rec.description.toLowerCase().includes(q)
          const matchType = rec.leaveType.toLowerCase().includes(q)
          const matchBranch = rec.branch.toLowerCase().includes(q)
          if (!matchName && !matchNo && !matchDesc && !matchType && !matchBranch) return false
        }

        return true
      })
      .sort((a, b) => {
        if (sortAsc) {
          return a.name.localeCompare(b.name)
        } else {
          return b.name.localeCompare(a.name)
        }
      })
  }, [
    leaveRecords,
    viewScope,
    selectedDateStr,
    currentYear,
    currentMonth,
    selectedCategory,
    selectedLeaveTypeFilter,
    selectedBranch,
    searchQuery,
    sortAsc,
  ])

  // Format Date for Table Header (e.g. "01 Nov 2026")
  const formattedSelectedDateHeader = useMemo(() => {
    if (!selectedDateStr) return ''
    const parts = selectedDateStr.split('-')
    if (parts.length !== 3) return selectedDateStr
    const y = parts[0]
    const m = parseInt(parts[1], 10) - 1
    const d = parts[2]
    const shortMonths = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
    return `${d} ${shortMonths[m]} ${y}`
  }, [selectedDateStr])

  // ── In-Cell Leave Type Change Handler (Persists to Backend) ─────────────
  const handleLeaveTypeChange = async (leaveId: number, newType: string) => {
    if (!canEdit) return
    const meta = getLeaveOptionMeta(newType, leaveTypeOptions)
    setLeaveRecords((prev) =>
      prev.map((r) => (r.leaveId === leaveId ? { ...r, leaveType: newType, durationType: meta.durationType } : r))
    )
    try {
      await apiClient.patch(`/v1/admin/leaves/calendar/${leaveId}`, {
        leave_type: meta.backendType,
        duration_type: meta.durationType,
      })
      showToast(`Updated to ${meta.label}. Balance recalculated.`, 'info')
      await fetchLeaveCalendar()
    } catch (err: any) {
      showToast(err.response?.data?.detail || 'Failed to update leave type.', 'error')
      await fetchLeaveCalendar()
    }
  }

  // ── In-Cell Description Change & Auto-Save on Blur ─────────────────────────
  const handleDescriptionChange = (leaveId: number, newDesc: string) => {
    setLeaveRecords((prev) =>
      prev.map((r) => (r.leaveId === leaveId ? { ...r, description: newDesc } : r))
    )
    setDirtyDescriptions((prev) => ({ ...prev, [leaveId]: newDesc }))
  }

  const handleDescriptionBlur = async (leaveId: number) => {
    if (!canEdit || !(leaveId in dirtyDescriptions)) return
    const reason = dirtyDescriptions[leaveId]
    try {
      await apiClient.patch(`/v1/admin/leaves/calendar/${leaveId}`, { reason })
      setDirtyDescriptions((prev) => {
        const next = { ...prev }
        delete next[leaveId]
        return next
      })
      showToast('Description saved', 'info')
    } catch (err: any) {
      showToast(err.response?.data?.detail || 'Failed to save description.', 'error')
    }
  }

  // ── Delete / Remove Leave Record ─────────────────────────────────────────────
  const handleDeleteRecord = async (leaveId: number) => {
    if (!canEdit) return
    try {
      await apiClient.delete(`/v1/admin/leaves/calendar/${leaveId}`)
      showToast('Leave transaction removed.', 'success')
      await fetchLeaveCalendar()
    } catch (err: any) {
      showToast(err.response?.data?.detail || 'Failed to delete leave transaction.', 'error')
    }
  }

  // ── In-Table Add New Leave Record (Supporting Date Range) ───────────────────
  const handleAddNewLeave = async () => {
    if (!canEdit) return
    const driver = chauffeurs.find((d) => String(d.id) === newLeaveDriverId)
    if (!driver) {
      showToast('Please select a valid chauffeur.', 'error')
      return
    }

    const startDate = rangeStartDate || selectedDateStr
    const endDate = rangeEndDate || startDate
    const actualStart = startDate <= endDate ? startDate : endDate
    const actualEnd = startDate <= endDate ? endDate : startDate

    const meta = getLeaveOptionMeta(newLeaveType)
    const durationType = actualStart === actualEnd ? meta.durationType : 'full_day'

    setIsSaving(true)
    try {
      await apiClient.post('/v1/admin/leaves/calendar', {
        driver_id: driver.id,
        from_date: actualStart,
        to_date: actualEnd,
        leave_type: meta.backendType,
        duration_type: durationType,
        reason: newLeaveDesc.trim() || `${meta.label} availed`,
      })
      setShowAddModal(false)
      setNewLeaveDesc('')
      showToast(
        `Leave recorded for ${driver.name} (${formatDateDDMMYYYY(actualStart)} to ${formatDateDDMMYYYY(actualEnd)}).`,
        'success'
      )
      await fetchLeaveCalendar()
    } catch (err: any) {
      showToast(err.response?.data?.detail || 'Failed to record leave transaction.', 'error')
    } finally {
      setIsSaving(false)
    }
  }

  // Export to Excel / CSV
  const handleExportToExcel = () => {
    const headers = ['#', 'Name', 'Employee No', 'Date', 'Category', 'Branch', 'Leave Type', 'Units', 'Description', 'Balance']
    const rows = displayedRecords.map((r, i) => {
      const units = getLeaveDeductionUnits(r.leaveType)
      const balance = driverBalances.get(r.employeeNo)?.closing ?? 0
      return [
        i + 1,
        `"${r.name.replace(/"/g, '""')}"`,
        r.employeeNo,
        formatDateDDMMYYYY(r.date),
        r.category,
        r.branch,
        r.leaveType,
        units,
        `"${r.description.replace(/"/g, '""')}"`,
        Math.round(balance),
      ]
    })
    const csvContent = [headers.join(','), ...rows.map((row) => row.join(','))].join('\n')
    const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `Chauffeur_Leave_Statement_${currentMonthName}_${currentYear}.csv`
    document.body.appendChild(link)
    link.click()
    document.body.removeChild(link)
    URL.revokeObjectURL(url)
    showToast(`Exported ${displayedRecords.length} records to spreadsheet`, 'success')
  }

  const handleRefresh = async () => {
    await fetchLeaveCalendar()
    showToast('Leave calendar synchronized', 'info')
  }

  return (
    <div className="flex-1 flex flex-col min-h-[calc(100vh-3.75rem)] bg-slate-50 font-sans">
      {/* ── 1. Top Bar: Path String on Left + Actions on Right ── */}
      <div className="shrink-0 bg-white border-b border-slate-200 px-3 sm:px-6 py-2.5 shadow-2xs z-30">
        <div className="flex items-center justify-between gap-3">
          {/* Breadcrumb Path */}
          <div className="flex items-center gap-1.5 text-xs select-none min-w-0">
            <span className="font-medium text-slate-500">Chauffeur Management</span>
            <span className="text-slate-300">/</span>
            <span className="font-medium text-slate-500">Leave</span>
            <span className="text-slate-300">/</span>
            <span className="font-bold text-slate-900 truncate">Leave Calendar</span>
          </div>

          {/* Action Buttons: Refresh & Show Help */}
          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={handleRefresh}
              disabled={isRefreshing}
              title="Refresh calendar data"
              className="h-9 w-9 p-1 text-slate-600 hover:text-slate-900 bg-white hover:bg-slate-50 border border-slate-200 rounded-[6px] shadow-2xs transition-colors flex items-center justify-center cursor-pointer shrink-0"
            >
              <span className={`material-symbols-outlined text-[16px] ${isRefreshing ? 'animate-spin' : ''}`}>
                refresh
              </span>
            </button>

            <ShowHelpButton isOpen={showHelp} onToggle={() => setShowHelp((prev) => !prev)} />
          </div>
        </div>
      </div>

      {/* ── Help / Description Banner (Toggled via 'Show Help') ── */}
      <PageHelpBanner isOpen={showHelp} onClose={() => setShowHelp(false)}>
        The <strong className="font-semibold text-slate-800">Leave Calendar</strong> page displays the leave information of employees in a calendar view. A blue field appears on the days (in the calendar) indicating that employees are on leave on that particular day. Click the blue field to know more about employees and the type of leave they have availed.
      </PageHelpBanner>

      {/* ── 2. Top Filter Bar ── */}
      <div className="bg-white border-b border-slate-200 px-4 sm:px-6 py-3 flex flex-col md:flex-row items-stretch md:items-center justify-between gap-3 z-20 shadow-2xs">
        <div className="flex flex-wrap items-center gap-2.5 flex-1">
          {/* Search Input */}
          <div className="relative w-full sm:w-56">
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search chauffeur name, ID..."
              className="w-full h-9 pl-8 pr-2.5 text-[13px] rounded-[6px] border border-slate-300 bg-white text-slate-800 placeholder:text-slate-400 focus:outline-none focus:ring-1 focus:ring-slate-800 transition-colors shadow-2xs"
            />
            <span className="material-symbols-outlined text-[15px] text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none">
              search
            </span>
            {searchQuery && (
              <button
                type="button"
                onClick={() => setSearchQuery('')}
                className="absolute right-2 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 cursor-pointer text-xs"
              >
                ✕
              </button>
            )}
          </div>

          {/* Branch Dropdown (ALWAYS FIRST) */}
          <div className="w-full sm:w-48">
            <select
              value={selectedBranch}
              disabled={(user?.role || '').toLowerCase() !== 'super_admin' && branches.length <= 1}
              onChange={(e) => setSelectedBranch(e.target.value)}
              title="Filter by Branch"
              className="w-full h-9 px-3 text-[13px] rounded-[6px] border border-slate-300 bg-white text-slate-700 font-medium focus:outline-none focus:ring-1 focus:ring-slate-800 cursor-pointer shadow-2xs disabled:bg-slate-100 disabled:text-slate-500"
            >
              {((user?.role || '').toLowerCase() === 'super_admin' || branches.length > 1) && (
                <option value="All">All branches</option>
              )}
              {branches.map((b) => (
                <option key={b.id} value={String(b.id)}>
                  {b.name}
                </option>
              ))}
            </select>
          </div>

          {/* Ride Category Selector (ALWAYS SECOND) */}
          <div className="w-full sm:w-56">
            <select
              value={selectedCategory}
              disabled={
                (user?.role || '').toLowerCase() !== 'super_admin' &&
                Array.isArray(user?.allowed_category_ids) &&
                user.allowed_category_ids.length > 0 &&
                categoryCarouselOptions.filter((c) => c !== 'All').length <= 1
              }
              onChange={(e) => setSelectedCategory(e.target.value)}
              title="Filter by Ride Category"
              className="w-full h-9 px-3 text-[13px] rounded-[6px] border border-slate-300 bg-white text-slate-700 font-medium focus:outline-none focus:ring-1 focus:ring-slate-800 cursor-pointer shadow-2xs disabled:bg-slate-100 disabled:text-slate-500"
            >
              <option value="All">All Ride Categories</option>
              {categoryCarouselOptions
                .filter((cat) => cat !== 'All')
                .map((cat) => (
                  <option key={cat} value={cat}>
                    {cat}
                  </option>
                ))}
            </select>
          </div>

          {/* Year Dropdown */}
          <div className="w-28">
            <select
              value={currentYear}
              onChange={(e) => setCurrentYear(Number(e.target.value))}
              className="w-full h-9 px-2.5 text-[13px] rounded-[6px] border border-slate-300 bg-white text-slate-800 font-semibold focus:outline-none focus:ring-1 focus:ring-slate-800 cursor-pointer shadow-2xs"
            >
              {yearOptions.map((yr) => (
                <option key={yr} value={yr}>
                  {yr}
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* +Add Leave Transaction Button */}
        {canEdit && (
          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={() => setShowAddModal(true)}
              className="h-9 px-4 text-[13px] font-semibold rounded-[6px] bg-rose-600 text-white hover:bg-rose-700 transition-colors shadow-2xs flex items-center gap-1.5 cursor-pointer shrink-0"
            >
              <span className="material-symbols-outlined text-[15px]">add_circle</span>
              <span>Add Leave Transaction</span>
            </button>
          </div>
        )}
      </div>

      {/* ── 3. Main Workspace: Split Calendar (Left) & Leave Table (Right) ────── */}
      <div className="flex-1 px-4 sm:px-6 py-4 sm:py-5">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
          {/* LEFT SIDE: Calendar View */}
          <div className="lg:col-span-5 flex flex-col">
            {/* Calendar Top Navigation Header */}
            <div className="flex items-center justify-end gap-2.5 pb-3">
              <h2 className="text-[18px] font-bold text-slate-900 select-none tracking-tight mr-1">
                {currentMonthName} {currentYear}
              </h2>

              {/* "today" button */}
              <button
                type="button"
                onClick={handleToday}
                title="Jump to today"
                className="h-8 px-3 text-[12px] font-medium text-slate-600 bg-white hover:bg-slate-50 border border-slate-200 rounded-[6px] shadow-2xs transition-colors cursor-pointer select-none"
              >
                today
              </button>

              {/* Arrow Navigation buttons < > */}
              <div className="inline-flex h-8 rounded-[6px] border border-slate-200 bg-white shadow-2xs overflow-hidden">
                <button
                  type="button"
                  onClick={handlePrevMonth}
                  title="Previous month"
                  className="px-2 text-slate-500 hover:text-slate-800 hover:bg-slate-50 transition-colors border-r border-slate-200 cursor-pointer flex items-center justify-center w-8 h-full"
                >
                  <span className="text-[10px] select-none">◀</span>
                </button>
                <button
                  type="button"
                  onClick={handleNextMonth}
                  title="Next month"
                  className="px-2 text-slate-500 hover:text-slate-800 hover:bg-slate-50 transition-colors cursor-pointer flex items-center justify-center w-8 h-full"
                >
                  <span className="text-[10px] select-none">▶</span>
                </button>
              </div>
            </div>

            {/* Calendar Grid Table */}
            <div className="w-full border border-slate-300 rounded-[6px] overflow-hidden bg-white shadow-2xs select-none">
              {/* Day of Week Header: Sun Mon Tue Wed Thu Fri Sat */}
              <div className="grid grid-cols-7 bg-slate-50 border-b border-slate-300 text-center text-xs font-bold text-slate-700 py-1.5">
                {DAYS_OF_WEEK.map((day) => (
                  <div key={day} className="truncate">
                    {day}
                  </div>
                ))}
              </div>

              {/* Day Cells Grid */}
              <div className="grid grid-cols-7 divide-x divide-y divide-slate-200">
                {calendarDays.map((cell) => {
                  const leavesOnThisDay = leavesByDate.get(cell.dateStr) || []
                  const holidaysOnThisDay = holidaysByDate.get(cell.dateStr) || []
                  const hasLeaves = leavesOnThisDay.length > 0
                  const hasHoliday = holidaysOnThisDay.length > 0
                  const isSelected = selectedDateStr === cell.dateStr
                  const isToday = cell.dateStr === todayIst

                  return (
                    <button
                      key={cell.dateStr}
                      type="button"
                      onClick={() => handleDateClick(cell.dateStr)}
                      className={`relative min-h-[68px] sm:min-h-[76px] p-2 text-left flex flex-col justify-between transition-all cursor-pointer ${
                        hasHoliday && cell.isCurrentMonth
                          ? isSelected
                            ? 'bg-blue-100 ring-2 ring-inset ring-blue-500 font-bold'
                            : 'bg-blue-50 hover:bg-blue-100/70 border-blue-200/50'
                          : hasLeaves && cell.isCurrentMonth
                          ? isSelected
                            ? 'bg-rose-100 ring-2 ring-inset ring-rose-500 font-bold'
                            : 'bg-rose-50 hover:bg-rose-100/70 border-rose-200/50'
                          : isSelected
                          ? 'bg-[#fef9c3] ring-1 ring-inset ring-amber-300 font-semibold'
                          : isToday
                          ? 'bg-amber-50/70 hover:bg-[#fef9c3]'
                          : cell.isCurrentMonth
                          ? 'bg-white hover:bg-slate-50'
                          : 'bg-slate-50/50 opacity-40 hover:opacity-70'
                      }`}
                    >
                      {/* Day Number */}
                      <div className="flex items-center justify-between w-full">
                        <span
                          className={`text-[14px] font-semibold leading-none ${
                            !cell.isCurrentMonth
                              ? 'text-slate-400 font-normal'
                              : hasHoliday
                              ? 'text-blue-900 font-bold'
                              : hasLeaves
                              ? 'text-rose-900 font-bold'
                              : isSelected
                              ? 'text-slate-900 font-bold'
                              : 'text-slate-700'
                          }`}
                        >
                          {cell.dayNumber}
                        </span>

                        {hasHoliday && cell.isCurrentMonth ? (
                          <span
                            title={holidaysOnThisDay.map((h) => h.name).join(', ')}
                            className="inline-flex items-center justify-center px-1 h-4 rounded-full bg-blue-600 text-white text-[9px] font-bold shadow-2xs shrink-0"
                          >
                            H
                          </span>
                        ) : hasLeaves && cell.isCurrentMonth ? (
                          <span
                            title={`${leavesOnThisDay.length} chauffeur(s) on leave`}
                            className="inline-flex items-center justify-center w-4 h-4 rounded-full bg-rose-500 text-white text-[9px] font-bold shadow-2xs shrink-0"
                          >
                            {leavesOnThisDay.length}
                          </span>
                        ) : null}
                      </div>

                      {/* Holiday Blue Status Text */}
                      {hasHoliday && cell.isCurrentMonth && (
                        <div className="mt-1">
                          <span
                            title={holidaysOnThisDay.map((h) => h.name).join(', ')}
                            className="block truncate text-[10px] font-semibold text-blue-800 bg-blue-200/70 rounded px-1 py-0.5 leading-tight"
                          >
                            {holidaysOnThisDay[0].name}
                          </span>
                        </div>
                      )}

                      {/* Red Highlight Status Text */}
                      {hasLeaves && cell.isCurrentMonth && (
                        <div className="mt-1">
                          <span className="block truncate text-[10px] font-semibold text-rose-700 bg-rose-200/60 rounded px-1 py-0.5 leading-tight">
                            {leavesOnThisDay.length === 1 ? '1 on leave' : `${leavesOnThisDay.length} on leave`}
                          </span>
                        </div>
                      )}

                      {/* Selected Day subtle indicator if no leave */}
                      {isSelected && !hasLeaves && cell.isCurrentMonth && (
                        <div className="mt-1">
                          <span className="block truncate text-[9px] font-medium text-amber-800 bg-amber-200/50 rounded px-1 py-0.2 leading-tight">
                            Selected
                          </span>
                        </div>
                      )}
                    </button>
                  )
                })}
              </div>
            </div>
          </div>

          {/* ══════════════════════════════════════════════════════════════════════
              RIGHT SIDE: Leave Details Table with Carousel Category & Leave Type
          ══════════════════════════════════════════════════════════════════════ */}
          <div className="lg:col-span-7 flex flex-col">
            {/* Header: Selected Date String & View Scope Toggle */}
            <div className="flex items-center justify-between pb-1 px-1">
              <div className="w-1/3" />
              <div className="w-1/3 text-center">
                <span className="text-xs font-semibold text-slate-700 select-none">
                  {viewScope === 'selected-date' ? formattedSelectedDateHeader : `${currentMonthName} ${currentYear}`}
                </span>
              </div>
              <div className="w-1/3 flex justify-end">
                {/* View Scope Toggle */}
                <div className="inline-flex rounded border border-slate-200 bg-white p-0.5 text-[11px] shadow-2xs">
                  <button
                    type="button"
                    onClick={() => setViewScope('selected-date')}
                    className={`px-2 py-0.5 rounded font-semibold transition-colors cursor-pointer ${
                      viewScope === 'selected-date'
                        ? 'bg-slate-800 text-white'
                        : 'text-slate-600 hover:text-slate-900'
                    }`}
                  >
                    Day
                  </button>
                  <button
                    type="button"
                    onClick={() => setViewScope('whole-month')}
                    className={`px-2 py-0.5 rounded font-semibold transition-colors cursor-pointer ${
                      viewScope === 'whole-month'
                        ? 'bg-slate-800 text-white'
                        : 'text-slate-600 hover:text-slate-900'
                    }`}
                  >
                    Month
                  </button>
                </div>
              </div>
            </div>

            {/* Main Table Card */}
            <div className="border border-slate-300 rounded-[6px] overflow-hidden bg-white shadow-2xs flex flex-col">
              {/* Filter Row: Category Carousel + Leave Type Dropdown + Export To Excel */}
              <div className="p-3 border-b border-slate-200 flex flex-wrap items-center justify-between gap-2.5 bg-white">
                <div className="flex flex-wrap items-center gap-2.5">
                  {/* Category Side Carousel Slider with < and > */}
                  <div className="flex items-center gap-1 bg-slate-50 border border-slate-200 rounded-[6px] px-1 h-9 shadow-2xs max-w-[320px] sm:max-w-[360px]">
                    <button
                      type="button"
                      onClick={() => handleScrollCategories('left')}
                      className="h-7 w-7 rounded-[5px] border border-slate-200 bg-white hover:bg-slate-100 text-slate-600 flex items-center justify-center text-[11px] font-bold cursor-pointer shrink-0 transition-colors"
                      title="Scroll Categories Left"
                    >
                      &lt;
                    </button>
                    <div
                      ref={categoryCarouselRef}
                      className="flex items-center gap-1 overflow-x-auto scroll-smooth px-0.5"
                      style={{ scrollbarWidth: 'none', msOverflowStyle: 'none' }}
                    >
                      {categoryCarouselOptions.map((cat) => (
                        <button
                          key={cat}
                          type="button"
                          onClick={() => setSelectedCategory(cat)}
                          className={`px-2.5 py-1 rounded-[5px] text-[12px] font-medium whitespace-nowrap transition-all cursor-pointer select-none shrink-0 ${
                            selectedCategory === cat
                              ? 'bg-rose-600 text-white font-semibold shadow-2xs'
                              : 'text-slate-600 hover:text-slate-900 hover:bg-white'
                          }`}
                        >
                          {cat}
                        </button>
                      ))}
                    </div>
                    <button
                      type="button"
                      onClick={() => handleScrollCategories('right')}
                      className="h-7 w-7 rounded-[5px] border border-slate-200 bg-white hover:bg-slate-100 text-slate-600 flex items-center justify-center text-[11px] font-bold cursor-pointer shrink-0 transition-colors"
                      title="Scroll Categories Right"
                    >
                      &gt;
                    </button>
                  </div>

                  {/* Leave Type Dropdown Filter */}
                  <div className="relative">
                    <select
                      value={selectedLeaveTypeFilter}
                      onChange={(e) => setSelectedLeaveTypeFilter(e.target.value)}
                      className="h-9 pl-3 pr-7 text-[13px] rounded-[6px] border border-slate-300 bg-white text-slate-700 font-medium hover:border-slate-400 focus:outline-none focus:ring-1 focus:ring-slate-800 cursor-pointer shadow-2xs"
                    >
                      <option value="All">Leave Type: All</option>
                      {leaveTypeOptions.map((lt) => (
                        <option key={lt.value} value={lt.value}>
                          {lt.label}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                {/* Export Button */}
                <button
                  type="button"
                  onClick={handleExportToExcel}
                  title="Export filtered leave records to CSV"
                  className="h-9 px-3.5 text-[13px] font-medium text-slate-600 hover:text-slate-900 bg-white hover:bg-slate-50 border border-slate-200 rounded-[6px] shadow-2xs transition-colors flex items-center gap-1.5 cursor-pointer"
                >
                  <span className="material-symbols-outlined text-[15px]">download</span>
                  <span>Export</span>
                </button>
              </div>

              {/* Table with Columns: # | Name | Date | Leave Type | Description | Balance | Actions */}
              <div className="flex-1 overflow-x-auto min-h-[300px]">
                <table className="w-full text-left border-collapse min-w-[700px]">
                  <thead>
                    <tr className="bg-slate-100/90 border-b border-slate-300 text-xs font-semibold text-slate-700 select-none">
                      <th title="Row serial number" className="py-2.5 px-2.5 w-8 text-center text-slate-500">#</th>

                      {/* Name Header with Sort */}
                      <th
                        title="Chauffeur full name (click to sort A–Z / Z–A)"
                        onClick={() => setSortAsc((prev) => !prev)}
                        className="py-2.5 px-3 cursor-pointer hover:bg-slate-200/60 transition-colors w-40 border-l border-slate-200"
                      >
                        <div className="flex items-center gap-1.5">
                          <span>Name</span>
                          <span className="text-slate-500 font-bold">{sortAsc ? '↑' : '↓'}</span>
                        </div>
                      </th>

                      {/* Date Header */}
                      <th title="Leave date (DD-MM-YYYY)" className="py-2.5 px-3 w-28 border-l border-slate-200">
                        <span>Date</span>
                      </th>

                      {/* Leave Type Dropdown Column */}
                      <th title="Leave category (full day = 1.0d, half day = 0.5d)" className="py-2.5 px-3 w-48 border-l border-slate-200">
                        <span>Leave Type</span>
                      </th>

                      {/* Description Column */}
                      <th title="Reason or operational note for this leave" className="py-2.5 px-3 border-l border-slate-200">
                        <span>Description</span>
                      </th>

                      {/* Automatically Calculated Balance Column (Whole number, plain) */}
                      <th title="Remaining paid leave balance after month deductions" className="py-2.5 px-3 w-24 text-center border-l border-slate-200">
                        <span>Balance</span>
                      </th>

                      {/* Action Column */}
                      <th title="Remove this leave transaction" className="py-2.5 px-2.5 w-14 text-center border-l border-slate-200">
                        <span>Action</span>
                      </th>
                    </tr>
                  </thead>

                  <tbody className="divide-y divide-slate-100 text-xs">
                    {displayedRecords.map((record, index) => {
                      const driverStat = driverBalances.get(record.employeeNo)
                      const balance = driverStat ? driverStat.closing : 18.0

                      return (
                        <tr
                          key={record.id}
                          className="hover:bg-slate-50/90 transition-colors group"
                        >
                          {/* Row Index */}
                          <td className="py-2.5 px-2.5 text-center text-slate-400 font-mono text-[11px]">
                            {index + 1}
                          </td>

                          {/* Name only (removed extra text AR-DRV-1021 • VIP Chauffeur) */}
                          <td className="py-2.5 px-3 font-semibold text-slate-900 border-l border-slate-100">
                            <span>{record.name}</span>
                          </td>

                          {/* Date formatted as DD-MM-YYYY */}
                          <td className="py-2.5 px-3 text-slate-700 border-l border-slate-100 whitespace-nowrap font-medium">
                            {formatDateDDMMYYYY(record.date)}
                          </td>

                          {/* In-Cell Dropdown for Leave Type */}
                          <td className="py-2 px-3 border-l border-slate-100">
                            <select
                              value={record.leaveType}
                              disabled={!canEdit}
                              onChange={(e) => handleLeaveTypeChange(record.leaveId, e.target.value)}
                              className="w-full h-7 px-2 text-xs font-semibold rounded border border-slate-300 bg-white text-slate-800 hover:border-slate-400 disabled:opacity-60 focus:outline-none focus:ring-1 focus:ring-slate-800 cursor-pointer shadow-2xs"
                            >
                              {leaveTypeOptions.map((lt) => (
                                <option key={lt.value} value={lt.value}>
                                  {lt.label}
                                </option>
                              ))}
                            </select>
                          </td>

                          {/* In-Cell Editable Description */}
                          <td className="py-2 px-3 text-slate-700 border-l border-slate-100">
                            <input
                              type="text"
                              value={record.description}
                              disabled={!canEdit}
                              onChange={(e) => handleDescriptionChange(record.leaveId, e.target.value)}
                              onBlur={() => handleDescriptionBlur(record.leaveId)}
                              placeholder="Enter short description..."
                              className="w-full h-7 px-2 text-xs rounded border border-transparent hover:border-slate-300 focus:border-slate-400 focus:bg-white bg-transparent text-slate-800 focus:outline-none transition-colors disabled:opacity-60"
                            />
                          </td>

                          {/* Plain Whole Number Balance */}
                          <td className="py-2.5 px-3 text-center border-l border-slate-100 font-bold text-slate-800 font-mono text-xs">
                            {Math.round(balance)}
                          </td>

                          {/* Action Button: Remove */}
                          <td className="py-2.5 px-2.5 text-center border-l border-slate-100">
                            {canEdit && (
                              <button
                                type="button"
                                onClick={() => handleDeleteRecord(record.leaveId)}
                                title="Remove leave transaction"
                                className="p-1 rounded text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition-colors cursor-pointer"
                              >
                                <span className="material-symbols-outlined text-[16px]">delete</span>
                              </button>
                            )}
                          </td>
                        </tr>
                      )
                    })}

                    {/* Empty State */}
                    {displayedRecords.length === 0 && (
                      <tr>
                        <td colSpan={7} className="py-12 text-center text-slate-400">
                          <div className="flex flex-col items-center justify-center gap-1.5">
                            <span className="material-symbols-outlined text-[32px] text-slate-300">
                              event_available
                            </span>
                            <span className="text-xs font-medium text-slate-600">
                              No leave records found for {viewScope === 'selected-date' ? formattedSelectedDateHeader : `${currentMonthName} ${currentYear}`}
                            </span>
                            <button
                              type="button"
                              onClick={() => setShowAddModal(true)}
                              className="mt-2 text-xs text-rose-600 font-semibold hover:underline cursor-pointer"
                            >
                              + Add Leave on {selectedDateStr}
                            </button>
                          </div>
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>

              {/* Table Footer: Total Chauffeurs & Add New Leave */}
              <div className="px-4 py-2.5 border-t border-slate-200 bg-slate-50/60 flex items-center justify-between text-xs text-slate-600">
                <span className="font-semibold select-none">
                  Total Chauffeurs: {displayedRecords.length}
                </span>

                <button
                  type="button"
                  onClick={() => setShowAddModal(true)}
                  className="text-xs text-rose-600 hover:text-rose-700 font-semibold flex items-center gap-1 cursor-pointer"
                >
                  <span className="material-symbols-outlined text-[15px]">add</span>
                  <span>Add New Leave</span>
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* ── 4. Modal: Add Leave Transaction Input with Date Range Picker (img2) ── */}
      {showAddModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-3 sm:p-4">
          <div className="w-full max-w-xl sm:max-w-2xl bg-white rounded-xl shadow-2xl border border-slate-200 overflow-visible min-h-[460px] flex flex-col animate-in fade-in duration-150">
            {/* Header */}
            <div className="px-5 py-3.5 bg-slate-50 border-b border-slate-200 flex items-center justify-between shrink-0 rounded-t-xl">
              <div className="flex items-center gap-2">
                <span className="material-symbols-outlined text-rose-600 text-[20px]">calendar_add_on</span>
                <h3 className="text-sm font-bold text-slate-900">Add Chauffeur Leave Transaction</h3>
              </div>
              <button
                type="button"
                onClick={() => setShowAddModal(false)}
                className="text-slate-400 hover:text-slate-600 cursor-pointer text-lg leading-none p-1"
              >
                ✕
              </button>
            </div>

            {/* Form */}
            <div className="p-5 space-y-4 overflow-visible flex-1">
              {/* Chauffeur Select (Whole number balance) */}
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Chauffeur / Employee <span className="text-rose-500">*</span>
                </label>
                <select
                  value={newLeaveDriverId}
                  onChange={(e) => setNewLeaveDriverId(e.target.value)}
                  className="w-full h-8 px-2.5 text-xs rounded-lg border border-slate-300 bg-white text-slate-800 focus:outline-none focus:ring-1 focus:ring-rose-600 shadow-2xs"
                >
                  {chauffeurs.map((emp) => {
                    const balance = driverBalances.get(emp.employeeNo)?.closing ?? emp.basePaidLeave
                    return (
                      <option key={emp.id} value={String(emp.id)}>
                        {emp.name} ({emp.mobile || emp.employeeNo}) — Balance: {Math.round(balance)}
                      </option>
                    )
                  })}
                </select>
              </div>

              {/* Date Range Selector Bar (img1, img2, and floating popover img3) */}
              <div className="relative" ref={pickerDropdownRef}>
                <div className="flex items-center justify-between mb-2">
                  <label className="block text-xs font-semibold text-slate-700">
                    Leave Dates <span className="text-rose-500">*</span>
                  </label>
                  <span className="text-[11px] font-semibold text-[#134e4a] bg-[#a3e8dd]/40 border border-[#227b75]/30 px-2 py-0.5 rounded">
                    {selectedRangeDatesCount} {selectedRangeDatesCount === 1 ? 'Day' : 'Days'} Selected
                  </span>
                </div>

                {/* Underlined Date Inputs Bar (img1 / img2) */}
                <div className="flex items-center gap-4 py-2 px-1">
                  {/* Start Date: img1 (gray line) vs img2 (blue line with cursor) */}
                  <div
                    onClick={() => {
                      setActiveDateInput('start')
                      setIsPickerOpen(true)
                    }}
                    className={`cursor-pointer transition-all pb-1 min-w-[100px] text-center flex items-center justify-center gap-0.5 select-none ${
                      isPickerOpen && activeDateInput === 'start'
                        ? 'border-b-2 border-blue-600 text-slate-900 font-bold'
                        : 'border-b border-slate-300 text-slate-700 hover:border-slate-500 font-medium'
                    }`}
                  >
                    <span className="text-xs font-mono">
                      {formatSlashDate(rangeStartDate) || 'DD/MM/YYYY'}
                    </span>
                    {isPickerOpen && activeDateInput === 'start' && (
                      <span className="text-blue-600 font-bold text-xs animate-pulse leading-none">|</span>
                    )}
                  </div>

                  {/* Center Arrow */}
                  <span className="text-slate-400 font-bold text-sm select-none">→</span>

                  {/* End Date: img1 (gray line) vs img2 (blue line with cursor) */}
                  <div
                    onClick={() => {
                      setActiveDateInput('end')
                      setIsPickerOpen(true)
                    }}
                    className={`cursor-pointer transition-all pb-1 min-w-[100px] text-center flex items-center justify-center gap-0.5 select-none ${
                      isPickerOpen && activeDateInput === 'end'
                        ? 'border-b-2 border-blue-600 text-slate-900 font-bold'
                        : 'border-b border-slate-300 text-slate-700 hover:border-slate-500 font-medium'
                    }`}
                  >
                    <span className="text-xs font-mono">
                      {formatSlashDate(rangeEndDate) || 'DD/MM/YYYY'}
                    </span>
                    {isPickerOpen && activeDateInput === 'end' && (
                      <span className="text-blue-600 font-bold text-xs animate-pulse leading-none">|</span>
                    )}
                  </div>
                </div>

                {/* Floating Dual Month Calendar Card (img3 - floats over existing card) */}
                {isPickerOpen && (
                  <div className="absolute left-0 top-full mt-1.5 z-50 bg-white border border-slate-300 rounded-lg shadow-2xl p-3.5 select-none w-full max-w-[560px] animate-in fade-in duration-150">
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                      {/* ── Left Month ── */}
                      <div>
                        {/* Month Header: < Month Year */}
                        <div className="flex items-center justify-between pb-2">
                          <button
                            type="button"
                            onClick={handlePickerPrevMonth}
                            className="h-6 w-6 rounded border border-slate-200 hover:bg-slate-100 text-slate-600 flex items-center justify-center text-xs font-bold cursor-pointer transition-colors"
                            title="Previous Month"
                          >
                            ←
                          </button>
                          <span className="text-xs font-bold text-slate-800">
                            {monthNames[leftMonthIndex]} {leftYear}
                          </span>
                          <div className="w-6" />
                        </div>

                        {/* Day Headers: Su Mo Tu We Th Fr Sa */}
                        <div className="grid grid-cols-7 text-center text-[10px] font-semibold text-slate-500 pb-1">
                          {DAYS_SHORT_HEADER.map((d) => (
                            <div key={d}>{d}</div>
                          ))}
                        </div>

                        {/* Days Grid */}
                        <div className="grid grid-cols-7 border-t border-l border-slate-200">
                          {/* Start empty padding */}
                          {Array.from({ length: leftFirstDay }).map((_, i) => (
                            <div key={`left-pad-${i}`} className="h-7 border-r border-b border-slate-200 bg-slate-50/20" />
                          ))}

                          {/* Days of left month */}
                          {Array.from({ length: leftDaysCount }).map((_, i) => {
                            const day = i + 1
                            const dateStr = `${leftYear}-${String(leftMonthIndex + 1).padStart(2, '0')}-${String(day).padStart(2, '0')}`
                            const isStart = dateStr === rangeStartDate
                            const isEnd = dateStr === rangeEndDate
                            const effectiveEnd = rangeEndDate || (activeDateInput === 'end' && hoverDate ? hoverDate : null)
                            const isInRange =
                              rangeStartDate &&
                              effectiveEnd &&
                              ((dateStr > rangeStartDate && dateStr < effectiveEnd) ||
                               (dateStr < rangeStartDate && dateStr > effectiveEnd))

                            return (
                              <button
                                key={dateStr}
                                type="button"
                                onClick={() => handlePickerCellClick(dateStr)}
                                onMouseEnter={() => setHoverDate(dateStr)}
                                className={`h-7 border-r border-b border-slate-200 text-xs transition-colors flex items-center justify-center font-medium cursor-pointer ${
                                  isStart || isEnd
                                    ? 'bg-[#227b75] text-white font-bold'
                                    : isInRange
                                    ? 'bg-[#a3e8dd] text-[#134e4a] font-semibold'
                                    : 'bg-white text-slate-700 hover:bg-slate-100'
                                }`}
                              >
                                {day}
                              </button>
                            )
                          })}
                        </div>
                      </div>

                      {/* ── Right Month ── */}
                      <div>
                        {/* Month Header: Month Year > */}
                        <div className="flex items-center justify-between pb-2">
                          <div className="w-6" />
                          <span className="text-xs font-bold text-slate-800">
                            {monthNames[rightMonthIndex]} {rightYear}
                          </span>
                          <button
                            type="button"
                            onClick={handlePickerNextMonth}
                            className="h-6 w-6 rounded border border-slate-200 hover:bg-slate-100 text-slate-600 flex items-center justify-center text-xs font-bold cursor-pointer transition-colors"
                            title="Next Month"
                          >
                            →
                          </button>
                        </div>

                        {/* Day Headers: Su Mo Tu We Th Fr Sa */}
                        <div className="grid grid-cols-7 text-center text-[10px] font-semibold text-slate-500 pb-1">
                          {DAYS_SHORT_HEADER.map((d) => (
                            <div key={d}>{d}</div>
                          ))}
                        </div>

                        {/* Days Grid */}
                        <div className="grid grid-cols-7 border-t border-l border-slate-200">
                          {/* Start empty padding */}
                          {Array.from({ length: rightFirstDay }).map((_, i) => (
                            <div key={`right-pad-${i}`} className="h-7 border-r border-b border-slate-200 bg-slate-50/20" />
                          ))}

                          {/* Days of right month */}
                          {Array.from({ length: rightDaysCount }).map((_, i) => {
                            const day = i + 1
                            const dateStr = `${rightYear}-${String(rightMonthIndex + 1).padStart(2, '0')}-${String(day).padStart(2, '0')}`
                            const isStart = dateStr === rangeStartDate
                            const isEnd = dateStr === rangeEndDate
                            const effectiveEnd = rangeEndDate || (activeDateInput === 'end' && hoverDate ? hoverDate : null)
                            const isInRange =
                              rangeStartDate &&
                              effectiveEnd &&
                              ((dateStr > rangeStartDate && dateStr < effectiveEnd) ||
                               (dateStr < rangeStartDate && dateStr > effectiveEnd))

                            return (
                              <button
                                key={dateStr}
                                type="button"
                                onClick={() => handlePickerCellClick(dateStr)}
                                onMouseEnter={() => setHoverDate(dateStr)}
                                className={`h-7 border-r border-b border-slate-200 text-xs transition-colors flex items-center justify-center font-medium cursor-pointer ${
                                  isStart || isEnd
                                    ? 'bg-[#227b75] text-white font-bold'
                                    : isInRange
                                    ? 'bg-[#a3e8dd] text-[#134e4a] font-semibold'
                                    : 'bg-white text-slate-700 hover:bg-slate-100'
                                }`}
                              >
                                {day}
                              </button>
                            )
                          })}
                        </div>
                      </div>
                    </div>
                  </div>
                )}
              </div>

              {/* Leave Type Dropdown (Only "(0.5 Day Deducted)" kept, "(1.0 Day Deducted)" removed) */}
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Leave Type <span className="text-rose-500">*</span>
                </label>
                <select
                  value={newLeaveType}
                  onChange={(e) => setNewLeaveType(e.target.value)}
                  className="w-full h-8 px-2.5 text-xs rounded-lg border border-slate-300 bg-white text-slate-800 focus:outline-none focus:ring-1 focus:ring-rose-600 shadow-2xs"
                >
                  {leaveTypeOptions.map((lt) => (
                    <option key={lt.value} value={lt.value}>
                      {lt.label}
                    </option>
                  ))}
                </select>
              </div>

              {/* Description Input */}
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Description / Reason
                </label>
                <input
                  type="text"
                  placeholder="e.g. Medical recovery, Family function..."
                  value={newLeaveDesc}
                  onChange={(e) => setNewLeaveDesc(e.target.value)}
                  className="w-full h-8 px-3 text-xs rounded-lg border border-slate-300 bg-white text-slate-800 focus:outline-none focus:ring-1 focus:ring-rose-600 shadow-2xs"
                />
              </div>
            </div>

            {/* Modal Actions */}
            <div className="px-5 py-3 bg-slate-50 border-t border-slate-200 flex items-center justify-end gap-2 shrink-0">
              <button
                type="button"
                onClick={() => setShowAddModal(false)}
                className="px-3.5 py-1.5 text-xs font-semibold rounded-lg border border-slate-300 bg-white text-slate-700 hover:bg-slate-50 transition-colors cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleAddNewLeave}
                disabled={isSaving}
                className="px-4 py-1.5 text-xs font-semibold rounded-lg bg-rose-600 text-white hover:bg-rose-700 disabled:opacity-60 transition-colors shadow-2xs cursor-pointer flex items-center gap-1.5"
              >
                <span className="material-symbols-outlined text-[15px]">check</span>
                <span>{isSaving ? 'Saving...' : 'Save Leave'}</span>
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
