-- WISE CITY RP V28.5: additive citizen identity, licensing, vehicle registration and audit.
-- Safe migration: no existing table or player data is dropped or rewritten.
CREATE TABLE IF NOT EXISTS v28_license_applications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id INTEGER NOT NULL REFERENCES accounts(id),
    server_id VARCHAR(32) NOT NULL DEFAULT 'main',
    license_type VARCHAR(20) NOT NULL,
    status VARCHAR(24) NOT NULL,
    exam_attempts INTEGER NOT NULL DEFAULT 0,
    exam_score INTEGER NOT NULL DEFAULT 0,
    examiner_id INTEGER NULL REFERENCES accounts(id),
    decision_reason VARCHAR(300) NOT NULL DEFAULT '',
    applied_at INTEGER NOT NULL,
    decided_at INTEGER NOT NULL DEFAULT 0,
    expires_at INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_v28_license_owner ON v28_license_applications(account_id, license_type, id);
CREATE INDEX IF NOT EXISTS ix_v28_license_server_owner ON v28_license_applications(account_id, server_id, license_type, id);
CREATE TABLE IF NOT EXISTS v28_vehicle_registrations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    vehicle_id INTEGER NOT NULL UNIQUE REFERENCES owned_vehicles(id),
    owner_id INTEGER NOT NULL REFERENCES accounts(id),
    plate VARCHAR(16) NOT NULL,
    status VARCHAR(16) NOT NULL,
    issued_at INTEGER NOT NULL,
    expires_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS v28_civic_audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor_id INTEGER NOT NULL REFERENCES accounts(id),
    target_id INTEGER NOT NULL REFERENCES accounts(id),
    action VARCHAR(48) NOT NULL,
    details VARCHAR(500) NOT NULL DEFAULT '',
    created_at INTEGER NOT NULL
);
