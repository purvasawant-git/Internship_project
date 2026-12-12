import { useState, useEffect, useRef, useMemo, useCallback } from 'react'
import { useSearchParams } from 'react-router-dom'
import { apiClient } from '../api/client'
import { useAuth } from '../auth/AuthContext'
import { can } from '../auth/rbac'
import { useToast } from '../components/common/Toast'
import { getTodayIst } from '../utils/dateUtils'
import type { BranchItem } from '../types/operations'
import type {
  AttendanceOverviewResponse,
  AttendanceDriverItem,
  AttendanceStatus,
  AttendanceDayUpdatePayload,
  ConstraintInspectionResponse,
  ConstraintInspectionFailure,
  ConstraintWaiverItemPayload,
} from '../types/attendance'
import { AttendanceFiltersBar } from '../components/attendance/AttendanceFiltersBar'
import { AttendanceTable } from '../components/attendance/AttendanceTable'
import { AddManualShiftModal } from '../components/attendance/AddManualShiftModal'
import { AttendanceWaiverModal } from '../components/attendance/AttendanceWaiverModal'

export default function AttendancePage() {
  const { user } = useAuth()
  const { showToast } = useToast()
  const [searchParams, setSearchParams] = useSearchParams()

  const canViewAttendance = can(user, 'view', 'attendance')
  const canEdit = can(user, 'edit', 'attendance')
  const canExport = can(user, 'export', 'attendance')

  // 1. Initial State from URL / defaults
  const currentMonthIst = useMemo(() => {
    return getTodayIst().slice(0, 7) // "YYYY-MM"
  }, [])

  const selectedMonth = searchParams.get('month') || currentMonthIst
  const branchId = searchParams.get('branch_id') || 'all'
  const status = searchParams.get('status') || 'all'
  const search = searchParams.get('search') || ''
  const page = parseInt(searchParams.get('page') || '1', 10)
  const limit = parseInt(searchParams.get('limit') || '25', 10)

  // 3. Branches list
  const [branches, setBranches] = useState<BranchItem[]>([])
  useEffect(() => {
    async function loadBranches() {
      try {
        const res = await apiClient.get<BranchItem[]>('/v1/admin/branches')
        if (Array.isArray(res.data)) {
          setBranches(res.data)
        }
      } catch {
        // Soft fail
      }
    }
    loadBranches()
  }, [])

  // 4. Attendance Data State
  const [data, setData] = useState<AttendanceOverviewResponse | null>(null)
  const [isLoading, setIsLoading] = useState(true)
  const [isFetching, setIsFetching] = useState(false)
  const [apiError, setApiError] = useState<string | null>(null)

  const fetchAttendance = useCallback(async () => {
    if (!canViewAttendance) {
      setIsLoading(false)
      return
    }
    setIsFetching(true)
    setApiError(null)
    try {
      const params: Record<string, string | number> = {
        month: selectedMonth,
        page,
        limit,
      }
      if (branchId !== 'all') params.branch_id = Number(branchId)
      if (status !== 'all') params.status = status
      if (search.trim()) params.search = search.trim()

      const res = await apiClient.get<AttendanceOverviewResponse>('/v1/admin/attendance', { params })
      setData(res.data)
    } catch (err: any) {
      const msg = err.response?.data?.detail || 'Failed to load attendance records from backend.'
      setApiError(msg)
      showToast(msg, 'error')
    } finally {
      setIsLoading(false)
      setIsFetching(false)
    }
  }, [selectedMonth, branchId, status, search, page, limit, showToast, canViewAttendance])

  useEffect(() => {
    fetchAttendance()
  }, [fetchAttendance])

  // 5. URL Search Params update handler
  const handleFilterChange = (updates: Partial<{
    search: string
    status: string
    branchId: string
    selectedMonth: string
    page: number
    limit: number
  }>) => {
    const next = new URLSearchParams(searchParams)

    if (updates.selectedMonth !== undefined) next.set('month', updates.selectedMonth)
    if (updates.branchId !== undefined) {
      if (updates.branchId === 'all') next.delete('branch_id')
      else next.set('branch_id', updates.branchId)
    }
    if (updates.status !== undefined) {
      if (updates.status === 'all') next.delete('status')
      else next.set('status', updates.status)
    }
    if (updates.search !== undefined) {
      if (!updates.search.trim()) next.delete('search')
      else next.set('search', updates.search.trim())
    }
    if (updates.page !== undefined) next.set('page', String(updates.page))
    if (updates.limit !== undefined) next.set('limit', String(updates.limit))

    // Reset to page 1 on search or filter change
    if (
      updates.search !== undefined ||
      updates.status !== undefined ||
      updates.branchId !== undefined ||
      updates.selectedMonth !== undefined
    ) {
      next.set('page', '1')
    }

    setSearchParams(next, { replace: true })
  }

  // 6. Expand / Collapse State
  const [expandedDriverIds, setExpandedDriverIds] = useState<Set<number>>(new Set())
  const driversList = data?.items || []
  const isAllExpanded = driversList.length > 0 && driversList.every((d) => expandedDriverIds.has(d.id))

  const handleToggleExpandAll = () => {
    if (isAllExpanded) {
      setExpandedDriverIds(new Set())
    } else {
      setExpandedDriverIds(new Set(driversList.map((d) => d.id)))
    }
  }

  const handleToggleExpandDriver = (driverId: number) => {
    setExpandedDriverIds((prev) => {
      const next = new Set(prev)
      if (next.has(driverId)) next.delete(driverId)
      else next.add(driverId)
      return next
    })
  }

  // 7. Selected Day State for dynamic Row 2 inspection
  const [selectedDaysMap, setSelectedDaysMap] = useState<Record<number, string>>({})

  // Clicking a day changes Row 2 of that driver block to inspect that day's shift
  const handleSelectDay = (driverId: number, dateStr: string) => {
    setSelectedDaysMap((prev) => ({
      ...prev,
      [driverId]: dateStr,
    }))
  }

  // 8. Manual Shift Creation Modal Target
  const [manualShiftTarget, setManualShiftTarget] = useState<{
    driver: AttendanceDriverItem
    dateStr: string
  } | null>(null)

  // 9. Waiver Modal Target State
  const [waiverTarget, setWaiverTarget] = useState<{
    driverId: number
    driverName: string
    dateStr: string
    hardFailures: ConstraintInspectionFailure[]
    totalWorkedMins: number
    dutyMins: number
  } | null>(null)

  // 10. Manual Save Confirmation: Pending Updates & Snapshots
  const [pendingUpdates, setPendingUpdates] = useState<Map<string, AttendanceDayUpdatePayload>>(new Map())
  const [isSaving, setIsSaving] = useState(false)
  const rollbackSnapshotsRef = useRef<Map<string, AttendanceStatus | null>>(new Map())

  const handleSaveChanges = async () => {
    if (pendingUpdates.size === 0 || isSaving) return
    setIsSaving(true)
    const payloadItems = Array.from(pendingUpdates.values())

    try {
      await apiClient.put('/v1/admin/attendance/days', { items: payloadItems })
      setPendingUpdates(new Map())
      rollbackSnapshotsRef.current.clear()
      showToast(`Successfully saved ${payloadItems.length} attendance change(s) to database`, 'success')
      fetchAttendance()
    } catch (err: any) {
      let errorMsg = 'Failed to save attendance updates. Please try again.'
      const detail = err.response?.data?.detail
      if (typeof detail === 'string') {
        errorMsg = detail
      } else if (detail && detail.message) {
        const errDetails = detail.errors
          ?.map((e: any) => `${e.driver_name || 'Driver #' + e.driver_id} (${e.date}): ${e.error}`)
          .join('; ')
        errorMsg = `${detail.message} ${errDetails ? 'Details: ' + errDetails : ''}`
      }
      showToast(errorMsg, 'error')
    } finally {
      setIsSaving(false)
    }
  }

  const handleDiscardChanges = () => {
    if (pendingUpdates.size === 0) return

    setPendingUpdates(new Map())
    rollbackSnapshotsRef.current.clear()
    fetchAttendance()
    showToast('Unsaved attendance changes discarded', 'info')
  }

  // Helper to apply status change after validation passes or for non-present status
  const applySlotStatusChange = (
    driverId: number,
    dateStr: string,
    nextStatus: AttendanceStatus | null
  ) => {
    const key = `${driverId}_${dateStr}`
    const currentDriver = data?.items.find((d) => d.id === driverId)

    // 1. Snapshot previous status for rollback if not already snapshotted
    if (!rollbackSnapshotsRef.current.has(key)) {
      const currentStatus = currentDriver?.days[dateStr]?.status ?? null
      rollbackSnapshotsRef.current.set(key, currentStatus)
    }

    // 2. Optimistic UI update immediately
    setData((prev) => {
      if (!prev) return prev
      const nextItems = prev.items.map((drv) => {
        if (drv.id !== driverId || !drv.days[dateStr]) return drv

        const nextDays = {
          ...drv.days,
          [dateStr]: {
            ...drv.days[dateStr],
            status: nextStatus,
          },
        }

        // Recalculate counts
        let p = 0
        let a = 0
        let h = 0
        let r = 0
        Object.values(nextDays).forEach((dayObj) => {
          if (dayObj.status === 'present') p++
          else if (dayObj.status === 'absent') a++
          else if (dayObj.status === 'holiday') h++
          else if (dayObj.status === 'review') r++
        })

        return {
          ...drv,
          days: nextDays,
          summary: {
            days_worked: p,
            absent_count: a,
            holiday_count: h,
            review_count: r,
          },
        }
      })

      return { ...prev, items: nextItems }
    })

    // 3. Queue update into pending updates (confirmed on Save click)
    setPendingUpdates((prev) => {
      const next = new Map(prev)
      next.set(key, {
        driver_id: driverId,
        date: dateStr,
        status: (nextStatus ?? 'unmarked') as AttendanceStatus,
      })
      return next
    })
  }

  const handleStatusSlotClick = async (
    driverId: number,
    dateStr: string,
    nextStatus: AttendanceStatus | null
  ) => {
    if (!canEdit) return

    const currentDriver = data?.items.find((d) => d.id === driverId)

    // If attempting to mark Present, inspect constraints before allowing
    if (nextStatus === 'present') {
      try {
        const inspectRes = await apiClient.get<ConstraintInspectionResponse>(
          '/v1/admin/attendance/inspect',
          {
            params: { driver_id: driverId, date: dateStr },
          }
        )
        const inspection = inspectRes.data

        // 1. Non-waivable failures (no shift recorded, unworked holiday, etc.)
        if (inspection.non_waivable_failures && inspection.non_waivable_failures.length > 0) {
          const firstFail = inspection.non_waivable_failures[0]
          showToast(`Cannot mark Present: ${firstFail.message}`, 'error')
          return
        }

        // 2. Hard failures require administrator waiver modal
        if (inspection.hard_failures && inspection.hard_failures.length > 0) {
          setWaiverTarget({
            driverId,
            driverName: currentDriver?.name || `Driver #${driverId}`,
            dateStr,
            hardFailures: inspection.hard_failures,
            totalWorkedMins: inspection.total_worked_mins,
            dutyMins: inspection.duty_mins,
          })
          return
        }
      } catch (err: any) {
        const errorMsg =
          err.response?.data?.detail || 'Failed to inspect attendance constraints'
        showToast(errorMsg, 'error')
        return
      }
    }

    // Direct apply for passing present, or absent, holiday, review, unmarked
    applySlotStatusChange(driverId, dateStr, nextStatus)
  }

  const handleWaiverSubmit = async (
    waivers: Record<string, ConstraintWaiverItemPayload>
  ) => {
    if (!waiverTarget) return
    const { driverId, dateStr } = waiverTarget

    await apiClient.put('/v1/admin/attendance/day', {
      driver_id: driverId,
      date: dateStr,
      status: 'present',
      waivers,
    })

    showToast('Attendance marked Present with authorized waiver(s)', 'success')
    setWaiverTarget(null)
    fetchAttendance()
  }

  // 11. Excel Export Handler
  const [isExporting, setIsExporting] = useState(false)
  const handleExport = async () => {
    setIsExporting(true)
    try {
      const params: Record<string, string | number> = {
        month: selectedMonth,
      }
      if (branchId !== 'all') params.branch_id = Number(branchId)
      if (status !== 'all') params.status = status
      if (search.trim()) params.search = search.trim()

      const res = await apiClient.get('/v1/admin/attendance/export', {
        params,
        responseType: 'blob',
      })

      const blob = new Blob([res.data], {
        type: 'text/csv;charset=utf-8;',
      })
      const downloadUrl = window.URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = downloadUrl
      link.download = `attendance_${selectedMonth}_${new Date().toISOString().slice(0, 10)}.csv`
      document.body.appendChild(link)
      link.click()
      link.remove()
      window.URL.revokeObjectURL(downloadUrl)

      showToast('Monthly attendance report exported successfully', 'success')
    } catch {
      showToast('Failed to export attendance report. Please try again.', 'error')
    } finally {
      setIsExporting(false)
    }
  }

  if (!canViewAttendance) {
    return (
      <div className="flex-1 flex flex-col items-center justify-center p-8 text-center bg-slate-50 min-h-[calc(100vh-4rem)]">
        <div className="w-14 h-14 rounded-full bg-rose-100 text-rose-600 flex items-center justify-center mb-4">
          <span className="material-symbols-outlined text-[30px]">lock</span>
        </div>
        <h2 className="text-lg font-bold text-slate-800">Access Restricted</h2>
        <p className="text-xs text-slate-500 max-w-sm mt-1">
          You do not have permission to view Attendance records. Please contact your administrator to request Operations & Attendance View permissions.
        </p>
      </div>
    )
  }

  return (
    <div className="flex-1 min-h-0 flex flex-col bg-slate-50 overflow-hidden">
      {/* Filters Bar & Actions Toolbar */}
      <AttendanceFiltersBar
        canEdit={canEdit}
        canExport={canExport}
        isAllExpanded={isAllExpanded}
        onToggleExpandAll={handleToggleExpandAll}
        onExport={handleExport}
        isExporting={isExporting}
        onRefresh={fetchAttendance}
        isFetching={isFetching}
        unsavedCount={pendingUpdates.size}
        isSaving={isSaving}
        onSave={handleSaveChanges}
        onDiscard={handleDiscardChanges}
        search={search}
        status={status}
        branchId={branchId}
        selectedMonth={selectedMonth}
        branches={branches}
        onFilterChange={handleFilterChange}
      />

      {/* Backend API Error Banner */}
      {apiError && (
        <div className="mx-4 sm:mx-6 mt-3 p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-800 flex items-center justify-between shadow-xs">
          <div className="flex items-center gap-2">
            <span className="material-symbols-outlined text-[18px] text-rose-600">error</span>
            <span>{apiError}</span>
          </div>
          <button
            type="button"
            onClick={fetchAttendance}
            className="px-2.5 py-1 bg-white hover:bg-rose-100 rounded-md border border-rose-200 text-rose-700 font-semibold cursor-pointer"
          >
            Retry
          </button>
        </div>
      )}

      {/* Main Attendance Table */}
      <AttendanceTable
        drivers={driversList}
        total={data?.total || 0}
        page={page}
        limit={limit}
        totalPages={data?.total_pages || 1}
        isLoading={isLoading}
        isFetching={isFetching}
        onPageChange={(newPage) => handleFilterChange({ page: newPage })}
        onLimitChange={(newLimit) => handleFilterChange({ limit: newLimit, page: 1 })}
        expandedDriverIds={expandedDriverIds}
        onToggleExpandDriver={handleToggleExpandDriver}
        canEdit={canEdit}
        selectedDaysMap={selectedDaysMap}
        onSelectDay={handleSelectDay}
        onStatusSlotClick={handleStatusSlotClick}
        onOpenAddShift={(driver, dateStr) => setManualShiftTarget({ driver, dateStr })}
      />

      {/* Manual Shift Modal */}
      {manualShiftTarget && (
        <AddManualShiftModal
          driver={manualShiftTarget.driver}
          dateStr={manualShiftTarget.dateStr}
          onClose={() => setManualShiftTarget(null)}
          onSuccess={fetchAttendance}
        />
      )}

      {/* Attendance Constraint Waiver Modal */}
      {waiverTarget && (
        <AttendanceWaiverModal
          driverId={waiverTarget.driverId}
          driverName={waiverTarget.driverName}
          dateStr={waiverTarget.dateStr}
          hardFailures={waiverTarget.hardFailures}
          totalWorkedMins={waiverTarget.totalWorkedMins}
          dutyMins={waiverTarget.dutyMins}
          onClose={() => setWaiverTarget(null)}
          onSubmit={handleWaiverSubmit}
        />
      )}
    </div>
  )
}
