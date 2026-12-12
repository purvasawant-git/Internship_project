interface DualRangeSliderProps {
  label: string
  min: number
  max: number
  step?: number
  value: [number, number]
  onChange: (next: [number, number]) => void
  unit?: string
}

/**
 * Dual-thumb range slider with floating value badges matching the filter card mockup.
 */
export function DualRangeSlider({
  label,
  min,
  max,
  step = 0.5,
  value,
  onChange,
  unit = '',
}: DualRangeSliderProps) {
  const [low, high] = value
  const span = max - min || 1
  const lowPct = ((low - min) / span) * 100
  const highPct = ((high - min) / span) * 100

  const handleLowChange = (raw: number) => {
    const clamped = Math.min(raw, high)
    onChange([clamped, high])
  }

  const handleHighChange = (raw: number) => {
    const clamped = Math.max(raw, low)
    onChange([low, clamped])
  }

  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex items-center justify-between text-xs">
        <span className="font-semibold text-slate-700">{label}</span>
        <span className="text-[11px] font-mono text-slate-500">
          {low}
          {unit} – {high}
          {unit}
        </span>
      </div>

      {/* Slider container with extra top space for floating value badges */}
      <div className="relative pt-7 pb-2 select-none">
        {/* Min Floating Badge */}
        <div
          className="absolute top-0 -translate-x-1/2 px-1.5 py-0.5 rounded bg-blue-600 text-white text-[10px] font-bold shadow-2xs pointer-events-none whitespace-nowrap"
          style={{ left: `calc(${lowPct}% + ${9 - lowPct * 0.18}px)` }}
        >
          {low}
          {unit}
        </div>

        {/* Max Floating Badge */}
        <div
          className="absolute top-0 -translate-x-1/2 px-1.5 py-0.5 rounded bg-blue-600 text-white text-[10px] font-bold shadow-2xs pointer-events-none whitespace-nowrap"
          style={{ left: `calc(${highPct}% + ${9 - highPct * 0.18}px)` }}
        >
          {high}
          {unit}
        </div>

        {/* Visual Track + Active Blue Bar */}
        <div className="relative h-1.5 w-full rounded-full bg-slate-200">
          <div
            className="absolute h-1.5 rounded-full bg-blue-600"
            style={{
              left: `${lowPct}%`,
              width: `${Math.max(0, highPct - lowPct)}%`,
            }}
          />

          {/* Low Thumb Input */}
          <input
            type="range"
            min={min}
            max={max}
            step={step}
            value={low}
            onChange={(e) => handleLowChange(parseFloat(e.target.value))}
            aria-label={`${label} minimum`}
            className="dual-range-input absolute inset-x-0 -top-1.5 w-full h-4 m-0 z-20"
            style={{ zIndex: low > max - step * 2 ? 30 : 20 }}
          />

          {/* High Thumb Input */}
          <input
            type="range"
            min={min}
            max={max}
            step={step}
            value={high}
            onChange={(e) => handleHighChange(parseFloat(e.target.value))}
            aria-label={`${label} maximum`}
            className="dual-range-input absolute inset-x-0 -top-1.5 w-full h-4 m-0 z-25"
          />
        </div>
      </div>
    </div>
  )
}
