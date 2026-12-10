export interface PlanBooking {
  booking_id: string
  resource_name: string
  category: string
  kind: 'machinery' | 'labour' | 'storage'
  status: 'requested' | 'confirmed' | 'rejected' | 'cancelled' | 'completed'
  starts_at: string
  ends_at: string
  needs_reconfirmation: boolean
  reconfirmation_reason: string
  purpose: string
  heads_booked: string | null
  person_days: number | null
}

export interface Attendance {
  id: string
  booking_id: string
  work_date: string
  workers_present: number
  note: string
}

export interface Plan {
  id: string
  name: string
  crop: string
  farm: string | null
  harvest_date: string | null
  status: string
  source: 'farmer' | 'order'
  suggested_machinery: { resource_id: string; name: string; category: string; distance_km: number | null }[]
  commitments: { order_id: string; quantity: string; unit: string }[]
  bookings: PlanBooking[]
  is_demo_data: boolean
}
