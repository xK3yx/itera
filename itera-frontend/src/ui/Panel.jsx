// A plain surface. Ruled lines and the red rule belong to cards only.
export default function Panel({ as: Tag = 'section', className = '', ...props }) {
  return <Tag className={`border border-line bg-surface p-5 ${className}`} {...props} />
}
