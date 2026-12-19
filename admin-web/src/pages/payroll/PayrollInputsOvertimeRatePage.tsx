import { useState, useMemo } from 'react'
import { STEADY_DRIVERS } from '../../data/payrollData'
import { useToast } from '../../components/common/Toast'
import { ShowHelpButton, PageHelpBanner } from '../../components/common/PageHelpBanner'
import { PayrollRefreshButton } from '../../components/common/PayrollRefreshButton'
import { EditableNumberCell } from '../../components/common/EditableNumberCell'
import { PayrollSuperAdminFilters } from '../../components/payroll/PayrollSuperAdminFilters'

export interface OvertimeRateRecord {
  empCode: string
  name: string
  branch: string
  category: string
  workingTenure: string
  overtimeRate: number
}

function formatTenureFromDoj(doj: string): string {
  const parts = doj.split('/')
  if (parts.length !== 3) return '1 Yr 0 Mos'
  const day = parseInt(parts[0], 10)
  const month = parseInt(parts[1], 10) - 1
  const year = parseInt(parts[2], 10)
  const start = new Date(year, month, day)
  const now = new Date(2026, 11, 1) // Dec 2026
  let months = (now.getFullYear() - start.getFullYear()) * 12 + (now.getMonth() - start.getMonth())
  if (months < 0) months = 0
  const yrs = Math.floor(months / 12)
  const mos = months % 12
  return `${yrs} ${yrs === 1 ? 'Yr' : 'Yrs'} ${mos} ${mos === 1 ? 'Mo' : 'Mos'}`
}

export default function PayrollInputsOvertimeRatePage() {
  const { showToast } = useToast()
  const [showHelp, setShowHelp] = useState(false)
  const [search, setSearch] = useState('')
  const [selectedBranch, setSelectedBranch] = useState('All Branches')
  const [selectedCategory, setSelectedCategory] = useState('All Categories')

  const [records, setRecords] = useState<OvertimeRateRecord[]>(() =>
    STEADY_DRIVERS.map((d, idx) => ({
      empCode: d.empCode,
      name: d.name,
      branch: d.branch,
      category: d.category,
      workingTenure: formatTenureFromDoj(d.doj),
      overtimeRate: [135, 160, 120, 145][idx % 4],
    }))
  )

  const filteredRecords = useMemo(() => {
    const q = search.trim().toLowerCase()
    return records.filter((r) => {
      if (selectedBranch !== 'All Branches' && r.branch.toLowerCase() !== selectedBranch.toLowerCase()) {
        return false
      }
      if (selectedCategory !== 'All Categories' && r.category.toLowerCase() !== selectedCategory.toLowerCase()) {
        return false
      }
      if (q) {
        return (
          r.name.toLowerCase().includes(q) ||
          r.empCode.toLowerCase().includes(q) ||
          r.workingTenure.toLowerCase().includes(q)
        )
      }
      return true
    })
  }, [records, search, selectedBranch, selectedCategory])

  const handleUpdateRate = (empCode: string, nextRate: number) => {
    setRecords((prev) =>
      prev.map((r) => (r.empCode === empCode ? { ...r, overtimeRate: nextRate } : r))
    )
    showToast(`Updated Over Time Rate to ₹${nextRate}/hr`, 'success')
  }

  return (
    <div className="flex-1 flex flex-col min-h-[calc(100vh-3.75rem)] bg-white">
      {/* ── Top Bar ── */}
      <div className="shrink-0 bg-white border-b border-slate-200 px-3 sm:px-6 py-2.5 shadow-2xs z-30 flex items-center justify-between">
        <div className="flex items-center gap-1.5 text-[13px] select-none">
          <span className="font-medium text-slate-500">Payroll</span>
          <span className="text-slate-300">/</span>
          <span className="font-medium text-slate-500">Payroll Inputs</span>
          <span className="text-slate-300">/</span>
          <span className="font-semibold text-slate-900 text-[17px]">Overtime Rate</span>
        </div>

        <div className="flex items-center gap-3">
          <div className="text-[12px] text-slate-500">
            Showing <strong>{filteredRecords.length}</strong> drivers
          </div>
          <PayrollRefreshButton label="Overtime rates refreshed" />
          <ShowHelpButton isOpen={showHelp} onToggle={() => setShowHelp((prev) => !prev)} />
        </div>
      </div>

      {/* Page Help Description */}
      <PageHelpBanner isOpen={showHelp} onClose={() => setShowHelp(false)}>
        On the <strong className="font-semibold text-slate-800">Overtime Rate</strong> page, review and configure hourly overtime compensation rates for each chauffeur based on their working years and months of service. <strong className="text-slate-800">Double-click any Over Time Rate value to update it directly</strong>.
      </PageHelpBanner>

      {/* Super Admin Branch & Category Filters */}
      <PayrollSuperAdminFilters
        selectedBranch={selectedBranch}
        onBranchChange={setSelectedBranch}
        selectedCategory={selectedCategory}
        onCategoryChange={setSelectedCategory}
        search={search}
        onSearchChange={setSearch}
        searchPlaceholder="Search driver ID, name, tenure..."
      />

      {/* ── Table Layout: #, Driver ID, Name, Working Years/Months, Over Time Rate ── */}
      <div className="flex-1 flex flex-col bg-white overflow-hidden">
        <div className="flex-1 overflow-auto">
          <table className="w-full text-left border-collapse min-w-[780px]">
            <thead>
              <tr className="bg-[#eef2f6] border-b border-slate-300 text-xs font-semibold text-slate-700 select-none sticky top-0 z-20">
                <th className="bg-[#eef2f6] py-3 px-4 w-16 text-center text-slate-600 border-r border-slate-300/80">
                  #
                </th>
                <th className="bg-[#eef2f6] py-3 px-4 w-36 border-r border-slate-300/80">
                  Driver ID
                </th>
                <th className="bg-[#eef2f6] py-3 px-4 border-r border-slate-300/80">
                  Name
                </th>
                <th className="bg-[#eef2f6] py-3 px-4 w-48 border-r border-slate-300/80">
                  Working Years/Months
                </th>
                <th className="bg-[#eef2f6] py-3 px-4 text-right w-44">
                  Over Time Rate
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-xs">
              {filteredRecords.map((r, idx) => (
                <tr key={r.empCode} className="hover:bg-slate-50/80 transition-colors">
                  <td className="py-3.5 px-4 text-center text-slate-500 border-r border-slate-100">
                    {idx + 1}
                  </td>
                  <td className="py-3.5 px-4 font-bold text-slate-800 border-r border-slate-100">
                    {r.empCode}
                  </td>
                  <td className="py-3.5 px-4 font-semibold text-slate-900 border-r border-slate-100">
                    {r.name}
                  </td>
                  <td className="py-3.5 px-4 text-slate-700 border-r border-slate-100">
                    {r.workingTenure}
                  </td>
                  <EditableNumberCell
                    value={r.overtimeRate}
                    onSave={(nextRate) => handleUpdateRate(r.empCode, nextRate)}
                    prefix="₹"
                    suffix="/hr"
                    title="Double-click to edit Over Time Rate"
                  />
                </tr>
              ))}

              {filteredRecords.length === 0 && (
                <tr>
                  <td colSpan={5} className="py-12 text-center text-slate-400 text-xs">
                    No drivers found matching the selected filters.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
