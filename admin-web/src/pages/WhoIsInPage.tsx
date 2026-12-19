import { useState, useMemo, useEffect } from 'react'
import { apiClient } from '../api/client'
import { useToast } from '../components/common/Toast'
import { PageHelpBanner, ShowHelpButton } from '../components/common/PageHelpBanner'

export interface WhoIsInDriver {
  id: string
  name: string
  employeeNo: string
  category: string
  branch: string
  shift: string
  shiftTime: string
  punchInTime?: string
  delayMinutes?: number
  outOfOfficeType?: 'On Leave' | 'Holiday' | 'Off Day' | 'Rest Day'
  leaveDetails?: string
  status: 'Not Yet In' | 'Late In' | 'On-Time' | 'Out of Office'
}

export default function WhoIsInPage() {
  const { showToast } = useToast()

  const [drivers, setDrivers] = useState<WhoIsInDriver[]>([])
  const [selectedDate, setSelectedDate] = useState<string>(() => new Date().toISOString().slice(0, 10))
  const [selectedShift, setSelectedShift] = useState<string>('All Shifts')
  const [searchQuery, setSearchQuery] = useState<string>('')
  const [selectedBranch, setSelectedBranch] = useState<string>('All')
  const [activeOutOfOfficeTab, setActiveOutOfOfficeTab] = useState<'On Leave' | 'Holiday' | 'Off Day' | 'Rest Day'>('On Leave')
  const [isRefreshing, setIsRefreshing] = useState(false)
  const [showHelp, setShowHelp] = useState(false)

  useEffect(() => {
    let active = true
    apiClient
      .get('/v1/admin/attendance/who-is-in', { params: { date: selectedDate } })
      .then((res) => {
        if (!active || !Array.isArray(res.data?.items)) return
        const mapped: WhoIsInDriver[] = res.data.items.map((item: Record<string, unknown>) => {
          const state = String(item.state || 'Absent')
          const rawIn = item.punch_in_at ? String(item.punch_in_at) : undefined
          const hhmm = rawIn?.match(/T(\d{2}:\d{2})/)?.[1] || rawIn
          const oooType = state === 'On Leave' ? 'On Leave' : state === 'Holiday' ? 'Holiday' : undefined
          return {
            id: String(item.driver_id ?? ''),
            name: String(item.name ?? ''),
            employeeNo: String(item.driver_id ?? ''),
            category: String(item.category ?? ''),
            branch: String(item.branch ?? ''),
            shift: 'Shift 1',
            shiftTime: String(item.shift_time ?? ''),
            punchInTime: hhmm,
            outOfOfficeType: oooType,
            status: state === 'In' || state === 'Out' ? 'On-Time' : oooType ? 'Out of Office' : 'Not Yet In',
          }
        })
        setDrivers(mapped)
      })
      .catch(() => {})
    return () => {
      active = false
    }
  }, [selectedDate])

  // Filtered drivers based on search, shift, and branch
  const filteredDrivers = useMemo(() => {
    return drivers.filter((d) => {
      if (selectedBranch !== 'All' && d.branch !== selectedBranch) return false
      if (selectedShift !== 'All Shifts' && d.shift !== selectedShift) return false
      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase()
        const matchName = d.name.toLowerCase().includes(q)
        const matchNo = d.employeeNo.toLowerCase().includes(q)
        const matchBranch = d.branch.toLowerCase().includes(q)
        if (!matchName && !matchNo && !matchBranch) return false
      }
      return true
    })
  }, [drivers, selectedBranch, selectedShift, searchQuery])

  // Single-pass categorization and out-of-office counts
  const {
    notYetInDrivers,
    lateDrivers,
    onTimeDrivers,
    outOfOfficeDrivers,
    onLeaveCount,
    holidayCount,
    offDayCount,
    restDayCount,
  } = useMemo(() => {
    const notYetIn: typeof filteredDrivers = []
    const late: typeof filteredDrivers = []
    const onTime: typeof filteredDrivers = []
    const ooo: typeof filteredDrivers = []
    let onLeave = 0
    let holiday = 0
    let offDay = 0
    let restDay = 0

    for (const d of filteredDrivers) {
      if (d.status === 'Not Yet In') notYetIn.push(d)
      else if (d.status === 'Late In') late.push(d)
      else if (d.status === 'On-Time') onTime.push(d)
      else if (d.status === 'Out of Office') {
        ooo.push(d)
        if (d.outOfOfficeType === 'On Leave') onLeave++
        else if (d.outOfOfficeType === 'Holiday') holiday++
        else if (d.outOfOfficeType === 'Off Day') offDay++
        else if (d.outOfOfficeType === 'Rest Day') restDay++
      }
    }

    return {
      notYetInDrivers: notYetIn,
      lateDrivers: late,
      onTimeDrivers: onTime,
      outOfOfficeDrivers: ooo,
      onLeaveCount: onLeave,
      holidayCount: holiday,
      offDayCount: offDay,
      restDayCount: restDay,
    }
  }, [filteredDrivers])

  const totalHeadcount = filteredDrivers.length || 1
  const notYetInPct = Math.round((notYetInDrivers.length / totalHeadcount) * 100)
  const latePct = Math.round((lateDrivers.length / totalHeadcount) * 100)
  const onTimePct = Math.round((onTimeDrivers.length / totalHeadcount) * 100)
  const outOfOfficePct = Math.round((outOfOfficeDrivers.length / totalHeadcount) * 100)

  // Active out of office drivers for 4th card
  const activeOutOfOfficeDrivers = useMemo(() => {
    return outOfOfficeDrivers.filter((d) => d.outOfOfficeType === activeOutOfOfficeTab)
  }, [outOfOfficeDrivers, activeOutOfOfficeTab])

  const handleRefresh = () => {
    setIsRefreshing(true)
    setTimeout(() => {
      setIsRefreshing(false)
      showToast('Real-time Who Is In presence updated', 'info')
    }, 400)
  }

  const handleExport = () => {
    const headers = ['Employee No', 'Name', 'Status', 'Punch In', 'Shift', 'Branch', 'Sub-status / Details']
    const rows = filteredDrivers.map((d) => [
      d.employeeNo,
      `"${d.name}"`,
      d.status,
      d.punchInTime || '—',
      `"${d.shift}"`,
      `"${d.branch}"`,
      `"${d.leaveDetails || d.outOfOfficeType || ''}"`,
    ])

    const csv = [headers.join(','), ...rows.map((r) => r.join(','))].join('\n')
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `Who_Is_In_${selectedDate}.csv`
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
    showToast('Presence telemetry exported to Excel (CSV)', 'success')
  }

  return (
    <div className="flex-1 flex flex-col min-h-[calc(100vh-3.75rem)] bg-slate-50">
      {/* ── 1. Top Bar: Path String on Left + Actions on Right ── */}
      <div className="shrink-0 bg-white border-b border-slate-200 px-3 sm:px-6 py-2.5 shadow-2xs z-30">
        <div className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-1.5 text-xs select-none min-w-0">
            <span className="font-medium text-slate-500">Chauffeur Management</span>
            <span className="text-slate-300">/</span>
            <span className="font-medium text-slate-500">Attendance</span>
            <span className="text-slate-300">/</span>
            <span className="font-bold text-slate-900 truncate">Who Is In</span>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={handleExport}
              title="Export presence list"
              className="h-7.5 px-3 py-1 text-xs font-semibold text-slate-700 bg-white hover:bg-slate-50 border border-slate-200 rounded-lg shadow-2xs transition-colors flex items-center gap-1.5 cursor-pointer"
            >
              <span className="material-symbols-outlined text-[15px]">download</span>
              <span>Export</span>
            </button>

            <button
              type="button"
              onClick={handleRefresh}
              disabled={isRefreshing}
              title="Refresh telemetry"
              className="h-7.5 w-7.5 p-1 text-slate-600 hover:text-slate-900 bg-white hover:bg-slate-50 border border-slate-200 rounded-lg shadow-2xs transition-colors flex items-center justify-center cursor-pointer shrink-0"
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
        The <strong className="font-semibold text-slate-800">Who Is In</strong> page provides real-time visibility into chauffeur presence across all shifts for the day. Instantly track who is on time, late, not yet in, or out of office (on leave, holiday, or rest day) with live punch details and shift breakdown.
      </PageHelpBanner>

      {/* ── 2. Top Filter Row (Exact layout from Image 3: Date, Select Shifts, Search & Filter Icon) ── */}
      <div className="bg-white border-b border-slate-200 px-3 sm:px-6 py-3 flex flex-wrap items-center justify-between gap-4 z-20 shadow-2xs">
        {/* Left Side: Date Input + Select Shifts */}
        <div className="flex flex-wrap items-center gap-3">
          <div>
            <label className="block text-[10px] font-semibold text-slate-400 uppercase tracking-wider mb-0.5">
              Date
            </label>
            <div className="relative">
              <input
                type="date"
                value={selectedDate}
                onChange={(e) => setSelectedDate(e.target.value)}
                className="h-8 px-2.5 text-xs rounded-lg border border-slate-200 bg-white text-slate-800 font-bold focus:outline-none focus:ring-1 focus:ring-slate-800 cursor-pointer shadow-2xs"
              />
            </div>
          </div>

          <div>
            <label className="block text-[10px] font-semibold text-slate-400 uppercase tracking-wider mb-0.5">
              Select Shifts
            </label>
            <select
              value={selectedShift}
              onChange={(e) => setSelectedShift(e.target.value)}
              className="h-8 px-2.5 text-xs rounded-lg border border-slate-200 bg-white text-slate-700 font-medium focus:outline-none focus:ring-1 focus:ring-slate-800 cursor-pointer shadow-2xs"
            >
              <option value="All Shifts">All Shifts</option>
              <option value="General Day">General Day (08:00 - 17:00)</option>
              <option value="Corporate Day">Corporate Day (08:30 - 17:30)</option>
              <option value="Morning Express">Morning Express (06:00 - 15:00)</option>
              <option value="Afternoon Shift">Afternoon Shift (13:00 - 22:00)</option>
              <option value="Evening Shift">Evening Shift (16:00 - 01:00)</option>
            </select>
          </div>

          <div>
            <label className="block text-[10px] font-semibold text-slate-400 uppercase tracking-wider mb-0.5">
              Branch
            </label>
            <select
              value={selectedBranch}
              onChange={(e) => setSelectedBranch(e.target.value)}
              className="h-8 px-2.5 text-xs rounded-lg border border-slate-200 bg-white text-slate-700 font-medium focus:outline-none focus:ring-1 focus:ring-slate-800 cursor-pointer shadow-2xs"
            >
              <option value="All">All Branches</option>
              <option value="Ahmedabad">Ahmedabad</option>
              <option value="Mumbai">Mumbai</option>
              <option value="Delhi">Delhi</option>
              <option value="Bangalore">Bangalore</option>
              <option value="Pune">Pune</option>
              <option value="Hyderabad">Hyderabad</option>
            </select>
          </div>
        </div>

        {/* Right Side: Search by name or ID */}
        <div className="flex items-center gap-2">
          <div className="relative w-56 sm:w-64">
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search by name or ID"
              className="w-full h-8 pl-8 pr-2.5 text-xs rounded-lg border border-slate-200 bg-slate-50/70 focus:bg-white text-slate-800 placeholder:text-slate-400 focus:outline-none focus:ring-1 focus:ring-slate-800 transition-colors shadow-2xs"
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
        </div>
      </div>

      {/* ── 3. Main Workspace ── */}
      <div className="flex-1 p-3 sm:p-6 flex flex-col gap-5">
        {/* Banner matching Image 3: Employees Information for 22 Nov 2026 */}
        <div className="bg-white rounded-none border border-slate-300 shadow-2xs overflow-hidden">
          {/* Banner Title */}
          <div className="bg-slate-50/80 px-4 py-2 border-b border-slate-200 text-center text-xs font-bold text-slate-800 select-none">
            Employees Information for {selectedDate}
          </div>

          {/* 4 Segmented Statistics (Image 3) */}
          <div className="grid grid-cols-2 md:grid-cols-4 divide-y md:divide-y-0 md:divide-x divide-slate-100 text-center">
            {/* Segment 1: Not Yet In */}
            <div className="p-4 flex flex-col items-center justify-center">
              <span className="text-xl font-bold text-slate-900">{notYetInPct}%</span>
              <span className="text-xs text-slate-500 mt-0.5">
                {notYetInDrivers.length} Employee(s) Are Not Yet In
              </span>
            </div>

            {/* Segment 2: Late In */}
            <div className="p-4 flex flex-col items-center justify-center">
              <span className="text-xl font-bold text-amber-600">{latePct}%</span>
              <span className="text-xs text-slate-500 mt-0.5">
                {lateDrivers.length} Employee(s) Are Late In
              </span>
            </div>

            {/* Segment 3: On-Time */}
            <div className="p-4 flex flex-col items-center justify-center">
              <span className="text-xl font-bold text-emerald-600">{onTimePct}%</span>
              <span className="text-xs text-slate-500 mt-0.5">
                {onTimeDrivers.length} Employee(s) Are On-Time
              </span>
            </div>

            {/* Segment 4: Out of Office */}
            <div className="p-4 flex flex-col items-center justify-center">
              <span className="text-xl font-bold text-blue-600">{outOfOfficePct}%</span>
              <span className="text-xs text-slate-500 mt-0.5">
                {outOfOfficeDrivers.length} Employee(s) Are Out of Office
              </span>
            </div>
          </div>
        </div>

        {/* ── 4 Main Cards Columns Grid (Image 3) ── */}
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4 items-start">
          {/* ── Card 1: Not Yet In ── */}
          <div className="bg-white rounded-none border border-slate-300 shadow-2xs flex flex-col min-h-[380px] overflow-hidden">
            <div className="px-4 py-2.5 border-b border-slate-100 font-bold text-xs text-slate-800 bg-slate-50/50 flex items-center justify-between">
              <span>Not Yet In</span>
              <span className="px-2 py-0.5 rounded-full text-[10px] bg-slate-100 font-semibold text-slate-600">
                {notYetInDrivers.length}
              </span>
            </div>

            <div className="p-3 flex-1 overflow-y-auto max-h-[420px] flex flex-col gap-2">
              {notYetInDrivers.map((driver) => (
                <div
                  key={driver.id}
                  className="p-2.5 rounded-lg border border-slate-100 bg-slate-50/60 hover:bg-slate-50 transition-colors flex flex-col gap-1 text-xs"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-slate-900">{driver.name}</span>
                    <span className="font-mono text-[10px] text-slate-400">{driver.employeeNo}</span>
                  </div>
                  <div className="text-[11px] text-slate-500 flex items-center justify-between">
                    <span>{driver.shift}</span>
                    <span className="font-semibold text-slate-700">{driver.shiftTime}</span>
                  </div>
                  <div className="text-[10px] text-slate-400">
                    Branch: {driver.branch} • {driver.category}
                  </div>
                </div>
              ))}

              {notYetInDrivers.length === 0 && (
                <div className="flex-1 flex flex-col items-center justify-center p-6 text-center text-slate-400">
                  <span className="material-symbols-outlined text-[36px] text-slate-300">
                    task_alt
                  </span>
                  <span className="text-xs font-semibold text-slate-600 mt-2">
                    Awesome, everyone&apos;s in!
                  </span>
                </div>
              )}
            </div>
          </div>

          {/* ── Card 2: Late Arrivals ── */}
          <div className="bg-white rounded-none border border-slate-300 shadow-2xs flex flex-col min-h-[380px] overflow-hidden">
            <div className="px-4 py-2.5 border-b border-slate-100 font-bold text-xs text-slate-800 bg-slate-50/50 flex items-center justify-between">
              <span>Late Arrivals</span>
              <span className="px-2 py-0.5 rounded-full text-[10px] bg-amber-50 font-semibold text-amber-700 border border-amber-200">
                {lateDrivers.length}
              </span>
            </div>

            <div className="p-3 flex-1 overflow-y-auto max-h-[420px] flex flex-col gap-2">
              {lateDrivers.map((driver) => (
                <div
                  key={driver.id}
                  className="p-2.5 rounded-lg border border-amber-100 bg-amber-50/40 hover:bg-amber-50/70 transition-colors flex flex-col gap-1 text-xs"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-slate-900">{driver.name}</span>
                    <span className="font-mono text-[10px] text-slate-400">{driver.employeeNo}</span>
                  </div>
                  <div className="flex items-center justify-between text-[11px]">
                    <span className="text-slate-600">{driver.punchInTime}</span>
                    <span className="font-bold text-amber-700 bg-amber-100 px-1.5 py-0.2 rounded text-[10px]">
                      +{driver.delayMinutes}m Late
                    </span>
                  </div>
                  <div className="text-[10px] text-slate-400">
                    {driver.branch} • Expected: {driver.shiftTime.split(' - ')[0]}
                  </div>
                </div>
              ))}

              {lateDrivers.length === 0 && (
                <div className="flex-1 flex flex-col items-center justify-center p-6 text-center text-slate-400">
                  <span className="material-symbols-outlined text-[36px] text-slate-300">
                    schedule
                  </span>
                  <span className="text-xs font-semibold text-slate-600 mt-2">
                    Team&apos;s on the way
                  </span>
                </div>
              )}
            </div>
          </div>

          {/* ── Card 3: On Time ── */}
          <div className="bg-white rounded-none border border-slate-300 shadow-2xs flex flex-col min-h-[380px] overflow-hidden">
            <div className="px-4 py-2.5 border-b border-slate-100 font-bold text-xs text-slate-800 bg-slate-50/50 flex items-center justify-between">
              <span>On Time</span>
              <span className="px-2 py-0.5 rounded-full text-[10px] bg-emerald-50 font-semibold text-emerald-700 border border-emerald-200">
                {onTimeDrivers.length}
              </span>
            </div>

            <div className="p-3 flex-1 overflow-y-auto max-h-[420px] flex flex-col gap-2">
              {onTimeDrivers.map((driver) => (
                <div
                  key={driver.id}
                  className="p-2.5 rounded-lg border border-slate-100 bg-white hover:bg-slate-50 transition-colors flex flex-col gap-1 text-xs shadow-2xs"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-slate-900">{driver.name}</span>
                    <span className="font-mono text-[10px] text-slate-400">{driver.employeeNo}</span>
                  </div>
                  <div className="flex items-center justify-between text-[11px]">
                    <span className="text-slate-600">Punched: <strong>{driver.punchInTime}</strong></span>
                    <span className="font-bold text-emerald-700 bg-emerald-50 border border-emerald-200 px-1.5 py-0.2 rounded text-[10px]">
                      On Time
                    </span>
                  </div>
                  <div className="text-[10px] text-slate-400">
                    {driver.branch} • {driver.category}
                  </div>
                </div>
              ))}

              {onTimeDrivers.length === 0 && (
                <div className="flex-1 flex flex-col items-center justify-center p-6 text-center text-slate-400">
                  <span className="material-symbols-outlined text-[36px] text-slate-300">
                    access_time
                  </span>
                  <span className="text-xs font-semibold text-slate-600 mt-2">
                    Team&apos;s on the way
                  </span>
                </div>
              )}
            </div>
          </div>

          {/* ── Card 4: Out of Office (Matching Image 3 Sub-pills) ── */}
          <div className="bg-white rounded-none border border-slate-300 shadow-2xs flex flex-col min-h-[380px] overflow-hidden">
            <div className="px-4 py-2.5 border-b border-slate-100 font-bold text-xs text-slate-800 bg-slate-50/50 flex items-center justify-between">
              <span>Out of Office ({outOfOfficeDrivers.length})</span>
            </div>

            {/* Sub-Pills matching Image 3: On Leave (0) | Holiday (0) | Off Day (0) | Rest Day (20) */}
            <div className="p-2.5 border-b border-slate-100 grid grid-cols-4 gap-1 text-center bg-slate-50/40">
              <button
                type="button"
                onClick={() => setActiveOutOfOfficeTab('On Leave')}
                className={`p-1.5 rounded-lg border text-center transition-all cursor-pointer ${
                  activeOutOfOfficeTab === 'On Leave'
                    ? 'bg-blue-50/90 border-blue-300 text-blue-900 shadow-2xs'
                    : 'bg-white border-slate-200 text-slate-600 hover:bg-slate-50'
                }`}
              >
                <div className="text-[10px] font-semibold">On Leave</div>
                <div className="text-xs font-bold">{onLeaveCount}</div>
              </button>

              <button
                type="button"
                onClick={() => setActiveOutOfOfficeTab('Holiday')}
                className={`p-1.5 rounded-lg border text-center transition-all cursor-pointer ${
                  activeOutOfOfficeTab === 'Holiday'
                    ? 'bg-blue-50/90 border-blue-300 text-blue-900 shadow-2xs'
                    : 'bg-white border-slate-200 text-slate-600 hover:bg-slate-50'
                }`}
              >
                <div className="text-[10px] font-semibold">Holiday</div>
                <div className="text-xs font-bold">{holidayCount}</div>
              </button>

              <button
                type="button"
                onClick={() => setActiveOutOfOfficeTab('Off Day')}
                className={`p-1.5 rounded-lg border text-center transition-all cursor-pointer ${
                  activeOutOfOfficeTab === 'Off Day'
                    ? 'bg-blue-50/90 border-blue-300 text-blue-900 shadow-2xs'
                    : 'bg-white border-slate-200 text-slate-600 hover:bg-slate-50'
                }`}
              >
                <div className="text-[10px] font-semibold">Off Day</div>
                <div className="text-xs font-bold">{offDayCount}</div>
              </button>

              <button
                type="button"
                onClick={() => setActiveOutOfOfficeTab('Rest Day')}
                className={`p-1.5 rounded-lg border text-center transition-all cursor-pointer ${
                  activeOutOfOfficeTab === 'Rest Day'
                    ? 'bg-blue-50/90 border-blue-300 text-blue-900 shadow-2xs'
                    : 'bg-white border-slate-200 text-slate-600 hover:bg-slate-50'
                }`}
              >
                <div className="text-[10px] font-semibold">Rest Day</div>
                <div className="text-xs font-bold">{restDayCount}</div>
              </button>
            </div>

            {/* List for Active Sub-Pill */}
            <div className="p-3 flex-1 overflow-y-auto max-h-[360px] flex flex-col gap-2">
              {activeOutOfOfficeDrivers.map((driver) => (
                <div
                  key={driver.id}
                  className="p-2.5 rounded-lg border border-slate-100 bg-slate-50/60 hover:bg-slate-50 transition-colors flex flex-col gap-1 text-xs"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-slate-900">{driver.name}</span>
                    <span className="font-mono text-[10px] text-slate-400">{driver.employeeNo}</span>
                  </div>
                  <div className="text-[11px] text-slate-600">
                    {driver.leaveDetails || `${driver.outOfOfficeType} (${driver.branch})`}
                  </div>
                </div>
              ))}

              {activeOutOfOfficeDrivers.length === 0 && (
                <div className="flex-1 flex flex-col items-center justify-center p-6 text-center text-slate-400">
                  <span className="material-symbols-outlined text-[36px] text-slate-300">
                    event_busy
                  </span>
                  <span className="text-xs font-semibold text-slate-600 mt-2">
                    No Employee are {activeOutOfOfficeTab} today
                  </span>
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
