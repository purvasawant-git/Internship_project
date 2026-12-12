import { memo, useState } from 'react'
import {
  LIVE_CLUSTER_NODES,
  LIVE_STATUS_STYLES,
  type LiveDriverRecord,
} from '../../data/liveDriversData'

interface LiveMapCanvasProps {
  drivers: LiveDriverRecord[]
  selectedDriver: LiveDriverRecord | null
  onSelectDriver: (driver: LiveDriverRecord) => void
}

/**
 * Interactive sharp-edged Map View (no rounded corners) with cluster bubbles,
 * status-colored driver vehicle pins, zoom/pan controls, and bottom-left driver card.
 */
export const LiveMapCanvas = memo(function LiveMapCanvas({
  drivers,
  selectedDriver,
  onSelectDriver,
}: LiveMapCanvasProps) {
  const [zoom, setZoom] = useState(1)
  const [pan, setPan] = useState({ x: 0, y: 0 })
  const [dragging, setDragging] = useState(false)
  const [dragOrigin, setDragOrigin] = useState({ x: 0, y: 0 })
  const [cardExpanded, setCardExpanded] = useState(true)

  const handleMouseDown = (e: React.MouseEvent) => {
    setDragging(true)
    setDragOrigin({ x: e.clientX - pan.x, y: e.clientY - pan.y })
  }

  const handleMouseMove = (e: React.MouseEvent) => {
    if (!dragging) return
    setPan({ x: e.clientX - dragOrigin.x, y: e.clientY - dragOrigin.y })
  }

  const handleMouseUp = () => {
    setDragging(false)
  }

  const handleResetView = () => {
    setZoom(1)
    setPan({ x: 0, y: 0 })
  }

  return (
    <div
      onMouseDown={handleMouseDown}
      onMouseMove={handleMouseMove}
      onMouseUp={handleMouseUp}
      onMouseLeave={handleMouseUp}
      className={`relative w-full h-full min-h-[460px] bg-[#edf2f7] border border-slate-200 rounded-none overflow-hidden select-none ${
        dragging ? 'cursor-grabbing' : 'cursor-grab'
      }`}
    >
      {/* Interactive Pan/Zoom Surface */}
      <div
        className="absolute inset-0 transition-transform duration-100 ease-out origin-center"
        style={{
          transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})`,
        }}
      >
        {/* Clean Vector Map Backdrop (Mumbai / Thane / Navi Mumbai Metro) */}
        <svg
          className="w-full h-full object-cover pointer-events-none"
          viewBox="0 0 1000 700"
          preserveAspectRatio="xMidYMid slice"
        >
          {/* Base Land */}
          <rect width="1000" height="700" fill="#f3f4f6" />

          {/* Arabian Sea & Creeks */}
          <path d="M0,0 L410,0 L355,190 L330,360 L345,510 L290,700 L0,700 Z" fill="#aadaff" />
          <path
            d="M655,0 C670,90 660,175 685,250 C710,320 695,430 725,520 C745,590 770,650 810,700 L640,700 C615,610 595,520 570,450 C545,380 575,270 590,190 C605,110 580,45 570,0 Z"
            fill="#b8e0ff"
            opacity="0.7"
          />

          {/* Green Parks & National Park */}
          <path d="M430,20 Q530,10 610,70 Q585,180 510,200 Q445,175 430,20 Z" fill="#cbeac0" />
          <ellipse cx="370" cy="175" rx="34" ry="22" fill="#d5efc9" />
          <ellipse cx="835" cy="610" rx="55" ry="35" fill="#cbeac0" />

          {/* Secondary Roads Grid */}
          <g stroke="#ffffff" strokeWidth="3" fill="none">
            <path d="M350,150 L950,150" />
            <path d="M340,260 L960,290" />
            <path d="M345,390 L940,390" />
            <path d="M340,510 L960,520" />
            <path d="M430,40 L430,680" />
            <path d="M560,60 L540,680" />
            <path d="M740,20 L790,680" />
          </g>

          {/* Major Highways (Amber/Gold Lines) */}
          <g stroke="#fcd34d" strokeWidth="5.5" fill="none" strokeLinecap="round">
            <path d="M470,10 C460,180 445,320 420,460 C405,540 375,630 345,695" />
            <path d="M745,10 C710,120 675,220 620,330 C560,445 505,545 430,685" />
            <path d="M415,435 C525,455 675,495 940,585" />
            <path d="M715,100 C780,150 815,295 855,580" />
          </g>

          {/* Airport Runway Accent */}
          <path d="M445,425 L545,445 M465,455 L525,410" stroke="#e2e8f0" strokeWidth="6" />

          {/* Area & Landmark Labels */}
          <g fill="#475569" fontFamily="sans-serif" fontSize="13" fontWeight="600">
            <text x="515" y="95" textAnchor="middle" fill="#15803d">
              Sanjay Gandhi National Park
            </text>
            <text x="720" y="135" fontSize="16" fontWeight="700" fill="#1e293b">
              Thane
            </text>
            <text x="775" y="510" fontSize="16" fontWeight="700" fill="#1e293b">
              Navi Mumbai
            </text>
            <text x="485" y="475" textAnchor="middle" fontSize="11" fill="#334155">
              Chhatrapati Shivaji Maharaj Intl Airport
            </text>
            <text x="355" y="425" textAnchor="middle" fontSize="11" fill="#0369a1">
              Juhu Beach
            </text>
            <text x="345" y="130" textAnchor="middle" fontSize="11" fill="#0369a1">
              Marve Beach
            </text>
            <text x="435" y="575" textAnchor="middle" fontSize="11" fill="#475569">
              Sion Fort
            </text>
            <text x="840" y="615" textAnchor="middle" fontSize="11" fill="#15803d">
              Wonders Park
            </text>
          </g>
        </svg>

        {/* Cluster Nodes */}
        {LIVE_CLUSTER_NODES.map((cluster) => (
          <button
            key={cluster.id}
            type="button"
            onClick={(e) => {
              e.stopPropagation()
              setZoom((z) => Math.min(2, Number((z + 0.2).toFixed(1))))
            }}
            title={`${cluster.area}: ${cluster.count} drivers`}
            style={{ left: `${cluster.x}%`, top: `${cluster.y}%` }}
            className="absolute -translate-x-1/2 -translate-y-1/2 w-8 h-8 rounded-full bg-slate-900 text-white text-[11px] font-bold border-2 border-white shadow-md flex items-center justify-center hover:scale-110 transition-transform cursor-pointer z-10"
          >
            {cluster.count}
          </button>
        ))}

        {/* Individual Driver Vehicle Markers */}
        {drivers.map((d) => {
          const isSelected = selectedDriver?.id === d.id
          const markerColor = LIVE_STATUS_STYLES[d.status].marker

          return (
            <button
              key={d.id}
              type="button"
              onClick={(e) => {
                e.stopPropagation()
                onSelectDriver(d)
              }}
              title={`${d.name} (${d.status}) — ${d.vehicleNo}`}
              style={{ left: `${d.mapX}%`, top: `${d.mapY}%` }}
              className={`absolute -translate-x-1/2 -translate-y-1/2 flex flex-col items-center cursor-pointer transition-transform z-20 ${
                isSelected ? 'scale-125 z-30' : 'hover:scale-110'
              }`}
            >
              <div
                className={`w-8 h-8 rounded-full flex items-center justify-center shadow-lg border-2 ${
                  isSelected ? 'border-rose-600 ring-4 ring-rose-500/25' : 'border-white'
                }`}
                style={{ backgroundColor: isSelected ? '#e11d48' : markerColor }}
              >
                <span className="material-symbols-outlined text-[16px] text-white">
                  directions_car
                </span>
              </div>
              <span className="mt-0.5 px-1.5 py-0.2 rounded bg-white/95 text-[9px] font-bold text-slate-800 shadow-xs border border-slate-200 whitespace-nowrap">
                {d.name.split(' ')[0]}
              </span>
            </button>
          )
        })}
      </div>

      {/* Top-Right Map Zoom & Reset Controls (Sharp Corners) */}
      <div
        onMouseDown={(e) => e.stopPropagation()}
        className="absolute top-3 right-3 flex flex-col bg-white border border-slate-300 shadow-md z-30 rounded-none"
      >
        <button
          type="button"
          onClick={() => setZoom((z) => Math.min(2.2, Number((z + 0.2).toFixed(1))))}
          title="Zoom in"
          className="w-8 h-8 flex items-center justify-center text-slate-700 hover:bg-slate-100 border-b border-slate-200 cursor-pointer font-bold text-sm"
        >
          +
        </button>
        <button
          type="button"
          onClick={() => setZoom((z) => Math.max(0.8, Number((z - 0.2).toFixed(1))))}
          title="Zoom out"
          className="w-8 h-8 flex items-center justify-center text-slate-700 hover:bg-slate-100 border-b border-slate-200 cursor-pointer font-bold text-sm"
        >
          −
        </button>
        <button
          type="button"
          onClick={handleResetView}
          title="Reset map view"
          className="w-8 h-8 flex items-center justify-center text-slate-600 hover:bg-slate-100 cursor-pointer"
        >
          <span className="material-symbols-outlined text-[16px]">my_location</span>
        </button>
      </div>

      {/* Bottom-Left Selected Driver Telemetry Card (Matches img1 floating card) */}
      {selectedDriver && (
        <div
          onMouseDown={(e) => e.stopPropagation()}
          className="absolute bottom-3 left-3 w-72 sm:w-80 bg-white border border-slate-200 shadow-xl p-3 z-30 rounded-none"
        >
          <div className="flex items-start justify-between gap-2">
            <div className="flex items-center gap-2.5 min-w-0">
              <div className="w-9 h-9 bg-slate-100 border border-slate-200 flex items-center justify-center shrink-0">
                <span className="material-symbols-outlined text-[20px] text-slate-700">
                  directions_car
                </span>
              </div>
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-bold text-slate-900 truncate">
                    {selectedDriver.name}
                  </span>
                  <span className="inline-flex items-center gap-1 text-[11px] font-medium text-emerald-700 shrink-0">
                    <span
                      className={`w-1.5 h-1.5 rounded-full ${
                        LIVE_STATUS_STYLES[selectedDriver.status].dot
                      }`}
                    />
                    {selectedDriver.status}
                  </span>
                </div>
                <div className="text-[11px] text-slate-500 truncate">
                  {selectedDriver.vehicleNo} | {selectedDriver.branch}
                </div>
              </div>
            </div>

            <button
              type="button"
              onClick={() => setCardExpanded((prev) => !prev)}
              className="p-0.5 text-slate-400 hover:text-slate-700 cursor-pointer"
              aria-label="Toggle driver card"
            >
              <span className="material-symbols-outlined text-[18px]">
                {cardExpanded ? 'expand_less' : 'expand_more'}
              </span>
            </button>
          </div>

          {cardExpanded && (
            <div className="mt-2.5 pt-2.5 border-t border-slate-100 flex flex-col gap-1.5 text-[11px] text-slate-600">
              <div className="flex items-center gap-1.5">
                <span className="material-symbols-outlined text-[14px] text-slate-500">
                  location_on
                </span>
                <span className="font-mono text-slate-800">
                  Lat: {selectedDriver.lat.toFixed(4)}, Lng: {selectedDriver.lng.toFixed(4)}
                </span>
              </div>
              <div className="text-slate-600 pl-5 truncate" title={selectedDriver.address}>
                {selectedDriver.address}
              </div>
              <div className="flex items-center gap-1.5 text-slate-500">
                <span className="material-symbols-outlined text-[14px]">schedule</span>
                <span>Last Updated: {selectedDriver.lastUpdated}</span>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  )
})
