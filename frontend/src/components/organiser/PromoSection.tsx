import { useState, type FormEvent } from 'react'

import { FormAlert } from '@/components/auth/FormAlert'
import { InputField, SelectField } from '@/components/form/Field'
import { RowCard, RowCards } from '@/components/organiser/RowCards'
import { Button } from '@/components/ui/button'
import { useEventMutation } from '@/hooks/useEvents'
import { useWideLayout } from '@/hooks/useMediaQuery'
import { errorMessage, fieldErrors } from '@/lib/errors'
import {
  createPromo,
  describePromo,
  setPromoActive,
  type EventDetail,
  type PromoInput,
  type PromoKind,
} from '@/lib/events'
import { formatRupees, rupeesToPaise } from '@/lib/money'

function PromoForm({ event, onDone }: { event: EventDetail; onDone: () => void }) {
  const [code, setCode] = useState('')
  const [kind, setKind] = useState<PromoKind>('percent')
  const [value, setValue] = useState('')
  const [maxUses, setMaxUses] = useState('')
  const [submitted, setSubmitted] = useState(false)
  const save = useEventMutation(event.id, (input: PromoInput) => createPromo(event.id, input))

  const normalised = code.trim().toUpperCase()
  const amount = kind === 'percent' ? Number(value) : rupeesToPaise(value)
  const errors: Record<string, string> = {}
  if (submitted) {
    if (!/^[A-Z0-9-]{3,20}$/.test(normalised))
      errors.code = 'Use 3 to 20 letters, digits or hyphens.'
    if (kind === 'percent' && !(Number.isInteger(amount) && amount! >= 1 && amount! <= 100))
      errors.value = 'Enter a percentage from 1 to 100.'
    if (kind === 'flat' && (amount === null || amount < 100))
      errors.value = 'Enter an amount of at least ₹1.'
    if (maxUses && !(Number.isInteger(Number(maxUses)) && Number(maxUses) >= 1))
      errors.max_uses = 'Enter a whole number, or leave it empty for no limit.'
  }
  const server = fieldErrors(save.error)

  function submit(e: FormEvent) {
    e.preventDefault()
    setSubmitted(true)
    const valid =
      /^[A-Z0-9-]{3,20}$/.test(normalised) &&
      amount !== null &&
      (kind === 'percent'
        ? Number.isInteger(amount) && amount >= 1 && amount <= 100
        : amount >= 100) &&
      (!maxUses || (Number.isInteger(Number(maxUses)) && Number(maxUses) >= 1))
    if (!valid) return
    save.mutate(
      { code: normalised, kind, value: amount, max_uses: maxUses ? Number(maxUses) : null },
      { onSuccess: onDone },
    )
  }

  return (
    <form
      noValidate
      onSubmit={submit}
      aria-label="New promo code"
      className="bg-raised/40 grid grid-cols-1 gap-4 rounded-md border border-border p-4 md:grid-cols-4"
    >
      <FormAlert message={Object.keys(server).length ? null : errorMessage(save.error)} />
      <InputField
        label="Code"
        value={code}
        onChange={(e) => setCode(e.target.value)}
        error={errors.code ?? server.code}
        hint={normalised ? `Buyers type ${normalised}` : 'Letters, digits and hyphens.'}
        maxLength={20}
      />
      <SelectField
        label="Discount type"
        value={kind}
        onChange={(e) => setKind(e.target.value as PromoKind)}
      >
        <option value="percent">Percentage off</option>
        <option value="flat">Fixed amount off (₹)</option>
      </SelectField>
      <InputField
        label={kind === 'percent' ? 'Percentage' : 'Amount (₹)'}
        inputMode={kind === 'percent' ? 'numeric' : 'decimal'}
        value={value}
        onChange={(e) => setValue(e.target.value)}
        error={errors.value ?? server.value}
        hint="A ticket never costs less than ₹1."
      />
      <InputField
        label="Use limit (optional)"
        type="number"
        min={1}
        value={maxUses}
        onChange={(e) => setMaxUses(e.target.value)}
        error={errors.max_uses ?? server.max_uses}
      />
      <div className="flex gap-2 md:col-span-4">
        <Button type="submit" variant="outline" disabled={save.isPending}>
          {save.isPending ? 'Saving…' : 'Add code'}
        </Button>
        <Button type="button" variant="ghost" onClick={onDone}>
          Cancel
        </Button>
      </div>
    </form>
  )
}

