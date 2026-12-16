import { ImagePlus } from 'lucide-react'
import { useRef, useState } from 'react'

import { FormAlert } from '@/components/auth/FormAlert'
import { Button } from '@/components/ui/button'
import { useEventMutation } from '@/hooks/useEvents'
import { errorMessage, fieldErrors } from '@/lib/errors'
import { removeCover, uploadCover, type EventDetail } from '@/lib/events'

const MAX_BYTES = 5 * 1024 * 1024
const TYPES = ['image/jpeg', 'image/png', 'image/webp']

/** Cover image: JPEG, PNG or WebP up to 5 MB; the server re-encodes it (D-028b). */
export function CoverSection({ event, disabled }: { event: EventDetail; disabled?: boolean }) {
  const input = useRef<HTMLInputElement>(null)
  const [localError, setLocalError] = useState<string>()
  const upload = useEventMutation(event.id, (file: File) => uploadCover(event.id, file))
  const remove = useEventMutation(event.id, () => removeCover(event.id))
  const busy = upload.isPending || remove.isPending
  const serverError = fieldErrors(upload.error).file ?? errorMessage(upload.error ?? remove.error)

  function pick(file: File | undefined) {
    if (!file) return
    if (!TYPES.includes(file.type)) {
      setLocalError('Choose a JPEG, PNG or WebP image.')
    } else if (file.size > MAX_BYTES) {
      setLocalError('That image is bigger than 5 MB. Choose a smaller file.')
    } else {
      setLocalError(undefined)
      upload.mutate(file)
    }
    if (input.current) input.current.value = ''
  }

  return (
    <section className="rounded-lg border border-border bg-card p-5">
      <h2 className="text-[17px] font-semibold">Cover image</h2>
      <p className="mt-1 text-[13px] text-muted-foreground">
        Recommended. JPEG, PNG or WebP, up to 5 MB. Wide images (16:9) look best.
      </p>
      <div className="bg-raised mt-4 aspect-video overflow-hidden rounded-md border border-border">
        {event.cover_url ? (
          <img
            src={event.cover_url}
            alt={`Cover for ${event.title}`}
            className="size-full object-cover"
          />
        ) : (
          <div className="flex size-full items-center justify-center text-muted-foreground">
            <ImagePlus aria-hidden className="size-6" />
          </div>
        )}
      </div>
      <div className="mt-3">
        <FormAlert message={localError ?? serverError} />
      </div>
      <input
        ref={input}
        type="file"
        accept={TYPES.join(',')}
        className="sr-only"
        aria-label="Choose a cover image"
        onChange={(e) => pick(e.target.files?.[0])}
        disabled={disabled || busy}
      />
      <div className="mt-3 flex gap-2">
        <Button
          variant="outline"
          disabled={disabled || busy}
          onClick={() => input.current?.click()}
        >
          {upload.isPending ? 'Uploading…' : event.cover_url ? 'Replace image' : 'Upload image'}
        </Button>
        {event.cover_url && (
          <Button
            variant="ghost"
            disabled={disabled || busy}
            onClick={() => remove.mutate(undefined)}
          >
            Remove
          </Button>
        )}
      </div>
    </section>
  )
}
