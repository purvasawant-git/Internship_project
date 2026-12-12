import { useState, useMemo, useRef } from 'react'
import { useToast } from '../components/common/Toast'
import { PageHelpBanner, ShowHelpButton } from '../components/common/PageHelpBanner'

export interface HolidayItem {
  id: number
  occasion: string // Name of holiday, e.g. "Republic Day"
  dateStr: string // "YYYY-MM-DD", e.g. "2026-01-26"
  formattedDate: string // e.g. "26 Jan 2026"
  day: string // e.g. "Monday", "Wednesday", etc.
  category: string // "All", "STR-Novotel", "STR-Shell", "STR-SCB", "Corporate / Fleet"
  location: string // "All Branches (Nationwide)", "Mumbai", "Delhi", etc.
}

export interface MasterHolidayCatalogItem {
  name: string
  dateLabel: string
  monthIndex: number // 0-11
  dayOfMonth: number
  defaultCategory: string
}

// Mandatory Master Holidays requested by user:
// Republic Day: January 26
// Independence Day: August 15
// Gandhi Jayanti: October 2
const MASTER_HOLIDAYS: MasterHolidayCatalogItem[] = []

const CATEGORY_OPTIONS = [
  'All Categories',
  'STR-Novotel',
  'STR-Shell',
  'STR-SCB',
  'Corporate / Fleet',
  'VIP Chauffeur',
  'Spot Rental',
  'Intercity Outstation',
]

const BRANCH_OPTIONS = [
  'All Branches',
  'Ahmedabad',
  'Mumbai',
  'Delhi',
  'Bangalore',
  'Pune',
  'Hyderabad',
  'Chennai',
  'Kolkata',
]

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

// Initial default holidays for 2026 including the 3 core national holidays
const INITIAL_HOLIDAYS: HolidayItem[] = []

