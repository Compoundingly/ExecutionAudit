/// <reference lib="webworker" />
// Runs the Python core away from the page, so the page keeps responding.
import type { loadPyodide as Load, PyodideAPI } from 'pyodide'

const sources = import.meta.glob<string>('../../src/execution_audit/**/*.py', {
  query: '?raw', import: 'default', eager: true,
})

export type Request =
  | { id: number; call: 'start' }
  | { id: number; call: 'analyze'; names: string[]; buffers: ArrayBuffer[]; settings: string }
  | { id: number; call: 'page'; sha256: string; comparison: string; records: string; outcome: string; start: number; count: number; onlyNew: boolean }
  | { id: number; call: 'columns'; sha256: string; separator: string }
  | { id: number; call: 'save'; sha256: string; kind: 'json' | 'html' }

let python: PyodideAPI
let session: any

async function start() {
  const base = new URL(/* @vite-ignore */ '../pyodide/', self.location.href).href
  const { loadPyodide } = (await import(/* @vite-ignore */ `${base}pyodide.mjs`)) as { loadPyodide: typeof Load }
  python = await loadPyodide({ indexURL: base })
  for (const [path, text] of Object.entries(sources)) {
    const target = `/core/${path.slice(path.indexOf('execution_audit/'))}`
    python.FS.mkdirTree(target.slice(0, target.lastIndexOf('/')))
    python.FS.writeFile(target, text)
  }
  session = python.runPython(
    'import sys; sys.path.insert(0, "/core"); from execution_audit.session import Session; Session()',
  )
  return { python: python.version, memory: memory() }
}

const memory = () => (python as any)._module.HEAPU8.length as number

function analyze(request: Extract<Request, { call: 'analyze' }>) {
  const names = python.toPy(request.names)
  const buffers = python.toPy(request.buffers.map((buffer) => new Uint8Array(buffer)))
  try {
    return { text: session.analyze(names, buffers, request.settings) as string, memory: memory() }
  } finally {
    names.destroy()
    buffers.destroy()
  }
}

function save(sha256: string, kind: 'json' | 'html') {
  const saved = session.save(sha256, kind)
  try {
    return saved.toJs() as Uint8Array<ArrayBuffer>
  } finally {
    saved.destroy()
  }
}

self.onmessage = async ({ data }: MessageEvent<Request>) => {
  try {
    let result: unknown
    if (data.call === 'start') result = await start()
    else if (data.call === 'analyze') result = analyze(data)
    else if (data.call === 'page')
      result = session.page(data.sha256, data.comparison, data.records, data.outcome, data.start, data.count, data.onlyNew)
    else if (data.call === 'columns') result = session.columns(data.sha256, data.separator)
    else result = save(data.sha256, data.kind)
    self.postMessage({ id: data.id, result })
  } catch (error) {
    self.postMessage({ id: data.id, error: String(error) })
  }
}
