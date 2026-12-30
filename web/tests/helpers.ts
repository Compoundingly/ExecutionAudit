import { expect, type Page } from '@playwright/test'

export type Upload = { name: string; mimeType: string; buffer: Buffer }
export const upload = (name: string, text: string): Upload => ({ name, mimeType: 'text/csv', buffer: Buffer.from(text) })

export const KRAKEN = 'txid,ordertxid,pair,time,type,ordertype,price,cost,fee,vol,margin,misc,ledgers'
export const OWN = 'record,time,instrument,side,quantity,price,order_id,trade_id'

export async function open(page: Page, address = './') {
  await page.goto(address)
  await expect(page.getByLabel('Choose files')).toBeEnabled({ timeout: 45_000 })
}

export const choose = (page: Page, ...files: Upload[]) => page.getByLabel('Choose files').setInputFiles(files)

/** The user states that a file holds everything between its first and its last day, and was not filtered. */
export async function stateComplete(page: Page, file = 0) {
  const form = page.locator('form.period').nth(file)
  await expect(form.getByRole('button', { name: 'Yes, that is true' })).toBeDisabled() // a date alone is not enough
  await form.getByLabel('All of them. The file was not filtered').check()
  for (const box of await form.getByRole('checkbox').all()) await box.check() // kinds of records, if there are several
  await form.getByRole('button', { name: 'Yes, that is true' }).click()
  await expect(page.locator('form.period').nth(file).getByRole('button', { name: 'Take back' })).toBeVisible()
}

export async function saved(page: Page, button: string): Promise<Buffer> {
  const waiting = page.waitForEvent('download')
  await page.getByRole('button', { name: button }).click()
  const parts: Buffer[] = []
  for await (const part of await (await waiting).createReadStream()) parts.push(part as Buffer)
  return Buffer.concat(parts)
}
