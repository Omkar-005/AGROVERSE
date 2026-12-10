export interface Batch {
  id: string
  crop: string
  completed_on: string
  status: string
  quantity: string | null
  unit: string | null
  farm_count: number
  suggested_vehicles: { resource_id: string; name: string; category: string; distance_km: number | null }[]
  is_demo_data: boolean
}

export interface Trace {
  batch_id: string
  harvest_operation: { id: string; plan_id: string; plan_name: string; crop: string; completed_on: string }
  farms: { farm_id: string; name: string; harvested_quantity: string; unit: string }[]
}
