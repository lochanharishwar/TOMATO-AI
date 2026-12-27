BEGIN;

ALTER TABLE semantic_cache
    ADD COLUMN IF NOT EXISTS context_hash TEXT NOT NULL DEFAULT '';

CREATE INDEX IF NOT EXISTS idx_cache_context
    ON semantic_cache(team_id, context_hash, expires_at);

CREATE TABLE IF NOT EXISTS cache_metrics (
    team_id UUID PRIMARY KEY
        REFERENCES teams(id) ON DELETE CASCADE,

    hits BIGINT NOT NULL DEFAULT 0,
    misses BIGINT NOT NULL DEFAULT 0,
    errors BIGINT NOT NULL DEFAULT 0,
    bypasses BIGINT NOT NULL DEFAULT 0,

    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

COMMIT;