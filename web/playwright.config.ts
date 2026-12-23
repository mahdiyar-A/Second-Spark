import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: 'e2e',
  timeout: 90_000,
  use: {
    baseURL: process.env.WEB_URL ?? 'http://localhost:5173',
    viewport: { width: 1440, height: 900 },
    launchOptions: { executablePath: '/usr/bin/google-chrome' },
  },
  // With WEB_URL set, the site under test is already running somewhere.
  webServer: process.env.WEB_URL ? undefined : { command: 'npm run dev', url: 'http://localhost:5173', reuseExistingServer: true },
})
