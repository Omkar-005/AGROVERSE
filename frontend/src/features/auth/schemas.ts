import { z } from 'zod'

// Messages are i18n keys, translated where displayed.
// Any text is a valid username (trimmed, spaces collapsed, lower-cased, 1 to 40 characters).
export const usernameSchema = z
  .string()
  .transform((v) => v.split(/\s+/).filter(Boolean).join(' ').toLowerCase())
  .pipe(z.string().min(1, 'validation.username').max(40, 'validation.username'))
export const pinSchema = z.string().regex(/^\d{6}$/, 'validation.pin')

/** Sign-in: a username and a PIN. No phone number and no code. */
export const pinLoginSchema = z.object({ username: usernameSchema, pin: pinSchema })

const pinsMatch = (v: { pin: string; confirmPin: string }) => v.pin === v.confirmPin
const pinMatchIssue = { message: 'validation.pinMatch', path: ['confirmPin'] }

export const registerSchema = z
  .object({
    name: z.string().trim().min(1, 'validation.name'),
    role: z.string().min(1, 'validation.role'),
    username: usernameSchema,
    pin: pinSchema,
    confirmPin: z.string(),
  })
  .refine(pinsMatch, pinMatchIssue)

export const changePinSchema = z
  .object({ pin: pinSchema, confirmPin: z.string() })
  .refine(pinsMatch, pinMatchIssue)

export const resetPinSchema = z.object({ username: usernameSchema })

export type PinLoginForm = z.infer<typeof pinLoginSchema>
export type RegisterForm = z.infer<typeof registerSchema>
export type ChangePinForm = z.infer<typeof changePinSchema>
export type ResetPinForm = z.infer<typeof resetPinSchema>
