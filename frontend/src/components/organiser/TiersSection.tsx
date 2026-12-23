import { ArrowDown, ArrowUp, Pencil, Trash2 } from 'lucide-react'
import { useState, type FormEvent } from 'react'

import { FormAlert } from '@/components/auth/FormAlert'
import { InputField } from '@/components/form/Field'
import { ConfirmButton } from '@/components/organiser/ConfirmButton'
import { RowCard, RowCards } from '@/components/organiser/RowCards'
import { Button } from '@/components/ui/button'
import { useEventMutation } from '@/hooks/useEvents'
import { useWideLayout } from '@/hooks/useMediaQuery'
import { formatEventDateTime, toInputValue } from '@/lib/datetime'
import { errorMessage, fieldErrors } from '@/lib/errors'
import {
  checkTierCapacity,
  createTier,
  deleteTier,
  reorderTiers,
  updateTier,
  type EventDetail,
  type Tier,
  type TierInput,
} from '@/lib/events'
import { formatRupees, paiseToRupeesInput, rupeesToPaise } from '@/lib/money'

const num = (n: number) => n.toLocaleString('en-IN')

interface FormValues {
  name: string
  description: string
  price: string
  quantity: string
  sale_starts_at_local: string
  sale_ends_at_local: string
}

type Errors = Partial<Record<keyof FormValues | keyof TierInput, string>>

function initial(tier?: Tier): FormValues {
  return {
    name: tier?.name ?? '',
    description: tier?.description ?? '',
    price: tier ? paiseToRupeesInput(tier.price_paise) : '',
    quantity: tier ? String(tier.quantity) : '',
    sale_starts_at_local: toInputValue(tier?.sale_starts_at_local),
    sale_ends_at_local: toInputValue(tier?.sale_ends_at_local),
  }
}

