import { dateStubParts, formatEventDateTime, formatWhen, toInputValue } from './datetime'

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

test('buyer-facing date and time in the event zone, year only when needed', () => {
  const now = new Date('2027-01-01T00:00:00Z')
  expect(formatWhen('2027-01-24T14:30:00Z', 'Asia/Kolkata', now)).toBe('Sun, 24 Jan · 8:00 PM IST')
  expect(formatWhen('2028-01-24T14:30:00Z', 'Asia/Kolkata', now)).toBe(
    'Mon, 24 Jan 2028 · 8:00 PM IST',
  )
  expect(dateStubParts('2027-01-24T19:00:00Z', 'Asia/Kolkata')).toEqual({
    month: 'Jan',
    day: '25', // 00:30 IST the next day
    weekday: 'Mon',
  })
})
