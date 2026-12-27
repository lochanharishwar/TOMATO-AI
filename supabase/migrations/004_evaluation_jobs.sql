BEGIN;

ALTER TABLE evaluation_runs
    ADD COLUMN IF NOT EXISTS lease_until TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS worker_id TEXT;

ALTER TABLE evaluation_results
    ADD COLUMN IF NOT EXISTS requested_model TEXT,
    ADD COLUMN IF NOT EXISTS gateway_request_id TEXT,
    ADD COLUMN IF NOT EXISTS accounting_known BOOLEAN
        NOT NULL DEFAULT FALSE;

CREATE UNIQUE INDEX IF NOT EXISTS idx_eval_result_unique
ON evaluation_results (
    run_id,
    dataset_item_id,
    prompt_version_id,
    requested_model
);

CREATE INDEX IF NOT EXISTS idx_eval_job_queue
ON evaluation_runs(status, created_at);

COMMIT;