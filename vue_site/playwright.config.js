const { defineConfig } = require('@playwright/test')

module.exports = defineConfig({
  testDir: './tests/e2e',
  timeout: 60000,
  expect: {
    timeout: 10000
  },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [['list']],
  use: {
    baseURL: process.env.TOPTOVAR_E2E_BASE_URL || 'http://127.0.0.1:18780',
    ignoreHTTPSErrors: false,
    trace: 'on-first-retry',
    screenshot: 'only-on-failure'
  },
  projects: [
    {
      name: 'site-mobile',
      use: {
        viewport: { width: 390, height: 844 }
      }
    },
    {
      name: 'site-desktop',
      use: {
        viewport: { width: 1440, height: 900 }
      }
    },
    {
      name: 'miniapp-mobile',
      use: {
        viewport: { width: 390, height: 844 }
      }
    },
    {
      name: 'miniapp-desktop',
      use: {
        viewport: { width: 1440, height: 900 }
      }
    }
  ]
})
