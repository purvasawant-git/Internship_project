// ── Module-Level Cached Intl.DateTimeFormat Instances ──────────────────────────
// Reused across all Shift rows and detail modals without repeated constructor overhead

export const cachedTimeFormatter = new Intl.DateTimeFormat('en-IN', {
  timeZone: 'Asia/Kolkata',
  hour: '2-digit',
  minute: '2-digit',
  hour12: true,
})

export const cachedDateFormatter = new Intl.DateTimeFormat('en-IN', {
  timeZone: 'Asia/Kolkata',
  day: '2-digit',
  month: 'short',
  year: 'numeric',
})

export const cachedFullDateTimeFormatter = new Intl.DateTimeFormat('en-IN', {
  timeZone: 'Asia/Kolkata',
  day: '2-digit',
  month: 'short',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
  hour12: true,
})

export const cachedIstYmdFormatter = new Intl.DateTimeFormat('en-CA', {
  timeZone: 'Asia/Kolkata',
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
})

/**
 * Formats an ISO UTC timestamp to IST 12-hour time (e.g. "09:30 AM")
 */
export function formatIstTime(isoStr?: string | null): string {
  if (!isoStr) return '--:--'
  try {
    const d = new Date(isoStr)
    if (isNaN(d.getTime())) return '--:--'
    return cachedTimeFormatter.format(d)
  } catch {
    return '--:--'
  }
}

/**
 * Formats an ISO UTC timestamp or date string to Indian format (e.g. "17 Oct 2026")
 */
export function formatWorkDate(dateStr?: string | null): string {
  if (!dateStr) return '--'
  try {
    const parts = dateStr.split('-')
    if (parts.length === 3) {
      const d = new Date(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2]))
      return cachedDateFormatter.format(d)
    }
    const d = new Date(dateStr)
    return isNaN(d.getTime()) ? dateStr : cachedDateFormatter.format(d)
  } catch {
    return dateStr
  }
}

/**
 * Formats an ISO UTC timestamp to full IST date & time (e.g. "17 Oct 2026, 09:30 AM")
 */
export function formatIstFull(isoStr?: string | null): string {
  if (!isoStr) return '--'
  try {
    const d = new Date(isoStr)
    return isNaN(d.getTime()) ? '--' : cachedFullDateTimeFormatter.format(d)
  } catch {
    return '--'
  }
}

/**
 * Formats an ISO UTC timestamp's date portion to Indian format in IST (e.g. "17 Oct 2026")
 */
export function formatIstDate(isoStr?: string | null): string {
  if (!isoStr) return '--'
  try {
    const d = new Date(isoStr)
    return isNaN(d.getTime()) ? '--' : cachedDateFormatter.format(d)
  } catch {
    return '--'
  }
}

export const cachedShortDateFormatter = new Intl.DateTimeFormat('en-IN', {
  timeZone: 'Asia/Kolkata',
  day: 'numeric',
  month: 'short',
})

/**
 * Formats an ISO UTC timestamp's date portion to short format (e.g. "15 Oct")
 */
export function formatIstDateShort(isoStr?: string | null): string {
  if (!isoStr) return '--'
  try {
    const d = new Date(isoStr)
    return isNaN(d.getTime()) ? '--' : cachedShortDateFormatter.format(d)
  } catch {
    return '--'
  }
}


/**
 * Returns YYYY-MM-DD string in Asia/Kolkata timezone
 */
export function getIstYmd(isoStr?: string | null): string | null {
  if (!isoStr) return null
  try {
    const d = new Date(isoStr)
    if (isNaN(d.getTime())) return null
    return cachedIstYmdFormatter.format(d)
  } catch {
    return null
  }
}

/**
 * Calculates calendar day difference in IST between two ISO timestamps.
 * Returns > 0 if out is on a later calendar day (e.g. 1 for next day, 4 for 4 days later),
 * 0 if same day, or < 0 if earlier.
 */
