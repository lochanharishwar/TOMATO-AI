BEGIN;

ALTER TABLE teams
    ADD COLUMN IF NOT EXISTS reserved_tokens BIGINT NOT NULL DEFAULT 0;

ALTER TABLE teams
    ADD COLUMN IF NOT EXISTS reserved_inr NUMERIC(20,8) NOT NULL DEFAULT 0;

ALTER TABLE teams
    ALTER COLUMN spent_inr TYPE NUMERIC(20,8);

ALTER TABLE providers
    ADD COLUMN IF NOT EXISTS pricing_basis TEXT;

ALTER TABLE providers
    ADD COLUMN IF NOT EXISTS pricing_updated_at TIMESTAMPTZ;

CREATE TABLE IF NOT EXISTS usage_ledger (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    request_id TEXT NOT NULL,

    team_id UUID NOT NULL
        REFERENCES teams(id) ON DELETE CASCADE,

    api_key_id UUID
        REFERENCES api_keys(id) ON DELETE SET NULL,

    provider TEXT NOT NULL,
    model TEXT NOT NULL,

    reserved_tokens BIGINT NOT NULL,
    reserved_inr NUMERIC(20,8) NOT NULL,

    input_rate NUMERIC(14,6) NOT NULL,
    output_rate NUMERIC(14,6) NOT NULL,

    input_tokens BIGINT,
    output_tokens BIGINT,
    total_tokens BIGINT,

    cost_inr NUMERIC(20,8),

    status TEXT NOT NULL DEFAULT 'reserved'
        CHECK (
            status IN (
                'reserved',
                'accounted',
                'released',
                'uncertain'
            )
        ),

    reason TEXT,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_usage_team_time
    ON usage_ledger(team_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_usage_request
    ON usage_ledger(request_id);

CREATE INDEX IF NOT EXISTS idx_usage_status
    ON usage_ledger(status);

COMMIT;