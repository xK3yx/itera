// Something the learner should know: an error is announced at once, the rest politely.
export default function Notice({ tone = 'info', className = '', children, ...props }) {
  const error = tone === 'error'
  return (
    <div
      role={error ? 'alert' : 'status'}
      className={`border px-4 py-3 ${error ? 'border-red bg-due text-ink' : 'border-line bg-surface'} ${className}`}
      {...props}
    >
      {children}
    </div>
  )
}
