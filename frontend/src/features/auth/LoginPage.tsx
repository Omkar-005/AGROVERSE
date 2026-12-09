import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { ErrorList } from '../../components/ErrorList'
import { Field } from '../../components/Field'
import { api } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import type { AuthResponse } from '../../lib/types'
import { AuthLayout } from './AuthLayout'
import { loginSchema, type LoginForm } from './schemas'
import { useOtpFlow } from './useOtpFlow'

export function LoginPage() {
  const { t } = useTranslation()
  const { signIn } = useAuth()
  const { sentTo, request, reset } = useOtpFlow()
  const form = useForm<LoginForm>({
    resolver: zodResolver(loginSchema),
    defaultValues: { phone: '', otp: '' },
  })
  const login = useMutation({
    mutationFn: (v: LoginForm) =>
      api<AuthResponse>('/auth/login/', { method: 'POST', body: v, auth: false }),
    onSuccess: signIn,
  })
  const { errors } = form.formState

  async function sendCode() {
    if (await form.trigger('phone')) request.mutate(form.getValues('phone'))
  }

  return (
    <AuthLayout title={t('auth.loginTitle')}>
      <form
        className="space-y-4"
        onSubmit={form.handleSubmit((v) => login.mutate(v))}
        noValidate
      >
        <Field label={t('auth.phone')} hint={t('auth.phoneHint')} error={errors.phone?.message} htmlFor="phone">
          <input id="phone" className="input" inputMode="numeric" autoComplete="tel" readOnly={!!sentTo} {...form.register('phone')} />
        </Field>
        {!sentTo ? (
          <button type="button" className="btn w-full bg-kisanmandi" onClick={() => void sendCode()} disabled={request.isPending}>
            {t('auth.sendCode')}
          </button>
        ) : (
          <>
            <p className="text-sm text-muted">{t('auth.codeSent', { phone: sentTo })}</p>
            <p className="text-sm text-muted">{t('auth.devOtpHint')}</p>
            <Field label={t('auth.code')} error={errors.otp?.message} htmlFor="otp">
              <input id="otp" className="input" inputMode="numeric" autoComplete="one-time-code" maxLength={6} {...form.register('otp')} />
            </Field>
            <button type="submit" className="btn w-full bg-kisanmandi" disabled={login.isPending}>
              {t('auth.verifyLogin')}
            </button>
            <button type="button" className="btn btn-outline w-full" onClick={reset}>
              {t('auth.changeNumber')}
            </button>
          </>
        )}
        <ErrorList error={request.error ?? login.error} />
      </form>
      <p className="text-sm">
        {t('auth.noAccount')}{' '}
        <Link className="inline-link font-medium text-kisanmandi" to="/register">
          {t('auth.goRegister')}
        </Link>
      </p>
    </AuthLayout>
  )
}
