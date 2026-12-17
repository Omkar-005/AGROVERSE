import { forwardRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Icon } from '../../components/ui/Icon'

type Props = Omit<React.InputHTMLAttributes<HTMLInputElement>, 'type' | 'inputMode' | 'maxLength'>

/**
 * A 6 digit PIN box: numeric keypad, masked, with a show/hide toggle (a 44px target) so a typo
 * can be seen before it counts as a wrong attempt. Keep it uncontrolled-friendly for react-hook-form.
 */
export const PinInput = forwardRef<HTMLInputElement, Props>(function PinInput(
  { className = '', ...rest },
  ref,
) {
  const { t } = useTranslation()
  const [shown, setShown] = useState(false)
  return (
    <div className="relative">
      <input
        ref={ref}
        type={shown ? 'text' : 'password'}
        inputMode="numeric"
        pattern="[0-9]*"
        maxLength={6}
        autoComplete="off"
        className={`input !pr-14 !text-2xl !tracking-[0.4em] ${className}`}
        {...rest}
      />
      <button
        type="button"
        aria-label={shown ? t('auth.hidePin') : t('auth.showPin')}
        aria-pressed={shown}
        onClick={() => setShown((v) => !v)}
        className="absolute right-0 top-0 flex h-full min-h-[44px] min-w-[44px] items-center justify-center text-muted"
      >
        <Icon name={shown ? 'eyeOff' : 'eye'} size={22} />
      </button>
    </div>
  )
})
