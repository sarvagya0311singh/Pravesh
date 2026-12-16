/**
 * Money helpers. The API speaks integer paise (D-019); people type and read rupees.
 * Display uses Indian digit grouping: ₹1,999 · ₹1,00,000 (DESIGN.md content rules).
 */

const whole = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  maximumFractionDigits: 0,
})
const withPaise = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
})

/** 199900 -> "₹1,999"; 199950 -> "₹1,999.50". Paise are shown only when non-zero. */
export function formatRupees(paise: number): string {
  return paise % 100 === 0 ? whole.format(paise / 100) : withPaise.format(paise / 100)
}

/**
 * What someone typed in rupees -> paise, or null if it isn't a valid amount.
 * Accepts "1999", "1,999", "₹1,999", "1999.5", "1999.50". Uses integer maths only, so
 * "19.99" is exactly 1999 paise (no floating-point surprises).
 */
export function rupeesToPaise(input: string): number | null {
  const cleaned = input.replace(/[₹,\s]/g, '')
  const match = /^(\d{1,9})(?:\.(\d{1,2}))?$/.exec(cleaned)
  if (!match) return null
  const rupees = Number(match[1])
  const paise = Number((match[2] ?? '').padEnd(2, '0'))
  return rupees * 100 + paise
}

/** 199900 -> "1999"; 199950 -> "1999.50" (for filling an input). */
export function paiseToRupeesInput(paise: number): string {
  const rupees = Math.floor(paise / 100)
  const rest = paise % 100
  return rest === 0 ? String(rupees) : `${rupees}.${String(rest).padStart(2, '0')}`
}
