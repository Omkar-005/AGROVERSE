import { useTranslation } from 'react-i18next'
import { Icon } from './Icon'

/** Filter chip group (single choice). Selected state is tick + fill, not colour alone. */
export function Chips<T extends string>({
  label, value, options, onChange,
}: { label: string; value: T; options: { value: T; label: string }[]; onChange: (v: T) => void }) {
  return (
    <div role="radiogroup" aria-label={label} className="flex gap-2 overflow-x-auto pb-1">
      {options.map((o) => {
        const on = o.value === value
        return (
          <button
            key={o.value} type="button" role="radio" aria-checked={on} onClick={() => onChange(o.value)}
            className={`inline-flex shrink-0 items-center gap-1.5 rounded-full border-2 px-4 font-semibold transition active:scale-95 ${
              on ? 'border-field bg-field text-white' : 'border-line bg-paper text-ink'
            }`}
          >
            {on && <Icon name="check" size={16} />}
            {o.label}
          </button>
        )
      })}
    </div>
  )
}

/** Two-way toggle (list / map). */
export function Segmented<T extends string>({
  label, value, options, onChange,
}: { label: string; value: T; options: { value: T; label: string; icon?: Parameters<typeof Icon>[0]['name'] }[]; onChange: (v: T) => void }) {
  return (
    <div role="radiogroup" aria-label={label} className="inline-flex rounded-[var(--radius-control)] bg-[#EFE9D8] p-1">
      {options.map((o) => {
        const on = o.value === value
        return (
          <button
            key={o.value} type="button" role="radio" aria-checked={on} onClick={() => onChange(o.value)}
            className={`inline-flex items-center gap-2 rounded-[10px] px-4 font-semibold ${on ? 'bg-paper text-field shadow-[var(--shadow-card)]' : 'text-muted'}`}
          >
            {o.icon && <Icon name={o.icon} size={18} />}
            {o.label}
          </button>
        )
      })}
    </div>
  )
}

/** Quantity stepper with a typed fallback. Steps in whole units; the field accepts decimals. */
export function Stepper({
  id, value, onChange, max, step = 1, unit,
}: { id: string; value: string; onChange: (v: string) => void; max?: number; step?: number; unit?: string }) {
  const { t } = useTranslation()
  const n = Number(value) || 0
  const set = (x: number) => onChange(String(Math.max(0, max !== undefined ? Math.min(max, x) : x)))
  return (
    <div className="flex items-center gap-2">
      <button type="button" className="btn btn-outline !px-0" aria-label={t('ui.decrease')} onClick={() => set(n - step)} disabled={n <= 0}>
        <Icon name="minus" />
      </button>
      <input id={id} className="input text-center text-xl font-semibold" inputMode="decimal" value={value} onChange={(e) => onChange(e.target.value)} />
      {unit && <span className="shrink-0 muted">{unit}</span>}
      <button type="button" className="btn btn-outline !px-0" aria-label={t('ui.increase')} onClick={() => set(n + step)} disabled={max !== undefined && n >= max}>
        <Icon name="plus" />
      </button>
    </div>
  )
}
