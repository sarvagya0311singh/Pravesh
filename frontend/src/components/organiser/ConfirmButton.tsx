import { AlertDialog } from 'radix-ui'
import type { ComponentProps, ReactNode } from 'react'

import { Button } from '@/components/ui/button'

/** A button that asks before doing something hard to undo (publish, cancel, delete). */
export function ConfirmButton({
  title,
  description,
  confirmLabel,
  onConfirm,
  destructive,
  children,
  ...buttonProps
}: {
  title: string
  description: ReactNode
  confirmLabel: string
  onConfirm: () => void
  destructive?: boolean
  children: ReactNode
} & Omit<ComponentProps<typeof Button>, 'onClick'>) {
  return (
    <AlertDialog.Root>
      <AlertDialog.Trigger asChild>
        <Button {...buttonProps}>{children}</Button>
      </AlertDialog.Trigger>
      <AlertDialog.Portal>
        <AlertDialog.Overlay className="fixed inset-0 z-40 bg-background/70" />
        <AlertDialog.Content className="fixed top-1/2 left-1/2 z-50 w-[calc(100%-40px)] max-w-[440px] -translate-x-1/2 -translate-y-1/2 rounded-2xl border border-border bg-card p-6">
          <AlertDialog.Title className="text-lg leading-[1.3] font-semibold">
            {title}
          </AlertDialog.Title>
          <AlertDialog.Description className="mt-2 text-sm text-muted-foreground">
            {description}
          </AlertDialog.Description>
          <div className="mt-6 flex justify-end gap-3">
            <AlertDialog.Cancel asChild>
              <Button variant="ghost">Keep it as it is</Button>
            </AlertDialog.Cancel>
            <AlertDialog.Action asChild>
              <Button variant={destructive ? 'destructive' : 'default'} onClick={onConfirm}>
                {confirmLabel}
              </Button>
            </AlertDialog.Action>
          </div>
        </AlertDialog.Content>
      </AlertDialog.Portal>
    </AlertDialog.Root>
  )
}
