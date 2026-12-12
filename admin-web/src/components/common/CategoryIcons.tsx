export function RideCategoryIcon({ className = 'w-4 h-4 text-slate-500' }: { className?: string }) {
  return (
    <svg
      className={className}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.2"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <rect x="9" y="3" width="6" height="5" rx="1.5" />
      <rect x="3" y="16" width="6" height="5" rx="1.5" />
      <rect x="15" y="16" width="6" height="5" rx="1.5" />
      <path d="M12 8v4" />
      <path d="M6 16v-2a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v2" />
    </svg>
  )
}

export function BranchCategoryIcon({ className = 'w-4 h-4 text-slate-500' }: { className?: string }) {
  return (
    <svg
      className={className}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M3 21h18" />
      <path d="M6 21V7l7-3.5v17.5" />
      <path d="M13 11l6 3v7" />
      <circle cx="9.5" cy="8.5" r="0.85" fill="currentColor" stroke="none" />
      <circle cx="9.5" cy="12" r="0.85" fill="currentColor" stroke="none" />
      <circle cx="9.5" cy="15.5" r="0.85" fill="currentColor" stroke="none" />
      <circle cx="9.5" cy="19" r="0.85" fill="currentColor" stroke="none" />
    </svg>
  )
}
