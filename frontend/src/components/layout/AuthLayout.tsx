import type { ReactNode } from 'react'

import { Wordmark } from '@/components/layout/Wordmark'

/** Buyer-facing auth screens: a calm Card on Lobby Black, mobile-first (DESIGN.md). */
export function AuthLayout({
  title,
  subtitle,
  children,
  footer,
}: {
  title: string
  subtitle?: string
  children: ReactNode
  footer?: ReactNode
}) {
  return (
    <div className="flex min-h-dvh flex-col px-5 pt-3 pb-8">
      <header>
        <Wordmark />
      </header>
      <main className="flex flex-1 items-start justify-center pt-6 md:items-center md:pt-0">
        <div className="w-full max-w-[400px]">
          <section className="rounded-lg border border-border bg-card p-6">
            <h1 className="font-display text-[28px] leading-[1.15] font-bold">{title}</h1>
            {subtitle && <p className="mt-2 text-sm text-text-secondary">{subtitle}</p>}
            <div className="mt-6">{children}</div>
          </section>
          {footer && <div className="mt-6 text-center text-sm text-muted-foreground">{footer}</div>}
        </div>
      </main>
    </div>
  )
}
