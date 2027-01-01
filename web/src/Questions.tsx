import { useState } from 'react'
import type { Answer, Settings } from './types'

type Stopped = Extract<Answer, { problem: unknown }>

/** The import stopped. Some stops are questions the user can answer here. */
export function Questions(props: { answer: Stopped; names: Record<string, string>; settings: Settings; onAnswer: (settings: Settings) => void }) {
  const { problem } = props.answer
  const names = props.names
  const { file, fields, instruments, accounts, value } = problem.details
  const own = (file && props.settings.files[file]) || {}
  const answer = (next: object) => props.onAnswer({ ...props.settings, files: { ...props.settings.files, [file!]: { ...own, ...next } } })
  return (
    <section className={problem.kind === 'question' ? 'ask' : 'stop'} role="alert">
      <h2 tabIndex={-1}>{problem.kind === 'question' ? 'A question before we continue' : 'This file cannot be used'}</h2>
      {file && <p><strong>{names[file]}</strong></p>}
      <p>{problem.message}</p>
      {problem.code === 'unknown_field' && file && fields && (
        <button
          onClick={() => answer({ ignore_fields: [...(own.ignore_fields ?? []), ...fields] })}
        >
          Ignore {fields.length === 1 ? 'this field' : `these ${fields.length} fields`} and continue
        </button>
      )}
      {problem.code === 'unknown_field' && (
        <p>Ignored fields are not used in any check. Saved results still contain them in the original rows, unless one of the files holds account identifiers.</p>
      )}
      {problem.code === 'system_order_type' && file && value && (
        <>
          <button onClick={() => answer({ ordinary_types: [...(own.ordinary_types ?? []), value] })}>I know that “{value}” marks an ordinary fill</button>
          <p>Only confirm this if you know it. Your answer is written into the report. If you do not know it, stop here and report this one word.</p>
        </>
      )}
      {instruments && (
        <Choices
          items={instruments.map((i) => ({ ...i, label: `${i.name} in the own log is`, last: [i.name, 'not in the venue file'] }))}
          hint="Records with the same identifier use"
          onAnswer={(chosen) => props.onAnswer({ ...props.settings, instruments: { ...props.settings.instruments, ...chosen } })}
        />
      )}
      {accounts && (
        <Choices
          items={accounts.map((a) => ({ ...a, label: `The account that ${names[a.file]} ${a.name === 'not named' ? 'does not name' : 'means'}, first in row ${a.row}, is` }))}
          hint="Records with the same identifier are in"
          onAnswer={(meant) => props.onAnswer({ ...props.settings, accounts: { files: problem.details.files ?? [], names: meant } })}
        />
      )}
      {problem.kind === 'stopped' && <p>Nothing from any file was used. Remove the file above or choose another one.</p>}
    </section>
  )
}

type Item = { name: string; label: string; choices: string[]; suggestion: string | null; last?: [string, string] }

function Choices(props: { items: Item[]; hint: string; onAnswer: (chosen: Record<string, string>) => void }) {
  const [chosen, setChosen] = useState<Record<string, string>>({})
  const complete = props.items.every(({ name }) => chosen[name])
  return (
    <form onSubmit={(event) => { event.preventDefault(); props.onAnswer(chosen) }}>
      {props.items.map(({ name, label, choices, suggestion, last }) => (
        <label key={name} className="row">
          <span>{label}</span>
          <select value={chosen[name] ?? ''} onChange={(event) => setChosen({ ...chosen, [name]: event.target.value })}>
            <option value="" disabled>choose</option>
            {choices.map((choice) => <option key={choice} value={choice}>{choice}</option>)}
            {last && <option value={last[0]}>{last[1]}</option>}
          </select>
          {suggestion && <span className="hint">{props.hint} {suggestion}.</span>}
        </label>
      ))}
      <button disabled={!complete}>Continue</button>
    </form>
  )
}
