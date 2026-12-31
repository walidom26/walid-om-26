"""V53 player-owned businesses and employee contracts (server-authoritative)."""
from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Optional

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import Integer, String, DateTime, ForeignKey, UniqueConstraint, select, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, mapped_column


BUSINESS_CATALOG = {
    "corner_cafe": {"name_ar": "مقهى الحي", "price": 28000, "max_employees": 3, "payroll": 450},
    "auto_detail": {"name_ar": "مركز العناية بالسيارات", "price": 42000, "max_employees": 4, "payroll": 650},
    "market_store": {"name_ar": "متجر التموين", "price": 55000, "max_employees": 5, "payroll": 800},
}


PRODUCT_CATALOG = {
    "corner_cafe": {
        "coffee": {"name_ar": "قهوة", "wholesale": 12, "price": 25},
        "sandwich": {"name_ar": "شطيرة", "wholesale": 28, "price": 48},
        "juice": {"name_ar": "عصير طازج", "wholesale": 18, "price": 36},
    },
    "auto_detail": {
        "wash": {"name_ar": "غسيل خارجي", "wholesale": 35, "price": 75},
        "interior": {"name_ar": "تنظيف داخلي", "wholesale": 55, "price": 115},
        "polish": {"name_ar": "تلميع الهيكل", "wholesale": 90, "price": 180},
    },
    "market_store": {
        "water": {"name_ar": "مياه", "wholesale": 5, "price": 12},
        "snack": {"name_ar": "وجبة خفيفة", "wholesale": 14, "price": 28},
        "first_aid": {"name_ar": "حقيبة إسعاف صغيرة", "wholesale": 45, "price": 85},
    },
}


# Fixed downtown plots also used by the Godot storefront builder.
BUSINESS_LOCATIONS = {
    "cafe_01": {"business_key": "corner_cafe", "name_ar": "مقهى الحي — شارع النخيل", "x": 36.0, "z": 36.0},
    "cafe_02": {"business_key": "corner_cafe", "name_ar": "مقهى الحي — الحي الغربي", "x": -36.0, "z": 36.0},
    "cafe_03": {"business_key": "corner_cafe", "name_ar": "مقهى الحي — شارع الحدائق", "x": 36.0, "z": -36.0},
    "detail_01": {"business_key": "auto_detail", "name_ar": "مركز العناية — شارع الورش", "x": -36.0, "z": -36.0},
    "detail_02": {"business_key": "auto_detail", "name_ar": "مركز العناية — الحي الشرقي", "x": 84.0, "z": 12.0},
    "detail_03": {"business_key": "auto_detail", "name_ar": "مركز العناية — الطريق الغربي", "x": -84.0, "z": 12.0},
    "market_01": {"business_key": "market_store", "name_ar": "متجر التموين — الساحة التجارية", "x": 84.0, "z": -12.0},
    "market_02": {"business_key": "market_store", "name_ar": "متجر التموين — الحي الجنوبي", "x": -84.0, "z": -12.0},
    "market_03": {"business_key": "market_store", "name_ar": "متجر التموين — المدخل الشرقي", "x": 108.0, "z": 12.0}
}


class BusinessInviteIn(BaseModel):
    employee_account_id: int = Field(gt=0)


