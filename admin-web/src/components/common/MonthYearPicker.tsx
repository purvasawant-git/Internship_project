import { useState, useRef, useEffect } from 'react'

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

interface MonthYearPickerProps {
  month: string
  year: number
  onChange: (month: string, year: number) => void
  placeholder?: string
}

/**
 * Single-field Month & Year grid picker with red accent styling.
 */
export function MonthYearPicker({
  month,
  year,
  onChange,
  placeholder = 'Choose a month',
}: MonthYearPickerProps) {
  const [isOpen, setIsOpen] = useState(false)
  const [viewYear, setViewYear] = useState<number>(year || 2026)
  const containerRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    function handleOutsideClick(e: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setIsOpen(false)
      }
    }
    if (isOpen) {
      document.addEventListener('mousedown', handleOutsideClick)
    }
    return () => document.removeEventListener('mousedown', handleOutsideClick)
  }, [isOpen])

  const handleToggle = () => {
    if (!isOpen) {
      setViewYear(year || 2026)
    }
    setIsOpen((prev) => !prev)
  }

  const handleSelectMonth = (m: string) => {
    onChange(m, viewYear)
    setIsOpen(false)
  }

  return (
    <div ref={containerRef} className="relative">
      {/* Trigger Field */}
      <button
        type="button"
        onClick={handleToggle}
        className="w-full h-8 px-2.5 rounded-lg border border-slate-200 hover:border-slate-300 focus:outline-none bg-white text-xs text-slate-800 flex items-center justify-between cursor-pointer transition-colors"
      >
        <span className={month ? 'font-medium text-slate-900' : 'text-slate-400'}>
          {month ? `${month} ${year}` : placeholder}
        </span>
        <span className="material-symbols-outlined text-[16px] text-slate-400">
          calendar_month
        </span>
      </button>

      {/* Month Grid Popover */}
      {isOpen && (
        <div className="absolute left-0 top-10 w-64 bg-white border border-slate-200 border-t-2 border-t-rose-600 rounded-md shadow-xl p-3 z-50 select-none">
          {/* Top-left notch arrow matching mockup */}
          <div className="absolute -top-[7px] left-4 w-3 h-3 bg-white border-l-2 border-t-2 border-rose-600 rotate-45" />

          {/* Header: < Year > */}
          <div className="flex items-center justify-between px-1 pb-2.5">
            <button
              type="button"
              onClick={() => setViewYear((y) => y - 1)}
              className="w-7 h-7 flex items-center justify-center rounded hover:bg-rose-50 text-slate-700 hover:text-rose-600 cursor-pointer font-semibold transition-colors"
              aria-label="Previous year"
            >
              ‹
            </button>
            <span className="text-xs font-semibold text-slate-900">{viewYear}</span>
            <button
              type="button"
              onClick={() => setViewYear((y) => y + 1)}
              className="w-7 h-7 flex items-center justify-center rounded hover:bg-rose-50 text-slate-700 hover:text-rose-600 cursor-pointer font-semibold transition-colors"
              aria-label="Next year"
            >
              ›
            </button>
          </div>

          {/* 4x3 Month Grid */}
          <div className="grid grid-cols-4 gap-1">
            {MONTHS.map((m) => {
              const isSelected = month === m && year === viewYear
              return (
                <button
                  key={m}
                  type="button"
                  onClick={() => handleSelectMonth(m)}
                  className={`h-9 rounded text-xs transition-colors cursor-pointer flex items-center justify-center ${
                    isSelected
                      ? 'bg-rose-50 text-rose-600 font-semibold'
                      : 'text-slate-800 hover:bg-slate-50 font-normal'
                  }`}
                >
                  {m}
                </button>
              )
            })}
          </div>
        </div>
      )}
    </div>
  )
}
