import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { Field } from '../../components/Field'
import { api } from '../../lib/api'
import { navFor } from '../../lib/roles'
import type { RoleCode } from '../../lib/types'

interface DemoAccount { username: string; role: string; name: string }
interface DemoAccounts { pin: string; accounts: DemoAccount[] }

/**
 * "Try a demo account" for evaluators. The server answers 404 unless DEMO_LOGIN_ENABLED is on, and
 * then this renders nothing at all, so a real deployment never shows it. Choosing an account fills
 * in the username and the shared demo PIN; the person still presses Sign in.
 */
export function DemoPicker({ onPick }: { onPick: (username: string, pin: string) => void }) {
  const { t } = useTranslation()
  const demo = useQuery({
    queryKey: ['demo-accounts'],
    queryFn: () => api<DemoAccounts>('/auth/demo-accounts/', { auth: false }),
    retry: false,
    staleTime: Infinity,
  })
  const data = demo.data
  if (!data || typeof data.pin !== 'string' || !Array.isArray(data.accounts)) return null
  // Roles with no screens yet (industrial buyer, scheme admin) would sign in to an empty app.
  const usable = data.accounts.filter((a) => navFor(a.role as RoleCode).length > 0)
  if (usable.length === 0) return null

  return (
    <Field label={t('auth.demoPick')} htmlFor="demo-account" hint={t('auth.demoNote')}>
      <select
        id="demo-account" className="input" defaultValue=""
        onChange={(e) => { if (e.target.value) onPick(e.target.value, data.pin) }}
      >
        <option value="">{t('auth.demoChoose')}</option>
        {usable.map((a) => (
          <option key={a.username} value={a.username}>
            {t('roles.' + a.role)}: {a.name}
          </option>
        ))}
      </select>
    </Field>
  )
}
