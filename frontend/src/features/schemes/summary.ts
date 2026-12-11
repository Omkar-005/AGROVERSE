import type { Tone } from '../../components/ui/StatusPill'
import type { Outcome, Summary } from './types'

/** Status is icon + words + colour in this project, never colour alone - see StatusPill. */
const SUMMARY_TONE: Record<Summary, Tone> = {
  // Deliberately `info`, not `ok`: nothing here is verified, and a green tick beside a
  // self-declared answer would read as an approval the platform cannot give.
  likely_eligible_self_declared: 'info',
  action_needed: 'warn',
  more_info_needed: 'neutral',
  not_eligible: 'err',
}

const OUTCOME_TONE: Record<Outcome, Tone> = {
  pass: 'ok',
  fail: 'err',
  unknown: 'neutral',
}

export function summaryTone(summary: Summary): Tone {
  return SUMMARY_TONE[summary] ?? 'neutral'
}

export function outcomeTone(outcome: Outcome, remediable = false): Tone {
  if (outcome === 'fail' && remediable) return 'warn'
  return OUTCOME_TONE[outcome] ?? 'neutral'
}
