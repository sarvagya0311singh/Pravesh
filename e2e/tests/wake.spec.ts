/**
 * The "Waking up the demo server" notice (Milestone 14, D-085), in a real browser against the
 * built app. A stand-in plays the sleeping Render service in front of the real API: the first
 * API request hangs for 4 seconds and gets a 502 page, the next gets an HTML "loading" page
 * with a 200, and after that requests go through to the API.
 */
import { expect, test } from '@playwright/test'

import { expectAccessible } from './a11y'

const MESSAGE = 'Waking up the demo server. This can take a minute or two.'

test('a cold start shows the wake notice, announces it, then shows the page', async ({ page }) => {
  let served = 0
  await page.route('**/api/**', async (route) => {
    served += 1
    if (served === 1) {
      await new Promise((resolve) => setTimeout(resolve, 4000))
      return route.fulfill({ status: 502, contentType: 'text/html', body: '<h1>Bad gateway</h1>' })
    }
    if (served === 2) {
      return route.fulfill({
        status: 200,
        contentType: 'text/html',
        body: '<!doctype html><title>Waking up</title><p>Loading…</p>',
      })
    }
    return route.continue()
  })

  await page.goto('/')
  const notice = page.getByTestId('wake-notice')
  await expect(notice).toBeVisible({ timeout: 6000 })
  await expect(notice).toContainText('Waking up the demo server.')
  await expect(page.getByTestId('wake-announcer')).toHaveText(MESSAGE)
  await expectAccessible(page, 'wake notice')

  await expect(page.getByRole('heading', { level: 1, name: "What's on" })).toBeVisible({
    timeout: 20_000,
  })
  await expect(notice).toBeHidden()
  await expect(page.getByTestId('wake-announcer')).toHaveText('')
  expect(served).toBeGreaterThan(2)
})

test('with reduced motion the spinner stands still', async ({ browser }) => {
  const context = await browser.newContext({ reducedMotion: 'reduce' })
  const page = await context.newPage()
  await page.route('**/api/**', async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 5000))
    return route.continue()
  })
  await page.goto('/')
  const spinner = page.getByTestId('wake-notice').locator('svg')
  await expect(spinner).toBeVisible({ timeout: 6000 })
  expect(await spinner.evaluate((el) => getComputedStyle(el).animationName)).toBe('none')
  await context.close()
})
