import { useEffect, useState } from 'react'
import { apiClient } from '../api/client'
import { PAYROLL_BRANCHES } from '../data/payrollData'
import {
  DASHBOARD_AGE_DATA as ageData,
  DASHBOARD_ATTRITION_DATA as attritionData,
  DASHBOARD_SERVICE_DATA as serviceData,
  DASHBOARD_DEPT_COUNT_DATA as deptCountData,
  DASHBOARD_DEPT_CTC_DATA as deptCtcData,
  DASHBOARD_STATUS_CTC_DATA as statusCtcData,
  DASHBOARD_LAST_6_MONTHS_CTC as last6MonthsData,
  DASHBOARD_TOP_LEAVE_TAKERS as topLeaveTakers,
} from '../data/analyticsDashboardData'
import { ShowHelpButton, PageHelpBanner } from '../components/common/PageHelpBanner'

export default function AnalyticsDashboardPage() {
  const [selectedBranch, setSelectedBranch] = useState('All Branches')
  const [selectedMonth, setSelectedMonth] = useState('May')
  const [selectedYear, setSelectedYear] = useState('2026')
  const [showEmptyView, setShowEmptyView] = useState(false)
  const [showLeaveBanner, setShowLeaveBanner] = useState(true)
  const [showHelp, setShowHelp] = useState(false)

  useEffect(() => {
    apiClient.get('/v1/admin/dashboard/analytics').catch(() => {})
  }, [selectedBranch, selectedMonth, selectedYear])

  return (
    <div className="flex-1 bg-slate-50/70 p-3 sm:p-5 pb-16 font-sans">
      {/* ── Page Header & Controls ── */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-4">
        <div className="flex items-center gap-2">
          <span className="material-symbols-outlined text-[20px] text-slate-500">dashboard</span>
          <span className="text-slate-400 text-sm">Dashboard</span>
          <span className="text-slate-300">/</span>
          <h1 className="text-base sm:text-lg font-bold text-slate-900 tracking-tight">
            Analytics & Overview
          </h1>
        </div>

        {/* Filters Bar: Branch, Month, Year, and Toggle */}
        <div className="flex flex-wrap items-center gap-2">
          {/* Branch Filter */}
          <div className="flex items-center gap-1.5 bg-white border border-slate-200 rounded-lg px-2.5 py-1 text-xs shadow-2xs">
            <span className="text-slate-400 font-medium">Branch:</span>
            <select
              value={selectedBranch}
              onChange={(e) => setSelectedBranch(e.target.value)}
              className="bg-transparent font-semibold text-slate-800 outline-none cursor-pointer"
            >
              {PAYROLL_BRANCHES.map((b) => (
                <option key={b} value={b}>
                  {b}
                </option>
              ))}
            </select>
          </div>

          {/* Month & Year Selectors */}
          <div className="flex items-center gap-1 bg-white border border-slate-200 rounded-lg px-2 py-1 text-xs shadow-2xs">
            <select
              value={selectedMonth}
              onChange={(e) => setSelectedMonth(e.target.value)}
              className="bg-transparent font-medium text-slate-800 outline-none cursor-pointer"
            >
              {[
                'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
                'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec',
              ].map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            </select>
            <span className="text-slate-300">|</span>
            <select
              value={selectedYear}
              onChange={(e) => setSelectedYear(e.target.value)}
              className="bg-transparent font-medium text-slate-800 outline-none cursor-pointer"
            >
              {['2024', '2025', '2026', '2027', '2028'].map((y) => (
                <option key={y} value={y}>
                  {y}
                </option>
              ))}
            </select>
          </div>

          {/* Screenshot Match Toggle (Toggle between Live Dummy & "No data" screenshot placeholder) */}
          <button
            type="button"
            onClick={() => setShowEmptyView(!showEmptyView)}
            className="text-[11px] font-medium text-slate-600 bg-white hover:bg-slate-50 border border-slate-200 rounded-lg px-2.5 py-1 transition-colors cursor-pointer"
            title="Toggle empty state view matching screenshot"
          >
            {showEmptyView ? 'Show Full Charts' : 'Simulate Empty State'}
          </button>

          <ShowHelpButton isOpen={showHelp} onToggle={() => setShowHelp(!showHelp)} />
        </div>
      </div>

      <PageHelpBanner isOpen={showHelp} onClose={() => setShowHelp(false)}>
        Monitor organization demographics, driver tenure distribution, additions and attrition trends, CTC allocations by department, and leave patterns in real time.
      </PageHelpBanner>

      {/* ── KPI Summary Cards ── */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 mb-4">
        <div className="bg-white border border-slate-200 rounded-xl p-3 shadow-2xs">
          <div className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider">
            Total Employees
          </div>
          <div className="text-xl sm:text-2xl font-bold text-slate-900 mt-1">49</div>
          <div className="text-[11px] text-emerald-600 font-medium mt-0.5 flex items-center gap-1">
            <span>↑ 2 joined this year</span>
          </div>
        </div>

        <div className="bg-white border border-slate-200 rounded-xl p-3 shadow-2xs">
          <div className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider">
            Active Annual CTC
          </div>
          <div className="text-xl sm:text-2xl font-bold text-slate-900 mt-1">₹2.32 Cr</div>
          <div className="text-[11px] text-slate-500 font-medium mt-0.5">
            Across 5 departments
          </div>
        </div>

        <div className="bg-white border border-slate-200 rounded-xl p-3 shadow-2xs">
          <div className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider">
            Avg Tenure
          </div>
          <div className="text-xl sm:text-2xl font-bold text-slate-900 mt-1">2.8 Yrs</div>
          <div className="text-[11px] text-sky-600 font-medium mt-0.5">
            Fleet retention rate 94%
          </div>
        </div>

        <div className="bg-white border border-slate-200 rounded-xl p-3 shadow-2xs">
          <div className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider">
            Average Driver Age
          </div>
          <div className="text-xl sm:text-2xl font-bold text-slate-900 mt-1">38.4 Yrs</div>
          <div className="text-[11px] text-slate-500 font-medium mt-0.5">
            Core bracket: 40-45 yrs
          </div>
        </div>
      </div>

      {/* ── Main Charts Grid (8 Requested Charts) ── */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {/* ============================================================== */}
        {/* CHART 1: Age Distribution (Matches Screenshot 1)                */}
        {/* ============================================================== */}
        <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-2xs flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <h2 className="text-sm font-bold text-sky-800">Age Distribution</h2>
          </div>

          <div className="relative w-full h-56 pt-2 pb-6">
            {/* SVG Line Chart */}
            <svg className="w-full h-full overflow-visible" viewBox="0 0 500 200">
              {/* Horizontal Grid lines */}
              {[
                { y: 30, val: 10 },
                { y: 100, val: 5 },
                { y: 170, val: 0 },
              ].map((grid, idx) => (
                <g key={idx}>
                  <line
                    x1="45"
                    y1={grid.y}
                    x2="480"
                    y2={grid.y}
                    stroke="#e2e8f0"
                    strokeWidth="1"
                  />
                  <text
                    x="35"
                    y={grid.y + 4}
                    textAnchor="end"
                    fill="#94a3b8"
                    fontSize="10"
                    fontFamily="sans-serif"
                  >
                    {grid.val}
                  </text>
                </g>
              ))}

              {/* Y-Axis Label: Employees */}
              <text
                x="-100"
                y="15"
                transform="rotate(-90)"
                textAnchor="middle"
                fill="#64748b"
                fontSize="11"
                fontWeight="500"
              >
                Employees
              </text>

              {/* Line path calculation:
                  x positions: <20: 70, 25-30: 170, 30-35: 270, 35-40: 370, 40-45: 470
                  y calculation: 170 - (count / 10) * 140
                  <20: 0 -> y: 170
                  25-30: 1 -> y: 156
                  30-35: 2 -> y: 142
                  35-40: 1 -> y: 156
                  40-45: 7 -> y: 72
              */}
              <polyline
                fill="none"
                stroke="#0284c7"
                strokeWidth="2.5"
                points="70,170 170,156 270,142 370,156 470,72"
              />

              {/* Data points & Value labels directly above */}
              {ageData.map((pt, i) => (
                <g key={i}>
                  <circle
                    cx={pt.x}
                    cy={pt.y}
                    r="4.5"
                    fill="#0284c7"
                    stroke="#ffffff"
                    strokeWidth="1.5"
                  />
                  <text
                    x={pt.x}
                    y={pt.y - 8}
                    textAnchor="middle"
                    fill="#0f172a"
                    fontSize="11"
                    fontWeight="600"
                  >
                    {pt.count}
                  </text>
                  <text
                    x={pt.x}
                    y="190"
                    textAnchor="middle"
                    fill="#64748b"
                    fontSize="10"
                  >
                    {pt.label}
                  </text>
                </g>
              ))}

              {/* X-Axis Label: Age */}
              <text
                x="270"
                y="205"
                textAnchor="middle"
                fill="#475569"
                fontSize="11"
                fontWeight="600"
              >
                Age
              </text>
            </svg>
          </div>
        </div>

        {/* ============================================================== */}
        {/* CHART 2: Additions & Attrition (Matches Screenshot 1)          */}
        {/* ============================================================== */}
        <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-2xs flex flex-col justify-between">
          <div className="flex flex-col mb-1">
            <h2 className="text-sm font-bold text-sky-800">Additions & Attrition</h2>
            <span className="text-[11px] text-slate-500 font-medium">
              December-2025 to November-2026
            </span>
          </div>

          <div className="relative w-full h-56 pt-2 pb-8">
            <svg className="w-full h-full overflow-visible" viewBox="0 0 540 200">
              {/* Horizontal Grid lines for 0, 1, 2 */}
              {[
                { y: 30, val: 2 },
                { y: 95, val: 1 },
                { y: 160, val: 0 },
              ].map((grid, idx) => (
                <g key={idx}>
                  <line
                    x1="45"
                    y1={grid.y}
                    x2="520"
                    y2={grid.y}
                    stroke="#e2e8f0"
                    strokeWidth="1"
                  />
                  <text
                    x="35"
                    y={grid.y + 4}
                    textAnchor="end"
                    fill="#94a3b8"
                    fontSize="10"
                  >
                    {grid.val}
                  </text>
                </g>
              ))}

              {/* Y-Axis Label: Employees */}
              <text
                x="-95"
                y="15"
                transform="rotate(-90)"
                textAnchor="middle"
                fill="#64748b"
                fontSize="11"
                fontWeight="500"
              >
                Employees
              </text>

              {/* Baseline trend line */}
              <line x1="45" y1="160" x2="520" y2="160" stroke="#0284c7" strokeWidth="2" />

              {/* 12 Months data markers */}
              {attritionData.map((d, i) => {
                const x = 60 + i * 39
                const joinedY = 160 - d.joined * 65
                const resignedY = 160 - d.resigned * 65
                return (
                  <g key={i}>
                    {/* Joined point */}
                    {d.joined > 0 && (
                      <>
                        <circle cx={x - 4} cy={joinedY} r="4" fill="#0284c7" />
                        <text
                          x={x - 4}
                          y={joinedY - 6}
                          textAnchor="middle"
                          fill="#0284c7"
                          fontSize="10"
                          fontWeight="700"
                        >
                          {d.joined}
                        </text>
                      </>
                    )}
                    {/* Resigned point */}
                    {d.resigned > 0 && (
                      <>
                        <circle cx={x + 4} cy={resignedY} r="4" fill="#be123c" />
                        <text
                          x={x + 4}
                          y={resignedY - 6}
                          textAnchor="middle"
                          fill="#be123c"
                          fontSize="10"
                          fontWeight="700"
                        >
                          {d.resigned}
                        </text>
                      </>
                    )}

                    {/* Default line nodes */}
                    <circle cx={x} cy="160" r="3" fill="#0284c7" />
                    <text
                      x={x}
                      y="178"
                      textAnchor="middle"
                      fill="#64748b"
                      fontSize="9"
                    >
                      {d.month}
                    </text>
                  </g>
                )
              })}

              {/* Legend matching Screenshot 1 */}
              <g transform="translate(200, 196)">
                <rect x="0" y="-8" width="10" height="10" fill="#0284c7" />
                <text x="14" y="0" fill="#475569" fontSize="10" fontWeight="500">
                  Joined
                </text>
                <rect x="65" y="-8" width="10" height="10" fill="#be123c" />
                <text x="79" y="0" fill="#475569" fontSize="10" fontWeight="500">
                  Resigned
                </text>
              </g>
            </svg>
          </div>
        </div>

        {/* ============================================================== */}
        {/* CHART 3: Years In Service Distribution (Matches Screenshot 1)  */}
        {/* ============================================================== */}
        <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-2xs flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <h2 className="text-sm font-bold text-sky-800">Years In Service Distribution</h2>
          </div>

          <div className="relative w-full h-56 pt-2 pb-6">
            <svg className="w-full h-full overflow-visible" viewBox="0 0 500 200">
              {/* Horizontal Grid lines: 0, 5, 10, 15 */}
              {[
                { y: 30, val: 15 },
                { y: 77, val: 10 },
                { y: 124, val: 5 },
                { y: 170, val: 0 },
              ].map((grid, idx) => (
                <g key={idx}>
                  <line
                    x1="45"
                    y1={grid.y}
                    x2="480"
                    y2={grid.y}
                    stroke="#e2e8f0"
                    strokeWidth="1"
                  />
                  <text
                    x="35"
                    y={grid.y + 4}
                    textAnchor="end"
                    fill="#94a3b8"
                    fontSize="10"
                  >
                    {grid.val}
                  </text>
                </g>
              ))}

              {/* Y-Axis Label: Employees */}
              <text
                x="-100"
                y="15"
                transform="rotate(-90)"
                textAnchor="middle"
                fill="#64748b"
                fontSize="11"
                fontWeight="500"
              >
                Employees
              </text>

              {/* Line path:
                  x: <1: 65, 1-2: 145, 2-3: 230, 3-4: 310, 4-5: 390, 5-6: 470
                  y: 170 - (count / 15) * 140
                  <1: 0 -> 170
                  1-2: 4 -> 132.6
                  2-3: 8 -> 95.3
                  3-4: 1 -> 160.6
                  4-5: 1 -> 160.6
                  5-6: 2 -> 151.3
              */}
              <polyline
                fill="none"
                stroke="#0284c7"
                strokeWidth="2.5"
                points="65,170 145,133 230,95 310,161 390,161 470,151"
              />

              {serviceData.map((pt, i) => (
                <g key={i}>
                  <circle
                    cx={pt.x}
                    cy={pt.y}
                    r="4.5"
                    fill="#0284c7"
                    stroke="#ffffff"
                    strokeWidth="1.5"
                  />
                  <text
                    x={pt.x}
                    y={pt.y - 8}
                    textAnchor="middle"
                    fill="#0f172a"
                    fontSize="11"
                    fontWeight="600"
                  >
                    {pt.count}
                  </text>
                  <text
                    x={pt.x}
                    y="190"
                    textAnchor="middle"
                    fill="#64748b"
                    fontSize="10"
                  >
                    {pt.label}
                  </text>
                </g>
              ))}

              {/* X-Axis Label: Years */}
              <text
                x="270"
                y="205"
                textAnchor="middle"
                fill="#475569"
                fontSize="11"
                fontWeight="600"
              >
                Years
              </text>
            </svg>
          </div>
        </div>

        {/* ============================================================== */}
        {/* CHART 4: Employee Count By Department (Matches Screenshot 1)   */}
        {/* ============================================================== */}
        <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-2xs flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <h2 className="text-sm font-bold text-sky-800">Employee Count By Department</h2>
            <span className="text-[11px] text-slate-400">Total: 49 drivers</span>
          </div>

          {showEmptyView ? (
            <div className="h-56 bg-slate-100/70 border border-slate-200/60 rounded-lg flex items-center justify-center text-slate-800 font-semibold text-xs">
              No data available for {selectedMonth} {selectedYear}
            </div>
          ) : (
            <div className="h-56 flex flex-col justify-center gap-2.5 px-2">
              {deptCountData.map((d) => (
                <div key={d.dept} className="flex flex-col gap-1">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-semibold text-slate-700">{d.dept}</span>
                    <span className="font-bold text-slate-900">{d.count} drivers</span>
                  </div>
                  <div className="w-full bg-slate-100 rounded-full h-2.5 overflow-hidden">
                    <div
                      className="h-full rounded-full transition-all duration-500"
                      style={{
                        width: `${(d.count / 14) * 100}%`,
                        backgroundColor: d.color,
                      }}
                    />
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* ============================================================== */}
        {/* CHART 5: ANNUAL CTC By Department (Matches Screenshot 2)       */}
        {/* ============================================================== */}
        <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-2xs flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <h2 className="text-sm font-bold text-sky-800">ANNUAL CTC By Department</h2>
            <span className="text-[11px] text-slate-400">Unit: ₹ Lakhs</span>
          </div>

          {showEmptyView ? (
            <div className="h-56 bg-slate-100/70 border border-slate-200/60 rounded-lg flex items-center justify-center text-slate-800 font-semibold text-xs">
              No data available for {selectedMonth} {selectedYear}
            </div>
          ) : (
            <div className="relative w-full h-56 pt-2 pb-6">
              <svg className="w-full h-full overflow-visible" viewBox="0 0 500 200">
                {/* Horizontal Grid */}
                {[
                  { y: 30, val: '₹50L' },
                  { y: 77, val: '₹35L' },
                  { y: 124, val: '₹20L' },
                  { y: 170, val: '₹0' },
                ].map((g, i) => (
                  <g key={i}>
                    <line x1="45" y1={g.y} x2="480" y2={g.y} stroke="#e2e8f0" strokeWidth="1" />
                    <text x="38" y={g.y + 4} textAnchor="end" fill="#94a3b8" fontSize="10">
                      {g.val}
                    </text>
                  </g>
                ))}

                {/* Bars */}
                {deptCtcData.map((d, i) => {
                  const x = 70 + i * 85
                  const barHeight = (d.ctc / 50) * 140
                  const y = 170 - barHeight
                  return (
                    <g key={i}>
                      <rect
                        x={x - 22}
                        y={y}
                        width="44"
                        height={barHeight}
                        fill="#0284c7"
                        rx="3"
                        className="hover:opacity-90 transition-opacity cursor-pointer"
                      />
                      <text
                        x={x}
                        y={y - 6}
                        textAnchor="middle"
                        fill="#0f172a"
                        fontSize="10"
                        fontWeight="700"
                      >
                        ₹{d.ctc}L
                      </text>
                      <text
                        x={x}
                        y="186"
                        textAnchor="middle"
                        fill="#64748b"
                        fontSize="9"
                        fontWeight="500"
                      >
                        {d.dept.replace('STR - ', '')}
                      </text>
                    </g>
                  )
                })}
              </svg>
            </div>
          )}
        </div>

        {/* ============================================================== */}
        {/* CHART 6: ANNUAL CTC By Status (Matches Screenshot 2)           */}
        {/* ============================================================== */}
        <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-2xs flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <h2 className="text-sm font-bold text-sky-800">ANNUAL CTC By Status</h2>
            <span className="text-[11px] text-slate-400">Total: ₹2.32 Cr</span>
          </div>

          {showEmptyView ? (
            <div className="h-56 bg-slate-100/70 border border-slate-200/60 rounded-lg flex items-center justify-center text-slate-800 font-semibold text-xs">
              No data available for {selectedMonth} {selectedYear}
            </div>
          ) : (
            <div className="h-56 flex flex-col sm:flex-row items-center justify-center gap-6 px-4">
              {/* Donut Chart representation */}
              <div className="relative w-36 h-36 flex items-center justify-center shrink-0">
                <svg className="w-full h-full transform -rotate-90" viewBox="0 0 100 100">
                  {/* Background Circle */}
                  <circle
                    cx="50"
                    cy="50"
                    r="40"
                    fill="transparent"
                    stroke="#f1f5f9"
                    strokeWidth="14"
                  />
                  {/* Slice 1: Active 88.5% -> circumference = 251.2, dash = 222.3 */}
                  <circle
                    cx="50"
                    cy="50"
                    r="40"
                    fill="transparent"
                    stroke="#0284c7"
                    strokeWidth="14"
                    strokeDasharray="222.3 251.2"
                    strokeDashoffset="0"
                  />
                  {/* Slice 2: Probationary 6.8% -> dash = 17.1 */}
                  <circle
                    cx="50"
                    cy="50"
                    r="40"
                    fill="transparent"
                    stroke="#38bdf8"
                    strokeWidth="14"
                    strokeDasharray="17.1 251.2"
                    strokeDashoffset="-222.3"
                  />
                  {/* Slice 3: Stop Salary 4.7% -> dash = 11.8 */}
                  <circle
                    cx="50"
                    cy="50"
                    r="40"
                    fill="transparent"
                    stroke="#f43f5e"
                    strokeWidth="14"
                    strokeDasharray="11.8 251.2"
                    strokeDashoffset="-239.4"
                  />
                </svg>
                <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none">
                  <span className="text-[11px] font-medium text-slate-400">Total CTC</span>
                  <span className="text-xs font-bold text-slate-900">₹2.32 Cr</span>
                </div>
              </div>

              {/* Status Breakdown Legend & Metrics */}
              <div className="flex flex-col gap-2.5 flex-1 min-w-0">
                {statusCtcData.map((st) => (
                  <div key={st.status} className="flex items-center justify-between text-xs">
                    <div className="flex items-center gap-2">
                      <span
                        className="w-2.5 h-2.5 rounded-xs shrink-0"
                        style={{ backgroundColor: st.color }}
                      />
                      <span className="font-semibold text-slate-700">{st.status}</span>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="font-bold text-slate-900">{st.ctc}</span>
                      <span className="text-[11px] text-slate-400">({st.share}%)</span>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* ============================================================== */}
        {/* CHART 7: Last 6 Months ANNUAL CTC (Matches Screenshot 2)       */}
        {/* ============================================================== */}
        <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-2xs lg:col-span-2 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-1">
            <h2 className="text-sm font-bold text-sky-800">Last 6 Months ANNUAL CTC</h2>
            <span className="text-[11px] text-slate-500 font-medium">
              December 2025 – May 2026 Trend
            </span>
          </div>

          <div className="relative w-full h-64 pt-4 pb-6">
            <svg className="w-full h-full overflow-visible" viewBox="0 0 800 220">
              {/* Horizontal grid lines matching Screenshot 2 */}
              {[
                { y: 30 },
                { y: 65 },
                { y: 100 },
                { y: 135 },
                { y: 170 },
              ].map((g, i) => (
                <line
                  key={i}
                  x1="40"
                  y1={g.y}
                  x2="780"
                  y2={g.y}
                  stroke="#e2e8f0"
                  strokeWidth="1.2"
                />
              ))}

              {/* Baseline */}
              <line x1="40" y1="170" x2="780" y2="170" stroke="#cbd5e1" strokeWidth="1.5" />

              {/* Columns for Last 6 Months */}
              {last6MonthsData.map((d, i) => {
                const x = 110 + i * 115
                // The Dec 2025 bar is tall with active label '23206571' directly on top (identical to image 2)
                const height = d.active ? 110 : 112 + i * 2
                const y = 170 - height

                return (
                  <g key={i}>
                    {/* The Active Bar in teal #3b8296 or #0284c7 */}
                    <rect
                      x={x - 18}
                      y={y}
                      width="36"
                      height={height}
                      fill={d.active ? '#3b8296' : '#94a3b8'}
                      rx="1"
                    />

                    {/* Numeric value label directly on top of the Dec 2025 bar */}
                    <text
                      x={x}
                      y={y - 7}
                      textAnchor="middle"
                      fill="#334155"
                      fontSize="10"
                      fontWeight="600"
                    >
                      {d.formatted}
                    </text>

                    {/* X-Axis month label */}
                    <text
                      x={x}
                      y="190"
                      textAnchor="middle"
                      fill="#64748b"
                      fontSize="10"
                      fontWeight="500"
                    >
                      {d.month}
                    </text>
                  </g>
                )
              })}
            </svg>
          </div>
        </div>

        {/* ============================================================== */}
        {/* CHART 8: Top 5 Leave Takers (Matches Screenshot 2)             */}
        {/* ============================================================== */}
        <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-2xs flex flex-col justify-between">
          <div className="flex flex-col mb-2">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-bold text-sky-800">Top 5 Leave Takers</h2>
              <button
                type="button"
                onClick={() => setShowLeaveBanner(!showLeaveBanner)}
                className="text-[11px] text-sky-700 hover:text-sky-900 font-medium cursor-pointer"
              >
                {showLeaveBanner ? 'View Top 5 List' : 'View Screenshot Banner'}
              </button>
            </div>
            <span className="text-[11px] text-slate-500 font-medium">
              01 Aug 2026 to 30 Nov 2026
            </span>
          </div>

          {showLeaveBanner ? (
            /* Banner matching Screenshot 2: "Wooow - No One Has Taken Leave For These Days" */
            <div className="h-44 border border-slate-200 bg-white rounded-lg flex flex-col items-center justify-center p-6 text-center">
              <span className="text-sm sm:text-base font-bold text-slate-900 tracking-tight">
                Wooow - No One Has Taken Leave For These Days
              </span>
              <span className="text-xs text-slate-400 mt-1">
                Zero leaves recorded within the selected period.
              </span>
            </div>
          ) : (
            /* Detailed Leaderboard Ranking */
            <div className="flex flex-col gap-2.5">
              {topLeaveTakers.map((l, index) => (
                <div
                  key={l.empCode}
                  className="flex items-center justify-between p-2 rounded-lg bg-slate-50/80 border border-slate-100"
                >
                  <div className="flex items-center gap-2.5 min-w-0">
                    <span className="w-5 h-5 rounded-full bg-slate-200 text-slate-700 font-bold text-[11px] flex items-center justify-center shrink-0">
                      {index + 1}
                    </span>
                    <div className="truncate">
                      <div className="text-xs font-bold text-slate-900 truncate">{l.name}</div>
                      <div className="text-[10px] text-slate-500">
                        {l.empCode} • {l.branch}
                      </div>
                    </div>
                  </div>
                  <div className="text-right shrink-0">
                    <span className="text-xs font-bold text-rose-700">{l.days} Days</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* ============================================================== */}
        {/* Support Card: Resolution Time (Seen in Screenshot 2 bottom-right) */}
        {/* ============================================================== */}
        <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-2xs flex flex-col justify-between">
          <div className="flex flex-col mb-2">
            <h2 className="text-sm font-bold text-sky-800">Resolution Time</h2>
            <span className="text-[11px] text-slate-500 font-medium">
              March-2026 to November-2026
            </span>
          </div>

          <div className="relative w-full h-44 pt-2 pb-4">
            <svg className="w-full h-full overflow-visible" viewBox="0 0 500 150">
              {/* Horizontal grid lines */}
              {[
                { y: 20, val: 20 },
                { y: 65, val: 10 },
                { y: 110, val: 0 },
              ].map((g, i) => (
                <g key={i}>
                  <line x1="45" y1={g.y} x2="480" y2={g.y} stroke="#e2e8f0" strokeWidth="1" />
                  <text x="35" y={g.y + 4} textAnchor="end" fill="#94a3b8" fontSize="10">
                    {g.val}
                  </text>
                </g>
              ))}

              <line x1="45" y1="110" x2="480" y2="110" stroke="#0284c7" strokeWidth="2" />
              {['Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov'].map((m, i) => {
                const x = 65 + i * 48
                return (
                  <g key={i}>
                    <circle cx={x} cy="110" r="3" fill="#0284c7" />
                    <text x={x} y="130" textAnchor="middle" fill="#64748b" fontSize="9">
                      {m}
                    </text>
                  </g>
                )
              })}
            </svg>
          </div>
        </div>
      </div>
    </div>
  )
}
