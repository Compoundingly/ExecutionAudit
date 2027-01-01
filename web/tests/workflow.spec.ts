import { expect, test } from '@playwright/test'
import { execFileSync } from 'node:child_process'
import { mkdtempSync, readFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { choose, KRAKEN, open, OWN, saved, stateComplete, upload } from './helpers'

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
  await expect(page.getByRole('heading', { name: 'Own log: File 2, row 6' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Venue: File 1, row 4' })).toBeVisible()
  await expect(page.getByText('151.80', { exact: true })).toBeVisible()

  // The user states that both files are complete for the day: the three become missing.
  for (const number of [0, 1]) await stateComplete(page, number)
  await expect(count('Missing')).toHaveText('3')
  await expect(count('Not covered')).toHaveText('0')

  const [html, json] = [await saved(page, 'Save report'), await saved(page, 'Save full result as JSON')]
  await page.reload()
  await open(page)
  await choose(page, example('synthetic-own-log.csv'), example('synthetic-kraken-trades.csv'))
  await page.getByLabel('SYN/USD in the own log is').selectOption('SYNUSD')
  await page.getByRole('button', { name: 'Continue' }).click()
  for (const number of [0, 1]) await stateComplete(page, number)
  expect((await saved(page, 'Save report')).equals(html)).toBe(true)
  expect((await saved(page, 'Save full result as JSON')).equals(json)).toBe(true)

  // GA-4: the command line gives the same bytes as the browser.
  const folder = mkdtempSync(join(tmpdir(), 'synthetic-'))
  const files = ['synthetic-kraken-trades.csv', 'synthetic-own-log.csv'].map((name) => join(examples, name))
  const day = ['2026-01-05T00:00:00Z', '2026-01-06T00:00:00Z']
  const run = () => execFileSync('python3', ['-m', 'execution_audit', ...files, '--instrument', 'SYN/USD', 'SYNUSD',
    ...[[files[0]!, 'fills'], [files[1]!, 'fills,orders']].flatMap(([file, records]) => ['--complete', file!, ...day, '--scope', file!, records!, 'in-file', 'all']),
    '--json', join(folder, 'a.json'), '--html', join(folder, 'a.html')],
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
  await page.getByRole('button', { name: 'Remove Input 2' }).click()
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
  await page.getByRole('button', { name: 'Remove Input 2' }).click()
  await expect(page.getByText('This is not an independent reconciliation.')).toBeVisible()
  await choose(page, upload('synthetic-extra.csv', `${KRAKEN},surprise\nT,O,SYNUSD,2026-01-05 09:00:00,buy,limit,1,1,0,1,0,,,x\n`))
  await page.getByRole('button', { name: 'Ignore this field and continue' }).click()
  await expect(page.getByText('Ignored on your instruction: surprise')).toBeVisible()
  await page.getByRole('button', { name: 'Remove Input 3' }).click()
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

test('Backpack website export: asked about, shown without identifiers, and never complete after a cut', async ({ page }) => {
  const header = 'client_id,fee,is_bid,is_maker,order_id,price,quantity,subaccount_id,symbol,system_order_type,timestamp,trade_id,user_id,fee_asset'
  const row = (trade: string, order: string, type: string, account = 'A') => `${order && `SYN-CLIENT-${order}`},0.01,true,false,${order && `SYN-ORDER-${order}`},10,2,`
    + `SYN-SUB-${account},SYN_USDC,${type},2026-01-05T09:00:0${trade}.250+00:00,${trade},SYN-USER-1,USDC`
  await open(page)
  await choose(page,
    upload('synthetic_SYNSUBNAME_trades.csv', [header, row('1', '7', 'SYNWORD'), row('2', '', 'FutureExpiry'), row('3', '8', '', 'B'), 'WARNING: rows left out'].join('\n')),
    upload('synthetic-own-log.csv', `${OWN}\nfill,2026-01-05T09:00:01Z,SYN_USDC,buy,3,10,SYN-ORDER-7,1`))
  await expect(page.getByRole('alert')).toContainText("the system order type 'SYNWORD'")
  await page.getByRole('button', { name: 'marks an ordinary fill' }).click()
  await expect(page.getByRole('alert')).toContainText('Records with the same identifier are in account A.')
  await page.getByLabel(/^The account that Input 2/).selectOption('account A')
  await page.getByRole('button', { name: 'Continue' }).click()
  await expect(page.getByText('It proves no absence.')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Yes, that is true' })).toHaveCount(1) // the log only
  await expect(page.getByRole('heading', { name: 'Venue fills from system orders, shown apart' })).toBeVisible()
  await page.getByRole('button', { name: /^Conflict: 1/ }).click()
  await page.locator('details').first().click()
  await expect(page.locator('dd', { hasText: 'order 1' })).toHaveCount(2) // the same order in both rows
  const outputs = [await page.locator('main').innerText(), (await saved(page, 'Save report')).toString(), (await saved(page, 'Save full result as JSON')).toString()]
  for (const text of outputs) {
    expect(text).not.toMatch(/SYN-(CLIENT|ORDER|SUB|USER)|SYNSUBNAME/)
    expect(text).toContain('left out on purpose')
  }
})

test('a log with other columns is named once, saved, and read again with the saved mapping', async ({ page }) => {
  const log = (name: string) => upload(name, 'When;Coin;B/S;Amount;Px;Note\n05.01.2026 10:05:00;SYNUSD;L;1,5;100,5;x\n05.01.2026 10:06:00;SYNUSD;S;2;101;\n')
  await open(page)
  await choose(page, log('synthetic-other-log.csv'))
  await expect(page.getByRole('heading', { name: 'What do the columns of your log mean?' })).toBeVisible()
  await page.getByLabel('The columns are separated by a').selectOption('comma')
  await expect(page.getByText('separated by another sign')).toBeVisible()
  await page.getByLabel('The columns are separated by a').selectOption('semicolon')
  const use = page.getByRole('button', { name: 'Use this mapping' })
  const meaning = (column: string, label: string) => page.getByLabel(`Meaning of ${column}`).selectOption({ label })
  await meaning('When', 'Time')
  await meaning('Coin', 'Instrument')
  await meaning('B/S', 'Buy or sell')
  await meaning('Amount', 'Quantity')
  await meaning('Px', 'Price')
  await page.getByLabel('No column says the kind of record. Every row is').selectOption('a fill')
  await page.getByLabel('Times are written as').selectOption('day-month-year')
  await page.getByLabel('The decimal sign is a').selectOption(',')
  expect(await page.evaluate(() => [...document.querySelectorAll('select')].every((s) => s.getBoundingClientRect().right <= innerWidth - 16))).toBe(true)
  await expect(use).toBeDisabled() // the column Note is still open
  await meaning('Note', 'not needed')
  await use.click()
  await expect(page.getByRole('alert')).toContainText('What do these words mean?')
  await page.getByLabel('“L” (side) means').selectOption('buy')
  await page.getByLabel('“S” (side) means').selectOption('sell')
  await use.click()
  await expect(page.getByRole('alert')).toContainText('In which one does your log write its times?')
  await page.getByLabel('If a time names no time zone').selectOption('UTC+01:00')
  const mapping = await saved(page, 'Save the mapping for next time')
  await use.click()
  await expect(page.getByText('You named the columns of this file.')).toBeVisible()
  const hash = await page.locator('code[title]').getAttribute('title')

  // Changing it leads back to the same screen with the answers in it.
  await page.getByRole('button', { name: 'Change that' }).click()
  await expect(page.getByLabel('Meaning of Coin')).toHaveValue('instrument')
  await page.getByRole('button', { name: 'Back', exact: true }).click()
  await expect(page.getByText('You named the columns of this file.')).toBeVisible()

  await page.reload()
  await open(page)
  await choose(page, log('synthetic-another-name.csv'))
  await page.getByLabel('Load a saved mapping').setInputFiles({ name: 'synthetic-mapping.json', mimeType: 'application/json', buffer: Buffer.from('[]') })
  await expect(page.getByText('This is not a saved mapping.')).toBeVisible()
  await page.getByLabel('Load a saved mapping').setInputFiles({ name: 'synthetic-mapping.json', mimeType: 'application/json', buffer: mapping })
  await expect(page.locator('code[title]')).toHaveAttribute('title', hash!)
})

test('files are added to a saved result, and only what is new is listed', async ({ page }) => {
  const venue = upload('synthetic-venue.csv', `${KRAKEN}\nT1,O1,SYNUSD,2026-01-05 09:00:00,buy,limit,1,1,0,1,0,,\nT2,O2,SYNUSD,2026-01-05 09:01:00,buy,limit,1,1,0,1,0,,\n`)
  const log = (trade: string, minute: string) => upload(`synthetic-log-${trade}.csv`, `${OWN}\nfill,2026-01-05T09:${minute}:00Z,SYNUSD,buy,1,1,,${trade}\n`)
  await open(page)
  await choose(page, venue, log('T1', '00'))
  await stateComplete(page)
  const earlier = { name: 'synthetic-result.json', mimeType: 'application/json', buffer: await saved(page, 'Save full result as JSON') }
  await page.reload()
  await open(page)
  await choose(page, earlier, log('T2', '01'))
  await expect(page.getByRole('alert')).toContainText('Please choose these unchanged files again: kraken-trades-csv, 2 records from 2026-01-05 to 2026-01-05, SHA-256')
  await choose(page, log('T1', '00'), venue)
  await expect(page.getByText(/^Added: File \d\. 0 findings are new, 1 changed, 1 stayed the same\.$/)).toBeVisible()
  await expect(page.getByRole('button', { name: 'Take back' })).toHaveCount(1) // the earlier statement still holds
  await expect(page.locator('details')).toHaveCount(1)
  await expect(page.locator('details')).toContainText('changed, was not covered')
  await page.getByLabel('List only findings that are new or changed').uncheck()
  await expect(page.locator('details')).toHaveCount(2)
})

test('what is not proven or not checked is said, and a statement holds only for its markets', async ({ page }) => {
  // The log has 201 between two fills of an export that was filtered.
  const fill = (tid: number, minute: number) => ({ coin: 'SYN', px: '10', sz: '1', side: 'B', time: 1767603600000 + minute * 60_000, oid: tid, tid,
    fee: '0.1', feeToken: 'USDC', crossed: true })
  const log = [0, 1, 2].map((n) => `fill,2026-01-05T09:0${n}:00Z,SYN,buy,1,10,,${200 + n}`)
  await open(page)
  await choose(page, upload('synthetic-fills.json', JSON.stringify([fill(200, 0), fill(202, 2)])), upload('synthetic-log.csv', [OWN, ...log].join('\n')))
  const count = (outcome: string) => page.getByRole('button', { name: new RegExp(`^${outcome}: \\d+, Own log against venue, fills$`) })
  await expect(count('Missing')).toHaveText('0')
  await expect(count('Not covered')).toHaveText('1')
  await expect(page.getByText('2 not checked. The own log gives no fee.')).toBeVisible()
  await count('Match').click()
  await expect(page.locator('summary').first()).toContainText('Fee not checked. The own log gives no fee.')
  const venue = page.locator('form.period').first()
  await venue.getByLabel('Only some').check()
  await expect(venue.getByRole('button', { name: 'Yes, that is true' })).toBeDisabled()
  await venue.getByRole('checkbox', { name: 'SYN' }).check()
  await venue.getByRole('button', { name: 'Yes, that is true' }).click()
  await expect(count('Missing')).toHaveText('1')
  await expect(page.getByText(/Complete for fills from .*, for SYN\. Stated by the user\./)).toBeVisible()
  await page.getByRole('button', { name: 'Take back' }).click()
  await expect(count('Missing')).toHaveText('0')
})

test('the first page explains files, own log, outcomes and limits, and its example log can be read', async ({ page }) => {
  await open(page)
  for (const question of ['Which files can I use?', 'What do the answers mean?', 'What can it not tell me?', 'What does an own log look like?'])
    await page.getByText(question).click()
  await expect(page.getByText('You stated that the other file holds every record of this period')).toBeVisible()
  await expect(page.getByText('tested mostly on invented records')).toBeVisible()
  const log = await saved(page, 'Save an example log')
  expect(log.toString()).toBe(readFileSync(join(examples, 'synthetic-own-log.csv'), 'utf8'))
  const version = /__version__ = "(.+)"/.exec(readFileSync(join(examples, '../src/execution_audit/__init__.py'), 'utf8'))![1]
  await expect(page.getByText(`Version ${version}.`)).toBeVisible()
  // A link that replaced the page would drop the chosen files.
  for (const link of await page.getByRole('link').all()) await expect(link).toHaveAttribute('target', '_blank')

  await choose(page, { name: 'synthetic-own-log.csv', mimeType: 'text/csv', buffer: log })
  await expect(page.getByText('This is not an independent reconciliation.')).toBeVisible()
  await expect(page.getByText('Which files can I use?')).toHaveCount(0)
})

test('the keyboard alone is enough from the first page to an original row', async ({ page, isMobile, browserName }) => {
  test.skip(isMobile, 'phones have no Tab key')
  const on = (name: string | RegExp) => page.locator(':focus').and(page.getByLabel(name).or(page.getByRole('button', { name })).or(page.locator('summary', { hasText: name })))
  const tabTo = async (name: string | RegExp) => {
    for (let i = 0; i < 40 && !(await on(name).count()); i++) await page.keyboard.press('Tab')
    await expect(on(name)).toHaveCount(1)
  }
  const focused = (name: string) => expect(page.getByRole('heading', { name, exact: true })).toBeFocused()
  await open(page)
  await tabTo('Try it with invented data')
  await page.keyboard.press('Enter')
  await focused('A question before we continue')
  await tabTo('SYN/USD in the own log is')
  if (browserName === 'webkit') await page.getByLabel('SYN/USD in the own log is').selectOption('SYNUSD') // opens a list of the system
  else await page.keyboard.press('ArrowDown')
  await expect(page.getByLabel('SYN/USD in the own log is')).toHaveValue('SYNUSD')
  await tabTo('Continue')
  await page.keyboard.press('Enter')
  await focused('Result')
  await tabTo('All of them. The file was not filtered')
  await page.keyboard.press('Space')
  await tabTo('Yes, that is true')
  await page.keyboard.press('Enter')
  await focused('Result')
  await tabTo(/^Missing: 1, Own log against venue, fills/)
  await page.keyboard.press('Enter')
  await expect(page.getByText('You stated that the other file holds every record of this period')).toBeVisible()
  await tabTo(/SYNTHETIC-T9/)
  await page.keyboard.press('Enter')
  await expect(page.locator('.original').first()).toBeVisible()
  // What was pressed disappears: the focus goes on to what is left.
  await page.getByRole('button', { name: 'Remove Input 2' }).focus()
  await page.keyboard.press('Enter')
  await focused('Result')
  await page.getByRole('button', { name: 'Remove Input 1' }).focus()
  await page.keyboard.press('Enter')
  await expect(page.getByLabel('Choose files')).toBeFocused()
})

test('the next page of a long list starts at its top', async ({ page }) => {
  const rows = Array.from({ length: 30 }, (_, i) => `SYN-T${i},O${i},SYNUSD,2026-01-05 09:00:${String(i).padStart(2, '0')},buy,limit,1,1,0,1,0,,`)
  const log = Array.from({ length: 30 }, (_, i) => `fill,2026-01-05T09:00:${String(i).padStart(2, '0')}Z,SYNUSD,buy,1,1,O${i},SYN-T${i}`)
  await open(page)
  await choose(page, upload('synthetic-venue.csv', [KRAKEN, ...rows].join('\n')), upload('synthetic-own.csv', [OWN, ...log].join('\n')))
  await page.getByRole('button', { name: 'Next' }).click()
  await expect(page.getByText('26 to 30 of 30')).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Match: Own log against venue, fills' })).toBeFocused()
})
