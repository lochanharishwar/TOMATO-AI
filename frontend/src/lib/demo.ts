import type { Trace } from './types'

const now = Date.now()
const timestamp = (minutes: number) =>
  new Date(now - minutes * 60000).toISOString()

const models = [
  'gemini-2.5-flash',
  'qwen/qwen3.8-27b',
]

const teams = [
  ['support', 'Customer Support', 'fastest'],
  ['search', 'Search & Discovery', 'cheapest'],
  ['catalog', 'Product Catalogue', 'quality'],
  ['growth', 'Growth & Marketing', 'cheapest'],
].map(([id, name, routing_policy], i) => ({
  id: `demo-${id}`,
  name,
  routing_policy,
  status: 'active',
  budget_inr: 500 + i * 250,
  spent_inr: 0,
  token_budget: 500000,
  tokens_used: 0,
  rpm_limit: 60 + i * 30,
  blocked_topics: ['personal credentials'],
  pii_redaction: true,
  cache_enabled: true,
  cache_threshold: 0.95,
  cache_ttl: 3600,
}))

const traces: Trace[] = Array.from(
  { length: 1400 },
  (_, i) => {
    const team = teams[i % teams.length]
    const cached = i % 5 === 0
    const failed = !cached && i % 37 === 0
    const provider = cached
      ? 'cache'
      : i % 3 === 0 ? 'gemini' : 'groq'

    return {
      id: `demo-trace-${i}`,
      request_id: `demo_req_${String(i).padStart(8, '0')}`,
      team_id: team.id,
      team_name: team.name,
      provider,
      model: models[provider === 'gemini' ? 0 : 1],
      routing_policy: team.routing_policy,
      status: failed ? 'error' : 'success',
      status_code: failed ? 429 : 200,
      latency_ms: cached ? 22 + i % 20 : 180 + (i * 137) % 1800,
      ttft_ms: cached ? 12 : 100 + i % 180,
      gateway_overhead_ms: 14 + i % 27,
      input_tokens: cached || failed ? 0 : 100 + i % 350,
      output_tokens: cached || failed ? 0 : 60 + i % 220,
      cost_inr: cached || failed ? 0 : (15 + i % 75) / 1000,
      cache_hit: cached,
      cache_similarity: cached ? 0.97 : null,
      fallback_count: !cached && i % 13 === 0 ? 1 : 0,
      pii_redactions: i % 17 === 0 ? 1 : 0,
      created_at: timestamp(2 + i * 12),
      error_message: failed ? 'Example rate-limit response' : null,
      metadata: {
        cache_status: cached ? 'hit' : 'miss',
        events: [{
          event: cached ? 'cache_hit' : 'provider_selected',
          provider,
          demo: true,
        }],
      },
    }
  },
)

const sum = (
  rows: Trace[],
  value: (row: Trace) => number,
) => rows.reduce((total, row) => total + value(row), 0)

const tokens = (row: Trace) =>
  row.input_tokens + row.output_tokens

for (const team of teams) {
  const rows = traces.filter(t => t.team_id === team.id)
  team.spent_inr = sum(rows, t => Number(t.cost_inr))
  team.tokens_used = sum(rows, tokens)
}

const providers = ['gemini', 'groq'].map((name, i) => ({
  name,
  display_name: i === 0 ? 'Google Gemini' : 'Groq',
  model: models[i],
  enabled: true,
  average_latency_ms: i === 0 ? 1220 : 315,
  input_cost_per_million_inr: i === 0 ? 26 : 15,
  output_cost_per_million_inr: i === 0 ? 210 : 42,
  timeout_seconds: 30,
  max_retries: 2,
  circuit_threshold: 3,
  cooldown_seconds: 30,
}))

const keys = teams.map(team => ({
  id: `${team.id}-key`,
  team_id: team.id,
  name: 'Example application key',
  key_prefix: 'DEMO-ONLY',
  active: true,
  last_used_at: timestamp(32),
  created_at: timestamp(5000),
}))

const cacheMetrics = teams.map(team => {
  const rows = traces.filter(t => t.team_id === team.id)
  return {
    team_id: team.id,
    hits: rows.filter(t => t.cache_hit).length,
    misses: rows.filter(t => !t.cache_hit).length,
    errors: 0,
    bypasses: 0,
  }
})

function filtered(params: URLSearchParams) {
  const hours = Number(params.get('hours') || 720)
  const offset = Number(params.get('offset_hours') || 0)
  const end = now - offset * 3600000
  const start = end - hours * 3600000
  const search = (params.get('search') || '').toLowerCase()

  return traces.filter(t => {
    const time = Date.parse(t.created_at)
    return (
      time >= start && time <= end
      && (!params.get('team_id') || t.team_id === params.get('team_id'))
      && (!params.get('provider') || t.provider === params.get('provider'))
      && (!params.get('status') || t.status === params.get('status'))
      && (!search || JSON.stringify(t).toLowerCase().includes(search))
    )
  })
}

