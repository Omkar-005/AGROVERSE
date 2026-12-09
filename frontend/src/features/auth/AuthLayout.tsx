import { useTranslation } from 'react-i18next'
import { LanguageSwitcher } from '../../components/LanguageSwitcher'

export function AuthLayout({ title, children }: { title: string; children: React.ReactNode }) {
  const { t } = useTranslation()
  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col gap-6 p-4">
      <div className="flex items-center justify-between pt-2">
        <h1 className="text-2xl font-bold text-kisanmandi">{t('app.name')}</h1>
        <LanguageSwitcher />
      </div>
      <p className="-mt-4 text-muted">{t('app.tagline')}</p>
      <section className="card space-y-4">
        <h2 className="text-xl font-semibold">{title}</h2>
        {children}
      </section>
    </main>
  )
}