/** Add or edit one tier. The capacity check runs live as the quantity is typed. */
export function TierForm({
  event,
  tier,
  onDone,
}: {
  event: EventDetail
  tier?: Tier
  onDone: () => void
}) {
  const [values, setValues] = useState(() => initial(tier))
  const [submitted, setSubmitted] = useState(false)
  const save = useEventMutation(event.id, (input: TierInput) =>
    tier ? updateTier(event.id, tier.id, input) : createTier(event.id, input),
  )

  const quantity = Number(values.quantity)
  const capacity = checkTierCapacity(
    event.capacity,
    event.tiers,
    Number.isFinite(quantity) ? quantity : 0,
    tier?.id,
  )
  const pricePaise = rupeesToPaise(values.price)

  const errors: Errors = {}
  if (capacity.error) errors.quantity = capacity.error // shown live, before submitting
  if (submitted) {
    if (!values.name.trim()) errors.name = 'Give the tier a name, like General or VIP.'
    if (pricePaise === null) errors.price = 'Enter a price in rupees, like 499 or 499.50.'
    else if (pricePaise < 100) errors.price = 'The lowest price is ₹1.'
    if (!Number.isInteger(quantity) || quantity < 1)
      errors.quantity ??= 'Enter how many tickets this tier has.'
    if (
      values.sale_starts_at_local &&
      values.sale_ends_at_local &&
      values.sale_ends_at_local <= values.sale_starts_at_local
    )
      errors.sale_ends_at_local = 'The sale must end after it starts.'
  }
  const server = fieldErrors(save.error) as Errors
  const err = (key: keyof Errors) => errors[key] ?? server[key]
  const set = (key: keyof FormValues) => (e: { target: { value: string } }) =>
    setValues((v) => ({ ...v, [key]: e.target.value }))

  function submit(e: FormEvent) {
    e.preventDefault()
    setSubmitted(true)
    if (pricePaise === null || pricePaise < 100 || !values.name.trim()) return
    if (!Number.isInteger(quantity) || quantity < 1 || capacity.error) return
    save.mutate(
      {
        name: values.name.trim(),
        description: values.description.trim(),
        price_paise: pricePaise,
        quantity,
        sale_starts_at_local: values.sale_starts_at_local || null,
        sale_ends_at_local: values.sale_ends_at_local || null,
      },
      { onSuccess: onDone },
    )
  }

  return (
    <form
      noValidate
      onSubmit={submit}
      aria-label={tier ? `Edit ${tier.name}` : 'New ticket tier'}
      className="bg-raised/40 grid grid-cols-1 gap-4 rounded-md border border-border p-4 md:grid-cols-4"
    >
      <FormAlert message={Object.keys(server).length ? null : errorMessage(save.error)} />
      <InputField
        className="md:col-span-2"
        label="Tier name"
        value={values.name}
        onChange={set('name')}
        error={err('name')}
        maxLength={60}
      />
      <InputField
        label="Price (₹)"
        inputMode="decimal"
        placeholder="499"
        value={values.price}
        onChange={set('price')}
        error={err('price') ?? server.price_paise}
        hint={
          pricePaise !== null && pricePaise >= 100
            ? formatRupees(pricePaise)
            : 'Includes all taxes and fees.'
        }
      />
      <InputField
        label="Quantity"
        type="number"
        inputMode="numeric"
        min={1}
        value={values.quantity}
        onChange={set('quantity')}
        error={err('quantity')}
        hint={`${num(capacity.remaining)} left within capacity`}
      />
      <InputField
        className="md:col-span-4"
        label="Description (optional)"
        value={values.description}
        onChange={set('description')}
        error={err('description')}
        maxLength={300}
      />
      <InputField
        className="md:col-span-2"
        label="Sale starts (optional)"
        type="datetime-local"
        value={values.sale_starts_at_local}
        onChange={set('sale_starts_at_local')}
        error={err('sale_starts_at_local')}
      />
      <InputField
        className="md:col-span-2"
        label="Sale ends (optional)"
        type="datetime-local"
        value={values.sale_ends_at_local}
        onChange={set('sale_ends_at_local')}
        error={err('sale_ends_at_local')}
        hint="No later than the event's start."
      />
      <div className="flex gap-2 md:col-span-4">
        <Button
          type="submit"
          variant="outline"
          disabled={save.isPending || Boolean(capacity.error)}
        >
          {save.isPending ? 'Saving…' : tier ? 'Save tier' : 'Add tier'}
        </Button>
        <Button type="button" variant="ghost" onClick={onDone}>
          Cancel
        </Button>
      </div>
    </form>
  )
}

function saleWindow(tier: Tier, timeZone: string): string {
  if (!tier.sale_starts_at && !tier.sale_ends_at) return 'Until the event starts'
  const from = tier.sale_starts_at ? formatEventDateTime(tier.sale_starts_at, timeZone) : 'Now'
  const to = tier.sale_ends_at ? formatEventDateTime(tier.sale_ends_at, timeZone) : 'event start'
  return `${from} → ${to}`
}