function overview(params: URLSearchParams) {
  const rows = filtered(params)
  const n = rows.length
  const errors = rows.filter(t => t.status === 'error').length
  const hits = rows.filter(t => t.cache_hit).length

  const percentile = (values: number[], p: number) => {
    const ordered = [...values].sort((a, b) => a - b)
    return ordered[Math.max(0, Math.ceil(ordered.length * p) - 1)] || 0
  }

  const grouped = new Map<string, Trace[]>()
  const hours = Number(params.get('hours') || 168)
  const bucket = hours <= 48 ? 4 * 3600000 : 86400000

  for (const row of rows) {
    const date = new Date(
      Math.floor(Date.parse(row.created_at) / bucket) * bucket
    ).toISOString()

    grouped.set(date, [...(grouped.get(date) || []), row])
  }

  return {
    demo: true,
    total_requests: n,
    successful_requests: n - errors,
    errors,
    error_rate: n ? errors / n * 100 : 0,
    p50_latency_ms: percentile(rows.map(t => Number(t.latency_ms)), 0.5),
    p95_latency_ms: percentile(rows.map(t => Number(t.latency_ms)), 0.95),
    p95_gateway_overhead_ms: percentile(
      rows.map(t => Number(t.gateway_overhead_ms)), 0.95
    ),
    average_latency_ms: n ? sum(rows, t => Number(t.latency_ms)) / n : 0,
    total_tokens: sum(rows, tokens),
    input_tokens: sum(rows, t => t.input_tokens),
    output_tokens: sum(rows, t => t.output_tokens),
    spend_inr: sum(rows, t => Number(t.cost_inr)),
    fallback_requests: rows.filter(t => t.fallback_count > 0).length,
    cache_hits: hits,
    cache_eligible_requests: n,
    cache_hit_rate: n ? hits / n * 100 : 0,
    pii_redactions: sum(rows, t => t.pii_redactions),

    teams: teams.map(team => {
      const r = rows.filter(t => t.team_id === team.id)
      return {
        team_id: team.id,
        name: team.name,
        spend_inr: sum(r, t => Number(t.cost_inr)),
        total_tokens: sum(r, tokens),
      }
    }),

    providers: ['gemini', 'groq', 'cache'].map(provider => {
      const r = rows.filter(t => t.provider === provider)
      return {
        provider,
        requests: r.length,
        average_latency_ms: r.length
          ? sum(r, t => Number(t.latency_ms)) / r.length : 0,
        errors: r.filter(t => t.status === 'error').length,
        cost_inr: sum(r, t => Number(t.cost_inr)),
      }
    }),

    timeline: [...grouped.entries()]
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([timestamp, r]) => ({
        timestamp,
        requests: r.length,
        average_latency_ms: sum(r, t => Number(t.latency_ms)) / r.length,
        spend_inr: sum(r, t => Number(t.cost_inr)),
        total_tokens: sum(r, tokens),
      })),
  }
}

const prompts = [{
  id: 'demo-prompt',
  team_id: teams[0].id,
  name: 'Refund Resolution',
  description: 'Example customer support prompt',
}]

const versions = [1, 2].map(version => ({
  id: `demo-version-${version}`,
  version,
  system_prompt: version === 1
    ? 'Help customers with refund requests.'
    : 'Check order eligibility before requesting explicit refund confirmation.',
  user_prompt: 'Review order {{order_id}}.',
  configuration: { temperature: 0.2, max_tokens: 512 },
  status: version === 2 ? 'production' : 'draft',
  created_at: timestamp(version === 1 ? 5000 : 2000),
}))

const datasets = [{
  id: 'demo-dataset',
  team_id: teams[0].id,
  name: 'Refund eligibility examples',
  description: 'Illustrative evaluation dataset',
  item_count: 3,
}]

const items = [
  { id: 'demo-case-1', input: { order_id: 'DEMO-1001' }, expected_output: 'eligible' },
  { id: 'demo-case-2', input: { order_id: 'DEMO-1002' }, expected_output: 'ineligible' },
  { id: 'demo-case-3', input: { order_id: 'DEMO-1003' }, expected_output: 'ineligible' },
]

const comparisons = versions.flatMap(v =>
  models.map((model, i) => ({
    version: v.version,
    model,
    cases: items.length,
    accuracy: v.version === 2 ? 1 : 2 / 3,
    average_latency_ms: i === 0 ? 1040 : 310,
    cost_inr: i === 0 ? 0.042 : 0.027,
    errors: 0,
  })),
)

