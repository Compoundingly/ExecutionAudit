// R3: how long from choosing files to seeing findings, in the built app in a real browser?
//   npm run build && node bench/speed.mjs chromium 5
// All records are synthetic. Each run uses a fresh browser. Times include reading, import, checks and display.
import { spawn } from 'node:child_process'
import { cpus, totalmem } from 'node:os'
import { fileURLToPath } from 'node:url'
import * as engines from '@playwright/test'

const [engine = 'chromium', runs = '5'] = process.argv.slice(2)
const SIZES = [10_000, 50_000, 200_000]
const folder = fileURLToPath(new URL('..', import.meta.url))

function files(count) {
  const venue = ['txid,ordertxid,pair,time,type,ordertype,price,cost,fee,vol,margin,misc,ledgers']
  const own = ['record,time,instrument,side,quantity,price,order_id,trade_id']
  for (let i = 0; i < count; i++) {
    const time = new Date(1767603600000 + i * 1000).toISOString().slice(0, 19)
    const price = (50_000 + ((i * 7919) % 10_000) / 10).toFixed(1)
    const quantity = `0.${String(((i * 104_729) % 99_999_999) + 1).padStart(8, '0')}`
    venue.push(`SYN-T${i},SYN-O${(i / 3) | 0},SYNUSD,${time.replace('T', ' ')}.1234,buy,limit,${price},1,0.5,${quantity},0,,`)
    if (i % 100) own.push(`fill,${time}.123Z,SYNUSD,buy,${quantity},${price},SYN-O${(i / 3) | 0},SYN-T${i}`)
  }
  return { venue: venue.join('\n'), own: own.join('\n') }
}

async function measure(count, withOwn) {
  const browser = await engines[engine].launch()
  const page = await browser.newPage()
  const opened = performance.now()
  await page.goto('http://localhost:4173/')
  await page.waitForFunction(() => !document.querySelector('input[type=file]').disabled)
  const load = performance.now() - opened
  const text = files(count)
  // Built inside the page, because a test tool cannot hand over files above 50 MB.
  const result = await page.evaluate(async ({ venue, own }) => {
    const input = document.querySelector('input[type=file]')
    const list = new DataTransfer()
    list.items.add(new File([venue], 'synthetic-venue.csv'))
    if (own) list.items.add(new File([own], 'synthetic-own.csv'))
    let gap = 0, last = performance.now(), done = false
    const beat = () => { const now = performance.now(); gap = Math.max(gap, now - last); last = now; if (!done) setTimeout(beat, 10) }
    beat()
    const start = performance.now()
    input.files = list.files
    input.dispatchEvent(new Event('change', { bubbles: true }))
    while (!document.querySelector('[data-memory]')) await new Promise((next) => setTimeout(next, 20))
    const time = performance.now() - start
    done = true
    return { time, gap, memory: Number(document.querySelector('[data-memory]').dataset.memory) }
  }, withOwn ? text : { venue: text.venue })
  const version = browser.version()
  await browser.close()
  return { load, ...result, version }
}

const server = spawn('node', ['serve.mjs'], { cwd: folder })
await new Promise((ready) => server.stdout.once('data', ready))
try {
  console.log(`${cpus()[0].model.trim()}, ${cpus().length} cores, ${Math.round(totalmem() / 2 ** 30)} GB, ${runs} runs each`)
  let version
  for (const withOwn of [false, true])
    for (const count of SIZES) {
      const all = []
      for (let run = 0; run < Number(runs); run++) all.push(await measure(count, withOwn))
      version = all[0].version
      const [load, time, gap, memory] = ['load', 'time', 'gap', 'memory'].map((key) => all.map((r) => r[key]).sort((a, b) => a - b))
      const middle = (list) => list[(list.length - 1) >> 1]
      const s = (ms) => (ms / 1000).toFixed(1)
      console.log(`| ${engine} ${version} | ${count.toLocaleString('en')} ${withOwn ? 'and an own log of the same length' : 'alone'} | ${s(middle(load))} / ${s(load.at(-1))} | ${s(middle(time))} / ${s(time.at(-1))} | ${Math.round(gap.at(-1))} | ${Math.round(memory.at(-1) / 1e6)} |`)
    }
} finally {
  server.kill()
}
