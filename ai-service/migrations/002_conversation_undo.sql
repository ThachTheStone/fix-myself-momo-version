BEGIN;
SET LOCAL ROLE ai_service;
ALTER TABLE ai.pending_action ADD COLUMN IF NOT EXISTS conversation_id text;
CREATE TABLE IF NOT EXISTS ai.last_write_turn (
    user_id text NOT NULL,
    conversation_id text NOT NULL,
    turn_id text NOT NULL,
    PRIMARY KEY (user_id, conversation_id)
);
REVOKE ALL ON ai.last_write_turn FROM PUBLIC;
COMMIT;
