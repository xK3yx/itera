import { QueryClient } from '@tanstack/react-query'

// One retry: after a 401 the token is gone, so a public page loads the second time.
export const createQueryClient = () =>
  new QueryClient({
    defaultOptions: {
      queries: {
        retry: (failures, error) => failures < 1 && ![403, 404, 422].includes(error.status),
        staleTime: 30_000,
      },
    },
  })
