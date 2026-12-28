"""Server-authoritative cumulative faction armory with revocable service assets."""
from __future__ import annotations

import time
from sqlalchemy import (
    Column, Integer, String, BigInteger, ForeignKey, UniqueConstraint,
    select, text, inspect,
)
from sqlalchemy.orm import Session
from fastapi import Depends, HTTPException

FACTIONS = {"police", "army", "republican_guard"}
WEAPONS = (
    {"id": "taser", "rank": 1},
    {"id": "pistol_standard", "rank": 2},
    {"id": "smg_advanced", "rank": 4},
    {"id": "m4", "rank": 5},
    {"id": "akm", "rank": 8},
)
SUPPLIES = (
    {"id": "taser_cartridges", "kind": "ammunition", "qty": 6, "seconds": 180, "rank": 1},
    {"id": "pistol_ammo", "kind": "ammunition", "qty": 45, "seconds": 300, "rank": 2},
    {"id": "armor_light_20", "kind": "armor", "qty": 1, "armor_percent": 20, "seconds": 360, "rank": 3},
    {"id": "smg_ammo", "kind": "ammunition", "qty": 90, "seconds": 480, "rank": 4},
    {"id": "m4_ammo", "kind": "ammunition", "qty": 90, "seconds": 600, "rank": 5},
    {"id": "armor_medium_50", "kind": "armor", "qty": 1, "armor_percent": 50, "seconds": 480, "rank": 6},
    {"id": "armor_heavy_100", "kind": "armor", "qty": 1, "armor_percent": 100, "seconds": 720, "rank": 7},
    {"id": "akm_ammo", "kind": "ammunition", "qty": 90, "seconds": 720, "rank": 8},
)


