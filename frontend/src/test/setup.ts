import { configure } from '@testing-library/react'
import { beforeEach } from 'vitest'
import '@testing-library/jest-dom/vitest'

// The organiser, admin and scanner pages are lazy chunks (Milestone 11). Their first import
// in a test can take over a second when the whole suite runs in parallel, so findBy* waits
// up to 5 seconds instead of the default 1.
configure({ asyncUtilTimeout: 5000 })

// A GET that can't reach the API fails at once in tests, instead of retrying for minutes
// while a demo server "wakes up" (lib/wake.ts). The wake tests set their own short times.
beforeEach(async () => {
  const { resetWake, setWakeTiming } = await import('@/lib/wake')
  setWakeTiming({ giveUpAfterMs: 0 })
  resetWake()
})
