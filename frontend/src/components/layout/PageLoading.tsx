import { useEffect, useState } from 'react'

/** A quiet placeholder while a lazily loaded page downloads. It stays blank for the first
 * 300ms, so a fast load never flashes a message. */
export function PageLoading() {
  const [visible, setVisible] = useState(false)
  useEffect(() => {
    const timer = window.setTimeout(() => setVisible(true), 300)
    return () => window.clearTimeout(timer)
  }, [])
  return (
    <div role="status" className="flex min-h-dvh items-center justify-center px-5">
      <span className={visible ? 'text-sm text-muted-foreground' : 'sr-only'}>Loading…</span>
    </div>
  )
}
