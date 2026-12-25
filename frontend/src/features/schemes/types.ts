export type Outcome = 'pass' | 'fail' | 'unknown'

export type Group = 'potentially_eligible' | 'more_info_required' | 'not_eligible'

export type Summary =
  | 'not_eligible'
  | 'more_info_needed'
  | 'action_needed'
  | 'likely_eligible_self_declared'

export interface Scheme {
  id: string
  code: string
  name: string
  name_i18n_key: string
  summary_i18n_key: string
  authority: string
  level: 'central' | 'state'
  state: string
  status: 'active' | 'closed' | 'unknown'
  source_citation: string
  source_read_on: string
  recheck_before: string | null
  apply_route_i18n_key: string
  apply_url: string
  benefit_i18n_keys: string[]
  document_i18n_keys: string[]
  unknown_i18n_keys: string[]
  benefit_value_rs: string | null
  benefit_period_i18n_key: string
  deadline: string | null
  is_demo_data: boolean
}

/** What the farmer has against what the scheme allows, for a numeric failure. */
export interface Gap {
  value: string
  limit: string
  unit_i18n_key: string
  label_i18n_key: string
}

export interface RuleResult {
  rule_code: string
  outcome: Outcome
  message_i18n_key: string
  params: Record<string, string | number>
  source_clause: string
  needs_question: string | null
  needs_profile_field: string | null
  remediable: boolean
  self_declared: boolean
  declared_at: string | null
  gap: Gap | null
}

export interface Evaluation {
  scheme: Scheme
  summary: Summary
  summary_i18n_key: string
  group: Group
  warning_i18n_keys: string[]
  needs_questions: string[]
  needs_profile_fields: string[]
  results: RuleResult[]
}

export interface Question {
  code: string
  i18n_key: string
  help_i18n_key: string
  answers: string[]
  source_clause: string
  family_scoped: boolean
  step: 'land' | 'family' | 'papers'
  used_by: { code: string; name_i18n_key: string }[]
  tags: string[]
  answer: string | null
  declared_at: string | null
}

export interface GroupSummary {
  code: Group
  i18n_key: string
  count: number
}

export interface Coverage {
  count: number
  central_count: number
  states: string[]
  last_updated: string | null
  directory_url: string
}

export interface NewlyEligible {
  id: string
  scheme_codes: string[]
}

/** An information-only entry: what the source says, never a verdict. */
export interface CatalogueEntry {
  id: string
  code: string
  name: string
  department: string
  level: 'central' | 'maharashtra'
  benefit_text: string
  tags: string[]
  official_url: string
  source_name: string
  source_read_on: string
}

export interface CatalogueResponse {
  entries: CatalogueEntry[]
  suggested: string[]
}
