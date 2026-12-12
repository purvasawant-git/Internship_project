import { useState, useRef, useEffect, type ReactNode } from 'react'

export interface AppModuleItem {
  id: string
  name: string
  icon: ReactNode
  defaultPath: string
  visible?: boolean
}

export interface AppLauncherMenuProps {
  activeModuleId: string
  modules: AppModuleItem[]
  onSelectModule: (module: AppModuleItem) => void
}

export function WaffleGridIcon({ className = 'w-5 h-5 text-slate-600' }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="currentColor">
      <circle cx="5" cy="5" r="2" />
      <circle cx="12" cy="5" r="2" />
      <circle cx="19" cy="5" r="2" />
      <circle cx="5" cy="12" r="2" />
      <circle cx="12" cy="12" r="2" />
      <circle cx="19" cy="12" r="2" />
      <circle cx="5" cy="19" r="2" />
      <circle cx="12" cy="19" r="2" />
      <circle cx="19" cy="19" r="2" />
    </svg>
  )
}

export function AppLauncherMenu({
  activeModuleId,
  modules,
  onSelectModule,
}: AppLauncherMenuProps) {
  const [isOpen, setIsOpen] = useState(false)
  const menuRef = useRef<HTMLDivElement>(null)
  const hoverTimeoutRef = useRef<number | null>(null)

  const visibleModules = modules.filter((m) => m.visible !== false)

  // Smooth hover enter
  const handleMouseEnter = () => {
    if (hoverTimeoutRef.current) {
      clearTimeout(hoverTimeoutRef.current)
      hoverTimeoutRef.current = null
    }
    setIsOpen(true)
  }

  // Smooth hover leave with grace timeout
  const handleMouseLeave = () => {
    hoverTimeoutRef.current = window.setTimeout(() => {
      setIsOpen(false)
    }, 250)
  }

  // Close on outside click or Escape
  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (menuRef.current && !menuRef.current.contains(event.target as Node)) {
        setIsOpen(false)
      }
    }
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        setIsOpen(false)
      }
    }

    document.addEventListener('mousedown', handleClickOutside)
    document.addEventListener('keydown', handleKeyDown)
    return () => {
      document.removeEventListener('mousedown', handleClickOutside)
      document.removeEventListener('keydown', handleKeyDown)
    }
  }, [])

  return (
    <div
      ref={menuRef}
      className="relative inline-block"
      onMouseEnter={handleMouseEnter}
      onMouseLeave={handleMouseLeave}
    >
      {/* ── Left Top Corner Trigger Button (Opens on Hover) ── */}
      <button
        type="button"
        onClick={() => setIsOpen((prev) => !prev)}
        aria-expanded={isOpen}
        aria-haspopup="true"
        title="Hover or click to open Apps Navigation"
        className={`p-1.5 sm:p-2 rounded-xl transition-all flex items-center justify-center cursor-pointer select-none focus:outline-none focus:ring-2 focus:ring-slate-300 ${
          isOpen
            ? 'bg-slate-100 text-slate-900 shadow-inner'
            : 'text-slate-600 hover:text-slate-900 hover:bg-slate-100/80'
        }`}
      >
        <WaffleGridIcon className="w-4.5 h-4.5 text-current" />
      </button>

      {/* ── Slim Popover Menu at Extreme Left (Opens on Hover, Closes on Leave) ── */}
      {isOpen && (
        <div
          role="menu"
          className="fixed top-14 sm:top-15 left-2 sm:left-3 w-56 sm:w-60 rounded-xl bg-white border border-slate-200/90 shadow-2xl p-2 z-50 animate-in fade-in slide-in-from-top-1 zoom-in-95 duration-200"
        >
          {/* Header: Subtle "Your Apps" without "AutoRiders" on top right */}
          <div className="px-2 py-1 border-b border-slate-100 mb-1 flex items-center justify-between">
            <span className="text-[10px] font-medium text-slate-400">
              Your Apps
            </span>
          </div>

          {/* Module List: Slim, Clean, No Subtitle Text, No Red Dot */}
          <div className="flex flex-col gap-0.5">
            {visibleModules.map((mod) => {
              const isSelected = activeModuleId === mod.id

              return (
                <button
                  key={mod.id}
                  type="button"
                  onClick={() => {
                    onSelectModule(mod)
                    setIsOpen(false)
                  }}
                  role="menuitem"
                  className={`w-full flex items-center gap-2.5 px-2.5 py-2 rounded-lg transition-all cursor-pointer text-left group ${
                    isSelected
                      ? 'bg-rose-50/80 text-rose-700 font-semibold'
                      : 'hover:bg-slate-50 text-slate-700 hover:text-slate-900 font-medium'
                  }`}
                >
                  {/* Smaller, Pleasant Icon Container */}
                  <div
                    className={`w-7 h-7 rounded-lg flex items-center justify-center shrink-0 transition-transform group-hover:scale-105 ${
                      isSelected
                        ? 'bg-rose-100 text-[#bb0017]'
                        : 'bg-slate-100 text-slate-600 group-hover:bg-slate-200/80'
                    }`}
                  >
                    {mod.icon}
                  </div>

                  {/* Title Only */}
                  <span
                    className={`text-xs truncate ${
                      isSelected ? 'text-[#bb0017] font-bold' : 'text-slate-800'
                    }`}
                  >
                    {mod.name}
                  </span>
                </button>
              )
            })}
          </div>
        </div>
      )}
    </div>
  )
}
