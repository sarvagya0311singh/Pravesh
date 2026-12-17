/**
 * End-to-end tests (D-069): Playwright drives the built app against a real local stack.
 *
 * Playwright starts two servers of its own (stack/api.sh, stack/web.sh), on their own ports:
 * - the API with APP_ENV=test on a throwaway database (pravesh_e2e, emptied first) and Redis
 *   database 13, with a fake Razorpay on the server side;
 * - the production build of the frontend (vite preview), forwarding /api to that API.
 * Postgres and Redis come from `make up` locally, or service containers in CI.
 */
import { defineConfig, devices } from '@playwright/test'

const API_PORT = Number(process.env.E2E_API_PORT ?? 8190)
const WEB_PORT = Number(process.env.E2E_WEB_PORT ?? 5190)
const ports = { E2E_API_PORT: String(API_PORT), E2E_WEB_PORT: String(WEB_PORT) }

export default defineConfig({
  testDir: './tests',
  fullyParallel: false,
  workers: 1, // one shared database: the journey's steps build on each other
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  timeout: 60_000,
  expect: { timeout: 10_000 },
  reporter: process.env.CI ? [['list'], ['html', { open: 'never' }]] : 'list',
  use: {
    baseURL: `http://localhost:${WEB_PORT}`,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  webServer: [
    {
      command: './stack/api.sh',
      url: `http://localhost:${API_PORT}/api/health`,
      env: ports,
      timeout: 120_000,
      reuseExistingServer: false,
      stdout: 'pipe',
    },
    {
      command: './stack/web.sh',
      url: `http://localhost:${WEB_PORT}`,
      env: ports,
      timeout: 240_000,
      reuseExistingServer: false,
    },
  ],
})
