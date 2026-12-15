import { CircleAlert } from 'lucide-react'

/** A form-level error: what happened and what to do (DESIGN.md content rules). */
export function FormAlert({ message }: { message: string | null | undefined }) {
  if (!message) return null
  return (
    <div
      role="alert"
      className="flex gap-2.5 rounded-lg border border-danger/40 bg-danger/10 p-3 text-sm text-danger"
    >
      <CircleAlert aria-hidden className="mt-px size-4 shrink-0" />
      <p>{message}</p>
    </div>
  )
}
