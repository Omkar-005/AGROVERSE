import { z } from 'zod'

// Messages are i18n keys, translated where displayed.
export const phoneSchema = z
  .string()
  .trim()
  .regex(/^(?:\+?91)?[6-9]\d{9}$/, 'validation.phone')

export const otpSchema = z.string().regex(/^\d{6}$/, 'validation.code')
// Lower-cased before it is sent; the server stores and compares lower-case.
export const usernameSchema = z
  .string()
  .transform((v) => v.split(/\s+/).filter(Boolean).join(' ').toLowerCase())
  .pipe(z.string().min(1, 'validation.username').max(40, 'validation.username'))
export const pinSchema = z.string().regex(/^\d{6}$/, 'validation.pin')

export const requestSchema = z.object({ phone: phoneSchema })

/** Daily sign-in: no phone number. */
export const pinLoginSchema = z.object({ username: usernameSchema, pin: pinSchema })

/** The OTP step used only to prove the phone (forgot PIN). */
export const loginSchema = z.object({ phone: phoneSchema, otp: otpSchema })

const pinsMatch = (v: { pin: string; confirmPin: string }) => v.pin === v.confirmPin
const pinMatchIssue = { message: 'validation.pinMatch', path: ['confirmPin'] }

export const registerSchema = loginSchema
  .extend({
    name: z.string().trim().min(1, 'validation.name'),
    role: z.string().min(1, 'validation.role'),
    username: usernameSchema,
    pin: pinSchema,
    confirmPin: z.string(),
  })
  .refine(pinsMatch, pinMatchIssue)

export const resetPinSchema = loginSchema
  .extend({ pin: pinSchema, confirmPin: z.string() })
  .refine(pinsMatch, pinMatchIssue)

export const setCredentialsSchema = z
  .object({ username: usernameSchema, pin: pinSchema, confirmPin: z.string() })
  .refine(pinsMatch, pinMatchIssue)

export type PinLoginForm = z.infer<typeof pinLoginSchema>
export type LoginForm = z.infer<typeof loginSchema>
export type RegisterForm = z.infer<typeof registerSchema>
export type ResetPinForm = z.infer<typeof resetPinSchema>
export type SetCredentialsForm = z.infer<typeof setCredentialsSchema>
