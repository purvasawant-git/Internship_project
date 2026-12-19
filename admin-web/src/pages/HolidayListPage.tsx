import { useState, useMemo, useRef, useEffect, useCallback } from 'react'
import { apiClient } from '../api/client'
import { useAuth } from '../auth/AuthContext'
import { useToast } from '../components/common/Toast'
import { getTodayIst } from '../utils/dateUtils'
import { useScopedBranchesAndCategories } from '../hooks/useScopedBranchesAndCategories'
import { PageHelpBanner, ShowHelpButton } from '../components/common/PageHelpBanner'

export interface HolidayItem {
  id: number
  occasion: string // Name of holiday, e.g. "Republic Day"
  dateStr: string // "YYYY-MM-DD", e.g. "2026-01-26"
  formattedDate: string // e.g. "26 Jan 2026"
  day: string // e.g. "Monday", "Wednesday", etc.
  categoryId: number | null
  category: string // "All Categories" or ride category name
  branchId: number | null
  location: string // "All Branches" or branch name
  isNational: boolean
}

interface PendingHolidayItem {
  tempId: string
  name: string
  dateStr: string
  formattedDate: string
}

const PERIOD_OPTIONS = [
  'Jan 2024 - Dec 2024',
  'Jan 2025 - Dec 2025',
  'Jan 2026 - Dec 2026',
  'Jan 2027 - Dec 2027',
]

const DAYS_OF_WEEK = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']

// Helper to format Date string
function formatDisplayDate(year: number, month: number, day: number): { dateStr: string; formattedDate: string; dayName: string } {
  const d = new Date(year, month, day)
  const yyyy = d.getFullYear()
  const mm = String(d.getMonth() + 1).padStart(2, '0')
  const dd = String(d.getDate()).padStart(2, '0')
  const dateStr = `${yyyy}-${mm}-${dd}`

  const monthNamesShort = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
  const formattedDate = `${dd} ${monthNamesShort[d.getMonth()]} ${yyyy}`

  const fullDayNames = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday']
  return { dateStr, formattedDate, dayName: fullDayNames[d.getDay()] }
}

