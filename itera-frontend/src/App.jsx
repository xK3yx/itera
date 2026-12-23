// Routes only. The URL holds the place.
import { useQueryClient } from '@tanstack/react-query'
import { lazy, Suspense, useEffect } from 'react'
import { Link, Route, Routes, useMatch } from 'react-router-dom'
import ForgotPage from './features/auth/ForgotPage'
import SignInPage from './features/auth/SignInPage'
import SignUpPage from './features/auth/SignUpPage'
import MyPathwaysPage from './features/pathway/MyPathwaysPage'
import PathwayPage from './features/pathway/PathwayPage'
import StartPage from './features/start/StartPage'
import { useTitle } from './hooks/useTitle'
import useAuthStore from './store/authStore'
import Shell from './ui/Shell'
import WakeNotice from './ui/WakeNotice'

// Loaded when first opened: a first visit needs none of them.
const RecallPage = lazy(() => import('./features/recall/RecallPage'))
const ReviewPage = lazy(() => import('./features/recall/ReviewPage'))
const JournalPage = lazy(() => import('./features/journal/JournalPage'))
const PrintPage = lazy(() => import('./features/print/PrintPage'))
const AccountPage = lazy(() => import('./features/account/AccountPage'))

function NotHere() {
  useTitle('Not here')
  return (
    <div className="mx-auto max-w-2xl">
      <h1 className="text-3xl font-bold">Not here</h1>
      <p className="mt-2">
        There is no page at this address. <Link to="/">Start a pathway</Link>
      </p>
    </div>
  )
}

// Another learner on this device must not see the last one's answers.
function useForgetOnSignOut() {
  const queryClient = useQueryClient()
  useEffect(
    () =>
      useAuthStore.subscribe((state, previous) => {
        // A changed password brings the same learner a new token: nothing to forget then.
        if (previous.token && (!state.token || state.user?.id !== previous.user?.id)) queryClient.clear()
      }),
    [queryClient],
  )
}

export default function App() {
  useForgetOnSignOut()
  // The print view is a document: no top bar, nothing around it.
  if (useMatch('/p/:pid/print')) {
    return (
      <>
        <Suspense fallback={null}>
          <Routes>
            <Route path="/p/:pid/print" element={<PrintPage />} />
          </Routes>
        </Suspense>
        <WakeNotice />
      </>
    )
  }
  return (
    <Shell>
      <Suspense
        fallback={
          <p role="status" className="text-muted">
            Opening…
          </p>
        }
      >
        <Routes>
          <Route path="/signin" element={<SignInPage />} />
          <Route path="/signup" element={<SignUpPage />} />
          <Route path="/forgot" element={<ForgotPage />} />
          <Route path="/account" element={<AccountPage />} />
          <Route path="/" element={<StartPage />} />
          <Route path="/p/:pid" element={<PathwayPage />} />
          <Route path="/p/:pid/step/:n" element={<PathwayPage />} />
          <Route path="/p/:pid/step/:n/recall" element={<RecallPage />} />
          <Route path="/pathways" element={<MyPathwaysPage />} />
          <Route path="/review" element={<ReviewPage />} />
          <Route path="/journal" element={<JournalPage />} />
          <Route path="*" element={<NotHere />} />
        </Routes>
      </Suspense>
    </Shell>
  )
}
