import { useEffect, useState } from 'react'
import { ask } from './core'
import type { Mapping as Stated, Problem } from './types'

const FIELDS: [string, string][] = [
  ['record', 'Kind of record: order, fill or status change'], ['time', 'Time'], ['date', 'Date, if it has its own column'],
  ['instrument', 'Instrument'], ['side', 'Buy or sell'], ['quantity', 'Quantity'], ['price', 'Price'],
  ['order_id', "The exchange's order number"], ['client_order_id', 'Your own order number'], ['trade_id', "The exchange's trade number"],
  ['status', 'Status'], ['status_time', 'Time of the status'], ['remaining_quantity', 'Quantity left when the order ended'],
  ['reduce_only', 'Reduce only'], ['order_type', 'Order type'], ['decision_price', 'Price at the decision'],
  ['decision_time', 'Time of the decision'], ['sent_time', 'Time of sending'], ['fee', 'Fee'], ['fee_currency', 'Fee currency'],
  ['liquidity', 'Maker or taker'], ['venue', 'Exchange'], ['account', 'Account'],
]
const SEPARATORS: [string, string][] = [[',', 'comma'], [';', 'semicolon'], ['\t', 'tab'], ['|', 'vertical bar |']]
const FORMATS: [string, string][] = [
  ['year-month-day', 'year, month, day: 2026-01-31 09:30'], ['day-month-year', 'day, month, year: 31.01.2026 09:30'],
  ['month-day-year', 'month, day, year: 01/31/2026 09:30'], ['seconds', 'seconds since 1970'], ['milliseconds', 'milliseconds since 1970'],
  ['microseconds', 'microseconds since 1970'], ['nanoseconds', 'nanoseconds since 1970'],
]
const DECIMALS: [string, string][] = [['.', 'point: 1.5'], [',', 'comma: 1,5']]
const ZONES: [string, string][] = [['UTC', 'UTC'], ...Array.from({ length: 105 }, (_, i): [string, string] => {
  const minutes = (i - 48) * 15
  const text = `${minutes < 0 ? '-' : '+'}${String(Math.floor(Math.abs(minutes) / 60)).padStart(2, '0')}:${String(Math.abs(minutes) % 60).padStart(2, '0')}`
  return [text, `UTC${text}`]
}).filter(([text]) => text !== '+00:00')]
const RECORDS: [string, string][] = [['fill', 'a fill'], ['order', 'an order']]

type Columns = { name: string; examples: string[] }[]

