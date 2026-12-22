import { useId, type ComponentProps, type ReactNode } from 'react'

import { cn } from '@/lib/utils'

/**
 * Dashboard form controls (DESIGN.md "Inputs": 40px on the dashboard, 10px radius, Raised fill,
 * label above, error or hint below). The buyer-facing auth pages use the larger TextField.
 */

const control = cn(
  'w-full rounded-md border border-border bg-raised px-3 text-sm text-foreground',
  'transition-[border-color,box-shadow] duration-(--pv-color-duration) ease-out-snap',
  'placeholder:text-muted-foreground disabled:opacity-50',
  'focus-visible:border-gold focus-visible:ring-3 focus-visible:ring-gold/30 focus-visible:outline-none',
  'aria-invalid:border-danger',
)

interface ShellProps {
  label: string
  error?: string
  hint?: string
  className?: string
  children: (props: { id: string; 'aria-invalid'?: true; 'aria-describedby'?: string }) => ReactNode
}

export function Field({ label, error, hint, className, children }: ShellProps) {
  const id = useId()
  const describedBy = error ? `${id}-error` : hint ? `${id}-hint` : undefined
  return (
    <div className={className}>
      <label htmlFor={id} className="text-[13px] leading-[1.3] font-medium text-text-secondary">
        {label}
      </label>
      <div className="mt-1.5">
        {children({
          id,
          'aria-invalid': error ? true : undefined,
          'aria-describedby': describedBy,
        })}
      </div>
      {error ? (
        <p id={`${id}-error`} className="mt-1.5 text-[13px] text-danger">
          {error}
        </p>
      ) : hint ? (
        <p id={`${id}-hint`} className="mt-1.5 text-[13px] text-muted-foreground">
          {hint}
        </p>
      ) : null}
    </div>
  )
}

type FieldBits = { label: string; error?: string; hint?: string; className?: string }

export function InputField({
  label,
  error,
  hint,
  className,
  ...props
}: FieldBits & Omit<ComponentProps<'input'>, 'id'>) {
  return (
    <Field label={label} error={error} hint={hint} className={className}>
      {(a11y) => <input {...a11y} {...props} className={cn(control, 'h-11 lg:h-10')} />}
    </Field>
  )
}

export function SelectField({
  label,
  error,
  hint,
  className,
  children,
  ...props
}: FieldBits & Omit<ComponentProps<'select'>, 'id'>) {
  return (
    <Field label={label} error={error} hint={hint} className={className}>
      {(a11y) => (
        <select {...a11y} {...props} className={cn(control, 'h-11 pr-8 lg:h-10')}>
          {children}
        </select>
      )}
    </Field>
  )
}

export function TextareaField({
  label,
  error,
  hint,
  className,
  ...props
}: FieldBits & Omit<ComponentProps<'textarea'>, 'id'>) {
  return (
    <Field label={label} error={error} hint={hint} className={className}>
      {(a11y) => (
        <textarea {...a11y} {...props} className={cn(control, 'min-h-28 py-2.5 leading-[1.5]')} />
      )}
    </Field>
  )
}
