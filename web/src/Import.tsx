import { useState } from 'react'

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

export function Files({ files, onRemove }: { files: File[]; onRemove: (index: number) => void }) {
  if (!files.length) return null
  return (
    <ul className="files">
      {files.map((file, index) => (
        <li key={index}>
          <span>{file.name}</span>
          <button className="link" onClick={() => onRemove(index)} aria-label={`Remove ${file.name}`}>Remove</button>
        </li>
      ))}
    </ul>
  )
}
