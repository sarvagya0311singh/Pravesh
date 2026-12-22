import { RotateCw } from 'lucide-react'

import { Button } from '@/components/ui/button'

export type ErrorKind = 'crash' | 'load'

const COPY: Record<ErrorKind, { title: string; body: string }> = {
  crash: {
    title: 'Something went wrong',
    body: 'This page hit a problem and couldn’t be shown. Reload to try again. If it keeps happening, go back to the home page.',
  },
  load: {
    title: 'This page didn’t load',
    body: 'Part of Pravesh couldn’t be downloaded, maybe because the connection dropped or a new version came out. Check your connection, then reload.',
  },
}

/** The friendly screen for unexpected crashes and failed page loads (Milestone 11). It uses
 * plain links, so it works even when the router itself is what broke. The technical detail
 * is shown only in development, never in production. */
export function ErrorScreen({ kind, detail }: { kind: ErrorKind; detail?: string }) {
  const { title, body } = COPY[kind]
  return (
    <div className="flex min-h-dvh flex-col px-5 pt-3 pb-10">
      <header className="mx-auto w-full max-w-[640px]">
        <a
          href="/"
          className="inline-flex min-h-11 items-center font-display text-xl font-bold text-foreground"
        >
          Pravesh
        </a>
      </header>
      <main className="mx-auto mt-16 w-full max-w-[640px]">
        <h1 className="text-[28px] leading-[1.2] font-semibold">{title}</h1>
        <p className="mt-3 max-w-[60ch] text-text-secondary">{body}</p>
        <div className="mt-8 flex flex-col gap-3 sm:flex-row">
          <Button size="lg" onClick={() => window.location.reload()}>
            <RotateCw aria-hidden />
            Reload
          </Button>
          <Button asChild size="lg" variant="secondary">
            <a href="/">Go home</a>
          </Button>
        </div>
        {import.meta.env.DEV && detail && (
          <pre className="mt-10 max-h-64 overflow-auto rounded-lg border border-border bg-card p-4 font-mono text-xs whitespace-pre-wrap text-muted-foreground">
            {detail}
          </pre>
        )}
      </main>
    </div>
  )
}
