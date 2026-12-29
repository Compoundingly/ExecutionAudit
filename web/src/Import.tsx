import { useState } from 'react'
import type { Overview } from './types'

/** A file the user chose, with the neutral label the page shows instead of its name. */
export type Chosen = { file: File; label: string }

export function Import(props: { disabled: boolean; onFiles: (files: File[]) => void; onExample: () => void }) {
  const [over, setOver] = useState(false)
  return (
    <section
      className={over ? 'drop over' : 'drop'}
      onDragOver={(event) => { event.preventDefault(); setOver(true) }}
      onDragLeave={() => setOver(false)}
      onDrop={(event) => {
        event.preventDefault()
        setOver(false)
        if (!props.disabled && event.dataTransfer.files.length) props.onFiles([...event.dataTransfer.files])
      }}
    >
      <label className="button">
        Choose files
        <input
          type="file" multiple accept=".csv,.json" disabled={props.disabled}
          onChange={(event) => {
            const chosen = [...(event.target.files ?? [])]
            event.target.value = ''
            if (chosen.length) props.onFiles(chosen)
          }}
        />
      </label>
      <span>or drop them here: Kraken or Backpack trades CSV, Hyperliquid or Backpack fills or order history JSON, own log CSV. To go on with an earlier analysis, choose its saved JSON result, its files and the new files together.</span>
      <button className="link" disabled={props.disabled} onClick={props.onExample}>Try it with invented data</button>
    </section>
  )
}

export function Files({ files, overview, onRemove }: { files: Chosen[]; overview: Overview | null; onRemove: (index: number) => void }) {
  if (!files.length) return null
  return (
    <>
      <ul className="files">
        {files.map(({ label }, index) => (
          <li key={label}>
            <span>{label}{overview && `: ${about(overview, index)}`}</span>
            <button className="link" onClick={() => onRemove(index)} aria-label={`Remove ${label}`}>Remove</button>
          </li>
        ))}
      </ul>
      <p className="hint">Numbered in the order you chose them. File names are not shown or saved, because they can hold an account or a name.</p>
    </>
  )
}

function about({ content, chosen }: Overview, index: number) {
  const file = content.files.find(({ sha256 }) => sha256 === chosen[index])
  if (!file) return 'the earlier result'
  const { fills, orders, events } = file.records
  return `${file.role === 'own' ? 'own log' : 'venue file'} with ${fills + orders + events} records, ${file.first_record.slice(0, 10)} to ${file.last_record.slice(0, 10)}. File ${file.number} in the result`
}
