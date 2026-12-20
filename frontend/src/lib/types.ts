export type RoleCode =
  | 'farmer'
  | 'fpo'
  | 'agri_buyer'
  | 'industrial_buyer'
  | 'machinery_provider'
  | 'labour_provider'
  | 'scheme_admin'
  | 'platform_admin'

export interface Me {
  id: string
  username: string | null
  name: string
  role: RoleCode
  role_name: string
  preferred_language: 'en' | 'hi' | 'mr'
  farmer_profile_id: string | null
  fpo_ids: string[]
  is_demo_data: boolean
  /** An admin issued a temporary PIN: the person must choose their own before anything else. */
  must_change_pin: boolean
}

export interface Tokens {
  access: string
  refresh: string
}

export interface AuthResponse extends Tokens {
  user: Me
}

export interface Page<T> {
  count: number
  /** Only the notifications list carries this. */
  unread_count?: number
  next: string | null
  previous: string | null
  results: T[]
}

export interface RoleOption {
  code: RoleCode
  name: string
}

export interface Unit {
  code: string
  name: string
  dimension: string
}

export interface GeoPoint {
  type: 'Point'
  coordinates: [number, number] // [longitude, latitude]
}

export interface FarmerProfile {
  id: string
  name: string
  phone: string
  /** Optional, for buyers to pay directly. Ten digits. Never used to sign in. */
  contact_phone: string
  village: string
  district: string
  land_area: string | null
  land_area_unit: string | null
  /** Owned plus leased in, minus leased out. Scheme size limits are on this, not on land_area. */
  operational_area: string | null
  operational_area_unit: string | null
  is_demo_data: boolean
}

export interface Farm {
  id: string
  farmer_id: string
  farmer_name: string
  name: string
  location: GeoPoint
  boundary: { type: 'Polygon'; coordinates: number[][][] } | null
  area: string | null
  area_unit: string | null
  irrigation_source: string
  is_demo_data: boolean
}

export interface Fpo {
  id: string
  name: string
  registration_number: string
  admin_id: string
  is_demo_data: boolean
}

export interface Membership {
  id: string
  fpo: string
  fpo_name: string
  farmer_id: string
  farmer_name: string
  scope: 'read' | 'manage'
  consent_granted: boolean
  consent_granted_at: string | null
  consent_revoked_at: string | null
  is_demo_data: boolean
}
