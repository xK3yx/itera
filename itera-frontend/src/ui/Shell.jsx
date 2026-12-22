import TopBar from './TopBar'

export default function Shell({ children }) {
  const skip = (event) => {
    event.preventDefault()
    document.getElementById('main').focus()
  }
  return (
    <div className="flex min-h-dvh flex-col">
      <a
        href="#main"
        onClick={skip}
        className="sr-only focus:not-sr-only focus:absolute focus:top-2 focus:left-2 focus:z-20 focus:bg-surface focus:px-4 focus:py-3"
      >
        Skip to content
      </a>
      <TopBar />
      <main id="main" tabIndex={-1} className="mx-auto w-full max-w-7xl flex-1 px-4 py-7 focus:outline-none wide:px-8">
        {children}
      </main>
    </div>
  )
}
