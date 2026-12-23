import { apiBase } from '../../lib/wake'
import useAuthStore from '../../store/authStore'
import AuthForm from './AuthForm'
import { PASSWORD_RULE } from './rules'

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
        {PASSWORD_RULE}{' '}
        <span className="block">If you forget it, the recovery code you get next lets you set a new one.</span>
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
