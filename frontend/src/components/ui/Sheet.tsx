import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { useTranslation } from 'react-i18next'
import { Icon } from './Icon'

/** Bottom sheet on phones, centred dialog on desktop. Esc / backdrop closes; focus moves in. */
export function Sheet({
  open, title, onClose, children,
}: { open: boolean; title: string; onClose: () => void; children: React.ReactNode }) {
  const { t } = useTranslation()
  const ref = useRef<HTMLDivElement>(null)
  const [drag, setDrag] = useState(0)
  const startY = useRef<number | null>(null)
  const onCloseRef = useRef(onClose)
  onCloseRef.current = onClose

  // Hardware back button: opening a sheet pushes a history entry; Back pops it and closes the sheet.
  // Closing by any other means removes the entry again so history does not fill with dead sheets.
  useEffect(() => {
    if (!open) return
    const marker = { sheet: Math.random() }
    history.pushState(marker, '')
    let closedByBack = false
    const onPop = () => { closedByBack = true; onCloseRef.current() }
    window.addEventListener('popstate', onPop)
    return () => {
      window.removeEventListener('popstate', onPop)
      if (!closedByBack && history.state && history.state.sheet === marker.sheet) history.back()
    }
  }, [open])

  useEffect(() => {
    if (!open) return
    const prev = document.activeElement as HTMLElement | null
    const root = ref.current
    ;(root?.querySelector<HTMLElement>('input,select,textarea') ?? root?.querySelector<HTMLElement>('button'))?.focus()
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') return onClose()
      if (e.key !== 'Tab' || !root) return
      // Keep Tab / Shift+Tab inside the dialog (it is aria-modal).
      const items = [...root.querySelectorAll<HTMLElement>('input,select,textarea,button,a[href],[tabindex]:not([tabindex="-1"])')].filter(
        (el) => !el.hasAttribute('disabled') && el.offsetParent !== null,
      )
      if (!items.length) return
      const first = items[0]
      const last = items[items.length - 1]
      const active = document.activeElement
      if (!root.contains(active)) { e.preventDefault(); first.focus() }
      else if (e.shiftKey && active === first) { e.preventDefault(); last.focus() }
      else if (!e.shiftKey && active === last) { e.preventDefault(); first.focus() }
    }
    document.addEventListener('keydown', onKey)
    document.body.style.overflow = 'hidden'
    return () => {
      document.removeEventListener('keydown', onKey)
      document.body.style.overflow = ''
      prev?.focus()
    }
  }, [open, onClose])
  if (!open) return null
  // Portal to <body>: a transformed/animated ancestor (e.g. a Card) would otherwise become the
  // containing block for `fixed` and trap the sheet inside it.
  return createPortal(
    <div className="fixed inset-0 z-[1000] flex items-end justify-center bg-black/40 md:items-center" onMouseDown={onClose}>
      <div
        ref={ref} role="dialog" aria-modal="true" aria-label={title}
        onMouseDown={(e) => e.stopPropagation()}
        className="max-h-[92vh] w-full overflow-y-auto rounded-t-[24px] bg-paper px-5 pb-5 shadow-[var(--shadow-raised)] md:max-w-lg md:rounded-[var(--radius-card)]"
        style={drag ? { transform: `translateY(${drag}px)` } : { animation: 'sheet-in 0.22s ease-out both' }}
      >
        {/* Swipe-down handle (touch only): drag 90px or more to dismiss. */}
        <div
          className="flex h-11 touch-none items-center justify-center md:hidden" aria-hidden="true"
          onTouchStart={(e) => { startY.current = e.touches[0].clientY }}
          onTouchMove={(e) => { if (startY.current !== null) setDrag(Math.max(0, e.touches[0].clientY - startY.current)) }}
          onTouchEnd={() => { const far = drag > 90; startY.current = null; setDrag(0); if (far) onClose() }}
        >
          <span className="h-1.5 w-12 rounded-full bg-line" />
        </div>
        <div className="mb-3 flex items-center justify-between gap-3">
          <h2 className="text-xl text-field">{title}</h2>
          <button type="button" className="btn btn-ghost !px-2" onClick={onClose} aria-label={t('common.close')}>
            <Icon name="x" />
          </button>
        </div>
        {children}
      </div>
    </div>,
    document.body,
  )
}
