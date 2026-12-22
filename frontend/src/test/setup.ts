import { configure } from '@testing-library/react'
import '@testing-library/jest-dom/vitest'

// The organiser, admin and scanner pages are lazy chunks (Milestone 11). Their first import
// in a test can take over a second when the whole suite runs in parallel, so findBy* waits
// up to 5 seconds instead of the default 1.
configure({ asyncUtilTimeout: 5000 })
