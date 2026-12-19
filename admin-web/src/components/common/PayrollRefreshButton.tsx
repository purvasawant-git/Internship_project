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
      className="h-9 w-9 p-1 text-slate-600 hover:text-slate-900 bg-white hover:bg-slate-50 border border-slate-300 rounded-[6px] transition-colors flex items-center justify-center cursor-pointer shrink-0 disabled:opacity-60"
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
