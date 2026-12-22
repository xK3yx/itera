// Dates as the learner reads them, in their own time zone.
export function endOfToday(now = new Date()) {
  const end = new Date(now)
  end.setHours(23, 59, 59, 999)
  return end.toISOString()
}

const format = (date, options) => new Intl.DateTimeFormat('en-GB', options).format(date)

export function dayLabel(iso, now = new Date()) {
  const date = new Date(iso)
  const tomorrow = new Date(now)
  tomorrow.setDate(now.getDate() + 1)
  if (date.toDateString() === now.toDateString()) return 'Today'
  if (date.toDateString() === tomorrow.toDateString()) return 'Tomorrow'
  return format(date, {
    day: 'numeric',
    month: 'long',
    ...(date.getFullYear() !== now.getFullYear() && { year: 'numeric' }),
  })
}

// Mid-sentence: "today", "tomorrow" or "on 25 December".
export function onDay(iso, now = new Date()) {
  const label = dayLabel(iso, now)
  return label === 'Today' || label === 'Tomorrow' ? label.toLowerCase() : `on ${label}`
}

export const monthLabel = (iso) => format(new Date(iso), { month: 'long', year: 'numeric' })

export const hoursLabel = (hours) => `about ${Math.round(hours * 10) / 10} h`

export const dateLabel = (iso) => format(new Date(iso), { day: 'numeric', month: 'long', year: 'numeric' })
