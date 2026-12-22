import { QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import '@fontsource/karla/400.css'
import '@fontsource/karla/500.css'
import '@fontsource/karla/700.css'
import '@fontsource/courier-prime/400.css'
import '@fontsource/courier-prime/700.css'
import './index.css'
import App from './App.jsx'
import { createQueryClient } from './lib/queryClient'
import { initTheme } from './lib/theme'
import useAuthStore from './store/authStore'

initTheme()
const queryClient = createQueryClient()
// Another learner on this device must not see the last one's answers.
useAuthStore.subscribe((state, previous) => {
  if (previous.token && state.token !== previous.token) queryClient.clear()
})

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
)
