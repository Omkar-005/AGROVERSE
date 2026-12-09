import { Icon, type IconName } from './Icon'

export type Tone = 'ok' | 'info' | 'warn' | 'err' | 'neutral'
const TONE: Record<Tone, { cls: string; icon: IconName }> = {
  ok: { cls: 'bg-tint-ok text-field', icon: 'check' },
  info: { cls: 'bg-tint-info text-ink', icon: 'info' },
  warn: { cls: 'bg-tint-warn text-soil', icon: 'clock' },
  err: { cls: 'bg-tint-err text-chilli', icon: 'alert' },
  neutral: { cls: 'bg-[#EFE9D8] text-ink', icon: 'info' },
}

/** Status is always icon + words + colour, never colour alone. */
export function StatusPill({ tone = 'neutral', children, icon }: { tone?: Tone; children: React.ReactNode; icon?: IconName }) {
  const t = TONE[tone]
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-sm font-semibold ${t.cls}`}>
      <Icon name={icon ?? t.icon} size={16} />
      {children}
    </span>
  )
}

