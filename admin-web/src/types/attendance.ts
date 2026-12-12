export type AttendanceStatus = 'present' | 'absent' | 'holiday' | 'review'

export interface AttendanceShiftDetail {
  id?: number
  date: string
  shift_no?: number
  category?: string
  status?: string
  punch_in_at: string
  punch_out_at: string
  total_hours: string
  extra_hours: string
  in_coords: string
  out_coords: string
  is_flagged: boolean
  shift_count?: number
}

export interface AttendanceDayData {
  day: number
  date: string
  status: AttendanceStatus | null
  note?: string | null
  reason_codes?: string[] | null
  shift?: AttendanceShiftDetail | null
  is_future: boolean
}

export interface AttendanceSummary {
  days_worked: number
  absent_count: number
  holiday_count: number
  review_count: number
}

export interface AttendanceDriverItem {
  id: number
  name: string
  mobile: string | null
  branch_name: string
  is_active: boolean
  status: string
  category: string
  duty_hours: number
  latest_shift: AttendanceShiftDetail | null
  days: Record<string, AttendanceDayData>
  summary: AttendanceSummary
}

export interface AttendanceOverviewResponse {
  items: AttendanceDriverItem[]
  total: number
  page: number
  limit: number
  total_pages: number
  month: string
  num_days: number
  total_drivers: number
}

export interface ConstraintWaiverItemPayload {
  reason: string
  allowance_mode?: 'full' | 'prorated' | 'none'
}

export interface AttendanceDayUpdatePayload {
  driver_id: number
  date: string
  status: AttendanceStatus | 'unmarked'
  note?: string | null
  waivers?: Record<string, ConstraintWaiverItemPayload>
}

export interface ConstraintInspectionFailure {
  code: string
  constraint_no: number
  title: string
  message: string
  shortfall_mins?: number
  delay_mins?: number
  early_mins?: number
  accuracy?: number
}

export interface ConstraintInspectionResponse {
  driver_id: number
  driver_name: string
  date: string
  passed: boolean
  non_waivable_failures: ConstraintInspectionFailure[]
  hard_failures: ConstraintInspectionFailure[]
  soft_warnings: ConstraintInspectionFailure[]
  total_worked_mins: number
  duty_mins: number
}