const runs = [{
  id: 'demo-evaluation',
  team_id: teams[0].id,
  dataset_id: datasets[0].id,
  created_at: timestamp(120),
  status: 'completed',
  completed_cases: 12,
  total_cases: 12,
  summary: { comparisons, total_cases: 12 },
  results: comparisons.flatMap((c, index) =>
    items.map((item, i) => ({
      id: `demo-result-${index}-${i}`,
      version: c.version,
      model: c.model,
      requested_model: c.model,
      provider: c.model === models[0] ? 'gemini' : 'groq',
      passed: c.version === 2 || i !== 0,
      score: c.version === 2 || i !== 0 ? 1 : 0,
      actual_output: c.version === 1 && i === 0
        ? 'ineligible' : item.expected_output,
      latency_ms: c.average_latency_ms,
      cost_inr: c.cost_inr / 3,
      accounting_known: true,
    })),
  ),
}]

const orders = [
  {
    id: 'DEMO-1001', product_name: 'Wireless Headphones',
    amount_inr: 2499, status: 'refunded',
    payment_status: 'paid', refundable: false,
    delivered_at: timestamp(2880),
  },
  {
    id: 'DEMO-1002', product_name: 'USB-C Hub',
    amount_inr: 1299, status: 'shipped',
    payment_status: 'paid', refundable: false,
    delivered_at: null,
  },
  {
    id: 'DEMO-1003', product_name: 'Mechanical Keyboard',
    amount_inr: 3499, status: 'delivered',
    payment_status: 'paid', refundable: false,
    delivered_at: timestamp(60000),
  },
]

const agentTraces = traces.filter(
  t => t.team_id === teams[0].id && t.status === 'success'
).slice(0, 3)

const refunds = [{
  id: 'demo-refund',
  order_id: 'DEMO-1001',
  amount_inr: 2499,
  reason: 'Sample confirmed refund',
  status: 'completed',
  created_at: timestamp(35),
  request_id: agentTraces[2].request_id,
}]

const sessions = [{
  id: 'demo-session',
  team_id: teams[0].id,
  order_id: 'DEMO-1001',
  updated_at: timestamp(35),
  messages: [
    { role: 'user', content: 'Can I get a refund for my headphones?' },
    { role: 'assistant', content: 'Example: Your order qualifies for a mock refund of INR 2499. Please confirm.' },
    { role: 'user', content: 'I confirm the mock refund.' },
    { role: 'assistant', content: 'Example: Your mock refund of INR 2499 has been recorded. No money was transferred.' },
  ],
  trace_ids: agentTraces.map(t => t.request_id),
  tool_events: [
    { name: 'get_order', result: { success: true, order: orders[0] } },
    { name: 'check_refund_eligibility', result: { eligible: true, amount_inr: 2499 } },
    { name: 'issue_refund', result: { success: true, refund: refunds[0] } },
  ].map((event, i) => ({
    ...event,
    arguments: { order_id: 'DEMO-1001' },
    trace_id: agentTraces[i].request_id,
    timestamp: timestamp(38 - i),
  })),
}]

export function demoApi(path: string, options: RequestInit): unknown {
  const method = (options.method || 'GET').toUpperCase()

  if (method !== 'GET') {
    window.dispatchEvent(new Event('tomato-live-request'))
    throw new Error(
      'Demo data is read-only. Sign in to use the live workspace.'
    )
  }

  const url = new URL(path, window.location.origin)
  const route = url.pathname
  const params = url.searchParams
  const byTeam = <T extends { team_id: string }>(rows: T[]) =>
    rows.filter(r => !params.get('team_id') || r.team_id === params.get('team_id'))

  if (route === '/api/teams') return teams
  if (route === '/api/analytics/overview') return overview(params)

  if (route === '/api/admin/gateway') {
    return { teams, providers, keys, cache_metrics: cacheMetrics }
  }

  if (route === '/api/observability/health') {
    return {
      local_queue_size: 0, local_queue_capacity: 1000,
      enqueued: traces.length, published: traces.length,
      persisted: traces.length, dropped: 0, errors: 0,
    }
  }

  if (route === '/api/traces') {
    return filtered(params).slice(0, Number(params.get('limit') || 100))
  }

  if (route.startsWith('/api/traces/')) {
    const id = decodeURIComponent(route.split('/').pop() || '')
    const row = traces.find(t => t.request_id === id)
    if (row) return row
  }

  if (route === '/api/prompts') return byTeam(prompts)
  if (route === '/api/prompts/demo-prompt/versions') return versions
  if (route === '/api/datasets') return byTeam(datasets)
  if (route === '/api/datasets/demo-dataset/items') return items
  if (route === '/api/evals/runs') return byTeam(runs)
  if (route === '/api/evals/runs/demo-evaluation') return runs[0]

  if (route === '/api/agent/orders') return orders
  if (route === '/api/agent/refunds') return refunds
  if (route === '/api/agent/sessions') return byTeam(sessions)
  if (route === '/api/agent/sessions/demo-session') return sessions[0]

  throw new Error('This record is available in the live workspace.')
}