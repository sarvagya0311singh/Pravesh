// Pravesh load test (D-068): 500 buyers ask for a seat at the same moment; there are 100.
// Each virtual user is one buyer with their own session cookie, Origin header and
// Idempotency-Key, and sends exactly one hold request. Run by loadtest/run.sh (make loadtest).
import http from 'k6/http'
import { SharedArray } from 'k6/data'
import { Counter } from 'k6/metrics'

const tokens = new SharedArray('tokens', () => JSON.parse(open('/out/users.json')))
const scenario = JSON.parse(open('/out/scenario.json'))
const BASE_URL = __ENV.BASE_URL
const GATE = __ENV.GATE

const created = new Counter('holds_created')
const soldOut = new Counter('holds_sold_out')
const other4xx = new Counter('holds_other_4xx')
const errors5xx = new Counter('holds_5xx')
const noResponse = new Counter('holds_no_response')

export const options = {
  scenarios: {
    burst: {
      // Every buyer is a VU with one iteration: k6 starts them all together.
      executor: 'per-vu-iterations',
      vus: tokens.length,
      iterations: 1,
      maxDuration: '2m',
    },
  },
  summaryTrendStats: ['min', 'med', 'avg', 'p(90)', 'p(95)', 'p(99)', 'max'],
}

export default function () {
  const token = tokens[__VU - 1]
  const res = http.post(
    `${BASE_URL}/api/checkout/holds`,
    JSON.stringify({
      event_slug: scenario.event_slug,
      items: [{ tier_id: scenario.tier_id, quantity: 1 }],
    }),
    {
      headers: {
        'Content-Type': 'application/json',
        Cookie: `pravesh_session=${token}`,
        Origin: scenario.origin,
        'Idempotency-Key': `lt-${__VU}-${GATE}`,
      },
      timeout: '60s',
      // 201 = held, 409 = sold out: both are correct answers.
      responseCallback: http.expectedStatuses(201, 409),
      tags: { name: 'hold' },
    },
  )
  if (res.status === 201) created.add(1)
  else if (res.status === 409 && res.body && res.body.includes('sold out')) soldOut.add(1)
  else if (res.status >= 500) errors5xx.add(1)
  else if (res.status === 0) noResponse.add(1)
  else other4xx.add(1)
}

export function handleSummary(data) {
  const m = data.metrics
  const d = m.http_req_duration.values
  const line =
    `gate ${GATE}: ${m.http_reqs.values.count} requests, ` +
    `p50 ${d.med.toFixed(0)} ms, p95 ${d['p(95)'].toFixed(0)} ms, p99 ${d['p(99)'].toFixed(0)} ms, ` +
    `${m.http_reqs.values.rate.toFixed(0)} req/s\n`
  return { [`/out/k6-gate-${GATE}.json`]: JSON.stringify(data, null, 2), stdout: line }
}
