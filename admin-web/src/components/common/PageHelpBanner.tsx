import React from 'react'

export interface PageHelpBannerProps {
  isOpen: boolean
  onClose?: () => void
  children: React.ReactNode
  className?: string
}

export function PageHelpBanner({
  isOpen,
  children,
  className = '',
}: PageHelpBannerProps) {
  if (!isOpen) return null

  return (
    <div
      className={`bg-[#f8fafc] border-b border-slate-200 px-4 sm:px-6 py-3 transition-all animate-in fade-in duration-150 z-20 ${className}`}
    >
      <div className="text-xs text-slate-600 leading-relaxed font-normal">
        {children}
      </div>
    </div>
  )
}

export interface ShowHelpButtonProps {
  isOpen: boolean
  onToggle: () => void
  className?: string
}

export function ShowHelpButton({
  isOpen,
  onToggle,
  className = '',
}: ShowHelpButtonProps) {
  return (
    <button
      type="button"
      onClick={onToggle}
      title={isOpen ? 'Hide page information' : 'Show page description and help'}
      className={`h-7.5 px-3 py-1 text-xs font-semibold rounded-lg border border-blue-600 bg-white text-blue-600 hover:bg-blue-50 transition-colors flex items-center cursor-pointer shadow-2xs shrink-0 select-none ${className}`}
    >
      {isOpen ? 'Hide Help' : 'Show Help'}
    </button>
  )
}
