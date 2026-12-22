// Course sites and catalogues open beside Itera, and say so to screen readers.
export default function ExternalLink({ children, ...props }) {
  return (
    <a target="_blank" rel="noreferrer" {...props}>
      {children}
      <span className="sr-only"> (opens in a new tab)</span>
    </a>
  )
}
