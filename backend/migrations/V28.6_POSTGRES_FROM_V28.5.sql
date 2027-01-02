-- WISE CITY RP V28.6: isolate civic licence history by selected game server.
-- Safe additive upgrade from V28.5; preserves every existing application.
ALTER TABLE v28_license_applications
    ADD COLUMN IF NOT EXISTS server_id VARCHAR(40) NOT NULL DEFAULT 'main';

UPDATE v28_license_applications AS licence
SET server_id = account.server_id
FROM accounts AS account
WHERE account.id = licence.account_id
  AND licence.server_id = 'main'
  AND account.server_id <> 'main';

ALTER TABLE v28_license_applications
    ALTER COLUMN server_id TYPE VARCHAR(40);

CREATE INDEX IF NOT EXISTS ix_v28_license_server_owner
    ON v28_license_applications(account_id, server_id, license_type, id);
