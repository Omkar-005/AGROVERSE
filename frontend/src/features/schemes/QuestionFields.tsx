import { useTranslation } from 'react-i18next'
import { dateOfTimestamp } from '../../lib/format'
import type { Question } from './types'

/** The answer a farmer gives to say "I don't know". The server clears any earlier answer. */
export const DONT_KNOW = 'unknown'

/** The label for one allowed answer. Government employment is a third option, not a yes/no. */
function answerLabel(t: (k: string) => string, code: string, answer: string): string {
  if (answer === DONT_KNOW) return t('schemes.dontKnow')
  if (code === 'family_govt_employment') return t(`schemes.employment.${answer}`)
  return t(answer === 'yes' ? 'schemes.yes' : 'schemes.no')
}

/**
 * One block per question: the words, the one-line reason it is asked, and every answer as a 44px
 * radio row. "I don't know" is always the last option, so nobody is pushed into guessing - a wrong
 * "no" here is what gets money recovered from a farmer later.
 */
export function QuestionFields({
  questions,
  value,
  onChange,
}: {
  questions: Question[]
  value: (q: Question) => string
  onChange: (code: string, answer: string) => void
}) {
  const { t, i18n } = useTranslation()
  const names = (q: Question) => q.used_by.map((s) => t(s.name_i18n_key)).join(', ')
  return (
    <ul className="space-y-5">
      {questions.map((q) => (
        <li key={q.code} className="space-y-2">
          <p className="font-semibold">{t(q.i18n_key)}</p>
          <p className="text-sm muted">{t(q.help_i18n_key)}</p>
          {q.used_by.length > 0 && (
            <p className="text-sm" data-testid={`why-${q.code}`}>
              {t('schemes.whyAsked', { schemes: names(q) })}
            </p>
          )}
          {/* Radio buttons, not a dropdown: every option visible, each its own 44px target. */}
          <div role="radiogroup" aria-label={t(q.i18n_key)} className="flex flex-col gap-2">
            {[...q.answers, DONT_KNOW].map((a) => (
              <label
                key={a}
                className="flex min-h-[44px] cursor-pointer items-center gap-3 rounded-xl border border-line px-3 py-2"
              >
                <input
                  type="radio"
                  name={q.code}
                  value={a}
                  checked={value(q) === a}
                  onChange={() => onChange(q.code, a)}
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
  )
}
