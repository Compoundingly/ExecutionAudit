// R4 and GA-8: imported records never leave the device.
import { spawn } from 'node:child_process'
import { once } from 'node:events'
import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { expect, test, type BrowserContext, type Page } from '@playwright/test'
import { choose, KRAKEN, open, OWN, saved, upload } from './helpers'

const MARKER = 'SYNMARKER7Q'
const files = [
  upload(`${MARKER}-file.csv`, `${KRAKEN}\n${MARKER}T1,${MARKER}O1,${MARKER}USD,2026-01-05 09:00:00,buy,limit,71234.5,1,0,1,0,,\n`),
  upload(`${MARKER}-log.csv`, `${OWN}\nfill,2026-01-05T09:00:00Z,${MARKER}/USD,buy,2,71234.5,${MARKER}O1,${MARKER}T1\n`),
]

/** Everything the browser sends or opens, for the page and its workers. */
function record(context: BrowserContext, page: Page) {
  const seen: string[] = []
  context.on('request', (request) => seen.push(`${request.method()} ${request.url()} ${request.postData() ?? ''}`))
  page.on('websocket', (socket) => seen.push(`socket ${socket.url()}`))
  page.on('worker', (worker) => seen.push(`worker ${worker.url()}`))
  context.on('serviceworker', (worker) => seen.push(`service worker ${worker.url()}`))
  context.on('page', (other) => seen.push(`page ${other.url()}`))
  return seen
}

async function workflow(page: Page) {
  await choose(page, ...files)
  await page.getByLabel(`${MARKER}/USD in the own log is`).selectOption(`${MARKER}USD`)
  await page.getByRole('button', { name: 'Continue' }).click()
  await page.getByRole('button', { name: /^Conflict: 1/ }).click()
  await page.locator('details').first().click()
  await expect(page.getByRole('heading', { name: `Venue: ${MARKER}-file.csv, row 2` })).toBeVisible()
  await page.getByRole('button', { name: 'Yes, that is true' }).first().click()
  await expect(page.getByRole('button', { name: 'Take back' })).toHaveCount(1)
  expect((await saved(page, 'Save report')).toString()).toContain(MARKER)
  expect((await saved(page, 'Save full result as JSON')).toString()).toContain(MARKER)
}

const dist = join(import.meta.dirname, '../dist')
const origin = (page: Page) => new URL(page.url()).origin

test('the served files are the built ones, with the security headers', async ({ page, request, baseURL }) => {
  await page.goto('./')
  for (const name of readdirSync(dist, { recursive: true, withFileTypes: true }).filter((e) => e.isFile()).map((e) => join(e.parentPath, e.name).slice(dist.length + 1))) {
    const response = await request.get(new URL(name, baseURL).href)
    expect(response.ok(), name).toBe(true)
    expect((await response.body()).equals(readFileSync(join(dist, name))), name).toBe(true)
  }
  const headers = (await request.get(baseURL!)).headers()
  const policy = /Content-Security-Policy" content="([^"]+)"/.exec(readFileSync(join(dist, 'index.html'), 'utf8'))![1]
  expect(headers['content-security-policy']).toBe(`${policy}; frame-ancestors 'none'`)
  expect(headers['x-content-type-options']).toBe('nosniff')
  expect(headers['referrer-policy']).toBe('no-referrer')
  expect(headers['set-cookie']).toBeUndefined()
})

test('no request after the import, and nothing outside the own origin at any time', async ({ context, page }) => {
  const seen = record(context, page)
  await open(page)
  expect(seen.length).toBeGreaterThan(5)
  const own = [` ${origin(page)}/`, ` blob:${origin(page)}/`]
  expect(seen.filter((entry) => !own.some((start) => entry.includes(start)))).toEqual([])
  const before = seen.length
  await workflow(page)
  await page.waitForTimeout(1000)
  // The saved files are blob addresses inside the page, not requests.
  expect(seen.slice(before).filter((entry) => !entry.includes(' blob:'))).toEqual([])
  expect(seen.join('\n')).not.toContain(MARKER)
  expect(page.url()).not.toContain(MARKER)
})

test('the whole workflow runs without network or server @local', async ({ context, page, browserName }) => {
  const server = spawn('node', ['serve.mjs'], { env: { ...process.env, PORT: '4175' }, stdio: ['ignore', 'pipe', 'inherit'] })
  try {
    await once(server.stdout, 'data')
    await open(page, 'http://localhost:4175/')
  } finally {
    server.kill()
    await once(server, 'exit')
  }
  // The offline switch of the test tool's WebKit also stops it from reading the chosen files.
  // There the stopped server alone shows that nothing is loaded later.
  if (browserName !== 'webkit') await context.setOffline(true)
  expect(await page.evaluate(() => fetch('./index.html').then(() => 'answered', () => 'no answer'))).toBe('no answer')
  await workflow(page)
})

test('nothing stays in browser storage', async ({ context, page }) => {
  await open(page)
  await workflow(page)
  await page.close()
  const next = await context.newPage()
  await next.goto('./')
  const stored = await next.evaluate(async () => ({
    local: { ...localStorage }, session: { ...sessionStorage }, cookies: document.cookie,
    databases: indexedDB.databases ? await indexedDB.databases() : [],
    caches: await caches.keys(), workers: (await navigator.serviceWorker.getRegistrations()).length,
    folder: await navigator.storage.getDirectory().then(async (d) => { const n = []; for await (const k of (d as any).keys()) n.push(k); return n }, () => []),
  }))
  expect(stored).toEqual({ local: {}, session: {}, cookies: '', databases: [], caches: [], workers: 0, folder: [] })
  expect(JSON.stringify(await context.storageState())).not.toContain(MARKER)
})

test('the security policy refuses every other destination', async ({ page }) => {
  await open(page)
  const refused = await page.evaluate(async () => {
    const blocked: string[] = []
    document.addEventListener('securitypolicyviolation', (event) => blocked.push(`${event.effectiveDirective} ${event.blockedURI.replace(/\/$/, '')}`))
    const away = 'https://example.com/'
    await fetch(away).catch(() => {})
    navigator.sendBeacon(away)
    try { new WebSocket('wss://example.com/') } catch { /* some engines refuse at once */ }
    new Image().src = away
    const frame = document.createElement('iframe')
    frame.src = away
    document.body.append(frame)
    const script = document.createElement('script')
    script.src = away
    document.body.append(script)
    await new Promise((done) => setTimeout(done, 500))
    return blocked
  })
  // Fetch and beacon, socket, image, frame, script. Two policies apply, in the page and in the header.
  expect([...new Set(refused)].sort()).toEqual([
    'connect-src https://example.com', 'connect-src wss://example.com', 'frame-src https://example.com',
    'img-src https://example.com', 'script-src-elem https://example.com',
  ])
})

test('negative control: the recording catches a deliberate leak @local', async ({ context, page }) => {
  // dist-leak is the same app, built with one line that sends the file name to its own server.
  const seen = record(context, page)
  await open(page, 'http://localhost:4174/')
  await workflow(page)
  await expect.poll(() => seen.join('\n')).toContain(MARKER)
})
