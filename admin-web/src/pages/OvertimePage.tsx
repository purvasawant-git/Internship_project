import { useCallback, useEffect, useState } from 'react'
import { apiClient } from '../api/client'
import { useToast } from '../components/common/Toast'
import { TablePagination } from '../components/common/TablePagination'
import { useScopedBranchesAndCategories } from '../hooks/useScopedBranchesAndCategories'

interface OvertimeRow {
  id: number
  driver_id: number
  driver_name: string
  mobile: string
  branch_id: number | null
  branch_name: string | null
  ride_category: string | null
  date: string
  status: string
  duty_hours_worked: number
  overtime_hours: number
  allowance_amount: number
}

export default function OvertimePage() {
  const { showToast } = useToast()
  const {
    branches,
    filteredCategories,
    selectedBranch,
    setSelectedBranch,
    selectedCategory,
    setSelectedCategory,
    isBranchLocked,
    isCategoryLocked,
  } = useScopedBranchesAndCategories()

  const [rows, setRows] = useState<OvertimeRow[]>([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [search, setSearch] = useState('')
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(25)

  const fetchOvertime = useCallback(async () => {
    setLoading(true)
    try {
      const params: Record<string, string | number> = { page, page_size: pageSize }
      if (search.trim()) params.search = search.trim()
      if (selectedBranch !== 'All') params.branch_id = Number(selectedBranch)
      const res = await apiClient.get('/v1/admin/attendance/overtime', { params })
      let items: OvertimeRow[] = res.data?.items || []
      if (selectedCategory !== 'All') {
        const catObj = filteredCategories.find((c) => String(c.id) === selectedCategory)
        if (catObj) {
          items = items.filter((r) => r.ride_category === catObj.name)
        }
      }
      setRows(items)
      setTotal(res.data?.total || items.length)
    } catch {
      showToast('Failed to load overtime records.', 'error')
      setRows([])
    } finally {
      setLoading(false)
    }
  }, [page, pageSize, search, selectedBranch, selectedCategory, filteredCategories, showToast])

  useEffect(() => {
    fetchOvertime()
  }, [fetchOvertime])

  const handleExport = async () => {
    try {
      const params: Record<string, string | number> = {}
      if (search.trim()) params.search = search.trim()
      if (selectedBranch !== 'All') params.branch_id = Number(selectedBranch)
      const res = await apiClient.get('/v1/admin/attendance/overtime/export', { params, responseType: 'blob' })
      const url = URL.createObjectURL(res.data)
      const a = document.createElement('a')
      a.href = url
      a.download = `overtime_${new Date().toISOString().slice(0, 10)}.csv`
      a.click()
      URL.revokeObjectURL(url)
    } catch {
      showToast('Failed to export overtime CSV.', 'error')
    }
  }

  return (
    <div className="flex-1 flex flex-col min-h-[calc(100vh-3.75rem)] bg-slate-50">
      {/* Top Bar */}
      <div className="shrink-0 bg-white border-b border-slate-200 px-4 sm:px-6 py-2.5 flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="text-[12px] text-slate-500">
            Chauffeur Management / Attendance / <strong className="text-slate-900">Overtime</strong>
          </div>
          <h1 className="text-[18px] font-bold text-slate-900 mt-0.5">Overtime Records ({total})</h1>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={handleExport}
            className="h-9 px-3.5 text-[13px] font-medium bg-white text-slate-600 hover:text-slate-900 border border-slate-200 rounded-[6px] hover:bg-slate-50 cursor-pointer flex items-center gap-1.5"
          >
            <span className="material-symbols-outlined text-[15px]">download</span>
            <span>Export</span>
          </button>
          <button
            type="button"
            onClick={fetchOvertime}
            className="h-9 px-3.5 text-[13px] font-medium bg-white text-slate-600 hover:text-slate-900 border border-slate-200 rounded-[6px] hover:bg-slate-50 cursor-pointer flex items-center gap-1.5"
          >
            <span className={`material-symbols-outlined text-[15px] ${loading ? 'animate-spin' : ''}`}>refresh</span>
            <span>Refresh</span>
          </button>
        </div>
      </div>

      {/* Filter Bar: Search | Branch (first) | Ride Category (second) */}
      <div className="bg-white border-b border-slate-200 px-4 sm:px-6 py-3 flex flex-wrap items-center gap-3">
        <input
          type="text"
          value={search}
          onChange={(e) => { setSearch(e.target.value); setPage(1) }}
          placeholder="Search driver name or mobile..."
          className="h-9 px-3 text-[13px] bg-white border border-slate-300 rounded-[6px] w-64 focus:outline-none focus:ring-1 focus:ring-slate-900"
        />
        <select
          value={selectedBranch}
          disabled={isBranchLocked}
          onChange={(e) => { setSelectedBranch(e.target.value); setPage(1) }}
          title="Filter by Branch"
          className="h-9 px-3 text-[13px] bg-white border border-slate-300 rounded-[6px] focus:outline-none focus:ring-1 focus:ring-slate-900 disabled:bg-slate-100 disabled:text-slate-500"
        >
          {!isBranchLocked && <option value="All">All Branches</option>}
          {branches.map((b) => (
            <option key={b.id} value={String(b.id)}>{b.name}</option>
          ))}
        </select>
        <select
          value={selectedCategory}
          disabled={isCategoryLocked}
          onChange={(e) => { setSelectedCategory(e.target.value); setPage(1) }}
          title="Filter by Ride Category"
          className="h-9 px-3 text-[13px] bg-white border border-slate-300 rounded-[6px] focus:outline-none focus:ring-1 focus:ring-slate-900 disabled:bg-slate-100 disabled:text-slate-500"
        >
          {!isCategoryLocked && <option value="All">All Categories</option>}
          {filteredCategories.map((c) => (
            <option key={c.id} value={String(c.id)}>{c.name}</option>
          ))}
        </select>
      </div>

      {/* Full-width End-to-End Table (no card wrapper) */}
      <div className="flex-1 bg-white flex flex-col">
        <div className="flex-1 overflow-x-auto">
          <table className="w-full text-left border-collapse min-w-[800px]">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-100/90 text-[12px] font-semibold text-slate-700">
                <th title="Chauffeur name and mobile number" className="px-4 py-2.5">Driver</th>
                <th title="Assigned depot / branch" className="px-4 py-2.5 border-l border-slate-200/80">Branch</th>
                <th title="Assigned ride category" className="px-4 py-2.5 border-l border-slate-200/80">Category</th>
                <th title="Duty date" className="px-4 py-2.5 border-l border-slate-200/80">Date</th>
                <th title="Total worked hours for the shift" className="px-4 py-2.5 border-l border-slate-200/80">Duty Hrs</th>
                <th title="Extra hours worked beyond standard duty hours" className="px-4 py-2.5 border-l border-slate-200/80">Overtime Hrs</th>
                <th title="Overtime allowance amount" className="px-4 py-2.5 border-l border-slate-200/80">Allowance</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-[13px]">
              {loading ? (
                <tr><td colSpan={7} className="px-4 py-10 text-center text-slate-400">Loading overtime records...</td></tr>
              ) : rows.length === 0 ? (
                <tr><td colSpan={7} className="px-4 py-10 text-center text-slate-400">No overtime records found.</td></tr>
              ) : (
                rows.map((r) => (
                  <tr key={r.id} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3 font-semibold text-slate-900">{r.driver_name} <span className="text-slate-400 font-normal">({r.mobile})</span></td>
                    <td className="px-4 py-3 text-slate-600 border-l border-slate-100">{r.branch_name || '—'}</td>
                    <td className="px-4 py-3 text-slate-600 border-l border-slate-100">{r.ride_category || '—'}</td>
                    <td className="px-4 py-3 font-mono text-slate-700 border-l border-slate-100">{r.date}</td>
                    <td className="px-4 py-3 font-mono text-slate-700 border-l border-slate-100">{r.duty_hours_worked.toFixed(2)}h</td>
                    <td className="px-4 py-3 font-mono font-semibold text-amber-700 border-l border-slate-100">+{r.overtime_hours.toFixed(2)}h</td>
                    <td className="px-4 py-3 font-mono text-slate-700 border-l border-slate-100">₹{r.allowance_amount.toFixed(2)}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
        <TablePagination
          page={page}
          pageSize={pageSize}
          total={total}
          itemLabel="overtime records"
          onPageChange={setPage}
          onPageSizeChange={(s) => { setPageSize(s); setPage(1) }}
        />
      </div>
    </div>
  )
}
