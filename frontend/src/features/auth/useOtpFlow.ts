import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { api } from '../../lib/api'

/** Step 1 requests a code; step 2 (the caller) submits it. */
export function useOtpFlow(purpose: 'login' | 'register' = 'login') {
  const [sentTo, setSentTo] = useState<string | null>(null)
  const request = useMutation({
    mutationFn: (phone: string) =>
      api('/auth/otp/request/', { method: 'POST', body: { phone, purpose }, auth: false }),
    onSuccess: (_d, phone) => setSentTo(phone),
  })
  return { sentTo, request, reset: () => setSentTo(null) }
}
