import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ErrorList } from '../../components/ErrorList'
import { Button } from '../../components/ui/Button'
import { Sheet } from '../../components/ui/Sheet'
import { SkeletonCards } from '../../components/ui/Skeleton'
import { useToast } from '../../components/ui/Toast'
import { api } from '../../lib/api'
import { dateOfTimestamp } from '../../lib/format'
import type { Question } from './types'

/** The label for one allowed answer. Government employment is a third option, not a yes/no. */
function answerLabel(t: (k: string) => string, code: string, answer: string): string {
  if (code === 'family_govt_employment') return t(`schemes.employment.${answer}`)
  return t(answer === 'yes' ? 'schemes.yes' : 'schemes.no')
}

/**
 * The self-declaration questions, asked when the farmer opens a scheme rather than at sign-up.
 *
 * Skipping is a first-class option: an unanswered question leaves the result at "more information
 * needed", which is honest, where forcing an answer out of someone who is not sure produces a
 * wrong one - and a wrong "no" here is what gets money recovered from a farmer later.
 */
export function DeclarationsSheet({ only, onClose }: { only?: string[]; onClose: () => void }) {
  const { t, i18n } = useTranslation()
  const qc = useQueryClient()
  const toast = useToast()
  const [draft, setDraft] = useState<Record<string, string>>({})

  const list = useQuery({
    queryKey: ['schemes', 'questions'],
    queryFn: () => api<{ questions: Question[] }>('/schemes/questions/'),
  })

  const save = useMutation({
    mutationFn: () => api('/schemes/declarations/', { method: 'POST', body: { answers: draft } }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['schemes'] })
      toast(t('schemes.saved'))
      onClose()
    },
  })

  const all = list.data?.questions ?? []
  const questions = only?.length ? all.filter((q) => only.includes(q.code)) : all
  const value = (q: Question) => draft[q.code] ?? q.answer ?? ''

  return (
    <Sheet open title={t('schemes.questionsTitle')} onClose={onClose}>
      <div className="space-y-4">
        <p className="muted">{t('schemes.questionsIntro')}</p>
        {list.isLoading && <SkeletonCards />}
        <ul className="space-y-5">
          {questions.map((q) => (
            <li key={q.code} className="space-y-2">
              <p className="font-semibold">{t(q.i18n_key)}</p>
              <p className="text-sm muted">{t(q.help_i18n_key)}</p>
              {/* Radio buttons, not a dropdown: every option visible, each its own 44px target. */}
              <div role="radiogroup" aria-label={t(q.i18n_key)} className="flex flex-col gap-2">
                {q.answers.map((a) => (
                  <label
                    key={a}
                    className="flex min-h-[44px] cursor-pointer items-center gap-3 rounded-xl border border-line px-3 py-2"
                  >
                    <input
                      type="radio"
                      name={q.code}
                      value={a}
                      checked={value(q) === a}
                      onChange={() => setDraft((d) => ({ ...d, [q.code]: a }))}
                      className="h-5 w-5"
                    />
                    <span>{answerLabel(t, q.code, a)}</span>
                  </label>
                ))}
              </div>
              {q.declared_at && (
                <p className="text-sm muted">
                  {t('schemes.answeredOn', { date: dateOfTimestamp(q.declared_at, i18n.language) })}
                </p>
              )}
            </li>
          ))}
        </ul>
        <ErrorList error={save.error} />
        <Button
          variant="accent"
          icon="check"
          block
          disabled={Object.keys(draft).length === 0}
          loading={save.isPending}
          onClick={() => save.mutate()}
        >
          {t('schemes.save')}
        </Button>
        <Button variant="secondary" block onClick={onClose}>
          {t('schemes.skipForNow')}
        </Button>
      </div>
    </Sheet>
  )
}
