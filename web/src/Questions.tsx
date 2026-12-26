import { useState } from 'react'
import type { Answer, Settings } from './types'

type Stopped = Extract<Answer, { problem: unknown }>

/** The import stopped. Some stops are questions the user can answer here. */
export function Questions(props: { answer: Stopped; settings: Settings; onAnswer: (settings: Settings) => void }) {
  const { problem, file_names } = props.answer
  const { file, fields, instruments } = problem.details
  return (
    <section className={problem.kind === 'question' ? 'ask' : 'stop'} role="alert">
      <h2>{problem.kind === 'question' ? 'A question before we continue' : 'This file cannot be used'}</h2>
      {file && <p><strong>{file_names[file]}</strong></p>}
      <p>{problem.message}</p>
      {problem.code === 'unknown_field' && file && fields && (
        <button
          onClick={() => {
            const own = props.settings.files[file] ?? {}
            const ignore_fields = [...(own.ignore_fields ?? []), ...fields]
            props.onAnswer({ ...props.settings, files: { ...props.settings.files, [file]: { ...own, ignore_fields } } })
          }}
        >
          Ignore {fields.length === 1 ? 'this field' : `these ${fields.length} fields`} and continue
        </button>
      )}
      {problem.code === 'unknown_field' && (
        <p>Ignored fields are not used in any check. Saved results still contain the complete original rows, these fields included.</p>
      )}
      {instruments && <Instruments {...props} instruments={instruments} />}
      {problem.kind === 'stopped' && <p>Nothing from any file was used. Remove the file above or choose another one.</p>}
    </section>
  )
}

function Instruments(props: {
  instruments: NonNullable<Stopped['problem']['details']['instruments']>
  settings: Settings
  onAnswer: (settings: Settings) => void
}) {
  const [chosen, setChosen] = useState<Record<string, string>>({})
  const complete = props.instruments.every(({ name }) => chosen[name])
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault()
        props.onAnswer({ ...props.settings, instruments: { ...props.settings.instruments, ...chosen } })
      }}
    >
      {props.instruments.map(({ name, choices, suggestion }) => (
        <label key={name} className="row">
          <span>{name} in the own log is</span>
          <select value={chosen[name] ?? ''} onChange={(event) => setChosen({ ...chosen, [name]: event.target.value })}>
            <option value="" disabled>choose</option>
            {choices.map((choice) => <option key={choice} value={choice}>{choice}</option>)}
            <option value={name}>not in the venue file</option>
          </select>
          {suggestion && <span className="hint">Records with the same identifier use {suggestion}.</span>}
        </label>
      ))}
      <button disabled={!complete}>Continue</button>
    </form>
  )
}
