import { memo, useEffect, useRef, useState } from 'react'
import * as maplibregl from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import {
  LIVE_CLUSTER_NODES,
  LIVE_STATUS_STYLES,
  type LiveDriverRecord,
} from '../../data/liveDriversData'

const MAPTILER_KEY = (
  import.meta.env.VITE_MAPTILER_KEY ||
  import.meta.env.VITE_MAPTILER_API_KEY ||
  ''
).trim()
const DEFAULT_CENTER: [number, number] = [72.8777, 19.076] // [lng, lat] Mumbai

interface LiveMapCanvasProps {
  drivers: LiveDriverRecord[]
  selectedDriver: LiveDriverRecord | null
  onSelectDriver: (driver: LiveDriverRecord) => void
}

const hasValidCoords = (d: LiveDriverRecord | null | undefined): d is LiveDriverRecord =>
  Boolean(
    d &&
      typeof d.lat === 'number' &&
      typeof d.lng === 'number' &&
      Number.isFinite(d.lat) &&
      Number.isFinite(d.lng) &&
      (d.lat !== 0 || d.lng !== 0)
  )

/**
 * Interactive sharp-edged Map View powered by MapTiler + MapLibre GL,
 * with status-colored driver pins and bottom-left driver telemetry card.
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

  const mapContainerRef = useRef<HTMLDivElement | null>(null)
  const mapRef = useRef<maplibregl.Map | null>(null)
  const markersRef = useRef<maplibregl.Marker[]>([])
  const onSelectRef = useRef(onSelectDriver)
  onSelectRef.current = onSelectDriver

  const driversWithCoords = drivers.filter(hasValidCoords)
  const initialCenter: [number, number] = hasValidCoords(selectedDriver)
    ? [selectedDriver.lng, selectedDriver.lat]
    : driversWithCoords[0]
      ? [driversWithCoords[0].lng, driversWithCoords[0].lat]
      : DEFAULT_CENTER

  // Initialize MapLibre + MapTiler once when MAPTILER_KEY is configured
  useEffect(() => {
    if (!MAPTILER_KEY || !mapContainerRef.current || mapRef.current) return

    const map = new maplibregl.Map({
      container: mapContainerRef.current,
      style: `https://api.maptiler.com/maps/streets-v2/style.json?key=${encodeURIComponent(MAPTILER_KEY)}`,
      center: initialCenter,
      zoom: 11.5,
    })
    map.addControl(new maplibregl.NavigationControl({ showCompass: true }), 'top-right')
    mapRef.current = map

    return () => {
      markersRef.current.forEach((m) => m.remove())
      markersRef.current = []
      map.remove()
      mapRef.current = null
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Sync driver markers whenever filtered drivers or selection changes
  useEffect(() => {
    const map = mapRef.current
    if (!map || !MAPTILER_KEY) return

    markersRef.current.forEach((m) => m.remove())
    markersRef.current = []

    for (const driver of driversWithCoords) {
      const isSelected = selectedDriver?.id === driver.id
      const color = LIVE_STATUS_STYLES[driver.status]?.marker || '#64748b'

      const el = document.createElement('button')
      el.type = 'button'
      el.title = `${driver.name} (${driver.status})`
      el.style.width = isSelected ? '32px' : '26px'
      el.style.height = isSelected ? '32px' : '26px'
      el.style.borderRadius = '9999px'
      el.style.backgroundColor = color
      el.style.border = isSelected ? '3px solid #0f172a' : '2px solid #ffffff'
      el.style.boxShadow = '0 2px 8px rgba(15,23,42,0.35)'
      el.style.color = '#ffffff'
      el.style.fontSize = '10px'
      el.style.fontWeight = '700'
      el.style.display = 'flex'
      el.style.alignItems = 'center'
      el.style.justifyContent = 'center'
      el.style.cursor = 'pointer'
      el.textContent = driver.initials

      el.addEventListener('click', (e) => {
        e.stopPropagation()
        onSelectRef.current(driver)
      })

      const marker = new maplibregl.Marker({ element: el })
        .setLngLat([driver.lng, driver.lat])
        .addTo(map)
      markersRef.current.push(marker)
    }
  }, [driversWithCoords, selectedDriver])

  // Fly to newly selected driver when coordinates are valid
  useEffect(() => {
    const map = mapRef.current
    if (!map || !MAPTILER_KEY || !hasValidCoords(selectedDriver)) return
    map.flyTo({
      center: [selectedDriver.lng, selectedDriver.lat],
      zoom: Math.max(map.getZoom(), 13),
      essential: true,
    })
  }, [selectedDriver])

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

  const selectedCard = selectedDriver && (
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
              {hasValidCoords(selectedDriver)
                ? `Lat: ${selectedDriver.lat.toFixed(4)}, Lng: ${selectedDriver.lng.toFixed(4)}`
                : 'No GPS coordinates yet'}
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
  )

  if (MAPTILER_KEY) {
    return (
      <div className="relative w-full h-full min-h-[460px] bg-slate-100 border border-slate-200 rounded-none overflow-hidden">
        <div ref={mapContainerRef} className="w-full h-full" />
        {selectedCard}
      </div>
    )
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
      <div className="absolute top-3 left-3 z-30 bg-amber-50/95 border border-amber-300 px-3 py-1.5 text-[11px] font-medium text-amber-900 shadow-sm">
        MapTiler API key not configured — add <code className="font-mono font-semibold">VITE_MAPTILER_KEY</code> in <code className="font-mono font-semibold">admin-web/.env</code>
      </div>

      {/* Interactive Pan/Zoom Fallback Surface */}
      <div
        className="absolute inset-0 transition-transform duration-100 ease-out origin-center"
        style={{
          transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})`,
        }}
      >
        <svg
          className="w-full h-full object-cover pointer-events-none"
          viewBox="0 0 1000 700"
          preserveAspectRatio="xMidYMid slice"
        >
          <rect width="1000" height="700" fill="#f3f4f6" />
          <path d="M0,0 L410,0 L355,190 L330,360 L345,510 L290,700 L0,700 Z" fill="#aadaff" />
          <path
            d="M655,0 C670,90 660,175 685,250 C710,320 695,430 725,520 C745,590 770,650 810,700 L640,700 C615,610 595,520 570,450 C545,380 575,270 590,190 C605,110 580,45 570,0 Z"
            fill="#b8e0ff"
            opacity="0.7"
          />
          <path d="M430,20 Q530,10 610,70 Q585,180 510,200 Q445,175 430,20 Z" fill="#cbeac0" />
          <g stroke="#ffffff" strokeWidth="3" fill="none">
            <path d="M350,150 L950,150" />
            <path d="M340,260 L960,290" />
            <path d="M345,390 L940,390" />
            <path d="M340,510 L960,520" />
            <path d="M430,40 L430,680" />
            <path d="M560,60 L540,680" />
          </g>
        </svg>

        {LIVE_CLUSTER_NODES.map((cluster) => (
          <div
            key={cluster.id}
            style={{ left: `${cluster.x}%`, top: `${cluster.y}%` }}
            title={`${cluster.area}: ${cluster.count} drivers`}
            className="absolute -translate-x-1/2 -translate-y-1/2 w-9 h-9 rounded-full bg-slate-700/85 border-2 border-white text-white text-xs font-bold flex items-center justify-center shadow-md pointer-events-none"
          >
            {cluster.count}
          </div>
        ))}

        {drivers.map((driver) => {
          const isSelected = selectedDriver?.id === driver.id
          const pinColor = LIVE_STATUS_STYLES[driver.status].marker
          return (
            <button
              key={driver.id}
              type="button"
              onClick={(e) => {
                e.stopPropagation()
                onSelectDriver(driver)
              }}
              onMouseDown={(e) => e.stopPropagation()}
              style={{ left: `${driver.mapX}%`, top: `${driver.mapY}%` }}
              title={`${driver.name} (${driver.status})`}
              className={`absolute -translate-x-1/2 -translate-y-1/2 group cursor-pointer transition-transform ${
                isSelected ? 'z-30 scale-125' : 'z-20 hover:scale-110'
              }`}
            >
              <div
                style={{ backgroundColor: pinColor }}
                className={`w-7 h-7 rounded-full border-2 flex items-center justify-center shadow-md text-white ${
                  isSelected ? 'border-slate-900 ring-4 ring-rose-500/30' : 'border-white'
                }`}
              >
                <span className="material-symbols-outlined text-[15px]">directions_car</span>
              </div>
            </button>
          )
        })}
      </div>

      <div
        onMouseDown={(e) => e.stopPropagation()}
        className="absolute top-3 right-3 flex flex-col bg-white border border-slate-200 shadow-md z-30 rounded-none"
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

      {selectedCard}
    </div>
  )
})
