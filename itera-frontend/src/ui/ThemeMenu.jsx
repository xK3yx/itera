// An icon button that opens Device, Light and Dark.
import { useEffect, useRef, useState } from 'react'
import { getTheme, setTheme } from '../lib/theme'
import { CheckIcon, ThemeIcon } from './icons'

const CHOICES = [
  ['device', 'Device'],
  ['light', 'Light'],
  ['dark', 'Dark'],
]

export default function ThemeMenu() {
  const [choice, setChoice] = useState(getTheme)
  const [open, setOpen] = useState(false)
  const button = useRef(null)
  const menu = useRef(null)

  const items = () => [...menu.current.querySelectorAll('[role=menuitemradio]')]

  useEffect(() => {
    if (open) menu.current.querySelector('[aria-checked=true]').focus()
  }, [open])

  const close = () => {
    setOpen(false)
    button.current.focus()
  }

  const pick = (value) => {
    setChoice(value)
    setTheme(value)
    close()
  }

  const onKeyDown = (event) => {
    if (!open) return
    if (event.key === 'Escape') {
      event.stopPropagation() // the phone menu stays open
      close()
      return
    }
    const all = items()
    const at = all.indexOf(document.activeElement)
    const to = { ArrowDown: at + 1, ArrowUp: at - 1, Home: 0, End: all.length - 1 }[event.key]
    if (to === undefined) return
    event.preventDefault()
    all[(to + all.length) % all.length].focus()
  }

  // Tab or a click elsewhere takes focus out, and the menu goes with it.
  const onBlur = (event) => {
    if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false)
  }

  return (
    <div className="relative" onKeyDown={onKeyDown} onBlur={onBlur}>
      <button
        ref={button}
        type="button"
        aria-label="Theme"
        aria-haspopup="menu"
        aria-expanded={open}
        title="Theme"
        onClick={() => (open ? close() : setOpen(true))}
        className="flex size-11 items-center justify-center border border-rail-line text-on-rail hover:bg-rail-hover"
      >
        <ThemeIcon />
      </button>
      {open && (
        <div ref={menu} role="menu" aria-label="Theme" className="right-0 z-10 mt-1 min-w-36 border border-line bg-surface py-1 wide:absolute">
          {CHOICES.map(([value, label]) => (
            <button
              key={value}
              type="button"
              role="menuitemradio"
              aria-checked={choice === value}
              tabIndex={-1}
              onClick={() => pick(value)}
              className="flex min-h-11 w-full items-center justify-between gap-4 px-4 text-left text-sm text-ink hover:bg-tab aria-checked:font-bold"
            >
              {label}
              {choice === value && <CheckIcon />}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
