/**
 * `make screenshots` (Milestone 12): the same local stack as the e2e tests (a throwaway
 * database, the fake Razorpay, DEMO_MODE on), with demo data from stack/screens_data.py.
 * Writes compressed images to docs/images/ and the share image to frontend/public/.
 */
import { defineConfig } from '@playwright/test'

import base from './playwright.config'

export default defineConfig({
  ...base,
  testDir: './screens',
  retries: 0,
  reporter: 'list',
  use: { ...base.use, trace: 'off', screenshot: 'off' },
})
