-- WISE CITY RP V28.6: isolate civic licence history by selected game server.
-- Apply once after V28.5. This is additive and preserves all existing applications.
ALTER TABLE v28_license_applications
    ADD COLUMN server_id VARCHAR(40) NOT NULL DEFAULT 'main';

UPDATE v28_license_applications
SET server_id = COALESCE(
    (SELECT accounts.server_id
     FROM accounts
     WHERE accounts.id = v28_license_applications.account_id),
    server_id
);

CREATE INDEX IF NOT EXISTS ix_v28_license_server_owner
    ON v28_license_applications(account_id, server_id, license_type, id);