/** The user says what the columns of their own log mean. The core checks the answer; nothing is filled in silently. */
export function Mapping(props: { file: string; name: string; problem?: Problem; known?: Stated; onDone: (mapping: Stated) => void; onCancel?: () => void }) {
  const [mapping, setMapping] = useState<Stated>(props.known ?? {})
  const [columns, setColumns] = useState<Columns>([])
  const [trouble, setTrouble] = useState('')
  const { separator, columns: named = {}, constants = {}, values = {} } = mapping
  const change = (next: Partial<Stated>) => setMapping({ ...mapping, ...next })

  useEffect(() => {
    let current = true
    setColumns([])
    setTrouble('')
    if (!separator) return
    void ask<string>({ call: 'columns', sha256: props.file, separator }).then((text) => {
      const answer = JSON.parse(text) as { columns?: Columns; problem?: string }
      if (!current) return
      setColumns(answer.columns ?? [])
      setTrouble(answer.problem ?? '')
    }, (error: Error) => { if (current) setTrouble(error.message) })
    return () => { current = false }
  }, [props.file, separator])

  const words = props.problem?.details.words ?? []
  const isNamed = (field: string) => columns.some(({ name }) => named[name] === field)
  const done = columns.length > 0 && columns.every(({ name }) => named[name]) && !!mapping.time_format && !!mapping.decimal
    && words.every(({ field, values: open }) => !isNamed(field) || open.every((word) => values[field]?.[word]))

  function save() {
    const link = document.createElement('a')
    link.href = URL.createObjectURL(new Blob([JSON.stringify(mapping, null, 1) + '\n'], { type: 'application/json' }))
    link.download = 'column-mapping.json'
    link.click()
    setTimeout(() => URL.revokeObjectURL(link.href), 60_000)
  }

  async function load(file?: File) {
    if (!file) return
    try {
      const read = file.size < 1_000_000 && JSON.parse(await file.text())
      if (!read || typeof read !== 'object' || typeof read.columns !== 'object') throw new Error()
      setMapping(read)
      props.onDone(read)
    } catch {
      setTrouble('This is not a saved mapping.')
    }
  }

  return (
    <section className="ask" role={props.problem ? 'alert' : undefined}>
      <h2 tabIndex={-1}>What do the columns of your log mean?</h2>
      <p><strong>{props.name}</strong></p>
      {props.problem && <p>{props.problem.message}</p>}
      <p>Only for the log of your own system. A file from an exchange is not an own log, even if its columns could be named here.</p>
      <label className="row">
        <span>Did you save a mapping before?</span>
        <input type="file" accept=".json" aria-label="Load a saved mapping" onChange={(event) => { void load(event.target.files?.[0]); event.target.value = '' }} />
      </label>
      <Pick label="The columns are separated by a" value={separator} options={SEPARATORS} onChange={(value) => change({ separator: value })} />
      {trouble && <p role="alert">{trouble}</p>}
      {columns.length > 0 && (
        <form onSubmit={(event) => { event.preventDefault(); props.onDone(mapping) }}>
          <table className="wide">
            <thead><tr><th>Column in your file</th><th>Values in it</th><th>Meaning</th></tr></thead>
            <tbody>
              {columns.map(({ name, examples }) => (
                <tr key={name}>
                  <td>{name || '(no name)'}</td>
                  <td data-label="Values in it">{examples.join('  ·  ') || 'always empty'}</td>
                  <td data-label="Meaning">
                    <select aria-label={`Meaning of ${name || '(no name)'}`} value={named[name] ?? ''} onChange={(event) => change({ columns: { ...named, [name]: event.target.value } })}>
                      <option value="" disabled>choose</option>
                      <option value="ignored">not needed</option>
                      {FIELDS.map(([field, label]) => <option key={field} value={field}>{label}</option>)}
                    </select>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {!isNamed('record') && (
            <Pick label="No column says the kind of record. Every row is" value={constants.record} options={RECORDS}
              onChange={(record) => change({ constants: { ...constants, record } })} />
          )}
          <Pick label="Times are written as" value={mapping.time_format} options={FORMATS} onChange={(time_format) => change({ time_format })} />
          <Pick label="If a time names no time zone, it is in" value={mapping.time_zone} options={ZONES} onChange={(time_zone) => change({ time_zone })} optional />
          <p className="hint">A place that changes its clocks in summer has two offsets in a year. Such a log needs one file for each.</p>
          <Pick label="The decimal sign is a" value={mapping.decimal} options={DECIMALS} onChange={(decimal) => change({ decimal })} />
          {words.filter(({ field }) => isNamed(field)).flatMap(({ field, values: open, choices }) => open.map((word) => (
            <Pick key={field + word} label={`“${word}” (${field.replace('_', ' ')}) means`} value={values[field]?.[word]} options={choices.map((c) => [c, c])}
              onChange={(meaning) => change({ values: { ...values, [field]: { ...values[field], [word]: meaning } } })} />
          )))}
          <div className="row">
            <button disabled={!done}>Use this mapping</button>
            <button type="button" className="second" disabled={!done} onClick={save}>Save the mapping for next time</button>
            {props.onCancel && <button type="button" className="link" onClick={props.onCancel}>Back</button>}
            {!done && <span className="hint">Choose something in every line first.</span>}
          </div>
        </form>
      )}
    </section>
  )
}

function Pick(props: { label: string; value?: string; options: [string, string][]; onChange: (value: string) => void; optional?: boolean }) {
  return (
    <label className="row">
      <span>{props.label}</span>
      <select value={props.value ?? ''} onChange={(event) => props.onChange(event.target.value)}>
        <option value="" disabled>{props.optional ? 'not stated' : 'choose'}</option>
        {props.options.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
      </select>
    </label>
  )
}
