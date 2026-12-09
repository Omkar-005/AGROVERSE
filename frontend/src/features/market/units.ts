import type { TFunction } from 'i18next'

/** Unit codes come from the API; show a translated name when we have one. */
export const unitName = (t: TFunction, code?: string) => (code ? t(`units.${code}`, { defaultValue: code }) : '')
export const cropName = (t: TFunction, code: string) => t(`crops.${code}`, { defaultValue: code })

/** Display-only preview; the server computes the real total. */
export function previewTotal(qty: string, price: string): string {
  const n = Number(qty) * Number(price)
  return Number.isFinite(n) ? n.toFixed(2) : '0.00'
}
