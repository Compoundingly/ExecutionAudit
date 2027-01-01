// The whole workflow with a finger on a small screen. These are profiles of phones, not real ones.
import { expect, test, type Page } from '@playwright/test'
import { open, saved, stateComplete } from './helpers'

/** Everything fits the width, and every control is large enough for a finger. */
async function usable(page: Page) {
  const found = await page.evaluate(() => {
    const width = document.documentElement.clientWidth
    const shown = [...document.querySelectorAll('main *')].filter((e) => e.checkVisibility() && !e.matches('input[type=file]'))
    const name = (e: Element) => `${e.tagName} ${e.textContent!.slice(0, 40)}`
    return {
      outside: shown.filter((e) => e.getBoundingClientRect().right > width + 1).map(name),
      // A scrolling box hides what is cut off from the measurement above.
      cut: shown.filter((e) => e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).overflowX !== 'visible').map(name),
      // The label around a box or a round button takes the tap too.
      small: shown.filter((e) => e.matches('button, select, input, summary, .button')
        && (e.matches('[type=radio], [type=checkbox]') && e.closest('label') || e).getBoundingClientRect().height < 43.5).map(name),
      narrow: shown.filter((e) => e.matches('td, th, dd') && e.textContent!.length > 3 && e.getBoundingClientRect().width < 60).map(name),
    }
  })
  expect(found).toEqual({ outside: [], cut: [], small: [], narrow: [] })
}

test('from the first tap to the saved report', async ({ page }) => {
  await open(page)
  for (const question of await page.locator('summary').all()) await question.tap()
  await usable(page)
  await page.getByRole('button', { name: 'Try it with invented data' }).tap()
  await page.getByLabel('SYN/USD in the own log is').selectOption('SYNUSD')
  await usable(page)
  await page.getByRole('button', { name: 'Continue' }).tap()
  for (const outcome of ['Conflict: 1', 'Ambiguous: 2', 'Not covered: 3', 'Match: 2']) {
    await page.getByRole('button', { name: `${outcome}, Own log against venue, fills` }).tap()
    await page.locator('summary').first().tap()
    await expect(page.locator('.original').first()).toBeVisible()
    await usable(page)
  }
  await stateComplete(page)
  await page.locator('form.period').nth(1).getByLabel('Only some').check()
  await usable(page)
  expect((await saved(page, 'Save report')).toString()).toContain('SYNTHETIC-T3')
})
