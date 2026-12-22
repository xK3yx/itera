// Routes only. The URL holds the place.
import { Route, Routes } from 'react-router-dom'
import Shell from './ui/Shell'

// Screens of later sessions.
function NotBuiltYet({ title }) {
  return (
    <>
      <h1 className="text-3xl font-bold">{title}</h1>
      <p className="mt-2 text-muted">This screen isn't built yet.</p>
    </>
  )
}

export default function App() {
  return (
    <Shell>
      <Routes>
        <Route path="/pathways" element={<NotBuiltYet title="Pathways" />} />
        <Route path="/review" element={<NotBuiltYet title="Review box" />} />
        <Route path="/journal" element={<NotBuiltYet title="Journal" />} />
        <Route path="*" element={<NotBuiltYet title="Not here" />} />
      </Routes>
    </Shell>
  )
}