def _migrate_v53_business_schema(engine) -> None:
    """Upgrade V53 to per-server storefront slots while preserving every business and child row."""
    inspector = inspect(engine)
    columns = {column["name"] for column in inspector.get_columns("v53_player_businesses")}
    unique_constraints = inspector.get_unique_constraints("v53_player_businesses")
    unique_indexes = inspector.get_indexes("v53_player_businesses")
    legacy_unique = []
    sqlite_missing_server_id = False
    for item in unique_constraints + unique_indexes:
        names = set(item.get("column_names") or [])
        if names in ({"business_key"}, {"location_key"}):
            legacy_unique.append(names)

    if engine.dialect.name == "sqlite":
        with engine.connect() as connection:
            if "server_id" in columns:
                sqlite_missing_server_id = connection.exec_driver_sql(
                    "SELECT 1 FROM v53_player_businesses WHERE server_id IS NULL OR TRIM(server_id) = '' LIMIT 1"
                ).first() is not None
            for index in connection.exec_driver_sql("PRAGMA index_list('v53_player_businesses')").all():
                if bool(index[2]):
                    index_name = str(index[1]).replace('"', '""')
                    indexed_columns = {
                        row[2] for row in connection.exec_driver_sql(
                            f'PRAGMA index_info("{index_name}")'
                        ).all()
                    }
                    if indexed_columns in ({"business_key"}, {"location_key"}):
                        legacy_unique.append(indexed_columns)
        if "server_id" not in columns or legacy_unique or sqlite_missing_server_id:
            raw = engine.raw_connection()
            cursor = raw.cursor()
            try:
                cursor.execute("PRAGMA foreign_keys=OFF")
                cursor.execute("BEGIN IMMEDIATE")
                cursor.execute("DROP TABLE IF EXISTS v53_player_businesses_new")
                cursor.execute("""
                    CREATE TABLE v53_player_businesses_new (
                        id INTEGER NOT NULL PRIMARY KEY,
                        business_key VARCHAR(32) NOT NULL,
                        owner_account_id INTEGER NOT NULL,
                        name_ar VARCHAR(80) NOT NULL,
                        location_key VARCHAR(48),
                        server_id VARCHAR(40) NOT NULL DEFAULT 'main',
                        balance INTEGER NOT NULL DEFAULT 0,
                        created_at DATETIME NOT NULL,
                        FOREIGN KEY(owner_account_id) REFERENCES accounts(id),
                        UNIQUE(owner_account_id,business_key),
                        UNIQUE(server_id,location_key)
                    )
                """)
                # Older V53 tables predate location_key and server_id. Assign their
                # existing shops to the first real plot of that type on each server,
                # preserving later plots for additional owners instead of leaving
                # every storefront vacant or reading columns that do not exist yet.
                location_expr = "b.location_key" if "location_key" in columns else "NULL"
                server_expr = "COALESCE(NULLIF(TRIM(b.server_id),''),a.server_id,'main')" if "server_id" in columns else "COALESCE(a.server_id,'main')"
                cursor.execute(f"""
                    WITH ranked_businesses AS (
                        SELECT b.id,b.business_key,b.owner_account_id,b.name_ar,
                               {location_expr} AS old_location_key,
                               {server_expr} AS resolved_server_id,
                               b.balance,b.created_at,
                               ROW_NUMBER() OVER (
                                   PARTITION BY {server_expr},b.business_key ORDER BY b.id
                               ) AS business_slot
                        FROM v53_player_businesses b
                        LEFT JOIN accounts a ON a.id=b.owner_account_id
                    )
                    INSERT INTO v53_player_businesses_new
                        (id,business_key,owner_account_id,name_ar,location_key,server_id,balance,created_at)
                    SELECT id,business_key,owner_account_id,name_ar,
                           COALESCE(old_location_key,
                             CASE business_key
                               WHEN 'corner_cafe' THEN CASE business_slot WHEN 1 THEN 'cafe_01' WHEN 2 THEN 'cafe_02' WHEN 3 THEN 'cafe_03' END
                               WHEN 'auto_detail' THEN CASE business_slot WHEN 1 THEN 'detail_01' WHEN 2 THEN 'detail_02' WHEN 3 THEN 'detail_03' END
                               WHEN 'market_store' THEN CASE business_slot WHEN 1 THEN 'market_01' WHEN 2 THEN 'market_02' WHEN 3 THEN 'market_03' END
                             END),
                           resolved_server_id,balance,created_at
                    FROM ranked_businesses
                """)
                cursor.execute("DROP TABLE v53_player_businesses")
                cursor.execute("ALTER TABLE v53_player_businesses_new RENAME TO v53_player_businesses")
                raw.commit()
                cursor.execute("PRAGMA foreign_keys=ON")
                violations = cursor.execute("PRAGMA foreign_key_check").fetchall()
                if violations:
                    raise RuntimeError(f"V53 storefront migration broke foreign keys: {violations!r}")
            except Exception:
                raw.rollback()
                raise
            finally:
                cursor.close()
                raw.close()
    elif engine.dialect.name == "postgresql":
        with engine.begin() as connection:
            if "server_id" not in columns:
                connection.exec_driver_sql(
                    "ALTER TABLE v53_player_businesses ADD COLUMN server_id VARCHAR(40) NOT NULL DEFAULT 'main'"
                )
            connection.exec_driver_sql("""
                UPDATE v53_player_businesses b
                SET server_id=COALESCE(a.server_id,'main')
                FROM accounts a WHERE a.id=b.owner_account_id
            """)
            for item in unique_constraints:
                names = set(item.get("column_names") or [])
                if names in ({"business_key"}, {"location_key"}) and item.get("name"):
                    quoted = engine.dialect.identifier_preparer.quote(item["name"])
                    connection.exec_driver_sql(
                        f"ALTER TABLE v53_player_businesses DROP CONSTRAINT IF EXISTS {quoted}"
                    )
            for item in unique_indexes:
                names = set(item.get("column_names") or [])
                if names in ({"business_key"}, {"location_key"}) and item.get("name"):
                    quoted = engine.dialect.identifier_preparer.quote(item["name"])
                    connection.exec_driver_sql(f"DROP INDEX IF EXISTS {quoted}")

    with engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_v53_owner_business_type "
            "ON v53_player_businesses (owner_account_id,business_key)"
        )
        connection.exec_driver_sql(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_v53_business_location_per_server "
            "ON v53_player_businesses (server_id,location_key)"
        )
        connection.exec_driver_sql(
            "CREATE INDEX IF NOT EXISTS ix_v53_player_businesses_business_key "
            "ON v53_player_businesses (business_key)"
        )
        connection.exec_driver_sql(
            "CREATE INDEX IF NOT EXISTS ix_v53_player_businesses_owner_account_id "
            "ON v53_player_businesses (owner_account_id)"
        )

