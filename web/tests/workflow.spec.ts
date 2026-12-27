import { expect, test } from '@playwright/test'
import { execFileSync } from 'node:child_process'
import { mkdtempSync, readFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { choose, KRAKEN, open, OWN, saved, upload } from './helpers'

const examples = join(import.meta.dirname, '../../examples')
const example = (name: string) => upload(name, readFileSync(join(examples, name), 'utf8'))

test('two files lead to findings, the original row and the same report twice', async ({ page }) => {
  await open(page)
  await choose(page, example('synthetic-kraken-trades.csv'), example('synthetic-own-log.csv'))

  // The log says SYN/USD, the venue SYNUSD. The app asks instead of guessing.
  await expect(page.getByRole('heading', { name: 'A question before we continue' })).toBeVisible()
  await page.getByLabel('SYN/USD in the own log is').selectOption('SYNUSD')
  await page.getByRole('button', { name: 'Continue' }).click()

  // Without a stated period nothing is missing.
  const count = (outcome: string) => page.getByRole('button', { name: new RegExp(`^${outcome}: \\d+, Own log against venue, fills$`) })
  await expect(count('Conflict')).toHaveText('1')
  await expect(count('Missing')).toHaveText('0')
  // Not covered: T4 and T6 at the venue, T9 in the log. Ambiguous: the sale without identifiers and T5.
  await expect(count('Not covered')).toHaveText('3')
  await expect(count('Ambiguous')).toHaveText('2')
  await expect(count('Match')).toHaveText('2')

  // The conflict: sold at 101.20 at the venue, 101.30 in the log, rows 4 and 6.
  await count('Conflict').click()
  await page.locator('details').first().click()
  await expect(page.getByRole('cell', { name: '101.3', exact: true })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Own log: synthetic-own-log.csv, row 6' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Venue: synthetic-kraken-trades.csv, row 4' })).toBeVisible()
  await expect(page.getByText('151.80', { exact: true })).toBeVisible()

  // The user states that both files are complete for the day: the three become missing.
  for (const number of [0, 1]) {
    await page.getByRole('button', { name: 'Yes, that is true' }).nth(number).click()
    await expect(page.getByRole('button', { name: 'Take back' })).toHaveCount(number + 1)
  }
  await expect(count('Missing')).toHaveText('3')
  await expect(count('Not covered')).toHaveText('0')

  const [html, json] = [await saved(page, 'Save report'), await saved(page, 'Save full result as JSON')]
  await page.reload()
  await open(page)
  await choose(page, example('synthetic-own-log.csv'), example('synthetic-kraken-trades.csv'))
  await page.getByLabel('SYN/USD in the own log is').selectOption('SYNUSD')
  await page.getByRole('button', { name: 'Continue' }).click()
  for (const number of [0, 1]) {
    await page.getByRole('button', { name: 'Yes, that is true' }).nth(number).click()
    await expect(page.getByRole('button', { name: 'Take back' })).toHaveCount(number + 1)
  }
  expect((await saved(page, 'Save report')).equals(html)).toBe(true)
  expect((await saved(page, 'Save full result as JSON')).equals(json)).toBe(true)

  // GA-4: the command line gives the same bytes as the browser.
  const folder = mkdtempSync(join(tmpdir(), 'synthetic-'))
  const files = ['synthetic-kraken-trades.csv', 'synthetic-own-log.csv'].map((name) => join(examples, name))
  const day = ['2026-01-05T00:00:00Z', '2026-01-06T00:00:00Z']
  const run = () => execFileSync('python3', ['-m', 'execution_audit', ...files, '--instrument', 'SYN/USD', 'SYNUSD',
    '--complete', files[0]!, ...day, '--complete', files[1]!, ...day, '--json', join(folder, 'a.json'), '--html', join(folder, 'a.html')],
  { env: { ...process.env, PYTHONPATH: join(import.meta.dirname, '../../src') }, stdio: 'pipe' })
  expect(run).toThrow(expect.objectContaining({ status: 1 })) // 1 means conflicts or missing records were found
  expect(readFileSync(join(folder, 'a.json')).equals(json)).toBe(true)
  expect(readFileSync(join(folder, 'a.html')).equals(html)).toBe(true)
})

test('a file removed while it is still being read is in no result', async ({ page }) => {
  const log = upload('synthetic-own.csv', `${OWN}\nfill,2026-01-05T09:00:00Z,SYNUSD,buy,2,1,O1,SYNREMOVED\n`)
  await page.addInitScript((size) => {
    const read = Blob.prototype.arrayBuffer
    Blob.prototype.arrayBuffer = async function () {
      if (this.size === size) await new Promise((done) => { (window as any).finishReading = done })
      return read.call(this)
    }
  }, log.buffer.length)
  await open(page)
  await choose(page, example('synthetic-kraken-trades.csv'), log)
  await page.getByRole('button', { name: 'Remove synthetic-own.csv' }).click()
  await expect(page.getByText('This is not an independent reconciliation.')).toBeVisible()
  await page.evaluate(() => (window as any).finishReading())
  await page.waitForTimeout(500)
  const result = (await saved(page, 'Save full result as JSON')).toString()
  expect(result).not.toContain('SYNREMOVED')
  expect(JSON.parse(result).content_sha256).toBe(await page.locator('code[title]').getAttribute('title'))
})

