import { useTranslation } from 'react-i18next'

export const GRADES = ['A', 'B', 'C'] as const

/** The three grade options, each with a short label ("A: Best") so the closed dropdown already says something. */
export function GradeOptions() {
  const { t } = useTranslation()
  return <>{GRADES.map((g) => <option key={g} value={g}>{t(`gradeHelp.opt${g}`)}</option>)}</>
}

/**
 * What each grade means, in one line each. This is the app's own plain-language guide, not a
 * government grade (docs/GRADE_SOURCES.md), and the note under the list says so.
 */
export function GradeHelp({ id }: { id: string }) {
  const { t } = useTranslation()
  return (
    <div id={id} className="space-y-1 rounded-[var(--radius-control)] bg-tint-info p-3 text-sm">
      <ul className="space-y-1">
        {GRADES.map((g) => (
          <li key={g}><span className="font-bold">{g}</span> · {t(`gradeHelp.${g}`)}</li>
        ))}
      </ul>
      <p className="muted">{t('gradeHelp.note')}</p>
    </div>
  )
}
