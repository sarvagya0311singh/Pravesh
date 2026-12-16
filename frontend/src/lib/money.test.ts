import { formatRupees, paiseToRupeesInput, rupeesToPaise } from './money'

test.each([
  ['499', 49900],
  ['1999', 199900],
  ['1,999', 199900],
  ['₹1,999', 199900],
  [' 1999.5 ', 199950],
  ['1999.50', 199950],
  ['19.99', 1999], // integer maths: no 1998.9999 rounding bug
  ['0.07', 7],
  ['1', 100],
])('rupeesToPaise(%j) is %d paise', (input, paise) => {
  expect(rupeesToPaise(input)).toBe(paise)
})

test.each(['', 'abc', '12.345', '-5', '1.2.3', '1e3'])('rupeesToPaise(%j) is invalid', (input) => {
  expect(rupeesToPaise(input)).toBeNull()
})

test('formats with Indian digit grouping and hides zero paise', () => {
  expect(formatRupees(199900)).toBe('₹1,999')
  expect(formatRupees(10000000)).toBe('₹1,00,000')
  expect(formatRupees(199950)).toBe('₹1,999.50')
  expect(formatRupees(100)).toBe('₹1')
})

test('paise back to an input value', () => {
  expect(paiseToRupeesInput(199900)).toBe('1999')
  expect(paiseToRupeesInput(199905)).toBe('1999.05')
})