test('hostile text is shown as text and the page stays usable', async ({ page }) => {
  const attack = `<img src=x onerror="document.title='broken in'"><script>document.title='broken in'</script>`
  const quoted = `"${attack.replaceAll('"', '""')}"`
  await open(page)
  await choose(page, upload(`${attack}.csv`, `${KRAKEN}\n${quoted},O1,${quoted},2026-01-05 09:00:00,buy,limit,1,1,0,1,0,,\n`),
    upload('synthetic-own.csv', `${OWN}\nfill,2026-01-05T09:00:00Z,${quoted},buy,2,1,O1,${quoted}\n`))
  await page.getByRole('button', { name: /^Conflict: 1/ }).click()
  await page.locator('details').first().click()
  await expect(page.locator('dd', { hasText: 'onerror' }).first()).toBeVisible()
  const report = (await saved(page, 'Save report')).toString()
  expect(report).not.toContain('<script')
  await page.setContent(report)
  await expect(page.locator('img, script')).toHaveCount(0)
  expect(await page.title()).toBe('Trading record check')
})

test('a broken file is explained, and removing it brings the result back', async ({ page }) => {
  await open(page)
  await choose(page, example('synthetic-kraken-trades.csv'), upload('synthetic-deep.json', '['.repeat(2_000_000)))
  await expect(page.getByRole('alert')).toContainText('nested deeper than 8 levels')
  await page.getByRole('button', { name: 'Remove synthetic-deep.json' }).click()
  await expect(page.getByText('This is not an independent reconciliation.')).toBeVisible()
  await choose(page, upload('synthetic-extra.csv', `${KRAKEN},surprise\nT,O,SYNUSD,2026-01-05 09:00:00,buy,limit,1,1,0,1,0,,,x\n`))
  await page.getByRole('button', { name: 'Ignore this field and continue' }).click()
  await expect(page.getByText('Ignored on your instruction: surprise')).toBeVisible()
  await page.getByRole('button', { name: 'Remove synthetic-extra.csv' }).click()
  await page.evaluate(() => { // built in the page, because the test tool cannot hand over more than 50 MB
    const input = document.querySelector<HTMLInputElement>('input[type=file]')!
    const list = new DataTransfer()
    list.items.add(new File([new Uint8Array(100_000_001).fill(120)], 'synthetic-large.csv'))
    input.files = list.files
    input.dispatchEvent(new Event('change', { bubbles: true }))
  })
  // Copying 100 MB takes WebKit more than 5 seconds on a busy test machine.
  await expect(page.getByRole('alert')).toContainText('larger than 100 MB', { timeout: 30_000 })
})

test('Backpack fills and orders are checked against each other and against the log', async ({ page }) => {
  const fill = (tradeId: number | null, orderId: string, second: string, quantity: string) => ({ clientId: null, fee: '0.01',
    feeSymbol: 'USDC', isMaker: false, orderId, price: '10', quantity, side: 'Bid', symbol: 'SYN_USDC', systemOrderType: null,
    timestamp: `2026-01-05T09:00:${second}.250`, tradeId })
  const order = (id: string, status: string, executedQuantity: string) => ({ id, symbol: 'SYN_USDC', side: 'Bid', orderType: 'Limit',
    status, createdAt: '2026-01-05T09:00:00', quantity: '5', executedQuantity, price: '10', timeInForce: 'GTC', selfTradePrevention: 'RejectTaker' })
  await open(page)
  // Order 1: 2 + 3 = 5 of 5. Order 2: cancelled after 1, but fills of 2. The log agrees with trade 11 only.
  await choose(page,
    upload('synthetic-backpack-fills.json', JSON.stringify([fill(11, '1', '01', '2'), fill(12, '1', '02', '3'), fill(13, '2', '03', '2')])),
    upload('synthetic-backpack-orders.json', JSON.stringify([order('1', 'Filled', '5'), order('2', 'Cancelled', '1')])),
    upload('synthetic-own-log.csv', `${OWN}\nfill,2026-01-05T09:00:01Z,SYN_USDC,buy,2,10,1,11\nfill,2026-01-05T09:00:02Z,SYN_USDC,buy,4,10,1,12`))
  const count = (outcome: string, name: string) => page.getByRole('button', { name: new RegExp(`^${outcome}: \\d+, ${name}`) })
  await expect(count('Match', 'Own log against venue, fills')).toHaveText('1')
  await expect(count('Conflict', 'Own log against venue, fills')).toHaveText('1')
  await expect(count('Match', "Venue's own lists against each other")).toHaveText('1')
  await expect(count('Conflict', "Venue's own lists against each other")).toHaveText('1')
})
