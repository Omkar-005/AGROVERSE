import { useTranslation } from 'react-i18next'
import { LanguageSwitcher } from '../../components/LanguageSwitcher'
import { HeroBackdrop } from '../../components/ui/Illustrations'
import { Icon } from '../../components/ui/Icon'

/** Friendly welcome on top, one task per screen below. `step` shows where the user is. */
export function AuthLayout({
  title, step, children,
}: { title: string; step?: 1 | 2; children: React.ReactNode }) {
  const { t } = useTranslation()
  return (
    <main className="mx-auto flex min-h-screen max-w-lg flex-col gap-5 p-4">
      <div className="flex justify-end pt-1"><LanguageSwitcher /></div>
      <section className="enter relative overflow-hidden rounded-[24px] bg-field p-6 text-white shadow-[var(--shadow-raised)]">
        <HeroBackdrop />
        <div className="relative space-y-2">
          <p className="flex items-center gap-2 text-lg font-semibold"><Icon name="leaf" className="text-wheat" />{t('app.name')}</p>
          <h1 className="text-3xl sm:text-4xl">{t('auth.welcome')}</h1>
          <p className="max-w-xs opacity-90">{t('app.tagline')}</p>
        </div>
      </section>
      <section className="card space-y-5">
        <div className="space-y-1">
          {step && <p className="text-sm font-semibold text-soil">{t('auth.step', { n: step, total: 2 })}</p>}
          <h2 className="text-2xl text-field">{title}</h2>
        </div>
        {children}
      </section>
    </main>
  )
}
