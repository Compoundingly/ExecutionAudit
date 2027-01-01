import { useEffect, useRef, useState } from 'react'
import { ask } from './core'
import { Metrics } from './Metrics'
import { COMPARISON, LABEL, MEANING, OUTCOMES, type Evidence, type Finding, type Outcome, type Overview, type Scope, type Settings, type SourceFile } from './types'

type Choice = { comparison: string; records: string; outcome: Outcome }
const PAGE = 25
const LAST = { new: 0, changed: 0 }

export function Results(props: { overview: Overview; settings: Settings; onSettings: (settings: Settings) => void; onRename: (file: string) => void }) {
  const { content, sha256, file_names, earlier } = props.overview
  const [onlyNew, setOnlyNew] = useState(!!earlier)
  const fresh = (line: { comparison: string; records: string }, outcome: Outcome) => {
    const found = earlier?.lines.find((l) => l.comparison === line.comparison && l.records === line.records && l.outcome === outcome) ?? LAST
    return found.new + found.changed
  }
  const lines = content.summary
  const [choice, setChoice] = useState<Choice | null>(() => {
    for (const outcome of OUTCOMES)
      for (const line of lines) if (earlier ? fresh(line, outcome) : line[outcome]) return { comparison: line.comparison, records: line.records, outcome }
    return null
  })
  return (
    <>
      <section>
        <h2 tabIndex={-1}>Result</h2>
        {!content.independent && (
          <p className="ask">This is not an independent reconciliation. That needs an own log and a venue file.</p>
        )}
        {content.files.filter((file) => file.cut_off_at_row).map((file) => (
          <p key={file.sha256} className="ask"><strong>{file_names[file.sha256]} is incomplete.</strong> The venue cut it off at row {file.cut_off_at_row}. It proves no absence.</p>
        ))}
        {content.not_compared.map((line) => <p key={line}>{line}</p>)}
        {earlier && (
          <div className="since">
            <h3>Since the earlier result</h3>
            <p>
              {earlier.added.length ? `Added: ${earlier.added.join(', ')}. ` : 'No file was added. '}
              {earlier.lines.reduce((sum, l) => sum + l.new, 0)} findings are new, {earlier.lines.reduce((sum, l) => sum + l.changed, 0)} changed,
              {' '}{earlier.lines.reduce((sum, l) => sum + l.same, 0)} stayed the same{earlier.gone > 0 && `, ${earlier.gone} are gone`}.
            </p>
            {earlier.software !== content.software && <p>The earlier result came from version {earlier.software}, this one from {content.software}. A change can also come from that. {earlier.explanation}</p>}
            <label><input type="checkbox" checked={onlyNew} onChange={(event) => setOnlyNew(event.target.checked)} /> List only findings that are new or changed</label>
          </div>
        )}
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
                          className={`count ${outcome}`} aria-pressed={active} disabled={!(onlyNew ? fresh(line, outcome) : line[outcome])}
                          aria-label={`${LABEL[outcome]}: ${line[outcome]}, ${COMPARISON[line.comparison]!.title}, ${line.records}s`}
                          onClick={() => setChoice({ comparison: line.comparison, records: line.records, outcome })}
                        >
                          {line[outcome].toLocaleString('en')}{fresh(line, outcome) > 0 && ` (${fresh(line, outcome)} new)`}
                        </button>
                      </td>
                    )
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        )}
        <Fees check={content.fee_check} />
        <Save hash={sha256} />
      </section>
      {choice && <Findings key={JSON.stringify(choice) + onlyNew} sha256={sha256} choice={choice} names={file_names} onlyNew={onlyNew} />}
      <section>
        <h2>What each file can prove</h2>
        <p>"Missing" is only said where a file is complete. An export or a log cannot show this by itself: it may have been filtered. Only you can state it, for a period and for the markets it holds.</p>
        {content.files.map((file) => <Period key={file.sha256} file={file} name={file_names[file.sha256] ?? ''} all={content.files} settings={props.settings} onSettings={props.onSettings} onRename={props.onRename} />)}
      </section>
      {content.notes.length + content.about.length > 0 && (
        <section>
          <h2>Data quality</h2>
          <ul>
            {content.about.map((line) => <li key={line}>{line}</li>)}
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

function Fees({ check }: { check: Overview['content']['fee_check'] }) {
  if (!check.equal && !check.different && !check.unchecked.length) return null
  return (
    <div className="fees">
      <h3>Fees of linked fills</h3>
      <ul>
        <li>{check.equal} compared and equal</li>
        <li>{check.different} compared and different</li>
        {check.unchecked.map(({ reason, findings }) => <li key={reason}><strong>{findings} not checked.</strong> {reason}</li>)}
      </ul>
    </div>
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
      <p id="private"><strong>Keep saved files private.</strong> They hold prices, sizes, times, identifiers, your settings and original rows from your files.</p>
      <button aria-describedby="private" onClick={() => save('html')}>Save report</button>
      <button aria-describedby="private" className="second" onClick={() => save('json')}>Save full result as JSON</button>
      <span className="hint">Result hash <code title={hash}>{hash.slice(0, 16)}</code>. The same files and settings always give the same hash.</span>
      {problem && <p role="alert">{problem}</p>}
    </div>
  )
}

function Findings({ sha256, choice, names, onlyNew }: { sha256: string; choice: Choice; names: Record<string, string>; onlyNew: boolean }) {
  const [start, setStart] = useState(0)
  const [page, setPage] = useState<{ total: number; findings: Finding[] } | null>(null)
  const heading = useRef<HTMLHeadingElement>(null)
  const turn = (to: number) => { setStart(to); heading.current?.focus() } // the list starts again at its top
  useEffect(() => {
    let current = true
    void ask<string>({ call: 'page', sha256, ...choice, start, count: PAGE, onlyNew })
      .then((text) => { if (current) setPage(JSON.parse(text)) }, () => {}) // refused only when the files just changed
    return () => { current = false }
  }, [sha256, choice, start, onlyNew])
  if (!page || !page.total) return null
  const end = Math.min(start + PAGE, page.total)
  return (
    <section>
      <h2 ref={heading} tabIndex={-1}>{LABEL[choice.outcome]}: {COMPARISON[choice.comparison]!.title}, {choice.records}s</h2>
      <p>{MEANING[choice.outcome]}</p>
      <div className="findings">
        {page.findings.map((finding, index) => <Item key={start + index} finding={finding} names={names} />)}
      </div>
      {page.total > PAGE && (
        <nav className="pages">
          <button className="second" disabled={!start} onClick={() => turn(start - PAGE)}>Previous</button>
          <span>{start + 1} to {end} of {page.total.toLocaleString('en')}</span>
          <button className="second" disabled={end >= page.total} onClick={() => turn(start + PAGE)}>Next</button>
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
        {finding.since && <em> {finding.since}</em>}
        <span>{finding.message || (finding.fee?.state === 'unchecked' ? 'Everything that was compared agrees.' : 'All fields that both sides give agree.')}</span>
        {finding.fee?.state === 'unchecked' && <span className="unchecked">Fee not checked. {finding.fee.reason}</span>}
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

function Period(props: { file: SourceFile; name: string; all: SourceFile[]; settings: Settings; onSettings: (settings: Settings) => void; onRename: (file: string) => void }) {
  const { file, settings, all } = props
  const own = settings.files[file.sha256] ?? {}
  const known = own.complete_scope
  const { fills, orders, events } = file.records
  const kinds = [...(fills ? ['fill'] : []), ...(orders ? ['order'] : [])]
  const markets = [...new Set(all.flatMap(({ instruments }) => instruments))].sort()
  const [from, setFrom] = useState(own.complete_from?.slice(0, 10) ?? file.first_record.slice(0, 10))
  const [to, setTo] = useState(own.complete_to ? dayAfter(own.complete_to, -1) : file.last_record.slice(0, 10))
  const [records, setRecords] = useState(known?.records ?? (kinds.length === 1 ? kinds : []))
  const [accounts, setAccounts] = useState(known ? (known.accounts === 'in_file' ? file.accounts : known.accounts) : file.accounts.length === 1 ? file.accounts : [])
  const [filtered, setFiltered] = useState(known && known.instruments !== 'all')
  const [chosen, setChosen] = useState(known && known.instruments !== 'all' ? known.instruments : [])
  const complete = records.length > 0 && accounts.length > 0 && filtered !== undefined && (!filtered || chosen.length > 0)
  const change = (next: object) => props.onSettings({ ...settings, files: { ...settings.files,
    [file.sha256]: { ...own, complete_from: undefined, complete_to: undefined, complete_scope: undefined, ...next } } })
  const state = () => {
    const everyAccount = file.accounts.every((account) => accounts.includes(account))
    const scope: Scope = { records: kinds.filter((kind) => records.includes(kind)), instruments: filtered ? [...chosen].sort() : 'all',
      ...(everyAccount ? { accounts: 'in_file' } : { accounts: [...accounts].sort(), files: all.map(({ sha256 }) => sha256).sort() }) }
    change({ complete_from: `${from}T00:00:00Z`, complete_to: `${dayAfter(to, 1)}T00:00:00Z`, complete_scope: scope })
  }
  return (
    <form className="period" onSubmit={(event) => { event.preventDefault(); if (complete) state() }}>
      <h3>{props.name}: {file.role === 'own' ? 'own log' : 'venue file'}</h3>
      <p>{fills} fills, {orders} orders, {events} order events{file.accounts.length > 1 && `, ${file.accounts.length} accounts`}{file.ignored_fields.length > 0 && `. Ignored on your instruction: ${file.ignored_fields.join(', ')}`}</p>
      {own.mapping && <p>You named the columns of this file. <button type="button" className="link" onClick={() => props.onRename(file.sha256)}>Change that</button></p>}
      {Object.entries(file.coverage).map(([kind, c]) => (
        <p key={kind}>Complete for {kind}s from {c.from} to {c.to}, for {c.instruments === 'all' ? 'every market' : c.instruments.join(', ') || 'no market'}
          {file.accounts.length > 1 && `, ${c.accounts.join(', ') || 'no account'}`}. {c.basis}</p>
      ))}
      {own.complete_from && !Object.keys(file.coverage).length && <p className="ask">The stated period proves nothing yet. Say below what it holds for.</p>}
      {file.cut_off_at_row ? <p>The venue cut this file off, so it cannot be complete. Export shorter periods instead.</p> : <>
        <div className="row">
          <span>This file holds every record from</span>
          <input type="date" required value={from} onChange={(event) => setFrom(event.target.value)} aria-label="First complete day, UTC" />
          <span>to</span>
          <input type="date" required min={from} value={to} onChange={(event) => setTo(event.target.value)} aria-label="Last complete day, UTC" />
          <span>(UTC days)</span>
        </div>
        {kinds.length > 1 && <Several title="Of which kind?" options={kinds} show={(kind) => `${kind}s`} chosen={records} onChange={setRecords} />}
        {file.accounts.length > 1 && <Several title="Of which accounts?" options={file.accounts} chosen={accounts} onChange={setAccounts} />}
        <fieldset>
          <legend>Of which markets?</legend>
          <label><input type="radio" name="markets" checked={filtered === false} onChange={() => setFiltered(false)} /> All of them. The file was not filtered</label>
          <label><input type="radio" name="markets" checked={filtered === true} onChange={() => setFiltered(true)} /> Only some</label>
        </fieldset>
        {filtered && <Several title="Complete for these markets" options={markets} chosen={chosen} onChange={setChosen} />}
        <div className="row">
          <button className="second" disabled={!complete}>Yes, that is true</button>
          {own.complete_from && <button type="button" className="link" onClick={() => change({})}>Take back</button>}
          {!complete && <span className="hint">Answer every line first.</span>}
        </div>
      </>}
    </form>
  )
}

function Several(props: { title: string; options: string[]; show?: (option: string) => string; chosen: string[]; onChange: (chosen: string[]) => void }) {
  const { options, chosen } = props
  return (
    <fieldset>
      <legend>{props.title}</legend>
      <div className="several">
        {options.map((option) => (
          <label key={option}>
            <input type="checkbox" checked={chosen.includes(option)}
              onChange={(event) => props.onChange(event.target.checked ? [...chosen, option] : chosen.filter((c) => c !== option))} /> {props.show?.(option) ?? option}
          </label>
        ))}
      </div>
    </fieldset>
  )
}

function dayAfter(day: string, days: number) {
  const date = new Date(`${day.slice(0, 10)}T00:00:00Z`)
  date.setUTCDate(date.getUTCDate() + days)
  return date.toISOString().slice(0, 10)
}
