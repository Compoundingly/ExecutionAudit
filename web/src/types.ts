export const OUTCOMES = ['conflict', 'missing', 'ambiguous', 'not_covered', 'match'] as const
export type Outcome = (typeof OUTCOMES)[number]

export type Mapping = {
  separator?: string
  columns?: Record<string, string>
  constants?: Record<string, string>
  values?: Record<string, Record<string, string>>
  time_format?: string
  time_zone?: string
  decimal?: string
}
/** What a stated period holds for. Without it the period proves nothing. */
export type Scope = { records: string[]; accounts: 'in_file' | string[]; instruments: 'all' | string[]; files?: string[] }
export type FileSettings = { ignore_fields?: string[]; complete_from?: string; complete_to?: string; complete_scope?: Scope; ordinary_types?: string[]; mapping?: Mapping }
export type Settings = {
  instruments: Record<string, string>
  files: Record<string, FileSettings>
  accounts?: { files: string[]; names: Record<string, string> }
}

export type Problem = {
  kind: 'question' | 'stopped'
  code: string
  message: string
  details: {
    file?: string
    fields?: string[]
    columns?: string[]
    instruments?: { name: string; choices: string[]; suggestion: string | null }[]
    accounts?: { name: string; file: string; row: number; choices: string[]; suggestion: string | null }[]
    files?: string[]
    value?: string
    words?: { field: string; values: string[]; choices: string[] }[]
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
  accounts: string[]
  instruments: string[]
  cut_off_at_row: number | null
  coverage: Record<string, { from: string; to: string; basis: string; accounts: string[]; instruments: 'all' | string[] }>
}
export type Line = { comparison: string; records: string } & Record<Outcome, number>
export type NotAvailable = { available: false; needs: string }
type Side = { fills: number; quantity: string; average_price: string; notional: string } | null
export type FillMetric = {
  instrument: string
  account: string
  system_order_type?: string
  contradicting_fills_left_out: number
  buy: Side
  sell: Side
  fees: { by_currency: { amount: string; currency: string | null }[]; fills_without_fee: number }
}
type Rate = { instrument: string; account: string; orders: number; ordered: string; executed: string; rate: string | null }
type Slip = { instrument: string; account: string; orders: number; basis_points: string; cost_in_quote_currency: string }
type Timing = NotAvailable | { available: true; orders: number; milliseconds: { smallest: string; median: string; largest: string } }
export type LeftOut = { instrument: string; account: string; reason: string; orders: number; records: [number, number][] }
export type Content = {
  software: string
  files: SourceFile[]
  about: string[]
  independent: boolean
  summary: Line[]
  not_compared: string[]
  fee_check: { equal: number; different: number; unchecked: { reason: string; findings: number; matches: number }[] }
  notes: { rule: string; message: string; records: [number, number][] }[]
  metrics: {
    venue_fills: FillMetric[]
    system_fills: FillMetric[]
    own_fills: FillMetric[]
    orders: {
      fill_rate: NotAvailable | Record<string, Rate[]>
      slippage: NotAvailable | Slip[]
      slippage_left_out: LeftOut[]
      timing: { sent_time_to_first_fill: Timing; decision_time_to_first_fill: Timing }
      market_benchmark: NotAvailable
    }
  }
}
export type Since = {
  sha256: string
  software: string
  explanation: string | null
  added: string[]
  gone: number
  lines: { comparison: string; records: string; outcome: Outcome; new: number; changed: number; same: number }[]
}
export type Overview = { content: Content; sha256: string; chosen: string[]; file_names: Record<string, string>; settings: Settings; earlier: Since | null }
export type Answer = Overview | { problem: Problem; chosen: string[]; settings: Settings }

export type Evidence = { file: string; row: number; original: Record<string, string> }
export type Finding = {
  outcome: Outcome
  rule: string
  meaning: string
  since: string | null
  comparison: string
  identifier: string | null
  time: string
  message: string
  differences: { field: string; left: string; right: string }[]
  left: Evidence[]
  right: Evidence[]
  candidates: Evidence[]
  candidate_count: number
  fee: { state: 'equal' | 'different' | 'unchecked'; reason: string | null } | null
}

export const LABEL: Record<Outcome, string> = {
  conflict: 'Conflict', missing: 'Missing', ambiguous: 'Ambiguous', not_covered: 'Not covered', match: 'Match',
}
export const MEANING: Record<Outcome, string> = {
  conflict: 'Both sides describe the same order or fill, but they disagree, for example about the price. Compare the original rows.',
  missing: 'You stated that the other file holds every record of this period, and this one is not in it.',
  ambiguous: 'It may belong to more than one record, or it names no identifier. Nothing is proven.',
  not_covered: 'The other file does not have it, and cannot show whether it should. This alone is no error.',
  match: 'Both sides have the record, and everything that could be compared agrees.',
}
export const COMPARISON: Record<string, { title: string; left: string; right: string }> = {
  own_log_against_venue: { title: 'Own log against venue', left: 'Own log', right: 'Venue' },
  venue_against_itself: { title: "Venue's own lists against each other", left: 'Venue order', right: 'Venue fills' },
  own_log_against_itself: { title: 'Own log against itself', left: 'Own order', right: 'Own fills' },
}
