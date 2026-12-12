export type ShiftStatusType = 'OPEN' | 'CLOSED' | 'ADJUSTED' | 'AUTO_CLOSED'

export interface ShiftStatusConfig {
  key: ShiftStatusType
  label: string
  color: 'green' | 'yellow' | 'purple' | 'red'
  // Text classes
  textClass: string
  // Bullet/dot classes
  dotClass: string
  // Pill/badge classes
  badgeClass: string
  // Timeline track classes
  lineClass: string
  lineBgClass: string
  // Border accent
  borderClass: string
  // Hex color code
  hex: string
}

/**
 * Global Portal Shift Status Color Configuration:
 * - CLOSED: green
 * - OPEN: yellow
 * - ADJUSTED: purple
 * - AUTO_CLOSED: red
 */
export function getShiftStatusConfig(rawStatus?: string | null): ShiftStatusConfig {
  const s = (rawStatus || '').toUpperCase().trim()

  if (s === 'CLOSED' || s === 'COMPLETED') {
    return {
      key: 'CLOSED',
      label: 'Closed',
      color: 'green',
      textClass: 'text-emerald-700',
      dotClass: 'bg-emerald-500',
      badgeClass: 'bg-emerald-50 text-emerald-700 border-emerald-200/80',
      lineClass: 'bg-emerald-500',
      lineBgClass: 'bg-emerald-100',
      borderClass: 'border-emerald-500',
      hex: '#10b981',
    }
  }

  if (s === 'OPEN' || s === 'ACTIVE') {
    return {
      key: 'OPEN',
      label: 'Open',
      color: 'yellow',
      textClass: 'text-amber-600',
      dotClass: 'bg-amber-400',
      badgeClass: 'bg-amber-50 text-amber-700 border-amber-200/80',
      lineClass: 'bg-amber-400',
      lineBgClass: 'bg-amber-100',
      borderClass: 'border-amber-400',
      hex: '#f59e0b',
    }
  }

  if (s === 'ADJUSTED') {
    return {
      key: 'ADJUSTED',
      label: 'Adjusted',
      color: 'purple',
      textClass: 'text-purple-700',
      dotClass: 'bg-purple-600',
      badgeClass: 'bg-purple-50 text-purple-700 border-purple-200/80',
      lineClass: 'bg-purple-600',
      lineBgClass: 'bg-purple-100',
      borderClass: 'border-purple-600',
      hex: '#9333ea',
    }
  }

  if (s === 'AUTO_CLOSED') {
    return {
      key: 'AUTO_CLOSED',
      label: 'Auto-Closed',
      color: 'red',
      textClass: 'text-rose-700',
      dotClass: 'bg-rose-500',
      badgeClass: 'bg-rose-50 text-rose-700 border-rose-200/80',
      lineClass: 'bg-rose-500',
      lineBgClass: 'bg-rose-100',
      borderClass: 'border-rose-500',
      hex: '#f43f5e',
    }
  }

  // Fallback for unknown
  return {
    key: 'CLOSED',
    label: rawStatus || 'Closed',
    color: 'green',
    textClass: 'text-slate-700',
    dotClass: 'bg-slate-400',
    badgeClass: 'bg-slate-100 text-slate-700 border-slate-200',
    lineClass: 'bg-slate-300',
    lineBgClass: 'bg-slate-100',
    borderClass: 'border-slate-300',
    hex: '#94a3b8',
  }
}
