import { CHECKOUT_SCRIPT, loadCheckout } from '@/lib/razorpay'

afterEach(() => {
  vi.unstubAllGlobals()
  document.head.querySelectorAll('script').forEach((s) => s.remove())
})

test('checkout.js is added to the page once, however often Pay is pressed', async () => {
  const first = loadCheckout()
  const second = loadCheckout()
  const scripts = document.head.querySelectorAll(`script[src="${CHECKOUT_SCRIPT}"]`)
  expect(scripts).toHaveLength(1)

  class FakeRazorpay {}
  vi.stubGlobal('Razorpay', FakeRazorpay)
  scripts[0].dispatchEvent(new Event('load'))

  await expect(first).resolves.toBe(FakeRazorpay)
  await expect(second).resolves.toBe(FakeRazorpay)
  await expect(loadCheckout()).resolves.toBe(FakeRazorpay) // already there: no new script
  expect(document.head.querySelectorAll('script')).toHaveLength(1)
})
