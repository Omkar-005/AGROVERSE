/**
 * jsdom replaces AbortSignal with its own class, and Node's fetch (undici) refuses it, so React
 * Router's navigation inside a route test threw "Expected signal to be an instance of AbortSignal"
 * as an unhandled rejection after the tests had passed, making `vitest run` exit 1. Tests never
 * abort a navigation, so the signal is dropped before it reaches undici.
 */
if (typeof globalThis.Request === 'function' && typeof window !== 'undefined') {
  const NativeRequest = globalThis.Request
  globalThis.Request = class extends NativeRequest {
    constructor(input: RequestInfo | URL, init?: RequestInit) {
      if (init && 'signal' in init) {
        const rest = { ...init }
        delete rest.signal
        super(input, rest)
      } else {
        super(input, init)
      }
    }
  } as typeof Request
}
