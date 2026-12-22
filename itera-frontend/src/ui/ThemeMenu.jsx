import { useState } from 'react'
import { getTheme, setTheme } from '../lib/theme'

export default function ThemeMenu() {
  const [choice, setChoice] = useState(getTheme)
  return (
    <select
      aria-label="Theme"
      value={choice}
      onChange={(event) => {
        setChoice(event.target.value)
        setTheme(event.target.value)
      }}
      className="min-h-11 border border-rail-line bg-rail px-2 text-sm text-on-rail"
    >
      <option value="device">Device theme</option>
      <option value="light">Light theme</option>
      <option value="dark">Dark theme</option>
    </select>
  )
}
