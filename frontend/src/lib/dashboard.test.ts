import { attendeesPath, exportUrl, refundConsequences } from '@/lib/dashboard'

test('refund consequences say tickets are voided and whether seats go back', () => {
  const upcoming = refundConsequences(2, true)
  expect(upcoming[0]).toBe("Its 2 tickets are voided now, so they can't be used at the door.")
  expect(upcoming[1]).toBe('The seats go back on sale.')
  expect(upcoming[2]).toMatch(/emailed .* with your reason/)

  const started = refundConsequences(1, false)
  expect(started[0]).toBe("Its ticket is voided now, so it can't be used at the door.")
  expect(started[1]).toBe("The event has started, so the seats don't go back on sale.")
})

test('attendee queries only send the filters that are set', () => {
  expect(attendeesPath('ev1', {})).toBe('/api/organiser/events/ev1/attendees?page=1&per_page=50')
  expect(attendeesPath('ev1', { q: '  asha ', tier: 't1', status: 'void', page: 3 })).toBe(
    '/api/organiser/events/ev1/attendees?q=asha&tier=t1&status=void&page=3&per_page=50',
  )
  expect(exportUrl('ev1', 'orders')).toBe('/api/organiser/events/ev1/exports/orders.csv')
})
