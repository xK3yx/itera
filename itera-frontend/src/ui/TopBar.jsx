import { useEffect, useRef, useState } from 'react'
import { Link, NavLink, useLocation, useNavigate } from 'react-router-dom'
import { useDueCount } from '../hooks/useProgress'
import useAuthStore from '../store/authStore'
import ThemeMenu from './ThemeMenu'

const BAR_LINK = 'flex min-h-11 items-center text-sm no-underline'
const navClass = ({ isActive }) =>
  `${BAR_LINK} ${isActive ? 'font-bold text-on-rail hover:text-on-rail' : 'text-on-rail-muted hover:text-on-rail'}`
const BAR_BUTTON = 'min-h-11 border border-rail-line px-3.5 text-sm text-on-rail no-underline hover:bg-rail-hover hover:text-on-rail'

function AccountMenu({ user }) {
  const signOut = useAuthStore((s) => s.signOut)
  const [open, setOpen] = useState(false)
  const navigate = useNavigate()
  // Screens hold on to the learner's words and ticks, so leave them: the next person starts clean.
  const leave = async () => {
    await navigate('/')
    signOut()
  }
  return (
    <div className="relative">
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className={`${BAR_BUTTON} max-w-48 truncate`}>
        {user.username}
      </button>
      {open && (
        <div className="right-0 z-10 mt-1 min-w-40 border border-line bg-surface wide:absolute">
          <Link
            to="/account"
            onClick={() => setOpen(false)}
            className="flex min-h-11 items-center px-4 text-sm text-ink no-underline hover:bg-tab hover:text-ink"
          >
            Account
          </Link>
          <button type="button" onClick={leave} className="min-h-11 w-full px-4 text-left text-sm text-ink hover:bg-tab">
            Sign out
          </button>
        </div>
      )}
    </div>
  )
}

export default function TopBar({ guide, guideRef, inert }) {
  const user = useAuthStore((s) => (s.token ? s.user : null))
  const due = useDueCount()
  const { pathname, search } = useLocation()
  const [open, setOpen] = useState(false) // the phone menu
  const toggle = useRef(null)
  const signingIn = ['/signin', '/signup', '/forgot'].includes(pathname)
  const next = signingIn ? search : `?next=${encodeURIComponent(pathname + search)}`

  useEffect(() => {
    if (!open) return
    const close = (event) => {
      if (event.key !== 'Escape') return
      setOpen(false)
      toggle.current.focus()
    }
    document.addEventListener('keydown', close)
    return () => document.removeEventListener('keydown', close)
  }, [open])

  // A link in the phone menu closes it.
  const closeOnLink = (event) => event.target.closest('a') && setOpen(false)

  return (
    <header inert={inert} className="rail bg-rail text-on-rail">
      <div className="flex flex-wrap items-center gap-x-8 px-4 wide:min-h-15 wide:flex-nowrap wide:px-8">
        <Link to="/" className="flex min-h-15 items-center text-[1.375rem] font-bold tracking-[-0.01em] text-on-rail no-underline hover:text-on-rail">
          Itera
        </Link>
        <button
          ref={toggle}
          type="button"
          aria-expanded={open}
          aria-controls="top-menu"
          onClick={() => setOpen(!open)}
          className={`${BAR_BUTTON} ml-auto wide:hidden`}
        >
          Menu
        </button>
        <div
          id="top-menu"
          onClick={closeOnLink}
          className={`${open ? 'flex' : 'hidden'} w-full flex-col gap-2 pb-4 wide:flex wide:w-auto wide:flex-1 wide:flex-row wide:items-center wide:justify-between wide:gap-6 wide:pb-0`}
        >
          <nav aria-label="Main" className="flex flex-col wide:flex-row wide:gap-5.5">
            <NavLink to="/pathways" className={navClass}>
              Pathways
            </NavLink>
            <NavLink to="/journal" className={navClass}>
              Journal
            </NavLink>
            <NavLink to="/review" className={navClass} aria-label={due ? `Review box, ${due} due` : undefined}>
              {due ? (
                <>
                  Review box
                  <span className="ml-1.5 bg-on-rail px-1.5 font-mono text-[0.8125rem] font-bold text-rail">{due} due</span>
                </>
              ) : (
                'Review box'
              )}
            </NavLink>
          </nav>
          <div className="flex flex-col items-start gap-2 wide:flex-row wide:items-center wide:gap-3">
            {guide && (
              <button
                ref={guideRef}
                type="button"
                aria-haspopup="dialog"
                aria-expanded={guide.open}
                onClick={guide.onOpen}
                className={BAR_BUTTON}
              >
                Ask the guide
              </button>
            )}
            <ThemeMenu />
            {user ? (
              <AccountMenu user={user} />
            ) : (
              <Link to={`/signin${next}`} className={`${BAR_BUTTON} flex items-center`}>
                Sign in
              </Link>
            )}
          </div>
        </div>
      </div>
    </header>
  )
}
