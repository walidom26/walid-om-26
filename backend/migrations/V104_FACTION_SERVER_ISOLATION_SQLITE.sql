-- V104: isolate official-faction stock and Army squad operations by game server.
-- Run once on existing SQLite databases before deploying the new V23 model.
-- The application startup migration also checks this column and adds it safely if absent.

ALTER TABLE v23_army_operations
    ADD COLUMN server_id VARCHAR(40) NOT NULL DEFAULT 'main';

UPDATE v23_army_operations
SET server_id = COALESCE(
    (SELECT accounts.server_id FROM accounts
     WHERE accounts.id = v23_army_operations.leader_account_id),
    'main'
);

CREATE INDEX IF NOT EXISTS ix_v23_army_operations_server_id
    ON v23_army_operations (server_id);

-- V104: isolate faction tasks by game server while retaining their existing state.
ALTER TABLE v27_faction_tasks
    ADD COLUMN server_id VARCHAR(40) NOT NULL DEFAULT 'main';

UPDATE v27_faction_tasks
SET server_id = COALESCE(
    (SELECT accounts.server_id FROM accounts WHERE accounts.id = v27_faction_tasks.assigned_account_id),
    (SELECT accounts.server_id FROM accounts WHERE accounts.id = v27_faction_tasks.created_by),
    'main'
);

CREATE INDEX IF NOT EXISTS ix_v27_faction_tasks_server_id
    ON v27_faction_tasks (server_id);

CREATE TABLE IF NOT EXISTS v23_faction_stock_by_server (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    server_id VARCHAR(40) NOT NULL DEFAULT 'main',
    faction_id VARCHAR(32) NOT NULL,
    item_id VARCHAR(48) NOT NULL,
    quantity INTEGER NOT NULL DEFAULT 0,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_v23_faction_stock_server_item
        UNIQUE (server_id, faction_id, item_id)
);
CREATE INDEX IF NOT EXISTS ix_v23_faction_stock_by_server_server_id
    ON v23_faction_stock_by_server (server_id);
CREATE INDEX IF NOT EXISTS ix_v23_faction_stock_by_server_faction_id
    ON v23_faction_stock_by_server (faction_id);

INSERT OR IGNORE INTO v23_faction_stock_by_server
    (server_id, faction_id, item_id, quantity, updated_at)
SELECT 'main', faction_id, item_id, quantity, updated_at
FROM v23_faction_stock;

CREATE TABLE IF NOT EXISTS v23_police_equipment_stock_by_server (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    server_id VARCHAR(40) NOT NULL DEFAULT 'main',
    item_id VARCHAR(48) NOT NULL,
    quantity INTEGER NOT NULL DEFAULT 0,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_v23_police_stock_server_item
        UNIQUE (server_id, item_id)
);
CREATE INDEX IF NOT EXISTS ix_v23_police_stock_by_server_server_id
    ON v23_police_equipment_stock_by_server (server_id);
CREATE INDEX IF NOT EXISTS ix_v23_police_stock_by_server_item_id
    ON v23_police_equipment_stock_by_server (item_id);

INSERT OR IGNORE INTO v23_police_equipment_stock_by_server
    (server_id, item_id, quantity, updated_at)
SELECT 'main', item_id, quantity, updated_at
FROM v23_police_equipment_stock;