export function getIstCalendarDayDiff(inIso?: string | null, outIso?: string | null): number {
  const inYmd = getIstYmd(inIso)
  const outYmd = getIstYmd(outIso)
  if (!inYmd || !outYmd) return 0
  if (inYmd === outYmd) return 0
  const dIn = new Date(inYmd + 'T00:00:00Z')
  const dOut = new Date(outYmd + 'T00:00:00Z')
  const diffMs = dOut.getTime() - dIn.getTime()
  return Math.round(diffMs / (24 * 3600 * 1000))
}

/**
 * Formats shift duration in minutes to "Xh Ym" or "Active Run"
 */
export function formatDuration(minutes?: number | null, isOpen?: boolean): string {
  if (isOpen) return 'Active Run'
  if (minutes === undefined || minutes === null) return '--'
  const h = Math.floor(minutes / 60)
  const m = minutes % 60
  if (h === 0) return `${m}m`
  return `${h}h ${m}m`
}

/**
 * Returns driver initials for circular avatar badges
 */
export function getInitials(name: string): string {
  const parts = name.trim().split(/\s+/)
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase()
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase()
}

/**
 * Calculates today's date string in Asia/Kolkata (YYYY-MM-DD)
 */
export function getTodayIst(): string {
  const now = new Date()
  // Offset to IST (+5:30)
  const istTime = new Date(now.getTime() + (5.5 * 3600 * 1000) + (now.getTimezoneOffset() * 60000))
  return istTime.toISOString().split('T')[0]
}

/**
 * Validates whether two YYYY-MM-DD dates span <= 6 months (186 days)
 */
export function validateDateRangeWithin6Months(fromStr: string, toStr: string): { valid: boolean; days: number } {
  if (!fromStr || !toStr) return { valid: true, days: 0 }
  const d1 = new Date(fromStr)
  const d2 = new Date(toStr)
  const diffTime = d2.getTime() - d1.getTime()
  const days = Math.round(diffTime / (1000 * 3600 * 24))
  return { valid: days >= 0 && days <= 186, days: days + 1 }
}

export const validateDateRangeWithin31Days = validateDateRangeWithin6Months

/**
 * Formats a date string (YYYY-MM-DD or ISO) as "DD MMM YYYY" (e.g. "14 Mar 1992")
 * Returns "-" if null/empty/invalid.
 */
export function formatDisplayDate(dateStr?: string | null): string {
  if (!dateStr) return '-'
  try {
    const clean = dateStr.trim().split('T')[0]
    const parts = clean.split('-')
    if (parts.length === 3) {
      const year = Number(parts[0])
      const monthIndex = Number(parts[1]) - 1
      const day = Number(parts[2])
      if (!isNaN(year) && !isNaN(monthIndex) && !isNaN(day) && monthIndex >= 0 && monthIndex < 12) {
        const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
        const dd = String(day).padStart(2, '0')
        const mmm = months[monthIndex]
        return `${dd} ${mmm} ${year}`
      }
    }
    const d = new Date(dateStr)
    if (isNaN(d.getTime())) return '-'
    const day = String(d.getDate()).padStart(2, '0')
    const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
    return `${day} ${months[d.getMonth()]} ${d.getFullYear()}`
  } catch {
    return '-'
  }
}

/**
 * Checks if a date string (e.g. license expiry) has already passed
 */
export function isDateExpired(dateStr?: string | null): boolean {
  if (!dateStr) return false
  try {
    const clean = dateStr.trim().split('T')[0]
    const parts = clean.split('-')
    if (parts.length === 3) {
      const year = Number(parts[0])
      const monthIndex = Number(parts[1]) - 1
      const day = Number(parts[2])
      const expiry = new Date(year, monthIndex, day, 23, 59, 59)
      return expiry.getTime() < Date.now()
    }
    const d = new Date(dateStr)
    return !isNaN(d.getTime()) && d.getTime() < Date.now()
  } catch {
    return false
  }
}
