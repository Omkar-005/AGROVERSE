import { z } from 'zod'

// Messages are i18n keys, translated where displayed.
export const phoneSchema = z
  .string()
  .trim()
  .regex(/^(?:\+?91)?[6-9]\d{9}$/, 'validation.phone')

export const otpSchema = z.string().regex(/^\d{6}$/, 'validation.code')

export const requestSchema = z.object({ phone: phoneSchema })

export const loginSchema = z.object({ phone: phoneSchema, otp: otpSchema })

export const registerSchema = loginSchema.extend({
  name: z.string().trim().min(1, 'validation.name'),
  role: z.string().min(1, 'validation.role'),
})

export type LoginForm = z.infer<typeof loginSchema>
export type RegisterForm = z.infer<typeof registerSchema>
