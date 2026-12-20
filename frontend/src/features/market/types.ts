import type { GeoPoint } from '../../lib/types'

export interface Crop {
  code: string
  name: string
}

export interface Listing {
  id: string
  farmer_id: string
  farmer_name: string
  crop: string
  grade: 'A' | 'B' | 'C'
  quantity: string
  unit: string
  committed_quantity: string
  available_quantity: string
  price_per_unit: string
  available_from: string
  location: GeoPoint
  location_name: string
  description: string
  status: 'draft' | 'open' | 'closed'
  photos?: { id: string }[]
  is_demo_data: boolean
}

export interface OrderLine {
  id: string
  listing: string
  crop: string
  farmer_name: string
  quantity: string
  unit: string
  price_per_unit: string
  line_total: string
}

export interface OrderEvent {
  action: string
  from_status: string
  to_status: string
  actor_name: string
  created_at: string
}

export interface Transition {
  action: 'confirm' | 'dispatch' | 'deliver' | 'complete' | 'cancel'
  to_status: string
  actor: string
}

export interface Order {
  id: string
  buyer_name: string
  status: string
  total_amount: string
  payment_status: 'unpaid' | 'partial' | 'paid'
  /** Server-computed (Decimal strings): sum of declared payments and what is still open. */
  amount_declared: string
  amount_remaining: string
  main_path: string[]
  transitions: Transition[]
  lines: OrderLine[]
  events: OrderEvent[]
  payments: Payment[]
  /** Whole percentage 0-50 chosen by the farmer when confirming; the amount is server-computed. */
  advance_percent: number
  advance_amount: string
  advance_received_at: string | null
  /** Null for a buyer until the farmer confirms, and when the farmer saved no number. */
  seller_contact_phone: string | null
  delivery: { transporter: string; vehicle_number: string; dispatched_at: string | null; delivered_at: string | null } | null
  is_demo_data: boolean
  created_at: string
}

export interface Payment {
  id: string
  amount: string
  method: 'upi' | 'cash' | 'bank' | 'direct'
  /** The farmer-confirmed advance, written to the ledger by the server. */
  is_advance: boolean
  upi_reference: string
  acknowledged_at: string | null
  created_at: string
}

export interface OfferRevision {
  round: number
  by: 'buyer' | 'seller'
  quantity: string
  price_per_unit: string
  note: string
  created_at: string
}

export interface Offer {
  id: string
  listing: string
  crop: string
  unit: string
  buyer_name: string
  status: 'open' | 'accepted' | 'rejected' | 'withdrawn'
  revisions: OfferRevision[]
  whose_turn: 'buyer' | 'seller' | null
  my_side: 'buyer' | 'seller' | null
  is_demo_data: boolean
}

export interface Requirement {
  id: string
  crop: string
  quantity: string
  unit: string
  max_price_per_unit: string
  min_grade: 'A' | 'B' | 'C'
  needed_by: string
  location: GeoPoint
  radius_km: number
  status: 'open' | 'fulfilled' | 'cancelled'
  is_demo_data: boolean
}

export interface Explanation {
  key: string
  params: Record<string, string>
  text: string
}

export interface Match {
  score: number
  distance_km: number
  components: { name: string; score: number; weight: number }[]
  explanations: Explanation[]
  listing: Listing
}

export interface Lot {
  id: string
  fpo_name: string
  crop: string
  unit: string
  title: string
  price_per_unit: string
  status: 'open' | 'closed' | 'ordered' | 'cancelled'
  total_quantity: string
  contributions: { id: string; listing: string; farmer_name: string; quantity: string; lot_open: boolean }[]
  is_demo_data: boolean
}
