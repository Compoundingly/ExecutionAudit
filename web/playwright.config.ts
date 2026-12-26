import { defineConfig, devices } from '@playwright/test'

const engines = (process.env.ENGINES ?? 'chromium').split(',')
const base = { port: 4173, reuseExistingServer: false }

export default defineConfig({
  testDir: './tests',
  timeout: 60_000,
  workers: 2,
  forbidOnly: true,
  reporter: 'list',
  use: { baseURL: 'http://localhost:4173' },
  projects: [
    { name: 'chromium', use: { ...devices['Desktop Chrome'] } },
    { name: 'firefox', use: { ...devices['Desktop Firefox'] } },
    { name: 'webkit', use: { ...devices['Desktop Safari'] } },
  ].filter(({ name }) => engines.includes(name)),
  webServer: [
    { ...base, command: 'node serve.mjs' },
    // The negative control: the same app with a deliberate leak, see tests/privacy.spec.ts.
    { ...base, command: 'node serve.mjs', port: 4174, env: { PORT: '4174', APP_DIR: 'dist-leak' } },
  ],
})
