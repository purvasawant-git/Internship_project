import { useState, useRef, useEffect, type ReactNode } from 'react'

const SHORT_MONTHS = [
  'Jan', 'Feb', 'Mar', 'Apr',
  'May', 'Jun', 'Jul', 'Aug',
  'Sep', 'Oct', 'Nov', 'Dec',
]

const MONTH_NAMES = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
]

const WEEKDAYS = ['Su', 'Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa']

function usePopoverClose(isOpen: boolean, setIsOpen: (v: boolean) => void) {
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!isOpen) return
    function onDown(e: MouseEvent) {
      if (ref.current && !ref.current.contains(e.target as Node)) {
        setIsOpen(false)
      }
    }
    function onKey(e: KeyboardEvent) {
      if (e.key === 'Escape') setIsOpen(false)
    }
    document.addEventListener('mousedown', onDown)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onDown)
      document.removeEventListener('keydown', onKey)
    }
  }, [isOpen, setIsOpen])
  return ref
}

function CalendarPopoverShell({
  title,
  onPrev,
  onNext,
  children,
  align = 'left',
}: {
  title: string
  onPrev: () => void
  onNext: () => void
  children: ReactNode
  align?: 'left' | 'right'
}) {
  return (
    <div
      className={`absolute top-full mt-2 ${
        align === 'right' ? 'right-0' : 'left-0'
      } w-[276px] bg-white rounded-[8px] shadow-xl border border-slate-200 border-t-2 border-t-[#e11d48] p-3.5 z-50 font-['Inter',sans-serif] select-none`}
    >
      {/* Red-accented upward caret */}
      <span
        className={`absolute -top-[7px] ${
          align === 'right' ? 'right-4' : 'left-4'
        } w-3 h-3 bg-white border-l-2 border-t-2 border-[#e11d48] rotate-45`}
      />

      <div className="flex items-center justify-between mb-3">
        <button
          type="button"
          onClick={onPrev}
          className="h-7 w-7 flex items-center justify-center rounded-[6px] text-slate-500 hover:text-slate-900 hover:bg-slate-100 transition-colors cursor-pointer"
          aria-label="Previous"
        >
          <span className="material-symbols-outlined text-[18px]">chevron_left</span>
        </button>
        <span className="text-[14px] font-semibold text-slate-800">{title}</span>
        <button
          type="button"
          onClick={onNext}
          className="h-7 w-7 flex items-center justify-center rounded-[6px] text-slate-500 hover:text-slate-900 hover:bg-slate-100 transition-colors cursor-pointer"
          aria-label="Next"
        >
          <span className="material-symbols-outlined text-[18px]">chevron_right</span>
        </button>
      </div>

      {children}
    </div>
  )
}

export interface MonthPickerProps {
  value: string // "YYYY-MM"
  onChange: (value: string) => void
  placeholder?: string
  align?: 'left' | 'right'
  className?: string
}

export function MonthPicker({
  value,
  onChange,
  placeholder = 'Choose a month',
  align = 'left',
  className = '',
}: MonthPickerProps) {
  const [fallback] = useState(() => new Date())
  const parts = (value || '').split('-').map(Number)
  const hasValue = parts.length === 2 && !isNaN(parts[0]) && !isNaN(parts[1]) && parts[1] >= 1 && parts[1] <= 12
  const currentYear = hasValue ? parts[0] : fallback.getFullYear()
  const currentMonth = hasValue ? parts[1] : fallback.getMonth() + 1

  const [isOpen, setIsOpen] = useState(false)
  const [viewYear, setViewYear] = useState(currentYear)
  const ref = usePopoverClose(isOpen, setIsOpen)

  const displayLabel = hasValue ? `${MONTH_NAMES[currentMonth - 1]} ${currentYear}` : placeholder

  return (
    <div ref={ref} className={`relative inline-block w-full ${className}`}>
      <button
        type="button"
        onClick={() => {
          setViewYear(currentYear)
          setIsOpen((o) => !o)
        }}
        className="w-full h-9 px-3 bg-white border border-slate-300 rounded-[6px] text-[13px] font-medium text-slate-800 hover:border-slate-400 focus:outline-none focus:border-rose-500 flex items-center justify-between gap-2 cursor-pointer transition-colors"
      >
        <span className={hasValue ? 'text-slate-800 truncate' : 'text-slate-400 truncate'}>
          {displayLabel}
        </span>
        <span className="material-symbols-outlined text-[16px] text-slate-400 shrink-0">
          calendar_month
        </span>
      </button>

      {isOpen && (
        <CalendarPopoverShell
          title={String(viewYear)}
          onPrev={() => setViewYear((y) => y - 1)}
          onNext={() => setViewYear((y) => y + 1)}
          align={align}
        >
          <div className="grid grid-cols-4 gap-1.5">
            {SHORT_MONTHS.map((label, idx) => {
              const monthNum = idx + 1
              const isSelected = hasValue && viewYear === currentYear && monthNum === currentMonth
              return (
                <button
                  key={label}
                  type="button"
                  onClick={() => {
                    onChange(`${viewYear}-${String(monthNum).padStart(2, '0')}`)
                    setIsOpen(false)
                  }}
                  className={`h-8 rounded-[6px] text-[13px] font-medium transition-colors cursor-pointer ${
                    isSelected
                      ? 'bg-[#e11d48] text-white font-semibold'
                      : 'text-slate-700 hover:bg-slate-100'
                  }`}
                >
                  {label}
                </button>
              )
            })}
          </div>
        </CalendarPopoverShell>
      )}
    </div>
  )
}

