import { useEffect } from 'react'

// The browser tab's name, most particular part first. null leaves it to whoever else is on screen.
export function useTitle(...parts) {
  const title = parts[0] === null ? null : [...parts.filter(Boolean), 'Itera'].join(' · ')
  useEffect(() => {
    if (title) document.title = title
  }, [title])
}
