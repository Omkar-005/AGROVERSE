import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { Button, LinkButton } from '../../components/ui/Button'
import { ErrorList } from '../../components/ErrorList'
import { Field } from '../../components/Field'
import { api, errorCode } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import type { AuthResponse, Me, RoleOption } from '../../lib/types'
import { AuthLayout } from './AuthLayout'
import { PinInput } from './PinInput'
import { registerSchema, type RegisterForm } from './schemas'
import { useOtpFlow } from './useOtpFlow'

export function RegisterPage() {
  const { t, i18n } = useTranslation()
  const qc = useQueryClient()
  const { signIn } = useAuth()
  const { sentTo, request, reset } = useOtpFlow('register')
  const roles = useQuery({
    queryKey: ['roles'],
    queryFn: () => api<RoleOption[]>('/roles/', { auth: false }),
    staleTime: Infinity,
  })
  const form = useForm<RegisterForm>({
    resolver: zodResolver(registerSchema),
    defaultValues: { phone: '', otp: '', name: '', role: 'farmer', username: '', pin: '', confirmPin: '' },
  })
  // The <select> has no options until /roles/ answers, so the browser shows the first option
  // while the form still holds the default. Re-apply the default once the options exist.
  useEffect(() => {
    if (roles.data) form.setValue('role', 'farmer')
  }, [roles.data, form])
  const register = useMutation({
    mutationFn: ({ confirmPin: _confirm, ...v }: RegisterForm) =>
      api<AuthResponse>('/auth/register/', { method: 'POST', body: v, auth: false }),
    onSuccess: (r) => {
      signIn(r)
      // A new account starts as 'en' on the server. Keep the language the person chose on this
      // screen (Marathi is the primary one), otherwise sign-in would switch it back.
      const chosen = i18n.resolvedLanguage as Me['preferred_language']
      if (chosen && chosen !== r.user.preferred_language) {
        void api<Me>('/auth/me/', { method: 'PATCH', body: { preferred_language: chosen } }).then((me) =>
          qc.setQueryData(['me'], me),
        )
      }
    },
  })
  const { errors } = form.formState

  async function sendCode() {
    if (await form.trigger(['phone', 'name', 'role', 'username', 'pin', 'confirmPin'])) request.mutate(form.getValues('phone'))
  }

  return (
    <AuthLayout title={t('auth.registerTitle')} step={sentTo ? 2 : 1}>
      <form className="space-y-4" onSubmit={form.handleSubmit((v) => register.mutate(v))} noValidate>
        <Field label={t('auth.name')} error={errors.name?.message} htmlFor="name">
          <input id="name" className="input" autoComplete="name" readOnly={!!sentTo} {...form.register('name')} />
        </Field>
        {roles.isError && (
          <div role="alert" className="space-y-2 rounded-[var(--radius-control)] bg-tint-err p-3 text-sm font-semibold text-chilli">
            <p>{t('auth.rolesLoadFailed')}</p>
            <Button variant="secondary" block loading={roles.isFetching} onClick={() => void roles.refetch()}>{t('common.retry')}</Button>
          </div>
        )}
        <Field label={t('auth.role')} error={errors.role?.message} htmlFor="role">
          <select id="role" className="input" disabled={!roles.data?.length} {...form.register('role')}>
            {(roles.data ?? []).map((r) => (
              <option key={r.code} value={r.code}>
                {t(`roles.${r.code}`)}
              </option>
            ))}
          </select>
        </Field>
        <Field label={t('auth.username')} hint={t('auth.usernameHint')} error={errors.username?.message} htmlFor="username">
          <input id="username" className="input" autoComplete="username" autoCapitalize="none" autoCorrect="off" spellCheck={false} readOnly={!!sentTo} {...form.register('username')} />
        </Field>
        <Field label={t('auth.pin')} hint={t('auth.pinHint')} error={errors.pin?.message} htmlFor="pin">
          <PinInput id="pin" autoComplete="new-password" readOnly={!!sentTo} {...form.register('pin')} />
        </Field>
        <Field label={t('auth.confirmPin')} error={errors.confirmPin?.message} htmlFor="confirmPin">
          <PinInput id="confirmPin" autoComplete="new-password" readOnly={!!sentTo} {...form.register('confirmPin')} />
        </Field>
        <Field label={t('auth.phone')} hint={t('auth.phoneHint')} error={errors.phone?.message} htmlFor="phone">
          <input id="phone" className="input !text-2xl !tracking-wider" inputMode="numeric" autoComplete="tel" readOnly={!!sentTo} {...form.register('phone')} />
        </Field>
        {!sentTo ? (
          <Button variant="accent" block loading={request.isPending} onClick={() => void sendCode()}>{t('auth.sendCode')}</Button>
        ) : (
          <>
            <p className="rounded-[var(--radius-control)] bg-tint-info p-3">{t('auth.codeSent', { phone: sentTo })}</p>
            <p className="text-sm text-muted">{t('auth.devOtpHint')}</p>
            <Field label={t('auth.code')} error={errors.otp?.message} htmlFor="otp">
              <input id="otp" className="input !text-3xl !tracking-[0.4em] text-center" inputMode="numeric" autoComplete="one-time-code" maxLength={6} {...form.register('otp')} />
            </Field>
            <Button type="submit" variant="accent" block loading={register.isPending}>{t('auth.verifyRegister')}</Button>
            <Button variant="secondary" block onClick={reset}>{t('auth.changeNumber')}</Button>
          </>
        )}
        <ErrorList error={request.error ?? register.error} />
        {errorCode(request.error)?.code === 'phone_registered' && (
          <LinkButton to="/login" variant="accent" block>{t('auth.goLogin')}</LinkButton>
        )}
      </form>
      <p>
        {t('auth.haveAccount')}{' '}
        <Link className="inline-link inline-flex min-h-[44px] items-center font-semibold" to="/login">
          {t('auth.goLogin')}
        </Link>
      </p>
    </AuthLayout>
  )
}
