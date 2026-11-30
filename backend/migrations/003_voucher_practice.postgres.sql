ALTER TABLE voucher_sessions ADD COLUMN practice_difficulty TEXT;
ALTER TABLE voucher_sessions ADD COLUMN practice_revision INTEGER NOT NULL DEFAULT 0;
ALTER TABLE voucher_session_offers ADD COLUMN locked_difficulty TEXT;
