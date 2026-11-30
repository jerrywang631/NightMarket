CREATE VIEW voucher_required_questions AS
SELECT q.* FROM voucher_session_questions q
JOIN voucher_session_offers o ON o.offer_instance_id = q.offer_instance_id
JOIN voucher_sessions s ON s.session_id = q.session_id
WHERE q.skill <> 'TRANSFER' OR COALESCE(o.locked_difficulty, s.difficulty) = 'hard';
