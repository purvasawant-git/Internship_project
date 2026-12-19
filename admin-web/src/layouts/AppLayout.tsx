import { useState, useMemo, useEffect, useRef, type ReactNode } from 'react'
import { NavLink, useOutlet, useNavigate, useLocation } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'
import { can } from '../auth/rbac'
import { ChangePasswordModal } from '../components/common/ChangePasswordModal'
import { AdminProfileModal } from '../components/masters/AdminProfileModal'
import { AppLauncherMenu, type AppModuleItem } from '../components/navigation/AppLauncherMenu'
import { HorizontalSubTabs, type SubTabItem } from '../components/navigation/HorizontalSubTabs'

interface ModuleConfig extends AppModuleItem {
  subTabs: SubTabItem[]
}

export default function AppLayout() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()

  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
  const [showProfileModal, setShowProfileModal] = useState(false)

  // Permissions checks
  const canViewShifts = can(user, 'view', 'shifts')
  const canViewAttendance = can(user, 'view', 'attendance')
  const canViewDuties = can(user, 'view', 'operations') || canViewShifts
  const canViewDrivers = can(user, 'view', 'drivers')
  const canViewAdmins = can(user, 'view', 'admins')
  const canViewCategories = can(user, 'view', 'categories')
  const isBranchScoped = user?.role === 'branch_admin' || user?.role === 'branch_operator'
  const canViewMasters = canViewDrivers || canViewAdmins

  const handleLogout = () => {
    logout()
    navigate('/login', { replace: true })
  }

  const isAttendancePage = location.pathname === '/attendance'

  // ── All Modules & 3-Tier Hierarchy (Tabs -> SubTabs -> Leaf Tabs) ──────────
  const allModules: ModuleConfig[] = useMemo(
    () => [
      // 0. Dashboard -> Overview
      {
        id: 'dashboard',
        name: 'Dashboard',
        icon: <span className="material-symbols-outlined text-[18px]">dashboard</span>,
        defaultPath: '/dashboard',
        visible: true,
        subTabs: [
          {
            label: 'Overview',
            to: '/dashboard',
            visible: true,
          },
        ],
      },

      // 1. Duties -> Shifts
      {
        id: 'duties',
        name: 'Duties',
        icon: <span className="material-symbols-outlined text-[18px]">schedule</span>,
        defaultPath: '/duties/shifts',
        visible: canViewDuties,
        subTabs: [
          {
            label: 'Shifts',
            to: '/duties/shifts',
            visible: canViewDuties,
          },
        ],
      },

      // 1b. Live -> List, Map
      {
        id: 'live',
        name: 'Live',
        icon: <span className="material-symbols-outlined text-[18px]">location_on</span>,
        defaultPath: '/live/list',
        visible: true,
        subTabs: [
          {
            label: 'List',
            to: '/live/list',
            visible: true,
          },
          {
            label: 'Map',
            to: '/live/map',
            visible: true,
          },
        ],
      },

      // 2. Chauffeur Management -> Attendance, Leave, Admin Tools
      {
        id: 'chauffeur',
        name: 'Chauffeur Management',
        icon: <span className="material-symbols-outlined text-[18px]">how_to_reg</span>,
        defaultPath: '/attendance',
        visible: true,
        subTabs: [
          {
            label: 'Attendance',
            to: '/attendance',
            leafTabs: [
              { label: 'Who Is In', to: '/chauffeur/attendance/who-is-in' },
              { label: 'Attendance', to: '/attendance', visible: canViewAttendance },
              { label: 'Overtime', to: '/chauffeur/attendance/overtime' },
            ],
          },
          {
            label: 'Leave',
            to: '/chauffeur/leave/calendar',
            leafTabs: [
              { label: 'Leave Calendar', to: '/chauffeur/leave/calendar' },
              { label: 'Leave Granter', to: '/chauffeur/leave/granter' },
              { label: 'Employee Leave', to: '/chauffeur/leave/employee' },
            ],
          },
          {
            label: 'Admin Tools',
            to: '/chauffeur/admin-tools/holidays',
            leafTabs: [
              { label: 'Holiday List', to: '/chauffeur/admin-tools/holidays' },
              { label: 'Leave', to: '/chauffeur/admin-tools/leave' },
            ],
          },
        ],
      },

      // 3. Payroll -> Payroll Inputs, Process, Verify, Published Info
      {
        id: 'payroll',
        name: 'Payroll',
        icon: <span className="material-symbols-outlined text-[18px]">payments</span>,
        defaultPath: '/payroll/inputs/salary',
        visible: true,
        subTabs: [
          {
            label: 'Payroll Inputs',
            to: '/payroll/inputs/salary',
            leafTabs: [
              { label: 'Salary', to: '/payroll/inputs/salary' },
              { label: 'Loan', to: '/payroll/inputs/loan' },
              { label: 'Income Tax', to: '/payroll/inputs/income-tax' },
              { label: 'Reimbursement', to: '/payroll/inputs/reimbursement' },
              { label: 'Leave Tracker', to: '/payroll/inputs/leave-tracker' },
              { label: 'Stop Salary', to: '/payroll/inputs/stop-salary' },
              { label: 'Arrears', to: '/payroll/inputs/arrears' },
              { label: 'Final Settlement', to: '/payroll/inputs/final-settlement' },
              { label: 'Overtime Rate', to: '/payroll/inputs/overtime-rate' },
            ],
          },
          {
            label: 'Process',
            to: '/payroll/process/run',
            leafTabs: [
              { label: 'Payroll Process', to: '/payroll/process/run' },
            ],
          },
          {
            label: 'Verify',
            to: '/payroll/verify/quick-salary',
            leafTabs: [
              { label: 'Quick Salary Statement', to: '/payroll/verify/quick-salary' },
              { label: 'Payroll Statement', to: '/payroll/verify/payroll-statement' },
            ],
          },
          {
            label: 'Published Info',
            to: '/payroll/published-info/payslip',
            leafTabs: [
              { label: 'Payslip', to: '/payroll/published-info/payslip' },
              { label: 'Payment Status', to: '/payroll/published-info/payment-status' },
              { label: 'CTC Payslip', to: '/payroll/published-info/ctc-payslip' },
              { label: 'OT Payslip', to: '/payroll/published-info/ot-payslip' },
              { label: 'YTD Summary', to: '/payroll/published-info/ytd-summary' },
              { label: 'Loan Statement', to: '/payroll/published-info/loan-statement' },
              { label: 'IT Statement', to: '/payroll/published-info/it-statement' },
            ],
          },
        ],
      },

      // 4. Master -> Driver, Admins, Ride Category, Branch Category
      {
        id: 'master',
        name: 'Master',
        icon: <span className="material-symbols-outlined text-[18px]">shield_person</span>,
        defaultPath: '/drivers',
        visible: canViewMasters || canViewCategories,
        subTabs: [
          {
            label: 'Driver',
            to: '/drivers',
            visible: canViewDrivers,
          },
          {
            label: 'Admins',
            to: '/admins',
            visible: canViewAdmins,
          },
          {
            label: 'Ride Category',
            to: '/categories/rides',
            visible: canViewCategories,
          },
          {
            label: 'Branch Category',
            to: '/categories/branches',
            visible: canViewCategories && !isBranchScoped,
          },
        ],
      },
    ],
    [
      canViewDuties,
      canViewAttendance,
      canViewMasters,
      canViewDrivers,
      canViewAdmins,
      canViewCategories,
      isBranchScoped,
    ]
  )

  // ── Determine Active Module from current URL ──────────────────────────────
  const activeModuleId = useMemo(() => {
    const path = location.pathname
    if (path.startsWith('/dashboard')) return 'dashboard'
    if (path.startsWith('/live')) return 'live'
    if (path.startsWith('/duties')) return 'duties'
    if (path.startsWith('/chauffeur') || path === '/attendance') return 'chauffeur'
    if (path.startsWith('/payroll')) return 'payroll'
    if (path.startsWith('/drivers') || path.startsWith('/admins') || path.startsWith('/categories')) return 'master'
    return 'duties'
  }, [location.pathname])

  const activeModule = useMemo(() => {
    return allModules.find((m) => m.id === activeModuleId) || allModules[0]
  }, [allModules, activeModuleId])

  // ── Session Keep-Alive Tab State & Last-Visited Module Sub-Tab + Scroll ────
  const currentOutlet = useOutlet()
  const [visitedOutlets, setVisitedOutlets] = useState<Record<string, ReactNode>>({})
  const lastUrlByModuleRef = useRef<Record<string, string>>({})
  const lastUrlByPathnameRef = useRef<Record<string, string>>({})
  const scrollByPathnameRef = useRef<Record<string, number>>({})
  const prevPathnameRef = useRef<string>(location.pathname)

  const resolveTargetUrl = (to: string) => lastUrlByPathnameRef.current[to] || to

  useEffect(() => {
    const prevPath = prevPathnameRef.current
    if (prevPath !== location.pathname) {
      scrollByPathnameRef.current[prevPath] = window.scrollY
      prevPathnameRef.current = location.pathname
    }

    const fullUrl = `${location.pathname}${location.search}`
    lastUrlByModuleRef.current[activeModuleId] = fullUrl
    lastUrlByPathnameRef.current[location.pathname] = fullUrl

    if (currentOutlet) {
      setVisitedOutlets((prev) => {
        if (prev[location.pathname]) return prev
        return { ...prev, [location.pathname]: currentOutlet }
      })
    }

    const savedScroll = scrollByPathnameRef.current[location.pathname] ?? 0
    requestAnimationFrame(() => window.scrollTo(0, savedScroll))
    window.dispatchEvent(new CustomEvent('tab:activated', { detail: { pathname: location.pathname } }))
  }, [location.pathname, location.search, activeModuleId, currentOutlet])

  // On selecting a module from the Left Navig Launcher, restore its last-visited sub-tab in this session
  const handleSelectModule = (mod: AppModuleItem) => {
    navigate(lastUrlByModuleRef.current[mod.id] || mod.defaultPath)
  }

  if (user?.must_change_password) {
    return <ChangePasswordModal />
  }

  return (
    <div
      className={`bg-slate-50/60 flex flex-col text-slate-800 ${
        isAttendancePage ? 'h-screen overflow-hidden' : 'min-h-screen'
      }`}
    >
      {/* ── Main Navigation Header ── */}
      <header className="fixed top-0 left-0 right-0 z-40 bg-white border-b border-slate-200 shadow-2xs">
        <div className="h-14 sm:h-15 w-full px-2 sm:px-5 flex items-center justify-between gap-2 sm:gap-4">
          {/* Left: App Launcher Icon + Brand + Horizontal Sub-Tabs */}
          <div className="flex items-center gap-1.5 sm:gap-3 min-w-0 flex-1">
            {/* 1. Left Navig Bar Icon (3x3 Grid Launcher for Main Tabs) */}
            <AppLauncherMenu
              activeModuleId={activeModuleId}
              modules={allModules}
              onSelectModule={handleSelectModule}
            />

            {/* 2. Brand Logo & Name */}
            <div className="flex items-center gap-1.5 sm:gap-2 shrink-0">
              <img
                src="/autoriders_logo.png"
                alt="AutoRiders"
                className="h-6 sm:h-7 w-auto object-contain"
              />
              <span className="hidden xl:inline font-bold text-xs tracking-wide text-slate-900 leading-none">
                AUTORIDERS
              </span>
            </div>

            {/* Vertical Separator */}
            <div className="h-4 w-px bg-slate-200 shrink-0 hidden md:block" />

            {/* 3. Horizontal Navig Bar opened at the top (100% matches Image 2) */}
            <div className="min-w-0 flex-1 relative">
              <HorizontalSubTabs
                activeModuleName={activeModule.name}
                subTabs={activeModule.subTabs}
                resolveTargetUrl={resolveTargetUrl}
              />
            </div>
          </div>

          {/* Right Tools: User Profile, Logout, Mobile Drawer Trigger */}
          <div className="flex items-center gap-1.5 sm:gap-2.5 shrink-0">
            {/* User Profile (Clickable to open profile card) */}
            <button
              type="button"
              onClick={() => setShowProfileModal(true)}
              title="Click to view your profile"
              className="flex items-center gap-2 px-2 py-1 rounded-lg hover:bg-slate-100/90 transition-all cursor-pointer text-left focus:outline-none focus:ring-1 focus:ring-slate-300 group"
            >
              <div className="w-7 h-7 rounded-full bg-slate-900 text-white flex items-center justify-center font-bold text-xs shadow-2xs group-hover:scale-105 transition-transform">
                {user?.username ? user.username.charAt(0).toUpperCase() : 'S'}
              </div>
              <div className="hidden lg:flex flex-col text-left">
                <span className="text-xs font-bold text-slate-900 leading-tight group-hover:text-rose-600 transition-colors">
                  {user?.username || 'Super Admin'}
                </span>
                <span className="text-[10px] font-medium text-slate-400 capitalize leading-tight">
                  {user?.role?.replace('_', ' ') || 'Super Admin'}
                </span>
              </div>
            </button>

            {/* Divider between Profile and Logout */}
            <div className="hidden sm:block h-3.5 w-px bg-slate-200 mx-0.5" />

            {/* Logout Button */}
            <button
              type="button"
              onClick={handleLogout}
              className="hidden sm:inline-flex text-xs font-medium text-slate-500 hover:text-rose-600 transition-colors cursor-pointer px-2 py-1 rounded-md hover:bg-slate-50"
            >
              Logout
            </button>

            {/* Mobile Hamburger Button */}
            <button
              type="button"
              onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
              className="md:hidden p-1.5 text-slate-600 hover:text-slate-900 rounded-md hover:bg-slate-100 border border-slate-200 cursor-pointer"
              aria-label="Toggle navigation menu"
            >
              <span className="material-symbols-outlined text-[18px]">
                {mobileMenuOpen ? 'close' : 'menu'}
              </span>
            </button>
          </div>
        </div>

        {/* ── Mobile Responsive Navigation Drawer (Clean, No Dark Solid Elements) ── */}
        {mobileMenuOpen && (
          <div className="md:hidden border-t border-slate-200 bg-white px-3.5 py-3 flex flex-col gap-2 shadow-xl max-h-[calc(100vh-3.75rem)] overflow-y-auto animate-in fade-in slide-in-from-top-2 duration-150">
            {/* Mobile User Profile Card */}
            <button
              type="button"
              onClick={() => {
                setMobileMenuOpen(false)
                setShowProfileModal(true)
              }}
              title="Click to view your profile"
              className="flex items-center gap-2.5 p-2.5 mb-1 rounded-xl bg-slate-50 hover:bg-slate-100 border border-slate-100 transition-colors cursor-pointer text-left w-full"
            >
              <div className="w-8 h-8 rounded-full bg-slate-900 text-white flex items-center justify-center font-bold text-xs shrink-0 shadow-2xs">
                {user?.username ? user.username.charAt(0).toUpperCase() : 'S'}
              </div>
              <div className="flex flex-col text-left overflow-hidden">
                <span className="text-xs font-bold text-slate-900 truncate">
                  {user?.username || 'Super Admin'}
                </span>
                <span className="text-[10px] font-medium text-slate-500 capitalize truncate">
                  {user?.role?.replace('_', ' ') || 'Super Admin'}
                  {user?.branch_name ? ` • ${user.branch_name}` : ''}
                </span>
              </div>
            </button>

            {/* All Modules and Sub-Tabs (Clean Light Theme) */}
            {allModules
              .filter((m) => m.visible !== false)
              .map((mod) => (
                <div key={mod.id} className="flex flex-col gap-0.5">
                  <div className="pt-2 pb-1 px-2 text-[10px] font-bold text-slate-400 uppercase tracking-wider flex items-center justify-between">
                    <span>{mod.name}</span>
                    {activeModuleId === mod.id && (
                      <span className="text-[9px] bg-rose-50 text-rose-700 px-1.5 py-0.2 rounded-md font-semibold border border-rose-200">
                        Active
                      </span>
                    )}
                  </div>

                  {mod.subTabs
                    .filter((sub) => sub.visible !== false)
                    .map((sub) => {
                      if (sub.leafTabs && sub.leafTabs.length > 0) {
                        return (
                          <div key={sub.label} className="pl-1">
                            <div className="text-[11px] font-semibold text-slate-600 px-2 py-1">
                              {sub.label}
                            </div>
                            <div className="flex flex-col gap-0.5 pl-2 border-l border-slate-200 ml-2">
                              {sub.leafTabs
                                .filter((leaf) => leaf.visible !== false)
                                .map((leaf) => {
                                const isLeafActive = location.pathname === leaf.to
                                return (
                                  <NavLink
                                    key={leaf.to}
                                    to={resolveTargetUrl(leaf.to)}
                                    onClick={() => setMobileMenuOpen(false)}
                                    className={`flex items-center gap-2 px-2.5 py-1.5 rounded-lg text-xs transition-colors ${
                                      isLeafActive
                                        ? 'bg-rose-50 text-rose-800 font-semibold'
                                        : 'text-slate-700 hover:bg-slate-50'
                                    }`}
                                  >
                                    <span
                                      className={`w-1 h-3 rounded-full shrink-0 ${
                                        isLeafActive ? 'bg-rose-500' : 'bg-rose-400'
                                      }`}
                                    />
                                    <span>{leaf.label}</span>
                                  </NavLink>
                                )
                              })}
                            </div>
                          </div>
                        )
                      }

                      const isDirectActive =
                        sub.to &&
                        (location.pathname === sub.to ||
                          (sub.to !== '/' && location.pathname.startsWith(sub.to)))

                      return (
                        <NavLink
                          key={sub.label}
                          to={resolveTargetUrl(sub.to || '#')}
                          onClick={() => setMobileMenuOpen(false)}
                          className={`px-3 py-1.5 text-xs font-medium rounded-lg flex items-center transition-colors ${
                            isDirectActive
                              ? 'bg-rose-50 text-rose-800 font-semibold'
                              : 'text-slate-700 hover:bg-slate-50'
                          }`}
                        >
                          <span>{sub.label}</span>
                        </NavLink>
                      )
                    })}
                </div>
              ))}

            {/* Mobile Sign out */}
            <div className="pt-2 mt-1 border-t border-slate-100">
              <button
                type="button"
                onClick={() => {
                  setMobileMenuOpen(false)
                  handleLogout()
                }}
                className="w-full px-3 py-2 text-xs font-semibold text-rose-600 hover:bg-rose-50 rounded-lg flex items-center gap-2 cursor-pointer transition-colors"
              >
                <span className="material-symbols-outlined text-[16px]">logout</span>
                <span>Sign Out</span>
              </button>
            </div>
          </div>
        )}
      </header>

      {/* ── Main Page Content (Keep-Alive per visited pathname in this session) ── */}
      <main
        className={`flex-1 pt-14 sm:pt-15 ${
          isAttendancePage ? 'min-h-0 flex flex-col overflow-hidden' : ''
        }`}
      >
        {Object.entries(visitedOutlets).map(([pathKey, node]) => {
          const isActive = pathKey === location.pathname
          return (
            <div
              key={pathKey}
              className={
                isActive
                  ? isAttendancePage
                    ? 'flex-1 min-h-0 flex flex-col'
                    : 'w-full'
                  : 'hidden'
              }
            >
              {node}
            </div>
          )
        })}
      </main>

      {/* ── Clean Footer ── */}
      {!isAttendancePage && (
        <footer className="bg-white border-t border-slate-200/80 py-3 mt-auto">
          <div className="w-full px-6 flex flex-col sm:flex-row items-center justify-between text-slate-500 text-xs gap-2">
            <div>
              © 2026 AutoRiders Fleet Management Operations. Head Office Central Control.
            </div>
          </div>
        </footer>
      )}

      {/* Admin Profile Modal when profile card is clicked */}
      {showProfileModal && user?.id && (
        <AdminProfileModal
          adminId={user.id}
          adminName={user.username}
          onClose={() => setShowProfileModal(false)}
        />
      )}
    </div>
  )
}
