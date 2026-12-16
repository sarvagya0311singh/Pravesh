import { useEffect, useState } from 'react'

import { msLeft } from '@/lib/checkout'

/**
 * Milliseconds left until `expiresAt`, by the server's clock (`offset` from clockOffset),
 * re-rendering a few times a second until it reaches 0.
 */
export function useCountdown(expiresAt: string | null, offset: number): number {
  const [left, setLeft] = useState(() => (expiresAt ? msLeft(expiresAt, offset) : 0))

  useEffect(() => {
    if (!expiresAt) return
    const tick = () => setLeft(msLeft(expiresAt, offset))
    tick()
    const id = window.setInterval(() => {
      const next = msLeft(expiresAt, offset)
      setLeft(next)
      if (next === 0) window.clearInterval(id)
    }, 250)
    return () => window.clearInterval(id)
  }, [expiresAt, offset])

  return expiresAt ? left : 0
}