export function TiersSection({ event, disabled }: { event: EventDetail; disabled?: boolean }) {
  const wide = useWideLayout()
  const [editing, setEditing] = useState<string | 'new' | null>(null)
  const reorder = useEventMutation(event.id, (ids: string[]) => reorderTiers(event.id, ids))
  const remove = useEventMutation(event.id, (tierId: string) => deleteTier(event.id, tierId))
  const allocated = event.tiers.reduce((sum, t) => sum + t.quantity, 0)

  function move(index: number, by: -1 | 1) {
    const ids = event.tiers.map((t) => t.id)
    ;[ids[index], ids[index + by]] = [ids[index + by], ids[index]]
    reorder.mutate(ids)
  }

  /** The row's actions, the same in the table and on a phone card (44px icon buttons). */
  const actions = (tier: Tier, index: number) => (
    <>
      <Button
        variant="ghost"
        size="icon"
        aria-label={`Move ${tier.name} up`}
        disabled={disabled || index === 0 || reorder.isPending}
        onClick={() => move(index, -1)}
      >
        <ArrowUp />
      </Button>
      <Button
        variant="ghost"
        size="icon"
        aria-label={`Move ${tier.name} down`}
        disabled={disabled || index === event.tiers.length - 1 || reorder.isPending}
        onClick={() => move(index, 1)}
      >
        <ArrowDown />
      </Button>
      <Button
        variant="ghost"
        size="icon"
        aria-label={`Edit ${tier.name}`}
        disabled={disabled}
        onClick={() => setEditing(tier.id)}
      >
        <Pencil />
      </Button>
      <ConfirmButton
        variant="ghost"
        size="icon"
        aria-label={`Delete ${tier.name}`}
        disabled={disabled || remove.isPending}
        title={`Delete “${tier.name}”?`}
        description="This tier and its settings will be removed."
        confirmLabel="Delete tier"
        destructive
        onConfirm={() => remove.mutate(tier.id)}
      >
        <Trash2 />
      </ConfirmButton>
    </>
  )

  return (
    <section className="rounded-lg border border-border bg-card p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-[17px] font-semibold">Ticket tiers</h2>
        <p className="text-[13px] text-muted-foreground tabular-nums">
          {num(allocated)} of {num(event.capacity)} places allocated
        </p>
      </div>
      <div className="mt-3">
        <FormAlert message={errorMessage(reorder.error ?? remove.error)} />
      </div>

      {event.tiers.length > 0 && !wide && (
        <RowCards label="Ticket tiers" className="mt-3 border-t border-border">
          {event.tiers.map((tier, index) =>
            editing === tier.id ? (
              <li key={tier.id} className="py-3">
                <TierForm event={event} tier={tier} onDone={() => setEditing(null)} />
              </li>
            ) : (
              <RowCard
                key={tier.id}
                title={tier.name}
                subtitle={tier.description || undefined}
                fields={[
                  { label: 'Price', value: formatRupees(tier.price_paise) },
                  { label: 'Quantity', value: num(tier.quantity) },
                  { label: 'On sale', value: saleWindow(tier, event.timezone), wide: true },
                ]}
                actions={<div className="-ml-3 flex flex-wrap">{actions(tier, index)}</div>}
              />
            ),
          )}
        </RowCards>
      )}
      {event.tiers.length > 0 && wide && (
        // Scrolls sideways on a phone instead of pushing the page wider.
        <div className="relative mt-3 overflow-x-auto">
          <table className="w-full text-[13px]">
            <thead>
              <tr className="border-b border-border text-left text-muted-foreground">
                <th scope="col" className="h-9 pr-3 font-medium">
                  Tier
                </th>
                <th scope="col" className="pr-3 text-right font-medium">
                  Price
                </th>
                <th scope="col" className="pr-3 text-right font-medium">
                  Quantity
                </th>
                <th scope="col" className="pr-3 font-medium">
                  On sale
                </th>
                <th scope="col">
                  <span className="sr-only">Actions</span>
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {event.tiers.map((tier, index) =>
                editing === tier.id ? (
                  <tr key={tier.id}>
                    <td colSpan={5} className="py-3">
                      <TierForm event={event} tier={tier} onDone={() => setEditing(null)} />
                    </td>
                  </tr>
                ) : (
                  <tr key={tier.id}>
                    <td className="py-1.5 pr-3">
                      <div className="font-medium">{tier.name}</div>
                      {tier.description && (
                        <div className="text-muted-foreground">{tier.description}</div>
                      )}
                    </td>
                    <td className="pr-3 text-right tabular-nums">
                      {formatRupees(tier.price_paise)}
                    </td>
                    <td className="pr-3 text-right tabular-nums">{num(tier.quantity)}</td>
                    <td className="pr-3 text-text-secondary">{saleWindow(tier, event.timezone)}</td>
                    <td className="text-right whitespace-nowrap">{actions(tier, index)} </td>
                  </tr>
                ),
              )}
            </tbody>
          </table>
        </div>
      )}

      <div className="mt-4">
        {editing === 'new' ? (
          <TierForm event={event} onDone={() => setEditing(null)} />
        ) : (
          <Button variant="outline" disabled={disabled} onClick={() => setEditing('new')}>
            Add a tier
          </Button>
        )}
      </div>
    </section>
  )
}
