BEGIN;

ALTER TABLE agent_sessions
    ADD COLUMN IF NOT EXISTS tool_events JSONB
    NOT NULL DEFAULT '[]'::jsonb;

ALTER TABLE agent_sessions
    ADD COLUMN IF NOT EXISTS trace_ids JSONB
    NOT NULL DEFAULT '[]'::jsonb;

ALTER TABLE agent_sessions
    ADD COLUMN IF NOT EXISTS busy_token TEXT;

ALTER TABLE agent_sessions
    ADD COLUMN IF NOT EXISTS busy_until TIMESTAMPTZ;

ALTER TABLE agent_sessions
    ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ
    NOT NULL DEFAULT NOW();

COMMIT;