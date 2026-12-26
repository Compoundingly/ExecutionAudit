import { cpSync, mkdirSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { defineConfig } from 'vite'

const here = (path: string) => fileURLToPath(new URL(path, import.meta.url))
const RUNTIME = ['pyodide.mjs', 'pyodide.asm.mjs', 'pyodide.asm.wasm', 'python_stdlib.zip', 'pyodide-lock.json']

// The Python runtime is served from the app's own origin, like every other file.
mkdirSync(here('./public/pyodide'), { recursive: true })
for (const name of RUNTIME) cpSync(here(`./node_modules/pyodide/${name}`), here(`./public/pyodide/${name}`))

export default defineConfig({
  base: './',
  build: { target: 'es2023', modulePreload: { polyfill: false }, assetsInlineLimit: 0 },
  worker: { format: 'es' },
  server: { fs: { allow: [here('..')] } },
})
