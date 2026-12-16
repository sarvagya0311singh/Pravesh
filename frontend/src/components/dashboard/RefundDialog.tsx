import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Dialog } from 'radix-ui'
import { useId, useState, type FormEvent } from 'react'

import { FormAlert } from '@/components/auth/FormAlert'
import { Button } from '@/components/ui/button'
import { REFUND_REASON_MAX, refundConsequences, refundOrder } from '@/lib/dashboard'
import { errorMessage } from '@/lib/errors'
import { formatRupees } from '@/lib/money'

export interface RefundTarget {
  orderId: string
  orderRef: string
  buyerName: string
  tickets: number
  totalPaise: number
}

/**
 * "Refund order" (D-061): a destructive button that opens a dialog. The organiser must type
 * a reason, sees exactly what will happen, then confirms. A double click can't refund twice:
 * the server refuses a second request, and the button is disabled while one is in flight.
 */
export function RefundDialog({
  eventId,
  target,
  seatsReturn,
  compact,
}: {
  eventId: string
  target: RefundTarget
  seatsReturn: boolean
  compact?: boolean
}) {
  const [open, setOpen] = useState(false)
  const [reason, setReason] = useState('')
  const [touched, setTouched] = useState(false)
  const reasonId = useId()
  const queryClient = useQueryClient()
  const refund = useMutation({
    mutationFn: () => refundOrder(eventId, target.orderId, reason.trim()),
    onSuccess: () => {
      setOpen(false)
      void queryClient.invalidateQueries({ queryKey: ['organiser'] })
    },
  })
  const missing = reason.trim().length === 0
  const showMissing = touched && missing

  function submit(e: FormEvent) {
    e.preventDefault()
    setTouched(true)
    if (missing || refund.isPending) return
    refund.mutate()
  }

  return (
    <Dialog.Root
      open={open}
      onOpenChange={(next) => {
        setOpen(next)
        if (!next) {
          setReason('')
          setTouched(false)
          refund.reset()
        }
      }}
    >
      <Dialog.Trigger asChild>
        <Button variant="destructive" size={compact ? 'sm' : 'default'}>
          Refund <span className="sr-only">order {target.orderRef}</span>
        </Button>
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-background/70" />
        <Dialog.Content className="fixed top-1/2 left-1/2 z-50 w-[calc(100%-40px)] max-w-[480px] -translate-x-1/2 -translate-y-1/2 rounded-2xl border border-border bg-card p-6">
          <Dialog.Title className="text-lg leading-[1.3] font-semibold">
            Refund order {target.orderRef}?
          </Dialog.Title>
          <Dialog.Description className="mt-1 text-sm text-muted-foreground">
            {target.buyerName || 'The buyer'} gets {formatRupees(target.totalPaise)} back in full.
          </Dialog.Description>
          <form onSubmit={submit} noValidate className="mt-4">
            <ul className="flex list-disc flex-col gap-1 pl-5 text-sm text-text-secondary">
              {refundConsequences(target.tickets, seatsReturn).map((line) => (
                <li key={line}>{line}</li>
              ))}
            </ul>
            <label
              htmlFor={reasonId}
              className="mt-5 block text-[13px] font-medium text-text-secondary"
            >
              Reason (the buyer sees this)
            </label>
            <textarea
              id={reasonId}
              value={reason}
              maxLength={REFUND_REASON_MAX}
              rows={3}
              onChange={(e) => setReason(e.target.value)}
              onBlur={() => setTouched(true)}
              aria-invalid={showMissing || undefined}
              aria-describedby={`${reasonId}-help`}
              className="bg-raised mt-1.5 w-full rounded-md border border-border px-3 py-2 text-base outline-none placeholder:text-muted-foreground focus-visible:border-gold focus-visible:ring-3 focus-visible:ring-gold/30 aria-invalid:border-danger"
              placeholder="For example: the buyer asked to cancel"
            />
            <p id={`${reasonId}-help`} className="mt-1 flex justify-between text-[13px]">
              <span className={showMissing ? 'text-danger' : 'text-muted-foreground'}>
                {showMissing ? 'Add a reason before refunding.' : 'Required.'}
              </span>
              <span className="text-muted-foreground tabular-nums">
                {reason.length}/{REFUND_REASON_MAX}
              </span>
            </p>
            <div className="mt-3">
              <FormAlert message={errorMessage(refund.error)} />
            </div>
            <div className="mt-5 flex justify-end gap-3">
              <Dialog.Close asChild>
                <Button type="button" variant="ghost">
                  Keep the order
                </Button>
              </Dialog.Close>
              <Button type="submit" variant="destructive" disabled={missing || refund.isPending}>
                {refund.isPending ? 'Refunding…' : `Refund ${formatRupees(target.totalPaise)}`}
              </Button>
            </div>
          </form>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}
