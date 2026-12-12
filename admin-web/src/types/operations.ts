export type ShiftStatus = 'OPEN' | 'CLOSED' | 'ADJUSTED' | 'AUTO_CLOSED'

export interface ShiftRecord {
  id: number
  driver_id: number
  driver_name: string
  driver_mobile?: string | null
  driver_dob?: string | null
  driver_dl_number?: string | null
  driver_dl_expiry?: string | null
  driver_duty_hours?: number | null
  branch_name: string
  business_date: string // YYYY-MM-DD
  shift_no: number
  status: ShiftStatus | string
  category?: string | null
  punch_in_at: string
  punch_out_at?: string | null
  duration_minutes?: number | null
  in_flagged: boolean
  out_flagged: boolean
  in_lat?: number | null
  in_lng?: number | null
  in_accuracy_m?: number | null
  in_is_mocked?: boolean
  out_lat?: number | null
  out_lng?: number | null
  out_accuracy_m?: number | null
  out_is_mocked?: boolean
  version?: number
  updated_at?: string | null
}

export interface ShiftCounts {
  all: number
  open: number
  completed: number
  flagged: number
}

export interface PaginatedShiftsResponse {
  items: ShiftRecord[]
  total: number
  page: number
  page_size: number
  total_pages: number
  counts: ShiftCounts
}

export interface BranchItem {
  id: number
  name: string
}

export interface ShiftAdjustmentItem {
  id: number
  admin_id: number
  admin_name?: string | null
  old_values: Record<string, unknown>
  new_values: Record<string, unknown>
  reason: string
  created_at: string
}

export interface ShiftFullDetailResponse {
  id: number
  driver_id: number
  driver_name: string
  driver_mobile?: string | null
  driver_dob?: string | null
  driver_dl_number?: string | null
  driver_dl_expiry?: string | null
  driver_duty_hours?: number | null
  branch_id: number
  branch_name: string
  business_date: string
  shift_no: number
  status: string
  category?: string | null
  punch_in_at: string
  punch_out_at?: string | null
  duration_minutes?: number | null
  version?: number
  updated_at?: string | null
  in_lat?: number | null
  in_lng?: number | null
  in_accuracy_m?: number | null
  in_is_mocked: boolean
  in_flagged: boolean
  out_lat?: number | null
  out_lng?: number | null
  out_accuracy_m?: number | null
  out_is_mocked: boolean
  out_flagged: boolean
  adjustments: ShiftAdjustmentItem[]
}

export interface CategoryItem {
  id: number
  name: string
  is_active: boolean
}
