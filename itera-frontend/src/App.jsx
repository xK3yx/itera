// Routes only. The URL holds the place.
import { useQueryClient } from '@tanstack/react-query'
import { lazy, Suspense, useEffect } from 'react'
import { Route, Routes } from 'react-router-dom'
import SignInPage from './features/auth/SignInPage'
import SignUpPage from './features/auth/SignUpPage'
import MyPathwaysPage from './features/pathway/MyPathwaysPage'
import PathwayPage from './features/pathway/PathwayPage'
import StartPage from './features/start/StartPage'
import useAuthStore from './store/authStore'
import Shell from './ui/Shell'

// Loaded when first opened: a first visit needs none of them.
const RecallPage = lazy(() => import('./features/recall/RecallPage'))
const ReviewPage = lazy(() => import('./features/recall/ReviewPage'))
const JournalPage = lazy(() => import('./features/journal/JournalPage'))

// Screens of later sessions.
function NotBuiltYet({ title }) {
  return (
    <>
      <h1 className="text-3xl font-bold">{title}</h1>
      <p className="mt-2 text-muted">This screen isn't built yet.</p>
    </>
  )
}

// Another learner on this device must not see the last one's answers.
function useForgetOnSignOut() {
  const queryClient = useQueryClient()
  useEffect(
    () =>
      useAuthStore.subscribe((state, previous) => {
        if (previous.token && state.token !== previous.token) queryClient.clear()
      }),
    [queryClient],
  )
}

export default function App() {
  useForgetOnSignOut()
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
          <Route path="/" element={<StartPage />} />
          <Route path="/p/:pid" element={<PathwayPage />} />
          <Route path="/p/:pid/step/:n" element={<PathwayPage />} />
          <Route path="/p/:pid/step/:n/recall" element={<RecallPage />} />
          <Route path="/p/:pid/print" element={<NotBuiltYet title="Print" />} />
          <Route path="/pathways" element={<MyPathwaysPage />} />
          <Route path="/review" element={<ReviewPage />} />
          <Route path="/journal" element={<JournalPage />} />
          <Route path="*" element={<NotBuiltYet title="Not here" />} />
        </Routes>
      </Suspense>
    </Shell>
  )
}
