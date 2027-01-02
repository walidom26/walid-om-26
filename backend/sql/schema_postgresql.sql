-- Reference schema. Runtime tables are created by SQLAlchemy in app/main.py.
CREATE TABLE IF NOT EXISTS accounts (id BIGSERIAL PRIMARY KEY, email VARCHAR(254) UNIQUE NOT NULL, password_hash VARCHAR(256) NOT NULL, role VARCHAR(24) NOT NULL DEFAULT 'player', server_id VARCHAR(40) NOT NULL DEFAULT 'main', created_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE TABLE IF NOT EXISTS profiles (id BIGSERIAL PRIMARY KEY, account_id BIGINT UNIQUE NOT NULL REFERENCES accounts(id), display_name VARCHAR(24) NOT NULL, level INT NOT NULL DEFAULT 1, xp INT NOT NULL DEFAULT 0, cash INT NOT NULL DEFAULT 2500, bank INT NOT NULL DEFAULT 10000, faction VARCHAR(32) NOT NULL DEFAULT 'Civilian', job VARCHAR(32) NOT NULL DEFAULT 'Unemployed', wanted INT NOT NULL DEFAULT 0, jail_until BIGINT NOT NULL DEFAULT 0, last_x DOUBLE PRECISION NOT NULL DEFAULT 0, last_y DOUBLE PRECISION NOT NULL DEFAULT 0.15, last_z DOUBLE PRECISION NOT NULL DEFAULT 8);
CREATE TABLE IF NOT EXISTS wallet_transactions (id BIGSERIAL PRIMARY KEY, account_id BIGINT NOT NULL REFERENCES accounts(id), amount INT NOT NULL, kind VARCHAR(24) NOT NULL, reason VARCHAR(180) NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE TABLE IF NOT EXISTS admin_audit (id BIGSERIAL PRIMARY KEY, actor_account_id BIGINT NOT NULL REFERENCES accounts(id), target_account_id BIGINT REFERENCES accounts(id), action VARCHAR(32) NOT NULL, reason VARCHAR(300) NOT NULL, duration_seconds INT NOT NULL DEFAULT 0, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE INDEX IF NOT EXISTS idx_wallet_account ON wallet_transactions(account_id, id DESC);
CREATE INDEX IF NOT EXISTS idx_admin_audit_actor ON admin_audit(actor_account_id, id DESC);
CREATE TABLE IF NOT EXISTS player_states (account_id BIGINT PRIMARY KEY REFERENCES accounts(id), x DOUBLE PRECISION NOT NULL DEFAULT 0, y DOUBLE PRECISION NOT NULL DEFAULT 0.15, z DOUBLE PRECISION NOT NULL DEFAULT 8, heading DOUBLE PRECISION NOT NULL DEFAULT 0, updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE TABLE IF NOT EXISTS owned_vehicles (id BIGSERIAL PRIMARY KEY, owner_account_id BIGINT NOT NULL REFERENCES accounts(id), model_id VARCHAR(48) NOT NULL, display_name VARCHAR(80) NOT NULL, plate VARCHAR(16) UNIQUE NOT NULL, color VARCHAR(24) NOT NULL DEFAULT '#20252b', health INT NOT NULL DEFAULT 1000, stored BOOLEAN NOT NULL DEFAULT TRUE, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE TABLE IF NOT EXISTS owned_properties (id BIGSERIAL PRIMARY KEY, owner_account_id BIGINT NOT NULL REFERENCES accounts(id), property_key VARCHAR(48) NOT NULL, display_name VARCHAR(100) NOT NULL, storage_json TEXT NOT NULL DEFAULT '[]', created_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE TABLE IF NOT EXISTS support_tickets (id BIGSERIAL PRIMARY KEY, account_id BIGINT NOT NULL REFERENCES accounts(id), subject VARCHAR(100) NOT NULL, message TEXT NOT NULL, status VARCHAR(20) NOT NULL DEFAULT 'open', assigned_admin_id BIGINT, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE TABLE IF NOT EXISTS punishments (id BIGSERIAL PRIMARY KEY, target_account_id BIGINT NOT NULL REFERENCES accounts(id), actor_account_id BIGINT NOT NULL REFERENCES accounts(id), action VARCHAR(20) NOT NULL, reason VARCHAR(300) NOT NULL, expires_at BIGINT NOT NULL DEFAULT 0, active BOOLEAN NOT NULL DEFAULT TRUE, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE TABLE IF NOT EXISTS player_inventory (id BIGSERIAL PRIMARY KEY, account_id BIGINT NOT NULL REFERENCES accounts(id), item_id VARCHAR(40) NOT NULL, quantity INT NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS job_runs (id BIGSERIAL PRIMARY KEY, account_id BIGINT NOT NULL REFERENCES accounts(id), job_id VARCHAR(32) NOT NULL, started_at BIGINT NOT NULL, completed_at BIGINT NOT NULL DEFAULT 0, reward INT NOT NULL DEFAULT 0, status VARCHAR(16) NOT NULL DEFAULT 'active');
CREATE TABLE IF NOT EXISTS faction_applications (id BIGSERIAL PRIMARY KEY, account_id BIGINT NOT NULL REFERENCES accounts(id), faction_id VARCHAR(32) NOT NULL, note VARCHAR(500) NOT NULL DEFAULT '', status VARCHAR(16) NOT NULL DEFAULT 'pending', reviewed_by BIGINT, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE TABLE IF NOT EXISTS chat_messages (id BIGSERIAL PRIMARY KEY, sender_account_id BIGINT NOT NULL REFERENCES accounts(id), recipient_account_id BIGINT, channel VARCHAR(20) NOT NULL DEFAULT 'general', message VARCHAR(500) NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW());

CREATE TABLE IF NOT EXISTS friendships (id BIGSERIAL PRIMARY KEY, requester_id BIGINT NOT NULL REFERENCES accounts(id), addressee_id BIGINT NOT NULL REFERENCES accounts(id), status VARCHAR(16) NOT NULL DEFAULT 'pending', created_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE TABLE IF NOT EXISTS dispatch_calls (id BIGSERIAL PRIMARY KEY, caller_id BIGINT NOT NULL REFERENCES accounts(id), service VARCHAR(16) NOT NULL, description VARCHAR(500) NOT NULL, x DOUBLE PRECISION NOT NULL DEFAULT 0, y DOUBLE PRECISION NOT NULL DEFAULT 0, z DOUBLE PRECISION NOT NULL DEFAULT 0, status VARCHAR(20) NOT NULL DEFAULT 'open', assigned_to BIGINT, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE TABLE IF NOT EXISTS court_cases (id BIGSERIAL PRIMARY KEY, defendant_id BIGINT NOT NULL REFERENCES accounts(id), filed_by BIGINT NOT NULL REFERENCES accounts(id), charge VARCHAR(160) NOT NULL, details TEXT NOT NULL, fine INT NOT NULL DEFAULT 0, jail_seconds INT NOT NULL DEFAULT 0, status VARCHAR(20) NOT NULL DEFAULT 'pending', created_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE TABLE IF NOT EXISTS evidence_records (id BIGSERIAL PRIMARY KEY, case_id BIGINT NOT NULL REFERENCES court_cases(id), submitted_by BIGINT NOT NULL REFERENCES accounts(id), evidence_type VARCHAR(32) NOT NULL, description VARCHAR(500) NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE TABLE IF NOT EXISTS auction_listings (id BIGSERIAL PRIMARY KEY, seller_id BIGINT NOT NULL REFERENCES accounts(id), item_type VARCHAR(16) NOT NULL, item_ref VARCHAR(48) NOT NULL, title VARCHAR(100) NOT NULL, start_price INT NOT NULL, highest_bid INT NOT NULL DEFAULT 0, highest_bidder_id BIGINT, buy_now_price INT NOT NULL DEFAULT 0, status VARCHAR(16) NOT NULL DEFAULT 'open', ends_at BIGINT NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE TABLE IF NOT EXISTS business_ownership (id BIGSERIAL PRIMARY KEY, owner_id BIGINT NOT NULL REFERENCES accounts(id), business_key VARCHAR(48) UNIQUE NOT NULL, name VARCHAR(100) NOT NULL, balance INT NOT NULL DEFAULT 0, level INT NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS player_needs (account_id BIGINT PRIMARY KEY REFERENCES accounts(id), hunger INT NOT NULL DEFAULT 100, thirst INT NOT NULL DEFAULT 100, last_update BIGINT NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS property_furniture (id BIGSERIAL PRIMARY KEY, property_id BIGINT NOT NULL REFERENCES owned_properties(id), item_id VARCHAR(48) NOT NULL, x DOUBLE PRECISION NOT NULL DEFAULT 0, y DOUBLE PRECISION NOT NULL DEFAULT 0, z DOUBLE PRECISION NOT NULL DEFAULT 0, rotation DOUBLE PRECISION NOT NULL DEFAULT 0);

CREATE TABLE IF NOT EXISTS property_access (id BIGSERIAL PRIMARY KEY, property_id BIGINT NOT NULL REFERENCES owned_properties(id), account_id BIGINT NOT NULL REFERENCES accounts(id), access_level VARCHAR(16) NOT NULL DEFAULT 'guest');
CREATE TABLE IF NOT EXISTS faction_memberships (account_id BIGINT PRIMARY KEY REFERENCES accounts(id), faction_id VARCHAR(32) NOT NULL, rank INT NOT NULL DEFAULT 1, on_duty BOOLEAN NOT NULL DEFAULT FALSE, last_salary BIGINT NOT NULL DEFAULT 0);

CREATE TABLE IF NOT EXISTS v27_faction_tasks (
    id BIGSERIAL PRIMARY KEY,
    server_id VARCHAR(40) NOT NULL DEFAULT 'main',
    faction_id VARCHAR(32) NOT NULL,
    title VARCHAR(120) NOT NULL,
    description VARCHAR(500) NOT NULL,
    unit_id VARCHAR(40) NOT NULL DEFAULT 'general',
    min_rank INTEGER NOT NULL DEFAULT 1,
    status VARCHAR(16) NOT NULL DEFAULT 'open',
    assigned_account_id BIGINT REFERENCES accounts(id),
    created_at BIGINT NOT NULL,
    claimed_at BIGINT,
    completed_at BIGINT,
    created_by BIGINT REFERENCES accounts(id)
);
CREATE INDEX IF NOT EXISTS ix_v27_faction_tasks_server_id ON v27_faction_tasks(server_id);
CREATE INDEX IF NOT EXISTS ix_v27_faction_tasks_faction_id ON v27_faction_tasks(faction_id);
CREATE INDEX IF NOT EXISTS ix_v27_faction_tasks_status ON v27_faction_tasks(status);
CREATE INDEX IF NOT EXISTS ix_v27_faction_tasks_assigned_account_id ON v27_faction_tasks(assigned_account_id);

CREATE TABLE IF NOT EXISTS v23_army_operations (
    id BIGSERIAL PRIMARY KEY,
    server_id VARCHAR(40) NOT NULL DEFAULT 'main',
    leader_account_id BIGINT NOT NULL REFERENCES accounts(id),
    unit_id VARCHAR(32) NOT NULL,
    mission_id VARCHAR(48) NOT NULL,
    status VARCHAR(24) NOT NULL DEFAULT 'active',
    completed_stages INTEGER NOT NULL DEFAULT 0,
    last_stage_at BIGINT NOT NULL DEFAULT 0,
    briefing VARCHAR(1000) NOT NULL DEFAULT '',
    report TEXT NOT NULL DEFAULT '',
    review_note VARCHAR(1000) NOT NULL DEFAULT '',
    reviewed_by BIGINT NULL,
    created_at BIGINT NOT NULL,
    submitted_at BIGINT NULL,
    reviewed_at BIGINT NULL
);
CREATE INDEX IF NOT EXISTS ix_v23_army_operations_server_id ON v23_army_operations(server_id);
CREATE INDEX IF NOT EXISTS ix_v23_army_operations_leader_account_id ON v23_army_operations(leader_account_id);
CREATE INDEX IF NOT EXISTS ix_v23_army_operations_unit_id ON v23_army_operations(unit_id);
CREATE INDEX IF NOT EXISTS ix_v23_army_operations_mission_id ON v23_army_operations(mission_id);
CREATE INDEX IF NOT EXISTS ix_v23_army_operations_status ON v23_army_operations(status);
CREATE INDEX IF NOT EXISTS ix_v23_army_operations_created_at ON v23_army_operations(created_at);
CREATE TABLE IF NOT EXISTS v23_army_operation_members (
    id BIGSERIAL PRIMARY KEY,
    operation_id BIGINT NOT NULL REFERENCES v23_army_operations(id),
    account_id BIGINT NOT NULL REFERENCES accounts(id),
    joined_at BIGINT NOT NULL,
    is_leader BOOLEAN NOT NULL DEFAULT FALSE,
    CONSTRAINT uq_v23_army_operation_member UNIQUE(operation_id, account_id)
);
CREATE INDEX IF NOT EXISTS ix_v23_army_operation_members_operation_id ON v23_army_operation_members(operation_id);
CREATE INDEX IF NOT EXISTS ix_v23_army_operation_members_account_id ON v23_army_operation_members(account_id);

CREATE TABLE IF NOT EXISTS faction_member_units (account_id BIGINT PRIMARY KEY REFERENCES accounts(id), unit_id VARCHAR(40) NOT NULL DEFAULT 'general', assignment VARCHAR(64) NOT NULL DEFAULT 'general', mission_profile VARCHAR(64) NOT NULL DEFAULT 'standard', updated_by BIGINT, updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
ALTER TABLE faction_member_units ADD COLUMN IF NOT EXISTS assignment VARCHAR(64) NOT NULL DEFAULT 'general';
ALTER TABLE faction_member_units ADD COLUMN IF NOT EXISTS mission_profile VARCHAR(64) NOT NULL DEFAULT 'standard';
ALTER TABLE business_ownership ADD COLUMN IF NOT EXISTS last_collect BIGINT NOT NULL DEFAULT 0;

CREATE TABLE IF NOT EXISTS character_appearance (account_id BIGINT PRIMARY KEY REFERENCES accounts(id), gender VARCHAR(12) NOT NULL DEFAULT 'male', skin_tone VARCHAR(24) NOT NULL DEFAULT 'medium', hair_style VARCHAR(32) NOT NULL DEFAULT 'short', hair_color VARCHAR(24) NOT NULL DEFAULT 'black', outfit_json TEXT NOT NULL DEFAULT '{}', updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
ALTER TABLE owned_vehicles ADD COLUMN IF NOT EXISTS fuel DOUBLE PRECISION NOT NULL DEFAULT 100;
ALTER TABLE owned_vehicles ADD COLUMN IF NOT EXISTS odometer DOUBLE PRECISION NOT NULL DEFAULT 0;
ALTER TABLE owned_vehicles ADD COLUMN IF NOT EXISTS locked BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE owned_vehicles ADD COLUMN IF NOT EXISTS wheel_style VARCHAR(32) NOT NULL DEFAULT 'standard';
ALTER TABLE owned_vehicles ADD COLUMN IF NOT EXISTS engine_level INTEGER NOT NULL DEFAULT 0;
ALTER TABLE owned_vehicles ADD COLUMN IF NOT EXISTS brakes_level INTEGER NOT NULL DEFAULT 0;
ALTER TABLE owned_vehicles ADD COLUMN IF NOT EXISTS suspension_level INTEGER NOT NULL DEFAULT 0;
ALTER TABLE owned_vehicles ADD COLUMN IF NOT EXISTS performance_level INTEGER NOT NULL DEFAULT 0;
ALTER TABLE owned_vehicles ADD COLUMN IF NOT EXISTS extras_json TEXT NOT NULL DEFAULT '[]';
ALTER TABLE owned_vehicles ADD COLUMN IF NOT EXISTS insurance_until BIGINT NOT NULL DEFAULT 0;
ALTER TABLE owned_vehicles ADD COLUMN IF NOT EXISTS world_x DOUBLE PRECISION NOT NULL DEFAULT 4.0;
ALTER TABLE owned_vehicles ADD COLUMN IF NOT EXISTS world_y DOUBLE PRECISION NOT NULL DEFAULT 0.55;
ALTER TABLE owned_vehicles ADD COLUMN IF NOT EXISTS world_z DOUBLE PRECISION NOT NULL DEFAULT 1.0;
ALTER TABLE owned_vehicles ADD COLUMN IF NOT EXISTS world_heading DOUBLE PRECISION NOT NULL DEFAULT 0.0;
ALTER TABLE owned_vehicles ADD COLUMN IF NOT EXISTS lease_token VARCHAR(64);
ALTER TABLE owned_vehicles ADD COLUMN IF NOT EXISTS lease_until BIGINT NOT NULL DEFAULT 0;
ALTER TABLE owned_vehicles ADD COLUMN IF NOT EXISTS last_state_at BIGINT NOT NULL DEFAULT 0;
ALTER TABLE owned_vehicles ADD COLUMN IF NOT EXISTS last_reported_speed DOUBLE PRECISION NOT NULL DEFAULT 0.0;
CREATE INDEX IF NOT EXISTS ix_owned_vehicles_lease_until ON owned_vehicles(lease_until);
CREATE TABLE IF NOT EXISTS vehicle_sale_offers (id BIGSERIAL PRIMARY KEY, vehicle_id BIGINT NOT NULL REFERENCES owned_vehicles(id), seller_id BIGINT NOT NULL REFERENCES accounts(id), buyer_id BIGINT NOT NULL REFERENCES accounts(id), price INT NOT NULL, seller_confirmed BOOLEAN NOT NULL DEFAULT FALSE, buyer_confirmed BOOLEAN NOT NULL DEFAULT FALSE, status VARCHAR(16) NOT NULL DEFAULT 'pending', expires_at BIGINT NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE INDEX IF NOT EXISTS ix_vehicle_sale_offers_vehicle_id ON vehicle_sale_offers(vehicle_id);
CREATE INDEX IF NOT EXISTS ix_vehicle_sale_offers_seller_id ON vehicle_sale_offers(seller_id);
CREATE INDEX IF NOT EXISTS ix_vehicle_sale_offers_buyer_id ON vehicle_sale_offers(buyer_id);
CREATE INDEX IF NOT EXISTS ix_vehicle_sale_offers_status ON vehicle_sale_offers(status);
CREATE TABLE IF NOT EXISTS faction_vehicle_leases (id BIGSERIAL PRIMARY KEY, account_id BIGINT NOT NULL REFERENCES accounts(id), faction_id VARCHAR(32) NOT NULL, model_id VARCHAR(48) NOT NULL, lease_token VARCHAR(64) NOT NULL UNIQUE, active BOOLEAN NOT NULL DEFAULT TRUE, expires_at BIGINT NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE TABLE IF NOT EXISTS v40_uniform_issues (id BIGSERIAL PRIMARY KEY, account_id BIGINT NOT NULL REFERENCES accounts(id), faction_id VARCHAR(32) NOT NULL, rank INT NOT NULL, unit_id VARCHAR(40) NOT NULL, uniform_id VARCHAR(120) NOT NULL, issued_at BIGINT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_v40_uniform_issues_account_id ON v40_uniform_issues(account_id);
CREATE INDEX IF NOT EXISTS ix_faction_vehicle_leases_account_id ON faction_vehicle_leases(account_id);
CREATE INDEX IF NOT EXISTS ix_faction_vehicle_leases_faction_id ON faction_vehicle_leases(faction_id);
CREATE INDEX IF NOT EXISTS ix_faction_vehicle_leases_active ON faction_vehicle_leases(active);
CREATE TABLE IF NOT EXISTS v22_economy_audit (id BIGSERIAL PRIMARY KEY, reference VARCHAR(64) NOT NULL UNIQUE, account_id INTEGER NOT NULL REFERENCES accounts(id), actor_account_id INTEGER, currency VARCHAR(8) NOT NULL, pocket VARCHAR(12) NOT NULL, delta INTEGER NOT NULL, before_balance INTEGER NOT NULL, after_balance INTEGER NOT NULL, kind VARCHAR(32) NOT NULL, memo VARCHAR(180) NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE INDEX IF NOT EXISTS ix_v22_economy_audit_account_id ON v22_economy_audit(account_id);
CREATE INDEX IF NOT EXISTS ix_v22_economy_audit_kind ON v22_economy_audit(kind);
CREATE TABLE IF NOT EXISTS v22_job_progress (id BIGSERIAL PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES job_runs(id), stage VARCHAR(40) NOT NULL, reference VARCHAR(64) NOT NULL UNIQUE, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE INDEX IF NOT EXISTS ix_v22_job_progress_run_id ON v22_job_progress(run_id);
CREATE TABLE IF NOT EXISTS v22_rentals (id BIGSERIAL PRIMARY KEY, property_id INTEGER NOT NULL REFERENCES owned_properties(id), landlord_id INTEGER NOT NULL REFERENCES accounts(id), tenant_id INTEGER NOT NULL REFERENCES accounts(id), weekly_rent INTEGER NOT NULL, expires_at BIGINT NOT NULL, status VARCHAR(16) NOT NULL DEFAULT 'active', created_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE INDEX IF NOT EXISTS ix_v22_rentals_property_id ON v22_rentals(property_id);
CREATE INDEX IF NOT EXISTS ix_v22_rentals_landlord_id ON v22_rentals(landlord_id);
CREATE INDEX IF NOT EXISTS ix_v22_rentals_tenant_id ON v22_rentals(tenant_id);
CREATE INDEX IF NOT EXISTS ix_v22_rentals_status ON v22_rentals(status);
CREATE TABLE IF NOT EXISTS v22_business_employees (id BIGSERIAL PRIMARY KEY, business_id INTEGER NOT NULL REFERENCES business_ownership(id), account_id INTEGER NOT NULL REFERENCES accounts(id), role VARCHAR(24) NOT NULL DEFAULT 'staff', salary INTEGER NOT NULL DEFAULT 0, active BOOLEAN NOT NULL DEFAULT TRUE, CONSTRAINT uq_v22_business_employee UNIQUE(business_id,account_id));
CREATE INDEX IF NOT EXISTS ix_v22_business_employees_business_id ON v22_business_employees(business_id);
CREATE INDEX IF NOT EXISTS ix_v22_business_employees_account_id ON v22_business_employees(account_id);
CREATE TABLE IF NOT EXISTS v22_business_stock (id BIGSERIAL PRIMARY KEY, business_id INTEGER NOT NULL REFERENCES business_ownership(id), item_id VARCHAR(40) NOT NULL, quantity INTEGER NOT NULL DEFAULT 0, CONSTRAINT uq_v22_business_stock UNIQUE(business_id,item_id));
CREATE INDEX IF NOT EXISTS ix_v22_business_stock_business_id ON v22_business_stock(business_id);
CREATE TABLE IF NOT EXISTS v22_invoices (id BIGSERIAL PRIMARY KEY, issuer_id INTEGER NOT NULL REFERENCES accounts(id), payer_id INTEGER NOT NULL REFERENCES accounts(id), business_id INTEGER REFERENCES business_ownership(id), amount INTEGER NOT NULL, memo VARCHAR(160) NOT NULL, status VARCHAR(16) NOT NULL DEFAULT 'open', due_at BIGINT NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE INDEX IF NOT EXISTS ix_v22_invoices_issuer_id ON v22_invoices(issuer_id);
CREATE INDEX IF NOT EXISTS ix_v22_invoices_payer_id ON v22_invoices(payer_id);
CREATE INDEX IF NOT EXISTS ix_v22_invoices_business_id ON v22_invoices(business_id);
CREATE INDEX IF NOT EXISTS ix_v22_invoices_status ON v22_invoices(status);
CREATE TABLE IF NOT EXISTS v22_property_doors (id BIGSERIAL PRIMARY KEY, property_id INTEGER NOT NULL REFERENCES owned_properties(id), door_key VARCHAR(48) NOT NULL, locked BOOLEAN NOT NULL DEFAULT TRUE, CONSTRAINT uq_v22_property_door UNIQUE(property_id,door_key));
CREATE INDEX IF NOT EXISTS ix_v22_property_doors_property_id ON v22_property_doors(property_id);
CREATE TABLE IF NOT EXISTS v22_commercial_sites (id BIGSERIAL PRIMARY KEY, site_key VARCHAR(48) NOT NULL UNIQUE, owner_id INTEGER NOT NULL REFERENCES accounts(id), property_id INTEGER NOT NULL UNIQUE REFERENCES owned_properties(id), purchase_price INTEGER NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE INDEX IF NOT EXISTS ix_v22_commercial_sites_site_key ON v22_commercial_sites(site_key);
CREATE INDEX IF NOT EXISTS ix_v22_commercial_sites_owner_id ON v22_commercial_sites(owner_id);
CREATE TABLE IF NOT EXISTS v22_payroll_logs (id BIGSERIAL PRIMARY KEY, business_id INTEGER NOT NULL REFERENCES business_ownership(id), day_key VARCHAR(10) NOT NULL, amount INTEGER NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), CONSTRAINT uq_v22_payroll_daily UNIQUE(business_id,day_key));
CREATE INDEX IF NOT EXISTS ix_v22_payroll_logs_business_id ON v22_payroll_logs(business_id);

-- V23 official-faction audit records, server-scored training, attendance and stock.
CREATE TABLE IF NOT EXISTS v23_faction_records (id BIGSERIAL PRIMARY KEY, faction_id VARCHAR(32) NOT NULL, actor_account_id INTEGER NOT NULL REFERENCES accounts(id), target_account_id INTEGER, action_key VARCHAR(64) NOT NULL, details TEXT NOT NULL DEFAULT '', status VARCHAR(20) NOT NULL DEFAULT 'open', created_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE INDEX IF NOT EXISTS ix_v23_faction_records_faction_id ON v23_faction_records(faction_id);
CREATE INDEX IF NOT EXISTS ix_v23_faction_records_actor_account_id ON v23_faction_records(actor_account_id);
CREATE INDEX IF NOT EXISTS ix_v23_faction_records_target_account_id ON v23_faction_records(target_account_id);
CREATE INDEX IF NOT EXISTS ix_v23_faction_records_action_key ON v23_faction_records(action_key);
CREATE INDEX IF NOT EXISTS ix_v23_faction_records_status ON v23_faction_records(status);
CREATE TABLE IF NOT EXISTS v23_faction_training (id BIGSERIAL PRIMARY KEY, account_id INTEGER NOT NULL REFERENCES accounts(id), faction_id VARCHAR(32) NOT NULL, course_id VARCHAR(48) NOT NULL, score INTEGER NOT NULL DEFAULT 0, passed BOOLEAN NOT NULL DEFAULT FALSE, completed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), CONSTRAINT uq_v23_training_account_course UNIQUE(account_id, course_id));
CREATE INDEX IF NOT EXISTS ix_v23_faction_training_account_id ON v23_faction_training(account_id);
CREATE INDEX IF NOT EXISTS ix_v23_faction_training_faction_id ON v23_faction_training(faction_id);
CREATE INDEX IF NOT EXISTS ix_v23_faction_training_course_id ON v23_faction_training(course_id);
CREATE TABLE IF NOT EXISTS v23_faction_attendance (id BIGSERIAL PRIMARY KEY, account_id INTEGER NOT NULL REFERENCES accounts(id), faction_id VARCHAR(32) NOT NULL, started_at BIGINT NOT NULL, ended_at BIGINT, duration_seconds INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS ix_v23_faction_attendance_account_id ON v23_faction_attendance(account_id);
CREATE INDEX IF NOT EXISTS ix_v23_faction_attendance_faction_id ON v23_faction_attendance(faction_id);
CREATE INDEX IF NOT EXISTS ix_v23_faction_attendance_started_at ON v23_faction_attendance(started_at);
CREATE TABLE IF NOT EXISTS v23_faction_stock (id BIGSERIAL PRIMARY KEY, faction_id VARCHAR(32) NOT NULL, item_id VARCHAR(48) NOT NULL, quantity INTEGER NOT NULL DEFAULT 0, updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), CONSTRAINT uq_v23_faction_stock UNIQUE(faction_id, item_id));
CREATE INDEX IF NOT EXISTS ix_v23_faction_stock_faction_id ON v23_faction_stock(faction_id);


-- V32 authoritative police points, equipment stock/leases, warrants and custody.
CREATE TABLE IF NOT EXISTS v23_police_point_balances (id BIGSERIAL PRIMARY KEY, account_id BIGINT NOT NULL UNIQUE REFERENCES accounts(id), points INTEGER NOT NULL DEFAULT 0, updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE INDEX IF NOT EXISTS ix_v23_police_point_balances_account_id ON v23_police_point_balances(account_id);
CREATE TABLE IF NOT EXISTS v23_police_point_ledger (id BIGSERIAL PRIMARY KEY, account_id BIGINT NOT NULL REFERENCES accounts(id), task_id BIGINT NOT NULL UNIQUE, points INTEGER NOT NULL, source VARCHAR(64) NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), CONSTRAINT uq_v23_police_points_task UNIQUE(task_id));
CREATE INDEX IF NOT EXISTS ix_v23_police_point_ledger_account_id ON v23_police_point_ledger(account_id);
CREATE INDEX IF NOT EXISTS ix_v23_police_point_ledger_task_id ON v23_police_point_ledger(task_id);
CREATE TABLE IF NOT EXISTS v23_police_equipment_stock (id BIGSERIAL PRIMARY KEY, item_id VARCHAR(48) NOT NULL UNIQUE, quantity INTEGER NOT NULL DEFAULT 0, updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE INDEX IF NOT EXISTS ix_v23_police_equipment_stock_item_id ON v23_police_equipment_stock(item_id);

CREATE TABLE IF NOT EXISTS v23_faction_stock_by_server (
    id BIGSERIAL PRIMARY KEY,
    server_id VARCHAR(40) NOT NULL DEFAULT 'main',
    faction_id VARCHAR(32) NOT NULL,
    item_id VARCHAR(48) NOT NULL,
    quantity INTEGER NOT NULL DEFAULT 0,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_v23_faction_stock_server_item UNIQUE(server_id, faction_id, item_id)
);
CREATE INDEX IF NOT EXISTS ix_v23_faction_stock_by_server_server_id ON v23_faction_stock_by_server(server_id);
CREATE INDEX IF NOT EXISTS ix_v23_faction_stock_by_server_faction_id ON v23_faction_stock_by_server(faction_id);
CREATE TABLE IF NOT EXISTS v23_police_equipment_stock_by_server (
    id BIGSERIAL PRIMARY KEY,
    server_id VARCHAR(40) NOT NULL DEFAULT 'main',
    item_id VARCHAR(48) NOT NULL,
    quantity INTEGER NOT NULL DEFAULT 0,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_v23_police_stock_server_item UNIQUE(server_id, item_id)
);
CREATE INDEX IF NOT EXISTS ix_v23_police_stock_by_server_server_id ON v23_police_equipment_stock_by_server(server_id);
CREATE INDEX IF NOT EXISTS ix_v23_police_stock_by_server_item_id ON v23_police_equipment_stock_by_server(item_id);

CREATE TABLE IF NOT EXISTS v23_police_equipment_leases (id BIGSERIAL PRIMARY KEY, account_id BIGINT NOT NULL REFERENCES accounts(id), item_id VARCHAR(48) NOT NULL, quantity INTEGER NOT NULL DEFAULT 1, active BOOLEAN NOT NULL DEFAULT TRUE, issued_at BIGINT NOT NULL, returned_at BIGINT, CONSTRAINT uq_v23_police_equipment_lease UNIQUE(account_id, item_id));
CREATE INDEX IF NOT EXISTS ix_v23_police_equipment_leases_account_id ON v23_police_equipment_leases(account_id);
CREATE INDEX IF NOT EXISTS ix_v23_police_equipment_leases_item_id ON v23_police_equipment_leases(item_id);
CREATE INDEX IF NOT EXISTS ix_v23_police_equipment_leases_active ON v23_police_equipment_leases(active);
CREATE TABLE IF NOT EXISTS v23_police_equipment_purchases (id BIGSERIAL PRIMARY KEY, account_id BIGINT NOT NULL REFERENCES accounts(id), item_id VARCHAR(48) NOT NULL, points_paid INTEGER NOT NULL, purchased_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), CONSTRAINT uq_v23_police_equipment_purchase UNIQUE(account_id, item_id));
CREATE INDEX IF NOT EXISTS ix_v23_police_equipment_purchases_account_id ON v23_police_equipment_purchases(account_id);
CREATE INDEX IF NOT EXISTS ix_v23_police_equipment_purchases_item_id ON v23_police_equipment_purchases(item_id);
CREATE TABLE IF NOT EXISTS v23_police_custody (target_account_id BIGINT PRIMARY KEY REFERENCES accounts(id), booked_by BIGINT NOT NULL REFERENCES accounts(id), reason VARCHAR(500) NOT NULL, started_at BIGINT NOT NULL, expires_at BIGINT NOT NULL, status VARCHAR(16) NOT NULL DEFAULT 'active', released_by BIGINT, released_at BIGINT);
CREATE INDEX IF NOT EXISTS ix_v23_police_custody_booked_by ON v23_police_custody(booked_by);
CREATE INDEX IF NOT EXISTS ix_v23_police_custody_expires_at ON v23_police_custody(expires_at);
CREATE INDEX IF NOT EXISTS ix_v23_police_custody_status ON v23_police_custody(status);
CREATE TABLE IF NOT EXISTS v23_police_warrants (target_account_id BIGINT PRIMARY KEY REFERENCES accounts(id), issued_by BIGINT NOT NULL REFERENCES accounts(id), reason VARCHAR(500) NOT NULL, severity INTEGER NOT NULL DEFAULT 1, active BOOLEAN NOT NULL DEFAULT TRUE, created_at BIGINT NOT NULL, closed_by BIGINT, closed_at BIGINT);
CREATE INDEX IF NOT EXISTS ix_v23_police_warrants_issued_by ON v23_police_warrants(issued_by);
CREATE INDEX IF NOT EXISTS ix_v23_police_warrants_active ON v23_police_warrants(active);
