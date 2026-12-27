import { useEffect, useRef, useState } from 'react'
import { ask } from './core'
import { EXAMPLE, EXAMPLE_SETTINGS } from './example'
import { Files, Import } from './Import'
import { Mapping } from './Mapping'
import { Questions } from './Questions'
import { Results } from './Results'
import type { Answer, Settings } from './types'

const MAX_FILE_BYTES = 100_000_000 // as in reading.py; one byte more lets the core say that the file is too large
const EMPTY: Settings = { instruments: {}, files: {} }

export function App() {
  const [runtime, setRuntime] = useState<'loading' | 'ready' | string>('loading')
  const [files, setFiles] = useState<File[]>([])
  const [settings, setSettings] = useState<Settings>(EMPTY)
  const [answer, setAnswer] = useState<Answer | null>(null)
  const [busy, setBusy] = useState(false)
  const [memory, setMemory] = useState(0)
  const [renaming, setRenaming] = useState<string | null>(null) // the file whose mapping is being changed
  const latest = useRef(0)

  useEffect(() => {
    ask({ call: 'start' }).then(() => setRuntime('ready'), (error: Error) => setRuntime(error.message))
  }, [])

  async function run(nextFiles: File[], nextSettings: Settings) {
    const turn = ++latest.current
    setFiles(nextFiles)
    setSettings(nextSettings)
    setAnswer(null)
    setRenaming(null)
    if (!nextFiles.length) return setBusy(false)
    setBusy(true)
    try {
      // Only in the test build that proves the privacy test can fail. Removed from every other build.
      if (import.meta.env.MODE === 'leak') void fetch(`./?leak=${encodeURIComponent(nextFiles[0]!.name)}`)
      const buffers = await Promise.all(nextFiles.map((file) => file.slice(0, MAX_FILE_BYTES + 1).arrayBuffer()))
      if (turn !== latest.current) return // the files changed while these were being read
      const reply = await ask<{ text: string; memory: number }>(
        { call: 'analyze', names: nextFiles.map((file) => file.name), buffers, settings: JSON.stringify(nextSettings) },
        buffers,
      )
      if (turn === latest.current) {
        setMemory(reply.memory)
        const next = JSON.parse(reply.text) as Answer
        setAnswer(next)
        setSettings(next.settings) // a saved result among the files brings its own answers
      }
    } catch (error) {
      if (turn === latest.current) setRuntime(`The calculation stopped: ${(error as Error).message}`)
    } finally {
      if (turn === latest.current) setBusy(false)
    }
  }

  const unclear = answer && 'problem' in answer && answer.problem.code === 'mapping' ? answer.problem : undefined
  const toName = renaming ?? unclear?.details.file
  const remove = (index: number) => run(files.filter((_, i) => i !== index), files.length === 1 ? EMPTY : settings)

  if (runtime !== 'loading' && runtime !== 'ready')
    return <main><h1>Trading record check</h1><p role="alert" className="stop">{runtime} Reload the page to start again.</p></main>

  return (
    <main>
      <header>
        <h1>Trading record check</h1>
        <p>Compare an exchange export with your own order log. Your files are read on this device and are not sent anywhere.</p>
      </header>
      <Import
        disabled={runtime === 'loading' || busy}
        onFiles={(added) => run([...files, ...added], settings)}
        onExample={() => run(EXAMPLE(), EXAMPLE_SETTINGS)}
      />
      <Files files={files} onRemove={remove} />
      <p role="status" className="status">
        {runtime === 'loading' ? 'Preparing the calculation part, about 14 MB the first time.' : busy ? 'Checking the records.' : ''}
      </p>
      {answer && toName && (
        <Mapping
          key={toName} file={toName} name={answer.file_names[toName] ?? ''} problem={unclear} known={settings.files[toName]?.mapping}
          onDone={(mapping) => run(files, { ...settings, files: { ...settings.files, [toName]: { ...settings.files[toName], mapping } } })}
          onCancel={renaming ? () => setRenaming(null) : undefined}
        />
      )}
      {answer && 'problem' in answer && !unclear && (
        <Questions answer={answer} settings={settings} onAnswer={(next) => run(files, next)} />
      )}
      {answer && 'content' in answer && !renaming && (
        <div data-memory={memory}>
          <Results key={answer.sha256} overview={answer} settings={settings} onSettings={(next) => run(files, next)} onRename={setRenaming} />
        </div>
      )}
    </main>
  )
}
