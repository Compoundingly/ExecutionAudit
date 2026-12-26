import type { Request } from './worker'

type Payload = Request extends infer R ? (R extends { id: number } ? Omit<R, 'id'> : never) : never

const worker = new Worker(new URL('./worker.ts', import.meta.url), { type: 'module' })
const waiting = new Map<number, { resolve: (value: any) => void; reject: (reason: Error) => void }>()
let last = 0

worker.onmessage = ({ data }) => {
  const entry = waiting.get(data.id)
  waiting.delete(data.id)
  if (data.error === undefined) entry?.resolve(data.result)
  else entry?.reject(new Error(data.error))
}
worker.onerror = () => {
  for (const entry of waiting.values()) entry.reject(new Error('The calculation part could not start.'))
  waiting.clear()
}

/** Ask the Python core for something. Calls are answered one after the other. */
export function ask<T>(request: Payload, transfer: Transferable[] = []): Promise<T> {
  return new Promise((resolve, reject) => {
    waiting.set(++last, { resolve, reject })
    worker.postMessage({ ...request, id: last }, transfer)
  })
}
