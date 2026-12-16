import { formatTicketCode, isCompleteCode, ScanGate } from '@/lib/checkin'

test.each([
  ['7k3m', '7K3M'],
  ['7k3mq', '7K3M-Q'],
  ['7K3MQX9P', '7K3M-QX9P'],
  ['7k3m-qx9p', '7K3M-QX9P'],
  [' 7k 3m qx 9p ', '7K3M-QX9P'],
  ['7K3M-QX9P-EXTRA', '7K3M-QX9P'],
  ['oil0', '0110'], // Crockford look-alikes
  ['ab!u@cd', 'ABCD'], // U isn't in the alphabet
  ['', ''],
])('formats %j as %j', (typed, shown) => {
  expect(formatTicketCode(typed)).toBe(shown)
})

test('a code is complete at eight characters', () => {
  expect(isCompleteCode('7K3M-QX9P')).toBe(true)
  expect(isCompleteCode('7K3M-QX9')).toBe(false)
})

test('the same QR is ignored for 3 seconds after its result, other tickets are not', () => {
  const gate = new ScanGate()
  expect(gate.accepts('PV1.a', 0)).toBe(true)
  gate.mark('PV1.a', 1000)
  expect(gate.accepts('PV1.a', 1500)).toBe(false)
  expect(gate.accepts('PV1.a', 3999)).toBe(false)
  expect(gate.accepts('PV1.b', 1500)).toBe(true)
  expect(gate.accepts('PV1.a', 4000)).toBe(true)
  gate.mark('PV1.a', 9000) // dismissed: the cooldown starts again
  expect(gate.accepts('PV1.a', 10000)).toBe(false)
})
