import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { z } from 'zod'
import { DemoBadge } from '../../components/DemoBadge'
import { ErrorList } from '../../components/ErrorList'
import { Field } from '../../components/Field'
import { Pager } from '../../components/Pager'
import { api } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import type { Fpo, Membership, Page } from '../../lib/types'
import { usernameSchema } from '../auth/schemas'

const registerSchema = z.object({
  name: z.string().trim().min(1, 'validation.required'),
  registration_number: z.string().trim().min(1, 'validation.required'),
})
const inviteSchema = z.object({ farmer_username: usernameSchema })

export function consentState(m: Membership): 'granted' | 'pending' | 'revoked' {
  if (m.consent_granted) return 'granted'
  return m.consent_revoked_at ? 'revoked' : 'pending'
}

function RegisterFpo() {
  const { t } = useTranslation()
  const qc = useQueryClient()
  const form = useForm<z.infer<typeof registerSchema>>({
    resolver: zodResolver(registerSchema),
    defaultValues: { name: '', registration_number: '' },
  })
  const create = useMutation({
    mutationFn: (v: z.infer<typeof registerSchema>) => api<Fpo>('/fpos/', { method: 'POST', body: v }),
    onSuccess: () => {
      // /auth/me/ carries fpo_ids, which decides what this page shows.
      void qc.invalidateQueries({ queryKey: ['me'] })
      void qc.invalidateQueries({ queryKey: ['fpo'] })
    },
  })
  const { errors } = form.formState
  return (
    <section className="card max-w-xl space-y-4">
      <h2 className="text-xl font-semibold">{t('fpo.registerTitle')}</h2>
      <form className="space-y-4" onSubmit={form.handleSubmit((v) => create.mutate(v))} noValidate>
        <Field label={t('fpo.fpoName')} error={errors.name?.message} htmlFor="fpo-name">
          <input id="fpo-name" className="input" {...form.register('name')} />
        </Field>
        <Field label={t('fpo.regNo')} error={errors.registration_number?.message} htmlFor="fpo-reg">
          <input id="fpo-reg" className="input" {...form.register('registration_number')} />
        </Field>
        <button className="btn" disabled={create.isPending}>{t('fpo.register')}</button>
        <ErrorList error={create.error} />
      </form>
    </section>
  )
}

function Members() {
  const { t } = useTranslation()
  const qc = useQueryClient()
  const [page, setPage] = useState(1)
  const members = useQuery({
    queryKey: ['memberships', page],
    queryFn: () => api<Page<Membership>>(`/memberships/?page=${page}`),
    placeholderData: (prev) => prev,
  })
  const form = useForm<z.infer<typeof inviteSchema>>({
    resolver: zodResolver(inviteSchema),
    defaultValues: { farmer_username: '' },
  })
  const invite = useMutation({
    mutationFn: (v: z.infer<typeof inviteSchema>) => api<Membership>('/memberships/', { method: 'POST', body: v }),
    onSuccess: () => {
      form.reset()
      void qc.invalidateQueries({ queryKey: ['memberships'] })
    },
  })
  const { errors } = form.formState
  const rows = members.data?.results ?? []

  return (
    <section className="space-y-4">
      <h3 className="text-lg font-semibold">{t('fpo.members')}</h3>
      <form className="card flex flex-col gap-3 sm:flex-row sm:items-end" onSubmit={form.handleSubmit((v) => invite.mutate(v))} noValidate>
        <div className="flex-1">
          <Field label={t('fpo.inviteUsername')} error={errors.farmer_username?.message} htmlFor="inv-username">
            <input id="inv-username" className="input" autoCapitalize="none" autoCorrect="off" spellCheck={false} {...form.register('farmer_username')} />
          </Field>
        </div>
        <button className="btn" disabled={invite.isPending}>{t('fpo.invite')}</button>
      </form>
      {invite.isSuccess && <p role="status" className="text-sm text-kisanmandi">{t('fpo.invited')}</p>}
      <ErrorList error={invite.error ?? members.error} />
      {members.isSuccess && rows.length === 0 && <p className="text-muted">{t('fpo.noMembers')}</p>}
      <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        {rows.map((m) => (
          <li key={m.id} className="card space-y-1">
            <p className="font-semibold">
              {m.farmer_name}
              <DemoBadge show={m.is_demo_data} />
            </p>
            <p className="text-sm">{t(`memberships.${consentState(m)}`)}</p>
            {m.consent_granted && <p className="text-sm text-muted">{t(`memberships.scopeLabel.${m.scope}`)}</p>}
          </li>
        ))}
      </ul>
      <Pager page={page} data={members.data} onChange={setPage} />
    </section>
  )
}

export function FpoPage() {
  const { t } = useTranslation()
  const { user } = useAuth()
  const fpo = useQuery({
    queryKey: ['fpo'],
    queryFn: () => api<Page<Fpo>>('/fpos/'),
    enabled: !!user?.fpo_ids.length,
  })
  if (!user?.fpo_ids.length) return <RegisterFpo />
  if (fpo.isLoading) return <p>{t('common.loading')}</p>
  const f = fpo.data?.results[0]
  return (
    <div className="space-y-6">
      <ErrorList error={fpo.error} />
      {f && (
        <section className="card">
          <h2 className="text-xl font-semibold">
            {f.name}
            <DemoBadge show={f.is_demo_data} />
          </h2>
          <p className="text-sm text-muted">{t('fpo.regNo')}: {f.registration_number}</p>
        </section>
      )}
      <Members />
    </div>
  )
}
