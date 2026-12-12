import { useState } from 'react'

interface EditableNumberCellProps {
  value: number
  onSave: (nextValue: number) => void
  prefix?: string
  suffix?: string
  align?: 'left' | 'center' | 'right'
  title?: string
  className?: string
  allowDecimal?: boolean
}

export function EditableNumberCell({
  value,
  onSave,
  prefix = '',
  suffix = '',
  align = 'right',
  title = 'Double-click to edit value',
  className = '',
  allowDecimal = false,
}: EditableNumberCellProps) {
  const [isEditing, setIsEditing] = useState(false)
  const [draft, setDraft] = useState('')

  const handleStart = () => {
    setDraft(String(value))
    setIsEditing(true)
  }

  const handleCommit = () => {
    const parsed = Number(draft)
    const next = Number.isFinite(parsed)
      ? Math.max(0, allowDecimal ? parsed : Math.round(parsed))
      : 0
    setIsEditing(false)
    if (next !== value) {
      onSave(next)
    }
  }

  const alignClass =
    align === 'center' ? 'text-center' : align === 'left' ? 'text-left' : 'text-right'

  return (
    <td
      onDoubleClick={handleStart}
      title={title}
      className={`py-3.5 px-4 ${alignClass} cursor-text select-none ${className}`}
    >
      {isEditing ? (
        <input
          type="text"
          autoFocus
          value={draft}
          onChange={(e) =>
            setDraft(
              allowDecimal
                ? e.target.value.replace(/[^0-9.]/g, '')
                : e.target.value.replace(/[^0-9]/g, '')
            )
          }
          onBlur={handleCommit}
          onKeyDown={(e) => {
            if (e.key === 'Enter') handleCommit()
            if (e.key === 'Escape') setIsEditing(false)
          }}
          className={`w-full ${alignClass} text-xs text-slate-800 bg-transparent p-0 m-0 border-0 border-b border-slate-400 outline-none focus:outline-none focus:ring-0`}
        />
      ) : (
        <span className="inline-block border-b border-slate-300 pb-0.5 text-slate-800">
          {prefix}
          {value.toLocaleString('en-IN')}
          {suffix}
        </span>
      )}
    </td>
  )
}
