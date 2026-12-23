import useAuthStore from '../../store/authStore'
import AuthForm from './AuthForm'

const FIELDS = [
  { name: 'email', label: 'Email', type: 'email', autoComplete: 'email' },
  { name: 'password', label: 'Password', type: 'password', autoComplete: 'current-password' },
]

export default function SignInPage() {
  const signIn = useAuthStore((s) => s.signIn)
  return (
    <AuthForm
      forRecall="Sign in"
      title="Sign in"
      fields={FIELDS}
      action={({ email, password }) => signIn(email, password)}
      submit="Sign in"
      busyLabel="Signing in…"
      help={{ label: 'Forgot your password?', to: '/forgot' }}
      other={{ question: 'New here?', label: 'Create an account', to: '/signup' }}
    />
  )
}
