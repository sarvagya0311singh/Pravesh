import { checkTierCapacity } from './events'

const tiers = [
  { id: 'a', quantity: 70 },
  { id: 'b', quantity: 20 },
]

test('a new tier may use what is left of the capacity', () => {
  expect(checkTierCapacity(100, tiers, 10)).toEqual({ remaining: 10 })
  const over = checkTierCapacity(100, tiers, 11)
  expect(over.remaining).toBe(10)
  expect(over.error).toBe('Only 10 tickets left within the capacity of 100.')
})

test('editing a tier does not count its own current quantity', () => {
  expect(checkTierCapacity(100, tiers, 80, 'a')).toEqual({ remaining: 80 })
  expect(checkTierCapacity(100, tiers, 81, 'a').error).toBeDefined()
})

test('explains when there is nothing left at all', () => {
  const full = checkTierCapacity(90, tiers, 1)
  expect(full.remaining).toBe(0)
  expect(full.error).toMatch(/already given to other tiers/)
})

test('uses Indian digit grouping in messages', () => {
  expect(checkTierCapacity(100000, [{ id: 'a', quantity: 50000 }], 60000).error).toBe(
    'Only 50,000 tickets left within the capacity of 1,00,000.',
  )
})
