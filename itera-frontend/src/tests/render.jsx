import { QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, useLocation } from 'react-router-dom'
import App from '../App'
import { createQueryClient } from '../lib/queryClient'

export function renderApp(path = '/') {
  const location = {}
  function Spy() {
    Object.assign(location, useLocation())
    return null
  }
  const client = createQueryClient()
  const user = userEvent.setup()
  const view = render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <App />
        <Spy />
      </MemoryRouter>
    </QueryClientProvider>,
  )
  return { ...view, user, location, client }
}
