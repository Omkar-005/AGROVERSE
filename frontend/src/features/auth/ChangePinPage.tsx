import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { Navigate } from 'react-router-dom'
import { Button } from '../../components/ui/Button'
import { ErrorList } from '../../components/ErrorList'
import { Field } from '../../components/Field'
import { api } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import { homeFor } from '../../lib/roles'
import type { Me } from '../../lib/types'
import { AuthLayout } from './AuthLayout'
import { PinInput } from './PinInput'
import { changePinSchema, type ChangePinForm } from './schemas'

/** After an admin issued a temporary PIN the person must choose their own before anything else. */
export function ChangePinPage() {
  const { t } = useTranslation()
  const { user } = useAuth()
  const qc = useQueryClient()
  const form = useForm<ChangePinForm>({
    resolver: zodResolver(changePinSchema),
    defaultValues: { pin: '', confirmPin: '' },
  })
  const save = useMutation({
    mutationFn: ({ confirmPin: _confirm, ...v }: ChangePinForm) =>
      api<Me>('/auth/change-pin/', { method: 'POST', body: v, idempotencyKey: crypto.randomUUID() }),
    onSuccess: (me) => qc.setQueryData(['me'], me),
  })
  const { errors } = form.formState

  if (user && !user.must_change_pin) return <Navigate to={homeFor(user.role)} replace />
  return (
    <AuthLayout title={t('auth.changePinTitle')}>
      <form className="space-y-4" onSubmit={form.handleSubmit((v) => save.mutate(v))} noValidate>
        <p className="text-muted">{t('auth.changePinIntro')}</p>
        <Field label={t('auth.newPin')} hint={t('auth.pinHint')} error={errors.pin?.message} htmlFor="pin">
          <PinInput id="pin" autoComplete="new-password" {...form.register('pin')} />
        </Field>
        <Field label={t('auth.confirmPin')} error={errors.confirmPin?.message} htmlFor="confirmPin">
          <PinInput id="confirmPin" autoComplete="new-password" {...form.register('confirmPin')} />
        </Field>
        <ErrorList error={save.error} />
        <Button type="submit" variant="accent" block loading={save.isPending}>{t('auth.savePin')}</Button>
      </form>
    </AuthLayout>
  )
}
