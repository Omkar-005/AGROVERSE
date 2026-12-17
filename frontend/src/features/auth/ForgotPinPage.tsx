import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { Button } from '../../components/ui/Button'
import { ErrorList } from '../../components/ErrorList'
import { Field } from '../../components/Field'
import { api, tokenStore } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import type { AuthResponse, Me } from '../../lib/types'
import { AuthLayout } from './AuthLayout'
import { PinInput } from './PinInput'
import { resetPinSchema, type ResetPinForm } from './schemas'
import { useOtpFlow } from './useOtpFlow'

/**
 * Forgot PIN: prove the phone with a code, then choose a new PIN. The code login only mints the
 * tokens needed to call set-credentials; nobody is signed in unless the new PIN was saved.
 */
export function ForgotPinPage() {
  const { t } = useTranslation()
  const { signIn } = useAuth()
  const { sentTo, request, reset } = useOtpFlow('login')
  const form = useForm<ResetPinForm>({
    resolver: zodResolver(resetPinSchema),
    defaultValues: { phone: '', otp: '', pin: '', confirmPin: '' },
  })
  const resetPin = useMutation({
    mutationFn: async (v: ResetPinForm) => {
      const r = await api<AuthResponse>('/auth/login/', {
        method: 'POST', body: { phone: v.phone, otp: v.otp }, auth: false,
      })
      tokenStore.set({ access: r.access, refresh: r.refresh })
      try {
        const me = await api<Me>('/auth/set-credentials/', { method: 'POST', body: { pin: v.pin } })
        return { ...r, user: me }
      } catch (e) {
        tokenStore.clear()
        throw e
      }
    },
    onSuccess: signIn,
  })
  const { errors } = form.formState

  async function sendCode() {
    if (await form.trigger('phone')) request.mutate(form.getValues('phone'))
  }

  return (
    <AuthLayout title={t('auth.forgotTitle')} step={sentTo ? 2 : 1}>
      <form className="space-y-4" onSubmit={form.handleSubmit((v) => resetPin.mutate(v))} noValidate>
        <p className="text-muted">{t('auth.forgotIntro')}</p>
        <Field label={t('auth.phone')} hint={t('auth.phoneHint')} error={errors.phone?.message} htmlFor="phone">
          <input id="phone" className="input !text-2xl !tracking-wider" inputMode="numeric" autoComplete="tel" readOnly={!!sentTo} {...form.register('phone')} />
        </Field>
        {!sentTo ? (
          <Button variant="accent" block loading={request.isPending} onClick={() => void sendCode()}>{t('auth.sendCode')}</Button>
        ) : (
          <>
            <p className="rounded-[var(--radius-control)] bg-tint-info p-3">{t('auth.codeSent', { phone: sentTo })}</p>
            <Field label={t('auth.code')} error={errors.otp?.message} htmlFor="otp">
              <input id="otp" className="input !text-3xl !tracking-[0.4em] text-center" inputMode="numeric" autoComplete="one-time-code" maxLength={6} {...form.register('otp')} />
            </Field>
            <Field label={t('auth.newPin')} error={errors.pin?.message} htmlFor="pin">
              <PinInput id="pin" autoComplete="new-password" {...form.register('pin')} />
            </Field>
            <Field label={t('auth.confirmPin')} error={errors.confirmPin?.message} htmlFor="confirmPin">
              <PinInput id="confirmPin" autoComplete="new-password" {...form.register('confirmPin')} />
            </Field>
            <Button type="submit" variant="accent" block loading={resetPin.isPending}>{t('auth.resetPin')}</Button>
            <Button variant="secondary" block onClick={reset}>{t('auth.changeNumber')}</Button>
          </>
        )}
        <ErrorList error={request.error ?? resetPin.error} />
      </form>
      <p>
        <Link className="inline-link inline-flex min-h-[44px] items-center font-semibold" to="/login">{t('auth.backToSignIn')}</Link>
      </p>
    </AuthLayout>
  )
}
