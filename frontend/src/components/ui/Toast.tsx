import { createContext, useCallback, useContext, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Icon } from './Icon'

interface Toast { id: number; text: string; tone: 'ok' | 'err' }
const Ctx = createContext<(text: string, tone?: 'ok' | 'err') => void>(() => {})
export const useToast = () => useContext(Ctx)

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const { t } = useTranslation()
  const [items, setItems] = useState<Toast[]>([])
  const dismiss = useCallback((id: number) => setItems((l) => l.filter((x) => x.id !== id)), [])
  const push = useCallback((text: string, tone: 'ok' | 'err' = 'ok') => {
    const id = Date.now() + Math.random()
    setItems((l) => [...l, { id, text, tone }])
    setTimeout(() => dismiss(id), 5000)
  }, [dismiss])
  const value = useMemo(() => push, [push])
  return (
    <Ctx.Provider value={value}>
      {children}
      <div aria-live="polite" className="pointer-events-none fixed inset-x-0 bottom-24 z-[1100] flex flex-col items-center gap-2 px-3 md:bottom-6">
        {items.map((x) => (
          <div key={x.id} className={`enter pointer-events-auto flex max-w-md items-center gap-3 rounded-[var(--radius-control)] px-4 py-3 shadow-[var(--shadow-raised)] ${x.tone === 'ok' ? 'bg-field text-white' : 'bg-chilli text-white'}`}>
            <Icon name={x.tone === 'ok' ? 'check' : 'alert'} />
            <span>{x.text}</span>
            <button type="button" className="btn btn-ghost !min-h-[44px] !min-w-[44px] !p-0 -my-3 -mr-2 !text-white" onClick={() => dismiss(x.id)} aria-label={t('common.close')}>
              <Icon name="x" size={18} />
            </button>
          </div>
        ))}
      </div>
    </Ctx.Provider>
  )
}
