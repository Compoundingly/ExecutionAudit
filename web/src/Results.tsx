import { useEffect, useState } from 'react'
import { ask } from './core'
import { Metrics } from './Metrics'
import { COMPARISON, LABEL, OUTCOMES, type Evidence, type Finding, type Outcome, type Overview, type Settings, type SourceFile } from './types'

type Choice = { comparison: string; records: string; outcome: Outcome }
const PAGE = 25

export function Results(props: { overview: Overview; settings: Settings; onSettings: (settings: Settings) => void }) {
  const { content, sha256, file_names } = props.overview
  const lines = content.summary
  const [choice, setChoice] = useState<Choice | null>(() => {
    for (const outcome of OUTCOMES)
      for (const line of lines) if (line[outcome]) return { comparison: line.comparison, records: line.records, outcome }
    return null
  })
  return (
    <>
      <section>
        <h2>Result</h2>
        {!content.independent && (
          <p className="ask">This is not an independent reconciliation. That needs an own log and a venue file.</p>
        )}
        {content.not_compared.map((line) => <p key={line}>{line}</p>)}
        {lines.length > 0 && (
          <table className="summary wide">
            <thead><tr><th>Comparison</th>{OUTCOMES.map((o) => <th key={o}>{LABEL[o]}</th>)}</tr></thead>
            <tbody>
              {lines.map((line) => (
                <tr key={line.comparison + line.records}>
                  <th scope="row">{COMPARISON[line.comparison]!.title}, {line.records}s</th>
                  {OUTCOMES.map((outcome) => {
                    const active = choice?.comparison === line.comparison && choice.records === line.records && choice.outcome === outcome
                    return (
                      <td key={outcome} data-label={LABEL[outcome]}>
                        <button
                          className={`count ${outcome}`} aria-pressed={active} disabled={!line[outcome]}
                          aria-label={`${LABEL[outcome]}: ${line[outcome]}, ${COMPARISON[line.comparison]!.title}, ${line.records}s`}
                          onClick={() => setChoice({ comparison: line.comparison, records: line.records, outcome })}
                        >
                          {line[outcome].toLocaleString('en')}
                        </button>
                      </td>
                    )
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        )}
        <Save hash={sha256} />
      </section>
      {choice && <Findings key={JSON.stringify(choice)} sha256={sha256} choice={choice} names={file_names} />}
      <section>
        <h2>What each file can prove</h2>
        <p>"Missing" is only said for a period in which a file is complete. An export or a log cannot show this by itself, so you state it.</p>
        {content.files.map((file) => <Period key={file.sha256} file={file} name={file_names[file.sha256] ?? ''} settings={props.settings} onSettings={props.onSettings} />)}
      </section>
      {content.notes.length > 0 && (
        <section>
          <h2>Data quality</h2>
          <ul>
            {content.notes.slice(0, 200).map((note, index) => (
              <li key={index}>{note.message} {note.records.slice(0, 10).map(([file, row]) => `File ${file}, row ${row}`).join('; ')}.</li>
            ))}
          </ul>
          {content.notes.length > 200 && <p>{content.notes.length - 200} more are in the saved JSON result.</p>}
        </section>
      )}
      <Metrics metrics={content.metrics} />
    </>
  )
}

function Save({ hash }: { hash: string }) {
  const [problem, setProblem] = useState('')
  async function save(kind: 'html' | 'json') {
    let data: Uint8Array<ArrayBuffer>
    try {
      data = await ask({ call: 'save', sha256: hash, kind })
    } catch {
      return setProblem('Nothing was saved. Reload the page and choose the files again.')
    }
    const link = document.createElement('a')
    link.href = URL.createObjectURL(new Blob([data], { type: kind === 'html' ? 'text/html' : 'application/json' }))
    link.download = `record-check-${hash.slice(0, 12)}.${kind}`
    link.click()
    setTimeout(() => URL.revokeObjectURL(link.href), 60_000)
  }
  return (
    <div className="save">
      <button onClick={() => save('html')}>Save report</button>
      <button className="second" onClick={() => save('json')}>Save full result as JSON</button>
      <span className="hint">Result hash <code title={hash}>{hash.slice(0, 16)}</code>. The same files and settings always give the same hash.</span>
      {problem && <p role="alert">{problem}</p>}
    </div>
  )
}

function Findings({ sha256, choice, names }: { sha256: string; choice: Choice; names: Record<string, string> }) {
  const [start, setStart] = useState(0)
  const [page, setPage] = useState<{ total: number; findings: Finding[] } | null>(null)
  useEffect(() => {
    let current = true
    void ask<string>({ call: 'page', sha256, ...choice, start, count: PAGE })
      .then((text) => { if (current) setPage(JSON.parse(text)) }, () => {}) // refused only when the files just changed
    return () => { current = false }
  }, [sha256, choice, start])
  if (!page) return null
  const end = Math.min(start + PAGE, page.total)
  return (
    <section>
      <h2>{LABEL[choice.outcome]}: {COMPARISON[choice.comparison]!.title}, {choice.records}s</h2>
      <div className="findings">
        {page.findings.map((finding, index) => <Item key={start + index} finding={finding} names={names} />)}
      </div>
      {page.total > PAGE && (
        <nav className="pages">
          <button className="second" disabled={!start} onClick={() => setStart(start - PAGE)}>Previous</button>
          <span>{start + 1} to {end} of {page.total.toLocaleString('en')}</span>
          <button className="second" disabled={end >= page.total} onClick={() => setStart(start + PAGE)}>Next</button>
        </nav>
      )}
    </section>
  )
}

function Item({ finding, names }: { finding: Finding; names: Record<string, string> }) {
  const { left, right } = COMPARISON[finding.comparison]!
  return (
    <details className={finding.outcome}>
      <summary>
        <strong>{finding.identifier ?? 'No identifier'}</strong> <time>{finding.time.replace('T', ' ').replace('Z', ' UTC')}</time>
        <span>{finding.message || 'All fields that both sides give agree.'}</span>
      </summary>
      {finding.differences.length > 0 && (
        <table>
          <thead><tr><th>Field</th><th>{left}</th><th>{right}</th></tr></thead>
          <tbody>{finding.differences.map((d) => <tr key={d.field}><td>{d.field.replaceAll('_', ' ')}</td><td>{d.left}</td><td>{d.right}</td></tr>)}</tbody>
        </table>
      )}
      <Originals title={left} evidence={finding.left} names={names} />
      <Originals title={right} evidence={finding.right} names={names} />
      <Originals title={`Possible partners, ${finding.candidate_count} in total`} evidence={finding.candidates} names={names} />
      <p className="hint">Rule {finding.rule}: {finding.meaning}</p>
    </details>
  )
}

function Originals({ title, evidence, names }: { title: string; evidence: Evidence[]; names: Record<string, string> }) {
  const more = evidence.length - 20
  return <>{evidence.slice(0, 20).map((entry) => (
    <div key={entry.file + entry.row} className="original">
      <h4>{title}: {names[entry.file]}, row {entry.row}</h4>
      <dl>
        {Object.entries(entry.original).map(([field, value]) => (
          <div key={field}><dt>{field}</dt><dd>{value}</dd></div>
        ))}
      </dl>
    </div>
  ))}{more > 0 && <p>{title}: {more} more rows are in the saved JSON result.</p>}</>
}

function Period(props: { file: SourceFile; name: string; settings: Settings; onSettings: (settings: Settings) => void }) {
  const { file, settings } = props
  const own = settings.files[file.sha256] ?? {}
  const [from, setFrom] = useState(own.complete_from?.slice(0, 10) ?? file.first_record.slice(0, 10))
  const [to, setTo] = useState(own.complete_to ? dayAfter(own.complete_to, -1) : file.last_record.slice(0, 10))
  const change = (next: object) => props.onSettings({ ...settings, files: { ...settings.files, [file.sha256]: { ignore_fields: own.ignore_fields, ...next } } })
  const { fills, orders, events } = file.records
  return (
    <form className="period" onSubmit={(event) => { event.preventDefault(); change({ complete_from: `${from}T00:00:00Z`, complete_to: `${dayAfter(to, 1)}T00:00:00Z` }) }}>
      <h3>{file.number}. {props.name}</h3>
      <p>{fills} fills, {orders} orders, {events} order events{file.ignored_fields.length > 0 && `. Ignored on your instruction: ${file.ignored_fields.join(', ')}`}</p>
      {Object.entries(file.coverage).map(([kind, c]) => (
        <p key={kind}>Complete for {kind}s from {c.from} to {c.to}. {c.basis}</p>
      ))}
      <div className="row">
        <span>This file holds every record from</span>
        <input type="date" required value={from} onChange={(event) => setFrom(event.target.value)} aria-label="First complete day, UTC" />
        <span>to</span>
        <input type="date" required min={from} value={to} onChange={(event) => setTo(event.target.value)} aria-label="Last complete day, UTC" />
        <span>(UTC days)</span>
        <button className="second">Yes, that is true</button>
        {own.complete_from && <button type="button" className="link" onClick={() => change({})}>Take back</button>}
      </div>
    </form>
  )
}

function dayAfter(day: string, days: number) {
  const date = new Date(`${day.slice(0, 10)}T00:00:00Z`)
  date.setUTCDate(date.getUTCDate() + days)
  return date.toISOString().slice(0, 10)
}
