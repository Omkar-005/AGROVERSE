import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { ErrorList } from '../../components/ErrorList'
import { Field } from '../../components/Field'
import { Button } from '../../components/ui/Button'
import { api } from '../../lib/api'
import { resetPinSchema, type ResetPinForm } from '../auth/schemas'

interface ResetResult {
  username: string
  temporary_pin: string
}

/**
 * A person who forgot their PIN asks an admin. The admin enters the username and gets a one-time
 * temporary PIN to pass on; the person must choose their own at the next sign-in. The PIN is shown
 * only here, only once, and is gone when the admin leaves or resets another account.
 */
export function PinResetPage() {
  const { t } = useTranslation()
  const form = useForm<ResetPinForm>({
    resolver: zodResolver(resetPinSchema),
    defaultValues: { username: '' },
  })
  const reset = useMutation({
    mutationFn: (v: ResetPinForm) =>
      api<ResetResult>('/auth/reset-pin/', { method: 'POST', body: v }),
    onSuccess: () => form.reset(),
  })
  const { errors } = form.formState

  return (
    <section className="card max-w-xl space-y-4">
      <h1 className="page-title">{t('admin.resetTitle')}</h1>
      <p className="text-muted">{t('admin.resetIntro')}</p>
      <form className="space-y-4" onSubmit={form.handleSubmit((v) => reset.mutate(v))} noValidate>
        <Field label={t('auth.username')} error={errors.username?.message} htmlFor="reset-username">
          <input
            id="reset-username" className="input" autoCapitalize="none" autoCorrect="off"
            spellCheck={false} {...form.register('username')}
          />
        </Field>
        <Button type="submit" variant="accent" block loading={reset.isPending}>{t('admin.resetButton')}</Button>
      </form>
      <ErrorList error={reset.error} />
      {reset.data && (
        <div role="status" className="space-y-2 rounded-[var(--radius-control)] bg-tint-info p-4">
          <p>{t('admin.resetDone', { username: reset.data.username })}</p>
          <p className="text-4xl font-semibold tracking-[0.3em]" data-testid="temporary-pin">
            {reset.data.temporary_pin}
          </p>
          <p className="text-sm text-muted">{t('admin.resetNote')}</p>
        </div>
      )}
    </section>
  )
}
