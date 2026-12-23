/**
 * The main journey (D-069), as one story that builds on itself:
 * 1. an organiser signs up, switches on organiser mode, creates an event that starts in two
 *    hours (so the door is already open), adds a tier and publishes it;
 * 2. a buyer signs up, finds the event on Discover, picks two tickets, holds them, pays
 *    (Razorpay Checkout is replaced in the browser by a test double; the server confirms the
 *    payment through a signed webhook, as Razorpay would) and sees a ticket with its QR;
 * 3. the organiser types that ticket's code into the scanner: Valid, then Already used;
 * 4. an admin opens the admin page.
 * Every screen on the way is checked with axe (expectAccessible): serious or critical
 * accessibility problems fail the test.
 */
import { expect, test, type Browser, type Page } from '@playwright/test'

import { promoteToAdmin } from './backend'

import { expectAccessible } from './a11y'
import { fakeRazorpayCheckout } from './razorpay-double'

test.describe.configure({ mode: 'serial' })

const run = Date.now().toString(36)
const PASSWORD = 'correct horse battery staple'
const organiser = { name: 'Priya Shah', email: `priya-${run}@example.com` }
const buyer = { name: 'Asha Rao', email: `asha-${run}@example.com` }
const EVENT_TITLE = `Stand-up Night ${run}`

let eventId = ''
let ticketCode = ''
let organiserPage: Page

/** "YYYY-MM-DDTHH:MM" in Asia/Kolkata (the editor's default time zone), `hours` from now. */
function istLocal(hours: number): string {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Kolkata',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).formatToParts(new Date(Date.now() + hours * 3600_000))
  const get = (type: string) => parts.find((p) => p.type === type)?.value ?? ''
  return `${get('year')}-${get('month')}-${get('day')}T${get('hour')}:${get('minute')}`
}

async function signUp(page: Page, who: { name: string; email: string }) {
  await page.goto('/register')
  await page.getByLabel('Name', { exact: true }).fill(who.name)
  await page.getByLabel('Email', { exact: true }).fill(who.email)
  await page.getByLabel('Password', { exact: true }).fill(PASSWORD)
  await page.getByRole('button', { name: 'Create account' }).click()
  await expect(page).not.toHaveURL(/\/register/)
}

async function newPage(browser: Browser): Promise<Page> {
  const context = await browser.newContext()
  return context.newPage()
}

test('an organiser creates and publishes an event', async ({ browser }) => {
  organiserPage = await newPage(browser)
  const page = organiserPage
  await signUp(page, organiser)

  await page.goto('/account')
  await expect(page.getByRole('heading', { name: 'Your account' })).toBeVisible()
  await expectAccessible(page, 'account')
  await page.getByLabel('Organiser name', { exact: true }).fill('Laugh Riot Live')
  await page.getByRole('button', { name: 'Become an organiser' }).click()
  await page.getByRole('link', { name: 'Open the organiser dashboard' }).click()
  await expect(page).toHaveURL(/\/organiser$/)
  await expect(page.getByRole('heading', { name: 'Your events' })).toBeVisible()
  await expectAccessible(page, 'organiser list (empty)')

  await page.getByRole('link', { name: 'Create event' }).first().click()
  await page.getByLabel('Title', { exact: true }).fill(EVENT_TITLE)
  await page.getByLabel('Category', { exact: true }).selectOption('comedy')
  await page.getByLabel('Capacity', { exact: true }).fill('200')
  await page.getByLabel('Venue', { exact: true }).fill('The Chuckle Cellar')
  await page.getByLabel('City', { exact: true }).fill('Mumbai')
  await page.getByLabel('Venue address', { exact: true }).fill('Pun Street')
  await page.getByLabel('Starts', { exact: true }).fill(istLocal(2))
  await page.getByLabel('Ends', { exact: true }).fill(istLocal(4))
  await page.getByRole('button', { name: 'Create draft' }).click()

  await expect(page).toHaveURL(/\/organiser\/events\/[0-9a-f-]{36}$/)
  eventId = page.url().split('/').pop() ?? ''

  await page.getByRole('button', { name: 'Add a tier' }).click()
  await page.getByLabel('Tier name', { exact: true }).fill('General')
  await page.getByLabel('Price (₹)', { exact: true }).fill('499')
  await page.getByLabel('Quantity', { exact: true }).fill('50')
  await page.getByRole('button', { name: 'Add tier' }).click()
  await expect(page.getByText('General').first()).toBeVisible()

  await page.getByRole('button', { name: 'Publish event' }).click()
  await page.getByRole('alertdialog').getByRole('button', { name: 'Publish event' }).click()
  await expect(page.getByText('Published').first()).toBeVisible()
  await expectAccessible(page, 'event editor')

  await page.goto('/organiser')
  await expect(page.getByRole('link', { name: new RegExp(EVENT_TITLE) }).first()).toBeVisible()
  await expectAccessible(page, 'organiser list')
})

