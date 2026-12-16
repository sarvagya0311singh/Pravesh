import { dateRange, parseWhen } from './dateRanges'

// Months are 0-based in the Date constructor: 2027-01-13 is a Wednesday.
const wednesday = new Date(2027, 0, 13, 15, 0)

test('date presets become from/to calendar dates', () => {
  expect(dateRange('any', wednesday)).toEqual({})
  expect(dateRange('today', wednesday)).toEqual({ from: '2027-01-13', to: '2027-01-13' })
  expect(dateRange('weekend', wednesday)).toEqual({ from: '2027-01-16', to: '2027-01-17' })
  expect(dateRange('weekend', new Date(2027, 0, 16))).toEqual({
    from: '2027-01-16',
    to: '2027-01-17',
  })
  expect(dateRange('weekend', new Date(2027, 0, 17))).toEqual({
    from: '2027-01-17',
    to: '2027-01-17',
  })
  expect(dateRange('week', wednesday)).toEqual({ from: '2027-01-13', to: '2027-01-19' })
  expect(dateRange('month', wednesday)).toEqual({ from: '2027-01-13', to: '2027-01-31' })
})

test('unknown values fall back to any date', () => {
  expect(parseWhen('weekend')).toBe('weekend')
  expect(parseWhen('nonsense')).toBe('any')
  expect(parseWhen(null)).toBe('any')
})