def register_v68_armory(app, deps):
    Base = deps["Base"]
    engine = deps["engine"]
    current_account = deps["current_account"]
    db_dep = deps["db_dep"]
    write_db_dep = deps.get("serialized_write_db_dep", db_dep)
    Membership = deps["FactionMembership"]
    ActionLog = deps["FactionActionLog"]

    class FactionArmoryAsset(Base):
        __tablename__ = "faction_armory_assets"
        __table_args__ = (UniqueConstraint("account_id", "faction_id", "item_id", name="uq_faction_armory_asset"),)
        id = Column(Integer, primary_key=True)
        account_id = Column(Integer, ForeignKey("accounts.id"), nullable=False, index=True)
        faction_id = Column(String(32), nullable=False, index=True)
        item_id = Column(String(48), nullable=False)
        asset_kind = Column(String(20), nullable=False)
        quantity = Column(BigInteger, nullable=False, default=0)
        armor_percent = Column(Integer, nullable=False, default=0)
        issued_at = Column(BigInteger, nullable=False, default=0)

    class FactionArmoryCooldown(Base):
        __tablename__ = "faction_armory_cooldowns"
        __table_args__ = (UniqueConstraint("account_id", "faction_id", "item_id", name="uq_faction_armory_cooldown"),)
        id = Column(Integer, primary_key=True)
        account_id = Column(Integer, ForeignKey("accounts.id"), nullable=False, index=True)
        faction_id = Column(String(32), nullable=False, index=True)
        item_id = Column(String(48), nullable=False)
        ready_at = Column(BigInteger, nullable=False, default=0)

    Base.metadata.create_all(bind=engine)

    def revoke_faction_assets(db: Session, account_id: int, faction_id: str):
        db.query(FactionArmoryAsset).filter_by(account_id=account_id, faction_id=faction_id).delete(synchronize_session=False)
        db.query(FactionArmoryCooldown).filter_by(account_id=account_id, faction_id=faction_id).delete(synchronize_session=False)
        # Faction magazines live in a separate table so personal/store loadouts are untouched.
        bind = db.get_bind()
        if inspect(bind).has_table("v24_faction_loadouts"):
            db.execute(text("DELETE FROM v24_faction_loadouts WHERE account_id=:a AND faction_id=:f"),
                       {"a": account_id, "f": faction_id})
        if inspect(bind).has_table("v24_armor_state"):
            db.execute(text("DELETE FROM v24_armor_state WHERE account_id=:a AND source_kind='faction' AND source_faction_id=:f"),
                       {"a": account_id, "f": faction_id})

    def membership_or_403(db, account_id, lock=False):
        statement = select(Membership).where(Membership.account_id == account_id)
        if lock:
            statement = statement.with_for_update()
        member = db.scalar(statement)
        if not member or member.faction_id not in FACTIONS:
            raise HTTPException(403, "Faction armory is available only to Police, Army and Republican Guard members")
        if not member.on_duty:
            raise HTTPException(403, "Go on duty before using the faction armory")
        return member

    def snapshot(db, account_id, faction_id, rank):
        now = int(time.time())
        assets = db.scalars(select(FactionArmoryAsset).where(
            FactionArmoryAsset.account_id == account_id,
            FactionArmoryAsset.faction_id == faction_id
        ).order_by(FactionArmoryAsset.item_id)).all()
        cooldowns = db.scalars(select(FactionArmoryCooldown).where(
            FactionArmoryCooldown.account_id == account_id,
            FactionArmoryCooldown.faction_id == faction_id
        )).all()
        cd = {x.item_id: x.ready_at for x in cooldowns}
        return {
            "faction": faction_id,
            "rank": rank,
            "assets": [{"item_id": x.item_id, "kind": x.asset_kind, "quantity": x.quantity,
                        "armor_percent": x.armor_percent, "issued_at": x.issued_at} for x in assets],
            "supplies": [{"item_id": x["id"], "unlocked": rank >= x["rank"],
                          "ready": now >= cd.get(x["id"], 0),
                          "ready_at": cd.get(x["id"], 0),
                          "cooldown_remaining": max(0, cd.get(x["id"], 0) - now)} for x in SUPPLIES],
            "weapon_unlocks": [{"item_id": x["id"], "unlocked": rank >= x["rank"],
                               "owned": any(a.item_id == x["id"] for a in assets)} for x in WEAPONS],
            "unlimited_accumulation": True,
            "store_purchases_are_separate": True,
        }

    @app.get("/factions/armory")
    def faction_armory_inventory(account=Depends(current_account), db=Depends(db_dep)):
        member = membership_or_403(db, account.id)
        return snapshot(db, account.id, member.faction_id, member.rank)

    @app.post("/factions/armory/collect-all")
    def faction_armory_collect_all(account=Depends(current_account), db=Depends(write_db_dep)):
        member = membership_or_403(db, account.id, lock=True)
        now = int(time.time())
        granted_weapons = []
        granted_supplies = []
        skipped = []
        # Cumulative unlocks: every weapon from this rank and all earlier ranks is claimable once.
        for weapon in WEAPONS:
            if member.rank < weapon["rank"]:
                continue
            existing = db.scalar(select(FactionArmoryAsset).where(
                FactionArmoryAsset.account_id == account.id,
                FactionArmoryAsset.faction_id == member.faction_id,
                FactionArmoryAsset.item_id == weapon["id"]
            ).with_for_update())
            if existing is None:
                db.add(FactionArmoryAsset(account_id=account.id, faction_id=member.faction_id,
                    item_id=weapon["id"], asset_kind="weapon", quantity=1, issued_at=now))
                granted_weapons.append(weapon["id"])

        # Each supply has its own persistent cooldown. Ready supplies are granted even when others are cooling down.
        for supply in SUPPLIES:
            if member.rank < supply["rank"]:
                continue
            cooldown = db.scalar(select(FactionArmoryCooldown).where(
                FactionArmoryCooldown.account_id == account.id,
                FactionArmoryCooldown.faction_id == member.faction_id,
                FactionArmoryCooldown.item_id == supply["id"]
            ).with_for_update())
            if cooldown is not None and cooldown.ready_at > now:
                skipped.append({"item_id": supply["id"], "ready_at": cooldown.ready_at,
                                "cooldown_remaining": cooldown.ready_at - now})
                continue
            asset = db.scalar(select(FactionArmoryAsset).where(
                FactionArmoryAsset.account_id == account.id,
                FactionArmoryAsset.faction_id == member.faction_id,
                FactionArmoryAsset.item_id == supply["id"]
            ).with_for_update())
            if asset is None:
                asset = FactionArmoryAsset(account_id=account.id, faction_id=member.faction_id,
                    item_id=supply["id"], asset_kind=supply["kind"], quantity=0,
                    armor_percent=supply.get("armor_percent", 0), issued_at=now)
                db.add(asset)
            asset.quantity += supply["qty"]
            asset.issued_at = now
            if cooldown is None:
                cooldown = FactionArmoryCooldown(account_id=account.id, faction_id=member.faction_id,
                    item_id=supply["id"], ready_at=now + supply["seconds"])
                db.add(cooldown)
            else:
                cooldown.ready_at = now + supply["seconds"]
            granted_supplies.append({"item_id": supply["id"], "quantity_added": supply["qty"],
                                     "total_quantity": asset.quantity, "cooldown_seconds": supply["seconds"]})

        if granted_weapons or granted_supplies:
            db.add(ActionLog(account_id=account.id, faction_id=member.faction_id,
                action_key="faction.armory.collect_all",
                details=("weapons=" + ",".join(granted_weapons) + "; supplies=" +
                         ",".join(x["item_id"] for x in granted_supplies))[:500]))
        db.commit()
        return {"success": True, "granted_weapons": granted_weapons,
                "granted_supplies": granted_supplies, "cooling_down": skipped,
                "inventory": snapshot(db, account.id, member.faction_id, member.rank)}

    @app.post("/factions/armory/collect/{item_id}")
    def faction_armory_collect_one(item_id: str, account=Depends(current_account), db=Depends(write_db_dep)):
        member = membership_or_403(db, account.id, lock=True)
        now = int(time.time())
        supply = next((x for x in SUPPLIES if x["id"] == item_id), None)
        if supply is None:
            weapon = next((x for x in WEAPONS if x["id"] == item_id), None)
            if weapon is None or member.rank < weapon["rank"]:
                raise HTTPException(404, "Equipment is not unlocked")
            existing = db.scalar(select(FactionArmoryAsset).where(
                FactionArmoryAsset.account_id == account.id,
                FactionArmoryAsset.faction_id == member.faction_id,
                FactionArmoryAsset.item_id == item_id
            ).with_for_update())
            if existing is not None:
                raise HTTPException(409, "This faction weapon has already been issued")
            db.add(FactionArmoryAsset(account_id=account.id, faction_id=member.faction_id,
                item_id=item_id, asset_kind="weapon", quantity=1, issued_at=now))
            db.add(ActionLog(account_id=account.id, faction_id=member.faction_id,
                action_key="faction.armory.collect_one", details=item_id))
            db.commit()
            return {"success": True, "item_id": item_id, "inventory": snapshot(db, account.id, member.faction_id, member.rank)}
        if member.rank < supply["rank"]:
            raise HTTPException(403, "Equipment is not unlocked at your rank")
        cooldown = db.scalar(select(FactionArmoryCooldown).where(
            FactionArmoryCooldown.account_id == account.id,
            FactionArmoryCooldown.faction_id == member.faction_id,
            FactionArmoryCooldown.item_id == item_id
        ).with_for_update())
        if cooldown is not None and cooldown.ready_at > now:
            raise HTTPException(429, "This equipment is still cooling down",
                headers={"Retry-After": str(cooldown.ready_at - now)})
        asset = db.scalar(select(FactionArmoryAsset).where(
            FactionArmoryAsset.account_id == account.id,
            FactionArmoryAsset.faction_id == member.faction_id,
            FactionArmoryAsset.item_id == item_id
        ).with_for_update())
        if asset is None:
            asset = FactionArmoryAsset(account_id=account.id, faction_id=member.faction_id,
                item_id=item_id, asset_kind=supply["kind"], quantity=0,
                armor_percent=supply.get("armor_percent", 0), issued_at=now)
            db.add(asset)
        asset.quantity += supply["qty"]
        asset.issued_at = now
        if cooldown is None:
            db.add(FactionArmoryCooldown(account_id=account.id, faction_id=member.faction_id,
                item_id=item_id, ready_at=now + supply["seconds"]))
        else:
            cooldown.ready_at = now + supply["seconds"]
        db.add(ActionLog(account_id=account.id, faction_id=member.faction_id,
            action_key="faction.armory.collect_one", details=item_id))
        db.commit()
        return {"success": True, "item_id": item_id, "quantity_added": supply["qty"],
            "inventory": snapshot(db, account.id, member.faction_id, member.rank)}

    return {"FactionArmoryAsset": FactionArmoryAsset,
            "FactionArmoryCooldown": FactionArmoryCooldown,
            "revoke_faction_assets": revoke_faction_assets}
