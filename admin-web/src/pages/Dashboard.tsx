import { useState, useEffect, useCallback } from 'react'
import { useSearchParams, Navigate } from 'react-router-dom'
import { apiClient } from '../api/client'
import type { ShiftRecord, BranchItem } from '../types/operations'
import { getTodayIst } from '../utils/dateUtils'
import { useShifts } from '../components/operations/useShifts'
import { FiltersBar } from '../components/operations/FiltersBar'
import { ShiftsTable } from '../components/operations/ShiftsTable'
import { ShiftCorrectionModal } from '../components/operations/ShiftCorrectionModal'
import { ShiftReviewModal } from '../components/operations/ShiftReviewModal'
import { useToast } from '../components/common/Toast'
import { useAuth } from '../auth/AuthContext'
import { can } from '../auth/rbac'

export default function Dashboard() {
  const [searchParams, setSearchParams] = useSearchParams()
  const { showToast } = useToast()
  const { user } = useAuth()

  const canViewShifts = can(user, 'view', 'shifts')
  const canViewAttendance = can(user, 'view', 'attendance')

  // 1. URL search params parsing with robust defaults
  const today = getTodayIst()
  const dateFrom = searchParams.get('date_from') || today
  const dateTo = searchParams.get('date_to') || today
  const branchId = searchParams.get('branch_id') || 'all'
  const status = searchParams.get('status') || 'all'
  const search = searchParams.get('search') || ''
  const page = parseInt(searchParams.get('page') || '1', 10)
  const pageSize = parseInt(searchParams.get('page_size') || '25', 10)

  // 2. Modals state
  const [correctionShift, setCorrectionShift] = useState<ShiftRecord | null>(null)
  const [reviewShift, setReviewShift] = useState<ShiftRecord | null>(null)

  // 3. Branches list for filters
  const [branches, setBranches] = useState<BranchItem[]>([])

  useEffect(() => {
    async function loadBranches() {
      try {
        const res = await apiClient.get<BranchItem[]>('/v1/admin/branches')
        if (Array.isArray(res.data)) {
          setBranches(res.data)
        }
      } catch {
        showToast('Unable to load branch registry. Please verify backend service.', 'error')
      }
    }
    loadBranches()
  }, [showToast])

  // 4. Data query via TanStack React Query (server-driven, keepPreviousData, request cancellation)
  const { data, isLoading, isFetching, isError, error, refetch } = useShifts({
    dateFrom,
    dateTo,
    branchId,
    status,
    search,
    page,
    pageSize,
  })

  // 5. Update URL search params whenever filters or pagination change
  const handleFilterChange = useCallback(
    (updates: Partial<{
      dateFrom: string
      dateTo: string
      branchId: string
      status: string
      search: string
      page: number
      pageSize: number
    }>) => {
      const nextParams = new URLSearchParams(searchParams)

      if (updates.dateFrom !== undefined) nextParams.set('date_from', updates.dateFrom)
      if (updates.dateTo !== undefined) nextParams.set('date_to', updates.dateTo)
      if (updates.branchId !== undefined) {
        if (updates.branchId === 'all') nextParams.delete('branch_id')
        else nextParams.set('branch_id', updates.branchId)
      }
      if (updates.status !== undefined) {
        if (updates.status === 'all') nextParams.delete('status')
        else nextParams.set('status', updates.status)
      }
      if (updates.search !== undefined) {
        if (!updates.search) nextParams.delete('search')
        else nextParams.set('search', updates.search)
      }
      if (updates.page !== undefined) nextParams.set('page', String(updates.page))
      if (updates.pageSize !== undefined) nextParams.set('page_size', String(updates.pageSize))

      setSearchParams(nextParams, { replace: true })
    },
    [searchParams, setSearchParams]
  )

  const [expandedShiftIds, setExpandedShiftIds] = useState<Set<number>>(new Set())

  const shifts = data?.items || []
  const isAllExpanded = shifts.length > 0 && shifts.every((s) => expandedShiftIds.has(s.id))

  const handleToggleExpandAll = useCallback(() => {
    if (isAllExpanded) {
      setExpandedShiftIds(new Set())
    } else {
      setExpandedShiftIds(new Set(shifts.map((s) => s.id)))
    }
  }, [isAllExpanded, shifts])

  const handleToggleExpandRow = useCallback((id: number) => {
    setExpandedShiftIds((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }, [])

  const handleRefresh = useCallback(() => {
    refetch()
  }, [refetch])

  const handlePageChange = useCallback(
    (newPage: number) => handleFilterChange({ page: newPage }),
    [handleFilterChange]
  )

  const handlePageSizeChange = useCallback(
    (newSize: number) => handleFilterChange({ pageSize: newSize, page: 1 }),
    [handleFilterChange]
  )

  const handleCloseCorrection = useCallback(() => setCorrectionShift(null), [])
  const handleCloseReview = useCallback(() => setReviewShift(null), [])

  if (!canViewShifts && canViewAttendance) {
    return <Navigate to="/attendance" replace />
  }

  return (
    <div className="flex-1 flex flex-col min-h-[calc(100vh-4rem)] bg-slate-50">
      {/* Filters & Actions Bar */}
      <FiltersBar
        dateFrom={dateFrom}
        dateTo={dateTo}
        branchId={branchId}
        status={status}
        search={search}
        counts={data?.counts}
        branches={branches}
        onFilterChange={handleFilterChange}
        isFetching={isFetching}
        onRefresh={handleRefresh}
        isAllExpanded={isAllExpanded}
        onToggleExpandAll={handleToggleExpandAll}
      />

      {/* Backend API Error Banner */}
      {isError && (
        <div className="mx-6 mt-4 p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-800 flex items-center justify-between shadow-xs">
          <div className="flex items-center gap-2">
            <span className="material-symbols-outlined text-[18px] text-rose-600">error</span>
            <span>
              {(error as any)?.response?.data?.detail || 'Failed to load shift records from backend server.'}
            </span>
          </div>
          <button
            type="button"
            onClick={() => refetch()}
            className="px-2.5 py-1 bg-white hover:bg-rose-100 rounded-md border border-rose-200 text-rose-700 font-semibold cursor-pointer"
          >
            Retry
          </button>
        </div>
      )}

      {/* Main Shifts Table */}
      <ShiftsTable
        shifts={shifts}
        total={data?.total || 0}
        page={page}
        pageSize={pageSize}
        totalPages={data?.total_pages || 1}
        isLoading={isLoading}
        isFetching={isFetching}
        onPageChange={handlePageChange}
        onPageSizeChange={handlePageSizeChange}
        onReview={setReviewShift}
        onCorrect={setCorrectionShift}
        expandedShiftIds={expandedShiftIds}
        onToggleExpandRow={handleToggleExpandRow}
      />

      {/* Shift Correction Modal */}
      {correctionShift && (
        <ShiftCorrectionModal
          shift={correctionShift}
          onClose={handleCloseCorrection}
          onSuccess={handleRefresh}
        />
      )}

      {/* Shift Review Telemetry Modal */}
      {reviewShift && (
        <ShiftReviewModal
          shift={reviewShift}
          onClose={handleCloseReview}
        />
      )}
    </div>
  )
}
