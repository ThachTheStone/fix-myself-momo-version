ALTER TABLE ai.pending_action
    ADD COLUMN IF NOT EXISTS retry_locked boolean NOT NULL DEFAULT false;
