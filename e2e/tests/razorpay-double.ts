/**
 * A test double for Razorpay's checkout.js (D-069). The page loads the real script URL; this
 * answers it with a tiny stand-in whose `open()` asks the e2e API to "complete" Checkout:
 * the server records a captured payment, confirms it through a signed webhook, and returns
 * the three signed values Razorpay gives the browser, which then go to /api/payments/verify
 * exactly as after a real payment. Only the API started with APP_ENV=test has that route.
 */
import type { Page } from '@playwright/test'

const CHECKOUT_SCRIPT = 'https://checkout.razorpay.com/v1/checkout.js'

const DOUBLE = `
window.Razorpay = class {
  constructor(options) { this.options = options }
  on() {}
  open() {
    fetch('/api/test/razorpay/checkout', {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ razorpay_order_id: this.options.order_id }),
    })
      .then((res) => res.json())
      .then((success) => this.options.handler(success))
  }
}
`

export async function fakeRazorpayCheckout(page: Page): Promise<void> {
  await page.route(CHECKOUT_SCRIPT, (route) =>
    route.fulfill({ status: 200, contentType: 'application/javascript', body: DOUBLE }),
  )
}
