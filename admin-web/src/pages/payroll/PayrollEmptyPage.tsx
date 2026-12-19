import { useState } from 'react'
import { ShowHelpButton, PageHelpBanner } from '../../components/common/PageHelpBanner'
import { PayrollRefreshButton } from '../../components/common/PayrollRefreshButton'
import { PayrollSuperAdminFilters } from '../../components/payroll/PayrollSuperAdminFilters'

interface PayrollEmptyPageProps {
  title: string
  subCategory: string
  description?: string
}

export default function PayrollEmptyPage({
  title,
  subCategory,
  description = 'No active records or pending transactions found for this period.',
}: PayrollEmptyPageProps) {
  const [showHelp, setShowHelp] = useState(false)
  const [selectedBranch, setSelectedBranch] = useState('All Branches')
  const [selectedCategory, setSelectedCategory] = useState('All Categories')
  const [search, setSearch] = useState('')

  return (
    <div className="flex-1 flex flex-col min-h-[calc(100vh-3.75rem)] bg-white">
      {/* ── Top Bar ── */}
      <div className="shrink-0 bg-white border-b border-slate-200 px-3 sm:px-6 py-2.5 shadow-2xs z-30 flex items-center justify-between">
        <div className="flex items-center gap-1.5 text-[13px] select-none">
          <span className="font-medium text-slate-500">Payroll</span>
          <span className="text-slate-300">/</span>
          <span className="font-medium text-slate-500">{subCategory}</span>
          <span className="text-slate-300">/</span>
          <span className="font-semibold text-slate-900 text-[17px]">{title}</span>
        </div>

        <div className="flex items-center gap-2">
          <PayrollRefreshButton label={`${title} refreshed`} />
          <ShowHelpButton isOpen={showHelp} onToggle={() => setShowHelp((prev) => !prev)} />
        </div>
      </div>

      {/* Page Help Description */}
      <PageHelpBanner isOpen={showHelp}>
        On the <strong className="font-semibold text-slate-800">{title}</strong> page ({subCategory}), monitor real-time audit logs, batch processing reports, and ledger status. {description}
      </PageHelpBanner>

      {/* Super Admin Branch & Category Filters */}
      <PayrollSuperAdminFilters
        selectedBranch={selectedBranch}
        onBranchChange={setSelectedBranch}
        selectedCategory={selectedCategory}
        onCategoryChange={setSelectedCategory}
        search={search}
        onSearchChange={setSearch}
        searchPlaceholder={`Search ${title.toLowerCase()} records...`}
      />

      {/* ── Empty State ── */}
      <div className="flex-1 flex flex-col items-center justify-center p-6 text-center">
        <div className="w-14 h-14 rounded-2xl bg-slate-100 flex items-center justify-center text-slate-400 mb-3 shadow-2xs">
          <span className="material-symbols-outlined text-[28px]">folder_open</span>
        </div>
        <h3 className="text-sm font-bold text-slate-800">{title}</h3>
        <p className="text-xs text-slate-400 max-w-sm mt-1">{description}</p>
        {(selectedBranch !== 'All Branches' || selectedCategory !== 'All Categories' || search) && (
          <p className="text-[11px] text-blue-600 mt-2 font-medium">
            Filtering by: {selectedBranch !== 'All Branches' ? selectedBranch : ''} {selectedCategory !== 'All Categories' ? `(${selectedCategory})` : ''} {search ? `matching "${search}"` : ''}
          </p>
        )}
      </div>
    </div>
  )
}
