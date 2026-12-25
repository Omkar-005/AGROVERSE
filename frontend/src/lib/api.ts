import i18n from './i18n'
import type { Tokens } from './types'

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? ''
const KEY = 'agroverse.tokens'

export const LOGIN_DRAFT_KEY = 'agroverse.draft.login' // written by useDraft('login') on the sign-in form

export const tokenStore = {
  get(): Tokens | null {
    try {
      const raw = localStorage.getItem(KEY)
      return raw ? (JSON.parse(raw) as Tokens) : null
    } catch {
      return null
    }
  },
  set(t: Tokens) {
    localStorage.setItem(KEY, JSON.stringify(t))
  },
  /** Sign-out and a 401 both land here. The remembered username goes too: phones are shared. */
  clear() {
    localStorage.removeItem(KEY)
    localStorage.removeItem(LOGIN_DRAFT_KEY)
  },
}

export class ApiError extends Error {
  status: number
  data: unknown
  constructor(status: number, data: unknown) {
    super(`HTTP ${status}`)
    this.status = status
    this.data = data
  }
}

/** The machine-readable `{code, params}` the market services attach to business-rule errors. */
export function errorCode(err: unknown): { code: string; params: Record<string, string> } | null {
  if (!(err instanceof ApiError) || typeof err.data !== 'object' || err.data === null) return null
  const d = err.data as { code?: unknown; params?: unknown }
  if (typeof d.code !== 'string') return null
  return { code: d.code, params: (d.params as Record<string, string>) ?? {} }
}

/**
 * DRF default messages we can translate by code. `invalid` is deliberately absent: custom
 * serializer errors use it too, and replacing their specific sentence with a generic one would
 * lose information.
 */
const TRANSLATABLE = new Set([
  'required', 'blank', 'null', 'invalid_choice', 'max_length', 'min_length', 'max_value',
  'min_value', 'max_digits', 'max_decimal_places', 'max_whole_digits', 'does_not_exist', 'date',
  'datetime', 'unique', 'invalid_image',
])

/** Flatten a DRF error body into displayable strings, translated where the server gave a code. */
export function errorMessages(err: unknown): string[] {
  if (!(err instanceof ApiError)) return []
  const out: string[] = []
  const root = err.data as { _codes?: unknown } | null
  const codesRoot = root && typeof root === 'object' ? root._codes : undefined

  const text = (msg: string, key: string | undefined, code: string | undefined) => {
    let shown = msg
    if (code && TRANSLATABLE.has(code) && i18n.exists(`serverValidation.${code}`)) {
      shown = i18n.t(`serverValidation.${code}`, { limit: msg.match(/-?\d+(?:\.\d+)?/)?.[0] ?? '' })
    }
    const label = key && key !== 'detail' && key !== 'non_field_errors' ? key : undefined
    if (!label) return shown
    return i18n.exists(`fields.${label}`) ? `${i18n.t(`fields.${label}`)}: ${shown}` : `${label}: ${shown}`
  }

  const walk = (v: unknown, codes: unknown, key?: string) => {
    if (typeof v === 'string') out.push(text(v, key, typeof codes === 'string' ? codes : undefined))
    else if (Array.isArray(v))
      v.forEach((x, i) => walk(x, Array.isArray(codes) ? codes[i] : undefined, key))
    else if (v && typeof v === 'object')
      Object.entries(v).forEach(([k, x]) => {
        if (k === '_codes') return
        const c = codes && typeof codes === 'object' && !Array.isArray(codes) ? (codes as Record<string, unknown>)[k] : undefined
        walk(x, c, k)
      })
  }
  walk(err.data, codesRoot)
  return out
}

let refreshing: Promise<boolean> | null = null

async function refreshAccess(): Promise<boolean> {
  const t = tokenStore.get()
  if (!t) return false
  refreshing ??= fetch(`${API_BASE_URL}/api/v1/auth/token/refresh/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ refresh: t.refresh }),
  })
    .then(async (r) => {
      if (!r.ok) return false
      const data = (await r.json()) as { access: string; refresh?: string }
      tokenStore.set({ access: data.access, refresh: data.refresh ?? t.refresh })
      return true
    })
    .catch(() => false)
    .finally(() => {
      refreshing = null
    })
  return refreshing
}

interface Options {
  method?: 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE'
  body?: unknown
  auth?: boolean
  language?: string
  /** Retry-safe mutations: the server replays the first outcome for a repeated key. */
  idempotencyKey?: string
}

/**
 * Market mutations (orders, offers, payments, lots, listings, requirements) are retry-safe by
 * default: one key per intent, where an intent is the same path with the same payload. The key
 * stays while the call is failing or being retried (a dropped connection, a second tap) and is
 * dropped on success, so the next real action gets a fresh key.
 */
const pendingKeys = new Map<string, string>()

function intentKey(path: string, body: unknown): [string, string] {
  const id = `${path}|${JSON.stringify(body ?? null)}`
  let key = pendingKeys.get(id)
  if (!key) {
    key = crypto.randomUUID()
    pendingKeys.set(id, key)
  }
  return [id, key]
}

export async function api<T>(path: string, opts: Options = {}, retried = false): Promise<T> {
  const { method = 'GET', body, auth = true } = opts
  let intent: string | undefined
  let idempotencyKey = opts.idempotencyKey
  if (!idempotencyKey && method === 'POST' && path.startsWith('/market/') && !(typeof FormData !== 'undefined' && body instanceof FormData)) {
    ;[intent, idempotencyKey] = intentKey(path, body)
  }
  const headers: Record<string, string> = {}
  const isForm = typeof FormData !== 'undefined' && body instanceof FormData
  // multipart: let the browser set the boundary; the JSON intent key does not apply to files
  if (body !== undefined && !isForm) headers['Content-Type'] = 'application/json'
  if (idempotencyKey) headers['Idempotency-Key'] = idempotencyKey
  const tokens = tokenStore.get()
  if (auth && tokens) headers.Authorization = `Bearer ${tokens.access}`
  const res = await fetch(`${API_BASE_URL}/api/v1${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : isForm ? (body as FormData) : JSON.stringify(body),
  })
  if (res.status === 401 && auth && !retried && (await refreshAccess())) {
    const again = await api<T>(path, { ...opts, idempotencyKey }, true)
    if (intent) pendingKeys.delete(intent)
    return again
  }
  if (res.status === 204) return undefined as T
  const text = await res.text()
  const data = text ? JSON.parse(text) : null
  if (!res.ok) {
    if (res.status === 401 && auth) tokenStore.clear()
    throw new ApiError(res.status, data)
  }
  if (intent) pendingKeys.delete(intent)
  return data as T
}
