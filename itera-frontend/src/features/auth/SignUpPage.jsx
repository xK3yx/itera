import { apiBase } from '../../lib/wake'
import useAuthStore from '../../store/authStore'
import AuthForm from './AuthForm'

const FIELDS = [
  { name: 'email', label: 'Email', type: 'email', autoComplete: 'email' },
  { name: 'username', label: 'Username', autoComplete: 'username' },
  {
    name: 'password',
    label: 'Password',
    type: 'password',
    autoComplete: 'new-password',
    hint: (
      <>
        At least 8 characters, at most 72 bytes.{' '}
        <span className="block">Itera can't reset passwords, so keep yours somewhere safe.</span>
      </>
    ),
  },
]

const HOSTED_NOTE =
  'This is a free hosted copy. Your account, pathways and notes are stored online, and text you send to the AI goes to Groq.'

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
      note={apiBase() ? HOSTED_NOTE : null}
      other={{ question: 'Already have an account?', label: 'Sign in', to: '/signin' }}
    />
  )
}
