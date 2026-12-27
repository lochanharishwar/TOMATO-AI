BEGIN;

ALTER TABLE request_traces
    ALTER COLUMN team_id DROP NOT NULL;

ALTER TABLE request_traces
    ALTER COLUMN api_key_id DROP NOT NULL;

CREATE INDEX IF NOT EXISTS idx_traces_team_time
    ON request_traces(team_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_traces_provider_time
    ON request_traces(provider, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_traces_status_time
    ON request_traces(status_code, created_at DESC);

COMMIT;