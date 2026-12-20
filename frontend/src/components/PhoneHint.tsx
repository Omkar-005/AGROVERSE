import { useTranslation } from 'react-i18next'

/** Why a farmer should give a phone number, and which one. No bank or UPI details are ever asked. */
export function PhoneHint({ className = '' }: { className?: string }) {
  const { t } = useTranslation()
  return <p className={`text-base muted ${className}`}>{t('profile.contactPhoneHint')}</p>
}
