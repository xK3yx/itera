import { Link } from 'react-router-dom'

const BASE =
  'inline-flex min-h-11 items-center justify-center gap-2 border px-4.5 py-2.5 text-center text-sm font-bold no-underline transition-colors disabled:opacity-60'

const VARIANTS = {
  primary: 'border-action bg-action text-on-fill hover:border-action-hover hover:bg-action-hover hover:text-on-fill',
  recall: 'border-recall bg-recall text-on-fill hover:border-recall-hover hover:bg-recall-hover hover:text-on-fill',
  outline: 'border-field bg-surface text-ink hover:bg-tab hover:text-ink',
}

// A link when it goes somewhere (`to`), a button when it does something.
export default function Button({ variant = 'primary', to, className = '', type = 'button', ...props }) {
  const classes = `${BASE} ${VARIANTS[variant]} ${className}`
  return to ? <Link to={to} className={classes} {...props} /> : <button type={type} className={classes} {...props} />
}
