/**
 * `make screenshots` (Milestone 12): portfolio images for the README and the share image.
 *
 * It runs on the e2e stack (a throwaway database, the fake Razorpay, DEMO_MODE on). Demo data
 * comes from stack/screens_data.py: the demo-mode sample events, fictional buyers, sales
 * spread over the last days, and a ticket for tonight. The QR codes are signed with the
 * e2e-only key, so they are useless anywhere else.
 * Output: docs/images/*.webp (compressed) and frontend/public/og-image.png (1200×630).
 */
import { execFileSync } from 'node:child_process'
import { mkdirSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

import { expect, test, type Browser, type Page } from '@playwright/test'

import { fakeRazorpayCheckout } from '../tests/razorpay-double'

test.describe.configure({ mode: 'serial' })

const root = (p: string) => fileURLToPath(new URL(`../../${p}`, import.meta.url))
const CLI = fileURLToPath(new URL('../stack/cli.sh', import.meta.url))
const RAW = fileURLToPath(new URL('../test-results/screens/', import.meta.url))
const MOBILE = { width: 390, height: 844 }
const DESKTOP = { width: 1280, height: 1180 } // tall enough for the sales chart

interface Data {
  password: string
  organiser: string
  buyer: string
  event_id: string
  event_slug: string
  tonight_id: string
  tonight_slug: string
  ticket_id: string
}
let data: Data
let ticketCode = ''
let tonightMoved = false

/** After the Discover shot: "tonight's" show moves to this evening (check-in open). */
function moveTonightToEvening() {
  if (tonightMoved) return
  cli('python', '../e2e/stack/screens_data.py', 'tonight', data.tonight_id)
  tonightMoved = true
}

function cli(...args: string[]): string {
  return execFileSync(CLI, args, { encoding: 'utf8', stdio: ['ignore', 'pipe', 'inherit'] })
}

async function open(browser: Browser, viewport = MOBILE): Promise<Page> {
  const context = await browser.newContext({
    viewport,
    deviceScaleFactor: 2,
    reducedMotion: 'reduce', // steady bulbs and no half-finished transitions
  })
  return context.newPage()
}

async function logIn(page: Page, email: string) {
  await page.goto('/login')
  await page.getByLabel('Email', { exact: true }).fill(email)
  await page.getByLabel('Password', { exact: true }).fill(data.password)
  await page.getByRole('button', { name: 'Log in' }).click()
  await expect(page).not.toHaveURL(/\/login/)
}

/** Screenshot to a PNG, then a WebP in docs/images/ (Pillow, from the backend). */
async function save(page: Page, name: string, fullPage = false) {
  await page.evaluate(() => document.fonts.ready)
  await page.waitForTimeout(300)
  const png = `${RAW}${name}.png`
  await page.screenshot({ path: png, fullPage })
  cli('python', '../e2e/stack/compress.py', png, root(`docs/images/${name}.webp`), '1600')
}

test.beforeAll(() => {
  mkdirSync(RAW, { recursive: true })
  mkdirSync(root('docs/images'), { recursive: true })
  const out = cli('python', '../e2e/stack/screens_data.py').trim().split('\n')
  data = JSON.parse(out[out.length - 1]) as Data
})

test('Discover', async ({ browser }) => {
  const page = await open(browser)
  await page.goto('/')
  await expect(page.getByRole('link', { name: /Sufi Nights at the Fort/ }).first()).toBeVisible()
  await page.waitForLoadState('networkidle')
  // Every card shows a price: nothing closed, nothing waiting to open.
  await expect(page.getByText('Ticket sales have closed')).toHaveCount(0)
  await expect(page.getByText(/^On sale from/)).toHaveCount(0)
  await save(page, 'discover')
})

test('event page', async ({ browser }) => {
  const page = await open(browser)
  await page.goto(`/e/${data.event_slug}`)
  await expect(page.getByRole('heading', { name: 'Sufi Nights at the Fort' })).toBeVisible()
  await page.waitForLoadState('networkidle')
  // Two tickets picked, so the stub and the checkout bar show their selected state.
  const add = page.getByRole('button', { name: /^Add .* ticket$/ }).first()
  await add.click()
  await page.evaluate(() => window.scrollTo(0, 0))
  await save(page, 'event')
})

test('checkout with the countdown', async ({ browser }) => {
  const page = await open(browser)
  await fakeRazorpayCheckout(page)
  await logIn(page, data.buyer)
  await page.goto(`/e/${data.event_slug}`)
  const add = page.getByRole('button', { name: /^Add .* ticket$/ }).first()
  await add.click()
  await page
    .getByRole('button', { name: /^Add one more/ })
    .first()
    .click()
  await page
    .getByRole('button', { name: /Book 2 tickets/ })
    .first()
    .click()
  await page.getByRole('button', { name: 'Reserve tickets' }).click()
  await expect(page.getByRole('timer')).toBeVisible()
  await save(page, 'checkout', true)
})

test('ticket with its QR code', async ({ browser }) => {
  moveTonightToEvening()
  const page = await open(browser)
  await logIn(page, data.buyer)
  await page.goto(`/tickets/${data.ticket_id}`)
  const qr = page.getByRole('img', { name: /QR code for ticket [0-9A-Z]{4}-[0-9A-Z]{4}/ })
  await expect(qr).toBeVisible()
  ticketCode = ((await qr.getAttribute('aria-label')) ?? '').match(/[0-9A-Z]{4}-[0-9A-Z]{4}/)![0]
  await save(page, 'ticket')
})

test('scanner says Valid', async ({ browser }) => {
  moveTonightToEvening()
  const page = await open(browser)
  await logIn(page, data.organiser)
  await page.goto(`/scan/${data.tonight_id}`)
  await page.getByRole('button', { name: 'Type code' }).click()
  await page.getByPlaceholder('XXXX-XXXX').fill(ticketCode)
  await page.getByRole('button', { name: 'Check in' }).click()
  await expect(page.getByText('Valid', { exact: true })).toBeVisible()
  await page.evaluate(() => document.fonts.ready)
  const png = `${RAW}scanner.png`
  await page.screenshot({ path: png }) // straight away: the result clears after a few seconds
  cli('python', '../e2e/stack/compress.py', png, root('docs/images/scanner.webp'), '1600')
})

test('organiser dashboard', async ({ browser }) => {
  const page = await open(browser, DESKTOP)
  await logIn(page, data.organiser)
  await page.goto(`/organiser/events/${data.event_id}/dashboard`)
  await expect(page.getByRole('heading', { name: 'Sales over time' })).toBeVisible()
  await page.waitForLoadState('networkidle')
  await save(page, 'dashboard')
})

test('share image', async ({ browser }) => {
  // Drawn with the app's own fonts and colours: open the site, then replace the page.
  const context = await browser.newContext({ viewport: { width: 1200, height: 630 } })
  const page = await context.newPage()
  await page.goto('/')
  await page.evaluate((html) => {
    document.body.innerHTML = html
  }, SHARE_CARD)
  await page.evaluate(() => document.fonts.ready)
  await page.waitForTimeout(300)
  await page.screenshot({ path: root('frontend/public/og-image.png') })
})

/** The share card: the event hero's marquee (DESIGN.md "Event hero"), at 1200×630. */
const bulbs = (n: number) => Array.from({ length: n }, () => '<i class="b"></i>').join('')
const SHARE_CARD = `
<style>
  .og { position: fixed; inset: 0; background: #1A120A; overflow: hidden;
        font-family: 'Instrument Sans Variable', sans-serif; color: #F3EEE4; }
  .beam { position: absolute; top: 0; width: 560px; height: 640px; background: #D4A853; opacity: .08; }
  .beam.l { left: 40px; clip-path: polygon(0 0, 34% 0, 100% 100%, 62% 100%); }
  .beam.r { right: 40px; clip-path: polygon(66% 0, 100% 0, 38% 100%, 0 100%); }
  .curtain { position: absolute; left: 0; right: 0; bottom: 0; height: 110px; background:
             repeating-linear-gradient(90deg, #3A0F14 0 46px, #330D11 46px 52px);
             border-top: 5px solid #D4A853; }
  .frame { position: absolute; left: 50%; top: 92px; transform: translateX(-50%); width: 700px;
           border: 3px solid #D4A853; border-radius: 14px; background: rgba(14,13,11,.72);
           padding: 54px 40px 50px; text-align: center; }
  .row { position: absolute; left: 24px; right: 24px; display: flex; justify-content: space-between; }
  .row.t { top: -7px; } .row.btm { bottom: -7px; }
  .b { width: 11px; height: 11px; border-radius: 50%; background: #F6D58A;
       box-shadow: 0 0 10px 2px rgba(246,213,138,.55); }
  .kicker { font-size: 22px; color: #C9BFAE; letter-spacing: .02em; }
  .name { margin: 14px 0 10px; font-family: 'Playfair Display Variable', serif; font-weight: 700;
          font-size: 104px; line-height: 1; color: #F6D58A; text-shadow: 0 0 28px rgba(246,213,138,.35); }
  .tag { font-size: 30px; color: #F3EEE4; }
  .foot { position: absolute; bottom: 36px; left: 0; right: 0; text-align: center; font-size: 22px;
          color: #C9BFAE; }
</style>
<div class="og">
  <div class="beam l"></div><div class="beam r"></div>
  <div class="frame">
    <div class="row t">${bulbs(24)}</div>
    <div class="kicker">Now showing</div>
    <div class="name">Pravesh</div>
    <div class="tag">Event tickets, from discovery to the door</div>
    <div class="row btm">${bulbs(24)}</div>
  </div>
  <div class="curtain"></div>
  <div class="foot">Find events · hold seats · pay · scan your QR ticket at the door</div>
</div>`
