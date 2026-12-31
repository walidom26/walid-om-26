-- WISE CITY RP V19: vehicle ownership, live state and transactional sale extensions.
ALTER TABLE owned_vehicles ADD COLUMN locked BOOLEAN NOT NULL DEFAULT 1;
ALTER TABLE owned_vehicles ADD COLUMN wheel_style VARCHAR(32) NOT NULL DEFAULT 'standard';
ALTER TABLE owned_vehicles ADD COLUMN engine_level INTEGER NOT NULL DEFAULT 0;
ALTER TABLE owned_vehicles ADD COLUMN brakes_level INTEGER NOT NULL DEFAULT 0;
ALTER TABLE owned_vehicles ADD COLUMN suspension_level INTEGER NOT NULL DEFAULT 0;
ALTER TABLE owned_vehicles ADD COLUMN performance_level INTEGER NOT NULL DEFAULT 0;
ALTER TABLE owned_vehicles ADD COLUMN extras_json TEXT NOT NULL DEFAULT '[]';
ALTER TABLE owned_vehicles ADD COLUMN insurance_until INTEGER NOT NULL DEFAULT 0;
ALTER TABLE owned_vehicles ADD COLUMN world_x FLOAT NOT NULL DEFAULT 4.0;
ALTER TABLE owned_vehicles ADD COLUMN world_y FLOAT NOT NULL DEFAULT 0.55;
ALTER TABLE owned_vehicles ADD COLUMN world_z FLOAT NOT NULL DEFAULT 1.0;
ALTER TABLE owned_vehicles ADD COLUMN world_heading FLOAT NOT NULL DEFAULT 0.0;
ALTER TABLE owned_vehicles ADD COLUMN lease_token VARCHAR(64);
ALTER TABLE owned_vehicles ADD COLUMN lease_until INTEGER NOT NULL DEFAULT 0;
ALTER TABLE owned_vehicles ADD COLUMN last_state_at INTEGER NOT NULL DEFAULT 0;
ALTER TABLE owned_vehicles ADD COLUMN last_reported_speed FLOAT NOT NULL DEFAULT 0.0;
CREATE INDEX IF NOT EXISTS ix_owned_vehicles_lease_until ON owned_vehicles(lease_until);
CREATE TABLE IF NOT EXISTS vehicle_sale_offers (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 vehicle_id INTEGER NOT NULL REFERENCES owned_vehicles(id),
 seller_id INTEGER NOT NULL REFERENCES accounts(id),
 buyer_id INTEGER NOT NULL REFERENCES accounts(id),
 price INTEGER NOT NULL,
 seller_confirmed BOOLEAN NOT NULL DEFAULT 0,
 buyer_confirmed BOOLEAN NOT NULL DEFAULT 0,
 status VARCHAR(16) NOT NULL DEFAULT 'pending',
 expires_at INTEGER NOT NULL,
 created_at DATETIME NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_vehicle_sale_offers_vehicle_id ON vehicle_sale_offers(vehicle_id);
CREATE INDEX IF NOT EXISTS ix_vehicle_sale_offers_seller_id ON vehicle_sale_offers(seller_id);
CREATE INDEX IF NOT EXISTS ix_vehicle_sale_offers_buyer_id ON vehicle_sale_offers(buyer_id);
CREATE INDEX IF NOT EXISTS ix_vehicle_sale_offers_status ON vehicle_sale_offers(status);
CREATE TABLE IF NOT EXISTS faction_vehicle_leases (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 account_id INTEGER NOT NULL REFERENCES accounts(id),
 faction_id VARCHAR(32) NOT NULL,
 model_id VARCHAR(48) NOT NULL,
 lease_token VARCHAR(64) NOT NULL UNIQUE,
 active BOOLEAN NOT NULL DEFAULT 1,
 expires_at INTEGER NOT NULL,
 created_at DATETIME NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_faction_vehicle_leases_account_id ON faction_vehicle_leases(account_id);
CREATE INDEX IF NOT EXISTS ix_faction_vehicle_leases_faction_id ON faction_vehicle_leases(faction_id);
CREATE INDEX IF NOT EXISTS ix_faction_vehicle_leases_active ON faction_vehicle_leases(active);

-- V19.1: public used-vehicle marketplace listing storage and lookup indexes.
CREATE TABLE IF NOT EXISTS used_vehicle_listings (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 vehicle_id INTEGER NOT NULL REFERENCES owned_vehicles(id),
 seller_id INTEGER NOT NULL REFERENCES accounts(id),
 price INTEGER NOT NULL,
 status VARCHAR(16) NOT NULL DEFAULT 'open',
 expires_at INTEGER NOT NULL,
 buyer_id INTEGER REFERENCES accounts(id),
 created_at DATETIME NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_used_vehicle_listings_vehicle_id ON used_vehicle_listings(vehicle_id);
CREATE INDEX IF NOT EXISTS ix_used_vehicle_listings_seller_id ON used_vehicle_listings(seller_id);
CREATE INDEX IF NOT EXISTS ix_used_vehicle_listings_status ON used_vehicle_listings(status);
CREATE INDEX IF NOT EXISTS ix_used_vehicle_listings_expires_at ON used_vehicle_listings(expires_at);


-- V19.2: idempotent results for discrete owner-approved vehicle actions.
CREATE TABLE IF NOT EXISTS vehicle_action_requests (
    vehicle_id INTEGER NOT NULL,
    actor_id INTEGER NOT NULL,
    request_id VARCHAR(64) NOT NULL,
    action VARCHAR(24) NOT NULL,
    payload_hash VARCHAR(64) NOT NULL,
    response_json TEXT,
    created_at INTEGER NOT NULL,
    PRIMARY KEY (vehicle_id, actor_id, request_id)
);
CREATE INDEX IF NOT EXISTS ix_vehicle_action_requests_created_at
    ON vehicle_action_requests(created_at);
