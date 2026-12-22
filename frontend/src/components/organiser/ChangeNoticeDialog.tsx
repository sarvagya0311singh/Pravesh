import { AlertDialog } from 'radix-ui'

import { Button } from '@/components/ui/button'
import { holdersLine, type ChangePreview } from '@/lib/events'

/** Asked before saving a published event whose date, time or place changes (Milestone 11):
 * the server worked out what changed and how many people hold a valid ticket. */
export function ChangeNoticeDialog({
  preview,
  onConfirm,
  onCancel,
}: {
  preview: ChangePreview | null
  onConfirm: () => void
  onCancel: () => void
}) {
  return (
    <AlertDialog.Root open={preview !== null} onOpenChange={(open) => !open && onCancel()}>
      <AlertDialog.Portal>
        <AlertDialog.Overlay className="fixed inset-0 z-40 bg-background/70" />
        <AlertDialog.Content className="fixed top-1/2 left-1/2 z-50 max-h-[calc(100dvh-40px)] w-[calc(100%-40px)] max-w-[480px] -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-2xl border border-border bg-card p-6">
          <AlertDialog.Title className="text-lg leading-[1.3] font-semibold">
            Email ticket holders about this change?
          </AlertDialog.Title>
          <AlertDialog.Description className="mt-2 text-sm text-foreground">
            {preview && holdersLine(preview.recipients)}
          </AlertDialog.Description>
          {preview && (
            <dl className="mt-4 flex flex-col divide-y divide-border border-y border-border text-[13px]">
              {preview.changes.map((change) => (
                <div key={change.field} className="py-2">
                  <dt className="font-medium text-muted-foreground">{change.label}</dt>
                  <dd className="mt-0.5 text-muted-foreground">
                    <span className="sr-only">Was </span>
                    <span className="line-through">{change.old}</span>
                  </dd>
                  <dd className="text-foreground">
                    <span className="sr-only">Now </span>
                    {change.new}
                  </dd>
                </div>
              ))}
            </dl>
          )}
          <p className="mt-3 text-[13px] text-muted-foreground">
            The email shows what changed and the new details. Their tickets stay valid.
          </p>
          <div className="mt-6 flex flex-wrap justify-end gap-3">
            <AlertDialog.Cancel asChild>
              <Button variant="ghost">Keep editing</Button>
            </AlertDialog.Cancel>
            <AlertDialog.Action asChild>
              <Button onClick={onConfirm}>Save and email them</Button>
            </AlertDialog.Action>
          </div>
        </AlertDialog.Content>
      </AlertDialog.Portal>
    </AlertDialog.Root>
  )
}
