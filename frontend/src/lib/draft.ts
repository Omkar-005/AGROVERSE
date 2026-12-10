import { useCallback, useEffect, useState } from 'react'

/**
 * A form's text is kept in localStorage as the user types, so a dropped connection, a killed tab
 * or a phone call does not lose it. `clear()` after a successful submit.
 */
export function useDraft<T extends object>(key: string, initial: T) {
  const storageKey = `agroverse.draft.${key}`
  const [value, setValue] = useState<T>(() => {
    try {
      const raw = localStorage.getItem(storageKey)
      return raw ? { ...initial, ...(JSON.parse(raw) as Partial<T>) } : initial
    } catch {
      return initial
    }
  })
  useEffect(() => {
    try {
      localStorage.setItem(storageKey, JSON.stringify(value))
    } catch {
      /* storage full or blocked: the draft is a convenience, never a requirement */
    }
  }, [storageKey, value])
  const clear = useCallback(() => {
    localStorage.removeItem(storageKey)
    setValue(initial)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [storageKey])
  return [value, setValue, clear] as const
}
