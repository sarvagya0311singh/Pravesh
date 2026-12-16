import { formatEventDateTime, toInputValue } from './datetime'

test('shows the event in its own time zone, naming the zone', () => {
  expect(formatEventDateTime('2027-12-20T14:30:00Z', 'Asia/Kolkata')).toBe(
    'Mon, 20 Dec 2027 · 8:00 PM IST',
  )
  expect(formatEventDateTime('2027-12-20T04:05:00Z', 'Asia/Kolkata')).toBe(
    'Mon, 20 Dec 2027 · 9:35 AM IST',
  )
  expect(formatEventDateTime('2027-12-20T14:30:00Z', 'Europe/London')).toBe(
    'Mon, 20 Dec 2027 · 2:30 PM GMT',
  )
})

test('API local time to a datetime-local input value', () => {
  expect(toInputValue('2027-12-20T20:00:00')).toBe('2027-12-20T20:00')
  expect(toInputValue(null)).toBe('')
})
