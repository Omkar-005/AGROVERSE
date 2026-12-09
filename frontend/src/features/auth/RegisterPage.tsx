import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQuery } from '@tanstack/react-query'
import { useEffect } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { ErrorList } from '../../components/ErrorList'
import { Field } from '../../components/Field'
import { api } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import type { AuthResponse, RoleOption } from '../../lib/types'
import { AuthLayout } from './AuthLayout'
import { registerSchema, type RegisterForm } from './schemas'
import { useOtpFlow } from './useOtpFlow'

export function RegisterPage() {
  const { t } = useTranslation()
  const { signIn } = useAuth()
  const { sentTo, request, reset } = useOtpFlow()
  const roles = useQuery({
    queryKey: ['roles'],
    queryFn: () => api<RoleOption[]>('/roles/', { auth: false }),
    staleTime: Infinity,
  })
  const form = useForm<RegisterForm>({
    resolver: zodResolver(registerSchema),
    defaultValues: { phone: '', otp: '', name: '', role: 'farmer' },
  })
  // The <select> has no options until /roles/ answers, so the browser shows the first option
  // while the form still holds the default. Re-apply the default once the options exist.
  useEffect(() => {
    if (roles.data) form.setValue('role', 'farmer')
  }, [roles.data, form])
  const register = useMutation({
    mutationFn: (v: RegisterForm) =>
      api<AuthResponse>('/auth/register/', { method: 'POST', body: v, auth: false }),
    onSuccess: signIn,
  })
  const { errors } = form.formState

  async function sendCode() {
    if (await form.trigger(['phone', 'name', 'role'])) request.mutate(form.getValues('phone'))
  }

  return (
    <AuthLayout title={t('auth.registerTitle')}>
      <form className="space-y-4" onSubmit={form.handleSubmit((v) => register.mutate(v))} noValidate>
        <Field label={t('auth.name')} error={errors.name?.message} htmlFor="name">
          <input id="name" className="input" autoComplete="name" readOnly={!!sentTo} {...form.register('name')} />
        </Field>
        <Field label={t('auth.role')} error={errors.role?.message} htmlFor="role">
          <select id="role" className="input" {...form.register('role')}>
            {(roles.data ?? []).map((r) => (
              <option key={r.code} value={r.code}>
                {t(`roles.${r.code}`)}
              </option>
            ))}
          </select>
        </Field>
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
            <button type="submit" className="btn w-full bg-kisanmandi" disabled={register.isPending}>
              {t('auth.verifyRegister')}
            </button>
            <button type="button" className="btn btn-outline w-full" onClick={reset}>
              {t('auth.changeNumber')}
            </button>
          </>
        )}
        <ErrorList error={request.error ?? register.error} />
      </form>
      <p className="text-sm">
        {t('auth.haveAccount')}{' '}
        <Link className="inline-link font-medium text-kisanmandi" to="/login">
          {t('auth.goLogin')}
        </Link>
      </p>
    </AuthLayout>
  )
}
