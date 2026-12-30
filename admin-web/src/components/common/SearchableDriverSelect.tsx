import { useEffect, useMemo, useRef, useState } from 'react'

export interface SearchableDriverOption {
  driver_id: number
  name: string
  emp_code?: string
}

interface SearchableDriverSelectProps {
  drivers: SearchableDriverOption[]
  value: string
  onChange: (driverId: string) => void
  placeholder?: string
  allowNone?: boolean
  noneLabel?: string
  required?: boolean
}

export function SearchableDriverSelect({
  drivers,
  value,
  onChange,
  placeholder = 'Type driver name...',
  allowNone = false,
  noneLabel = 'None',
  required = false,
}: SearchableDriverSelectProps) {
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const containerRef = useRef<HTMLDivElement>(null)

  const selectedDriver = useMemo(
    () => drivers.find((d) => String(d.driver_id) === value) || null,
    [drivers, value]
  )

  useEffect(() => {
    const onDocClick = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false)
        setQuery('')
      }
    }
    document.addEventListener('mousedown', onDocClick)
    return () => document.removeEventListener('mousedown', onDocClick)
  }, [])

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (!q) return drivers
    return drivers.filter((d) => {
      const nameLower = d.name.toLowerCase()
      if (nameLower.includes(q)) return true
      const initials = d.name
        .split(/\s+/)
        .filter(Boolean)
        .map((p) => p[0]?.toLowerCase() || '')
        .join('')
      return initials.includes(q)
    })
  }, [drivers, query])

  const displayText = open ? query : selectedDriver ? selectedDriver.name : allowNone ? noneLabel : ''

  return (
    <div ref={containerRef} className="relative">
      <div className="relative flex items-center">
        <input
          type="text"
          value={displayText}
          placeholder={placeholder}
          required={required && !value}
          onFocus={() => {
            setOpen(true)
            setQuery('')
          }}
          onChange={(e) => {
            setQuery(e.target.value)
            if (!open) setOpen(true)
          }}
          className="w-full h-9 pl-3 pr-8 border border-slate-300 rounded-[6px] bg-white text-[13px] text-slate-800 focus:outline-none focus:border-rose-500"
        />
        <button
          type="button"
          tabIndex={-1}
          onClick={() => {
            setOpen((o) => !o)
            setQuery('')
          }}
          className="absolute right-2 text-slate-400 hover:text-slate-600 cursor-pointer flex items-center"
        >
          <span className="material-symbols-outlined text-[18px]">
            {open ? 'expand_less' : 'expand_more'}
          </span>
        </button>
      </div>

      {open && (
        <div className="absolute left-0 right-0 mt-1 max-h-52 overflow-y-auto bg-white border border-slate-200 rounded-[6px] shadow-lg z-50 divide-y divide-slate-100">
          {allowNone && (
            <button
              type="button"
              onClick={() => {
                onChange('')
                setOpen(false)
                setQuery('')
              }}
              className={`w-full text-left px-3 py-2 text-[13px] hover:bg-slate-50 cursor-pointer ${
                value === '' ? 'bg-rose-50 font-semibold text-rose-700' : 'text-slate-500'
              }`}
            >
              {noneLabel}
            </button>
          )}
          {filtered.length === 0 ? (
            <div className="px-3 py-2.5 text-[12px] text-slate-400">No matching drivers</div>
          ) : (
            filtered.map((d) => {
              const isSelected = String(d.driver_id) === value
              return (
                <button
                  key={d.driver_id}
                  type="button"
                  onClick={() => {
                    onChange(String(d.driver_id))
                    setOpen(false)
                    setQuery('')
                  }}
                  className={`w-full text-left px-3 py-2 text-[13px] hover:bg-rose-50/70 cursor-pointer ${
                    isSelected ? 'bg-rose-50 font-semibold text-rose-700' : 'text-slate-800'
                  }`}
                >
                  {d.name}
                </button>
              )
            })
          )}
        </div>
      )}
    </div>
  )
}
