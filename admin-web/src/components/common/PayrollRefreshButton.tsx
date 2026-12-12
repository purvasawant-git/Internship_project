import { useState } from 'react'
import { useToast } from './Toast'

interface PayrollRefreshButtonProps {
  onRefresh?: () => void
  label?: string
}

export function PayrollRefreshButton({
  onRefresh,
  label = 'Data refreshed',
}: PayrollRefreshButtonProps) {
  const { showToast } = useToast()
  const [isRefreshing, setIsRefreshing] = useState(false)

  const handleClick = () => {
    if (isRefreshing) return
    setIsRefreshing(true)
    onRefresh?.()
    window.setTimeout(() => {
      setIsRefreshing(false)
      showToast(label, 'info')
    }, 350)
  }

  return (
    <button
      type="button"
      onClick={handleClick}
      disabled={isRefreshing}
      title="Refresh page data"
      className="h-7.5 w-7.5 p-1 text-slate-600 hover:text-slate-900 bg-white hover:bg-slate-50 border border-slate-200 rounded-lg shadow-2xs transition-colors flex items-center justify-center cursor-pointer shrink-0 disabled:opacity-60"
    >
      <span
        className={`material-symbols-outlined text-[17px] ${
          isRefreshing ? 'animate-spin text-rose-600' : ''
        }`}
      >
        refresh
      </span>
    </button>
  )
}
