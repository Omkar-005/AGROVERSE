import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { ErrorList } from '../../components/ErrorList'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { SkeletonCards } from '../../components/ui/Skeleton'
import { useToast } from '../../components/ui/Toast'
import { api } from '../../lib/api'
import { useDraft } from '../../lib/draft'
import type { Page, Farm } from '../../lib/types'
import { QuestionFields } from './QuestionFields'
import type { Question } from './types'

const STEPS = ['land', 'family', 'papers'] as const

/**
 * The scheme questions, asked once on the profile in three short steps. Only facts a sourced
 * scheme rule reads are asked, and each says which scheme it helps. Answers stay in a local draft
 * until saved, so a dropped connection does not lose a half-finished step.
 */
export function ProfileSchemeQuestions() {
  const { t } = useTranslation()
  const qc = useQueryClient()
  const toast = useToast()
  const [step, setStep] = useState(0)
  const [draft, setDraft, clearDraft] = useDraft<Record<string, string>>('scheme-answers', {})

  const list = useQuery({
    queryKey: ['schemes', 'questions'],
    queryFn: () => api<{ questions: Question[] }>('/schemes/questions/'),
  })
  const farms = useQuery({ queryKey: ['farms', 1], queryFn: () => api<Page<Farm>>('/farms/?page=1') })

  const current = STEPS[step]
  const all = list.data?.questions ?? []
  const inStep = all.filter((q) => q.step === current)
  const value = (q: Question) => draft[q.code] ?? q.answer ?? ''
  const pending = Object.fromEntries(Object.entries(draft).filter(([c]) => all.some((q) => q.code === c)))

  const save = useMutation({
    mutationFn: () => api('/schemes/declarations/', { method: 'POST', body: { answers: pending } }),
    onSuccess: () => {
      clearDraft()
      void qc.invalidateQueries({ queryKey: ['schemes'] })
      toast(t('schemes.saved'))
    },
  })

  return (
    <Card className="space-y-4" data-testid="profile-scheme-questions">
      <div className="space-y-1">
        <h2 className="text-xl">{t('profile.schemeQ.title')}</h2>
        <p className="text-sm muted">{t('profile.schemeQ.intro')}</p>
      </div>

      <nav aria-label={t('profile.schemeQ.title')} className="grid grid-cols-3 gap-2">
        {STEPS.map((s, i) => (
          <button
            key={s}
            type="button"
            aria-current={i === step ? 'step' : undefined}
            onClick={() => setStep(i)}
            className={`min-h-[44px] rounded-xl border px-2 text-sm font-semibold ${
              i === step ? 'border-field bg-tint-ok' : 'border-line'
            }`}
          >
            {i + 1}. {t(`profile.schemeQ.steps.${s}`)}
          </button>
        ))}
      </nav>
      <p className="text-sm muted">{t('profile.schemeQ.stepOf', { n: step + 1, total: STEPS.length })}</p>

      {list.isLoading && <SkeletonCards />}
      {current === 'land' && (
        <div className="space-y-1 rounded-xl bg-tint-ok px-3 py-2">
          <p className="text-sm" data-testid="farm-count">
            {t('profile.schemeQ.farms', { count: farms.data?.count ?? 0 })}
          </p>
          <p className="text-sm muted">{t('profile.schemeQ.farmsWhy')}</p>
          <Link to="/farms" className="btn btn-outline w-full">
            {t('profile.schemeQ.manageFarms')}
          </Link>
        </div>
      )}
      <QuestionFields
        questions={inStep}
        value={value}
        onChange={(code, answer) => setDraft((d) => ({ ...d, [code]: answer }))}
      />
      <ErrorList error={save.error} />

      <Button
        variant="accent"
        icon="check"
        block
        disabled={Object.keys(pending).length === 0}
        loading={save.isPending}
        onClick={() => save.mutate()}
      >
        {t('profile.schemeQ.save')}
      </Button>
      <div className="grid grid-cols-2 gap-2">
        <Button variant="secondary" disabled={step === 0} onClick={() => setStep((s) => s - 1)}>
          {t('common.back')}
        </Button>
        <Button
          variant="secondary"
          disabled={step === STEPS.length - 1}
          onClick={() => setStep((s) => s + 1)}
        >
          {t('common.next')}
        </Button>
      </div>
    </Card>
  )
}
