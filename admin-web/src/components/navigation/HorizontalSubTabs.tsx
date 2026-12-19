import { useState, useRef, useEffect } from 'react'
import { NavLink, useLocation } from 'react-router-dom'

export interface LeafTabItem {
  label: string
  to: string
  visible?: boolean
}

export interface SubTabItem {
  label: string
  to?: string
  leafTabs?: LeafTabItem[]
  visible?: boolean
}

export interface HorizontalSubTabsProps {
  activeModuleName: string
  subTabs: SubTabItem[]
  onModuleClick?: () => void
  resolveTargetUrl?: (to: string) => string
}

export function HorizontalSubTabs({
  activeModuleName,
  subTabs,
  onModuleClick,
  resolveTargetUrl,
}: HorizontalSubTabsProps) {
  const location = useLocation()
  const [openSubTab, setOpenSubTab] = useState<string | null>(null)
  const hoverTimeoutRef = useRef<number | null>(null)

  const visibleTabs = subTabs.filter((t) => t.visible !== false)

  // Close dropdown on route change
  const [prevPath, setPrevPath] = useState(location.pathname)
  if (prevPath !== location.pathname) {
    setPrevPath(location.pathname)
    setOpenSubTab(null)
  }

  const handleMouseEnter = (label: string) => {
    if (hoverTimeoutRef.current) {
      clearTimeout(hoverTimeoutRef.current)
      hoverTimeoutRef.current = null
    }
    setOpenSubTab(label)
  }

  const handleMouseLeave = () => {
    hoverTimeoutRef.current = window.setTimeout(() => {
      setOpenSubTab(null)
    }, 250)
  }

  // Close on Escape key
  useEffect(() => {
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        setOpenSubTab(null)
      }
    }
    document.addEventListener('keydown', handleKeyDown)
    return () => {
      document.removeEventListener('keydown', handleKeyDown)
    }
  }, [])

  if (visibleTabs.length === 0) {
    return null
  }

  return (
    <div className="flex items-center gap-1.5 sm:gap-2 py-0.5 max-w-full">
      {/* ── Active Module Badge (Matches Image 2 Pill) ── */}
      <button
        type="button"
        onClick={onModuleClick}
        title={`Active Module: ${activeModuleName}`}
        className="px-2.5 py-1 text-xs font-semibold rounded-lg bg-rose-50/90 text-rose-700 border border-rose-200/80 shadow-2xs shrink-0 flex items-center cursor-pointer hover:bg-rose-100/70 transition-colors select-none"
      >
        <span>{activeModuleName}</span>
      </button>

      {/* ── Horizontally Arranged 2-Tier Sub-Tabs ── */}
      <nav className="flex items-center gap-1 shrink-0" aria-label="Sub Navigation">
        {visibleTabs.map((tab) => {
          const hasLeafTabs = tab.leafTabs && tab.leafTabs.length > 0
          const isOpen = openSubTab === tab.label

          // Check if any leaf tab is active
          const isLeafActive =
            hasLeafTabs &&
            tab.leafTabs?.some(
              (leaf) =>
                location.pathname === leaf.to ||
                (leaf.to !== '/' && location.pathname.startsWith(leaf.to))
            )

          // Direct route check if no leaf tabs
          const isDirectActive =
            !hasLeafTabs &&
            tab.to &&
            (location.pathname === tab.to ||
              (tab.to !== '/' && location.pathname.startsWith(tab.to)) ||
              (tab.to === '/duties/shifts' && location.pathname === '/dashboard') ||
              (tab.to === '/dashboard' && location.pathname.startsWith('/duties')) ||
              (tab.to === '/categories/branches' && location.pathname === '/categories'))

          const isTabActive = Boolean(isLeafActive || isDirectActive)

          // ── If it has 3-tier leaf tabs, hover over 2-tier tab opens the vertical list ──
          if (hasLeafTabs) {
            return (
              <div
                key={tab.label}
                className="relative inline-block"
                onMouseEnter={() => handleMouseEnter(tab.label)}
                onMouseLeave={handleMouseLeave}
              >
                {/* 2-Tier Tab Header */}
                <button
                  type="button"
                  onClick={() => setOpenSubTab((prev) => (prev === tab.label ? null : tab.label))}
                  aria-expanded={isOpen}
                  aria-haspopup="true"
                  className={`group px-2.5 sm:px-3 py-1.5 text-xs rounded-lg transition-all flex items-center gap-1 shrink-0 select-none cursor-pointer ${
                    isOpen
                      ? 'bg-slate-100/90 text-slate-900 font-semibold'
                      : isTabActive
                      ? 'text-slate-900 font-semibold bg-slate-50'
                      : 'text-slate-600 hover:text-slate-900 hover:bg-slate-50 font-medium'
                  }`}
                >
                  <span className="whitespace-nowrap">{tab.label}</span>
                  <span
                    className={`text-[10px] text-slate-400 group-hover:text-slate-600 transition-transform duration-200 ${
                      isOpen ? 'rotate-180 text-slate-700' : ''
                    }`}
                  >
                    ▾
                  </span>
                </button>

                {/* ── 3-Tier Vertically Listed Leaf Tabs with Expanding Pink Indicator ── */}
                {isOpen && (
                  <div
                    role="menu"
                    className="absolute left-0 top-full pt-1.5 z-50 animate-in fade-in slide-in-from-top-1 zoom-in-95 duration-150"
                  >
                    <div className="w-56 sm:w-60 rounded-xl bg-white border border-slate-200/90 shadow-xl p-1.5 flex flex-col gap-0.5">
                      {tab.leafTabs
                        ?.filter((leaf) => leaf.visible !== false)
                        .map((leaf) => {
                          const isCurrentLeafActive =
                            location.pathname === leaf.to ||
                            (leaf.to !== '/' && location.pathname.startsWith(leaf.to))

                          return (
                            <NavLink
                              key={leaf.to}
                              to={resolveTargetUrl ? resolveTargetUrl(leaf.to) : leaf.to}
                              role="menuitem"
                              onClick={() => setOpenSubTab(null)}
                              className={`group flex items-center gap-2.5 px-2.5 py-1.5 rounded-lg text-xs transition-colors duration-150 ${
                                isCurrentLeafActive
                                  ? 'bg-rose-50/80 text-slate-900 font-semibold'
                                  : 'text-slate-700 hover:text-slate-900 hover:bg-rose-50/60 font-normal'
                              }`}
                            >
                              {/* Expanding Vertical Line Indicator (Matches Reference Image) */}
                              <div className="w-1.5 h-5 flex items-center justify-center shrink-0">
                                <span
                                  className={`w-1 rounded-full transition-all duration-200 ease-out ${
                                    isCurrentLeafActive
                                      ? 'h-5 bg-rose-500'
                                      : 'h-2.5 bg-rose-400/90 group-hover:h-5 group-hover:bg-rose-500'
                                  }`}
                                />
                              </div>

                              <span className="truncate">{leaf.label}</span>
                            </NavLink>
                          )
                        })}
                    </div>
                  </div>
                )}
              </div>
            )
          }

          // ── Direct Link 2-Tier Sub-Tab (No Leaf Tabs) ──
          return (
            <NavLink
              key={tab.label}
              to={resolveTargetUrl ? resolveTargetUrl(tab.to || '#') : tab.to || '#'}
              className={`px-2.5 sm:px-3 py-1.5 text-xs rounded-lg transition-all flex items-center shrink-0 select-none cursor-pointer ${
                isDirectActive
                  ? 'text-slate-900 font-semibold bg-slate-100/90 shadow-2xs'
                  : 'text-slate-600 hover:text-slate-900 hover:bg-slate-50 font-medium'
              }`}
            >
              <span className="whitespace-nowrap">{tab.label}</span>
            </NavLink>
          )
        })}
      </nav>
    </div>
  )
}
