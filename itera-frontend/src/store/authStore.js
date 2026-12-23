// Only the sign-in lives here. The server keeps everything else.
import { create } from 'zustand'
import { createJSONStorage, persist } from 'zustand/middleware'
import { api } from '../lib/api'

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

// Every way in answers with a token and the user. A recovery code, when there is one, is handed
// back to the screen and kept nowhere.
const enter = async (set, path, body) => {
  const { access_token, user, recovery_code } = await api(path, { method: 'POST', body })
  set({ token: access_token, user })
  return recovery_code
}

const useAuthStore = create(
  persist(
    (set) => ({
      user: null,
      token: null,
      signIn: (email, password) => enter(set, '/api/v1/auth/login', { email, password }),
      signUp: (email, username, password) => enter(set, '/api/v1/auth/register', { email, username, password }),
      resetPassword: (email, code, password) => enter(set, '/api/v1/auth/reset', { email, code, password }),
      // Answers with the sign-in that replaces this one.
      changePassword: (current_password, password) => enter(set, '/api/v1/auth/password', { current_password, password }),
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
