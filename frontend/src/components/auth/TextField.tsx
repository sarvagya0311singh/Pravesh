import { Eye, EyeOff } from 'lucide-react'
import { useId, useState, type ComponentProps } from 'react'

import { cn } from '@/lib/utils'

type Props = Omit<ComponentProps<'input'>, 'id'> & {
  label: string
  error?: string
  hint?: string
}

/** Label above, 48px input, error or hint below (DESIGN.md "Inputs"). */
export function TextField({ label, error, hint, type = 'text', className, ...props }: Props) {
  const id = useId()
  const [revealed, setRevealed] = useState(false)
  const isPassword = type === 'password'
  const describedBy = error ? `${id}-error` : hint ? `${id}-hint` : undefined

  return (
    <div className={className}>
      <label htmlFor={id} className="text-[13px] leading-[1.3] font-medium text-text-secondary">
        {label}
      </label>
      <div className="relative mt-1.5">
        <input
          id={id}
          type={isPassword && revealed ? 'text' : type}
          aria-invalid={error ? true : undefined}
          aria-describedby={describedBy}
          className={cn(
            'bg-raised h-12 w-full rounded-lg border border-border px-3.5 text-base text-foreground',
            'transition-[border-color,box-shadow] duration-(--pv-color-duration) ease-out-snap',
            'placeholder:text-muted-foreground',
            'focus-visible:border-gold focus-visible:ring-3 focus-visible:ring-gold/30 focus-visible:outline-none',
            'aria-invalid:border-danger',
            isPassword && 'pr-12',
          )}
          {...props}
        />
        {isPassword && (
          <button
            type="button"
            onClick={() => setRevealed((r) => !r)}
            aria-label={revealed ? 'Hide password' : 'Show password'}
            aria-pressed={revealed}
            className="absolute inset-y-0 right-0 flex w-12 items-center justify-center rounded-r-lg text-muted-foreground transition-colors duration-(--pv-color-duration) hover:text-foreground focus-visible:text-foreground focus-visible:outline-none"
          >
            {revealed ? <EyeOff className="size-5" /> : <Eye className="size-5" />}
          </button>
        )}
      </div>
      {error ? (
        <p id={`${id}-error`} className="mt-1.5 text-sm text-danger">
          {error}
        </p>
      ) : hint ? (
        <p id={`${id}-hint`} className="mt-1.5 text-sm text-muted-foreground">
          {hint}
        </p>
      ) : null}
    </div>
  )
}
