import { useState, useRef, useEffect } from 'react'

interface MonthPickerProps {
  value: string // Format "YYYY-MM", e.g. "2026-10"
  onChange: (value: string) => void
}

const MONTH_NAMES = [
  'January',
  'February',
  'March',
  'April',
  'May',
  'June',
  'July',
  'August',
  'September',
  'October',
  'November',
  'December',
]

const SHORT_MONTHS = [
  'Jan',
  'Feb',
  'Mar',
  'Apr',
  'May',
  'Jun',
  'Jul',
  'Aug',
  'Sep',
  'Oct',
  'Nov',
  'Dec',
]

export function MonthPicker({ value, onChange }: MonthPickerProps) {
  const [fallbackDate] = useState(() => new Date())
  // Parse YYYY-MM
  const parts = (value || '').split('-').map(Number)
  const currentYear = parts[0] && !isNaN(parts[0]) ? parts[0] : fallbackDate.getFullYear()
  const currentMonth = parts[1] && !isNaN(parts[1]) ? parts[1] : fallbackDate.getMonth() + 1

  const [isOpen, setIsOpen] = useState(false)
  const [viewYear, setViewYear] = useState(currentYear)
  const popoverRef = useRef<HTMLDivElement>(null)

  // Click outside & Escape listeners
  useEffect(() => {
    if (!isOpen) return

    function handleClickOutside(e: MouseEvent) {
      if (popoverRef.current && !popoverRef.current.contains(e.target as Node)) {
        setIsOpen(false)
      }
    }

    function handleKeyDown(e: KeyboardEvent) {
      if (e.key === 'Escape') setIsOpen(false)
    }

    document.addEventListener('mousedown', handleClickOutside)
    document.addEventListener('keydown', handleKeyDown)
    return () => {
      document.removeEventListener('mousedown', handleClickOutside)
      document.removeEventListener('keydown', handleKeyDown)
    }
  }, [isOpen])

  // Quick Prev / Next month handlers
  const handlePrevMonth = (e: React.MouseEvent) => {
    e.stopPropagation()
    let y = currentYear
    let m = currentMonth - 1
    if (m < 1) {
      m = 12
      y -= 1
    }
    onChange(`${y}-${String(m).padStart(2, '0')}`)
  }

  const handleNextMonth = (e: React.MouseEvent) => {
    e.stopPropagation()
    let y = currentYear
    let m = currentMonth + 1
    if (m > 12) {
      m = 1
      y += 1
    }
    onChange(`${y}-${String(m).padStart(2, '0')}`)
  }

  const handleSelectMonth = (monthIndex: number) => {
    const selectedMonthNumber = monthIndex + 1
    onChange(`${viewYear}-${String(selectedMonthNumber).padStart(2, '0')}`)
    setIsOpen(false)
  }

  const handleSelectThisMonth = () => {
    const now = new Date()
    const y = now.getFullYear()
    const m = now.getMonth() + 1
    onChange(`${y}-${String(m).padStart(2, '0')}`)
    setIsOpen(false)
  }

  const displayLabel = `${MONTH_NAMES[currentMonth - 1] || 'Select Month'}, ${currentYear}`

  return (
    <div ref={popoverRef} className="relative w-full">
      {/* ── Main Input Control Pill ── */}
      <div className="flex items-center h-8 rounded-lg border border-slate-200 bg-white hover:border-slate-300 transition-colors shadow-2xs">
        {/* Step Prev Month */}
        <button
          type="button"
          onClick={handlePrevMonth}
          title="Previous month"
          className="h-full px-2 text-slate-400 hover:text-slate-800 hover:bg-slate-50 rounded-l-lg transition-colors cursor-pointer border-r border-slate-100 flex items-center justify-center shrink-0"
        >
          <span className="material-symbols-outlined text-[15px] leading-none block">
            chevron_left
          </span>
        </button>

        {/* Center Display / Popover Toggle */}
        <button
          type="button"
          onClick={() => setIsOpen((prev) => !prev)}
          className="flex-1 h-full px-2.5 text-xs font-semibold text-slate-800 hover:bg-slate-50 transition-colors flex items-center justify-between cursor-pointer min-w-0"
        >
          <span className="truncate">{displayLabel}</span>
          <span className="material-symbols-outlined text-[15px] text-slate-400 shrink-0 ml-1.5">
            calendar_month
          </span>
        </button>

        {/* Step Next Month */}
        <button
          type="button"
          onClick={handleNextMonth}
          title="Next month"
          className="h-full px-2 text-slate-400 hover:text-slate-800 hover:bg-slate-50 rounded-r-lg transition-colors cursor-pointer border-l border-slate-100 flex items-center justify-center shrink-0"
        >
          <span className="material-symbols-outlined text-[15px] leading-none block">
            chevron_right
          </span>
        </button>
      </div>

      {/* ── Custom Popover Modal ── */}
      {isOpen && (
        <div className="absolute right-0 mt-2 w-72 rounded-2xl bg-white border border-slate-200 shadow-2xl p-4 z-50 animate-in fade-in zoom-in-95 duration-100">
          {/* Year Navigation Header */}
          <div className="flex items-center justify-between pb-3 mb-3 border-b border-slate-100">
            <button
              type="button"
              onClick={() => setViewYear((y) => y - 1)}
              title="Previous year"
              className="p-1 rounded-md text-slate-400 hover:text-slate-800 hover:bg-slate-100 transition-colors cursor-pointer"
            >
              <span className="material-symbols-outlined text-[18px]">chevron_left</span>
            </button>
            <span className="text-sm font-bold text-slate-900 tracking-wide font-mono">
              {viewYear}
            </span>
            <button
              type="button"
              onClick={() => setViewYear((y) => y + 1)}
              title="Next year"
              className="p-1 rounded-md text-slate-400 hover:text-slate-800 hover:bg-slate-100 transition-colors cursor-pointer"
            >
              <span className="material-symbols-outlined text-[18px]">chevron_right</span>
            </button>
          </div>

          {/* 12 Months Grid */}
          <div className="grid grid-cols-3 gap-2">
            {SHORT_MONTHS.map((name, idx) => {
              const isSelected = viewYear === currentYear && idx + 1 === currentMonth
              return (
                <button
                  key={name}
                  type="button"
                  onClick={() => handleSelectMonth(idx)}
                  className={`py-2 px-2 text-xs rounded-xl font-semibold transition-all cursor-pointer ${
                    isSelected
                      ? 'bg-slate-900 text-white shadow-xs'
                      : 'text-slate-700 hover:bg-slate-100 hover:text-slate-900'
                  }`}
                >
                  {name}
                </button>
              )
            })}
          </div>

          {/* Footer Actions */}
          <div className="mt-3.5 pt-2.5 border-t border-slate-100 flex items-center justify-between">
            <button
              type="button"
              onClick={handleSelectThisMonth}
              className="text-xs font-semibold text-teal-800 hover:text-teal-900 hover:underline cursor-pointer"
            >
              This Month
            </button>
            <button
              type="button"
              onClick={() => setIsOpen(false)}
              className="px-2.5 py-1 text-xs font-medium text-slate-500 hover:text-slate-800 rounded-md hover:bg-slate-100 transition-colors cursor-pointer"
            >
              Close
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
