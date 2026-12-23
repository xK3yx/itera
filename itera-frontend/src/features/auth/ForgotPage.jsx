import useAuthStore from '../../store/authStore'
import AuthForm from './AuthForm'
import { PASSWORD_RULE } from './rules'

const FIELDS = [
  { name: 'email', label: 'Email', type: 'email', autoComplete: 'email' },
  {
    name: 'code',
    label: 'Recovery code',
    autoComplete: 'off',
    autoCapitalize: 'characters',
    spellCheck: false,
    maxLength: 100,
    hint: 'The 20 characters you saved. Capitals, spaces and dashes don’t matter.',
  },
  { name: 'password', label: 'New password', type: 'password', autoComplete: 'new-password', hint: PASSWORD_RULE },
]

export default function ForgotPage() {
  const resetPassword = useAuthStore((s) => s.resetPassword)
  return (
    <AuthForm
      forRecall="Set a new password"
      title="Reset your password"
      intro="Without your recovery code, the password can't be reset. Itera sends no reset emails."
      fields={FIELDS}
      action={({ email, code, password }) => resetPassword(email, code, password)}
      replaced
      submit="Set new password"
      busyLabel="Setting your password…"
      other={{ question: 'Remembered it?', label: 'Sign in', to: '/signin' }}
    />
  )
}
