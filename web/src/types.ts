export const OUTCOMES = ['conflict', 'missing', 'ambiguous', 'not_covered', 'match'] as const
export type Outcome = (typeof OUTCOMES)[number]

export type FileSettings = { ignore_fields?: string[]; complete_from?: string; complete_to?: string }
export type Settings = { instruments: Record<string, string>; files: Record<string, FileSettings> }

export type Problem = {
  kind: 'question' | 'stopped'
  code: string
  message: string
  details: {
    file?: string
    fields?: string[]
    columns?: string[]
    instruments?: { name: string; choices: string[]; suggestion: string | null }[]
  }
}
export type SourceFile = {
  number: number
  sha256: string
  role: 'venue' | 'own'
  adapter: string
  records: { fills: number; orders: number; events: number }
  first_record: string
  last_record: string
  ignored_fields: string[]
  coverage: Record<string, { from: string; to: string; basis: string }>
}
export type Line = { comparison: string; records: string } & Record<Outcome, number>
export type NotAvailable = { available: false; needs: string }
type Side = { fills: number; quantity: string; average_price: string; notional: string } | null
export type FillMetric = {
  instrument: string
  contradicting_fills_left_out: number
  buy: Side
  sell: Side
  fees: { by_currency: { amount: string; currency: string | null }[]; fills_without_fee: number }
}
type Rate = { instrument: string; orders: number; ordered: string; executed: string; rate: string | null }
type Slip = { instrument: string; orders: number; basis_points: string; cost_in_quote_currency: string }
type Timing = NotAvailable | { available: true; orders: number; milliseconds: { smallest: string; median: string; largest: string } }
export type Content = {
  files: SourceFile[]
  independent: boolean
  summary: Line[]
  not_compared: string[]
  notes: { rule: string; message: string; records: [number, number][] }[]
  metrics: {
    venue_fills: FillMetric[]
    own_fills: FillMetric[]
    orders: {
      fill_rate: NotAvailable | Record<string, Rate[]>
      slippage: NotAvailable | Slip[]
      timing: { sent_time_to_first_fill: Timing; decision_time_to_first_fill: Timing }
      market_benchmark: NotAvailable
    }
  }
}
export type Overview = { content: Content; sha256: string; file_names: Record<string, string> }
export type Answer = Overview | { problem: Problem; file_names: Record<string, string> }

export type Evidence = { file: string; row: number; original: Record<string, string> }
export type Finding = {
  outcome: Outcome
  rule: string
  meaning: string
  comparison: string
  identifier: string | null
  time: string
  message: string
  differences: { field: string; left: string; right: string }[]
  left: Evidence[]
  right: Evidence[]
  candidates: Evidence[]
  candidate_count: number
}

export const LABEL: Record<Outcome, string> = {
  conflict: 'Conflict', missing: 'Missing', ambiguous: 'Ambiguous', not_covered: 'Not covered', match: 'Match',
}
export const COMPARISON: Record<string, { title: string; left: string; right: string }> = {
  own_log_against_venue: { title: 'Own log against venue', left: 'Own log', right: 'Venue' },
  venue_against_itself: { title: "Venue's own lists against each other", left: 'Venue order', right: 'Venue fills' },
  own_log_against_itself: { title: 'Own log against itself', left: 'Own order', right: 'Own fills' },
}