export interface YearPickerProps {
  value: number
  onChange: (year: number) => void
  align?: 'left' | 'right'
  className?: string
  suffix?: string
}

export function YearPicker({
  value,
  onChange,
  align = 'left',
  className = '',
  suffix = '',
}: YearPickerProps) {
  const [isOpen, setIsOpen] = useState(false)
  const [startYear, setStartYear] = useState(() => Math.floor((value || new Date().getFullYear()) / 12) * 12)
  const ref = usePopoverClose(isOpen, setIsOpen)

  const years = Array.from({ length: 12 }, (_, i) => startYear + i)

  return (
    <div ref={ref} className={`relative inline-block w-full ${className}`}>
      <button
        type="button"
        onClick={() => {
          setStartYear(Math.floor((value || new Date().getFullYear()) / 12) * 12)
          setIsOpen((o) => !o)
        }}
        className="w-full h-9 px-3 bg-white border border-slate-300 rounded-[6px] text-[13px] font-medium text-slate-800 hover:border-slate-400 focus:outline-none focus:border-rose-500 flex items-center justify-between gap-2 cursor-pointer transition-colors"
      >
        <span className="truncate">
          {value}
          {suffix ? ` ${suffix}` : ''}
        </span>
        <span className="material-symbols-outlined text-[16px] text-slate-400 shrink-0">
          calendar_today
        </span>
      </button>

      {isOpen && (
        <CalendarPopoverShell
          title={`${startYear} – ${startYear + 11}`}
          onPrev={() => setStartYear((y) => y - 12)}
          onNext={() => setStartYear((y) => y + 12)}
          align={align}
        >
          <div className="grid grid-cols-4 gap-1.5">
            {years.map((yr) => {
              const isSelected = yr === value
              return (
                <button
                  key={yr}
                  type="button"
                  onClick={() => {
                    onChange(yr)
                    setIsOpen(false)
                  }}
                  className={`h-8 rounded-[6px] text-[13px] font-medium transition-colors cursor-pointer ${
                    isSelected
                      ? 'bg-[#e11d48] text-white font-semibold'
                      : 'text-slate-700 hover:bg-slate-100'
                  }`}
                >
                  {yr}
                </button>
              )
            })}
          </div>
        </CalendarPopoverShell>
      )}
    </div>
  )
}

export interface DatePickerProps {
  value: string // "YYYY-MM-DD"
  onChange: (value: string) => void
  placeholder?: string
  align?: 'left' | 'right'
  className?: string
  disabled?: boolean
}

