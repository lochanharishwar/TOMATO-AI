BEGIN;

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS teams (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL,
    slug TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'suspended')),
    routing_policy TEXT NOT NULL DEFAULT 'cheapest'
        CHECK (routing_policy IN ('cheapest', 'fastest', 'quality')),
    rpm_limit INTEGER NOT NULL DEFAULT 60 CHECK (rpm_limit > 0),
    budget_inr NUMERIC(14,6) NOT NULL DEFAULT 100 CHECK (budget_inr >= 0),
    token_budget BIGINT NOT NULL DEFAULT 100000 CHECK (token_budget >= 0),
    spent_inr NUMERIC(14,6) NOT NULL DEFAULT 0,
    tokens_used BIGINT NOT NULL DEFAULT 0,
    blocked_topics JSONB NOT NULL DEFAULT '[]',
    pii_redaction BOOLEAN NOT NULL DEFAULT TRUE,
    cache_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    cache_threshold DOUBLE PRECISION NOT NULL DEFAULT 0.95
        CHECK (cache_threshold BETWEEN 0 AND 1),
    cache_ttl INTEGER NOT NULL DEFAULT 3600 CHECK (cache_ttl > 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS api_keys (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    team_id UUID NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    key_hash TEXT NOT NULL UNIQUE,
    key_prefix TEXT NOT NULL,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    expires_at TIMESTAMPTZ,
    last_used_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS providers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL,
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    model TEXT,
    priority INTEGER NOT NULL DEFAULT 1,
    input_cost_per_million_inr NUMERIC(14,6),
    output_cost_per_million_inr NUMERIC(14,6),
    quality_score DOUBLE PRECISION,
    average_latency_ms DOUBLE PRECISION,
    timeout_seconds INTEGER NOT NULL DEFAULT 30,
    max_retries INTEGER NOT NULL DEFAULT 2,
    circuit_threshold INTEGER NOT NULL DEFAULT 3,
    cooldown_seconds INTEGER NOT NULL DEFAULT 30,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS request_traces (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    request_id TEXT NOT NULL UNIQUE,
    team_id UUID REFERENCES teams(id) ON DELETE SET NULL,
    api_key_id UUID REFERENCES api_keys(id) ON DELETE SET NULL,
    provider TEXT,
    model TEXT,
    routing_policy TEXT,
    status TEXT NOT NULL,
    status_code INTEGER,
    input_tokens INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    cost_inr NUMERIC(14,8) NOT NULL DEFAULT 0,
    latency_ms DOUBLE PRECISION,
    ttft_ms DOUBLE PRECISION,
    gateway_overhead_ms DOUBLE PRECISION,
    cache_hit BOOLEAN NOT NULL DEFAULT FALSE,
    cache_similarity DOUBLE PRECISION,
    fallback_count INTEGER NOT NULL DEFAULT 0,
    pii_redactions INTEGER NOT NULL DEFAULT 0,
    request_body JSONB,
    response_body JSONB,
    error_message TEXT,
    metadata JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS trace_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    trace_id UUID NOT NULL REFERENCES request_traces(id) ON DELETE CASCADE,
    event_type TEXT NOT NULL,
    event_name TEXT NOT NULL,
    duration_ms DOUBLE PRECISION,
    metadata JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS semantic_cache (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    team_id UUID NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    request_hash TEXT NOT NULL,
    prompt_text TEXT NOT NULL,
    embedding VECTOR(768),
    response JSONB NOT NULL,
    model TEXT,
    hit_count INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL,
    UNIQUE(team_id, request_hash)
);

CREATE TABLE IF NOT EXISTS prompts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    team_id UUID NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    description TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(team_id, name)
);

CREATE TABLE IF NOT EXISTS prompt_versions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    prompt_id UUID NOT NULL REFERENCES prompts(id) ON DELETE CASCADE,
    version INTEGER NOT NULL,
    system_prompt TEXT NOT NULL DEFAULT '',
    user_prompt TEXT NOT NULL DEFAULT '',
    variables JSONB NOT NULL DEFAULT '{}',
    configuration JSONB NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'production', 'archived')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(prompt_id, version)
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_prompt_production
ON prompt_versions(prompt_id) WHERE status = 'production';

CREATE TABLE IF NOT EXISTS datasets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    team_id UUID NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    description TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS dataset_items (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    dataset_id UUID NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    input JSONB NOT NULL,
    expected_output JSONB,
    metadata JSONB NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS evaluation_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    team_id UUID NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    dataset_id UUID REFERENCES datasets(id),
    status TEXT NOT NULL DEFAULT 'queued',
    configuration JSONB NOT NULL DEFAULT '{}',
    summary JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS evaluation_results (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id UUID NOT NULL REFERENCES evaluation_runs(id) ON DELETE CASCADE,
    dataset_item_id UUID REFERENCES dataset_items(id),
    prompt_version_id UUID REFERENCES prompt_versions(id),
    provider TEXT,
    model TEXT,
    actual_output JSONB,
    score DOUBLE PRECISION,
    passed BOOLEAN,
    latency_ms DOUBLE PRECISION,
    cost_inr NUMERIC(14,8),
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS orders (
    id TEXT PRIMARY KEY,
    customer_name TEXT NOT NULL,
    product_name TEXT NOT NULL,
    amount_inr NUMERIC(12,2) NOT NULL CHECK (amount_inr >= 0),
    status TEXT NOT NULL,
    payment_status TEXT NOT NULL,
    delivered_at TIMESTAMPTZ,
    refundable BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS refunds (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    order_id TEXT NOT NULL UNIQUE REFERENCES orders(id),
    amount_inr NUMERIC(12,2) NOT NULL CHECK (amount_inr >= 0),
    reason TEXT,
    status TEXT NOT NULL,
    request_id TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS agent_sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    team_id UUID REFERENCES teams(id),
    order_id TEXT REFERENCES orders(id),
    messages JSONB NOT NULL DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'active',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    resource_type TEXT,
    resource_id TEXT,
    metadata JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_keys_team
    ON api_keys(team_id);

CREATE INDEX IF NOT EXISTS idx_traces_team_time
    ON request_traces(team_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_traces_provider_time
    ON request_traces(provider, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_trace_events_trace
    ON trace_events(trace_id);

CREATE INDEX IF NOT EXISTS idx_cache_team_expiry
    ON semantic_cache(team_id, expires_at);

CREATE INDEX IF NOT EXISTS idx_cache_embedding
    ON semantic_cache USING hnsw (embedding vector_cosine_ops);

CREATE INDEX IF NOT EXISTS idx_eval_runs_team
    ON evaluation_runs(team_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_eval_results_run
    ON evaluation_results(run_id);

INSERT INTO providers (name, display_name, priority)
VALUES
    ('gemini', 'Google Gemini', 1),
    ('groq', 'Groq', 2)
ON CONFLICT (name) DO NOTHING;

COMMIT;