export function PromoSection({ event, disabled }: { event: EventDetail; disabled?: boolean }) {
  const wide = useWideLayout()
  const [adding, setAdding] = useState(false)
  const toggle = useEventMutation(event.id, (vars: { id: string; active: boolean }) =>
    setPromoActive(event.id, vars.id, vars.active),
  )

  return (
    <section className="rounded-lg border border-border bg-card p-5">
      <h2 className="text-[17px] font-semibold">Promo codes</h2>
      <p className="mt-1 text-[13px] text-muted-foreground">
        Codes apply to every tier of this event. Discounts are applied at checkout.
      </p>
      <div className="mt-3">
        <FormAlert message={errorMessage(toggle.error)} />
      </div>
      {event.promo_codes.length > 0 && !wide && (
        <RowCards label="Promo codes" className="mt-3 border-t border-border">
          {event.promo_codes.map((promo) => (
            <RowCard
              key={promo.id}
              title={<span className="tracking-wide">{promo.code}</span>}
              status={
                <span className={promo.is_active ? 'text-success' : 'text-muted-foreground'}>
                  {promo.is_active ? 'Active' : 'Inactive'}
                </span>
              }
              fields={[
                { label: 'Discount', value: describePromo(promo, formatRupees) },
                {
                  label: 'Limit',
                  value: promo.max_uses
                    ? `${promo.max_uses.toLocaleString('en-IN')} uses`
                    : 'No limit',
                },
              ]}
              actions={
                <Button
                  variant="outline"
                  disabled={disabled || toggle.isPending}
                  onClick={() => toggle.mutate({ id: promo.id, active: !promo.is_active })}
                >
                  {promo.is_active ? 'Deactivate' : 'Activate'}{' '}
                  <span className="sr-only">{promo.code}</span>
                </Button>
              }
            />
          ))}
        </RowCards>
      )}
      {event.promo_codes.length > 0 && wide && (
        // Scrolls sideways on a phone instead of pushing the page wider.
        <div className="relative mt-3 overflow-x-auto">
          <table className="w-full text-[13px]">
            <thead>
              <tr className="border-b border-border text-left text-muted-foreground">
                <th scope="col" className="h-9 pr-3 font-medium">
                  Code
                </th>
                <th scope="col" className="pr-3 font-medium">
                  Discount
                </th>
                <th scope="col" className="pr-3 font-medium">
                  Limit
                </th>
                <th scope="col" className="pr-3 font-medium">
                  Status
                </th>
                <th scope="col">
                  <span className="sr-only">Actions</span>
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {event.promo_codes.map((promo) => (
                <tr key={promo.id}>
                  <td className="py-1.5 pr-3 font-medium tracking-wide">{promo.code}</td>
                  <td className="pr-3">{describePromo(promo, formatRupees)}</td>
                  <td className="pr-3 text-text-secondary">
                    {promo.max_uses ? `${promo.max_uses.toLocaleString('en-IN')} uses` : 'No limit'}
                  </td>
                  <td
                    className={promo.is_active ? 'pr-3 text-success' : 'pr-3 text-muted-foreground'}
                  >
                    {promo.is_active ? 'Active' : 'Inactive'}
                  </td>
                  <td className="text-right">
                    <Button
                      variant="ghost"
                      disabled={disabled || toggle.isPending}
                      onClick={() => toggle.mutate({ id: promo.id, active: !promo.is_active })}
                    >
                      {promo.is_active ? 'Deactivate' : 'Activate'}
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <div className="mt-4">
        {adding ? (
          <PromoForm event={event} onDone={() => setAdding(false)} />
        ) : (
          <Button variant="outline" disabled={disabled} onClick={() => setAdding(true)}>
            Add a promo code
          </Button>
        )}
      </div>
    </section>
  )
}
