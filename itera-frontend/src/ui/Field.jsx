import { useId } from 'react'

// A labelled input, with its hint and error tied to it.
export default function Field({ label, hint, error, as: Control = 'input', className = '', ...props }) {
  const id = useId()
  const describedBy = [hint && `${id}-hint`, error && `${id}-error`].filter(Boolean).join(' ') || undefined
  return (
    <div className={className}>
      <label htmlFor={id} className="mb-1 block text-sm font-bold">
        {label}
      </label>
      <Control
        id={id}
        aria-describedby={describedBy}
        aria-invalid={error ? true : undefined}
        className="block min-h-11 w-full border border-field bg-surface px-3 py-2 text-base text-ink aria-invalid:border-red-ink"
        {...props}
      />
      {hint && (
        <p id={`${id}-hint`} className="mt-1 text-[0.8125rem] text-muted">
          {hint}
        </p>
      )}
      {error && (
        <p id={`${id}-error`} className="mt-1 text-[0.8125rem] font-bold text-red-ink">
          {error}
        </p>
      )}
    </div>
  )
}