def register_v53_businesses(app, Base, engine, current_account, db_dep, Profile, Account, WalletTransaction, live_world):
    class PlayerBusiness(Base):
        __tablename__ = "v53_player_businesses"
        __table_args__ = (
            UniqueConstraint("owner_account_id", "business_key", name="uq_v53_owner_business_type"),
            UniqueConstraint("server_id", "location_key", name="uq_v53_business_location_per_server"),
        )
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        business_key: Mapped[str] = mapped_column(String(32), index=True)
        owner_account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        name_ar: Mapped[str] = mapped_column(String(80))
        location_key: Mapped[Optional[str]] = mapped_column(String(48), nullable=True)
        server_id: Mapped[str] = mapped_column(String(40), default="main", index=True)
        balance: Mapped[int] = mapped_column(Integer, default=0)
        created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    class BusinessEmployee(Base):
        __tablename__ = "v53_business_employees"
        __table_args__ = (UniqueConstraint("employee_account_id", name="uq_v53_employee_account"),)
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        business_id: Mapped[int] = mapped_column(ForeignKey("v53_player_businesses.id"), index=True)
        employee_account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        status: Mapped[str] = mapped_column(String(16), default="pending")
        invited_at: Mapped[int] = mapped_column(Integer, default=0)
        accepted_at: Mapped[int] = mapped_column(Integer, default=0)

    class BusinessInventory(Base):
        __tablename__ = "v53_business_inventory"
        __table_args__ = (UniqueConstraint("business_id", "product_key", name="uq_v53_business_product"),)
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        business_id: Mapped[int] = mapped_column(ForeignKey("v53_player_businesses.id"), index=True)
        product_key: Mapped[str] = mapped_column(String(32))
        quantity: Mapped[int] = mapped_column(Integer, default=0)

    class BusinessSale(Base):
        __tablename__ = "v53_business_sales"
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        business_id: Mapped[int] = mapped_column(ForeignKey("v53_player_businesses.id"), index=True)
        buyer_account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        product_key: Mapped[str] = mapped_column(String(32))
        quantity: Mapped[int] = mapped_column(Integer)
        unit_price: Mapped[int] = mapped_column(Integer)
        total: Mapped[int] = mapped_column(Integer)
        created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    class BusinessLedger(Base):
        __tablename__ = "v53_business_ledger"
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        business_id: Mapped[int] = mapped_column(ForeignKey("v53_player_businesses.id"), index=True)
        actor_account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        entry_type: Mapped[str] = mapped_column(String(20))
        amount: Mapped[int] = mapped_column(Integer)
        note: Mapped[str] = mapped_column(String(180), default="")
        created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    Base.metadata.create_all(engine, tables=[
        PlayerBusiness.__table__, BusinessEmployee.__table__, BusinessLedger.__table__,
        BusinessInventory.__table__, BusinessSale.__table__
    ])
    # Expose typed models to later server-authoritative economy integrations.
    app.state.v53_business_models = {
        "PlayerBusiness": PlayerBusiness, "BusinessLedger": BusinessLedger,
    }

    # create_all does not add columns or change old uniqueness constraints.
    _migrate_v53_business_schema(engine)
    with engine.begin() as connection:
        existing = connection.execute(text(
            "SELECT id,business_key,server_id FROM v53_player_businesses "
            "WHERE location_key IS NULL ORDER BY id"
        )).all()
        occupied = {
            (row[0], row[1]) for row in connection.execute(text(
                "SELECT server_id,location_key FROM v53_player_businesses WHERE location_key IS NOT NULL"
            )).all()
        }
        for business_id,business_key,server_id in existing:
            available = next((
                key for key,value in BUSINESS_LOCATIONS.items()
                if value["business_key"] == business_key and (server_id,key) not in occupied
            ), None)
            if available is not None:
                connection.execute(text(
                    "UPDATE v53_player_businesses SET location_key=:location_key WHERE id=:business_id"
                ), {"location_key":available,"business_id":business_id})
                occupied.add((server_id,available))

    def business_for_server(db, business_id, server_id, lock=False):
        query = select(PlayerBusiness).join(Account, Account.id == PlayerBusiness.owner_account_id).where(
            PlayerBusiness.id == business_id, PlayerBusiness.server_id == server_id, Account.server_id == server_id
        )
        if lock: query = query.with_for_update()
        row = db.scalar(query)
        if not row: raise HTTPException(404, "Business not found on this server")
        return row

    def business_payload(row, db, server_id):
        staff = db.scalars(select(BusinessEmployee).join(Account, Account.id == BusinessEmployee.employee_account_id).where(
            BusinessEmployee.business_id == row.id,
            BusinessEmployee.status == "active",
            Account.server_id == server_id
        )).all()
        location = BUSINESS_LOCATIONS.get(row.location_key or "", {})
        return {
            "id": row.id, "business_key": row.business_key, "name_ar": row.name_ar,
            "location": {"key": row.location_key, "name_ar": location.get("name_ar", "موقع غير محدد"),
                         "x": location.get("x"), "z": location.get("z")},
            "balance": row.balance, "owner_account_id": row.owner_account_id,
            "employees": [{"account_id": x.employee_account_id, "status": x.status} for x in staff],
            "max_employees": BUSINESS_CATALOG[row.business_key]["max_employees"],
            "payroll_per_employee": BUSINESS_CATALOG[row.business_key]["payroll"]
        }

    @app.get("/v53/businesses/catalog")
    def v53_business_catalog():
        return [{"id": key, **value} for key, value in BUSINESS_CATALOG.items()]

    @app.get("/v53/businesses/public")
    def v53_public_businesses(account=Depends(current_account), db=Depends(db_dep)):
        rows = db.scalars(select(PlayerBusiness).join(Account, Account.id == PlayerBusiness.owner_account_id).where(
            Account.server_id == account.server_id, PlayerBusiness.server_id == account.server_id
        ).order_by(PlayerBusiness.id.asc())).all()
        result = []
        for business in rows:
            stock_rows = db.scalars(select(BusinessInventory).where(
                BusinessInventory.business_id == business.id
            )).all()
            catalog = PRODUCT_CATALOG[business.business_key]
            result.append({
                "id": business.id, "business_key": business.business_key,
                "name_ar": business.name_ar, "is_owner": business.owner_account_id == account.id,
                "location": {"key": business.location_key,
                             "name_ar": BUSINESS_LOCATIONS.get(business.location_key or "", {}).get("name_ar", "موقع غير محدد"),
                             "x": BUSINESS_LOCATIONS.get(business.location_key or "", {}).get("x"),
                             "z": BUSINESS_LOCATIONS.get(business.location_key or "", {}).get("z")},
                "products": [
                    {"product_key": key, "name_ar": item["name_ar"],
                     "quantity": {**{stock.product_key: stock.quantity for stock in stock_rows}}.get(key, 0),
                     "unit_price": item["price"]}
                    for key, item in catalog.items()
                ]
            })
        return {"businesses": result}

    @app.get("/v53/businesses/locations")
    def v53_business_locations(account=Depends(current_account), db=Depends(db_dep)):
        occupied_rows = db.scalars(select(PlayerBusiness).join(Account, Account.id == PlayerBusiness.owner_account_id).where(
            Account.server_id == account.server_id, PlayerBusiness.server_id == account.server_id
        )).all()
        occupied_by_key = {row.location_key: row for row in occupied_rows if row.location_key}
        result = []
        for location_key, location in BUSINESS_LOCATIONS.items():
            business = occupied_by_key.get(location_key)
            catalog = BUSINESS_CATALOG[location["business_key"]]
            result.append({
                "location_key": location_key,
                "business_key": location["business_key"],
                "name_ar": location["name_ar"],
                "x": location["x"], "z": location["z"],
                "price": catalog["price"],
                "occupied": business is not None,
                "owned_by_you": business is not None and business.owner_account_id == account.id,
                "business_id": business.id if business is not None and business.owner_account_id == account.id else None
            })
        return {"locations": result}
    @app.get("/v53/businesses/mine")
    def v53_my_business(account=Depends(current_account), db=Depends(db_dep)):
        rows = db.scalars(select(PlayerBusiness).where(PlayerBusiness.owner_account_id == account.id,
            PlayerBusiness.server_id == account.server_id)).all()
        employed = db.scalars(select(BusinessEmployee).join(
            PlayerBusiness, PlayerBusiness.id == BusinessEmployee.business_id
        ).join(Account, Account.id == PlayerBusiness.owner_account_id).where(
            BusinessEmployee.employee_account_id == account.id,
            BusinessEmployee.status.in_(["pending", "active"]),
            Account.server_id == account.server_id
        )).all()
        return {
            "owned": [business_payload(row, db, account.server_id) for row in rows],
            "employment": [{"business_id": x.business_id, "status": x.status} for x in employed]
        }

    @app.post("/v53/businesses/buy")
    def v53_buy_business(data: dict, account=Depends(current_account), db=Depends(db_dep)):
        key = str(data.get("business_key", ""))
        item = BUSINESS_CATALOG.get(key)
        if not item:
            raise HTTPException(404, "Business type not found")
        if db.scalar(select(PlayerBusiness).where(
            PlayerBusiness.owner_account_id == account.id,
            PlayerBusiness.business_key == key
        )):
            raise HTTPException(409, "This business type is already owned by your account")
        requested_location = str(data.get("location_key", "")).strip()
        valid_locations = {
            location_key for location_key, location in BUSINESS_LOCATIONS.items()
            if location["business_key"] == key
        }
        if requested_location and requested_location not in valid_locations:
            raise HTTPException(400, "Location does not belong to this business type")
        selected_location = requested_location
        if not selected_location:
            for candidate in sorted(valid_locations):
                occupied_location = db.scalar(select(PlayerBusiness.id).where(
                    PlayerBusiness.server_id == account.server_id, PlayerBusiness.location_key == candidate
                ))
                if not occupied_location:
                    selected_location = candidate
                    break
        if not selected_location:
            raise HTTPException(409, "No vacant storefront is available for this business type")
        if db.scalar(select(PlayerBusiness.id).where(PlayerBusiness.server_id == account.server_id, PlayerBusiness.location_key == selected_location)):
            raise HTTPException(409, "This storefront is already occupied")
        profile = db.scalar(select(Profile).where(Profile.account_id == account.id).with_for_update())
        if not profile:
            raise HTTPException(404, "Profile missing")
        if profile.bank < item["price"]:
            raise HTTPException(400, "Insufficient bank balance")
        profile.bank -= item["price"]
        row = PlayerBusiness(business_key=key, owner_account_id=account.id,
                             name_ar=item["name_ar"], location_key=selected_location, server_id=account.server_id, balance=0)
        db.add(row)
        db.add(WalletTransaction(account_id=account.id, amount=-item["price"],
                                 kind="business_buy", reason="V53:" + key))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "Business was purchased by another player")
        db.refresh(row)
        return {"success": True, "business": business_payload(row, db, account.server_id), "bank": profile.bank}

    @app.post("/v53/businesses/{business_id}/employees/invite")
    def v53_invite_employee(business_id: int, data: BusinessInviteIn,
                            account=Depends(current_account), db=Depends(db_dep)):
        business = business_for_server(db, business_id, account.server_id)
        if not business:
            raise HTTPException(404, "Business not found")
        if business.owner_account_id != account.id:
            raise HTTPException(403, "Only the business owner can invite staff")
        if data.employee_account_id == account.id:
            raise HTTPException(400, "Owner cannot hire themselves")
        employee_account = db.get(Account, data.employee_account_id)
        if not employee_account or employee_account.server_id != account.server_id:
            raise HTTPException(404, "Player not found on this server")
        cap = BUSINESS_CATALOG[business.business_key]["max_employees"]
        active_count = len(db.scalars(select(BusinessEmployee.id).where(
            BusinessEmployee.business_id == business_id,
            BusinessEmployee.status.in_(["pending", "active"])
        )).all())
        if active_count >= cap:
            raise HTTPException(409, "Business employee capacity reached")
        if db.scalar(select(BusinessEmployee).where(
            BusinessEmployee.employee_account_id == data.employee_account_id,
            BusinessEmployee.status.in_(["pending", "active"])
        )):
            raise HTTPException(409, "Player already has a pending or active employment")
        # The employee account has a unique row for its employment history.
        # Reuse a previously ended row when the player is rehired.
        invite = db.scalar(select(BusinessEmployee).where(
            BusinessEmployee.employee_account_id == data.employee_account_id
        ).with_for_update())
        if invite:
            if invite.status in ("pending", "active"):
                raise HTTPException(409, "Player already has a pending or active employment")
            invite.business_id = business_id
            invite.status = "pending"
            invite.invited_at = int(time.time())
            invite.accepted_at = 0
        else:
            invite = BusinessEmployee(business_id=business_id,
                                      employee_account_id=data.employee_account_id,
                                      status="pending", invited_at=int(time.time()))
            db.add(invite)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "Employment invitation already exists")
        db.refresh(invite)
        return {"success": True, "invitation_id": invite.id, "status": invite.status}

    @app.post("/v53/businesses/invitations/{invitation_id}/accept")
    def v53_accept_invite(invitation_id: int, account=Depends(current_account), db=Depends(db_dep)):
        invite = db.get(BusinessEmployee, invitation_id)
        if not invite or invite.employee_account_id != account.id:
            raise HTTPException(404, "Invitation not found")
        business_for_server(db, invite.business_id, account.server_id)
        if invite.employee_account_id != account.id:
            raise HTTPException(404, "Invitation not found")
        if invite.status != "pending":
            raise HTTPException(409, "Invitation is no longer pending")
        invite.status = "active"
        invite.accepted_at = int(time.time())
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "Player already has another employment")
        return {"success": True, "business_id": invite.business_id, "status": "active"}

    @app.delete("/v53/businesses/{business_id}/employees/{employee_account_id}")
    def v53_remove_employee(business_id: int, employee_account_id: int,
                            account=Depends(current_account), db=Depends(db_dep)):
        business = business_for_server(db, business_id, account.server_id)
        if not business:
            raise HTTPException(404, "Business not found")
        if business.owner_account_id != account.id:
            raise HTTPException(403, "Only the owner can manage staff")
        employee = db.scalar(select(BusinessEmployee).join(
            Account, Account.id == BusinessEmployee.employee_account_id
        ).where(
            BusinessEmployee.business_id == business_id,
            BusinessEmployee.employee_account_id == employee_account_id,
            BusinessEmployee.status.in_(["pending", "active"]),
            Account.server_id == account.server_id
        ))
        if not employee:
            raise HTTPException(404, "Employee not found")
        employee.status = "ended"
        db.commit()
        return {"success": True, "status": "ended"}

    @app.post("/v53/businesses/{business_id}/deposit")
    def v53_deposit(business_id: int, data: dict, account=Depends(current_account), db=Depends(db_dep)):
        amount = data.get("amount")
        if not isinstance(amount, int) or amount <= 0 or amount > 1000000:
            raise HTTPException(400, "Invalid deposit amount")
        business = business_for_server(db, business_id, account.server_id)
        if not business:
            raise HTTPException(404, "Business not found")
        if business.owner_account_id != account.id:
            raise HTTPException(403, "Only the owner can fund the business")
        profile = db.scalar(select(Profile).where(Profile.account_id == account.id).with_for_update())
        if profile.bank < amount:
            raise HTTPException(400, "Insufficient bank balance")
        profile.bank -= amount
        business.balance += amount
        db.add(WalletTransaction(account_id=account.id, amount=-amount,
                                 kind="business_deposit", reason=f"V53:business:{business_id}"))
        db.add(BusinessLedger(business_id=business_id, actor_account_id=account.id,
                              entry_type="deposit", amount=amount, note="Owner bank deposit"))
        db.commit()
        return {"success": True, "business_balance": business.balance, "bank": profile.bank}

    @app.post("/v53/businesses/{business_id}/payroll")
    def v53_payroll(business_id: int, account=Depends(current_account), db=Depends(db_dep)):
        business = business_for_server(db, business_id, account.server_id)
        if not business:
            raise HTTPException(404, "Business not found")
        if business.owner_account_id != account.id:
            raise HTTPException(403, "Only the owner can run payroll")
        employees = db.scalars(select(BusinessEmployee).join(Account, Account.id == BusinessEmployee.employee_account_id).where(
            BusinessEmployee.business_id == business_id,
            BusinessEmployee.status == "active",
            Account.server_id == account.server_id
        ).with_for_update()).all()
        if not employees:
            raise HTTPException(409, "No active employees")
        rate = BUSINESS_CATALOG[business.business_key]["payroll"]
        total = rate * len(employees)
        if business.balance < total:
            raise HTTPException(400, "Insufficient business funds for payroll")
        now = int(time.time())
        # Each active employee may receive payroll at most once per 20 hours.
        recent = db.scalars(select(BusinessLedger).where(
            BusinessLedger.business_id == business_id,
            BusinessLedger.entry_type == "payroll",
            BusinessLedger.created_at >= datetime.fromtimestamp(now - 20 * 3600, timezone.utc)
        )).all()
        if recent:
            raise HTTPException(409, "Payroll was already processed recently")
        # Resolve and lock every employee wallet before mutating any balance.
        # Missing profiles abort the whole payroll; never charge the business and skip a worker.
        employee_profiles = []
        for employee in employees:
            profile = db.scalar(select(Profile).where(
                Profile.account_id == employee.employee_account_id
            ).with_for_update())
            if not profile:
                raise HTTPException(409, "An active employee profile is missing")
            employee_profiles.append((employee, profile))
        business.balance -= total
        for employee, profile in employee_profiles:
            profile.cash += rate
            db.add(WalletTransaction(account_id=employee.employee_account_id, amount=rate,
                                     kind="business_payroll", reason=f"V53:business:{business_id}"))
        db.add(BusinessLedger(business_id=business_id, actor_account_id=account.id,
                              entry_type="payroll", amount=total, note=f"{len(employees)} employees"))
        db.commit()
        return {"success": True, "paid_employees": len(employees), "total_paid": total,
                "business_balance": business.balance}

    @app.get("/v53/businesses/{business_id}/inventory")
    def v53_business_inventory(business_id: int, account=Depends(current_account), db=Depends(db_dep)):
        business = business_for_server(db, business_id, account.server_id)
        if not business:
            raise HTTPException(404, "Business not found")
        if business.owner_account_id != account.id:
            raise HTTPException(403, "Only the owner can view wholesale inventory")
        rows = db.scalars(select(BusinessInventory).where(BusinessInventory.business_id == business_id)).all()
        products = PRODUCT_CATALOG[business.business_key]
        stock_by_key = {row.product_key: row.quantity for row in rows}
        return {"business_id": business_id, "items": [
            {"product_key": key, "name_ar": item["name_ar"],
             "quantity": stock_by_key.get(key, 0), "unit_price": item["price"],
             "wholesale_cost": item["wholesale"]}
            for key, item in products.items()
        ]}

    @app.post("/v53/businesses/{business_id}/restock")
    def v53_business_restock(business_id: int, data: dict, account=Depends(current_account), db=Depends(db_dep)):
        product_key = str(data.get("product_key", ""))
        quantity = data.get("quantity")
        if not isinstance(quantity, int) or isinstance(quantity, bool) or not 1 <= quantity <= 100:
            raise HTTPException(400, "Quantity must be between 1 and 100")
        business = business_for_server(db, business_id, account.server_id, lock=True)
        if not business:
            raise HTTPException(404, "Business not found")
        if business.owner_account_id != account.id:
            raise HTTPException(403, "Only the owner can restock")
        product = PRODUCT_CATALOG[business.business_key].get(product_key)
        if not product:
            raise HTTPException(404, "Product not sold by this business")
        cost = product["wholesale"] * quantity
        if business.balance < cost:
            raise HTTPException(400, "Insufficient business funds for stock")
        stock = db.scalar(select(BusinessInventory).where(
            BusinessInventory.business_id == business_id,
            BusinessInventory.product_key == product_key
        ).with_for_update())
        if not stock:
            stock = BusinessInventory(business_id=business_id, product_key=product_key, quantity=0)
            db.add(stock)
        stock.quantity += quantity
        business.balance -= cost
        db.add(BusinessLedger(business_id=business_id, actor_account_id=account.id,
                              entry_type="restock", amount=-cost,
                              note=f"{product_key} x{quantity}"))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "Stock changed concurrently; retry the restock")
        return {"success": True, "product_key": product_key, "quantity": stock.quantity,
                "restocked": quantity, "cost": cost, "business_balance": business.balance}

    @app.post("/v53/businesses/{business_id}/purchase")
    def v53_business_purchase(business_id: int, data: dict, account=Depends(current_account), db=Depends(db_dep)):
        product_key = str(data.get("product_key", ""))
        quantity = data.get("quantity", 1)
        if not isinstance(quantity, int) or isinstance(quantity, bool) or not 1 <= quantity <= 10:
            raise HTTPException(400, "Purchase quantity must be between 1 and 10")
        business = db.scalar(select(PlayerBusiness).join(Account, Account.id == PlayerBusiness.owner_account_id).where(
            PlayerBusiness.id == business_id, PlayerBusiness.server_id == account.server_id,
            Account.server_id == account.server_id
        ).with_for_update())
        if not business:
            raise HTTPException(404, "Business not found")
        if business.owner_account_id == account.id:
            raise HTTPException(400, "Owners cannot purchase from their own business")
        product = PRODUCT_CATALOG[business.business_key].get(product_key)
        if not product:
            raise HTTPException(404, "Product not sold by this business")
        # Buying from a business is a physical storefront interaction. The
        # authenticated live session must be inside this business's public floor;
        # an API caller cannot submit an interior ID or buy remotely.
        session = live_world.by_account.get(account.id)
        if not session:
            raise HTTPException(409, "ادخل صالة المتجر قبل شراء المنتجات")
        room, ws = session
        entry = live_world.rooms.get(room, {}).get(account.id)
        expected_server = str(getattr(account, "server_id", "main") or "main")
        if str(room).split(":", 1)[0] != expected_server or not entry or entry.get("ws") is not ws:
            raise HTTPException(409, "جلسة العالم غير صالحة لإتمام الشراء")
        if (
            str(entry.get("interior_id") or "") != f"business:{business_id}"
            or int(entry.get("business_id", 0) or 0) != business_id
            or int(entry.get("interior_floor", 0)) != 0
            or not isinstance(entry.get("state"), dict)
        ):
            raise HTTPException(403, "يجب أن تكون داخل صالة الزبائن لهذا المتجر لإتمام الشراء")
        stock = db.scalar(select(BusinessInventory).where(
            BusinessInventory.business_id == business_id,
            BusinessInventory.product_key == product_key
        ).with_for_update())
        if not stock or stock.quantity < quantity:
            raise HTTPException(409, "Insufficient stock")
        buyer = db.scalar(select(Profile).where(Profile.account_id == account.id).with_for_update())
        if not buyer:
            raise HTTPException(404, "Buyer profile missing")
        total = product["price"] * quantity
        if buyer.cash < total:
            raise HTTPException(400, "Insufficient cash")
        buyer.cash -= total
        stock.quantity -= quantity
        business.balance += total
        db.add(WalletTransaction(account_id=account.id, amount=-total,
                                 kind="business_purchase", reason=f"V53:business:{business_id}:{product_key}"))
        db.add(BusinessLedger(business_id=business_id, actor_account_id=account.id,
                              entry_type="sale", amount=total, note=f"{product_key} x{quantity}"))
        sale = BusinessSale(business_id=business_id, buyer_account_id=account.id,
                            product_key=product_key, quantity=quantity,
                            unit_price=product["price"], total=total)
        db.add(sale)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "Purchase could not be completed; retry")
        return {"success": True, "sale_id": sale.id, "product_key": product_key,
                "quantity": quantity, "unit_price": product["price"], "total": total,
                "buyer_cash": buyer.cash, "business_balance": business.balance,
                "remaining_stock": stock.quantity}

    @app.get("/v53/businesses/{business_id}/sales")
    def v53_business_sales(business_id: int, limit: int = 50,
                           account=Depends(current_account), db=Depends(db_dep)):
        business = business_for_server(db, business_id, account.server_id)
        if not business:
            raise HTTPException(404, "Business not found")
        if business.owner_account_id != account.id:
            raise HTTPException(403, "Only the owner can view business sales")
        rows = db.scalars(select(BusinessSale).join(
            Account, Account.id == BusinessSale.buyer_account_id
        ).where(
            BusinessSale.business_id == business_id,
            Account.server_id == account.server_id
        ).order_by(BusinessSale.id.desc()).limit(max(1, min(limit, 100)))).all()
        return {"business_id": business_id, "sales": [
            {"sale_id": row.id, "buyer_account_id": row.buyer_account_id,
             "product_key": row.product_key, "quantity": row.quantity,
             "unit_price": row.unit_price, "total": row.total,
             "created_at": row.created_at.isoformat() if row.created_at else None}
            for row in rows
        ]}
