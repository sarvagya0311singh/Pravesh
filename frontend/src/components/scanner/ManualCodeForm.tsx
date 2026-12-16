import { useState, type FormEvent } from 'react'

import { Button } from '@/components/ui/button'
import { formatTicketCode, isCompleteCode } from '@/lib/checkin'

/** Type a ticket's short code when its QR won't scan. Formats as XXXX-XXXX while typing. */
export function ManualCodeForm({
  disabled,
  onSubmit,
}: {
  disabled?: boolean
  onSubmit: (code: string) => void
}) {
  const [code, setCode] = useState('')
  const complete = isCompleteCode(code)

  function submit(e: FormEvent) {
    e.preventDefault()
    if (!complete || disabled) return
    onSubmit(code)
    setCode('')
  }

  return (
    <form onSubmit={submit} aria-label="Type a ticket code" className="flex items-end gap-2">
      <label className="flex flex-1 flex-col gap-1.5">
        <span className="text-[13px] font-medium text-muted-foreground">Ticket code</span>
        <input
          value={code}
          onChange={(e) => setCode(formatTicketCode(e.target.value))}
          placeholder="XXXX-XXXX"
          inputMode="text"
          autoCapitalize="characters"
          autoComplete="off"
          autoCorrect="off"
          spellCheck={false}
          enterKeyHint="go"
          maxLength={9}
          className="bg-raised h-12 w-full rounded-lg border border-border px-3 font-mono text-[22px] font-semibold tracking-[0.12em] text-foreground placeholder:text-muted-foreground/60 focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none"
        />
      </label>
      <Button type="submit" className="h-12 px-5" disabled={!complete || disabled}>
        Check in
      </Button>
    </form>
  )
}
