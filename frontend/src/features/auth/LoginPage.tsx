import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { Button } from '../../components/ui/Button'
import { ErrorList } from '../../components/ErrorList'
import { Field } from '../../components/Field'
import { api } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import { useDraft } from '../../lib/draft'
import type { AuthResponse } from '../../lib/types'
import { AuthLayout } from './AuthLayout'
import { DemoPicker } from './DemoPicker'
import { PinInput } from './PinInput'
import { pinLoginSchema, type PinLoginForm } from './schemas'

/** Daily sign-in: a username and a 6 digit PIN. No phone number and no SMS here. */
export function LoginPage() {
  const { t } = useTranslation()
  const { signIn } = useAuth()
  // Only the username is remembered between visits. The PIN is never written to storage.
  const [draft, setDraft] = useDraft('login', { username: '' })
  const form = useForm<PinLoginForm>({
    resolver: zodResolver(pinLoginSchema),
    defaultValues: { username: draft.username, pin: '' },
  })
  const login = useMutation({
    mutationFn: (v: PinLoginForm) =>
      api<AuthResponse>('/auth/pin-login/', { method: 'POST', body: v, auth: false }),
    onSuccess: signIn,
  })
  const { errors } = form.formState
  const username = form.register('username', {
    onChange: (e: React.ChangeEvent<HTMLInputElement>) => setDraft({ username: e.target.value }),
  })

  return (
    <AuthLayout title={t('auth.loginTitle')}>
      <form className="space-y-4" onSubmit={form.handleSubmit((v) => login.mutate(v))} noValidate>
        <DemoPicker onPick={(u, pin) => { form.setValue('username', u); form.setValue('pin', pin) }} />
        <Field label={t('auth.username')} error={errors.username?.message} htmlFor="username">
          <input
            id="username" className="input" autoComplete="username" autoCapitalize="none"
            autoCorrect="off" spellCheck={false} {...username}
          />
        </Field>
        <Field label={t('auth.pin')} error={errors.pin?.message} htmlFor="pin">
          <PinInput id="pin" autoComplete="current-password" {...form.register('pin')} />
        </Field>
        <ErrorList error={login.error} />
        <Button type="submit" variant="accent" block loading={login.isPending}>{t('auth.signInButton')}</Button>
        <p className="text-sm text-muted">{t('auth.forgotPinHelp')}</p>
      </form>
      <p>
        {t('auth.noAccount')}{' '}
        <Link className="inline-flex min-h-[48px] items-center font-semibold text-field underline" to="/register">{t('auth.goRegister')}</Link>
      </p>
    </AuthLayout>
  )
}
