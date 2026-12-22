// Only the sign-in lives here. The server keeps everything else.
import { create } from 'zustand'
import { createJSONStorage, persist } from 'zustand/middleware'

// A blocked or full localStorage must never break signing in for the visit.
const safeStorage = {
  getItem: (key) => {
    try {
      return localStorage.getItem(key)
    } catch {
      return null
    }
  },
  setItem: (key, value) => {
    try {
      localStorage.setItem(key, value)
    } catch {
      // not remembered on this device
    }
  },
  removeItem: (key) => {
    try {
      localStorage.removeItem(key)
    } catch {
      // nothing to remove
    }
  },
}

const useAuthStore = create(
  persist(
    (set) => ({
      user: null,
      token: null,
      signOut: () => set({ user: null, token: null }),
    }),
    {
      name: 'itera-auth', // the old app's key, so current sessions survive
      storage: createJSONStorage(() => safeStorage),
      partialize: ({ user, token }) => ({ user, token }),
    },
  ),
)

export default useAuthStore