test('a buyer finds the event, pays and gets a ticket with a QR code', async ({ browser }) => {
  const page = await newPage(browser)
  await fakeRazorpayCheckout(page)
  await page.goto('/login')
  await expect(page.getByRole('button', { name: 'Log in' })).toBeVisible()
  await expectAccessible(page, 'login')
  await signUp(page, buyer)

  await page.goto('/')
  await expect(page.getByRole('link', { name: new RegExp(EVENT_TITLE) }).first()).toBeVisible()
  await expectAccessible(page, 'Discover')
  await page
    .getByRole('link', { name: new RegExp(EVENT_TITLE) })
    .first()
    .click()
  await expect(page.getByRole('heading', { name: EVENT_TITLE })).toBeVisible()
  await expectAccessible(page, 'event page')

  await page.getByRole('button', { name: 'Add General ticket' }).first().click()
  await page.getByRole('button', { name: 'Add one more General ticket' }).first().click()
  await page
    .getByRole('button', { name: /Book 2 tickets/ })
    .first()
    .click()

  await expect(page.getByText('Total for 2 tickets')).toBeVisible()
  await expectAccessible(page, 'checkout (choose)')
  await page.getByRole('button', { name: 'Reserve tickets' }).click()
  await expect(page).toHaveURL(/order=/)
  await expect(page.getByRole('timer')).toBeVisible()
  await expectAccessible(page, 'checkout (hold)')
  await page.getByRole('button', { name: 'Pay ₹998' }).click()
  await expect(page.getByText('You’re in!')).toBeVisible()
  await expectAccessible(page, 'confirmation')

  await page.goto('/tickets')
  await expect(page.getByRole('heading', { name: EVENT_TITLE })).toBeVisible()
  await expectAccessible(page, 'My tickets')
  await page
    .getByRole('link', { name: /General/ })
    .first()
    .click()
  const qr = page.getByRole('img', { name: /QR code for ticket [0-9A-Z]{4}-[0-9A-Z]{4}/ })
  await expect(qr).toBeVisible()
  const label = (await qr.getAttribute('aria-label')) ?? ''
  ticketCode = label.match(/[0-9A-Z]{4}-[0-9A-Z]{4}/)?.[0] ?? ''
  expect(ticketCode).not.toBe('')
  await expectAccessible(page, 'ticket')
})

test('the organiser checks the ticket in once, and a second scan says Already used', async () => {
  const page = organiserPage
  await page.goto(`/organiser/events/${eventId}/dashboard`)
  await expect(page.getByRole('heading', { name: 'Sales over time' })).toBeVisible()
  await expectAccessible(page, 'dashboard')
  await page.goto(`/organiser/events/${eventId}/attendees`)
  await expect(page.getByText(buyer.email).first()).toBeVisible()
  await expectAccessible(page, 'attendees')

  await page.goto(`/scan/${eventId}`)

  async function typeCode() {
    const input = page.getByPlaceholder('XXXX-XXXX')
    // "Type code" toggles the form; after a scan it may still be open.
    if (!(await input.isVisible())) await page.getByRole('button', { name: 'Type code' }).click()
    await input.fill(ticketCode)
    await page.getByRole('button', { name: 'Check in' }).click()
  }

  await typeCode()
  await expect(page.getByText('Valid')).toBeVisible()
  await expectAccessible(page, 'scanner (Valid)')
  await expect(page.getByText('Valid')).toBeHidden({ timeout: 10_000 })

  await typeCode()
  await expect(page.getByText('Already used')).toBeVisible()
})

test('an admin opens the admin page', async () => {
  const page = organiserPage
  promoteToAdmin(organiser.email)
  await page.goto('/admin')
  await expect(page.getByRole('region', { name: 'Needs attention' })).toBeVisible()
  await expect(page.getByText(buyer.email).first()).toBeVisible()
  await expectAccessible(page, 'admin')
})

