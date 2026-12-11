import type { GeoPoint } from '../../lib/types'

export interface Category {
  code: string
  name: string
  kind: 'machinery' | 'storage' | 'labour'
}

export interface Resource {
  id: string
  owner_id: string
  owner_name: string
  category: string
  category_kind: 'machinery' | 'storage' | 'labour'
  name: string
  description: string
  location: GeoPoint
  district: string
  rate: string
  rate_unit: 'hour' | 'day' | 'head_day'
  capacity_quantity: string | null
  capacity_unit: string | null
  is_active: boolean
  is_demo_data: boolean
  distance_km: number | null
}

export interface Booking {
  id: string
  resource: string
  resource_name: string
  category: string
  owner_name: string
  requester_name: string
  starts_at: string
  ends_at: string
  quantity: string | null
  unit: string | null
  status: 'requested' | 'confirmed' | 'rejected' | 'cancelled' | 'completed'
  note: string
  total_price: string | null
  decision_note: string
  needs_reconfirmation: boolean
  billed_units: number | null
  billing_unit: 'hour' | 'day' | ''
  payment_status: 'unpaid' | 'partial' | 'paid'
  amount_declared: string
  amount_remaining: string | null
  payments: { id: string; amount: string; method: string; upi_reference: string; acknowledged_at: string | null; created_at: string }[]
  transitions: ('approve' | 'reject' | 'cancel' | 'complete' | 'reconfirm')[]
  is_demo_data: boolean
}

export interface Window {
  id: string
  starts_at: string
  ends_at: string
}

export interface Quote {
  billing_unit: 'hour' | 'day'
  units: number
  hours: string
  heads: string | null
  rate: string
  total: string
}
