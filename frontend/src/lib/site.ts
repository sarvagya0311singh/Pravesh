import { apiFetch } from '@/lib/api'

/** Public site settings, read from the API at runtime so one build serves any site (D-077). */
export interface Site {
  demo_mode: boolean
}

export function getSite(signal?: AbortSignal): Promise<Site> {
  return apiFetch<Site>('/api/site', { signal })
}

/** Razorpay's official test card, UPI and netbanking details (checked 2026-12-23). */
export const RAZORPAY_TEST_DETAILS_URL =
  'https://razorpay.com/docs/payments/payments/test-card-details'
