// Layouts that differ in what is on the page, not only in how it looks.
import { useCallback, useSyncExternalStore } from 'react'

export const WIDE = '(min-width: 45rem)' // the --breakpoint-wide of index.css
export const DESK = '(min-width: 60rem)' // and --breakpoint-desk

export function useMediaQuery(query) {
  const subscribe = useCallback(
    (onChange) => {
      const list = window.matchMedia(query)
      list.addEventListener('change', onChange)
      return () => list.removeEventListener('change', onChange)
    },
    [query],
  )
  return useSyncExternalStore(subscribe, () => window.matchMedia(query).matches)
}
