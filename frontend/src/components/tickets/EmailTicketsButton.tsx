import { useMutation } from '@tanstack/react-query'
import { Mail } from 'lucide-react'

import { DemoEmailNote } from '@/components/demo/DemoNotices'
import { Button } from '@/components/ui/button'
import { errorMessage } from '@/lib/errors'
import { emailTicketsAgain } from '@/lib/tickets'
import { cn } from '@/lib/utils'

/** "Email my tickets again" for a paid order; the answer (or the limit) is shown below. */
export function EmailTicketsButton({
  orderId,
  className,
}: {
  orderId: string
  className?: string
}) {
  const send = useMutation({ mutationFn: () => emailTicketsAgain(orderId) })
  return (
    <div className={cn('flex flex-col gap-2', className)}>
      <Button
        variant="ghost"
        size="lg"
        className="w-full"
        disabled={send.isPending}
        onClick={() => send.mutate()}
      >
        <Mail aria-hidden />
        {send.isPending ? 'Sending…' : 'Email my tickets again'}
      </Button>
      <p
        role="status"
        className={cn(
          'text-center text-sm empty:hidden',
          send.isError ? 'text-danger' : 'text-success',
        )}
      >
        {send.isSuccess ? (
          <>
            {send.data.message}
            <DemoEmailNote />
          </>
        ) : send.isError ? (
          errorMessage(send.error)
        ) : (
          ''
        )}
      </p>
    </div>
  )
}