test('on a 390px phone the demo notice shows on buyer pages, not on the ticket or scanner', async ({
  browser,
}) => {
  const notice = (page: Page) =>
    page.getByRole('note').filter({ hasText: 'Demo site: events aren’t real' })
  const context = await browser.newContext({ viewport: { width: 390, height: 844 } })
  const page = await context.newPage()
  await page.goto('/login')
  await page.getByLabel('Email', { exact: true }).fill(buyer.email)
  await page.getByLabel('Password', { exact: true }).fill(PASSWORD)
  await page.getByRole('button', { name: 'Log in' }).click()
  await expect(page).not.toHaveURL(/\/login/)

  await page.goto('/')
  await expect(page.getByRole('link', { name: new RegExp(EVENT_TITLE) }).first()).toBeVisible()
  await expect(notice(page)).toBeVisible() // Discover

  await page
    .getByRole('link', { name: new RegExp(EVENT_TITLE) })
    .first()
    .click()
  await expect(page.getByRole('heading', { name: EVENT_TITLE })).toBeVisible()
  await expect(notice(page)).toBeVisible() // the event page (no header on phones)
  await expect(page.getByRole('button', { name: 'Go back' })).toBeInViewport()

  await page.getByRole('button', { name: 'Add General ticket' }).first().click()
  await page
    .getByRole('button', { name: /Book 1 ticket/ })
    .first()
    .click()
  await expect(page.getByText('Total for 1 ticket')).toBeVisible()
  await expect(notice(page)).toBeVisible() // checkout

  await page.goto('/tickets')
  await expect(page.getByRole('heading', { name: EVENT_TITLE })).toBeVisible()
  await expect(notice(page)).toBeVisible() // My tickets

  await page
    .getByRole('link', { name: /General/ })
    .first()
    .click()
  await expect(page.getByRole('img', { name: /QR code for ticket/ })).toBeVisible()
  await expect(notice(page)).toHaveCount(0) // the ticket QR page

  const scanner = await organiserPage.context().newPage()
  await scanner.setViewportSize({ width: 390, height: 844 })
  await scanner.goto(`/scan/${eventId}`)
  await expect(scanner.getByRole('button', { name: 'Type code' })).toBeVisible()
  await expect(notice(scanner)).toHaveCount(0) // the scanner
})

test('at 360px the organiser and admin lists are cards, nothing scrolls sideways, and axe passes', async () => {
  const page = await organiserPage.context().newPage()
  await page.setViewportSize({ width: 360, height: 800 })
  const noSidewaysScroll = async (screen: string) => {
    const extra = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    )
    expect(extra, `${screen} scrolls sideways by ${extra}px`).toBeLessThanOrEqual(0)
  }
  const check = async (screen: string, list: string) => {
    await expect(page.getByRole('list', { name: list }).first()).toBeVisible()
    await expect(page.getByRole('table')).toHaveCount(0)
    await noSidewaysScroll(screen)
    await expectAccessible(page, `${screen} at 360px`)
  }

  await page.goto('/organiser')
  await expect(page.getByRole('link', { name: EVENT_TITLE, exact: true })).toBeVisible()
  await check('organiser list', 'Your events')
  await expect(page.getByRole('link', { name: `Dashboard for ${EVENT_TITLE}` })).toBeVisible()

  await page.goto(`/organiser/events/${eventId}/dashboard`)
  await expect(page.getByRole('region', { name: 'Recent orders' })).toBeVisible()
  await expect(page.getByRole('list', { name: 'Recent orders' })).toContainText(buyer.name)
  await expect(page.getByRole('list', { name: 'Tiers' })).toBeVisible()
  // The small summaries stay tables: they fit at 360px.
  await expect(page.getByRole('table', { name: 'Orders by status' })).toBeVisible()
  await noSidewaysScroll('dashboard')
  await expectAccessible(page, 'dashboard at 360px')

  await page.goto(`/organiser/events/${eventId}/attendees`)
  await expect(page.getByRole('list', { name: 'Attendees, one card per ticket' })).toContainText(
    buyer.name,
  )
  await check('attendees', 'Attendees, one card per ticket')

  await page.goto(`/organiser/events/${eventId}`)
  await expect(page.getByRole('list', { name: 'Ticket tiers' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Move General up' })).toBeVisible()
  await check('editor', 'Ticket tiers')

  await page.goto('/admin')
  await expect(page.getByRole('list', { name: 'Users' })).toContainText(buyer.email)
  await expect(page.getByRole('list', { name: 'All events' })).toContainText(EVENT_TITLE)
  await check('admin', 'Users')
  await page.close()
})
