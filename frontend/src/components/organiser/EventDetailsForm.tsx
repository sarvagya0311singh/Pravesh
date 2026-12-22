import { useState, type FormEvent } from 'react'

import { FormAlert } from '@/components/auth/FormAlert'
import { InputField, SelectField, TextareaField } from '@/components/form/Field'
import { Button } from '@/components/ui/button'
import { timeZoneOptions, toInputValue } from '@/lib/datetime'
import { errorMessage, fieldErrors } from '@/lib/errors'
import { CATEGORY_LABEL, type Category, type EventDetail, type EventInput } from '@/lib/events'

type Errors = Partial<Record<keyof EventInput, string>>

interface Values {
  title: string
  category: Category
  description: string
  venue_name: string
  venue_address: string
  city: string
  timezone: string
  starts_at_local: string
  ends_at_local: string
  capacity: string
}

function initial(event?: EventDetail): Values {
  return {
    title: event?.title ?? '',
    category: event?.category ?? 'concert',
    description: event?.description ?? '',
    venue_name: event?.venue_name ?? '',
    venue_address: event?.venue_address ?? '',
    city: event?.city ?? '',
    timezone: event?.timezone ?? 'Asia/Kolkata',
    starts_at_local: toInputValue(event?.starts_at_local),
    ends_at_local: toInputValue(event?.ends_at_local),
    capacity: event ? String(event.capacity) : '',
  }
}

function validate(v: Values): Errors {
  const errors: Errors = {}
  if (v.title.trim().length < 3) errors.title = 'Use at least 3 characters.'
  if (v.title.trim().length > 120) errors.title = 'Use at most 120 characters.'
  if (!v.starts_at_local) errors.starts_at_local = 'Choose when the event starts.'
  if (!v.ends_at_local) errors.ends_at_local = 'Choose when the event ends.'
  else if (v.starts_at_local && v.ends_at_local <= v.starts_at_local)
    errors.ends_at_local = 'The event must end after it starts.'
  const capacity = Number(v.capacity)
  if (!Number.isInteger(capacity) || capacity < 1 || capacity > 100_000)
    errors.capacity = 'Enter a whole number from 1 to 1,00,000.'
  if (v.description.length > 5000) errors.description = 'Use at most 5,000 characters.'
  return errors
}

/** Details of an event: used to create a draft and to edit an existing event. */
export function EventDetailsForm({
  event,
  onSubmit,
  pending,
  error,
  submitLabel,
  submitVariant = 'default',
  disabled,
}: {
  event?: EventDetail
  onSubmit: (input: EventInput) => void
  pending: boolean
  error: unknown
  submitLabel: string
  submitVariant?: 'default' | 'outline'
  disabled?: boolean
}) {
  const [values, setValues] = useState(() => initial(event))
  const [submitted, setSubmitted] = useState(false)
  const errors = submitted ? validate(values) : {}
  const server = fieldErrors(error) as Errors
  const set = (key: keyof Values) => (e: { target: { value: string } }) =>
    setValues((v) => ({ ...v, [key]: e.target.value }))
  const err = (key: keyof EventInput) => errors[key] ?? server[key]

  function submit(e: FormEvent) {
    e.preventDefault()
    setSubmitted(true)
    if (Object.keys(validate(values)).length) return
    onSubmit({
      ...values,
      title: values.title.trim(),
      capacity: Number(values.capacity),
    })
  }

  return (
    <form noValidate onSubmit={submit}>
      <fieldset disabled={disabled} className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <FormAlert message={Object.keys(server).length ? null : errorMessage(error)} />
        <InputField
          className="md:col-span-2"
          label="Title"
          value={values.title}
          onChange={set('title')}
          error={err('title')}
          maxLength={120}
        />
        <SelectField
          label="Category"
          value={values.category}
          onChange={set('category')}
          error={err('category')}
        >
          {Object.entries(CATEGORY_LABEL).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </SelectField>
        <InputField
          label="Capacity"
          type="number"
          inputMode="numeric"
          min={1}
          max={100000}
          value={values.capacity}
          onChange={set('capacity')}
          error={err('capacity')}
          hint="The most people the venue can hold for this event."
        />
        <TextareaField
          className="md:col-span-2"
          label="Description"
          value={values.description}
          onChange={set('description')}
          error={err('description')}
          hint="Plain text. Line breaks are kept."
        />
        <InputField
          label="Venue"
          value={values.venue_name}
          onChange={set('venue_name')}
          error={err('venue_name')}
        />
        <InputField label="City" value={values.city} onChange={set('city')} error={err('city')} />
        <InputField
          className="md:col-span-2"
          label="Venue address"
          value={values.venue_address}
          onChange={set('venue_address')}
          error={err('venue_address')}
        />
        <InputField
          label="Starts"
          type="datetime-local"
          value={values.starts_at_local}
          onChange={set('starts_at_local')}
          error={err('starts_at_local')}
        />
        <InputField
          label="Ends"
          type="datetime-local"
          value={values.ends_at_local}
          onChange={set('ends_at_local')}
          error={err('ends_at_local')}
        />
        <SelectField
          className="md:col-span-2"
          label="Time zone"
          value={values.timezone}
          onChange={set('timezone')}
          error={err('timezone')}
          hint="Start and end times are in this time zone."
        >
          {timeZoneOptions(values.timezone).map((tz) => (
            <option key={tz} value={tz}>
              {tz.replaceAll('_', ' ')}
            </option>
          ))}
        </SelectField>
        <div className="md:col-span-2">
          <Button type="submit" variant={submitVariant} disabled={pending}>
            {pending ? 'Saving…' : submitLabel}
          </Button>
        </div>
      </fieldset>
    </form>
  )
}
