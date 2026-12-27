import { defineConfig, devices } from '@playwright/test'

const engines = (process.env.ENGINES ?? 'chromium,android').split(',')
// LIVE=https://address/of/the/app/ runs the tests against a published copy instead of the local one.
const live = process.env.LIVE
const phone = { testMatch: ['workflow.spec.ts', 'phone.spec.ts'] }
const desktop = { testIgnore: 'phone.spec.ts' }
const base = { port: 4173, reuseExistingServer: false }

export default defineConfig({
  testDir: './tests',
  timeout: 60_000,
  workers: 2,
  forbidOnly: true,
  reporter: 'list',
  use: { baseURL: live ?? 'http://localhost:4173/' },
  grepInvert: live ? /@local/ : undefined,
  projects: [
    { ...desktop, name: 'chromium', use: { ...devices['Desktop Chrome'] } },
    { ...desktop, name: 'firefox', use: { ...devices['Desktop Firefox'] } },
    { ...desktop, name: 'webkit', use: { ...devices['Desktop Safari'] } },
    { ...phone, name: 'iphone', use: { ...devices['iPhone 15'] } },
    { ...phone, name: 'android', use: { ...devices['Pixel 7'] } },
  ].filter(({ name }) => engines.includes(name)),
  webServer: live ? [] : [
    { ...base, command: 'node serve.mjs' },
    // The negative control: the same app with a deliberate leak, see tests/privacy.spec.ts.
    { ...base, command: 'node serve.mjs', port: 4174, env: { PORT: '4174', APP_DIR: 'dist-leak' } },
  ],
})
