import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { Button } from '../../components/ui/Button'
import { ErrorList } from '../../components/ErrorList'
import { Field } from '../../components/Field'
import { api } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import { useDraft } from '../../lib/draft'
import type { AuthResponse, Me, RoleOption } from '../../lib/types'
import { AuthLayout } from './AuthLayout'
import { PinInput } from './PinInput'
import { registerSchema, type RegisterForm } from './schemas'

/** Create an account: name, role, username and PIN. No phone number and no SMS. */
export function RegisterPage() {
  const { t, i18n } = useTranslation()
  const qc = useQueryClient()
  const { signIn } = useAuth()
  // Everything except the PIN is kept as a draft, so a dropped connection loses nothing.
  const [draft, setDraft] = useDraft('register', { name: '', username: '', role: 'farmer' })
  const roles = useQuery({
    queryKey: ['roles'],
    queryFn: () => api<RoleOption[]>('/roles/', { auth: false }),
    staleTime: Infinity,
  })
  const form = useForm<RegisterForm>({
    resolver: zodResolver(registerSchema),
    defaultValues: { name: draft.name, role: draft.role, username: draft.username, pin: '', confirmPin: '' },
  })
  // The <select> has no options until /roles/ answers, so the browser shows the first option
  // while the form still holds the default. Re-apply the stored choice once the options exist.
  useEffect(() => {
    if (roles.data) form.setValue('role', draft.role || 'farmer')
    // eslint-disable-next-line react-hooks/exhaustive-deps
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
  const keep = (field: 'name' | 'username' | 'role') =>
    form.register(field, {
      onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
        setDraft({ ...draft, [field]: e.target.value }),
    })

  return (
    <AuthLayout title={t('auth.registerTitle')}>
      <form className="space-y-4" onSubmit={form.handleSubmit((v) => register.mutate(v))} noValidate>
        <Field label={t('auth.name')} error={errors.name?.message} htmlFor="name">
          <input id="name" className="input" autoComplete="name" {...keep('name')} />
        </Field>
        {roles.isError && (
          <div role="alert" className="space-y-2 rounded-[var(--radius-control)] bg-tint-err p-3 text-sm font-semibold text-chilli">
            <p>{t('auth.rolesLoadFailed')}</p>
            <Button variant="secondary" block loading={roles.isFetching} onClick={() => void roles.refetch()}>{t('common.retry')}</Button>
          </div>
        )}
        <Field label={t('auth.role')} error={errors.role?.message} htmlFor="role">
          <select id="role" className="input" disabled={!roles.data?.length} {...keep('role')}>
            {(roles.data ?? []).map((r) => (
              <option key={r.code} value={r.code}>
                {t(`roles.${r.code}`)}
              </option>
            ))}
          </select>
        </Field>
        <Field label={t('auth.username')} hint={t('auth.usernameHint')} error={errors.username?.message} htmlFor="username">
          <input id="username" className="input" autoComplete="username" autoCapitalize="none" autoCorrect="off" spellCheck={false} {...keep('username')} />
        </Field>
        <Field label={t('auth.pin')} hint={t('auth.pinHint')} error={errors.pin?.message} htmlFor="pin">
          <PinInput id="pin" autoComplete="new-password" {...form.register('pin')} />
        </Field>
        <Field label={t('auth.confirmPin')} error={errors.confirmPin?.message} htmlFor="confirmPin">
          <PinInput id="confirmPin" autoComplete="new-password" {...form.register('confirmPin')} />
        </Field>
        <ErrorList error={register.error} />
        <Button type="submit" variant="accent" block loading={register.isPending}>{t('auth.verifyRegister')}</Button>
      </form>
      <p>
        {t('auth.haveAccount')}{' '}
        <Link className="inline-flex min-h-[48px] items-center font-semibold text-field underline" to="/login">
          {t('auth.goLogin')}
        </Link>
      </p>
    </AuthLayout>
  )
}
