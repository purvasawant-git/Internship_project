import { useQuery, keepPreviousData } from '@tanstack/react-query'
import { apiClient } from '../../api/client'
import type { PaginatedShiftsResponse } from '../../types/operations'

export interface ShiftQueryParams {
  dateFrom: string
  dateTo: string
  branchId: string
  status: string
  search: string
  page: number
  pageSize: number
}

async function fetchShifts(params: ShiftQueryParams, signal?: AbortSignal): Promise<PaginatedShiftsResponse> {
  const apiParams: Record<string, string | number> = {
    page: params.page,
    page_size: params.pageSize,
  }

  if (params.dateFrom) apiParams.date_from = params.dateFrom
  if (params.dateTo) apiParams.date_to = params.dateTo
  if (params.branchId && params.branchId !== 'all') {
    apiParams.branch_id = Number(params.branchId)
  }
  if (params.status && params.status !== 'all') {
    apiParams.status = params.status
  }
  if (params.search && params.search.trim()) {
    apiParams.search = params.search.trim()
  }

  const res = await apiClient.get<PaginatedShiftsResponse>('/v1/admin/shifts', {
    params: apiParams,
    signal,
  })

  return res.data
}

export function useShifts(params: ShiftQueryParams) {
  return useQuery({
    queryKey: [
      'shifts',
      params.dateFrom,
      params.dateTo,
      params.branchId,
      params.status,
      params.search,
      params.page,
      params.pageSize,
    ],
    queryFn: ({ signal }) => fetchShifts(params, signal),
    placeholderData: keepPreviousData,
    staleTime: 10_000,
  })
}