export function DatePicker({
  value,
  onChange,
  placeholder = 'Select date',
  align = 'left',
  className = '',
  disabled = false,
}: DatePickerProps) {
  const [today] = useState(() => new Date())
  const parts = (value || '').split('-').map(Number)
  const hasValue = parts.length === 3 && !isNaN(parts[0]) && !isNaN(parts[1]) && !isNaN(parts[2])
  const selYear = hasValue ? parts[0] : today.getFullYear()
  const selMonth = hasValue ? parts[1] - 1 : today.getMonth()

  const [isOpen, setIsOpen] = useState(false)
  const [viewYear, setViewYear] = useState(selYear)
  const [viewMonth, setViewMonth] = useState(selMonth)
  const ref = usePopoverClose(isOpen, setIsOpen)

  const daysInMonth = new Date(viewYear, viewMonth + 1, 0).getDate()
  const firstWeekday = new Date(viewYear, viewMonth, 1).getDay()
  const cells: (number | null)[] = [
    ...Array.from({ length: firstWeekday }, () => null),
    ...Array.from({ length: daysInMonth }, (_, i) => i + 1),
  ]

  const formatDisplay = () => {
    if (!hasValue) return placeholder
    return `${String(parts[2]).padStart(2, '0')} ${SHORT_MONTHS[parts[1] - 1]} ${parts[0]}`
  }

  const handlePrevMonth = () => {
    if (viewMonth === 0) {
      setViewMonth(11)
      setViewYear((y) => y - 1)
    } else {
      setViewMonth((m) => m - 1)
    }
  }

  const handleNextMonth = () => {
    if (viewMonth === 11) {
      setViewMonth(0)
      setViewYear((y) => y + 1)
    } else {
      setViewMonth((m) => m + 1)
    }
  }

  const todayIso = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, '0')}-${String(
    today.getDate()
  ).padStart(2, '0')}`

  return (
    <div ref={ref} className={`relative inline-block w-full ${className}`}>
      <button
        type="button"
        disabled={disabled}
        onClick={() => {
          setViewYear(selYear)
          setViewMonth(selMonth)
          setIsOpen((o) => !o)
        }}
        className="w-full h-9 px-3 bg-white border border-slate-300 rounded-[6px] text-[13px] font-medium text-slate-800 hover:border-slate-400 focus:outline-none focus:border-rose-500 flex items-center justify-between gap-2 cursor-pointer transition-colors disabled:bg-slate-100 disabled:text-slate-500 disabled:cursor-not-allowed"
      >
        <span className={hasValue ? 'text-slate-800 truncate' : 'text-slate-400 truncate'}>
          {formatDisplay()}
        </span>
        <span className="material-symbols-outlined text-[16px] text-slate-400 shrink-0">
          event
        </span>
      </button>

      {isOpen && (
        <CalendarPopoverShell
          title={`${SHORT_MONTHS[viewMonth]} ${viewYear}`}
          onPrev={handlePrevMonth}
          onNext={handleNextMonth}
          align={align}
        >
          <div className="grid grid-cols-7 gap-1 mb-1.5 text-center">
            {WEEKDAYS.map((w) => (
              <div key={w} className="text-[11px] font-medium text-slate-400 py-0.5">
                {w}
              </div>
            ))}
          </div>
          <div className="grid grid-cols-7 gap-1 text-center">
            {cells.map((day, idx) => {
              if (!day) return <div key={`empty-${idx}`} className="h-7" />
              const iso = `${viewYear}-${String(viewMonth + 1).padStart(2, '0')}-${String(day).padStart(
                2,
                '0'
              )}`
              const isSelected = hasValue && iso === value
              const isToday = iso === todayIso
              return (
                <button
                  key={iso}
                  type="button"
                  onClick={() => {
                    onChange(iso)
                    setIsOpen(false)
                  }}
                  className={`h-7 rounded-[6px] text-[12px] font-medium transition-colors cursor-pointer ${
                    isSelected
                      ? 'bg-[#e11d48] text-white font-semibold'
                      : isToday
                      ? 'bg-rose-50 text-[#e11d48] font-semibold'
                      : 'text-slate-700 hover:bg-slate-100'
                  }`}
                >
                  {day}
                </button>
              )
            })}
          </div>
          <div className="mt-2 pt-2 border-t border-slate-100 flex justify-between items-center">
            <button
              type="button"
              onClick={() => {
                onChange(todayIso)
                setIsOpen(false)
              }}
              className="text-[12px] font-semibold text-[#e11d48] hover:underline cursor-pointer"
            >
              Today
            </button>
            <button
              type="button"
              onClick={() => setIsOpen(false)}
              className="text-[12px] text-slate-500 hover:text-slate-800 cursor-pointer"
            >
              Close
            </button>
          </div>
        </CalendarPopoverShell>
      )}
    </div>
  )
}
