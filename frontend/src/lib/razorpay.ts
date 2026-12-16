/**
 * Razorpay Standard Checkout (D-043): the script is loaded once, on the first "Pay", and the
 * modal is opened with the options the server returns. The browser never decides that an
 * order is paid: success only starts a server-side check (POST /api/payments/verify).
 */
import type { PayOptions } from '@/lib/checkout'

export const CHECKOUT_SCRIPT = 'https://checkout.razorpay.com/v1/checkout.js'
/** Marquee Gold (DESIGN.md), so Checkout's buttons match ours. */
export const THEME_COLOR = '#D4A853'

export interface CheckoutSuccess {
  razorpay_payment_id: string
  razorpay_order_id: string
  razorpay_signature: string
}

export interface CheckoutFailure {
  error?: { code?: string; description?: string; reason?: string }
}

interface RazorpayInstance {
  open(): void
  on(event: 'payment.failed', handler: (response: CheckoutFailure) => void): void
}

type RazorpayConstructor = new (options: Record<string, unknown>) => RazorpayInstance

declare global {
  interface Window {
    Razorpay?: RazorpayConstructor
  }
}

let loading: Promise<RazorpayConstructor> | null = null

/** Adds checkout.js to the page the first time; later calls reuse the same promise. */
export function loadCheckout(): Promise<RazorpayConstructor> {
  if (window.Razorpay) return Promise.resolve(window.Razorpay)
  if (loading) return loading
  loading = new Promise<RazorpayConstructor>((resolve, reject) => {
    const script = document.createElement('script')
    script.src = CHECKOUT_SCRIPT
    script.async = true
    script.onload = () =>
      window.Razorpay ? resolve(window.Razorpay) : reject(new Error('Checkout did not load'))
    script.onerror = () => {
      script.remove()
      reject(new Error('Checkout did not load'))
    }
    document.head.appendChild(script)
  }).catch((err: unknown) => {
    loading = null // let the next click try again
    throw err
  })
  return loading
}

export interface CheckoutHandlers {
  onSuccess: (response: CheckoutSuccess) => void
  onDismiss: () => void
  onFailure: (response: CheckoutFailure) => void
}

/** Opens the Checkout modal for a hold. */
export async function openCheckout(options: PayOptions, handlers: CheckoutHandlers): Promise<void> {
  const Razorpay = await loadCheckout()
  const rzp = new Razorpay({
    key: options.key_id,
    order_id: options.razorpay_order_id,
    amount: options.amount,
    currency: options.currency,
    name: options.name,
    description: options.description,
    prefill: options.prefill,
    theme: { color: THEME_COLOR },
    // Checkout stops taking the payment when the hold ends (seconds).
    timeout: options.timeout,
    handler: handlers.onSuccess,
    modal: { ondismiss: handlers.onDismiss },
  })
  rzp.on('payment.failed', handlers.onFailure)
  rzp.open()
}