export default function HolidayListPage() {
  const { showToast } = useToast()

  // ── State ──
  const [holidays, setHolidays] = useState<HolidayItem[]>(INITIAL_HOLIDAYS)
  const [selectedPeriod, setSelectedPeriod] = useState<string>('Jan 2026 - Dec 2026')
  const [selectedBranch, setSelectedBranch] = useState<string>('All Branches')
  const [selectedCategory, setSelectedCategory] = useState<string>('All Categories')
  const [searchQuery, setSearchQuery] = useState<string>('')
  const [viewScope, setViewScope] = useState<'year' | 'month'>('year')

  // Calendar Navigation State
  const [currentYear, setCurrentYear] = useState<number>(2026)
  const [currentMonth, setCurrentMonth] = useState<number>(0) // 0-indexed: 0 = Jan (Republic Day month)
  const [selectedDateStr, setSelectedDateStr] = useState<string>('2026-01-26')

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

  // Master List Modal state
  const [showMasterModal, setShowMasterModal] = useState<boolean>(false)
  const [selectedMasterNames, setSelectedMasterNames] = useState<Set<string>>(
    new Set(['Republic Day', 'Independence Day', 'Gandhi Jayanti'])
  )
  const [masterCategoryToApply, setMasterCategoryToApply] = useState<string>('All')

  const [isSaving, setIsSaving] = useState<boolean>(false)
  const [isRefreshing, setIsRefreshing] = useState<boolean>(false)
  const [showHelp, setShowHelp] = useState<boolean>(false)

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
      // Filter by Category
      if (selectedCategory !== 'All Categories' && h.category !== 'All' && h.category !== selectedCategory) {
        return
      }
      // Filter by Branch
      if (selectedBranch !== 'All Branches' && h.location !== 'All' && h.location !== 'All Branches' && h.location !== selectedBranch) {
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
        // Scope filter: Whole Year vs Selected Month
        if (viewScope === 'month') {
          const itemMonth = h.dateStr.slice(0, 7)
          const curMonthStr = `${currentYear}-${String(currentMonth + 1).padStart(2, '0')}`
          if (itemMonth !== curMonthStr) return false
        }

        // Category filter
        if (selectedCategory !== 'All Categories') {
          if (h.category !== 'All' && h.category !== selectedCategory) {
            return false
          }
        }

        // Branch filter
        if (selectedBranch !== 'All Branches') {
          if (h.location !== 'All' && h.location !== 'All Branches' && h.location !== selectedBranch) {
            return false
          }
        }

        // Search Query filter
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
  const handleSaveInlineHoliday = () => {
    if (!selectedDateStr || !holidayTextInput.trim()) {
      showToast('Please enter a holiday name', 'error')
      return
    }

    const [y, m, d] = selectedDateStr.split('-').map(Number)
    const { formattedDate, dayName } = formatDisplayDate(y, m - 1, d)

    const existingIndex = holidays.findIndex((h) => h.dateStr === selectedDateStr)
    if (existingIndex >= 0) {
      // Update existing
      setHolidays((prev) => {
        const next = [...prev]
        next[existingIndex] = {
          ...next[existingIndex],
          occasion: holidayTextInput.trim(),
        }
        return next
      })
      showToast(`Updated holiday "${holidayTextInput.trim()}" on ${formattedDate}`, 'success')
    } else {
      // Add new
      const newItem: HolidayItem = {
        id: Date.now(),
        occasion: holidayTextInput.trim(),
        dateStr: selectedDateStr,
        formattedDate,
        day: dayName,
        category: selectedCategory === 'All Categories' ? 'All' : selectedCategory,
        location: selectedBranch,
      }
      setHolidays((prev) => [...prev, newItem])
      showToast(`Added holiday "${holidayTextInput.trim()}" on ${formattedDate}`, 'success')
    }
    // Close the floating input box after save
    setEditingHolidayDateStr(null)
  }

  // Remove Holiday for currently selected date
  const handleDeleteInlineHoliday = () => {
    if (!selectedDateStr) return
    const existing = holidays.find((h) => h.dateStr === selectedDateStr)
    if (existing) {
      handleDeleteHoliday(existing.id)
      setHolidayTextInput('')
      setEditingHolidayDateStr(null)
    }
  }

  // Remove Holiday from day box editor or right table
  const handleDeleteHoliday = (id: number) => {
    const item = holidays.find((h) => h.id === id)
    setHolidays((prev) => prev.filter((h) => h.id !== id))
    if (item) {
      showToast(`Removed "${item.occasion}" from Holiday List`, 'info')
      if (item.dateStr === selectedDateStr) {
        setHolidayTextInput('')
      }
    }
  }

  // Add From Master List Action (adds Republic Day, Independence Day, Gandhi Jayanti, etc.)
  const handleAddFromMasterList = () => {
    if (selectedMasterNames.size === 0) {
      showToast('Please select at least one holiday from the master list', 'error')
      return
    }

    let addedCount = 0
    const newItems: HolidayItem[] = []

    MASTER_HOLIDAYS.forEach((master) => {
      if (selectedMasterNames.has(master.name)) {
        const { dateStr, formattedDate, dayName } = formatDisplayDate(currentYear, master.monthIndex, master.dayOfMonth)
        // Check if already exists on this date
        const alreadyExists = holidays.some((h) => h.dateStr === dateStr && h.occasion === master.name)
        if (!alreadyExists) {
          newItems.push({
            id: Date.now() + Math.floor(Math.random() * 10000),
            occasion: master.name,
            dateStr,
            formattedDate,
            day: dayName,
            category: masterCategoryToApply,
            location: 'All Branches',
          })
          addedCount++
        }
      }
    })

    if (addedCount > 0) {
      setHolidays((prev) => [...prev, ...newItems])
      showToast(`Successfully added ${addedCount} holiday(s) from Master List`, 'success')
    } else {
      showToast('Selected master holidays are already present in the list', 'info')
    }

    setShowMasterModal(false)
  }

  // Toggle master item selection
  const handleToggleMasterItem = (name: string) => {
    setSelectedMasterNames((prev) => {
      const next = new Set(prev)
      if (next.has(name)) next.delete(name)
      else next.add(name)
      return next
    })
  }

  const handleSelectAllMasterItems = () => {
    setSelectedMasterNames(new Set(MASTER_HOLIDAYS.map((m) => m.name)))
  }

  // Save calendar action
  const handleSaveCalendar = () => {
    setIsSaving(true)
    setTimeout(() => {
      setIsSaving(false)
      showToast(`Holiday List saved successfully for ${selectedPeriod}`, 'success')
    }, 500)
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
  const handleRefresh = () => {
    setIsRefreshing(true)
    setTimeout(() => {
      setIsRefreshing(false)
      showToast('Holiday calendar refreshed', 'info')
    }, 400)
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

        {/* Action Buttons: SAVE, EXPORT, LOGS, REFRESH */}
        <div className="flex items-center gap-2">
          {/* Save Button (Red theme) */}
          <button
            type="button"
            onClick={handleSaveCalendar}
            disabled={isSaving}
            className="h-8 px-3.5 text-xs font-semibold rounded-lg bg-rose-600 text-white hover:bg-rose-700 transition-colors shadow-2xs flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
          >
            <span className="material-symbols-outlined text-[15px]">save</span>
            <span>{isSaving ? 'Saving...' : 'SAVE'}</span>
          </button>

          {/* Refresh Icon Button */}
          <button
            type="button"
            onClick={handleRefresh}
            title="Refresh holiday data"
            className={`h-8 w-8 flex items-center justify-center rounded-lg border border-slate-300 bg-white text-slate-600 hover:bg-slate-50 transition-colors shadow-2xs cursor-pointer ${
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

      {/* ── 2. Top Filter Bar: Period, Branches, Add From Master List ── */}
      <div className="px-4 sm:px-6 py-2.5 bg-white border-b border-slate-200 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-3">
          {/* Period Dropdown (e.g. Jan 2026 - Dec 2026) */}
          <div className="relative">
            <select
              value={selectedPeriod}
              onChange={(e) => handlePeriodChange(e.target.value)}
              className="h-8 pl-3 pr-8 text-xs rounded-lg border border-slate-300 bg-white text-slate-800 font-semibold focus:outline-none focus:ring-1 focus:ring-slate-800 cursor-pointer shadow-2xs"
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
              onChange={(e) => setSelectedBranch(e.target.value)}
              className="h-8 pl-3 pr-8 text-xs rounded-lg border border-slate-300 bg-white text-slate-700 font-medium focus:outline-none focus:ring-1 focus:ring-slate-800 cursor-pointer shadow-2xs"
            >
              {BRANCH_OPTIONS.map((b) => (
                <option key={b} value={b}>
                  {b}
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* Master List Button (Red theme) */}
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => setShowMasterModal(true)}
            className="h-8 px-3 text-xs font-semibold rounded-lg bg-rose-50 text-rose-700 border border-rose-200 hover:bg-rose-100/70 transition-colors cursor-pointer flex items-center gap-1.5 shadow-2xs"
          >
            <span className="material-symbols-outlined text-[16px]">library_add</span>
            <span>Add From Master List</span>
          </button>
        </div>
      </div>

      {/* ── 3. Main Split Workspace: Left Calendar & Right Summary Table ── */}
      <div className="flex-1 p-3 sm:p-5">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
          {/* ══════════════════════════════════════════════════════════════════════
              LEFT SIDE: Calendar View (Direct on page, matching Leave Calendar)
          ══════════════════════════════════════════════════════════════════════ */}
          <div className="lg:col-span-5 flex flex-col">
            {/* Calendar Top Navigation Header: Month Year + today + < > on the same row */}
            <div className="flex items-center justify-end gap-2.5 pb-2.5">
              <h2 className="text-base font-bold text-slate-900 select-none tracking-tight mr-1">
                {currentMonthName} {currentYear}
              </h2>

              {/* "today" button */}
              <button
                type="button"
                onClick={handleToday}
                title="Jump to current date"
                className="px-2.5 py-1 text-xs font-semibold text-slate-700 bg-white hover:bg-slate-50 border border-slate-300 rounded shadow-2xs transition-colors cursor-pointer select-none"
              >
                today
              </button>

              {/* Arrow Navigation buttons < > */}
              <div className="inline-flex rounded border border-slate-300 bg-white shadow-2xs overflow-hidden">
                <button
                  type="button"
                  onClick={handlePrevMonth}
                  title="Previous month"
                  className="p-1 text-slate-600 hover:bg-slate-50 transition-colors border-r border-slate-300 cursor-pointer flex items-center justify-center w-7 h-6.5"
                >
                  <span className="text-[10px] select-none">◀</span>
                </button>
                <button
                  type="button"
                  onClick={handleNextMonth}
                  title="Next month"
                  className="p-1 text-slate-600 hover:bg-slate-50 transition-colors cursor-pointer flex items-center justify-center w-7 h-6.5"
                >
                  <span className="text-[10px] select-none">▶</span>
                </button>
              </div>
            </div>

            {/* Calendar Grid Table */}
            <div className="w-full border border-slate-300 bg-white shadow-2xs select-none">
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
                      className={`relative group min-h-[58px] sm:min-h-[64px] p-1.5 text-left flex flex-col justify-between transition-all cursor-pointer ${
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
                          className={`text-xs font-semibold leading-none ${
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

            {/* Main Table Card (Image 1 Style with crisp border) */}
            <div className="border border-slate-300 bg-white shadow-2xs flex flex-col overflow-hidden">
              {/* Filter & Search Row */}
              <div className="p-2.5 border-b border-slate-200 flex flex-wrap items-center justify-between gap-2 bg-white">
                <div className="flex flex-wrap items-center gap-2">
                  {/* Category Carousel (< and > arrows with horizontal scroll) */}
                  <div className="flex items-center gap-1 bg-slate-50 border border-slate-300 rounded p-0.5 shadow-2xs max-w-[280px] sm:max-w-xs">
                    <button
                      type="button"
                      onClick={() => handleScrollCategories('left')}
                      title="Scroll categories left"
                      className="h-6 w-5 rounded border border-slate-200 bg-white hover:bg-slate-100 text-slate-700 flex items-center justify-center text-[10px] font-bold cursor-pointer shrink-0 transition-colors select-none"
                    >
                      &lt;
                    </button>
                    <div
                      ref={tableCategoryCarouselRef}
                      className="flex items-center gap-1 overflow-x-auto scroll-smooth py-0.5 px-0.5"
                      style={{ scrollbarWidth: 'none', msOverflowStyle: 'none' }}
                    >
                      {CATEGORY_OPTIONS.map((cat) => {
                        const isSelected = selectedCategory === cat
                        return (
                          <button
                            key={cat}
                            type="button"
                            onClick={() => setSelectedCategory(cat)}
                            className={`px-2 py-0.5 rounded text-[11px] font-semibold whitespace-nowrap transition-all cursor-pointer select-none shrink-0 ${
                              isSelected
                                ? 'bg-rose-600 text-white shadow-2xs font-bold'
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
                      className="h-6 w-5 rounded border border-slate-200 bg-white hover:bg-slate-100 text-slate-700 flex items-center justify-center text-[10px] font-bold cursor-pointer shrink-0 transition-colors select-none"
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
                      className="h-7.5 pl-2 pr-6 text-xs rounded border border-slate-300 bg-white text-slate-700 placeholder:text-slate-400 focus:outline-none focus:ring-1 focus:ring-slate-800 shadow-2xs w-48"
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

                {/* Export To Excel Button (Image 1 style: Clean rounded outline with download icon) */}
                <button
                  type="button"
                  onClick={handleExportToExcel}
                  className="h-7.5 px-2.5 py-1 text-xs font-medium rounded-md border border-slate-300 bg-white text-slate-700 hover:bg-slate-50 transition-colors flex items-center gap-1.5 cursor-pointer shadow-2xs"
                >
                  <span className="material-symbols-outlined text-[15px] text-slate-600">download</span>
                  <span>Export to Excel</span>
                </button>
              </div>

              {/* Holiday Summary Table: Columns: #, Date, Day, Name, Category */}
              <div className="flex-1 overflow-x-auto min-h-[320px]">
                <table className="w-full text-left border-collapse min-w-[550px]">
                  <thead>
                    <tr className="bg-slate-100/90 border-b border-slate-300 text-xs font-semibold text-slate-700 select-none">
                      <th className="py-2.5 px-3 w-10 text-center text-slate-500">#</th>
                      <th className="py-2.5 px-4 w-32 border-l border-slate-200">Date</th>
                      <th className="py-2.5 px-4 w-28 border-l border-slate-200">Day</th>
                      <th className="py-2.5 px-4 border-l border-slate-200">Name</th>
                      <th className="py-2.5 px-4 w-32 border-l border-slate-200">Category</th>
                      <th className="py-2.5 px-3 w-20 text-center border-l border-slate-200">Actions</th>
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

      {/* ── 4. Modal: Add From Master List (Republic Day, Independence Day, Gandhi Jayanti) ── */}
      {showMasterModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4 backdrop-blur-2xs">
          <div className="w-full max-w-lg bg-white rounded-xl shadow-xl border border-slate-200 overflow-hidden animate-in fade-in duration-150">
            {/* Modal Header */}
            <div className="px-5 py-3.5 bg-slate-50 border-b border-slate-200 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <span className="material-symbols-outlined text-rose-600 text-[22px]">library_books</span>
                <div>
                  <h3 className="text-sm font-bold text-slate-900">Add From Master Holiday List</h3>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setShowMasterModal(false)}
                className="text-slate-400 hover:text-slate-600 cursor-pointer text-lg leading-none p-1"
              >
                ✕
              </button>
            </div>

            {/* Modal Body */}
            <div className="p-5 space-y-4 max-h-[60vh] overflow-y-auto">
              {/* Category Selector to Apply */}
              <div className="p-3 bg-blue-50/60 rounded-lg border border-blue-200 flex items-center justify-between gap-3">
                <div className="text-xs text-blue-900">
                  <span className="font-bold block">Assign Category for Selected:</span>
                </div>
                <select
                  value={masterCategoryToApply}
                  onChange={(e) => setMasterCategoryToApply(e.target.value)}
                  className="h-8 pl-2.5 pr-6 text-xs rounded border border-blue-300 bg-white text-slate-800 font-semibold focus:outline-none focus:ring-1 focus:ring-blue-600 shadow-2xs"
                >
                  <option value="All">All Categories</option>
                  <option value="STR-Novotel">STR-Novotel</option>
                  <option value="STR-Shell">STR-Shell</option>
                  <option value="STR-SCB">STR-SCB</option>
                  <option value="Corporate / Fleet">Corporate / Fleet</option>
                </select>
              </div>

              {/* Master Holidays Checklist */}
              <div className="space-y-2">
                <div className="flex items-center justify-between text-xs text-slate-600 font-semibold px-1">
                  <span>Available Master Holidays ({MASTER_HOLIDAYS.length})</span>
                  <button
                    type="button"
                    onClick={handleSelectAllMasterItems}
                    className="text-blue-600 hover:underline cursor-pointer text-[11px]"
                  >
                    Select All
                  </button>
                </div>

                <div className="border border-slate-200 rounded-lg divide-y divide-slate-100 bg-white">
                  {MASTER_HOLIDAYS.map((m) => {
                    const isChecked = selectedMasterNames.has(m.name)
                    const isCoreNational =
                      m.name === 'Republic Day' || m.name === 'Independence Day' || m.name === 'Gandhi Jayanti'

                    return (
                      <label
                        key={m.name}
                        className={`flex items-center justify-between p-3 cursor-pointer hover:bg-slate-50 transition-colors ${
                          isChecked ? 'bg-blue-50/40' : ''
                        }`}
                      >
                        <div className="flex items-center gap-3">
                          <input
                            type="checkbox"
                            checked={isChecked}
                            onChange={() => handleToggleMasterItem(m.name)}
                            className="w-4 h-4 rounded border-slate-300 text-blue-600 focus:ring-blue-500 cursor-pointer"
                          />
                          <div>
                            <div className="flex items-center gap-2">
                              <span className="text-xs font-bold text-slate-900">{m.name}</span>
                              {isCoreNational && (
                                <span className="text-[10px] bg-purple-100 text-purple-800 font-bold px-1.5 py-0.2 rounded">
                                  National
                                </span>
                              )}
                            </div>
                            <span className="text-[11px] text-slate-500">{m.dateLabel}</span>
                          </div>
                        </div>

                        <span className="text-[11px] font-semibold text-slate-400">
                          {isChecked ? 'Selected' : ''}
                        </span>
                      </label>
                    )
                  })}
                </div>
              </div>
            </div>

            {/* Modal Actions */}
            <div className="px-5 py-3 bg-slate-50 border-t border-slate-200 flex items-center justify-between">
              <span className="text-xs text-slate-600 font-medium">
                {selectedMasterNames.size} holiday(s) selected
              </span>

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setShowMasterModal(false)}
                  className="px-3.5 py-1.5 text-xs font-semibold rounded-lg border border-slate-300 bg-white text-slate-700 hover:bg-slate-50 transition-colors cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  onClick={handleAddFromMasterList}
                  className="px-4 py-1.5 text-xs font-semibold rounded-lg bg-rose-600 text-white hover:bg-rose-700 transition-colors shadow-2xs cursor-pointer flex items-center gap-1.5"
                >
                  <span className="material-symbols-outlined text-[15px]">check</span>
                  <span>Add To Holiday List</span>
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
