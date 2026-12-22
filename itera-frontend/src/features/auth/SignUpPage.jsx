import useAuthStore from '../../store/authStore'
import AuthForm from './AuthForm'

const FIELDS = [
  { name: 'email', label: 'Email', type: 'email', autoComplete: 'email' },
  { name: 'username', label: 'Username', autoComplete: 'username' },
  { name: 'password', label: 'Password', type: 'password', autoComplete: 'new-password', hint: 'At least 8 characters, at most 72 bytes.' },
]

export default function SignUpPage() {
  const signUp = useAuthStore((s) => s.signUp)
  return (
    <AuthForm
      forRecall="Create an account"
      title="Create your account"
      fields={FIELDS}
      action={({ email, username, password }) => signUp(email, username, password)}
      submit="Create account"
      busyLabel="Creating your account…"
      other={{ question: 'Already have an account?', label: 'Sign in', to: '/signin' }}
    />
  )
}
