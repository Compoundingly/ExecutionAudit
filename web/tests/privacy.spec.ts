// R4 and GA-8: imported records never leave the device.
import { spawn } from 'node:child_process'
import { once } from 'node:events'
import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { expect, test, type BrowserContext, type Page } from '@playwright/test'
import { choose, KRAKEN, open, OWN, saved, stateComplete, upload } from './helpers'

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
  await expect(page.getByRole('heading', { name: 'Venue: File 1, row 2' })).toBeVisible()
  await stateComplete(page)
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

test('names of files and protected columns are shown nowhere, from the first moment to the saved files', async ({ page }) => {
  const NAME = 'SYNNAME4K'
  const HIDDEN = /SYNNAME4K|SYN-(CLIENT|ORDER|SUB|USER)-/
  const header = 'client_id,fee,is_bid,is_maker,order_id,price,quantity,subaccount_id,symbol,system_order_type,timestamp,trade_id,user_id,fee_asset'
  const row = (trade: string) => `SYN-CLIENT-7${trade},0.01,true,false,SYN-ORDER-9${trade},10,2,SYN-SUB-4,SYN_USDC,USER,2026-01-05T09:00:0${trade}.250+00:00,${trade},SYN-USER-1,USDC`
  const venue = upload(`${NAME}_trades.csv`, [header, row('1'), row('2')].join('\n'))
  const log = upload(`${NAME}-log.csv`, `${OWN}\nfill,2026-01-05T09:00:01Z,SYN_USDC,buy,3,10,SYN-ORDER-91,1\n`)
  const bad = upload(`${NAME}-bad.csv`, `${KRAKEN}\nbroken`)
  /** Visible text, everything a screen reader is told, and every attribute. */
  const clean = async (moment: string) => {
    expect(await page.locator('body').ariaSnapshot(), moment).not.toMatch(HIDDEN)
    expect(await page.evaluate(() => document.documentElement.outerHTML + document.title), moment).not.toMatch(HIDDEN)
  }
  // The answers of the calculation wait until the test lets them through.
  await page.addInitScript(() => {
    const post = Worker.prototype.postMessage
    Worker.prototype.postMessage = function (this: Worker, message: any, transfer: any) {
      const send = () => post.call(this, message, transfer)
      if (message.call === 'analyze' && (window as any).hold) (window as any).release = send
      else send()
    }
  })
  await open(page)
  await page.evaluate(() => { (window as any).hold = true })
  await choose(page, venue, log, bad)
  await expect(page.getByRole('button', { name: 'Remove Input 3' })).toBeVisible()
  await expect.poll(() => page.evaluate(() => !!(window as any).release)).toBe(true)
  await clean('before the first answer')
  await page.evaluate(() => { (window as any).hold = false; (window as any).release() })
  await expect(page.getByRole('alert')).toContainText('Input 3')
  await clean('after a file that cannot be read')
  await page.getByRole('button', { name: 'Remove Input 3' }).click()
  await clean('while a file is removed')
  await expect(page.getByText('Input 2: own log with 1 records')).toBeVisible()
  await page.getByRole('button', { name: /^Conflict: 1/ }).click()
  await page.locator('details').first().click()
  await clean('with a result and an open finding')

  // The notice comes before both buttons, also for a screen reader.
  for (const name of ['Save report', 'Save full result as JSON'])
    await expect(page.getByRole('button', { name })).toHaveAccessibleDescription(/^Keep saved files private\. They hold prices/)
  expect(await page.evaluate(() => {
    const notice = document.getElementById('private')!, buttons = [...notice.parentElement!.querySelectorAll('button')]
    return buttons.length === 2 && buttons.every((b) => notice.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING)
  })).toBe(true)
  const json = await saved(page, 'Save full result as JSON')
  for (const file of [json, await saved(page, 'Save report')]) expect(file.toString()).not.toMatch(HIDDEN)

  // Continuing asks for the missing file without its name, also for a result of 0.1.0rc2, which still holds names.
  await page.reload()
  await open(page)
  await choose(page, { name: `${NAME}.json`, mimeType: 'application/json', buffer: json }, log)
  await expect(page.getByRole('alert')).toContainText('backpack-trades-csv, 2 records')
  await clean('while a file of an earlier result is missing')
  const old = readFileSync(join(import.meta.dirname, '../../tests/saved/synthetic-result-0.1.0rc2-automatic-period.json'))
  expect(old.toString()).toContain('SYNNAMEMARKER')
  await page.reload()
  await open(page)
  await choose(page, { name: `${NAME}.json`, mimeType: 'application/json', buffer: old })
  await expect(page.getByRole('alert')).toContainText('hyperliquid-fills-json, 2 records')
  expect(await page.evaluate(() => document.documentElement.outerHTML)).not.toContain('SYNNAME')
})
