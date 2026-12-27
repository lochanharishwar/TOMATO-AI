export type Numeric = number | string

export interface Team {
  id: string
  name: string
  routing_policy: string
  status: string
  budget_inr: Numeric
  spent_inr: Numeric
  rpm_limit: number
  token_budget: number
  tokens_used: number
}

export interface Trace {
  id: string
  request_id: string
  team_id: string | null
  team_name: string | null
  provider: string
  model: string
  routing_policy: string
  status: string
  status_code: number
  latency_ms: Numeric
  ttft_ms: Numeric | null
  gateway_overhead_ms: Numeric
  input_tokens: number
  output_tokens: number
  cost_inr: Numeric
  cache_hit: boolean
  cache_similarity: number | null
  fallback_count: number
  pii_redactions: number
  created_at: string
  error_message: string | null
  metadata: {
    provider_ms?: number
    cache_status?: string
    cache_match?: string
    events?: Array<Record<string, unknown>>
    schema_repaired?: boolean
    uncertain_attempts?: number
  }
}

export interface Overview {
  total_requests: number
  successful_requests: number
  errors: number
  error_rate: Numeric
  p50_latency_ms: Numeric
  p95_latency_ms: Numeric
  p95_gateway_overhead_ms: Numeric
  average_latency_ms: Numeric
  total_tokens: Numeric
  input_tokens: Numeric
  output_tokens: Numeric
  spend_inr: Numeric
  fallback_requests: number
  cache_hits: number
  cache_eligible_requests: number
  cache_hit_rate: Numeric
  pii_redactions: number
  teams: Array<{
    team_id: string
    name: string
    spend_inr: Numeric
    total_tokens: Numeric
  }>
  providers: Array<{
    provider: string
    requests: number
    average_latency_ms: Numeric
    errors: number
    cost_inr: Numeric
  }>
  timeline: Array<{
    timestamp: string
    requests: number
    average_latency_ms: Numeric
    spend_inr: Numeric
    total_tokens: Numeric
  }>
}

export interface PipelineHealth {
  local_queue_size: number
  local_queue_capacity: number
  enqueued: number
  published: number
  persisted: number
  dropped: number
  errors: number
}