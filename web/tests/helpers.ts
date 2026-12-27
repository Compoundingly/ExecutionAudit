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

export async function saved(page: Page, button: string): Promise<Buffer> {
  const waiting = page.waitForEvent('download')
  await page.getByRole('button', { name: button }).click()
  const parts: Buffer[] = []
  for await (const part of await (await waiting).createReadStream()) parts.push(part as Buffer)
  return Buffer.concat(parts)
}