export default function HolidayListPage() {
  const { user } = useAuth()
  const { showToast } = useToast()
  const canManageHolidays =
    (user?.role || '').toLowerCase() === 'super_admin' ||
    (user?.role || '').toLowerCase() === 'branch_admin'

  const todayIst = useMemo(() => getTodayIst(), [])
  const initialYear = Number(todayIst.slice(0, 4))
  const initialMonth = Number(todayIst.slice(5, 7)) - 1

  // ── State ──
  const {
    branches,
    categories,
    selectedBranch,
    setSelectedBranch,
    isBranchLocked,
  } = useScopedBranchesAndCategories()
  const [holidays, setHolidays] = useState<HolidayItem[]>([])
  const [selectedPeriod, setSelectedPeriod] = useState<string>(`Jan ${initialYear} - Dec ${initialYear}`)
  const [selectedCategory, setSelectedCategory] = useState<string>('All Categories')
  const [searchQuery, setSearchQuery] = useState<string>('')
  const [viewScope, setViewScope] = useState<'year' | 'month'>('year')

  // Calendar Navigation State
  const [currentYear, setCurrentYear] = useState<number>(initialYear)
  const [currentMonth, setCurrentMonth] = useState<number>(initialMonth)
  const [selectedDateStr, setSelectedDateStr] = useState<string>(todayIst)

  // Holiday text input for inline editor on the left calendar
  const [holidayTextInput, setHolidayTextInput] = useState<string>('')
  // Active date for floating inline holiday editor popup (opened via "+ Add")
  const [editingHolidayDateStr, setEditingHolidayDateStr] = useState<string | null>(null)

  // Category Carousel Ref & Scroll Handler (< and >) in Table Card
  const tableCategoryCarouselRef = useRef<HTMLDivElement>(null)
  const handleScrollCategories = (direction: 'left' | 'right') => {
    const scrollAmount = direction === 'left' ? -150 : 150
    if (tableCategoryCarouselRef.current) {
      tableCategoryCarouselRef.current.scrollBy({ left: scrollAmount, behavior: 'smooth' })
    }
  }

  // Add Holidays Modal state (matches wireframe: scoped Branch & Category, single Date, Review list, Issue to Drivers)
  const isSuperAdmin = (user?.role || '').toLowerCase() === 'super_admin'
  const [showAddHolidaysModal, setShowAddHolidaysModal] = useState<boolean>(false)
  const [modalBranchId, setModalBranchId] = useState<string>('')
  const [modalCategoryId, setModalCategoryId] = useState<string>('')
  const [modalHolidayName, setModalHolidayName] = useState<string>('')
  const [modalHolidayDate, setModalHolidayDate] = useState<string>(todayIst)
  const [pendingHolidays, setPendingHolidays] = useState<PendingHolidayItem[]>([])

  const [isSaving, setIsSaving] = useState<boolean>(false)
  const [isRefreshing, setIsRefreshing] = useState<boolean>(false)
  const [showHelp, setShowHelp] = useState<boolean>(false)

  const fetchHolidays = useCallback(async () => {
    setIsRefreshing(true)
    try {
      const res = await apiClient.get<Array<{
        id: number
        date: string
        name: string
        branch_id: number | null
        branch_name: string
        ride_category_id: number | null
        ride_category_name?: string
        is_national: boolean
      }>>('/v1/admin/attendance-config/holidays')
      const items = Array.isArray(res.data) ? res.data : []
      const mapped: HolidayItem[] = items.map((h) => {
        const [y, m, d] = h.date.split('-').map(Number)
        const { dateStr, formattedDate, dayName } = formatDisplayDate(y, m - 1, d)
        return {
          id: h.id,
          occasion: h.name,
          dateStr,
          formattedDate,
          day: dayName,
          categoryId: h.ride_category_id ?? null,
          category: h.ride_category_name || (h.ride_category_id ? 'Category' : 'All'),
          branchId: h.branch_id ?? null,
          location: h.branch_name || 'All Branches',
          isNational: h.is_national,
        }
      })
      setHolidays(mapped)
    } catch (err: any) {
      showToast(err.response?.data?.detail || 'Failed to load holidays.', 'error')
    } finally {
      setIsRefreshing(false)
    }
  }, [showToast])

  useEffect(() => {
    fetchHolidays()
  }, [fetchHolidays])

  useEffect(() => {
    const onTabActivated = (e: Event) => {
      const detail = (e as CustomEvent<{ pathname?: string }>).detail
      if (detail?.pathname === '/chauffeur/admin-tools/holidays') {
        fetchHolidays()
      }
    }
    window.addEventListener('tab:activated', onTabActivated)
    return () => window.removeEventListener('tab:activated', onTabActivated)
  }, [fetchHolidays])

  const categoryOptions = useMemo(() => {
    const filtered =
      selectedBranch === 'All'
        ? categories
        : categories.filter((c) => String(c.branch_id ?? '') === selectedBranch)
    return ['All Categories', ...Array.from(new Set(filtered.map((c) => c.name)))]
  }, [categories, selectedBranch])

  useEffect(() => {
    if (selectedCategory !== 'All Categories' && !categoryOptions.includes(selectedCategory)) {
      setSelectedCategory('All Categories')
    }
  }, [categoryOptions, selectedCategory])

  // Sync year when Period changes
  const handlePeriodChange = (val: string) => {
    setSelectedPeriod(val)
    const match = val.match(/\d{4}/g)
    if (match && match[0]) {
      const yr = parseInt(match[0], 10)
      setCurrentYear(yr)
    }
  }

  // Month Names
  const monthNames = [
    'January', 'February', 'March', 'April', 'May', 'June',
    'July', 'August', 'September', 'October', 'November', 'December',
  ]
  const currentMonthName = monthNames[currentMonth]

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
    const now = new Date()
    setCurrentYear(now.getFullYear())
    setCurrentMonth(now.getMonth())
    const yyyy = now.getFullYear()
    const mm = String(now.getMonth() + 1).padStart(2, '0')
    const dd = String(now.getDate()).padStart(2, '0')
    setSelectedDateStr(`${yyyy}-${mm}-${dd}`)
  }

  // Generate Calendar Days (42 cells: 6 rows x 7 cols)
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

    // Previous month padding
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
    const totalCells = cells.length > 35 ? 42 : 35
    const remaining = totalCells - cells.length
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

  // Map of Holidays by Date String (for fast calendar lookup)
  const holidaysByDate = useMemo(() => {
    const map = new Map<string, HolidayItem[]>()
    holidays.forEach((h) => {
      if (selectedCategory !== 'All Categories' && h.category !== 'All' && h.category !== 'All Categories' && h.category !== selectedCategory) {
        return
      }
      if (selectedBranch !== 'All' && h.branchId !== null && String(h.branchId) !== selectedBranch) {
        return
      }
      const list = map.get(h.dateStr) || []
      list.push(h)
      map.set(h.dateStr, list)
    })
    return map
  }, [holidays, selectedCategory, selectedBranch])

  // Filtered Holidays for the Right Table
  const displayedHolidays = useMemo(() => {
    return holidays
      .filter((h) => {
        if (viewScope === 'month') {
          const itemMonth = h.dateStr.slice(0, 7)
          const curMonthStr = `${currentYear}-${String(currentMonth + 1).padStart(2, '0')}`
          if (itemMonth !== curMonthStr) return false
        } else {
          if (!h.dateStr.startsWith(`${currentYear}-`)) return false
        }

        if (selectedCategory !== 'All Categories') {
          if (h.category !== 'All' && h.category !== 'All Categories' && h.category !== selectedCategory) {
            return false
          }
        }

        if (selectedBranch !== 'All') {
          if (h.branchId !== null && String(h.branchId) !== selectedBranch) {
            return false
          }
        }

        if (searchQuery.trim()) {
          const q = searchQuery.toLowerCase()
          const matchOccasion = h.occasion.toLowerCase().includes(q)
          const matchDate = h.formattedDate.toLowerCase().includes(q)
          const matchDay = h.day.toLowerCase().includes(q)
          const matchCat = h.category.toLowerCase().includes(q)
          if (!matchOccasion && !matchDate && !matchDay && !matchCat) {
            return false
          }
        }

        return true
      })
      .sort((a, b) => a.dateStr.localeCompare(b.dateStr))
  }, [holidays, viewScope, currentYear, currentMonth, selectedCategory, selectedBranch, searchQuery])

  // Click on a day box in the Calendar: Select date ONLY (does NOT open popup text box)
  const handleDayBoxClick = (dateStr: string) => {
    setSelectedDateStr(dateStr)
    // If popup was open for a different day, close it
    if (editingHolidayDateStr && editingHolidayDateStr !== dateStr) {
      setEditingHolidayDateStr(null)
    }
    const existing = holidays.find((h) => h.dateStr === dateStr)
    if (existing) {
      setHolidayTextInput(existing.occasion)
    } else {
      setHolidayTextInput('')
    }
  }

  // Open the floating input box when "+ Add" or an existing holiday is clicked
  const handleOpenAddHoliday = (dateStr: string, existingOccasion?: string) => {
    setSelectedDateStr(dateStr)
    setHolidayTextInput(existingOccasion ?? '')
    setEditingHolidayDateStr(dateStr)
  }

  // Save or Update Holiday from inline input box
  const handleSaveInlineHoliday = async () => {
    if (!canManageHolidays) return
    if (!selectedDateStr || !holidayTextInput.trim()) {
      showToast('Please enter a holiday name', 'error')
      return
    }

    const name = holidayTextInput.trim()
    const existing = holidays.find((h) => h.dateStr === selectedDateStr)
    setIsSaving(true)
    try {
      if (existing) {
        await apiClient.put(`/v1/admin/holidays/${existing.id}`, { name })
        showToast(`Updated holiday "${name}"`, 'success')
      } else {
        const branchId = selectedBranch !== 'All' ? Number(selectedBranch) : null
        const matchedCat =
          selectedCategory !== 'All Categories'
            ? categories.find((c) => c.name === selectedCategory)
            : undefined
        const catId = matchedCat ? matchedCat.id : null
        await apiClient.post('/v1/admin/attendance-config/holidays', {
          date: selectedDateStr,
          name,
          branch_id: branchId,
          ride_category_id: catId,
          is_national: branchId === null && catId === null,
        })
        showToast(`Added holiday "${name}"`, 'success')
      }
      setEditingHolidayDateStr(null)
      await fetchHolidays()
    } catch (err: any) {
      showToast(err.response?.data?.detail || 'Failed to save holiday.', 'error')
    } finally {
      setIsSaving(false)
    }
  }

  // Remove Holiday for currently selected date
  const handleDeleteInlineHoliday = async () => {
    if (!selectedDateStr) return
    const existing = holidays.find((h) => h.dateStr === selectedDateStr)
    if (existing) {
      await handleDeleteHoliday(existing.id)
      setHolidayTextInput('')
      setEditingHolidayDateStr(null)
    }
  }

  // Remove Holiday from day box editor or right table
  const handleDeleteHoliday = async (id: number) => {
    if (!canManageHolidays) return
    const item = holidays.find((h) => h.id === id)
    try {
      await apiClient.delete(`/v1/admin/holidays/${id}`)
      showToast(`Removed "${item?.occasion || 'Holiday'}" from Holiday List`, 'info')
      if (item && item.dateStr === selectedDateStr) {
        setHolidayTextInput('')
      }
      await fetchHolidays()
    } catch (err: any) {
      showToast(err.response?.data?.detail || 'Failed to delete holiday.', 'error')
    }
  }

  const filteredModalCategories = useMemo(() => {
    if (!modalBranchId) return categories
    return categories.filter((c) => String(c.branch_id ?? '') === modalBranchId)
  }, [categories, modalBranchId])

  const hasScopedCategories =
    !isSuperAdmin && Array.isArray(user?.allowed_category_ids) && user.allowed_category_ids.length > 0
  const isCategoryLocked = hasScopedCategories && filteredModalCategories.length <= 1

  const initModalScopeDefaults = useCallback(() => {
    if (isSuperAdmin) {
      setModalBranchId('')
      setModalCategoryId('')
    } else {
      const defBranch = branches[0] ? String(branches[0].id) : ''
      setModalBranchId(defBranch)
      const branchCats = defBranch
        ? categories.filter((c) => String(c.branch_id ?? '') === defBranch)
        : categories
      if (hasScopedCategories && branchCats.length === 1) {
        setModalCategoryId(String(branchCats[0].id))
      } else {
        setModalCategoryId('')
      }
    }
  }, [isSuperAdmin, branches, categories, hasScopedCategories])

  useEffect(() => {
    if (
      modalCategoryId &&
      !filteredModalCategories.some((c) => String(c.id) === modalCategoryId)
    ) {
      setModalCategoryId('')
    }
  }, [filteredModalCategories, modalCategoryId])

  const handleAddToPendingList = () => {
    const name = modalHolidayName.trim()
    if (!name || !modalHolidayDate) {
      showToast('Please enter both holiday name and date.', 'error')
      return
    }
    if (pendingHolidays.some((p) => p.dateStr === modalHolidayDate && p.name.toLowerCase() === name.toLowerCase())) {
      showToast('This holiday is already in the review list.', 'info')
      return
    }
    const [y, m, d] = modalHolidayDate.split('-').map(Number)
    const { formattedDate } = formatDisplayDate(y, m - 1, d)
    setPendingHolidays((prev) => [
      ...prev,
      {
        tempId: `${modalHolidayDate}-${Date.now()}`,
        name,
        dateStr: modalHolidayDate,
        formattedDate,
      },
    ])
    setModalHolidayName('')
  }

  const handleRemovePendingHoliday = (tempId: string) => {
    setPendingHolidays((prev) => prev.filter((p) => p.tempId !== tempId))
  }

  const handleIssueHolidaysToDrivers = async () => {
    if (!canManageHolidays || pendingHolidays.length === 0) return
    const branchId = modalBranchId ? Number(modalBranchId) : null
    const catId = modalCategoryId ? Number(modalCategoryId) : null

    setIsSaving(true)
    try {
      await apiClient.post('/v1/admin/attendance-config/holidays', {
        holidays: pendingHolidays.map((p) => ({
          name: p.name,
          date: p.dateStr,
          branch_id: branchId,
          ride_category_id: catId,
          is_national: branchId === null && catId === null,
        })),
      })
      showToast(`Issued ${pendingHolidays.length} holiday(s) to drivers.`, 'success')
      setPendingHolidays([])
      setShowAddHolidaysModal(false)
      await fetchHolidays()
    } catch (err: any) {
      showToast(err.response?.data?.detail || 'Failed to issue holidays.', 'error')
    } finally {
      setIsSaving(false)
    }
  }

  // Export to Excel / CSV
  const handleExportToExcel = () => {
    const headers = ['#', 'Date', 'Day', 'Holiday Name', 'Category', 'Location']
    const rows = displayedHolidays.map((h, i) => [
      i + 1,
      h.formattedDate,
      h.day,
      `"${h.occasion.replace(/"/g, '""')}"`,
      h.category,
      h.location,
    ])
    const csvContent = [headers.join(','), ...rows.map((r) => r.join(','))].join('\n')
    const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `Holiday_List_${currentYear}_${Date.now()}.csv`
    document.body.appendChild(link)
    link.click()
    document.body.removeChild(link)
    URL.revokeObjectURL(url)
    showToast(`Exported ${displayedHolidays.length} holiday(s) to CSV`, 'success')
  }

  // Refresh
  const handleRefresh = async () => {
    await fetchHolidays()
    showToast('Holiday calendar refreshed', 'info')
  }

  return (
    <div className="flex flex-col min-h-full bg-slate-50 font-sans">
      {/* ── 1. Top Header Bar: Path String + Action Buttons (SAVE, EXPORT, LOGS, REFRESH) ── */}
      <div className="px-4 sm:px-6 py-3 bg-white border-b border-slate-200 flex flex-wrap items-center justify-between gap-3">
        {/* Breadcrumb Path with "/" separator */}
        <div className="flex items-center gap-1.5 text-xs text-slate-500 font-medium select-none">
          <span className="text-slate-400">Home</span>
          <span className="text-slate-300">/</span>
          <span className="text-slate-500">Chauffeur Management</span>
          <span className="text-slate-300">/</span>
          <span className="text-slate-500">Admin Tools</span>
          <span className="text-slate-300">/</span>
          <span className="text-slate-900 font-bold">Holiday List</span>
        </div>

        {/* Action Buttons: Refresh & Show Help */}
        <div className="flex items-center gap-2">
          {/* Refresh Icon Button */}
          <button
            type="button"
            onClick={handleRefresh}
            title="Refresh holiday data"
            className={`h-9 w-9 flex items-center justify-center rounded-[6px] border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 transition-colors shadow-2xs cursor-pointer ${
              isRefreshing ? 'animate-spin text-rose-600' : ''
            }`}
          >
            <span className="material-symbols-outlined text-[17px]">refresh</span>
          </button>

          {/* Show Help Button */}
          <ShowHelpButton isOpen={showHelp} onToggle={() => setShowHelp((prev) => !prev)} />
        </div>
      </div>

      {/* ── Help / Description Banner (Toggled via 'Show Help') ── */}
      <PageHelpBanner isOpen={showHelp} onClose={() => setShowHelp(false)}>
        The <strong className="font-semibold text-slate-800">Holiday List</strong> page displays all the holidays declared for the year. You can also manage the Holiday calendar here. You may define the same holidays across the organization or have a different list across various employee categories (Location, Factory, and so on).
      </PageHelpBanner>

      {/* ── 2. Top Filter Bar: Period, Branches, Add Holidays ── */}
      <div className="px-4 sm:px-6 py-3 bg-white border-b border-slate-200 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-3">
          {/* Period Dropdown */}
          <div className="relative">
            <select
              value={selectedPeriod}
              onChange={(e) => handlePeriodChange(e.target.value)}
              className="h-9 pl-3 pr-8 text-[13px] rounded-[6px] border border-slate-300 bg-white text-slate-800 font-medium focus:outline-none focus:ring-1 focus:ring-slate-800 cursor-pointer shadow-2xs"
            >
              {PERIOD_OPTIONS.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
          </div>

          {/* Branch Dropdown */}
          <div className="relative">
            <select
              value={selectedBranch}
              disabled={isBranchLocked}
              onChange={(e) => setSelectedBranch(e.target.value)}
              title="Filter holidays by branch"
              className="h-9 pl-3 pr-8 text-[13px] rounded-[6px] border border-slate-300 bg-white text-slate-700 font-medium focus:outline-none focus:ring-1 focus:ring-slate-800 cursor-pointer shadow-2xs disabled:bg-slate-100 disabled:text-slate-500"
            >
              {!isBranchLocked && <option value="All">All Branches</option>}
              {branches.map((b) => (
                <option key={b.id} value={String(b.id)}>
                  {b.name}
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* Add Holidays Button (Branch Admin / Super Admin only) */}
        {canManageHolidays && (
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => {
                initModalScopeDefaults()
                setModalHolidayDate(selectedDateStr || todayIst)
                setShowAddHolidaysModal(true)
              }}
              title="Add or issue holidays to drivers"
              className="h-9 px-3.5 text-[13px] font-semibold rounded-[6px] bg-rose-50 text-rose-700 border border-rose-200 hover:bg-rose-100/70 transition-colors cursor-pointer flex items-center gap-1.5 shadow-2xs"
            >
              <span className="material-symbols-outlined text-[16px]">library_add</span>
              <span>Add Holidays</span>
            </button>
          </div>
        )}
      </div>

      {/* ── 3. Main Split Workspace: Left Calendar & Right Summary Table ── */}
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
                title="Jump to current date"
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
                {calendarDays.map((cell, cellIdx) => {
                  const dayHolidays = holidaysByDate.get(cell.dateStr) || []
                  const isHoliday = dayHolidays.length > 0
                  const isSelected = selectedDateStr === cell.dateStr
                  const colIdx = cellIdx % 7
                  const rowIdx = Math.floor(cellIdx / 7)
                  const isRightEdge = colIdx >= 4
                  const isBottomRow = rowIdx >= 4

                  return (
                    <div
                      key={cell.dateStr}
                      role="button"
                      tabIndex={0}
                      onClick={() => handleDayBoxClick(cell.dateStr)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' || e.key === ' ') {
                          if (e.target === e.currentTarget) {
                            handleDayBoxClick(cell.dateStr)
                          }
                        }
                      }}
                      className={`relative group min-h-[68px] sm:min-h-[76px] p-2 text-left flex flex-col justify-between transition-all cursor-pointer ${
                        isHoliday && cell.isCurrentMonth
                          ? isSelected
                            ? 'bg-purple-100 ring-2 ring-inset ring-purple-600 font-bold'
                            : 'bg-purple-50/80 hover:bg-purple-100/70 border-purple-200/60'
                          : isSelected
                          ? 'bg-[#fef9c3] ring-1 ring-inset ring-amber-300 font-semibold'
                          : cell.isCurrentMonth
                          ? 'bg-white hover:bg-slate-50'
                          : 'bg-slate-50/50 opacity-40 hover:opacity-70'
                      }`}
                    >
                      {/* Day Number + Holiday Badge icon */}
                      <div className="flex items-center justify-between w-full">
                        <span
                          className={`text-[14px] font-semibold leading-none ${
                            !cell.isCurrentMonth
                              ? 'text-slate-400 font-normal'
                              : isHoliday
                              ? 'text-purple-950 font-bold'
                              : isSelected
                              ? 'text-slate-900 font-bold'
                              : 'text-slate-700'
                          }`}
                        >
                          {cell.dayNumber}
                        </span>

                        {isHoliday && cell.isCurrentMonth && (
                          <span className="inline-flex items-center justify-center w-4 h-4 rounded-full bg-purple-600 text-white text-[9px] font-bold shadow-2xs shrink-0">
                            ★
                          </span>
                        )}
                      </div>

                      {/* Holiday Name Display in the Day-Box */}
                      {isHoliday && cell.isCurrentMonth && (
                        <div className="mt-1 flex flex-col gap-0.5">
                          {dayHolidays.slice(0, 2).map((h) => (
                            <button
                              key={h.id}
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation()
                                handleOpenAddHoliday(cell.dateStr, h.occasion)
                              }}
                              className="block w-full text-left truncate text-[10px] font-semibold text-purple-800 bg-purple-200/70 hover:bg-purple-200 rounded px-1 py-0.5 leading-tight cursor-pointer"
                              title={`Click to edit: ${h.occasion} (${h.category})`}
                            >
                              {h.occasion}
                            </button>
                          ))}
                        </div>
                      )}

                      {/* "+ Add" button inside yellow box / selected date (or hover) - size increased by ~1.5 */}
                      {cell.isCurrentMonth && (isSelected || !isHoliday) && (
                        <div className={`mt-1 ${isSelected ? 'block' : 'hidden group-hover:block'}`}>
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation()
                              handleOpenAddHoliday(cell.dateStr)
                            }}
                            className="inline-flex items-center gap-0.5 text-[10.5px] font-semibold text-amber-900 bg-amber-200/80 hover:bg-amber-300 active:bg-amber-400 rounded px-2 py-0.5 cursor-pointer shadow-2xs transition-colors select-none"
                            title={`Add holiday on ${cell.dateStr}`}
                          >
                            + Add
                          </button>
                        </div>
                      )}

                      {/* Floating Input Bar above calendar when "+Add" is clicked */}
                      {editingHolidayDateStr === cell.dateStr && cell.isCurrentMonth && (
                        <div
                          className={`absolute ${
                            isBottomRow ? 'bottom-full mb-1.5' : 'top-full mt-1.5'
                          } ${
                            isRightEdge ? 'right-0' : 'left-0'
                          } z-50 bg-white border border-slate-300 rounded-lg shadow-xl p-2 pt-2.5 flex items-center gap-1.5 min-w-[220px] sm:min-w-[260px] animate-in fade-in duration-100`}
                          onClick={(e) => e.stopPropagation()}
                        >
                          {/* Cross sign on right top corner to close the box if not needed */}
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation()
                              setEditingHolidayDateStr(null)
                            }}
                            className="absolute -top-2 -right-2 w-5 h-5 bg-white border border-slate-300 rounded-full flex items-center justify-center text-slate-500 hover:text-slate-800 hover:bg-slate-50 text-[11px] font-bold shadow-xs cursor-pointer z-10 transition-colors"
                            title="Close"
                          >
                            ✕
                          </button>

                          <input
                            type="text"
                            autoFocus
                            value={holidayTextInput}
                            onChange={(e) => setHolidayTextInput(e.target.value)}
                            onKeyDown={(e) => {
                              if (e.key === 'Enter') {
                                e.preventDefault()
                                handleSaveInlineHoliday()
                              } else if (e.key === 'Escape') {
                                e.preventDefault()
                                setEditingHolidayDateStr(null)
                              }
                            }}
                            placeholder="Holiday Name"
                            className="h-7 px-2.5 text-xs bg-white text-black placeholder:text-slate-400 border border-slate-300 rounded focus:outline-none focus:ring-1 focus:ring-rose-600 focus:border-rose-600 flex-1 min-w-0"
                          />
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation()
                              handleSaveInlineHoliday()
                            }}
                            className="h-7 px-2.5 bg-rose-600 hover:bg-rose-700 text-white font-semibold text-xs rounded transition-colors shadow-2xs cursor-pointer shrink-0"
                          >
                            {holidays.some((h) => h.dateStr === cell.dateStr) ? 'Update' : 'Save'}
                          </button>
                          {holidays.some((h) => h.dateStr === cell.dateStr) && (
                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation()
                                handleDeleteInlineHoliday()
                              }}
                              title="Delete holiday"
                              className="h-7 px-1.5 text-slate-400 hover:text-rose-600 text-xs rounded cursor-pointer shrink-0 flex items-center justify-center"
                            >
                              <span className="material-symbols-outlined text-[15px]">delete</span>
                            </button>
                          )}
                        </div>
                      )}
                    </div>
                  )
                })}
              </div>
            </div>
          </div>

          {/* ══════════════════════════════════════════════════════════════════════
              RIGHT SIDE: Summary Table of Added Holidays (Matching Leave Calendar)
          ══════════════════════════════════════════════════════════════════════ */}
          <div className="lg:col-span-7 flex flex-col">
            {/* Header / View Scope Toggle (Removed 'Holiday Summary • Jan 2026 - Dec 2026') */}
            <div className="flex items-center justify-end pb-1 px-1">
              {/* View Scope Toggle */}
              <div className="inline-flex rounded border border-slate-300 bg-white p-0.5 text-[11px] shadow-2xs">
                <button
                  type="button"
                  onClick={() => setViewScope('year')}
                  className={`px-2.5 py-0.5 rounded font-semibold transition-colors cursor-pointer ${
                    viewScope === 'year' ? 'bg-slate-800 text-white' : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  All Year
                </button>
                <button
                  type="button"
                  onClick={() => setViewScope('month')}
                  className={`px-2.5 py-0.5 rounded font-semibold transition-colors cursor-pointer ${
                    viewScope === 'month' ? 'bg-slate-800 text-white' : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  {currentMonthName}
                </button>
              </div>
            </div>

            {/* Main Table Card */}
            <div className="border border-slate-300 rounded-[6px] bg-white shadow-2xs flex flex-col overflow-hidden">
              {/* Filter & Search Row */}
              <div className="p-3 border-b border-slate-200 flex flex-wrap items-center justify-between gap-2.5 bg-white">
                <div className="flex flex-wrap items-center gap-2.5">
                  {/* Category Carousel (< and > arrows with horizontal scroll) */}
                  <div className="flex items-center gap-1 bg-slate-50 border border-slate-200 rounded-[6px] px-1 h-9 shadow-2xs max-w-[300px] sm:max-w-[340px]">
                    <button
                      type="button"
                      onClick={() => handleScrollCategories('left')}
                      title="Scroll categories left"
                      className="h-7 w-7 rounded-[5px] border border-slate-200 bg-white hover:bg-slate-100 text-slate-600 flex items-center justify-center text-[11px] font-bold cursor-pointer shrink-0 transition-colors select-none"
                    >
                      &lt;
                    </button>
                    <div
                      ref={tableCategoryCarouselRef}
                      className="flex items-center gap-1 overflow-x-auto scroll-smooth px-0.5"
                      style={{ scrollbarWidth: 'none', msOverflowStyle: 'none' }}
                    >
                      {categoryOptions.map((cat) => {
                        const isSelected = selectedCategory === cat
                        return (
                          <button
                            key={cat}
                            type="button"
                            onClick={() => setSelectedCategory(cat)}
                            className={`px-2.5 py-1 rounded-[5px] text-[12px] font-medium whitespace-nowrap transition-all cursor-pointer select-none shrink-0 ${
                              isSelected
                                ? 'bg-rose-600 text-white shadow-2xs font-semibold'
                                : 'text-slate-600 hover:text-slate-900 hover:bg-white'
                            }`}
                          >
                            {cat}
                          </button>
                        )
                      })}
                    </div>
                    <button
                      type="button"
                      onClick={() => handleScrollCategories('right')}
                      title="Scroll categories right"
                      className="h-7 w-7 rounded-[5px] border border-slate-200 bg-white hover:bg-slate-100 text-slate-600 flex items-center justify-center text-[11px] font-bold cursor-pointer shrink-0 transition-colors select-none"
                    >
                      &gt;
                    </button>
                  </div>

                  {/* Search Query Input */}
                  <div className="relative">
                    <input
                      type="text"
                      placeholder="Search holiday name..."
                      value={searchQuery}
                      onChange={(e) => setSearchQuery(e.target.value)}
                      className="h-9 pl-3 pr-7 text-[13px] rounded-[6px] border border-slate-300 bg-white text-slate-700 placeholder:text-slate-400 focus:outline-none focus:ring-1 focus:ring-slate-800 shadow-2xs w-48"
                    />
                    {searchQuery && (
                      <button
                        type="button"
                        onClick={() => setSearchQuery('')}
                        className="absolute right-2 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 text-xs cursor-pointer"
                      >
                        ✕
                      </button>
                    )}
                  </div>
                </div>

                {/* Export To Excel Button */}
                <button
                  type="button"
                  onClick={handleExportToExcel}
                  className="h-9 px-3.5 text-[13px] font-medium rounded-[6px] border border-slate-200 bg-white text-slate-600 hover:text-slate-900 hover:bg-slate-50 transition-colors flex items-center gap-1.5 cursor-pointer shadow-2xs"
                >
                  <span className="material-symbols-outlined text-[15px] text-slate-500">download</span>
                  <span>Export to Excel</span>
                </button>
              </div>

              {/* Holiday Summary Table: Columns: #, Date, Day, Name, Category */}
              <div className="flex-1 overflow-x-auto min-h-[320px]">
                <table className="w-full text-left border-collapse min-w-[550px]">
                  <thead>
                    <tr className="bg-slate-100/90 border-b border-slate-300 text-xs font-semibold text-slate-700 select-none">
                      <th title="Row serial number" className="py-2.5 px-3 w-10 text-center text-slate-500">#</th>
                      <th title="Holiday calendar date" className="py-2.5 px-4 w-32 border-l border-slate-200">Date</th>
                      <th title="Day of the week" className="py-2.5 px-4 w-28 border-l border-slate-200">Day</th>
                      <th title="Official holiday name" className="py-2.5 px-4 border-l border-slate-200">Name</th>
                      <th title="Holiday classification (National, Regional, Optional, Restricted)" className="py-2.5 px-4 w-32 border-l border-slate-200">Category</th>
                      <th title="Edit or delete holiday" className="py-2.5 px-3 w-20 text-center border-l border-slate-200">Actions</th>
                    </tr>
                  </thead>

                  <tbody className="divide-y divide-slate-100 text-xs">
                    {displayedHolidays.map((holiday, idx) => {
                      const isRowSelected = selectedDateStr === holiday.dateStr
                      return (
                        <tr
                          key={holiday.id}
                          onClick={() => handleDayBoxClick(holiday.dateStr)}
                          className={`transition-colors cursor-pointer group ${
                            isRowSelected ? 'bg-amber-50/70 font-medium' : 'hover:bg-slate-50/90'
                          }`}
                        >
                          {/* Index # */}
                          <td className="py-2.5 px-3 text-center text-slate-400 font-mono text-[11px]">
                            {idx + 1}
                          </td>

                          {/* Date */}
                          <td className="py-2.5 px-4 font-semibold text-slate-900 border-l border-slate-100">
                            {holiday.formattedDate}
                          </td>

                          {/* Day (e.g. Wednesday, Monday, Sunday) */}
                          <td className="py-2.5 px-4 text-slate-600 border-l border-slate-100">
                            <span
                              className={`px-2 py-0.5 rounded text-[11px] font-medium ${
                                holiday.day === 'Sunday'
                                  ? 'bg-rose-50 text-rose-700 border border-rose-200/60'
                                  : 'bg-slate-100 text-slate-700'
                              }`}
                            >
                              {holiday.day}
                            </span>
                          </td>

                          {/* Name (Holiday Occasion) */}
                          <td className="py-2.5 px-4 text-slate-900 font-semibold border-l border-slate-100">
                            <div className="flex items-center gap-2">
                              <span>{holiday.occasion}</span>
                              {holiday.occasion === 'Republic Day' ||
                              holiday.occasion === 'Independence Day' ||
                              holiday.occasion === 'Gandhi Jayanti' ? (
                                <span className="text-[10px] bg-purple-100 text-purple-800 font-semibold px-1.5 py-0.2 rounded">
                                  National
                                </span>
                              ) : null}
                            </div>
                          </td>

                          {/* Category (STR-Novotel, STR-Shell, STR-SCB, etc.) */}
                          <td className="py-2.5 px-4 text-slate-700 border-l border-slate-100">
                            <span
                              className={`px-2 py-0.5 rounded text-[11px] font-semibold ${
                                holiday.category === 'STR-Novotel'
                                  ? 'bg-blue-50 text-blue-700 border border-blue-200'
                                  : holiday.category === 'STR-Shell'
                                  ? 'bg-amber-50 text-amber-800 border border-amber-200'
                                  : holiday.category === 'STR-SCB'
                                  ? 'bg-emerald-50 text-emerald-800 border border-emerald-200'
                                  : 'bg-slate-100 text-slate-700'
                              }`}
                            >
                              {holiday.category}
                            </span>
                          </td>

                          {/* Actions: Edit & Delete */}
                          <td className="py-2.5 px-3 text-center border-l border-slate-100" onClick={(e) => e.stopPropagation()}>
                            <div className="flex items-center justify-center gap-1">
                              <button
                                type="button"
                                onClick={() => handleDayBoxClick(holiday.dateStr)}
                                title="Edit holiday"
                                className="p-1 rounded text-slate-400 hover:text-blue-600 hover:bg-blue-50 transition-colors cursor-pointer"
                              >
                                <span className="material-symbols-outlined text-[15px]">edit</span>
                              </button>
                              <button
                                type="button"
                                onClick={() => handleDeleteHoliday(holiday.id)}
                                title="Delete holiday"
                                className="p-1 rounded text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition-colors cursor-pointer"
                              >
                                <span className="material-symbols-outlined text-[15px]">delete</span>
                              </button>
                            </div>
                          </td>
                        </tr>
                      )
                    })}

                    {displayedHolidays.length === 0 && (
                      <tr>
                        <td colSpan={6} className="py-12 text-center text-slate-400">
                          <div className="flex flex-col items-center justify-center gap-2">
                            <span className="material-symbols-outlined text-3xl text-slate-300">event_busy</span>
                            <span className="text-xs">No holidays match the selected category or filters.</span>
                            <button
                              type="button"
                              onClick={() => {
                                setSelectedCategory('All Categories')
                                setSearchQuery('')
                              }}
                              className="text-xs text-blue-600 font-semibold hover:underline cursor-pointer mt-1"
                            >
                              Clear Filters
                            </button>
                          </div>
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>

              {/* Table Footer: Total Items: X */}
              <div className="px-4 py-2.5 border-t border-slate-200 bg-slate-50/60 flex items-center justify-between text-xs text-slate-600 select-none">
                <span className="font-semibold">
                  Total Items: {displayedHolidays.length}
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* ── 4. Add Holidays Modal (570px wide, prominent title, aligned inputs, proportionate footer) ── */}
      {showAddHolidaysModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <div className="w-full max-w-[570px] bg-white rounded-[7px] shadow-2xl border border-slate-200 overflow-hidden flex flex-col animate-in fade-in duration-150">
            {/* Modal Header */}
            <div className="px-6 py-4 bg-slate-50 border-b border-slate-200 flex items-center justify-between">
              <div className="flex items-center gap-2.5">
                <span className="material-symbols-outlined text-rose-600 text-[22px]">event_available</span>
                <h3 className="text-[18px] font-bold text-slate-900 tracking-tight">Add Holidays</h3>
              </div>
              <button
                type="button"
                onClick={() => setShowAddHolidaysModal(false)}
                className="text-slate-400 hover:text-slate-600 cursor-pointer text-lg leading-none p-1"
              >
                ✕
              </button>
            </div>

            {/* Modal Body */}
            <div className="p-6 space-y-5 max-h-[68vh] overflow-y-auto">
              {/* Scoped BRANCH & CATEGORY Dropdowns */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label className="block text-[11.5px] font-medium text-slate-600 uppercase tracking-wider mb-1.5">
                    Branch {isBranchLocked && <span className="text-slate-400">(Locked)</span>}
                  </label>
                  <select
                    value={modalBranchId}
                    disabled={isBranchLocked}
                    onChange={(e) => setModalBranchId(e.target.value)}
                    className="w-full h-9 px-3 text-[13px] rounded-[6px] border border-slate-300 bg-white text-slate-800 font-medium focus:outline-none focus:ring-1 focus:ring-slate-800 disabled:bg-slate-100 disabled:text-slate-500"
                  >
                    {isSuperAdmin && <option value="">All Branches</option>}
                    {branches.map((b) => (
                      <option key={b.id} value={String(b.id)}>
                        {b.name}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="block text-[11.5px] font-medium text-slate-600 uppercase tracking-wider mb-1.5">
                    Category {isCategoryLocked && <span className="text-slate-400">(Locked)</span>}
                  </label>
                  <select
                    value={modalCategoryId}
                    disabled={isCategoryLocked}
                    onChange={(e) => setModalCategoryId(e.target.value)}
                    className="w-full h-9 px-3 text-[13px] rounded-[6px] border border-slate-300 bg-white text-slate-800 font-medium focus:outline-none focus:ring-1 focus:ring-slate-800 disabled:bg-slate-100 disabled:text-slate-500"
                  >
                    {!isCategoryLocked && <option value="">All Categories</option>}
                    {filteredModalCategories.map((c) => (
                      <option key={c.id} value={String(c.id)}>
                        {c.name}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              {/* 1. Type name and date */}
              <div>
                <label className="block text-[11.5px] font-medium text-slate-600 uppercase tracking-wider mb-1.5">
                  1. Type name and date
                </label>
                <div className="grid grid-cols-1 sm:grid-cols-12 gap-2.5 items-center">
                  <input
                    type="text"
                    placeholder="Holiday name"
                    value={modalHolidayName}
                    onChange={(e) => setModalHolidayName(e.target.value)}
                    className="sm:col-span-6 h-9 px-3 text-[13px] rounded-[6px] border border-slate-300 bg-white text-slate-800 focus:outline-none focus:ring-1 focus:ring-slate-800"
                  />
                  <input
                    type="date"
                    value={modalHolidayDate}
                    onChange={(e) => setModalHolidayDate(e.target.value)}
                    className="sm:col-span-4 h-9 px-2.5 text-[13px] rounded-[6px] border border-slate-300 bg-white text-slate-800 focus:outline-none focus:ring-1 focus:ring-slate-800"
                  />
                  <button
                    type="button"
                    onClick={handleAddToPendingList}
                    className="sm:col-span-2 h-9 px-3 text-[13px] font-medium rounded-[6px] border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 cursor-pointer shrink-0"
                  >
                    + Add
                  </button>
                </div>
              </div>

              {/* 2. Review (N) */}
              <div>
                <div className="text-[11.5px] font-medium text-slate-600 uppercase tracking-wider mb-1.5">
                  2. Review ({pendingHolidays.length})
                </div>
                <div className="border border-slate-200 rounded-[6px] overflow-hidden">
                  <table className="w-full text-left border-collapse text-[13px]">
                    <thead>
                      <tr className="bg-slate-100 border-b border-slate-200 text-[12px] font-semibold text-slate-600">
                        <th className="py-2.5 px-3">Holiday name</th>
                        <th className="py-2.5 px-3">Date</th>
                        <th className="py-2.5 px-3 w-14 text-center">Remove</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {pendingHolidays.length === 0 ? (
                        <tr>
                          <td colSpan={3} className="py-6 text-center text-[13px] text-slate-400">
                            Add holidays above to review before issuing.
                          </td>
                        </tr>
                      ) : (
                        pendingHolidays.map((item) => (
                          <tr key={item.tempId} className="hover:bg-slate-50">
                            <td className="py-2.5 px-3 font-medium text-slate-800">{item.name}</td>
                            <td className="py-2.5 px-3 text-slate-600 whitespace-nowrap">{item.formattedDate}</td>
                            <td className="py-2.5 px-3 text-center">
                              <button
                                type="button"
                                onClick={() => handleRemovePendingHoliday(item.tempId)}
                                title="Remove from review list"
                                className="text-slate-400 hover:text-rose-600 cursor-pointer font-bold"
                              >
                                ✕
                              </button>
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>

            {/* Modal Actions */}
            <div className="px-6 py-4 bg-slate-50 border-t border-slate-200 flex items-center justify-between">
              <span className="text-[13px] text-slate-500 font-medium">
                {pendingHolidays.length} holiday{pendingHolidays.length === 1 ? '' : 's'} ready
              </span>

              <div className="flex items-center gap-2.5">
                <button
                  type="button"
                  onClick={() => setShowAddHolidaysModal(false)}
                  className="h-9 px-4 text-[13px] font-medium rounded-[6px] border border-slate-200 bg-white text-slate-600 hover:text-slate-900 hover:bg-slate-50 transition-colors cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  disabled={isSaving || pendingHolidays.length === 0}
                  onClick={handleIssueHolidaysToDrivers}
                  className="h-9 px-5 text-[13px] font-semibold rounded-[6px] bg-rose-600 text-white hover:bg-rose-700 disabled:opacity-50 transition-colors shadow-2xs cursor-pointer flex items-center gap-1.5"
                >
                  <span>{isSaving ? 'Issuing...' : 'Issue to Drivers'}</span>
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
