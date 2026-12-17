"""WISE CITY RP backend starter: persistent accounts, profiles, wallet and admin audit."""
from __future__ import annotations
import asyncio, os, secrets, hashlib, hmac, base64, json, time, math, threading, ipaddress
from collections import deque
from datetime import datetime, timezone
from typing import Optional
from fastapi import FastAPI, Depends, HTTPException, Header, WebSocket, WebSocketDisconnect, Query
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, String, Integer, Float, DateTime, ForeignKey, Text, select, UniqueConstraint, or_, update, text, func, inspect, event
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker, Session, with_loader_criteria
from sqlalchemy.exc import IntegrityError
from .server_directory import public_directory
from .cluster_registry import ClusterRegistry

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./wise_city_dev.db").strip()
APP_ENV = os.getenv("APP_ENV", "development").strip().lower()
if APP_ENV == "production" and not DATABASE_URL.lower().startswith(("postgresql://", "postgresql+psycopg://")):
    raise RuntimeError("Production requires PostgreSQL DATABASE_URL; SQLite is development-only")
_configured_jwt_secret = os.getenv("JWT_SECRET", "").strip()
if APP_ENV == "production" and len(_configured_jwt_secret) < 32:
    raise RuntimeError("Production requires JWT_SECRET with at least 32 characters")
JWT_SECRET = _configured_jwt_secret or secrets.token_urlsafe(48)  # development-only fallback; production is fail-closed
TOKEN_TTL = int(os.getenv("TOKEN_TTL_SECONDS", "86400"))
if DATABASE_URL.startswith("sqlite"):
    connect_args = {"check_same_thread": False, "timeout": float(os.getenv("SQLITE_BUSY_TIMEOUT_SECONDS", "30"))}
    engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)
else:
    pool_size = max(5, min(64, int(os.getenv("DB_POOL_SIZE", "20"))))
    max_overflow = max(0, min(128, int(os.getenv("DB_MAX_OVERFLOW", "20"))))
    pool_timeout = max(2, min(60, int(os.getenv("DB_POOL_TIMEOUT_SECONDS", "10"))))
    engine = create_engine(DATABASE_URL, pool_size=pool_size, max_overflow=max_overflow, pool_timeout=pool_timeout, pool_recycle=1800, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

class Base(DeclarativeBase): pass
class UserAccount(Base):
    __tablename__ = "user_accounts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(256))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class Account(Base):
    __tablename__ = "accounts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(254), index=True)
    password_hash: Mapped[str] = mapped_column(String(256))
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("user_accounts.id"), nullable=True)
    server_id: Mapped[str] = mapped_column(String(40), default="main", nullable=False)
    role: Mapped[str] = mapped_column(String(24), default="player")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
class Profile(Base):
    __tablename__ = "profiles"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(24))
    level: Mapped[int] = mapped_column(Integer, default=1)
    xp: Mapped[int] = mapped_column(Integer, default=0)
    cash: Mapped[int] = mapped_column(Integer, default=2500)
    bank: Mapped[int] = mapped_column(Integer, default=10000)
    faction: Mapped[str] = mapped_column(String(32), default="Civilian")
    job: Mapped[str] = mapped_column(String(32), default="Unemployed")
    wanted: Mapped[int] = mapped_column(Integer, default=0)
    jail_until: Mapped[int] = mapped_column(Integer, default=0)
    last_x: Mapped[float] = mapped_column(default=0.0)
    last_y: Mapped[float] = mapped_column(default=0.15)
    last_z: Mapped[float] = mapped_column(default=8.0)
class WalletTransaction(Base):
    __tablename__ = "wallet_transactions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    amount: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(24))
    reason: Mapped[str] = mapped_column(String(180))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
class AdminAudit(Base):
    __tablename__ = "admin_audit"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    actor_account_id: Mapped[int] = mapped_column(Integer, index=True)
    target_account_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    action: Mapped[str] = mapped_column(String(32))
    reason: Mapped[str] = mapped_column(String(300))
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class PlayerState(Base):
    __tablename__ = "player_states"
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    x: Mapped[float] = mapped_column(default=0.0)
    y: Mapped[float] = mapped_column(default=0.15)
    z: Mapped[float] = mapped_column(default=8.0)
    heading: Mapped[float] = mapped_column(default=0.0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class OwnedVehicle(Base):
    __tablename__ = "owned_vehicles"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    model_id: Mapped[str] = mapped_column(String(48))
    display_name: Mapped[str] = mapped_column(String(80))
    plate: Mapped[str] = mapped_column(String(16), unique=True, index=True)
    color: Mapped[str] = mapped_column(String(24), default="#20252b")
    health: Mapped[int] = mapped_column(Integer, default=1000)
    fuel: Mapped[float] = mapped_column(Float, default=100.0)
    odometer: Mapped[float] = mapped_column(Float, default=0.0)
    stored: Mapped[bool] = mapped_column(default=True)
    locked: Mapped[bool] = mapped_column(default=True)
    wheel_style: Mapped[str] = mapped_column(String(32), default="standard")
    engine_level: Mapped[int] = mapped_column(Integer, default=0)
    brakes_level: Mapped[int] = mapped_column(Integer, default=0)
    suspension_level: Mapped[int] = mapped_column(Integer, default=0)
    performance_level: Mapped[int] = mapped_column(Integer, default=0)
    extras_json: Mapped[str] = mapped_column(Text, default="[]")
    insurance_until: Mapped[int] = mapped_column(Integer, default=0)
    world_x: Mapped[float] = mapped_column(Float, default=4.0)
    world_y: Mapped[float] = mapped_column(Float, default=0.55)
    world_z: Mapped[float] = mapped_column(Float, default=1.0)
    world_heading: Mapped[float] = mapped_column(Float, default=0.0)
    lease_token: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    lease_until: Mapped[int] = mapped_column(Integer, default=0)
    last_state_at: Mapped[int] = mapped_column(Integer, default=0)
    last_reported_speed: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class VehicleSaleOffer(Base):
    __tablename__ = "vehicle_sale_offers"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("owned_vehicles.id"), index=True)
    seller_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    buyer_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    price: Mapped[int] = mapped_column(Integer)
    seller_confirmed: Mapped[bool] = mapped_column(default=False)
    buyer_confirmed: Mapped[bool] = mapped_column(default=False)
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    expires_at: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class FactionVehicleLease(Base):
    __tablename__ = "faction_vehicle_leases"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    faction_id: Mapped[str] = mapped_column(String(32), index=True)
    model_id: Mapped[str] = mapped_column(String(48))
    lease_token: Mapped[str] = mapped_column(String(64), unique=True)
    active: Mapped[bool] = mapped_column(default=True, index=True)
    expires_at: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class OwnedProperty(Base):
    __tablename__ = "owned_properties"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    property_key: Mapped[str] = mapped_column(String(48), index=True)
    display_name: Mapped[str] = mapped_column(String(100))
    storage_json: Mapped[str] = mapped_column(Text, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class SupportTicket(Base):
    __tablename__ = "support_tickets"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    subject: Mapped[str] = mapped_column(String(100))
    message: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="open")
    assigned_admin_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class TicketMessage(Base):
    __tablename__ = "ticket_messages"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("support_tickets.id"), index=True)
    author_account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    author_role: Mapped[str] = mapped_column(String(24), default="player")
    message: Mapped[str] = mapped_column(String(2000))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class Punishment(Base):
    __tablename__ = "punishments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    target_account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    actor_account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    action: Mapped[str] = mapped_column(String(20))
    reason: Mapped[str] = mapped_column(String(300))
    expires_at: Mapped[int] = mapped_column(Integer, default=0)
    active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class PlayerItem(Base):
    __tablename__ = "player_inventory"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    item_id: Mapped[str] = mapped_column(String(40))
    quantity: Mapped[int] = mapped_column(Integer, default=1)

class JobRun(Base):
    __tablename__ = "job_runs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    job_id: Mapped[str] = mapped_column(String(32))
    started_at: Mapped[int] = mapped_column(Integer)
    completed_at: Mapped[int] = mapped_column(Integer, default=0)
    reward: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(16), default="active")

class FactionApplication(Base):
    __tablename__ = "faction_applications"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    faction_id: Mapped[str] = mapped_column(String(32))
    note: Mapped[str] = mapped_column(String(500), default="")
    status: Mapped[str] = mapped_column(String(16), default="pending")
    reviewed_by: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sender_account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    recipient_account_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    channel: Mapped[str] = mapped_column(String(20), default="general", index=True)
    message: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))



class Friendship(Base):
    __tablename__ = "friendships"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    requester_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    addressee_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    status: Mapped[str] = mapped_column(String(16), default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class DispatchCall(Base):
    __tablename__ = "dispatch_calls"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    caller_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    service: Mapped[str] = mapped_column(String(16), index=True)
    description: Mapped[str] = mapped_column(String(500))
    x: Mapped[float] = mapped_column(default=0.0)
    y: Mapped[float] = mapped_column(default=0.0)
    z: Mapped[float] = mapped_column(default=0.0)
    status: Mapped[str] = mapped_column(String(20), default="open")
    assigned_to: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class CourtCase(Base):
    __tablename__ = "court_cases"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    defendant_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    filed_by: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    charge: Mapped[str] = mapped_column(String(160))
    details: Mapped[str] = mapped_column(Text)
    fine: Mapped[int] = mapped_column(Integer, default=0)
    jail_seconds: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class EvidenceRecord(Base):
    __tablename__ = "evidence_records"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("court_cases.id"), index=True)
    submitted_by: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    evidence_type: Mapped[str] = mapped_column(String(32))
    description: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class AuctionListing(Base):
    __tablename__ = "auction_listings"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    seller_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    item_type: Mapped[str] = mapped_column(String(16))
    item_ref: Mapped[str] = mapped_column(String(48))
    title: Mapped[str] = mapped_column(String(100))
    start_price: Mapped[int] = mapped_column(Integer)
    highest_bid: Mapped[int] = mapped_column(Integer, default=0)
    highest_bidder_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    buy_now_price: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(16), default="open")
    ends_at: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class BusinessOwnership(Base):
    __tablename__ = "business_ownership"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    business_key: Mapped[str] = mapped_column(String(48), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    balance: Mapped[int] = mapped_column(Integer, default=0)
    level: Mapped[int] = mapped_column(Integer, default=1)
    last_collect: Mapped[int] = mapped_column(Integer, default=0)



class CharacterAppearance(Base):
    __tablename__ = "character_appearance"
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    gender: Mapped[str] = mapped_column(String(12), default="male")
    skin_tone: Mapped[str] = mapped_column(String(24), default="medium")
    hair_style: Mapped[str] = mapped_column(String(32), default="short")
    hair_color: Mapped[str] = mapped_column(String(24), default="black")
    outfit_json: Mapped[str] = mapped_column(Text, default="{}")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class CharacterOnboarding(Base):
    """Server-authoritative first-entry tutorial progress for one server character."""
    __tablename__ = "character_onboarding"
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    step: Mapped[int] = mapped_column(Integer, default=0)
    completed: Mapped[bool] = mapped_column(default=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class PropertyAccess(Base):
    __tablename__ = "property_access"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    property_id: Mapped[int] = mapped_column(ForeignKey("owned_properties.id"), index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    access_level: Mapped[str] = mapped_column(String(16), default="guest")

class FactionMembership(Base):
    __tablename__ = "faction_memberships"
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    faction_id: Mapped[str] = mapped_column(String(32), index=True)
    rank: Mapped[int] = mapped_column(Integer, default=1)
    on_duty: Mapped[bool] = mapped_column(default=False)
    last_salary: Mapped[int] = mapped_column(Integer, default=0)

class FactionActionLog(Base):
    __tablename__ = "faction_action_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    faction_id: Mapped[str] = mapped_column(String(32), index=True)
    action_key: Mapped[str] = mapped_column(String(64), index=True)
    target_account_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    details: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class GuardDisciplineEvent(Base):
    __tablename__ = "guard_discipline_events"
    __table_args__ = (UniqueConstraint("account_id", "event_type", "source_id", name="uq_guard_discipline_source"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    event_type: Mapped[str] = mapped_column(String(24), index=True)  # guard_jail / guard_fine
    source_id: Mapped[str] = mapped_column(String(48))
    month_key: Mapped[str] = mapped_column(String(7), index=True)
    created_at: Mapped[int] = mapped_column(Integer, index=True)

class GuardPermanentExclusion(Base):
    __tablename__ = "guard_permanent_exclusions"
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    reason: Mapped[str] = mapped_column(String(300))
    dismissed_by: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
    created_at: Mapped[int] = mapped_column(Integer, default=0)

class FactionCareerRecord(Base):
    __tablename__ = "faction_career_records"
    __table_args__ = (UniqueConstraint("account_id", "faction_id", name="uq_faction_career_account_faction"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    faction_id: Mapped[str] = mapped_column(String(32), index=True)
    highest_rank: Mapped[int] = mapped_column(Integer, default=1)
    updated_at: Mapped[int] = mapped_column(Integer, default=0)

class FactionMemberUnit(Base):
    __tablename__ = "faction_member_units"
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    unit_id: Mapped[str] = mapped_column(String(40), default="general")
    assignment: Mapped[str] = mapped_column(String(64), default="general")
    mission_profile: Mapped[str] = mapped_column(String(64), default="standard")
    updated_by: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class FactionLeave(Base):
    __tablename__ = "faction_leaves"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    faction_id: Mapped[str] = mapped_column(String(32), index=True)
    reason: Mapped[str] = mapped_column(String(300), default="")
    duration_hours: Mapped[int] = mapped_column(Integer, default=24)
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    requested_at: Mapped[int] = mapped_column(Integer, default=0)
    reviewed_by: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    reviewed_at: Mapped[int] = mapped_column(Integer, default=0)
    starts_at: Mapped[int] = mapped_column(Integer, default=0)
    ends_at: Mapped[int] = mapped_column(Integer, default=0)
    appearance_snapshot: Mapped[str] = mapped_column(Text, default="{}")


class FactionVehiclePermit(Base):
    __tablename__ = "faction_vehicle_permits"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    vehicle_class: Mapped[str] = mapped_column(String(32))
    granted_by: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    expires_at: Mapped[int] = mapped_column(Integer, default=0)
    active: Mapped[bool] = mapped_column(default=True)

# V61: restraint and custody history reuse the audited punishment ledger.

class PlayerNeeds(Base):
    __tablename__ = "player_needs"
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    hunger: Mapped[int] = mapped_column(Integer, default=100)
    thirst: Mapped[int] = mapped_column(Integer, default=100)
    last_update: Mapped[int] = mapped_column(Integer, default=0)

class PropertyFurniture(Base):
    __tablename__ = "property_furniture"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    property_id: Mapped[int] = mapped_column(ForeignKey("owned_properties.id"), index=True)
    item_id: Mapped[str] = mapped_column(String(48))
    x: Mapped[float] = mapped_column(default=0.0)
    y: Mapped[float] = mapped_column(default=0.0)
    z: Mapped[float] = mapped_column(default=0.0)
    rotation: Mapped[float] = mapped_column(default=0.0)

class PlayerLicense(Base):
    __tablename__ = "player_licenses"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    license_type: Mapped[str] = mapped_column(String(24))
    status: Mapped[str] = mapped_column(String(16), default="pending")
    reviewed_by: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class PlayerReport(Base):
    __tablename__ = "player_reports"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    reporter_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    target_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    category: Mapped[str] = mapped_column(String(24))
    description: Mapped[str] = mapped_column(String(1000))
    status: Mapped[str] = mapped_column(String(16), default="open")
    reviewed_by: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class GangTerritory(Base):
    __tablename__ = "gang_territories"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    territory_key: Mapped[str] = mapped_column(String(48), unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(80))
    controlling_gang: Mapped[str] = mapped_column(String(32), default="none")
    influence: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class DailyClaim(Base):
    __tablename__ = "daily_claims"
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    claim_day: Mapped[str] = mapped_column(String(10))
    streak: Mapped[int] = mapped_column(Integer, default=1)

class MedicalState(Base):
    __tablename__ = "medical_states"
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    health: Mapped[int] = mapped_column(Integer, default=100)
    is_down: Mapped[bool] = mapped_column(default=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class TrafficFine(Base):
    __tablename__ = "traffic_fines"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    issued_by: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    reason: Mapped[str] = mapped_column(String(240))
    amount: Mapped[int] = mapped_column(Integer)
    paid: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class PhoneMessage(Base):
    __tablename__ = "phone_messages"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sender_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    recipient_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    body: Mapped[str] = mapped_column(String(500))
    read_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class Achievement(Base):
    __tablename__ = "player_achievements"
    __table_args__ = (UniqueConstraint("account_id", "achievement_key", name="uq_player_achievement"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    achievement_key: Mapped[str] = mapped_column(String(48), index=True)
    reward_cash: Mapped[int] = mapped_column(Integer, default=0)
    reward_xp: Mapped[int] = mapped_column(Integer, default=0)
    unlocked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class TradeListing(Base):
    __tablename__ = "player_trade_listings"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    seller_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    item_id: Mapped[str] = mapped_column(String(40))
    quantity: Mapped[int] = mapped_column(Integer)
    price: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), default="active", index=True)
    buyer_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class WorldZone(Base):
    __tablename__ = "world_zones"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    zone_key: Mapped[str] = mapped_column(String(48), unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(100))
    zone_type: Mapped[str] = mapped_column(String(16), index=True)  # safe/public/red
    center_x: Mapped[float] = mapped_column(Float, default=0.0)
    center_y: Mapped[float] = mapped_column(Float, default=0.0)
    center_z: Mapped[float] = mapped_column(Float, default=0.0)
    radius: Mapped[float] = mapped_column(Float, default=50.0)
    active: Mapped[bool] = mapped_column(default=True)
    created_by: Mapped[int] = mapped_column(Integer, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class ZoneSecurityLog(Base):
    __tablename__ = "zone_security_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    actor_account_id: Mapped[int] = mapped_column(Integer, index=True)
    target_account_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    zone_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(32))
    decision: Mapped[str] = mapped_column(String(16))
    reason: Mapped[str] = mapped_column(String(240))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class VehicleImpound(Base):
    __tablename__ = "vehicle_impounds"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("owned_vehicles.id"), unique=True, index=True)
    owner_account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    reason: Mapped[str] = mapped_column(String(240))
    fee: Mapped[int] = mapped_column(Integer, default=500)
    released: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

Base.metadata.create_all(engine)
# Existing characters predate the first-entry guide; mark them as already onboarded.
# New characters are explicitly initialized as incomplete in create_character below.
with SessionLocal() as _onboarding_seed_db:
    for _account_id in _onboarding_seed_db.scalars(select(Account.id)).all():
        if _onboarding_seed_db.get(CharacterOnboarding, _account_id) is None:
            _onboarding_seed_db.add(CharacterOnboarding(account_id=_account_id, step=7, completed=True))
    _onboarding_seed_db.commit()
# Preserve existing character/gameplay IDs while migrating login identities.
with engine.begin() as _conn:
    _columns = {item["name"] for item in inspect(engine).get_columns("accounts")}
    if "user_id" not in _columns:
        _conn.execute(text("ALTER TABLE accounts ADD COLUMN user_id INTEGER NULL REFERENCES user_accounts(id)"))
    if "server_id" not in _columns:
        _conn.execute(text("ALTER TABLE accounts ADD COLUMN server_id VARCHAR(40) NOT NULL DEFAULT 'main'"))
    _conn.execute(text("DROP INDEX IF EXISTS ix_accounts_email"))
    _conn.execute(text("CREATE INDEX IF NOT EXISTS ix_accounts_email ON accounts (email)"))
    _conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_accounts_user_server ON accounts (user_id, server_id) WHERE user_id IS NOT NULL"))
with SessionLocal() as _migration_db:
    _rows = _migration_db.execute(text("SELECT id, email, password_hash, user_id FROM accounts ORDER BY id")).mappings().all()
    _global_users: dict[str, UserAccount] = {}
    for _row in _rows:
        _email = str(_row["email"]).strip().lower()
        _user = _global_users.get(_email)
        if _user is None:
            _user = _migration_db.scalar(select(UserAccount).where(UserAccount.email == _email))
            if _user is None:
                _user = UserAccount(email=_email, password_hash=str(_row["password_hash"]))
                _migration_db.add(_user)
                _migration_db.flush()
            _global_users[_email] = _user
        if _row["user_id"] is None:
            _migration_db.execute(text("UPDATE accounts SET user_id = :uid WHERE id = :aid"), {"uid": _user.id, "aid": _row["id"]})
    _migration_db.commit()
app = FastAPI(title="WISE CITY RP API", version="0.28.4", description="WISE CITY RP persistent roleplay backend")
cluster_registry = ClusterRegistry()

# Per-process auth throttling. Deployments with multiple workers should additionally
# enforce a shared limit at the reverse proxy/API gateway.
_AUTH_WINDOWS = {"/auth/login": (8, 60), "/auth/register": (12, 3600)}
_AUTH_HITS: dict[tuple[str, str], deque[float]] = {}
_AUTH_LOCK = threading.Lock()

@app.middleware("http")
async def auth_rate_limit(request, call_next):
    rule = _AUTH_WINDOWS.get(request.url.path)
    if rule and request.method == "POST":
        limit, window = rule
        host = request.client.host if request.client else "unknown"
        key = (request.url.path, host)
        now_mono = time.monotonic()
        with _AUTH_LOCK:
            if len(_AUTH_HITS) > 10000:
                stale_before = now_mono - max(window for _, window in _AUTH_WINDOWS.values())
                for old_key in [k for k, q in _AUTH_HITS.items() if not q or q[-1] < stale_before]:
                    _AUTH_HITS.pop(old_key, None)
            hits = _AUTH_HITS.setdefault(key, deque())
            while hits and now_mono - hits[0] >= window:
                hits.popleft()
            if len(hits) >= limit:
                from fastapi.responses import JSONResponse
                retry_after = max(1, int(window - (now_mono - hits[0])))
                return JSONResponse(status_code=429, content={"detail": "Too many authentication attempts. Try again later."}, headers={"Retry-After": str(retry_after)})
            hits.append(now_mono)
    return await call_next(request)

def db_dep():
    db = SessionLocal()
    try: yield db
    finally: db.close()

def serialized_write_db_dep():
    """Acquire SQLite's writer lock before quota-sensitive reads and writes."""
    db = SessionLocal()
    try:
        if db.get_bind().dialect.name == "sqlite":
            db.connection().exec_driver_sql("BEGIN IMMEDIATE")
        yield db
    finally:
        db.close()
def b64(data: bytes) -> str: return base64.urlsafe_b64encode(data).decode().rstrip("=")
def unb64(value: str) -> bytes: return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
def hash_password(password: str, salt: Optional[bytes] = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 310000)
    return f"pbkdf2_sha256${b64(salt)}${b64(digest)}"
def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, salt, expected = stored.split("$")
        return scheme == "pbkdf2_sha256" and hmac.compare_digest(b64(hashlib.pbkdf2_hmac("sha256", password.encode(), unb64(salt), 310000)), expected)
    except Exception: return False
def make_token(account_id: int) -> str:
    header = b64(b'{"alg":"HS256","typ":"JWT"}')
    payload = b64(json.dumps({"sub": account_id, "kind": "character", "exp": int(time.time()) + TOKEN_TTL}).encode())
    signing = f"{header}.{payload}"
    sig = b64(hmac.new(JWT_SECRET.encode(), signing.encode(), hashlib.sha256).digest())
    return f"{signing}.{sig}"

def make_user_token(user_id: int) -> str:
    header = b64(b'{"alg":"HS256","typ":"JWT"}')
    payload = b64(json.dumps({"sub": user_id, "kind": "user", "exp": int(time.time()) + TOKEN_TTL}).encode())
    signing = f"{header}.{payload}"
    sig = b64(hmac.new(JWT_SECRET.encode(), signing.encode(), hashlib.sha256).digest())
    return f"{signing}.{sig}"

def current_user_account(authorization: Optional[str] = Header(default=None), db: Session = Depends(db_dep)) -> UserAccount:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Global account authentication required")
    try:
        token = authorization[7:]; head, body, sig = token.split(".")
        signing = f"{head}.{body}"
        expected = b64(hmac.new(JWT_SECRET.encode(), signing.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, expected): raise ValueError()
        payload = json.loads(unb64(body))
        if int(payload["exp"]) < int(time.time()) or payload.get("kind") != "user": raise ValueError()
        user = db.get(UserAccount, int(payload["sub"]))
        if not user: raise ValueError()
        return user
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(401, "Invalid or expired global account token")

def make_hs256_jwt(claims: dict, secret: str) -> str:
    """Small dependency-free JWT signer used for LiveKit access tokens."""
    header = b64(b'{"alg":"HS256","typ":"JWT"}')
    body = b64(json.dumps(claims, separators=(",", ":")).encode())
    signing = f"{header}.{body}"
    signature = b64(hmac.new(secret.encode(), signing.encode(), hashlib.sha256).digest())
    return f"{signing}.{signature}"

def voice_room_name(room: str) -> str:
    clean = "".join(ch for ch in str(room)[:48] if ch.isalnum() or ch in "-_:")
    return clean or "main"

def configured_livekit_public_url() -> str:
    value = os.getenv("LIVEKIT_PUBLIC_URL", "").strip()
    if not value.startswith(("wss://", "ws://")) or any(ch.isspace() for ch in value):
        return ""
    return value


def configured_turn_public_host() -> str:
    host = os.getenv("TURN_PUBLIC_HOST", "").strip()
    if not host or any(ch in host for ch in "/\\\\?#@") or any(ch.isspace() for ch in host):
        return ""
    if host.lower() == "localhost":
        return ""
    try:
        if ipaddress.ip_address(host).is_loopback:
            return ""
    except ValueError:
        pass
    return host


def livekit_access_token(account_id: int, room: str) -> str:
    key = os.getenv("LIVEKIT_API_KEY", "").strip()
    secret = os.getenv("LIVEKIT_API_SECRET", "").strip()
    if not key or not secret or key.startswith("CHANGE_THIS") or secret.startswith("CHANGE_THIS"):
        raise HTTPException(503, "LiveKit credentials are not configured")
    if not configured_livekit_public_url():
        raise HTTPException(503, "LiveKit public URL is not configured")
    now = int(time.time())
    claims = {
        "iss": key,
        "sub": str(account_id),
        "nbf": now - 5,
        "exp": now + 3600,
        "video": {"roomJoin": True, "room": voice_room_name(room), "canPublish": True, "canSubscribe": True, "canPublishData": True},
    }
    return make_hs256_jwt(claims, secret)
@event.listens_for(Session, "do_orm_execute")
def _apply_character_server_scope(execute_state):
    """Once a character authenticates, constrain every Account ORM SELECT to its server."""
    if not execute_state.is_select:
        return
    server_id = execute_state.session.info.get("wise_city_server_id")
    if server_id:
        execute_state.statement = execute_state.statement.options(
            with_loader_criteria(
                Account,
                lambda model: model.server_id == server_id,
                include_aliases=True,
            )
        )

def current_account(authorization: Optional[str] = Header(default=None), db: Session = Depends(db_dep)) -> Account:
    if not authorization or not authorization.startswith("Bearer "): raise HTTPException(401, "Authentication required")
    try:
        token = authorization[7:]; head, body, sig = token.split(".")
        signing = f"{head}.{body}"
        expected = b64(hmac.new(JWT_SECRET.encode(), signing.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, expected): raise ValueError()
        payload = json.loads(unb64(body))
        if int(payload["exp"]) < int(time.time()) or payload.get("kind", "character") != "character": raise ValueError()
        account = db.get(Account, int(payload["sub"]))
        if not account: raise ValueError()
        db.info["wise_city_server_id"] = account.server_id
        active_ban = db.scalar(select(Punishment).where(Punishment.target_account_id == account.id, Punishment.action == "ban", Punishment.active == True))
        if active_ban and (active_ban.expires_at == 0 or active_ban.expires_at > int(time.time())):
            raise HTTPException(403, "Account is banned")
        return account
    except HTTPException:
        raise
    except Exception: raise HTTPException(401, "Invalid or expired token")
def admin_account(account: Account = Depends(current_account)) -> Account:
    if account.role not in ("owner", "administrator", "senior_admin"): raise HTTPException(403, "Admin permission required")
    return account

class RegisterIn(BaseModel): email: str = Field(min_length=6, max_length=254); password: str = Field(min_length=10, max_length=128); display_name: str = Field(default="", max_length=24)
class LoginIn(BaseModel): email: str = Field(min_length=6, max_length=254); password: str = Field(min_length=1, max_length=128)
class CharacterCreateIn(BaseModel): server_id: str = Field(min_length=1, max_length=40); display_name: str = Field(min_length=3, max_length=24)
class CharacterSelectIn(BaseModel): server_id: str = Field(min_length=1, max_length=40)
class TransferIn(BaseModel): recipient_email: str; amount: int = Field(gt=0, le=1000000); reason: str = Field(default="Player transfer", max_length=180)
class AdminActionIn(BaseModel): target_account_id: Optional[int] = None; action: str; reason: str = Field(min_length=3, max_length=300); duration_seconds: int = Field(default=0, ge=0, le=31536000)
class PositionIn(BaseModel): x: float = Field(ge=-10000, le=10000); y: float = Field(ge=-1000, le=10000); z: float = Field(ge=-10000, le=10000); heading: float = Field(default=0, ge=-3600, le=3600)
class JobIn(BaseModel): job_id: str = Field(min_length=2, max_length=32)
class TicketIn(BaseModel): subject: str = Field(min_length=3, max_length=100); message: str = Field(min_length=5, max_length=2000)
class TicketUpdateIn(BaseModel): status: str = Field(pattern="^(open|in_progress|closed)$")
class TicketReplyIn(BaseModel): message: str = Field(min_length=2, max_length=2000)
class FactionApplyIn(BaseModel): faction_id: str = Field(min_length=2, max_length=32); note: str = Field(default="", max_length=500)
class FactionReviewIn(BaseModel): status: str = Field(pattern="^(approved|rejected)$")
class JobCompleteIn(BaseModel): run_id: int = Field(gt=0)
class PurchaseIn(BaseModel): item_id: str = Field(min_length=2, max_length=48)
class ChatIn(BaseModel): channel: str = Field(default="general"); message: str = Field(min_length=1, max_length=500); recipient_account_id: Optional[int] = None
class VoiceTokenIn(BaseModel): room: str = Field(default="main", min_length=1, max_length=48)


class FriendIn(BaseModel): account_id: int = Field(gt=0)
class FriendReviewIn(BaseModel): decision: str = Field(pattern="^(accept|reject)$")
class DispatchIn(BaseModel): service: str = Field(pattern="^(police|ems|mechanic|security)$"); description: str = Field(min_length=5, max_length=500); x: float = Field(ge=-10000, le=10000); y: float = Field(ge=-1000, le=10000); z: float = Field(ge=-10000, le=10000)
class DispatchUpdateIn(BaseModel): status: str = Field(pattern="^(accepted|resolved|cancelled)$")
class CourtCaseIn(BaseModel): defendant_id: int = Field(gt=0); charge: str = Field(min_length=3, max_length=160); details: str = Field(min_length=5, max_length=2000)
class EvidenceIn(BaseModel): evidence_type: str = Field(min_length=2, max_length=32); description: str = Field(min_length=5, max_length=500)
class CourtDecisionIn(BaseModel): decision: str = Field(pattern="^(dismissed|guilty)$"); fine: int = Field(default=0, ge=0, le=1000000); jail_seconds: int = Field(default=0, ge=0, le=2592000)
class AuctionCreateIn(BaseModel): item_type: str = Field(pattern="^(vehicle|property)$"); item_id: int = Field(gt=0); title: str = Field(min_length=3, max_length=100); start_price: int = Field(gt=0, le=10000000); buy_now_price: int = Field(default=0, ge=0, le=10000000); duration_hours: int = Field(default=24, ge=1, le=168)
class AuctionBidIn(BaseModel): amount: int = Field(gt=0, le=10000000)
class VehicleStateIn(BaseModel):
    lease_token: str = Field(min_length=32, max_length=64)
    x: float = Field(ge=-10000, le=10000); y: float = Field(ge=-1000, le=10000); z: float = Field(ge=-10000, le=10000)
    heading: float = Field(default=0, ge=-3600, le=3600)
    speed: float = Field(default=0, ge=0, le=100)
class LeaseTokenIn(BaseModel): lease_token: str = Field(min_length=32, max_length=64)
class VehicleSpawnIn(BaseModel):
    x: Optional[float] = Field(default=None, ge=-10000, le=10000)
    y: Optional[float] = Field(default=None, ge=-1000, le=10000)
    z: Optional[float] = Field(default=None, ge=-10000, le=10000)
class VehicleDamageIn(BaseModel):
    lease_token: str = Field(min_length=32, max_length=64)
    damage: int = Field(gt=0, le=100)
    impact_speed: float = Field(ge=0, le=100)
class VehicleLockIn(BaseModel): locked: bool
class VehicleCustomizeIn(BaseModel):
    color: Optional[str] = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    wheel_style: Optional[str] = Field(default=None, pattern=r"^(standard|sport|offroad|luxury|steel)$")
    plate: Optional[str] = Field(default=None, pattern=r"^[A-Z0-9-]{3,10}$")
    extras: Optional[list[str]] = None
class VehicleUpgradeIn(BaseModel): upgrade: str = Field(pattern=r"^(engine|brakes|suspension|performance)$")
class VehicleInsuranceIn(BaseModel): action: str = Field(pattern=r"^(renew|claim)$")
class VehicleSaleOfferIn(BaseModel): buyer_account_id: int = Field(gt=0); price: int = Field(gt=0, le=10000000)
class FactionVehicleDispatchIn(BaseModel): model_id: str = Field(min_length=2, max_length=48)
class BusinessBuyIn(BaseModel): business_id: str = Field(min_length=2, max_length=48)
class FurnitureIn(BaseModel): item_id: str = Field(min_length=2, max_length=48); x: float = Field(ge=-100, le=100); y: float = Field(ge=-20, le=50); z: float = Field(ge=-100, le=100); rotation: float = Field(default=0, ge=-360, le=360)
class AppearanceIn(BaseModel): gender: str = Field(pattern="^(male|female)$"); skin_tone: str = Field(pattern="^(light|medium|dark)$"); hair_style: str = Field(pattern="^(short|long|curly|buzz|bald)$"); hair_color: str = Field(pattern="^(black|brown|blonde|red|gray)$"); outfit: dict = Field(default_factory=dict)
class OnboardingProgressIn(BaseModel): step: int = Field(ge=0, le=7); completed: bool = False
class VehicleServiceIn(BaseModel): action: str = Field(pattern="^(repair|refuel)$")
class UseItemIn(BaseModel): item_id: str = Field(min_length=2, max_length=40)
class NeedsUpdateIn(BaseModel):
    # Client may report exertion only. Positive restoration must come from server-validated inventory use.
    hunger_delta: int = Field(default=0, ge=-100, le=0)
    thirst_delta: int = Field(default=0, ge=-100, le=0)
class PropertyAccessIn(BaseModel): account_id: int = Field(gt=0); access_level: str = Field(pattern="^(guest|resident|co_owner)$")
# Rank mutations accept legacy 1-based values 1..14; V23 exposes uniforms/pay, while V27 exposes rank labels.
class FactionRankIn(BaseModel): account_id: int = Field(gt=0); rank: int = Field(ge=1, le=14)
class FactionUnitIn(BaseModel): account_id: int = Field(gt=0); unit_id: str = Field(min_length=2, max_length=40)
class FactionLeaveRequestIn(BaseModel):
    reason: str = Field(min_length=5, max_length=300)
    duration_hours: int = Field(default=24, ge=1, le=336)

class FactionLeaveReviewIn(BaseModel):
    decision: str = Field(pattern="^(approve|reject)$")
class GuardPermitIn(BaseModel): account_id: int = Field(gt=0); vehicle_class: str = Field(pattern="^(light|official|armored|heavy|tank)$"); duration_hours: int = Field(default=24, ge=1, le=720)
class FactionActionIn(BaseModel): action_key: str = Field(min_length=3, max_length=64); target_account_id: Optional[int] = None; details: str = Field(default="", max_length=500)

class RestraintIn(BaseModel):
    target_account_id: int = Field(gt=0)
    action: str = Field(pattern="^(cuff|uncuff)$")
    reason: str = Field(min_length=5, max_length=240)

class WantedUpdateIn(BaseModel):
    target_account_id: int = Field(gt=0)
    level: int = Field(ge=0, le=5)
    reason: str = Field(min_length=5, max_length=240)

class CustodyIn(BaseModel):
    target_account_id: int = Field(gt=0)
    prison_type: str = Field(pattern="^(civilian|government)$")
    reason: str = Field(min_length=5, max_length=300)
    duration_minutes: int = Field(ge=1, le=43200)


class AdminTeleportIn(BaseModel):
    target_account_id: int = Field(gt=0)
    x: float = Field(ge=-10000, le=10000)
    y: float = Field(ge=-1000, le=10000)
    z: float = Field(ge=-10000, le=10000)

class PhoneMessageIn(BaseModel):
    recipient_account_id: int = Field(gt=0)
    message: str = Field(min_length=1, max_length=500)
class CraftIn(BaseModel):
    recipe_id: str = Field(min_length=2, max_length=40)
    quantity: int = Field(default=1, ge=1, le=20)
class TradeCreateIn(BaseModel):
    item_id: str = Field(min_length=2, max_length=40)
    quantity: int = Field(ge=1, le=1000)
    price: int = Field(gt=0, le=1000000)
class WorldZoneIn(BaseModel):
    zone_key: str = Field(min_length=3, max_length=48, pattern="^[a-z0-9_]+$")
    display_name: str = Field(min_length=3, max_length=100)
    zone_type: str = Field(pattern="^(safe|public|red)$")
    x: float = Field(ge=-10000, le=10000)
    y: float = Field(ge=-1000, le=10000)
    z: float = Field(ge=-10000, le=10000)
    radius: float = Field(gt=5, le=2000)
    active: bool = True
class CombatAuthorizeIn(BaseModel):
    target_account_id: int = Field(gt=0)
    action: str = Field(default="pvp_attack", pattern="^(pvp_attack)$")

# V41 canonical faction reference catalog; rank names and 0..13 bounds must match faction_rank_authority.v1.json.
# enforcement must be added to each gameplay action before production use.
FACTION_REFERENCE_CATALOG = {
    "police": {"name":"شرطة المدينة","units":["patrol","traffic","investigations","swat"],"ranks":["متدرب","طالب شرطة","ضابط شرطة أول","ضابط شرطة ثانٍ","عريف","رقيب","رقيب أول","ملازم","نقيب","لواء","قائد قطاع / آمر عام","نائب رئيس الشرطة الثاني","نائب رئيس الشرطة الأول","رئيس الشرطة"],"capabilities":["dispatch.respond","traffic.issue_fine","police.detain","police.investigate","police.manage"]},
    "army": {"name":"الجيش","units":["infantry","training","base_security","logistics"],"ranks":["مجند","جندي","جندي أول","أخصائي","عريف","رقيب","رقيب أول","ملازم","نقيب","لواء","فريق","نائب القائد العام الثاني","نائب القائد العام الأول","القائد العام / جنرال"],"capabilities":["army.base_access","army.vehicle_access","army.training","army.command"]},
    "ems": {"name":"الإسعاف والمستشفى","units":["ambulance","emergency","medical_center"],"ranks":["ممرض","مسعف","مسعف أول","فني طبي","طبيب متدرب","طبيب مقيم","طبيب","طبيب أول","أخصائي / جراح","استشاري أول","كبير الجراحين / رئيس قسم","نائب كبير الأطباء الثاني","نائب كبير الأطباء الأول","كبير الأطباء"],"capabilities":["ems.dispatch","ems.treat","ems.revive","ems.manage"]},
    "republican_guard": {"name":"الحرس الجمهوري","headquarters_floors":["الطابق الأرضي: المرائب والصيانة والتجهيز","الطابق الأول: القيادة والعمليات والإدارة","الطابق الثاني: الاستقبال والمراسم والاجتماعات الرسمية"],"units":["personal_protection","government_protection","convoy","ceremonial","operations","heavy_vehicles"],"ranks":["مجند","جندي","جندي أول","أخصائي","عريف","رقيب","رقيب أول","ملازم","نقيب","لواء","قائد قطاع / آمر حرس","نائب قائد الحرس الجمهوري الثاني","نائب قائد الحرس الجمهوري الأول","قائد الحرس الجمهوري"],"capabilities":["guard.checkpoint","guard.protect_person","guard.convoy","guard.armory","guard.detain","guard.vehicle_light","guard.vehicle_heavy","guard.floor_1","guard.floor_2","guard.command"]},
    "gang": {"name":"العصابات","units":["territory","operations","recruitment"],"ranks":["عضو جديد","عضو","عضو موثوق","مسؤول","نائب القائد","القائد"],"capabilities":["gang.storage","gang.invite","gang.territory","gang.manage"]},
    "mechanic": {"name":"الميكانيكي والورش","units":["workshop","roadside_assistance","parts"],"ranks":["متدرب","ميكانيكي","ميكانيكي أول","فني محركات","فني إطارات","مشرف ورشة","مدير ورشة"],"capabilities":["mechanic.repair","mechanic.tow","mechanic.manage"]},
    "taxi": {"name":"النقل وسيارات الأجرة","units":["city_taxi","airport","executive"],"ranks":["سائق تحت التدريب","سائق","سائق أول","مشرف أسطول","مدير النقل"],"capabilities":["taxi.drive","taxi.dispatch","taxi.manage"]}
}

UNIFORM_STYLE_CATALOG = {
    "police": {"label":"شرطة المدينة", "families":{"patrol":"patrol", "traffic":"traffic", "investigations":"plainclothes", "fto":"training", "swat":"operations", "ufs":"operations"}},
    "army": {"label":"الجيش", "families":{"infantry":"field", "training":"training", "base_security":"security", "logistics":"logistics", "operations":"operations"}},
    "ems": {"label":"الإسعاف والمستشفى", "families":{"ambulance":"ambulance", "emergency":"emergency", "triage":"triage", "medical_center":"clinical", "transport":"transport"}},
    "republican_guard": {"label":"الحرس الجمهوري", "families":{"personal_protection":"close_protection", "government_protection":"government_protection", "convoy":"convoy", "ceremonial":"ceremonial", "operations":"operations", "heavy_vehicles":"heavy_vehicles"}}
}

def official_uniform_payload(faction_id: str, rank: int, unit_id: str, assignment: str = "", mission_profile: str = "standard", on_duty: bool = False, on_leave: bool = False) -> dict:
    faction = str(faction_id or "civilian").strip().lower()
    unit = str(unit_id or "general").strip().lower() or "general"
    assignment = str(assignment or unit).strip().lower()
    mission = str(mission_profile or "standard").strip().lower() or "standard"
    spec = UNIFORM_STYLE_CATALOG.get(faction)
    if not spec or not on_duty or on_leave:
        return {"id":"civilian", "name":"مدني", "faction_id":faction, "rank":int(rank), "unit_id":unit, "assignment":assignment, "mission_profile":"civilian", "on_duty":False, "on_leave":bool(on_leave), "official":False}
    profile = spec["families"].get(unit, "standard")
    if mission != "standard": profile = mission
    return {"id":f"{faction}:{unit}:rank_{int(rank)}:{profile}", "name":spec["label"], "faction_id":faction, "rank":int(rank), "unit_id":unit, "assignment":assignment, "mission_profile":profile, "on_duty":True, "on_leave":False, "official":True}

@app.get("/factions/catalog")
def factions_catalog():
    result = {}
    for faction_id, faction in FACTION_REFERENCE_CATALOG.items():
        rank_count = len(faction["ranks"])
        caps = faction["capabilities"]
        rank_permissions = []
        for rank_index in range(rank_count):
            granted = [cap for cap_index, cap in enumerate(caps)
                       if rank_index + 1 >= max(1, round((cap_index + 1) * rank_count / (len(caps) + 1)))]
            rank_permissions.append({"rank":rank_index + 1,"rank_name":faction["ranks"][rank_index],"capabilities":granted})
        result[faction_id] = {**faction,"rank_permissions":rank_permissions}
    return {"factions":result,"notes":["SWAT وحدة تابعة للشرطة وليست فصيلاً مستقلاً.","مصفوفة الرتب والصلاحيات مرجع قابل للتخصيص للواجهة وليست وحدها دليلاً على منح صلاحية فعلية.","يجب فرض كل صلاحية حساسة في الخادم على كل إجراء قبل إطلاق الإنتاج."]}

@app.get("/factions/my-access")
def faction_my_access(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    membership = db.get(FactionMembership, account.id)
    if not membership:
        return {"member":False,"faction_id":None,"rank":0,"rank_name":None,"capabilities":[]}
    faction = FACTION_REFERENCE_CATALOG.get(membership.faction_id)
    if not faction:
        return {"member":True,"faction_id":membership.faction_id,"rank":membership.rank,"rank_name":None,"capabilities":[]}
    idx = max(0, min(membership.rank - 1, len(faction["ranks"]) - 1))
    caps = []
    rank_count = len(faction["ranks"])
    for cap_index, cap in enumerate(faction["capabilities"]):
        threshold = max(1, round((cap_index + 1) * rank_count / (len(faction["capabilities"]) + 1)))
        if membership.rank >= threshold:
            caps.append(cap)
    # Display-only rank matrix; gameplay endpoints still need explicit server checks.
    return {"member":True,"faction_id":membership.faction_id,"faction_name":faction["name"],"rank":membership.rank,"rank_name":faction["ranks"][idx],"on_duty":membership.on_duty,"capabilities_preview":caps}

# V17: server-enforced faction capabilities. Client catalog data is never trusted.
# FactionMembership.rank remains one-based internally: public rank 13 is stored as 14.
FACTION_CAPABILITY_THRESHOLDS = {
    "police": {"police.base_access":1,"faction.radio":1,"faction.tasks":1,"faction.vehicle_rank1":1,"dispatch.respond":2,"traffic.issue_fine":2,"police.detain":3,"police.investigate":5,"police.manage":12,"swat.deploy":7},
    "army": {"army.base_access":1,"faction.radio":1,"faction.tasks":1,"faction.vehicle_rank1":1,"army.vehicle_access":2,"army.training":3,"army.command":11},
    "ems": {"ems.base_access":1,"faction.radio":1,"faction.tasks":1,"faction.vehicle_rank1":1,"ems.dispatch":2,"ems.treat":1,"ems.revive":4,"ems.manage":8},
    "republican_guard": {"guard.base_access":1,"faction.radio":1,"faction.tasks":1,"faction.vehicle_rank1":1,"guard.checkpoint":2,"guard.protect_person":3,"guard.convoy":4,"guard.armory":5,"guard.detain":5,"guard.vehicle_light":2,"guard.vehicle_heavy":10,"guard.floor_1":2,"guard.floor_2":10,"guard.command":14},
    "gang": {"gang.storage":1,"gang.invite":3,"gang.territory":2,"gang.manage":6},
    "mechanic": {"mechanic.repair":1,"mechanic.tow":2,"mechanic.manage":7},
    "taxi": {"taxi.drive":1,"taxi.dispatch":3,"taxi.manage":5},
}
GUARD_UNITS = {"personal_protection","government_protection","convoy","ceremonial","operations","heavy_vehicles"}

def faction_capabilities(membership: FactionMembership) -> list[str]:
    faction_id = str(membership.faction_id or "").strip().lower()
    try:
        rank = int(membership.rank or 0)
    except (TypeError, ValueError):
        rank = 0
    thresholds = FACTION_CAPABILITY_THRESHOLDS.get(faction_id, {})
    return [key for key, minimum_rank in thresholds.items() if rank >= minimum_rank]

def _guard_month_key(now: int) -> str:
    return datetime.fromtimestamp(now, timezone.utc).strftime("%Y-%m")

def _guard_record_discipline_event(db: Session, account_id: int, event_type: str,
                                   source_id: str, actor_id: int, now: int) -> dict:
    """Persist one authoritative guard event; duplicate source IDs never inflate counters."""
    if event_type not in {"guard_jail", "guard_fine"}:
        raise ValueError("Unsupported Republican Guard discipline event")

    # Serialize rolling jail/fine counters for this target account.
    target_profile = db.scalar(select(Profile).where(
        Profile.account_id == account_id
    ).with_for_update())
    if target_profile is None:
        raise ValueError("Discipline target profile not found")

    source_key = str(source_id)
    existing = db.scalar(select(GuardDisciplineEvent.id).where(
        GuardDisciplineEvent.account_id == account_id,
        GuardDisciplineEvent.event_type == event_type,
        GuardDisciplineEvent.source_id == source_key
    ).limit(1))
    duplicate = existing is not None
    if not duplicate:
        event = GuardDisciplineEvent(account_id=account_id, event_type=event_type,
            source_id=source_key, month_key=_guard_month_key(now), created_at=now)
        # A savepoint lets a concurrent retry lose the unique-key race without
        # rolling back the already-created custody/fine record in the caller.
        try:
            with db.begin_nested():
                db.add(event)
                db.flush()
        except IntegrityError:
            duplicate = True

    week_count = db.scalar(select(func.count(GuardDisciplineEvent.id)).where(
        GuardDisciplineEvent.account_id == account_id,
        GuardDisciplineEvent.event_type == "guard_jail",
        GuardDisciplineEvent.created_at >= now - 7 * 86400,
        GuardDisciplineEvent.created_at <= now
    )) or 0
    day_start = now - (now % 86400)
    day_count = db.scalar(select(func.count(GuardDisciplineEvent.id)).where(
        GuardDisciplineEvent.account_id == account_id,
        GuardDisciplineEvent.event_type == "guard_fine",
        GuardDisciplineEvent.created_at >= day_start,
        GuardDisciplineEvent.created_at <= now
    )) or 0

    # Only a newly recorded event can trigger the automatic sanction.
    should_ban = not duplicate and (
        (event_type == "guard_jail" and week_count > 5) or
        (event_type == "guard_fine" and day_count > 5)
    )
    banned = False
    if should_ban:
        active = db.scalar(select(Punishment).where(
            Punishment.target_account_id == account_id,
            Punishment.action == "ban",
            Punishment.active == True,
            or_(Punishment.expires_at == 0, Punishment.expires_at > now)
        ).limit(1))
        if not active:
            reason = ("تجاوز 5 مرات دخول سجن الحرس خلال 7 أيام" if week_count > 5
                      else "تجاوز 5 مخالفات صادرة عن الحرس في اليوم")
            db.add(Punishment(target_account_id=account_id, actor_account_id=actor_id,
                action="ban", reason="حظر آلي لمدة 10 ساعات: " + reason,
                expires_at=now + 10 * 3600, active=True))
            banned = True
    return {"duplicate": duplicate, "banned": banned, "weekly_guard_jail_count": week_count,
            "daily_guard_fine_count": day_count, "ban_seconds": 10 * 3600 if banned else 0}

def require_faction_capability(account: Account, db: Session, capability: str, require_duty: bool = True) -> FactionMembership:
    membership = db.get(FactionMembership, account.id)
    if not membership or capability not in faction_capabilities(membership):
        raise HTTPException(403, "Faction rank does not grant this capability")
    if require_duty and not membership.on_duty:
        raise HTTPException(403, "Go on duty before performing this action")
    return membership

@app.get("/factions/capabilities")
def faction_capabilities_me(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    membership = db.get(FactionMembership, account.id)
    if not membership:
        return {"member":False,"capabilities":[]}
    return {"member":True,"faction_id":membership.faction_id,"rank":membership.rank,"on_duty":membership.on_duty,"capabilities":faction_capabilities(membership)}

@app.post("/factions/authorize")
def faction_authorize_action(data: FactionActionIn, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    membership = require_faction_capability(account, db, data.action_key)
    if data.target_account_id is not None and not db.get(Account, data.target_account_id):
        raise HTTPException(404, "Target account not found")
    row = FactionActionLog(account_id=account.id, faction_id=membership.faction_id, action_key=data.action_key, target_account_id=data.target_account_id, details=data.details.strip())
    db.add(row); db.commit(); db.refresh(row)
    return {"authorized":True,"log_id":row.id,"faction_id":membership.faction_id,"action_key":data.action_key}

@app.get("/factions/actions/log")
def faction_action_log(account: Account = Depends(current_account), db: Session = Depends(db_dep), limit: int = 50):
    membership = db.get(FactionMembership, account.id)
    if not membership or membership.rank < 10:
        raise HTTPException(403, "Faction command access required")
    rows = db.scalars(select(FactionActionLog).where(FactionActionLog.faction_id==membership.faction_id).order_by(FactionActionLog.id.desc()).limit(max(1,min(limit,100)))).all()
    return [{"id":r.id,"actor_id":r.account_id,"action_key":r.action_key,"target_account_id":r.target_account_id,"details":r.details,"created_at":r.created_at.isoformat()} for r in rows]


@app.post("/republican-guard/members/{target_account_id}/dismiss")
def dismiss_guard_member(target_account_id: int, reason: str = Query(min_length=5, max_length=300),
                         actor: Account = Depends(current_account), db: Session = Depends(db_dep)):
    command = require_faction_capability(actor, db, "guard.command")
    if command.faction_id != "republican_guard":
        raise HTTPException(403, "Republican Guard command only")
    if target_account_id == actor.id:
        raise HTTPException(400, "You cannot dismiss yourself through this action")
    target = db.get(FactionMembership, target_account_id)
    if not target or target.faction_id != "republican_guard":
        raise HTTPException(404, "Republican Guard member not found")
    # Command authority is hierarchical: a commander may dismiss only a lower rank.
    # This prevents equal- or higher-ranked officers from being removed by a junior.
    if command.rank <= target.rank:
        raise HTTPException(403, "You cannot dismiss an equal- or higher-ranked Guard member")
    exclusion = db.get(GuardPermanentExclusion, target_account_id)
    if exclusion is None:
        db.add(GuardPermanentExclusion(account_id=target_account_id, reason=reason.strip(),
            dismissed_by=actor.id, created_at=int(time.time())))
    target.on_duty = False
    db.delete(target)
    unit = db.get(FactionMemberUnit, target_account_id)
    if unit: db.delete(unit)
    profile = db.scalar(select(Profile).where(Profile.account_id == target_account_id))
    if profile: profile.faction = "Civilian"
    db.add(FactionActionLog(account_id=actor.id, faction_id="republican_guard",
        action_key="guard.member_permanently_dismissed", target_account_id=target_account_id,
        details=reason.strip()))
    db.add(AdminAudit(actor_account_id=actor.id, target_account_id=target_account_id,
        action="guard_permanent_dismissal", reason=reason.strip()))
    db.commit()
    return {"success": True, "account_id": target_account_id, "permanent_exclusion": True}

@app.get("/republican-guard/discipline/{target_account_id}")
def guard_discipline_profile(target_account_id: int, account: Account = Depends(current_account),
                             db: Session = Depends(db_dep)):
    # These discipline counters are public profile reputation fields; personal details remain private.
    if not db.get(Account, target_account_id):
        raise HTTPException(404, "Player not found")
    now = int(time.time())
    month_key = _guard_month_key(now)
    month_rows = db.scalars(select(GuardDisciplineEvent).where(
        GuardDisciplineEvent.account_id == target_account_id,
        GuardDisciplineEvent.month_key == month_key).order_by(GuardDisciplineEvent.created_at.desc())).all()
    week_jails = db.scalar(select(func.count(GuardDisciplineEvent.id)).where(
        GuardDisciplineEvent.account_id == target_account_id,
        GuardDisciplineEvent.event_type == "guard_jail",
        GuardDisciplineEvent.created_at >= now - 7 * 86400,
        GuardDisciplineEvent.created_at <= now)) or 0
    day_start = now - (now % 86400)
    day_fines = db.scalar(select(func.count(GuardDisciplineEvent.id)).where(
        GuardDisciplineEvent.account_id == target_account_id,
        GuardDisciplineEvent.event_type == "guard_fine",
        GuardDisciplineEvent.created_at >= day_start,
        GuardDisciplineEvent.created_at <= now)) or 0
    return {"account_id": target_account_id, "month": month_key,
        "monthly_guard_jail_count": sum(1 for e in month_rows if e.event_type == "guard_jail"),
        "monthly_guard_fine_count": sum(1 for e in month_rows if e.event_type == "guard_fine"),
        "weekly_guard_jail_count": week_jails, "daily_guard_fine_count": day_fines,
        "monthly_events": [{"type": e.event_type, "created_at": e.created_at, "source_id": e.source_id} for e in month_rows],
        "monthly_reset": "Counters use a UTC month key; new month starts at zero while prior history remains archived."}

@app.get("/republican-guard/headquarters/access")
def guard_headquarters_access(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    membership = db.get(FactionMembership, account.id)
    if not membership or membership.faction_id != "republican_guard":
        return {"allowed":False,"floors":[]}
    caps = faction_capabilities(membership)
    floors = [0]
    if "guard.floor_1" in caps: floors.append(1)
    if "guard.floor_2" in caps: floors.append(2)
    return {"allowed":True,"on_duty":membership.on_duty,"rank":membership.rank,"floors":floors,"units":(db.get(FactionMemberUnit,account.id).unit_id if db.get(FactionMemberUnit,account.id) else "general")}

@app.post("/republican-guard/vehicle-permits")
def grant_guard_vehicle_permit(data: GuardPermitIn, actor: Account = Depends(current_account), db: Session = Depends(db_dep)):
    actor_membership = require_faction_capability(actor, db, "guard.command")
    if actor_membership.faction_id != "republican_guard":
        raise HTTPException(403, "Republican Guard command only")
    if not actor_membership.on_duty:
        raise HTTPException(403, "Republican Guard command must be on duty to grant vehicle permits")
    target = db.get(FactionMembership, data.account_id)
    if not target or target.faction_id != "republican_guard":
        raise HTTPException(400, "Target must be a Republican Guard member")
    if target.account_id == actor.id:
        raise HTTPException(403, "You cannot grant a vehicle permit to yourself")
    if actor_membership.rank <= target.rank:
        raise HTTPException(403, "Only a higher-ranked commander can grant this vehicle permit")
    required = {"light":2,"official":4,"armored":8,"heavy":10,"tank":12}[data.vehicle_class]
    if target.rank < required:
        raise HTTPException(403, "Target rank is not high enough for this vehicle class")
    expires = int(time.time()) + data.duration_hours * 3600
    permit = FactionVehiclePermit(account_id=data.account_id,vehicle_class=data.vehicle_class,granted_by=actor.id,expires_at=expires,active=True)
    db.add(permit); db.add(FactionActionLog(account_id=actor.id,faction_id="republican_guard",action_key="guard.permit_vehicle",target_account_id=data.account_id,details=f"{data.vehicle_class};expires={expires}")); db.commit(); db.refresh(permit)
    return {"success":True,"permit_id":permit.id,"vehicle_class":permit.vehicle_class,"expires_at":expires}

@app.get("/republican-guard/vehicle-permits")
def list_guard_vehicle_permits(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    membership = db.get(FactionMembership, account.id)
    if not membership or membership.faction_id != "republican_guard": raise HTTPException(403,"Republican Guard only")
    rows = db.scalars(select(FactionVehiclePermit).where(FactionVehiclePermit.account_id==account.id,FactionVehiclePermit.active==True).order_by(FactionVehiclePermit.id.desc())).all()
    now = int(time.time())
    return [{"id":r.id,"vehicle_class":r.vehicle_class,"granted_by":r.granted_by,"expires_at":r.expires_at,"valid":r.expires_at==0 or r.expires_at>now} for r in rows]

@app.post("/admin/factions/unit")
def admin_set_faction_unit(data: FactionUnitIn, actor: Account = Depends(admin_account), db: Session = Depends(db_dep)):
    member = db.get(FactionMembership, data.account_id)
    if not member: raise HTTPException(404,"Faction member not found")
    valid_units = {"police":{"patrol","traffic","investigations","swat"},"army":{"infantry","training","base_security","logistics","operations"},"republican_guard":GUARD_UNITS,"ems":{"ambulance","emergency","triage","medical_center","transport"}}
    if member.faction_id in valid_units and data.unit_id not in valid_units[member.faction_id]: raise HTTPException(400,"Invalid unit for this faction")
    row = db.get(FactionMemberUnit,data.account_id)
    if row: row.unit_id=data.unit_id; row.updated_by=actor.id; row.updated_at=datetime.now(timezone.utc)
    else: db.add(FactionMemberUnit(account_id=data.account_id,unit_id=data.unit_id,updated_by=actor.id))
    db.add(AdminAudit(actor_account_id=actor.id,target_account_id=data.account_id,action="faction_unit",reason=f"Assigned {data.unit_id}")); db.commit()
    return {"success":True,"account_id":data.account_id,"unit_id":data.unit_id}

@app.get("/admin/factions/members")
def admin_faction_members(faction_id: str, actor: Account = Depends(admin_account), db: Session = Depends(db_dep)):
    rows = db.scalars(select(FactionMembership).where(FactionMembership.faction_id==faction_id).order_by(FactionMembership.rank.desc()).limit(200)).all()
    output=[]
    for row in rows:
        profile=db.scalar(select(Profile).where(Profile.account_id==row.account_id)); unit=db.get(FactionMemberUnit,row.account_id)
        output.append({"account_id":row.account_id,"display_name":profile.display_name if profile else "","rank":row.rank,"on_duty":row.on_duty,"unit_id":unit.unit_id if unit else "general","capabilities":faction_capabilities(row)})
    return {"faction_id":faction_id,"members":output}

@app.get("/health")
def health():
    return {"status":"ok", "service":"wise-city-api", "version":"0.28.4", "cluster":cluster_registry.health()}
@app.get("/cluster/status")
def cluster_status():
    return cluster_registry.health()
@app.get("/ready")
def readiness():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        cluster = cluster_registry.health()
        if APP_ENV == "production" and not cluster.get("shared", False):
            raise HTTPException(503, "Shared Redis presence is not ready")
        return {
            "status":"ready",
            "database":"reachable",
            "cluster":cluster,
            "version":"0.28.4",
        }
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(503, "Database or shared presence is not ready")

def voice_capability_status() -> dict:
    """Report configuration without claiming that external media services are reachable."""
    api_key = os.getenv("LIVEKIT_API_KEY", "").strip()
    api_secret = os.getenv("LIVEKIT_API_SECRET", "").strip()
    public_url = os.getenv("LIVEKIT_PUBLIC_URL", "").strip()
    credentials_ready = bool(
        api_key and api_secret
        and not api_key.startswith("CHANGE_THIS")
        and not api_secret.startswith("CHANGE_THIS")
    )
    url_ready = bool(configured_livekit_public_url())
    turn_secret = os.getenv("TURN_SHARED_SECRET", "").strip()
    turn_host = os.getenv("TURN_PUBLIC_HOST", "").strip()
    turn_ready = bool(
        turn_secret and not turn_secret.startswith("CHANGE_ME")
        and configured_turn_public_host()
    )
    return {
        "mode": "livekit_sfu_webrtc",
        "configured": credentials_ready and url_ready,
        "media_active": None,
        "turn_configured": turn_ready,
        "url": public_url if credentials_ready and url_ready else None,
        "note": "Configuration is not a live connectivity or media-health measurement.",
    }


@app.get("/version")
def version_info():
    return {"game":"WISE CITY RP", "api_version":"0.28.4", "environment":APP_ENV,
            "database_driver":engine.dialect.name,
            "voice":voice_capability_status()}

@app.post("/voice/token")
def voice_token(data: VoiceTokenIn, account: Account = Depends(current_account)):
    """Issue a short-lived LiveKit room token; media never passes through FastAPI."""
    room = voice_room_name(data.room)
    public_url = configured_livekit_public_url()
    if not public_url:
        raise HTTPException(503, "LiveKit public URL is not configured")
    return {"token": livekit_access_token(account.id, room), "room": room,
            "url": public_url, "expires_in": 3600, "transport": "WebRTC"}

@app.get("/voice/turn-credentials")
def voice_turn_credentials(account: Account = Depends(current_account)):
    """Return ephemeral TURN credentials derived from the deployment secret."""
    secret = os.getenv("TURN_SHARED_SECRET", "").strip()
    host = configured_turn_public_host()
    if not secret or secret.startswith("CHANGE_ME") or not host:
        raise HTTPException(503, "TURN public host and credentials are not configured")
    expiry = int(time.time()) + 3600
    username = f"{expiry}:{account.id}"
    credential = b64(hmac.new(secret.encode(), username.encode(), hashlib.sha1).digest())
    return {"ice_servers":[
        {"urls":[f"turn:{host}:3478?transport=udp", f"turn:{host}:3478?transport=tcp"], "username":username, "credential":credential},
        {"urls":[f"stun:{host}:3478"]}
    ], "expires_at":expiry}
def _open_character_server(server_id: str) -> str:
    clean = str(server_id).strip().lower()
    if not clean:
        raise HTTPException(400, "Invalid server selection")
    configured = {item["server_id"]: item for item in public_directory()["servers"]}
    selected = configured.get(clean)
    if selected is None:
        raise HTTPException(404, "Server not found")
    if selected.get("status") != "online":
        raise HTTPException(403, "This server is not open yet")
    return clean

@app.post("/auth/register")
def register(data: RegisterIn, db: Session = Depends(db_dep)):
    email = data.email.strip().lower()
    if "@" not in email:
        raise HTTPException(400, "Invalid email")
    if db.scalar(select(UserAccount).where(UserAccount.email == email)):
        raise HTTPException(409, "Email already registered")
    user = UserAccount(email=email, password_hash=hash_password(data.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Email already registered")
    # Legacy backend fixtures historically supplied display_name during registration
    # and expected a ready-to-use character token. Keep that adapter strictly inside
    # APP_ENV=test; the shipped client omits display_name and always follows the
    # required global-login -> server-selection -> character-creation journey.
    legacy_name = data.display_name.strip()
    if APP_ENV == "test" and legacy_name:
        character = Account(
            user_id=user.id, server_id="main", email=user.email,
            password_hash=user.password_hash,
        )
        db.add(character)
        db.flush()
        db.add(Profile(account_id=character.id, display_name=legacy_name))
        db.commit()
        return {
            "access_token": make_token(character.id),
            "global_access_token": make_user_token(user.id),
            "token_type": "bearer",
            "user_id": user.id,
            "account_id": character.id,
        }
    return {"access_token": make_user_token(user.id), "token_type": "bearer", "user_id": user.id}

@app.post("/auth/login")
def login(data: LoginIn, db: Session = Depends(db_dep)):
    user = db.scalar(select(UserAccount).where(UserAccount.email == data.email.strip().lower()))
    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(401, "Email or password incorrect")
    return {"access_token": make_user_token(user.id), "token_type": "bearer", "user_id": user.id}

@app.get("/account/characters")
def list_characters(user: UserAccount = Depends(current_user_account), db: Session = Depends(db_dep)):
    rows = db.execute(select(Account, Profile).join(Profile, Profile.account_id == Account.id)
        .where(Account.user_id == user.id).order_by(Account.server_id)).all()
    return {"user_id": user.id, "characters": [
        {"server_id": account.server_id, "account_id": account.id, "display_name": profile.display_name,
         "level": profile.level, "cash": profile.cash, "bank": profile.bank, "faction": profile.faction}
        for account, profile in rows
    ]}

@app.post("/account/characters")
def create_character(data: CharacterCreateIn, user: UserAccount = Depends(current_user_account), db: Session = Depends(db_dep)):
    server_id = _open_character_server(data.server_id)
    display_name = data.display_name.strip()
    if db.scalar(select(Account).where(Account.user_id == user.id, Account.server_id == server_id)):
        raise HTTPException(409, "A character already exists on this server")
    if db.scalar(select(Profile).join(Account, Account.id == Profile.account_id).where(
        Account.server_id == server_id, func.lower(Profile.display_name) == display_name.lower())):
        raise HTTPException(409, "Character name is already used on this server")
    account = Account(user_id=user.id, server_id=server_id, email=user.email, password_hash=user.password_hash)
    db.add(account)
    db.flush()
    db.add(Profile(account_id=account.id, display_name=display_name))
    db.add(CharacterOnboarding(account_id=account.id, step=0, completed=False))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Character slot already exists")
    return {"access_token": make_token(account.id), "token_type": "bearer",
            "account_id": account.id, "server_id": server_id, "display_name": display_name}

@app.post("/account/characters/select")
def select_character(data: CharacterSelectIn, user: UserAccount = Depends(current_user_account), db: Session = Depends(db_dep)):
    server_id = _open_character_server(data.server_id)
    account = db.scalar(select(Account).where(Account.user_id == user.id, Account.server_id == server_id))
    if not account:
        raise HTTPException(404, "No character exists on this server")
    now = int(time.time())
    active_ban = db.scalar(select(Punishment).where(
        Punishment.target_account_id == account.id, Punishment.action == "ban", Punishment.active == True,
        or_(Punishment.expires_at == 0, Punishment.expires_at > now)).limit(1))
    if active_ban:
        raise HTTPException(403, "Character is banned on this server")
    profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
    if not profile:
        raise HTTPException(409, "Character profile is incomplete")
    return {"access_token": make_token(account.id), "token_type": "bearer",
            "account_id": account.id, "server_id": server_id, "display_name": profile.display_name}

@app.get("/me")
def me(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    p = db.scalar(select(Profile).where(Profile.account_id == account.id))
    if not p: raise HTTPException(404, "Profile missing")
    return {"account_id":account.id,"email":account.email,"role":account.role,"profile":{"display_name":p.display_name,"level":p.level,"xp":p.xp,"cash":p.cash,"bank":p.bank,"faction":p.faction,"job":p.job,"wanted":p.wanted,"jail_until":p.jail_until,"last_position":[p.last_x,p.last_y,p.last_z]}}
@app.post("/wallet/transfer")
def transfer(data: TransferIn, account: Account = Depends(current_account), db: Session = Depends(serialized_write_db_dep)):
    sender = db.scalar(select(Profile).where(Profile.account_id == account.id).with_for_update())
    recipient_account = db.scalar(select(Account).where(
        Account.email == data.recipient_email.strip().lower(),
        Account.server_id == account.server_id,
    ))
    recipient = db.scalar(select(Profile).where(Profile.account_id == recipient_account.id).with_for_update()) if recipient_account else None
    if not sender or not recipient: raise HTTPException(404, "Recipient not found")
    if recipient_account.id == account.id: raise HTTPException(400, "Cannot transfer to yourself")
    if sender.bank < data.amount: raise HTTPException(400, "Insufficient bank balance")
    sender.bank -= data.amount; recipient.bank += data.amount
    db.add(WalletTransaction(account_id=account.id, amount=-data.amount, kind="transfer_out", reason=data.reason))
    db.add(WalletTransaction(account_id=recipient_account.id, amount=data.amount, kind="transfer_in", reason=data.reason))
    db.commit()
    return {"success":True,"transferred":data.amount,"new_bank_balance":sender.bank}
@app.post("/admin/actions")
async def admin_action(data: AdminActionIn, actor: Account = Depends(admin_account), db: Session = Depends(db_dep)):
    allowed = {"warn", "mute", "unmute", "jail", "kick", "ban", "unban"}
    if data.action not in allowed: raise HTTPException(400, "Unsupported action")
    if data.target_account_id == actor.id: raise HTTPException(400, "Cannot target own account")
    if data.target_account_id is not None and not db.get(Account, data.target_account_id): raise HTTPException(404, "Target not found")
    if data.target_account_id is not None:
        expires = int(time.time()) + data.duration_seconds if data.duration_seconds else 0
        if data.action in {"warn", "mute", "unmute", "jail", "ban", "unban"}:
            if data.action in {"unban", "unmute"}:
                punishment_type = "ban" if data.action == "unban" else "mute"
                for item in db.scalars(select(Punishment).where(Punishment.target_account_id == data.target_account_id, Punishment.action == punishment_type, Punishment.active == True)).all():
                    item.active = False
            else:
                db.add(Punishment(target_account_id=data.target_account_id, actor_account_id=actor.id, action=data.action, reason=data.reason.strip(), expires_at=expires))
            target_profile = db.scalar(select(Profile).where(Profile.account_id == data.target_account_id))
            if target_profile and data.action == "jail": target_profile.jail_until = expires or int(time.time()) + 3600
        elif data.action == "kick":
            pass  # The live session is closed below when the player is connected.
    db.add(AdminAudit(actor_account_id=actor.id, target_account_id=data.target_account_id, action=data.action, reason=data.reason.strip(), duration_seconds=data.duration_seconds))
    db.commit()
    if data.target_account_id is not None and data.action in {"warn", "mute", "unmute", "jail", "kick", "ban", "unban"}:
        await live_world.notify_account(data.target_account_id, {"type":"admin_notice", "action":data.action, "reason":data.reason.strip(), "duration_seconds":data.duration_seconds})
    return {"success":True,"recorded":True,"enforced":data.action in {"warn", "mute", "unmute", "jail", "ban", "unban", "kick"}}

@app.get("/admin/audit")
def admin_audit(limit: int = 100, actor: Account = Depends(admin_account), db: Session = Depends(db_dep)):
    rows = db.scalars(select(AdminAudit).order_by(AdminAudit.id.desc()).limit(max(1,min(limit,500)))).all()
    return [{"id":r.id,"actor":r.actor_account_id,"target":r.target_account_id,"action":r.action,"reason":r.reason,"duration_seconds":r.duration_seconds,"created_at":r.created_at.isoformat()} for r in rows]


@app.put("/player/position")
async def save_position(data: PositionIn, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    # Position payloads are not movement authority. Persist only the latest pose
    # already accepted by the authenticated world gateway; never teleport from HTTP.
    session = live_world.by_account.get(account.id)
    if session:
        room, ws = session
        entry = live_world.rooms.get(room, {}).get(account.id)
        state = entry.get("state") if entry and entry.get("ws") is ws else None
        if state:
            row = db.get(PlayerState, account.id)
            if row is None:
                row = PlayerState(account_id=account.id)
                db.add(row)
            row.x = float(state.get("x", 0.0))
            row.y = float(state.get("y", 0.15))
            row.z = float(state.get("z", 8.0))
            row.heading = float(state.get("heading", 0.0))
            row.updated_at = datetime.now(timezone.utc)
            profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
            if profile:
                profile.last_x, profile.last_y, profile.last_z = row.x, row.y, row.z
            db.commit()
            return {"success": True, "position": [row.x, row.y, row.z], "saved_at": row.updated_at.isoformat(), "source": "world_gateway"}
    row = db.get(PlayerState, account.id)
    if row is None:
        raise HTTPException(409, "ادخل العالم الجماعي أولاً؛ لا يمكن حفظ موقع يرسله العميل مباشرة")
    return {"success": True, "position": [row.x, row.y, row.z], "saved_at": row.updated_at.isoformat(), "source": "last_server_save"}

@app.get("/jobs")
def list_jobs():
    return [
        {"id":"delivery_driver","name":"سائق توصيل","description":"توصيل الطلبات بين المتاجر والمناطق","min_level":1},
        {"id":"taxi_driver","name":"سائق أجرة","description":"نقل الركاب إلى وجهاتهم","min_level":1},
        {"id":"mechanic","name":"ميكانيكي","description":"إصلاح المركبات ومساعدة السائقين","min_level":2},
        {"id":"trucker","name":"سائق شاحنات","description":"نقل البضائع من الميناء والمستودعات","min_level":3},
        {"id":"farmer","name":"مزارع","description":"العمل في المزارع والمناطق الريفية","min_level":1}
    ]

@app.post("/jobs/accept")
def accept_job(data: JobIn, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    allowed = {"delivery_driver":"Delivery Driver", "taxi_driver":"Taxi Driver", "mechanic":"Mechanic", "trucker":"Trucker", "farmer":"Farmer", "quick_delivery":"Delivery Driver", "quick_taxi":"Taxi Driver", "quick_mechanic":"Mechanic"}
    if data.job_id not in allowed: raise HTTPException(400, "Unknown job")
    profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
    if not profile: raise HTTPException(404, "Profile missing")
    profile.job = allowed[data.job_id]
    db.commit()
    return {"success":True,"job":profile.job}

@app.post("/support/tickets")
def create_ticket(data: TicketIn, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    ticket = SupportTicket(account_id=account.id, subject=data.subject.strip(), message=data.message.strip())
    db.add(ticket); db.flush()
    db.add(TicketMessage(ticket_id=ticket.id, author_account_id=account.id, author_role="player", message=data.message.strip()))
    db.commit(); db.refresh(ticket)
    return {"id":ticket.id,"status":ticket.status,"created_at":ticket.created_at.isoformat()}

@app.get("/support/tickets")
def my_tickets(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    rows = db.scalars(select(SupportTicket).where(SupportTicket.account_id == account.id).order_by(SupportTicket.id.desc()).limit(50)).all()
    return [{"id":r.id,"subject":r.subject,"message":r.message,"status":r.status,"created_at":r.created_at.isoformat()} for r in rows]

@app.get("/admin/tickets")
def admin_tickets(actor: Account = Depends(admin_account), db: Session = Depends(db_dep)):
    rows = db.scalars(select(SupportTicket).order_by(SupportTicket.id.desc()).limit(200)).all()
    return [{"id":r.id,"account_id":r.account_id,"subject":r.subject,"message":r.message,"status":r.status} for r in rows]

@app.patch("/admin/tickets/{ticket_id}")
def update_ticket(ticket_id: int, data: TicketUpdateIn, actor: Account = Depends(admin_account), db: Session = Depends(db_dep)):
    ticket = db.get(SupportTicket, ticket_id)
    if not ticket: raise HTTPException(404, "Ticket not found")
    ticket.status = data.status
    if data.status == "in_progress": ticket.assigned_admin_id = actor.id
    db.commit()
    db.add(AdminAudit(actor_account_id=actor.id, target_account_id=ticket.account_id, action="ticket_"+data.status, reason=f"Ticket #{ticket.id}", duration_seconds=0)); db.commit()
    return {"success":True,"ticket_id":ticket.id,"status":ticket.status}

@app.get("/support/tickets/{ticket_id}/messages")
def ticket_messages(ticket_id: int, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    ticket = db.get(SupportTicket, ticket_id)
    if not ticket or (ticket.account_id != account.id and account.role not in ("owner", "administrator", "senior_admin")):
        raise HTTPException(404, "Ticket not found")
    rows = db.scalars(select(TicketMessage).where(TicketMessage.ticket_id == ticket_id).order_by(TicketMessage.id.asc())).all()
    return [{"id":m.id,"author_account_id":m.author_account_id,"author_role":m.author_role,"message":m.message,"created_at":m.created_at.isoformat()} for m in rows]

@app.post("/support/tickets/{ticket_id}/messages")
def reply_ticket(ticket_id: int, data: TicketReplyIn, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    ticket = db.get(SupportTicket, ticket_id)
    is_admin = account.role in ("owner", "administrator", "senior_admin")
    if not ticket or (ticket.account_id != account.id and not is_admin):
        raise HTTPException(404, "Ticket not found")
    if ticket.status == "closed":
        raise HTTPException(409, "Ticket is closed")
    if is_admin and ticket.assigned_admin_id is None:
        ticket.assigned_admin_id = account.id
    elif is_admin and ticket.assigned_admin_id not in (None, account.id) and account.role != "owner":
        raise HTTPException(403, "Ticket assigned to another administrator")
    if not is_admin and ticket.status == "open":
        ticket.status = "in_progress"
    row = TicketMessage(ticket_id=ticket.id, author_account_id=account.id, author_role="admin" if is_admin else "player", message=data.message.strip())
    db.add(row)
    if is_admin:
        db.add(AdminAudit(actor_account_id=account.id,target_account_id=ticket.account_id,action="ticket_reply",reason=f"Ticket #{ticket.id}"))
    db.commit(); db.refresh(row)
    return {"success":True,"message_id":row.id,"ticket_status":ticket.status}

@app.get("/vehicles/mine")
def my_vehicles(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    rows = db.scalars(select(OwnedVehicle).where(OwnedVehicle.owner_account_id == account.id)).all()
    return [vehicle_payload(v) for v in rows]

@app.get("/properties/mine")
def my_properties(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    rows = db.scalars(select(OwnedProperty).where(OwnedProperty.owner_account_id == account.id)).all()
    return [{"id":v.id,"property_key":v.property_key,"display_name":v.display_name,"storage":json.loads(v.storage_json)} for v in rows]

@app.get("/moderation/status")
def moderation_status(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    now = int(time.time())
    rows = db.scalars(select(Punishment).where(Punishment.target_account_id == account.id, Punishment.active == True)).all()
    active = [r for r in rows if r.expires_at == 0 or r.expires_at > now]
    return {"banned":any(r.action == "ban" for r in active),"muted":any(r.action == "mute" for r in active),"jailed":any(r.action == "jail" for r in active),"punishments":[{"action":r.action,"reason":r.reason,"expires_at":r.expires_at} for r in active]}


# V21 single-process authoritative gateway. State is process-local; multiple workers require shared pub/sub.
class LiveWorld:
    MAX_ROOM = max(2, min(2000, int(os.getenv("WORLD_ROOM_CAPACITY", "1000"))))
    MAX_CONNECTIONS = max(2, min(5000, int(os.getenv("WORLD_MAX_CONNECTIONS", "1000"))))
    MAX_PACKET_BYTES = 4096
    POSE_INTERVAL = 0.05
    POSE_INTEREST_RADIUS = max(25.0, min(2000.0, float(os.getenv("WORLD_POSE_INTEREST_RADIUS", "180"))))
    SEND_TIMEOUT = max(0.1, min(5.0, float(os.getenv("WORLD_SEND_TIMEOUT_SECONDS", "0.5"))))
    def __init__(self):
        self.rooms: dict[str, dict[int, dict]] = {}
        self.spatial_rooms: dict[str, dict[tuple[int,int], set[int]]] = {}
        self.watchers: dict[str, dict[int, set[int]]] = {}
        self.by_account: dict[int, tuple[str, WebSocket]] = {}
        self.send_locks: dict[int, asyncio.Lock] = {}
        self.last_pose: dict[int, tuple[float, float, float, float, int]] = {}
        self.rate: dict[int, tuple[float, int, float, int]] = {}
        self.last_persist_at: dict[int, float] = {}
        self.session_epoch: dict[int, int] = {}
        self.pending_admissions: dict[int, str] = {}
        self.persist_tasks: set[asyncio.Task] = set()
        self.metrics = {"accepted": 0, "rejected": 0, "messages_in": 0, "bytes_in": 0, "bytes_out": 0, "fanout_deliveries": 0, "aoi_filtered": 0, "send_timeouts": 0, "persist_queued": 0}
    def room_list(self):
        return [{"room": k, "players": len(v), "capacity": self.MAX_ROOM} for k,v in sorted(self.rooms.items())]
    def can_join(self, room, account_id):
        current = self.by_account.get(account_id)
        if current and current[0] == room: return True
        server_key = room.split(":", 1)[0] if ":" in room else "main"
        server_connections = sum(
            1 for active_room, _socket in self.by_account.values()
            if (active_room.split(":", 1)[0] if ":" in active_room else "main") == server_key
        )
        pending_rooms = list(self.pending_admissions.values())
        server_connections += sum(
            1 for pending_room in pending_rooms
            if (pending_room.split(":", 1)[0] if ":" in pending_room else "main") == server_key
        )
        if current:
            current_server = current[0].split(":", 1)[0] if ":" in current[0] else "main"
            if current_server == server_key:
                server_connections = max(0, server_connections - 1)
        room_pending = sum(1 for pending_room in pending_rooms if pending_room == room)
        return server_connections < self.MAX_CONNECTIONS and len(self.rooms.get(room, {})) + room_pending < self.MAX_ROOM

    def reserve_join(self, room, account_id):
        if account_id in self.pending_admissions or not self.can_join(room, account_id):
            return False
        self.pending_admissions[account_id] = room
        return True

    def release_join(self, account_id):
        self.pending_admissions.pop(account_id, None)
    def _spatial_cell(self, state):
        size=self.POSE_INTEREST_RADIUS
        return math.floor(state["x"]/size),math.floor(state["z"]/size)
    def _index_pose(self, room, account_id, entry, state):
        cells=self.spatial_rooms.setdefault(room,{})
        old=entry.get("spatial_cell"); new=self._spatial_cell(state)
        if old!=new:
            if old is not None:
                members=cells.get(old)
                if members:
                    members.discard(account_id)
                    if not members: cells.pop(old,None)
            cells.setdefault(new,set()).add(account_id)
            entry["spatial_cell"]=new
    def _set_visible(self, room, observer_id, target_id, visible):
        observer=self.rooms.get(room,{}).get(observer_id)
        if not observer:return
        shown=observer.setdefault("visible_players",set())
        reverse=self.watchers.setdefault(room,{})
        if visible:
            shown.add(target_id); reverse.setdefault(target_id,set()).add(observer_id)
        else:
            shown.discard(target_id)
            owners=reverse.get(target_id)
            if owners:
                owners.discard(observer_id)
                if not owners:reverse.pop(target_id,None)
    async def join(self, room, account_id, ws):
        previous = self.by_account.get(account_id)
        if previous:
            try: await previous[1].close(code=4001, reason="session_replaced")
            except Exception: pass
            self.leave(previous[0], account_id, previous[1])
            await self.broadcast_leave(previous[0],account_id)
        await ws.accept()
        epoch = self.session_epoch.get(account_id, 0) + 1
        self.session_epoch[account_id] = epoch
        self.rooms.setdefault(room, {})[account_id] = {"ws":ws,"joined":time.monotonic(),"session_epoch":epoch,"last_seq":-1,"last_pose_at":0.0,"last_input_at":time.monotonic(),"last_chat":0.0,"rtt_ms":None,"state":None,"visible_players":set()}
        self.send_locks[id(ws)] = asyncio.Lock()
        self.by_account[account_id] = (room, ws)
        self.pending_admissions.pop(account_id, None)
        self.metrics["accepted"] += 1
    def leave(self, room, account_id, ws=None):
        entry=self.rooms.get(room,{}).get(account_id)
        if entry and (ws is None or entry["ws"] is ws):
            reverse=self.watchers.get(room,{})
            for target_id in list(entry.get("visible_players",set())):
                owners=reverse.get(target_id)
                if owners:
                    owners.discard(account_id)
                    if not owners:reverse.pop(target_id,None)
            cell=entry.get("spatial_cell")
            if cell is not None:
                members=self.spatial_rooms.get(room,{}).get(cell,set()); members.discard(account_id)
                if not members:self.spatial_rooms.get(room,{}).pop(cell,None)
            self.rooms[room].pop(account_id,None)
            if self.by_account.get(account_id,(None,None))[1] is entry["ws"]: self.by_account.pop(account_id,None)
            self.send_locks.pop(id(entry["ws"]),None)
            state=entry.get("state")
            if state: self._queue_persist(account_id,state,entry.get("session_epoch"))
            if not self.rooms[room]:
                self.rooms.pop(room,None); self.spatial_rooms.pop(room,None); self.watchers.pop(room,None)
            self.rate.pop(account_id,None)
            self.last_persist_at.pop(account_id,None)
            return True
        return False
    def _persist(self, account_id, state, session_epoch=None):
        if session_epoch is not None and self.session_epoch.get(account_id) != session_epoch:
            return
        try:
            with SessionLocal() as db:
                row=db.get(PlayerState,account_id)
                if row is None: row=PlayerState(account_id=account_id); db.add(row)
                row.x=state["x"]; row.y=state["y"]; row.z=state["z"]; row.heading=state["heading"]; row.updated_at=datetime.now(timezone.utc)
                db.commit()
        except Exception: pass
    def _queue_persist(self, account_id, state, session_epoch=None):
        """Move the synchronous DB write off the asyncio event loop."""
        snapshot = dict(state)
        task = asyncio.create_task(asyncio.to_thread(self._persist, account_id, snapshot, session_epoch))
        self.persist_tasks.add(task)
        self.metrics["persist_queued"] += 1
        task.add_done_callback(self.persist_tasks.discard)
    def set_authoritative_pose(self, account_id, x, y, z, heading=None):
        current=self.by_account.get(account_id)
        if not current:return None
        room,ws=current; entry=self.rooms.get(room,{}).get(account_id)
        if not entry or entry.get("ws") is not ws:return None
        old=entry.get("state") or {"heading":0.0}
        pose={"x":round(float(x),3),"y":round(float(y),3),"z":round(float(z),3),"heading":round(float(old.get("heading",0) if heading is None else heading)%360,2)}
        entry["state"]=pose; self._index_pose(room,account_id,entry,pose); now=time.monotonic()
        self.last_pose[account_id]=(pose["x"],pose["y"],pose["z"],now,entry.get("last_seq",-1))
        return room,{"type":"player_position","account_id":account_id,"seq":entry.get("last_seq",-1),**pose,"server_time_ms":int(time.time()*1000)}
    def apply_input(self, account_id: int, axis_x: float, axis_z: float, running: bool, seq: int, animation_state: str = ""):
        """Advance the player from bounded input; coordinates remain server-owned."""
        current = self.by_account.get(account_id)
        if not current:
            return None
        room, ws = current
        entry = self.rooms.get(room, {}).get(account_id)
        if not entry or entry.get("ws") is not ws:
            return None
        # Reject duplicate, stale, malformed, and implausibly far-ahead input
        # sequence numbers. Replaying a previously accepted input must never
        # advance the authoritative player position a second time.
        try:
            input_seq = int(seq)
            last_seq = int(entry.get("last_seq", -1))
        except (TypeError, ValueError, OverflowError):
            return None
        if input_seq <= last_seq or input_seq > last_seq + 1000:
            return None
        now = time.monotonic()
        dt = max(0.0, min(0.10, now - float(entry.get("last_input_at", now))))
        entry["last_input_at"] = now
        try:
            ax, az = float(axis_x), float(axis_z)
        except (TypeError, ValueError):
            return None
        if not all(math.isfinite(v) for v in (ax, az)):
            return None
        length = math.sqrt(ax * ax + az * az)
        if length > 1.0:
            ax /= length; az /= length; length = 1.0
        state = entry.get("state") or {"x":0.0,"y":0.15,"z":8.0,"heading":0.0}
        speed = 7.2 if bool(running) else 4.4
        requested_animation = str(animation_state or "").strip().lower()
        allowed_animation = {"idle", "walk", "run", "sit", "stand", "interact", "work", "combat", "fall", "down", "greet", "wave", "salute", "dance", "clap", "hands_up", "point", "phone", "laugh", "kneel", "cuffed"}
        if requested_animation not in allowed_animation:
            requested_animation = "run" if bool(running) and length > 0.01 else ("walk" if length > 0.01 else "idle")
        # Movement remains server-authoritative; the animation label is only a
        # bounded presentation hint and never grants a gameplay action.
        if length <= 0.01 and requested_animation in {"walk", "run"}:
            requested_animation = "idle"
        state = dict(state)
        state["x"] = round(state["x"] + ax * speed * dt, 3)
        state["z"] = round(state["z"] + az * speed * dt, 3)
        if length > 0.01:
            state["heading"] = round(math.degrees(math.atan2(-ax, -az)) % 360.0, 2)
        entry["last_seq"] = input_seq
        entry["state"] = state
        self._index_pose(room, account_id, entry, state)
        self.last_pose[account_id] = (state["x"], state["y"], state["z"], now, entry["last_seq"])
        return room, {"type":"player_position","account_id":account_id,"seq":entry["last_seq"],**state,"animation_state":requested_animation,"server_time_ms":int(time.time()*1000)}
    def is_online(self, account_id): return account_id in self.by_account
    async def _send_raw(self, ws, raw, byte_count):
        try:
            lock=self.send_locks.get(id(ws))
            if lock is None: lock=asyncio.Lock()
            async with lock:
                await asyncio.wait_for(ws.send_text(raw),timeout=self.SEND_TIMEOUT)
            self.metrics["bytes_out"] += byte_count; return True
        except asyncio.TimeoutError:
            self.metrics["send_timeouts"] += 1
            return False
        except Exception: return False
    async def send(self, ws, message):
        raw=json.dumps(message,separators=(",",":"),ensure_ascii=False)
        return await self._send_raw(ws,raw,len(raw.encode("utf-8")))
    async def notify_account(self, account_id, message):
        current=self.by_account.get(account_id)
        if not current:return
        room,ws=current
        if message.get("type")=="admin_teleport":
            update=self.set_authoritative_pose(account_id,message.get("x",0),message.get("y",0),message.get("z",0))
            if update: await self.broadcast(update[0],account_id,update[1])
        await self.send(ws,message)
        if message.get("action") in {"kick","ban"}:
            try: await ws.close(code=4403,reason=str(message.get("action")))
            except Exception: pass
            self.leave(room,account_id,ws)
    async def _broadcast_entries(self, room, entries, message):
        if not entries: return
        raw=json.dumps(message,separators=(",",":"),ensure_ascii=False)
        byte_count=len(raw.encode("utf-8"))
        self.metrics["fanout_deliveries"] += len(entries)
        async def deliver(aid, entry):
            return aid, entry["ws"], await self._send_raw(entry["ws"],raw,byte_count)
        results=await asyncio.gather(*(deliver(aid,entry) for aid,entry in entries))
        dead=[]
        for aid,ws,ok in results:
            if not ok: dead.append((aid,ws))
        for aid,ws in dead:self.leave(room,aid,ws)
    async def broadcast(self, room, sender, message, predicate=None):
        entries=[]
        for aid,entry in list(self.rooms.get(room,{}).items()):
            if aid==sender or (predicate and not predicate(aid,entry)): continue
            entries.append((aid,entry))
        await self._broadcast_entries(room,entries,message)
    async def broadcast_server(self, server_id, message):
        server_key = str(server_id)
        for room, members in list(self.rooms.items()):
            if room.split(":", 1)[0] == server_key:
                await self._broadcast_entries(room, list(members.items()), message)
    async def broadcast_pose(self, room, sender, message):
        room_players=self.rooms.get(room,{})
        source_entry=room_players.get(sender,{})
        source=source_entry.get("state")
        if not source: return
        radius_sq=self.POSE_INTEREST_RADIUS*self.POSE_INTEREST_RADIUS
        entries=[]; departed=[]
        cell=source_entry.get("spatial_cell")
        if cell is None:
            candidate_ids=set(room_players)
        else:
            cells=self.spatial_rooms.get(room,{})
            candidate_ids=set()
            for cx in range(cell[0]-1,cell[0]+2):
                for cz in range(cell[1]-1,cell[1]+2):candidate_ids.update(cells.get((cx,cz),()))
        nearby=set()
        for aid in candidate_ids:
            if aid==sender: continue
            entry=room_players.get(aid)
            if not entry:continue
            target=entry.get("state")
            if not target: continue
            dx=source["x"]-target["x"]; dz=source["z"]-target["z"]
            if dx*dx+dz*dz <= radius_sq:
                nearby.add(aid); self._set_visible(room,aid,sender,True)
                entries.append((aid,entry))
        for aid in list(self.watchers.get(room,{}).get(sender,set())):
            if aid not in nearby:
                entry=room_players.get(aid)
                self._set_visible(room,aid,sender,False)
                if entry:departed.append((aid,entry))
        self.metrics["aoi_filtered"] += max(0,len(room_players)-1-len(entries))
        await self._broadcast_entries(room,entries,message)
        if departed:
            await self._broadcast_entries(room,departed,{"type":"player_left","account_id":sender})
    async def broadcast_leave(self, room, account_id):
        recipients=[]
        watchers=list(self.watchers.get(room,{}).get(account_id,set()))
        for observer_id in watchers:
            entry=self.rooms.get(room,{}).get(observer_id)
            self._set_visible(room,observer_id,account_id,False)
            if entry:recipients.append((observer_id,entry))
        await self._broadcast_entries(room,recipients,{"type":"player_left","account_id":account_id})
    def allow_packet(self, account_id, kind):
        now=time.monotonic(); last, count, chat_at, chat_n=self.rate.get(account_id,(0.0,0,0.0,0))
        if now-last < 1.0: count+=1
        else: count=1
        if count>30:return False
        if kind=="chat":
            if now-chat_at<10: chat_n+=1
            else: chat_n=1; chat_at=now
            if chat_n>5:return False
        self.rate[account_id]=(now,count,chat_at,chat_n); return True
live_world = LiveWorld()

def live_server_player_count(server_id: str) -> int:
    prefix = str(server_id).strip() + ":"
    return sum(1 for room, _socket in live_world.by_account.values() if room.startswith(prefix))

def account_server_id(account_id: int) -> Optional[str]:
    with SessionLocal() as db:
        account = db.get(Account, account_id)
        return account.server_id if account else None

def account_from_token(token: str) -> Optional[int]:
    try:
        head, body, sig = token.split(".")
        signing = f"{head}.{body}"
        expected = b64(hmac.new(JWT_SECRET.encode(), signing.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, expected): return None
        payload = json.loads(unb64(body))
        if int(payload["exp"]) < int(time.time()) or payload.get("kind", "character") != "character": return None
        account_id = int(payload["sub"])
        with SessionLocal() as db:
            account = db.get(Account, account_id)
            if not account: return None
            ban = db.scalar(select(Punishment).where(Punishment.target_account_id == account_id, Punishment.action == "ban", Punishment.active == True))
            if ban and (ban.expires_at == 0 or ban.expires_at > int(time.time())): return None
            return account_id
    except Exception:
        return None

@app.get("/multiplayer/rooms")
def multiplayer_rooms(account: Account = Depends(current_account)):
    prefix = account.server_id + ":"
    rooms = [
        {"room": row["room"].split(":", 1)[1], "players": row["players"], "capacity": row["capacity"]}
        for row in live_world.room_list() if row["room"].startswith(prefix)
    ]
    return {"server_id":account.server_id,"protocol":21,"rooms":rooms,"max_room_capacity":live_world.MAX_ROOM,"online":live_server_player_count(account.server_id),"max_connections":live_world.MAX_CONNECTIONS,"pose_interest_radius":live_world.POSE_INTEREST_RADIUS,"metrics":dict(live_world.metrics),"scope":"single_process_server_shard"}

@app.get("/multiplayer/servers")
def multiplayer_servers(user: UserAccount = Depends(current_user_account)):
    """Return configured server targets without exposing deployment secrets."""
    local_id = os.getenv("GAME_SERVER_ID", "main").strip() or "main"
    return public_directory(local_online=live_server_player_count(local_id), local_server_id=local_id)

POLICE_CUSTODY_POSITION = {"x": 10.5, "y": -145.15, "z": -10.4, "heading": 0.0}
GUARD_CIVILIAN_CUSTODY_POSITION = {"x": -11.0, "y": -149.75, "z": -9.8, "heading": 0.0}
GUARD_GOVERNMENT_CUSTODY_POSITION = {"x": 11.0, "y": -149.75, "z": -9.8, "heading": 0.0}

def refresh_socket_custody(account_id: int, session: dict) -> int:
    """Refresh persisted jail_until at most once per second per live session."""
    now = int(time.time())
    if time.monotonic() - float(session.get("custody_checked_at", 0.0)) < 1.0:
        return int(session.get("jailed_until", 0))
    with SessionLocal() as db:
        profile = db.scalar(select(Profile).where(Profile.account_id == account_id))
        until = int(profile.jail_until) if profile else 0
        custody = db.scalar(select(Punishment).where(
            Punishment.target_account_id == account_id,
            Punishment.action == "jail",
            Punishment.active == True,
            Punishment.expires_at > now,
        ).order_by(Punishment.id.desc()).limit(1)) if until > now else None
        facility = custody.reason.split(";", 1)[0].split("=", 1)[1] if custody and custody.reason.startswith("facility=") else "police_civilian"
    positions = {
        "guard_civilian": GUARD_CIVILIAN_CUSTODY_POSITION,
        "guard_government": GUARD_GOVERNMENT_CUSTODY_POSITION,
        "police_civilian": POLICE_CUSTODY_POSITION,
    }
    session["custody_position"] = dict(positions.get(facility, POLICE_CUSTODY_POSITION))
    session["custody_checked_at"] = time.monotonic()
    session["jailed_until"] = until
    return until


def refresh_socket_restraint(account_id: int, session: dict) -> bool:
    """Refresh handcuff state at most once per second for the live session."""
    now = int(time.time())
    if time.monotonic() - float(session.get("restraint_checked_at", 0.0)) < 1.0:
        return bool(session.get("restrained", False))
    with SessionLocal() as db:
        row = db.scalar(select(Punishment).where(
            Punishment.target_account_id == account_id,
            Punishment.action == "cuff",
            Punishment.active == True,
            Punishment.expires_at > now,
        ).order_by(Punishment.id.desc()).limit(1))
        restrained = row is not None
        if not restrained:
            expired = db.scalars(select(Punishment).where(
                Punishment.target_account_id == account_id,
                Punishment.action == "cuff",
                Punishment.active == True,
                Punishment.expires_at <= now,
            )).all()
            for item in expired:
                item.active = False
            if expired:
                db.commit()
    session["restraint_checked_at"] = time.monotonic()
    session["restrained"] = restrained
    return restrained

def custody_position_for_account(account_id: int) -> dict:
    now = int(time.time())
    with SessionLocal() as db:
        row = db.scalar(select(Punishment).where(
            Punishment.target_account_id == account_id,
            Punishment.action == "jail",
            Punishment.active == True,
            Punishment.expires_at > now,
        ).order_by(Punishment.id.desc()).limit(1))
        facility = row.reason.split(";", 1)[0].split("=", 1)[1] if row and row.reason.startswith("facility=") else "police_civilian"
    positions = {
        "guard_civilian": GUARD_CIVILIAN_CUSTODY_POSITION,
        "guard_government": GUARD_GOVERNMENT_CUSTODY_POSITION,
        "police_civilian": POLICE_CUSTODY_POSITION,
    }
    return dict(positions.get(facility, POLICE_CUSTODY_POSITION))

def pin_socket_to_custody(room: str, account_id: int, session: dict) -> dict:
    cell = dict(session.get("custody_position", POLICE_CUSTODY_POSITION))
    session["state"] = cell
    live_world._index_pose(room, account_id, session, cell)
    now = time.monotonic()
    session["last_pose_at"] = now
    live_world.last_pose[account_id] = (cell["x"], cell["y"], cell["z"], now, int(session.get("last_seq", 0)))
    return cell

def public_avatar_payload(db, account_id: int) -> dict:
    """Return only appearance data needed to render a nearby player.

    This is deliberately a small, non-authoritative payload: money, health,
    permissions and private profile fields never cross the world socket.
    """
    appearance = db.get(CharacterAppearance, account_id)
    membership = db.get(FactionMembership, account_id)
    unit = db.get(FactionMemberUnit, account_id)
    now = int(time.time())
    leave = db.scalar(select(FactionLeave).where(
        FactionLeave.account_id == account_id, FactionLeave.status == "approved",
        FactionLeave.starts_at <= now, FactionLeave.ends_at > now
    ).order_by(FactionLeave.id.desc()).limit(1))
    outfit = {}
    if appearance:
        try:
            decoded = json.loads(appearance.outfit_json or "{}")
            if isinstance(decoded, dict):
                outfit = {str(k)[:32]: str(v)[:64] for k, v in decoded.items() if len(str(k)) <= 32}
        except (TypeError, ValueError):
            outfit = {}
    faction_id = str(membership.faction_id if membership else "civilian")
    rank = int(membership.rank if membership else 0)
    unit_id = str(unit.unit_id if unit else "general")
    official_uniform = official_uniform_payload(faction_id, rank, unit_id, unit_id, "standard", bool(membership and membership.on_duty), bool(leave))
    return {
        "variant": int(account_id) % 10000,
        "gender": str(appearance.gender if appearance else "male"),
        "skin_tone": str(appearance.skin_tone if appearance else "medium"),
        "hair_style": str(appearance.hair_style if appearance else "short"),
        "hair_color": str(appearance.hair_color if appearance else "black"),
        "outfit": outfit,
        "faction": faction_id,
        "faction_id": faction_id,
        "rank": rank,
        "unit": unit_id,
        "unit_id": unit_id,
        "on_duty": bool(membership.on_duty if membership else False),
        "on_leave": bool(leave),
        "official_uniform": official_uniform,
    }

@app.websocket("/ws/world/{room}")
async def world_socket(websocket: WebSocket, room: str):
    auth=websocket.headers.get("authorization",""); token=auth[7:].strip() if auth.lower().startswith("bearer ") else websocket.query_params.get("token",""); account_id=account_from_token(token)
    if account_id is None:
        await websocket.accept(); await live_world.send(websocket,{"type":"fatal","code":"unauthorized"}); await websocket.close(code=4401); return
    character_server_id = account_server_id(account_id)
    if not character_server_id:
        await websocket.accept(); await live_world.send(websocket,{"type":"fatal","code":"character_server_missing"}); await websocket.close(code=4401); return
    room_name = "".join(ch for ch in room[:40] if ch.isalnum() or ch in "-_ ") or "main"
    safe_room = character_server_id + ":" + room_name
    if not live_world.reserve_join(safe_room,account_id):
        await websocket.accept(); await live_world.send(websocket,{"type":"fatal","code":"room_full_or_server_full"}); await websocket.close(code=4429,reason="room_full_or_server_full"); return
    try:
        await live_world.join(safe_room,account_id,websocket)
    except Exception:
        live_world.release_join(account_id)
        raise
    cluster_session_token = secrets.token_urlsafe(24)
    try:
        await asyncio.to_thread(cluster_registry.register, account_id, safe_room, cluster_session_token)
    except RuntimeError:
        # Shared Redis is mandatory in production. Roll back the accepted socket
        # instead of leaving a ghost player in the local world.
        live_world.leave(safe_room, account_id, websocket)
        await websocket.close(code=1013, reason="presence_service_unavailable")
        return
    current=live_world.rooms[safe_room][account_id]
    current["cluster_session_token"] = cluster_session_token
    try:
        # Resume from authoritative durable position; V20 does not store health/vehicle occupancy in the live protocol.
        with SessionLocal() as db:
            row=db.get(PlayerState,account_id)
            pose={"x":float(row.x),"y":float(row.y),"z":float(row.z),"heading":float(row.heading)} if row else {"x":0.0,"y":0.15,"z":8.0,"heading":0.0}
            prof=db.scalar(select(Profile).where(Profile.account_id==account_id)); display_name=prof.display_name if prof else f"Player {account_id}"
            avatar=public_avatar_payload(db, account_id)
            jailed_until=int(prof.jail_until) if prof else 0
        current["custody_checked_at"]=time.monotonic()
        current["jailed_until"]=jailed_until
        if jailed_until>int(time.time()):
            current["custody_position"] = custody_position_for_account(account_id)
            pose=dict(current["custody_position"])
        current["state"]=pose
        current["avatar"]=avatar
        live_world._index_pose(safe_room,account_id,current,pose)
        now_mono=time.monotonic()
        live_world.last_pose[account_id]=(pose["x"],pose["y"],pose["z"],now_mono,-1)
        await live_world.send(websocket,{"type":"welcome","protocol":22,"server_id":character_server_id,"account_id":account_id,"display_name":display_name,"avatar":avatar,"room":room_name,"server_time_ms":int(time.time()*1000),"resume":{"position":pose,"mode":"last_saved"},"limits":{"max_packet_bytes":live_world.MAX_PACKET_BYTES,"input_hz":20,"legacy_pose_hz":20,"chat_per_10s":5,"pose_interest_radius":live_world.POSE_INTEREST_RADIUS},"authority":{"movement":"server_tick","economy":"database_transaction","inventory":"server_validated"}})
        radius_sq=live_world.POSE_INTEREST_RADIUS*live_world.POSE_INTEREST_RADIUS
        for other_id,other in list(live_world.rooms.get(safe_room,{}).items()):
            if other_id==account_id or not other.get("state"): continue
            dx=pose["x"]-other["state"]["x"]; dz=pose["z"]-other["state"]["z"]
            if dx*dx+dz*dz>radius_sq: continue
            live_world._set_visible(safe_room,account_id,other_id,True)
            live_world._set_visible(safe_room,other_id,account_id,True)
            await live_world.send(websocket,{"type":"player_position","account_id":other_id,**other["state"],"avatar":other.get("avatar",{}),"seq":other.get("last_seq",0),"server_time_ms":int(time.time()*1000)})
        await live_world.broadcast_pose(safe_room,account_id,{"type":"player_joined","account_id":account_id,"display_name":display_name,"avatar":avatar})
        while True:
            raw=await websocket.receive_text()
            size=len(raw.encode("utf-8")); live_world.metrics["messages_in"]+=1; live_world.metrics["bytes_in"]+=size
            if size>live_world.MAX_PACKET_BYTES:
                live_world.metrics["rejected"]+=1; await websocket.close(code=4400,reason="packet_too_large"); break
            try: packet=json.loads(raw)
            except (ValueError,TypeError): live_world.metrics["rejected"]+=1; continue
            if not isinstance(packet,dict) or not live_world.allow_packet(account_id,str(packet.get("type",""))):
                live_world.metrics["rejected"]+=1; continue
            kind=packet.get("type")
            if kind=="ping":
                stamp=packet.get("sent_ms")
                if isinstance(stamp,(int,float)) and abs(time.time()*1000-float(stamp))<120000:
                    current["rtt_ms"]=round(max(0,time.time()*1000-float(stamp)),1)
                session_owned = await asyncio.to_thread(
                    cluster_registry.touch,
                    account_id,
                    safe_room,
                    current.get("cluster_session_token", ""),
                )
                if not session_owned:
                    await live_world.send(websocket, {"type": "fatal", "code": "session_replaced"})
                    await websocket.close(code=4001, reason="session_replaced")
                    break
                await live_world.send(websocket,{"type":"pong","nonce":str(packet.get("nonce",""))[:48],"server_time_ms":int(time.time()*1000)})
                continue
            if kind=="input":
                jailed_until=refresh_socket_custody(account_id,current)
                if jailed_until>int(time.time()):
                    cell=pin_socket_to_custody(safe_room,account_id,current)
                    try: rejected_seq=int(packet.get("seq",-1))
                    except (TypeError,ValueError): rejected_seq=-1
                    await live_world.send(websocket,{"type":"input_rejected","seq":rejected_seq,"reason":"in_custody","position":cell,"jail_until":jailed_until})
                    await live_world.broadcast_pose(safe_room,account_id,{"type":"player_position","account_id":account_id,**cell,"avatar":current.get("avatar",{}),"server_time_ms":int(time.time()*1000)})
                    continue
                if refresh_socket_restraint(account_id,current):
                    try: rejected_seq=int(packet.get("seq",-1))
                    except (TypeError,ValueError): rejected_seq=-1
                    await live_world.send(websocket,{"type":"input_rejected","seq":rejected_seq,"reason":"restrained","position":current.get("state",{})})
                    continue
                try:
                    seq=int(packet.get("seq", current["last_seq"] + 1))
                    result=live_world.apply_input(account_id, packet.get("x",0), packet.get("z",0), packet.get("run",False), seq, packet.get("animation_state", ""))
                except (TypeError, ValueError, OverflowError):
                    result=None
                if result is None:
                    live_world.metrics["rejected"]+=1
                    await live_world.send(websocket,{"type":"input_rejected","seq":seq if "seq" in locals() else -1})
                    continue
                room_name, ack=result
                ack["avatar"] = current.get("avatar", {})
                await live_world.send(websocket, ack)
                await live_world.broadcast_pose(room_name, account_id, ack)
                now=time.monotonic()
                if now-live_world.last_persist_at.get(account_id,0.0)>=5.0:
                    live_world._queue_persist(account_id, current["state"], current.get("session_epoch")); live_world.last_persist_at[account_id]=now
                continue
            if kind == "position":
                live_world.metrics["rejected"] += 1
                await live_world.send(websocket, {"type":"pose_rejected", "reason":"legacy_position_disabled"})
                continue
            if kind == "pose":
                try:
                    xyz=[float(packet[k]) for k in ("x","y","z")]; heading=float(packet.get("heading",0)); seq=int(packet.get("seq",current["last_seq"]+1))
                    if not all(math.isfinite(v) for v in xyz+[heading]) or max(map(abs,xyz))>10000 or abs(heading)>3600 or seq<=current["last_seq"]: raise ValueError()
                except (KeyError,TypeError,ValueError,OverflowError): live_world.metrics["rejected"]+=1; continue
                now=time.monotonic()
                if now-current["last_pose_at"]<live_world.POSE_INTERVAL: live_world.metrics["rejected"]+=1; continue
                jailed_until=refresh_socket_custody(account_id,current)
                if jailed_until>int(time.time()):
                    pinned=pin_socket_to_custody(safe_room,account_id,current)
                    xyz=[pinned["x"],pinned["y"],pinned["z"]]; heading=pinned["heading"]
                elif refresh_socket_restraint(account_id,current):
                    previous=current.get("state",{})
                    xyz=[float(previous.get("x",xyz[0])),float(previous.get("y",xyz[1])),float(previous.get("z",xyz[2]))]
                    heading=float(previous.get("heading",heading))
                prior=live_world.last_pose.get(account_id)
                # V66 pose packets are bounded for the fastest supported vehicle movement; legacy position packets are rejected.
                if prior:
                    dt=max(0.02,now-prior[3]); distance=math.sqrt(sum((xyz[i]-prior[i])**2 for i in range(3)))
                    if distance>65.0*dt+2.0: live_world.metrics["rejected"]+=1; await live_world.send(websocket,{"type":"pose_rejected","seq":seq,"reason":"movement_envelope"}); continue
                current["last_seq"]=seq; current["last_pose_at"]=now
                state={"x":round(xyz[0],3),"y":round(xyz[1],3),"z":round(xyz[2],3),"heading":round((heading%360),2)}
                current["state"]=state; live_world._index_pose(safe_room,account_id,current,state); live_world.last_pose[account_id]=(*xyz,now,seq)
                ack={"type":"player_position","account_id":account_id,"seq":seq,"x":state["x"],"y":state["y"],"z":state["z"],"heading":state["heading"],"server_time_ms":int(time.time()*1000)}
                ack["avatar"] = current.get("avatar", {})
                await live_world.broadcast_pose(safe_room,account_id,ack)
                if now-live_world.last_persist_at.get(account_id,0.0)>=5.0:
                    live_world._queue_persist(account_id,state,current.get("session_epoch")); live_world.last_persist_at[account_id]=now
                continue
            if kind=="chat":
                text=packet.get("message","")
                channel=packet.get("channel","general")
                if not isinstance(text,str) or not text.strip() or len(text)>300 or channel not in {"general","nearby","faction","gang","admin","private"}:
                    live_world.metrics["rejected"]+=1; continue
                allowed=False; target=None
                with SessionLocal() as db:
                    acc=db.get(Account,account_id); membership=db.get(FactionMembership,account_id)
                    if channel=="general":allowed=True
                    elif channel=="nearby":allowed=True
                    elif channel=="faction":allowed=membership is not None
                    elif channel=="gang":allowed=bool(membership and "gang" in membership.faction_id.lower())
                    elif channel=="admin":allowed=bool(acc and acc.role in {"admin","owner","moderator"})
                    elif channel=="private":
                        try:target=int(packet.get("target_account_id",0))
                        except (TypeError,ValueError):target=0
                        allowed=target>0 and target!=account_id and live_world.is_online(target)
                if not allowed: live_world.metrics["rejected"]+=1; await live_world.send(websocket,{"type":"error","code":"channel_forbidden"}); continue
                event={"type":"chat_message","channel":channel,"account_id":account_id,"message":text.strip(),"server_time_ms":int(time.time()*1000)}
                if channel=="private":
                    dest=live_world.by_account.get(target)
                    if dest: await live_world.send(dest[1],event)
                    await live_world.send(websocket,event)
                elif channel=="nearby":
                    origin=current.get("state")
                    def near(_aid,entry):
                        other=entry.get("state")
                        return bool(origin and other and sum((origin[k]-other[k])**2 for k in ("x","y","z"))<=2500)
                    await live_world.broadcast(safe_room,account_id,event,predicate=near)
                    await live_world.send(websocket,event)
                elif channel in {"faction","gang"}:
                    permitted=set()
                    with SessionLocal() as db:
                        membership=db.get(FactionMembership,account_id)
                        if membership:
                            permitted=set(db.scalars(select(FactionMembership.account_id).where(FactionMembership.faction_id==membership.faction_id)).all())
                    await live_world.broadcast(safe_room,account_id,event,predicate=lambda aid,_entry: aid in permitted)
                    await live_world.send(websocket,event)
                else:
                    await live_world.broadcast(safe_room,account_id,event)
                    await live_world.send(websocket,event)
                continue
            # Clients cannot authoritatively set health, damage, money, vehicle ownership, doors or combat outcomes.
            live_world.metrics["rejected"]+=1
            await live_world.send(websocket,{"type":"error","code":"unsupported_or_server_owned_action"})
    except WebSocketDisconnect: pass
    except Exception:
        pass
    finally:
        active=live_world.by_account.get(account_id)
        if not active or active[1] is websocket:
            try:
                await asyncio.to_thread(cluster_registry.remove, account_id, current.get("cluster_session_token", ""))
            except RuntimeError:
                # Keep local WebSocket cleanup reliable if Redis fails mid-session.
                pass
        removed=live_world.leave(safe_room,account_id,websocket)
        if removed: await live_world.broadcast_leave(safe_room,account_id)

VEHICLE_CATALOG = {
    "compact_sedan":{"name":"Wise Sedan","price":18000,"category":"family","seats":5,"max_speed":42,"acceleration":9.5,"fuel_rate":0.70},
    "economy_hatch":{"name":"Wise Hatch","price":12000,"category":"economy","seats":5,"max_speed":35,"acceleration":8.0,"fuel_rate":0.55},
    "family_sedan":{"name":"Wise Family","price":24000,"category":"family","seats":5,"max_speed":40,"acceleration":8.5,"fuel_rate":0.75},
    "sport_coupe":{"name":"Wise Sport","price":68000,"category":"sports","seats":2,"max_speed":62,"acceleration":13.0,"fuel_rate":1.10},
    "luxury_sedan":{"name":"Wise Executive","price":92000,"category":"luxury","seats":5,"max_speed":55,"acceleration":11.0,"fuel_rate":0.95},
    "family_suv":{"name":"Wise SUV","price":52000,"category":"suv","seats":7,"max_speed":43,"acceleration":9.0,"fuel_rate":1.00},
    "offroad_4x4":{"name":"Wise Trail 4x4","price":46000,"category":"offroad","seats":5,"max_speed":38,"acceleration":8.0,"fuel_rate":1.10},
    "pickup":{"name":"Wise Pickup","price":36000,"category":"pickup","seats":5,"max_speed":38,"acceleration":8.5,"fuel_rate":1.00},
    "electric_sedan":{"name":"Wise Electric","price":61000,"category":"electric","seats":5,"max_speed":48,"acceleration":12.0,"fuel_rate":0.35},
    "sport_motorcycle":{"name":"Wise Moto","price":9000,"category":"motorcycle","seats":2,"max_speed":58,"acceleration":14.0,"fuel_rate":0.40},
    "chopper_motorcycle":{"name":"Wise Chopper","price":18000,"category":"motorcycle","seats":2,"max_speed":44,"acceleration":9.0,"fuel_rate":0.55},
    "scooter_motorcycle":{"name":"Wise City Scooter","price":4500,"category":"motorcycle","seats":2,"max_speed":28,"acceleration":6.0,"fuel_rate":0.22},
    "moped_motorcycle":{"name":"Wise Moped","price":6500,"category":"motorcycle","seats":2,"max_speed":32,"acceleration":6.8,"fuel_rate":0.25},
    "enduro_motorcycle":{"name":"Wise Enduro","price":22000,"category":"motorcycle","seats":2,"max_speed":52,"acceleration":11.0,"fuel_rate":0.48},
    "luxury_limousine":{"name":"Wise Imperial Limousine","price":280000,"category":"luxury","seats":6,"max_speed":50,"acceleration":8.5,"fuel_rate":1.35},
    "grand_tourer":{"name":"Wise Grand Tourer","price":145000,"category":"sports","seats":2,"max_speed":68,"acceleration":14.0,"fuel_rate":1.20},
    "drag_coupe":{"name":"Wise Drag Coupe","price":185000,"category":"sports","seats":2,"max_speed":76,"acceleration":17.0,"fuel_rate":1.55},
    "track_day_coupe":{"name":"Wise Track Day","price":210000,"category":"sports","seats":2,"max_speed":72,"acceleration":16.0,"fuel_rate":1.45},
    "rear_engine_sports_coupe":{"name":"Wise Rear Engine GT","price":245000,"category":"sports","seats":2,"max_speed":74,"acceleration":16.5,"fuel_rate":1.50},
    "hypercar":{"name":"Wise Hyperion X","price":650000,"category":"legendary","seats":2,"max_speed":88,"acceleration":20.0,"fuel_rate":1.85},
    "spectral_gt_rs":{"name":"Spectral GT RS","price":780000,"category":"legendary","seats":2,"max_speed":88,"acceleration":20.0,"fuel_rate":1.85},
    "taxi_sedan":{"name":"City Taxi","price":22000,"category":"taxi","seats":5,"max_speed":40,"acceleration":8.5,"fuel_rate":0.75},
    "delivery_van":{"name":"Delivery Van","price":29000,"category":"delivery","seats":3,"max_speed":34,"acceleration":7.0,"fuel_rate":0.95},
    "city_bus":{"name":"City Bus","price":90000,"category":"bus","seats":28,"max_speed":28,"acceleration":5.5,"fuel_rate":1.55},
    "cargo_truck":{"name":"Cargo Truck","price":110000,"category":"truck","seats":3,"max_speed":32,"acceleration":5.0,"fuel_rate":1.75},
    "police_sedan":{"name":"Police Patrol","price":0,"category":"police","faction":"police","seats":5,"max_speed":48,"acceleration":11.0,"fuel_rate":0.9},
    "police_suv":{"name":"Police SUV","price":0,"category":"police","faction":"police","seats":5,"max_speed":46,"acceleration":10.0,"fuel_rate":1.0},
    "swat_van":{"name":"SWAT Tactical Van","price":0,"category":"swat","faction":"police","seats":8,"max_speed":39,"acceleration":8.0,"fuel_rate":1.2},
    "army_transport":{"name":"Army Transport","price":0,"category":"army","faction":"army","seats":12,"max_speed":36,"acceleration":7.0,"fuel_rate":1.4},
    "army_suv":{"name":"Army SUV","price":0,"category":"army","faction":"army","seats":5,"max_speed":42,"acceleration":9.0,"fuel_rate":1.0},
    "guard_suv":{"name":"Republican Guard SUV","price":0,"category":"republican_guard","faction":"republican_guard","seats":5,"max_speed":45,"acceleration":10.0,"fuel_rate":1.0},
    "guard_armored":{"name":"Guard Armored Carrier","price":0,"category":"republican_guard","faction":"republican_guard","seats":8,"max_speed":30,"acceleration":5.0,"fuel_rate":1.8},
    "ems_van":{"name":"EMS Ambulance","price":0,"category":"ambulance","faction":"ems","seats":4,"max_speed":43,"acceleration":9.0,"fuel_rate":1.0},
    "fire_engine":{"name":"Fire Engine","price":0,"category":"fire","faction":"ems","seats":6,"max_speed":31,"acceleration":5.5,"fuel_rate":1.7},
    "mechanic_tow":{"name":"Mechanic Tow Truck","price":0,"category":"mechanic","faction":"mechanic","seats":3,"max_speed":34,"acceleration":6.0,"fuel_rate":1.5},
    "taxi_minivan":{"name":"City Taxi Van","price":0,"category":"taxi","faction":"taxi","seats":7,"max_speed":38,"acceleration":7.5,"fuel_rate":1.0},
}
FACTION_FLEET = {
    "police":["police_sedan","police_suv","swat_van"],
    "army":["army_transport","army_suv"],
    "republican_guard":["guard_suv","guard_armored"],
    "ems":["ems_van","fire_engine"],
    "mechanic":["mechanic_tow"],
    "taxi":["taxi_minivan"],
}
def vehicle_payload(v: OwnedVehicle) -> dict:
    return {"id":v.id,"owner_account_id":v.owner_account_id,"model_id":v.model_id,"display_name":v.display_name,"plate":v.plate,"color":v.color,"health":v.health,"fuel":round(v.fuel,2),"odometer":round(v.odometer,2),"stored":v.stored,"locked":v.locked,"wheel_style":v.wheel_style,"engine_level":v.engine_level,"brakes_level":v.brakes_level,"suspension_level":v.suspension_level,"performance_level":v.performance_level,"extras":json.loads(v.extras_json or "[]"),"insurance_until":v.insurance_until,"position":{"x":v.world_x,"y":v.world_y,"z":v.world_z,"heading":v.world_heading}}
PROPERTY_CATALOG = {
    "studio_01": ("استوديو سكني", 25000), "apartment_02": ("شقة عائلية", 65000),
    "villa_01": ("فيلا فاخرة", 240000), "garage_01": ("مرآب خاص", 42000)
}
ITEM_CATALOG = {
    "water": ("ماء", 15), "sandwich": ("شطيرة", 35), "medkit": ("حقيبة إسعاف", 180),
    "repair_kit": ("عدة إصلاح", 250), "phone": ("هاتف", 500),
    "bandage": ("ضماد", 25), "metal_scrap": ("خردة معدنية", 30),
    "toolbox": ("صندوق أدوات", 120), "bread": ("خبز", 12)
}
FACTION_CATALOG = {"police", "army", "republican_guard", "ems", "government", "mechanic", "taxi", "media", "gang"}
JOB_REWARDS = {"delivery_driver": (100, 180), "taxi_driver": (90, 160), "mechanic": (120, 220), "trucker": (180, 300), "farmer": (80, 140),
               "quick_delivery": (850, 850), "quick_mechanic": (1100, 1100), "quick_taxi": (700, 700)}
JOB_XP_REWARDS = {"quick_delivery": 90, "quick_mechanic": 120, "quick_taxi": 75}
JOB_DESTINATIONS = {
    "quick_delivery": {"name": "مركز التداول", "x": 62.0, "z": -28.0, "radius": 18.0},
    "quick_taxi": {"name": "مركز سيارات الأجرة", "x": -82.0, "z": -48.0, "radius": 18.0},
    "quick_mechanic": {"name": "مركز صيانة الميكانيك", "x": 82.0, "z": -63.0, "radius": 18.0},
}
JOB_DEADLINES_SECONDS = {"quick_delivery": 900, "quick_mechanic": 1200, "quick_taxi": 720}

@app.post("/jobs/start")
def start_job(data: Optional[JobIn] = None, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
    if not profile: raise HTTPException(404, "Profile missing")
    allowed_by_profile = {
        "Delivery Driver": {"delivery_driver", "quick_delivery"},
        "Taxi Driver": {"taxi_driver", "quick_taxi"},
        "Mechanic": {"mechanic", "quick_mechanic"},
        "Trucker": {"trucker"},
        "Farmer": {"farmer"},
    }
    permitted = allowed_by_profile.get(profile.job, set())
    default_job = {"Delivery Driver":"delivery_driver", "Taxi Driver":"taxi_driver", "Mechanic":"mechanic", "Trucker":"trucker", "Farmer":"farmer"}.get(profile.job)
    job_id = data.job_id if data else default_job
    if not job_id or job_id not in permitted:
        raise HTTPException(403, "Requested job run does not match your accepted job")
    active = db.scalar(select(JobRun).where(JobRun.account_id == account.id, JobRun.status == "active"))
    if active: raise HTTPException(409, "A job run is already active")
    run = JobRun(account_id=account.id, job_id=job_id, started_at=int(time.time()))
    db.add(run); db.commit(); db.refresh(run)
    return {"run_id":run.id,"job_id":job_id,"started_at":run.started_at}

@app.post("/jobs/complete")
def complete_job(data: JobCompleteIn, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    run = db.scalar(select(JobRun).where(
        JobRun.id == data.run_id, JobRun.account_id == account.id
    ).with_for_update())
    if not run: raise HTTPException(404, "Job run not found")
    if run.status != "active": raise HTTPException(409, "Job run is not active")
    elapsed = int(time.time()) - run.started_at
    if elapsed < 30: raise HTTPException(400, "Job must run for at least 30 seconds")
    deadline = JOB_DEADLINES_SECONDS.get(run.job_id)
    if deadline is not None and elapsed >= deadline:
        run.status, run.completed_at = "expired", int(time.time())
        db.commit()
        raise HTTPException(409, "Quick contract deadline has expired")
    destination = JOB_DESTINATIONS.get(run.job_id)
    if destination:
        session = live_world.by_account.get(account.id)
        if not session:
            raise HTTPException(409, "اتصل بعالم اللعب الجماعي للوصول إلى نقطة التسليم")
        room, ws = session
        entry = live_world.rooms.get(room, {}).get(account.id)
        state = entry.get("state") if entry and entry.get("ws") is ws else None
        if not state:
            raise HTTPException(409, "تعذر التحقق من موقعك الحالي من خادم العالم")
        dx = float(state.get("x", 0.0)) - float(destination["x"])
        dz = float(state.get("z", 0.0)) - float(destination["z"])
        if dx * dx + dz * dz > float(destination["radius"]) ** 2:
            raise HTTPException(409, f"توجه إلى {destination['name']} لإتمام العقد")
    low, high = JOB_REWARDS.get(run.job_id, (50, 80))
    reward = low + (account.id * 17 + run.id * 13) % (high - low + 1)
    profile = db.scalar(select(Profile).where(Profile.account_id == account.id).with_for_update())
    if not profile: raise HTTPException(404, "Profile missing")
    xp_reward = JOB_XP_REWARDS.get(run.job_id, max(5, reward // 10))
    profile.cash += reward; profile.xp += xp_reward
    run.status, run.completed_at, run.reward = "completed", int(time.time()), reward
    db.add(WalletTransaction(account_id=account.id, amount=reward, kind="job_reward", reason=run.job_id))
    progression_result = _v64_progression["record_contract_completion"](db, account.id, run.id)
    db.commit()
    return {"success":True,"reward":reward,"xp_reward":xp_reward,
            "cash":profile.cash,"xp":profile.xp,"progression":progression_result}

@app.post("/jobs/abandon")
def abandon_job(data: JobCompleteIn, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    run = db.scalar(select(JobRun).where(JobRun.id == data.run_id, JobRun.account_id == account.id).with_for_update())
    if not run:
        raise HTTPException(404, "Job run not found")
    if run.status != "active":
        raise HTTPException(409, "Job run is not active")
    run.status = "cancelled"
    run.completed_at = int(time.time())
    db.commit()
    return {"success":True,"run_id":run.id,"status":run.status}

@app.get("/vehicles/catalog")
def vehicle_catalog():
    return [{"id":key,**value,"available_to_players":value["price"] > 0} for key,value in VEHICLE_CATALOG.items()]

@app.get("/vehicles/showrooms")
def vehicle_showrooms():
    """Return civilian vehicle inventory grouped by the public showroom locations."""
    civilian = [
        {"id": key, **value}
        for key, value in VEHICLE_CATALOG.items()
        if value.get("price", 0) > 0 and not value.get("faction")
    ]
    # Keep each advertised dealership separate. In particular, sports and
    # legendary vehicles must never silently fall into the standard showroom.
    groups = {
        "standard": [v for v in civilian if v["category"] not in {"luxury", "sports", "motorcycle", "legendary"}],
        "luxury": [v for v in civilian if v["category"] == "luxury"],
        "sports": [v for v in civilian if v["category"] == "sports"],
        "motorcycles": [v for v in civilian if v["category"] == "motorcycle"],
        "legendary": [v for v in civilian if v["category"] == "legendary"],
    }
    return [
        {"id": showroom_id, "vehicles": vehicles}
        for showroom_id, vehicles in groups.items()
    ]

@app.post("/vehicles/buy")
def buy_vehicle(data: PurchaseIn, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    if data.item_id not in VEHICLE_CATALOG: raise HTTPException(404, "Vehicle not found")
    item = VEHICLE_CATALOG[data.item_id]
    name, price = item["name"], item["price"]
    if price <= 0: raise HTTPException(403, "Faction vehicle is not sold to civilians")
    profile = db.scalar(select(Profile).where(Profile.account_id == account.id).with_for_update())
    if profile.bank < price: raise HTTPException(400, "Insufficient bank balance")
    profile.bank -= price
    plate = "WCS" + secrets.token_hex(3).upper()
    vehicle = OwnedVehicle(owner_account_id=account.id, model_id=data.item_id, display_name=name, plate=plate,world_x=4.0,world_y=0.55,world_z=1.0)
    db.add(vehicle); db.add(WalletTransaction(account_id=account.id, amount=-price, kind="vehicle_purchase", reason=data.item_id)); db.commit(); db.refresh(vehicle)
    return {"success":True,"vehicle_id":vehicle.id,"plate":vehicle.plate,"bank":profile.bank}

@app.get("/properties/catalog")
def property_catalog():
    return [{"id":key,"name":value[0],"price":value[1]} for key,value in PROPERTY_CATALOG.items()]

@app.post("/properties/buy")
def buy_property(data: PurchaseIn, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    if data.item_id not in PROPERTY_CATALOG: raise HTTPException(404, "Property not found")
    name, price = PROPERTY_CATALOG[data.item_id]
    if db.scalar(select(OwnedProperty).where(OwnedProperty.property_key == data.item_id)): raise HTTPException(409, "Property already owned")
    profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
    if profile.bank < price: raise HTTPException(400, "Insufficient bank balance")
    profile.bank -= price
    prop = OwnedProperty(owner_account_id=account.id, property_key=data.item_id, display_name=name)
    db.add(prop); db.add(WalletTransaction(account_id=account.id, amount=-price, kind="property_purchase", reason=data.item_id)); db.commit(); db.refresh(prop)
    return {"success":True,"property_id":prop.id,"bank":profile.bank}

@app.get("/shop/catalog")
def shop_catalog():
    return [{"id":key,"name":value[0],"price":value[1]} for key,value in ITEM_CATALOG.items()]

@app.get("/inventory")
def inventory(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    rows = db.scalars(select(PlayerItem).where(PlayerItem.account_id == account.id)).all()
    return [{"item_id":r.item_id,"name":ITEM_CATALOG.get(r.item_id,(r.item_id,0))[0],"quantity":r.quantity} for r in rows]

@app.post("/shop/buy")
def shop_buy(data: PurchaseIn, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    if data.item_id not in ITEM_CATALOG: raise HTTPException(404, "Item not found")
    name, price = ITEM_CATALOG[data.item_id]
    profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
    if profile.cash < price: raise HTTPException(400, "Insufficient cash")
    item = db.scalar(select(PlayerItem).where(PlayerItem.account_id == account.id, PlayerItem.item_id == data.item_id))
    if item is None: item = PlayerItem(account_id=account.id, item_id=data.item_id, quantity=0); db.add(item)
    item.quantity += 1; profile.cash -= price
    db.add(WalletTransaction(account_id=account.id, amount=-price, kind="shop_purchase", reason=data.item_id)); db.commit()
    return {"success":True,"item":name,"quantity":item.quantity,"cash":profile.cash}

@app.post("/factions/apply")
def faction_apply(data: FactionApplyIn, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    if data.faction_id not in FACTION_CATALOG: raise HTTPException(400, "Faction is not open for applications")
    if data.faction_id == "republican_guard":
        if db.get(GuardPermanentExclusion, account.id):
            raise HTTPException(403, "Republican Guard permanent dismissal: re-entry is prohibited")
    if db.get(FactionMembership, account.id): raise HTTPException(409, "You are already a member of a faction")
    existing = db.scalar(select(FactionApplication).where(FactionApplication.account_id == account.id, FactionApplication.status == "pending"))
    if existing: raise HTTPException(409, "You already have a pending application")
    app_row = FactionApplication(account_id=account.id, faction_id=data.faction_id, note=data.note.strip())
    db.add(app_row); db.commit(); db.refresh(app_row)
    return {"success":True,"application_id":app_row.id,"status":app_row.status}

@app.get("/admin/faction-applications")
def faction_applications(actor: Account = Depends(admin_account), db: Session = Depends(db_dep)):
    rows = db.scalars(select(FactionApplication).where(FactionApplication.status == "pending").order_by(FactionApplication.id.asc()).limit(100)).all()
    return [{"id":r.id,"account_id":r.account_id,"faction_id":r.faction_id,"note":r.note} for r in rows]

@app.patch("/admin/faction-applications/{application_id}")
def review_faction_application(application_id: int, data: FactionReviewIn, actor: Account = Depends(admin_account), db: Session = Depends(db_dep)):
    row = db.get(FactionApplication, application_id)
    if not row or row.status != "pending": raise HTTPException(404, "Pending application not found")
    row.status, row.reviewed_by = data.status, actor.id
    if data.status == "approved":
        if row.faction_id == "republican_guard":
            if db.get(GuardPermanentExclusion, row.account_id):
                raise HTTPException(403, "Republican Guard permanent dismissal: re-entry is prohibited")
        if db.get(FactionMembership, row.account_id): raise HTTPException(409, "Applicant already belongs to a faction")
        profile = db.scalar(select(Profile).where(Profile.account_id == row.account_id))
        if profile:
            profile.faction = row.faction_id
            membership = db.get(FactionMembership, row.account_id)
            if membership is None: db.add(FactionMembership(account_id=row.account_id, faction_id=row.faction_id, rank=1))
            else: membership.faction_id, membership.rank = row.faction_id, 1
    db.add(AdminAudit(actor_account_id=actor.id, target_account_id=row.account_id, action="faction_"+data.status, reason="Faction application #"+str(row.id)))
    db.commit()
    return {"success":True,"status":row.status}


@app.post("/chat/messages")
def send_chat_message(data: ChatIn, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    allowed_channels = {"general", "faction", "gang", "nearby", "buy_sell", "private"}
    if data.channel not in allowed_channels: raise HTTPException(400, "Unknown chat channel")
    now = int(time.time())
    mute = db.scalar(select(Punishment).where(Punishment.target_account_id == account.id, Punishment.action == "mute", Punishment.active == True))
    if mute and (mute.expires_at == 0 or mute.expires_at > now): raise HTTPException(403, "You are muted")
    profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
    if data.channel == "faction" and (not profile or profile.faction == "Civilian"): raise HTTPException(403, "Faction chat unavailable")
    if data.channel == "gang" and (not profile or profile.faction != "gang"): raise HTTPException(403, "Gang chat unavailable")
    if data.channel == "nearby" and not db.get(PlayerState, account.id): raise HTTPException(409, "Enter the world before using local chat")
    if data.channel == "private":
        if not data.recipient_account_id or not db.get(Account, data.recipient_account_id): raise HTTPException(404, "Private recipient not found")
    row = ChatMessage(sender_account_id=account.id, recipient_account_id=data.recipient_account_id, channel=data.channel, message=data.message.strip())
    db.add(row); db.commit(); db.refresh(row)
    return {"success":True,"message_id":row.id,"created_at":row.created_at.isoformat()}

@app.get("/chat/messages")
def get_chat_messages(channel: str = "general", account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    if channel == "private":
        rows = db.scalars(select(ChatMessage).where(ChatMessage.channel == "private", ((ChatMessage.sender_account_id == account.id) | (ChatMessage.recipient_account_id == account.id))).order_by(ChatMessage.id.desc()).limit(50)).all()
    elif channel == "nearby":
        own_position = db.get(PlayerState, account.id)
        if not own_position:
            return []
        recent_cutoff = datetime.fromtimestamp(time.time() - 60, timezone.utc)
        rows = db.scalars(select(ChatMessage).join(PlayerState, PlayerState.account_id == ChatMessage.sender_account_id).where(
            ChatMessage.channel == "nearby", ChatMessage.created_at >= recent_cutoff,
            ((PlayerState.x - own_position.x) * (PlayerState.x - own_position.x) + (PlayerState.z - own_position.z) * (PlayerState.z - own_position.z)) <= 1225.0,
            PlayerState.y.between(own_position.y - 12.0, own_position.y + 12.0)
        ).order_by(ChatMessage.id.desc()).limit(50)).all()
    else:
        rows = db.scalars(select(ChatMessage).where(ChatMessage.channel == channel).order_by(ChatMessage.id.desc()).limit(50)).all()
    return [{"id":r.id,"sender_account_id":r.sender_account_id,"recipient_account_id":r.recipient_account_id,"channel":r.channel,"message":r.message,"created_at":r.created_at.isoformat()} for r in reversed(rows)]


# V12: social, emergency, justice, auction, business, housing and survival systems.
@app.post("/friends/request")
def friend_request(data: FriendIn, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    if data.account_id == account.id or not db.get(Account, data.account_id): raise HTTPException(400, "Invalid friend account")
    existing = db.scalar(select(Friendship).where(((Friendship.requester_id == account.id) & (Friendship.addressee_id == data.account_id)) | ((Friendship.requester_id == data.account_id) & (Friendship.addressee_id == account.id))))
    if existing:
        if existing.status == "rejected": existing.requester_id, existing.addressee_id, existing.status = account.id, data.account_id, "pending"; db.commit(); return {"success":True,"status":"pending"}
        raise HTTPException(409, "Friend request already exists")
    db.add(Friendship(requester_id=account.id, addressee_id=data.account_id)); db.commit()
    return {"success":True,"status":"pending"}

@app.get("/friends")
def friends(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    rows = db.scalars(select(Friendship).where(((Friendship.requester_id == account.id) | (Friendship.addressee_id == account.id)) & (Friendship.status.in_(["pending","accepted"]))).order_by(Friendship.id.desc()).limit(100)).all()
    return [{"id":r.id,"account_id":r.addressee_id if r.requester_id == account.id else r.requester_id,"status":r.status,"incoming":r.addressee_id == account.id} for r in rows]

@app.patch("/friends/{request_id}")
def friend_review(request_id: int, data: FriendReviewIn, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    row=db.get(Friendship,request_id)
    if not row or row.addressee_id != account.id or row.status != "pending": raise HTTPException(404,"Incoming request not found")
    row.status = "accepted" if data.decision == "accept" else "rejected"; db.commit()
    return {"success":True,"status":row.status}

@app.post("/dispatch/calls")
def create_dispatch(data: DispatchIn, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    row=DispatchCall(caller_id=account.id,service=data.service,description=data.description.strip(),x=data.x,y=data.y,z=data.z)
    db.add(row); db.commit(); db.refresh(row)
    return {"success":True,"call_id":row.id,"status":row.status}

@app.get("/dispatch/calls")
def dispatch_calls(service: str, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    profile=db.scalar(select(Profile).where(Profile.account_id==account.id))
    if service == "police":
        require_v23_capability(account, db, "dispatch.respond", "police")
    elif service == "ems":
        require_v23_capability(account, db, "ems.dispatch", "ems")
    else:
        allowed={"mechanic":"Mechanic","security":"republican_guard"}
        if not profile or profile.faction.lower() != allowed.get(service,"__none__").lower():
            raise HTTPException(403,"Service faction access required")
    rows=db.scalars(select(DispatchCall).where(DispatchCall.service==service,DispatchCall.status.in_(["open","accepted"])).order_by(DispatchCall.id.desc()).limit(100)).all()
    return [{"id":r.id,"caller_id":r.caller_id,"description":r.description,"position":{"x":r.x,"y":r.y,"z":r.z},"status":r.status,"assigned_to":r.assigned_to} for r in rows]

@app.patch("/dispatch/calls/{call_id}")
def update_dispatch(call_id:int,data:DispatchUpdateIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    row=db.get(DispatchCall,call_id)
    if not row: raise HTTPException(404,"Call not found")
    profile=db.scalar(select(Profile).where(Profile.account_id==account.id))
    if row.service == "police":
        require_v23_capability(account, db, "dispatch.respond", "police")
    elif row.service == "ems":
        require_v23_capability(account, db, "ems.dispatch", "ems")
    else:
        expected={"mechanic":"Mechanic","security":"republican_guard"}.get(row.service)
        if not profile or (profile.faction.lower()!=str(expected).lower() and account.role not in ("owner","administrator","senior_admin")):
            raise HTTPException(403,"Not authorized for this call")
    if data.status=="accepted" and row.assigned_to not in (None,account.id): raise HTTPException(409,"Call already assigned")
    row.status=data.status; row.assigned_to=account.id if data.status=="accepted" else row.assigned_to
    db.commit(); return {"success":True,"status":row.status}

@app.post("/court/cases")
def file_case(data:CourtCaseIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    require_v23_capability(account, db, "police.investigate", "police", unit_id="investigations")
    if not db.get(Account,data.defendant_id): raise HTTPException(404,"Defendant not found")
    row=CourtCase(defendant_id=data.defendant_id,filed_by=account.id,charge=data.charge.strip(),details=data.details.strip())
    db.add(row); db.commit(); db.refresh(row); return {"success":True,"case_id":row.id}

@app.post("/court/cases/{case_id}/evidence")
def add_evidence(case_id:int,data:EvidenceIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    case=db.get(CourtCase,case_id)
    if not case: raise HTTPException(404,"Case not found")
    if account.role not in ("owner","administrator","senior_admin"):
        require_v23_capability(account, db, "police.evidence", "police", unit_id="investigations")
    row=EvidenceRecord(case_id=case_id,submitted_by=account.id,evidence_type=data.evidence_type,description=data.description.strip()); db.add(row); db.commit(); db.refresh(row)
    return {"success":True,"evidence_id":row.id}

@app.get("/court/cases")
def court_cases(account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    member=db.get(FactionMembership,account.id)
    unit=db.get(FactionMemberUnit,account.id)
    can_review_police_cases=bool(member and member.faction_id=="police" and member.rank>=5 and unit and unit.unit_id=="investigations")
    if can_review_police_cases or account.role in ("owner","administrator","senior_admin"):
        rows=db.scalars(select(CourtCase).order_by(CourtCase.id.desc()).limit(200)).all()
    else:
        rows=db.scalars(select(CourtCase).where((CourtCase.defendant_id==account.id)|(CourtCase.filed_by==account.id)).order_by(CourtCase.id.desc()).limit(100)).all()
    return [{"id":r.id,"defendant_id":r.defendant_id,"filed_by":r.filed_by,"charge":r.charge,"details":r.details,"fine":r.fine,"jail_seconds":r.jail_seconds,"status":r.status} for r in rows]

@app.patch("/admin/court/cases/{case_id}")
def decide_case(case_id:int,data:CourtDecisionIn,actor:Account=Depends(admin_account),db:Session=Depends(db_dep)):
    row=db.get(CourtCase,case_id)
    if not row or row.status!="pending": raise HTTPException(404,"Pending case not found")
    row.status=data.decision
    if data.decision=="guilty":
        profile=db.scalar(select(Profile).where(Profile.account_id==row.defendant_id))
        if profile:
            if profile.cash>=data.fine: profile.cash-=data.fine
            else: profile.bank=max(0,profile.bank-(data.fine-profile.cash)); profile.cash=0
            profile.jail_until=max(profile.jail_until,int(time.time())+data.jail_seconds)
            if data.fine: db.add(WalletTransaction(account_id=row.defendant_id,amount=-data.fine,kind="court_fine",reason=f"Case #{row.id}"))
            if data.jail_seconds>0 and "V23PoliceCustody" in globals():
                now=int(time.time()); custody=globals()["V23PoliceCustody"]
                custody_row=db.get(custody,row.defendant_id)
                if custody_row is None:
                    custody_row=custody(target_account_id=row.defendant_id,booked_by=actor.id,reason=f"حكم قضائي — القضية #{row.id}: {row.charge}",started_at=now,expires_at=profile.jail_until,status="active")
                    db.add(custody_row)
                else:
                    custody_row.booked_by=actor.id; custody_row.reason=f"حكم قضائي — القضية #{row.id}: {row.charge}"; custody_row.started_at=now; custody_row.expires_at=profile.jail_until; custody_row.status="active"; custody_row.released_by=None; custody_row.released_at=None
        row.fine=data.fine; row.jail_seconds=data.jail_seconds
    db.add(AdminAudit(actor_account_id=actor.id,target_account_id=row.defendant_id,action="court_"+data.decision,reason=f"Case #{row.id}: {row.charge}")); db.commit()
    return {"success":True,"status":row.status,"fine":row.fine,"jail_seconds":row.jail_seconds}

@app.post("/auction/listings")
def auction_create(data:AuctionCreateIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    if data.item_type=="vehicle":
        item=db.scalar(select(OwnedVehicle).where(OwnedVehicle.id==data.item_id).with_for_update())
        if not item or item.owner_account_id!=account.id or not item.stored: raise HTTPException(404,"Stored owned vehicle not found")
        now=int(time.time()); ref=str(item.id)
        active=db.scalar(select(AuctionListing).where(AuctionListing.item_type=="vehicle",AuctionListing.item_ref==ref,AuctionListing.status=="open"))
        offer=db.scalar(select(VehicleSaleOffer).where(VehicleSaleOffer.vehicle_id==item.id,VehicleSaleOffer.status=="pending",VehicleSaleOffer.expires_at>now))
        if active or offer: raise HTTPException(409,"Vehicle already has an active sale or auction")
        item.stored=False; item.locked=True; item.lease_token=None; item.lease_until=0
    else:
        item=db.get(OwnedProperty,data.item_id)
        if not item or item.owner_account_id!=account.id: raise HTTPException(404,"Owned property not found")
        ref=str(item.id)
    row=AuctionListing(seller_id=account.id,item_type=data.item_type,item_ref=ref,title=data.title.strip(),start_price=data.start_price,buy_now_price=data.buy_now_price,ends_at=int(time.time())+data.duration_hours*3600)
    db.add(row); db.commit(); db.refresh(row); return {"success":True,"listing_id":row.id,"ends_at":row.ends_at}

@app.get("/auction/listings")
def auction_list(db:Session=Depends(db_dep)):
    rows=db.scalars(select(AuctionListing).where(AuctionListing.status=="open",AuctionListing.ends_at>int(time.time())).order_by(AuctionListing.id.desc()).limit(100)).all()
    return [{"id":r.id,"seller_id":r.seller_id,"item_type":r.item_type,"title":r.title,"start_price":r.start_price,"highest_bid":r.highest_bid,"buy_now_price":r.buy_now_price,"ends_at":r.ends_at} for r in rows]

@app.post("/auction/listings/{listing_id}/bid")
def auction_bid(listing_id:int,data:AuctionBidIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    row=db.scalar(select(AuctionListing).where(AuctionListing.id==listing_id).with_for_update())
    now=int(time.time())
    if not row or row.status!="open" or row.ends_at<=now: raise HTTPException(404,"Auction is closed")
    if row.seller_id==account.id: raise HTTPException(400,"Cannot bid on own listing")
    if row.item_type=="vehicle":
        item=db.scalar(select(OwnedVehicle).where(OwnedVehicle.id==int(row.item_ref)).with_for_update())
        if not item or item.owner_account_id!=row.seller_id or item.stored or item.lease_token or item.lease_until>now: raise HTTPException(409,"Auction vehicle is no longer safely listed by its seller")
    minimum=max(row.start_price,row.highest_bid+1)
    if data.amount<minimum: raise HTTPException(400,f"Minimum bid is {minimum}")
    bidder=db.scalar(select(Profile).where(Profile.account_id==account.id)); old=None
    if not bidder or bidder.bank<data.amount: raise HTTPException(400,"Insufficient bank balance")
    old_bid = row.highest_bid
    old_bidder_id = row.highest_bidder_id
    if old_bidder_id:
        old=db.scalar(select(Profile).where(Profile.account_id==old_bidder_id))
        if old: old.bank+=old_bid
    bidder.bank-=data.amount; row.highest_bid=data.amount; row.highest_bidder_id=account.id
    db.add(WalletTransaction(account_id=account.id,amount=-data.amount,kind="auction_escrow",reason=f"Auction #{row.id}"))
    if old_bidder_id: db.add(WalletTransaction(account_id=old_bidder_id,amount=old_bid,kind="auction_refund",reason=f"Outbid on auction #{row.id}"))
    db.commit(); return {"success":True,"highest_bid":row.highest_bid}

@app.post("/auction/listings/{listing_id}/buy-now")
def auction_buy_now(listing_id:int,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    row=db.scalar(select(AuctionListing).where(AuctionListing.id==listing_id).with_for_update())
    if not row or row.status!="open" or row.ends_at<=int(time.time()) or row.buy_now_price<=0: raise HTTPException(404,"Buy-now unavailable")
    if row.seller_id==account.id: raise HTTPException(400,"Cannot buy own listing")
    auction_vehicle=None
    if row.item_type=="vehicle":
        auction_vehicle=db.scalar(select(OwnedVehicle).where(OwnedVehicle.id==int(row.item_ref)).with_for_update())
        if not auction_vehicle or auction_vehicle.owner_account_id!=row.seller_id or auction_vehicle.stored or auction_vehicle.lease_token or auction_vehicle.lease_until>int(time.time()): raise HTTPException(409,"Auction vehicle is no longer safely listed by its seller")
    buyer=db.scalar(select(Profile).where(Profile.account_id==account.id))
    if not buyer or buyer.bank<row.buy_now_price: raise HTTPException(400,"Insufficient bank balance")
    seller=db.scalar(select(Profile).where(Profile.account_id==row.seller_id))
    if row.highest_bidder_id:
        previous=db.scalar(select(Profile).where(Profile.account_id==row.highest_bidder_id))
        if previous: previous.bank+=row.highest_bid
    buyer.bank-=row.buy_now_price; seller.bank+=row.buy_now_price
    if row.item_type=="vehicle":
        auction_vehicle.owner_account_id=account.id; auction_vehicle.stored=True; auction_vehicle.locked=True; auction_vehicle.lease_token=None; auction_vehicle.lease_until=0
    else:
        obj=db.get(OwnedProperty,int(row.item_ref)); obj.owner_account_id=account.id
    row.status="sold"; db.add(WalletTransaction(account_id=account.id,amount=-row.buy_now_price,kind="auction_purchase",reason=f"Auction #{row.id}")); db.add(WalletTransaction(account_id=row.seller_id,amount=row.buy_now_price,kind="auction_sale",reason=f"Auction #{row.id}")); db.commit()
    return {"success":True,"status":"sold","price":row.buy_now_price}

@app.get("/business/catalog")
def business_catalog():
    return [{"id":"market_01","name":"Mini Market","price":250000},{"id":"garage_01","name":"Auto Garage","price":400000},{"id":"cafe_01","name":"City Cafe","price":320000},{"id":"fuel_01","name":"Fuel Station","price":650000}]

@app.post("/business/buy")
def business_buy(data:BusinessBuyIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    catalog={"market_01":("Mini Market",250000),"garage_01":("Auto Garage",400000),"cafe_01":("City Cafe",320000),"fuel_01":("Fuel Station",650000)}
    if data.business_id not in catalog: raise HTTPException(404,"Business not found")
    if db.scalar(select(BusinessOwnership).where(BusinessOwnership.business_key==data.business_id)): raise HTTPException(409,"Business already owned")
    profile=db.scalar(select(Profile).where(Profile.account_id==account.id)); name,price=catalog[data.business_id]
    if not profile or profile.bank<price: raise HTTPException(400,"Insufficient bank balance")
    profile.bank-=price; row=BusinessOwnership(owner_id=account.id,business_key=data.business_id,name=name); db.add(row); db.add(WalletTransaction(account_id=account.id,amount=-price,kind="business_purchase",reason=data.business_id)); db.commit(); db.refresh(row)
    return {"success":True,"business_id":row.id,"bank":profile.bank}

@app.get("/business/mine")
def business_mine(account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    rows=db.scalars(select(BusinessOwnership).where(BusinessOwnership.owner_id==account.id)).all()
    return [{"id":r.id,"business_key":r.business_key,"name":r.name,"balance":r.balance,"level":r.level} for r in rows]

@app.post("/needs/update")
def update_needs(data:NeedsUpdateIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    row=db.get(PlayerNeeds,account.id)
    now=int(time.time())
    if not row: row=PlayerNeeds(account_id=account.id,hunger=100,thirst=100,last_update=now); db.add(row)
    else:
        elapsed=max(0,now-row.last_update); decay=min(100,elapsed//900)
        row.hunger=max(0,row.hunger-decay); row.thirst=max(0,row.thirst-decay*2)
    row.hunger=max(0,min(100,row.hunger+data.hunger_delta)); row.thirst=max(0,min(100,row.thirst+data.thirst_delta)); row.last_update=now; db.commit()
    return {"hunger":row.hunger,"thirst":row.thirst,"updated_at":row.last_update}

@app.get("/needs")
def get_needs(account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    row=db.get(PlayerNeeds,account.id)
    if not row: row=PlayerNeeds(account_id=account.id,last_update=int(time.time())); db.add(row); db.commit()
    elapsed=max(0,int(time.time())-row.last_update); decay=min(100,elapsed//900)
    return {"hunger":max(0,row.hunger-decay),"thirst":max(0,row.thirst-decay*2)}

@app.post("/properties/{property_id}/furniture")
def place_furniture(property_id:int,data:FurnitureIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    prop=db.get(OwnedProperty,property_id)
    if not prop or prop.owner_account_id!=account.id: raise HTTPException(404,"Owned property not found")
    allowed={"sofa","bed","table","chair","wardrobe","tv","lamp","plant","safe"}
    if data.item_id not in allowed: raise HTTPException(400,"Furniture item unavailable")
    count=db.scalar(select(PropertyFurniture).where(PropertyFurniture.property_id==property_id))
    rows=db.scalars(select(PropertyFurniture).where(PropertyFurniture.property_id==property_id)).all()
    if len(rows)>=40: raise HTTPException(400,"Furniture limit reached")
    row=PropertyFurniture(property_id=property_id,item_id=data.item_id,x=data.x,y=data.y,z=data.z,rotation=data.rotation); db.add(row); db.commit(); db.refresh(row)
    return {"success":True,"furniture_id":row.id}

@app.get("/properties/{property_id}/furniture")
def list_furniture(property_id:int,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    prop=db.get(OwnedProperty,property_id)
    if not prop or prop.owner_account_id!=account.id: raise HTTPException(404,"Owned property not found")
    rows=db.scalars(select(PropertyFurniture).where(PropertyFurniture.property_id==property_id)).all()
    return [{"id":r.id,"item_id":r.item_id,"x":r.x,"y":r.y,"z":r.z,"rotation":r.rotation} for r in rows]


@app.post("/auction/settle-expired")
def settle_expired_auctions(actor:Account=Depends(admin_account),db:Session=Depends(db_dep)):
    now=int(time.time()); rows=db.scalars(select(AuctionListing).where(AuctionListing.status=="open",AuctionListing.ends_at<=now).with_for_update()).all(); settled=[]
    for row in rows:
        if row.highest_bidder_id:
            seller=db.scalar(select(Profile).where(Profile.account_id==row.seller_id)); buyer=db.scalar(select(Profile).where(Profile.account_id==row.highest_bidder_id))
            if seller and buyer:
                if row.item_type=="vehicle":
                    obj=db.scalar(select(OwnedVehicle).where(OwnedVehicle.id==int(row.item_ref)).with_for_update())
                    if obj and obj.owner_account_id==row.seller_id and not obj.stored and not obj.lease_token and obj.lease_until<=now:
                        obj.owner_account_id=row.highest_bidder_id; obj.stored=True; obj.locked=True; obj.lease_token=None; obj.lease_until=0
                        seller.bank+=row.highest_bid; row.status="sold"
                        db.add(WalletTransaction(account_id=row.seller_id,amount=row.highest_bid,kind="auction_sale",reason=f"Auction #{row.id}"))
                    else:
                        buyer.bank+=row.highest_bid; row.status="cancelled"
                        db.add(WalletTransaction(account_id=row.highest_bidder_id,amount=row.highest_bid,kind="auction_refund",reason=f"Invalid vehicle auction #{row.id}"))
                else:
                    obj=db.get(OwnedProperty,int(row.item_ref))
                    if obj and obj.owner_account_id==row.seller_id:
                        obj.owner_account_id=row.highest_bidder_id; seller.bank+=row.highest_bid; row.status="sold"
                        db.add(WalletTransaction(account_id=row.seller_id,amount=row.highest_bid,kind="auction_sale",reason=f"Auction #{row.id}"))
                    else:
                        buyer.bank+=row.highest_bid; row.status="cancelled"
                        db.add(WalletTransaction(account_id=row.highest_bidder_id,amount=row.highest_bid,kind="auction_refund",reason=f"Invalid property auction #{row.id}"))
            else: row.status="cancelled"
        else:
            if row.item_type=="vehicle":
                obj=db.scalar(select(OwnedVehicle).where(OwnedVehicle.id==int(row.item_ref)).with_for_update())
                if obj and obj.owner_account_id==row.seller_id:
                    obj.stored=True; obj.locked=True; obj.lease_token=None; obj.lease_until=0
            row.status="expired"
        settled.append({"listing_id":row.id,"status":row.status})
    db.commit(); return {"success":True,"settled":settled}


def _faction_leave_leader_threshold(faction_id: str) -> int:
    return {"police": 12, "army": 12, "ems": 12, "republican_guard": 12}.get(faction_id, 999)


def _expire_faction_leave(db: Session, account_id: int, now: int) -> None:
    leave = db.scalar(select(FactionLeave).where(
        FactionLeave.account_id == account_id, FactionLeave.status == "approved",
        FactionLeave.ends_at > 0, FactionLeave.ends_at <= now
    ).order_by(FactionLeave.id.desc()).limit(1))
    if not leave:
        return
    leave.status = "ended"
    appearance = db.get(CharacterAppearance, account_id)
    try:
        snapshot = json.loads(leave.appearance_snapshot or "{}")
    except Exception:
        snapshot = {}
    if appearance and isinstance(snapshot, dict):
        appearance.outfit_json = json.dumps(snapshot.get("outfit", {}))
        appearance.updated_at = datetime.now(timezone.utc)
    membership = db.get(FactionMembership, account_id)
    if membership:
        # The approved leave is a temporary civilian state. On expiry, resume
        # official duty so the rank/unit uniform is restored by the client.
        membership.on_duty = True
        db.add(V23FactionAttendance(account_id=account_id, faction_id=leave.faction_id, started_at=now))
    db.add(FactionActionLog(account_id=account_id, faction_id=leave.faction_id,
        action_key="faction.leave_ended", details=f"leave_id={leave.id};official_duty_resumed=true"))
    db.commit()


@app.post("/factions/leave/request")
def faction_leave_request(data: FactionLeaveRequestIn, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    member = db.get(FactionMembership, account.id)
    if not member:
        raise HTTPException(403, "Approved faction membership required")
    if _faction_leave_leader_threshold(member.faction_id) >= 999:
        raise HTTPException(403, "Faction leave workflow is not configured for this faction")
    if member.on_duty:
        raise HTTPException(409, "Go off duty before requesting leave")
    now = int(time.time())
    _expire_faction_leave(db, account.id, now)
    active = db.scalar(select(FactionLeave).where(
        FactionLeave.account_id == account.id, FactionLeave.status.in_(["pending", "approved"])
    ).order_by(FactionLeave.id.desc()).limit(1))
    if active:
        raise HTTPException(409, "A pending or active leave already exists")
    row = FactionLeave(account_id=account.id, faction_id=member.faction_id,
        reason=data.reason.strip(), duration_hours=data.duration_hours,
        status="pending", requested_at=now)
    db.add(row)
    db.add(FactionActionLog(account_id=account.id, faction_id=member.faction_id,
        action_key="faction.leave_requested", details=f"hours={data.duration_hours}"))
    db.commit(); db.refresh(row)
    return {"success": True, "leave_id": row.id, "status": row.status,
        "duration_hours": row.duration_hours, "requested_at": row.requested_at}


@app.get("/factions/leave")
def faction_leave_status(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    now = int(time.time())
    _expire_faction_leave(db, account.id, now)
    row = db.scalar(select(FactionLeave).where(FactionLeave.account_id == account.id)
        .order_by(FactionLeave.id.desc()).limit(1))
    if not row:
        return {"has_leave": False, "on_leave": False}
    return {"has_leave": True, "leave_id": row.id, "status": row.status,
        "on_leave": row.status == "approved" and row.starts_at <= now < row.ends_at,
        "faction_id": row.faction_id, "reason": row.reason,
        "starts_at": row.starts_at, "ends_at": row.ends_at}


@app.get("/factions/leave/pending")
def faction_leave_pending(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    member = db.get(FactionMembership, account.id)
    if not member or member.rank < _faction_leave_leader_threshold(member.faction_id):
        raise HTTPException(403, "Faction senior command permission required")
    rows = db.scalars(select(FactionLeave).where(
        FactionLeave.faction_id == member.faction_id, FactionLeave.status == "pending"
    ).order_by(FactionLeave.requested_at.asc()).limit(100)).all()
    return {"requests": [{"leave_id": r.id, "account_id": r.account_id,
        "reason": r.reason, "duration_hours": r.duration_hours,
        "requested_at": r.requested_at} for r in rows]}


@app.post("/factions/leave/{leave_id}/review")
def faction_leave_review(leave_id: int, data: FactionLeaveReviewIn,
    account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    actor = db.get(FactionMembership, account.id)
    if not actor or actor.rank < _faction_leave_leader_threshold(actor.faction_id):
        raise HTTPException(403, "Faction senior command permission required")
    row = db.get(FactionLeave, leave_id)
    if not row or row.faction_id != actor.faction_id:
        raise HTTPException(404, "Leave request not found in your faction")
    if row.status != "pending":
        raise HTTPException(409, "Leave request has already been reviewed")
    target = db.get(FactionMembership, row.account_id)
    if not target or target.faction_id != actor.faction_id:
        raise HTTPException(409, "Faction membership changed after request")
    if row.account_id == account.id:
        raise HTTPException(403, "You cannot review your own faction leave request")
    if actor.rank <= target.rank:
        raise HTTPException(403, "Only a higher-ranked command member can review this leave request")
    now = int(time.time())
    if data.decision == "approve":
        if target.on_duty:
            raise HTTPException(409, "Member must be off duty before leave approval")
        appearance = db.get(CharacterAppearance, row.account_id)
        try:
            outfit = json.loads(appearance.outfit_json or "{}") if appearance else {}
        except Exception:
            outfit = {}
        row.appearance_snapshot = json.dumps({"outfit": outfit if isinstance(outfit, dict) else {}})
        row.status = "approved"; row.starts_at = now
        row.ends_at = now + row.duration_hours * 3600
        target.on_duty = False
    else:
        row.status = "rejected"
    row.reviewed_by = account.id; row.reviewed_at = now
    db.add(FactionActionLog(account_id=account.id, faction_id=actor.faction_id,
        action_key=f"faction.leave_{data.decision}", target_account_id=row.account_id,
        details=f"leave_id={row.id};hours={row.duration_hours}"))
    db.commit()
    return {"success": True, "leave_id": row.id, "status": row.status,
        "starts_at": row.starts_at, "ends_at": row.ends_at}


@app.post("/factions/resign")
def faction_resign(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    member = db.get(FactionMembership, account.id)
    if not member or member.faction_id not in {"army", "police"}:
        raise HTTPException(403, "Only Army or Police members can resign through this workflow")
    if member.on_duty:
        raise HTTPException(409, "End faction duty before resigning")
    if member.rank >= 5:
        career = db.scalar(select(FactionCareerRecord).where(
            FactionCareerRecord.account_id == account.id,
            FactionCareerRecord.faction_id == member.faction_id))
        if career is None:
            db.add(FactionCareerRecord(account_id=account.id, faction_id=member.faction_id,
                highest_rank=member.rank, updated_at=int(time.time())))
        elif member.rank > career.highest_rank:
            career.highest_rank = member.rank
            career.updated_at = int(time.time())
    old_faction = member.faction_id
    db.delete(member)
    unit = db.get(FactionMemberUnit, account.id)
    if unit: db.delete(unit)
    profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
    if profile: profile.faction = "Civilian"
    db.add(FactionActionLog(account_id=account.id, faction_id=old_faction,
        action_key="faction.resigned", details="Voluntary resignation; career rank preserved"))
    db.commit()
    return {"success": True, "resigned_from": old_faction, "career_rank_preserved": True}

@app.post("/factions/duty")
def faction_duty(account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    row=db.get(FactionMembership,account.id)
    if not row:
        profile=db.scalar(select(Profile).where(Profile.account_id==account.id))
        if profile and profile.faction.lower() not in ("civilian", "none", ""):
            canonical={"police":"police","ems":"ems","army":"army","republican_guard":"republican_guard"}.get(profile.faction.lower(), profile.faction)
            row=FactionMembership(account_id=account.id,faction_id=canonical,rank=1); db.add(row); db.flush()
        else: raise HTTPException(403,"You are not in a faction")
    now=int(time.time())
    _expire_faction_leave(db, account.id, now)
    active_leave = db.scalar(select(FactionLeave).where(
        FactionLeave.account_id == account.id, FactionLeave.status == "approved",
        FactionLeave.starts_at <= now, FactionLeave.ends_at > now
    ).order_by(FactionLeave.id.desc()).limit(1))
    if active_leave and not row.on_duty:
        raise HTTPException(403, "Cannot return to duty before approved leave ends")
    row.on_duty=not row.on_duty
    if row.on_duty:
        attendance=V23FactionAttendance(account_id=account.id,faction_id=row.faction_id,started_at=now)
        db.add(attendance)
    else:
        active=db.scalar(select(V23FactionAttendance).where(V23FactionAttendance.account_id==account.id,V23FactionAttendance.ended_at.is_(None)).order_by(V23FactionAttendance.id.desc()).limit(1))
        if active:
            active.ended_at=now; active.duration_seconds=max(0,now-active.started_at)
    db.commit(); return {"on_duty":row.on_duty,"faction":row.faction_id,"rank":row.rank}

@app.get("/factions/membership")
def faction_membership(account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    _expire_faction_leave(db, account.id, int(time.time()))
    row=db.get(FactionMembership,account.id)
    if not row:
        profile=db.scalar(select(Profile).where(Profile.account_id==account.id))
        if profile and profile.faction.lower() not in ("civilian", "none", ""):
            row=FactionMembership(account_id=account.id,faction_id=profile.faction,rank=1); db.add(row); db.commit()
        else: return {"member":False}
    unit = db.get(FactionMemberUnit, account.id)
    leave = db.scalar(select(FactionLeave).where(FactionLeave.account_id == account.id).order_by(FactionLeave.id.desc()).limit(1))
    now = int(time.time())
    on_leave = bool(leave and leave.status == "approved" and leave.starts_at <= now < leave.ends_at)
    return {"member":True,"faction":row.faction_id,"rank":row.rank,
        "unit_id":unit.unit_id if unit else "general","on_duty":row.on_duty,
        "on_leave":on_leave,"leave_status":leave.status if leave else "none",
        "leave_ends_at":leave.ends_at if on_leave else 0}

@app.post("/factions/salary")
def faction_salary(account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    row=db.get(FactionMembership,account.id)
    if not row or not row.on_duty: raise HTTPException(403,"Go on duty before claiming salary")
    now=int(time.time())
    if now-row.last_salary<3600: raise HTTPException(429,"Faction salary is available once per hour")
    salary_cfg=V23_FACTIONS.get(row.faction_id)
    if salary_cfg:
        bands=salary_cfg["salary"]
        amount=bands[min(max(0,row.rank-1),len(bands)-1)]
    else:
        salary_table={"mechanic":[250,350,500,650,800],"taxi":[200,300,400,500,600]}
        bands=salary_table.get(row.faction_id,[200,300,400,500,600]); amount=bands[min(row.rank-1,len(bands)-1)]
    profile=db.scalar(select(Profile).where(Profile.account_id==account.id)); profile.cash+=amount; row.last_salary=now
    db.add(WalletTransaction(account_id=account.id,amount=amount,kind="faction_salary",reason=row.faction_id)); db.commit()
    return {"success":True,"amount":amount,"cash":profile.cash,"next_salary_in":3600}

@app.patch("/admin/factions/rank")
def set_faction_rank(data:FactionRankIn,actor:Account=Depends(admin_account),db:Session=Depends(db_dep)):
    row=db.get(FactionMembership,data.account_id)
    if not row: raise HTTPException(404,"Faction member not found")
    faction_def=FACTION_REFERENCE_CATALOG.get(row.faction_id)
    # Official four factions use public ranks 0..13, stored as legacy 1..14.
    max_rank = 14 if row.faction_id in {"police", "army", "republican_guard", "ems"} else (len(faction_def["ranks"]) if faction_def else 10)
    if data.rank < 1 or data.rank > max_rank: raise HTTPException(400,f"Rank exceeds faction maximum ({max_rank})")
    row.rank=data.rank
    if row.faction_id in {"army", "police"} and data.rank >= 5:
        career = db.scalar(select(FactionCareerRecord).where(
            FactionCareerRecord.account_id == data.account_id,
            FactionCareerRecord.faction_id == row.faction_id))
        if career is None:
            db.add(FactionCareerRecord(account_id=data.account_id, faction_id=row.faction_id,
                highest_rank=data.rank, updated_at=int(time.time())))
        elif data.rank > career.highest_rank:
            career.highest_rank = data.rank
            career.updated_at = int(time.time())
    db.add(AdminAudit(actor_account_id=actor.id,target_account_id=data.account_id,action="faction_rank",reason=f"Set {row.faction_id} rank to {data.rank}")); db.commit()
    return {"success":True,"rank":row.rank}

@app.post("/properties/{property_id}/access")
def grant_property_access(property_id:int,data:PropertyAccessIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    prop=db.get(OwnedProperty,property_id)
    if not prop or prop.owner_account_id!=account.id: raise HTTPException(404,"Owned property not found")
    if data.account_id==account.id or not db.get(Account,data.account_id): raise HTTPException(400,"Invalid guest account")
    row=db.scalar(select(PropertyAccess).where(PropertyAccess.property_id==property_id,PropertyAccess.account_id==data.account_id))
    if row: row.access_level=data.access_level
    else: db.add(PropertyAccess(property_id=property_id,account_id=data.account_id,access_level=data.access_level))
    db.commit(); return {"success":True,"access_level":data.access_level}

@app.get("/properties/{property_id}/access")
def list_property_access(property_id:int,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    prop=db.get(OwnedProperty,property_id)
    if not prop or prop.owner_account_id!=account.id: raise HTTPException(404,"Owned property not found")
    rows=db.scalars(select(PropertyAccess).where(PropertyAccess.property_id==property_id)).all()
    return [{"account_id":r.account_id,"access_level":r.access_level} for r in rows]

@app.delete("/properties/{property_id}/access/{guest_id}")
def revoke_property_access(property_id:int,guest_id:int,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    prop=db.get(OwnedProperty,property_id)
    if not prop or prop.owner_account_id!=account.id: raise HTTPException(404,"Owned property not found")
    row=db.scalar(select(PropertyAccess).where(PropertyAccess.property_id==property_id,PropertyAccess.account_id==guest_id))
    if row: db.delete(row); db.commit()
    return {"success":True}

@app.post("/auction/listings/{listing_id}/cancel")
def cancel_auction(listing_id:int,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    row=db.scalar(select(AuctionListing).where(AuctionListing.id==listing_id).with_for_update())
    if not row or row.seller_id!=account.id or row.status!="open": raise HTTPException(404,"Your open auction was not found")
    if row.highest_bidder_id:
        bidder=db.scalar(select(Profile).where(Profile.account_id==row.highest_bidder_id))
        if bidder: bidder.bank+=row.highest_bid; db.add(WalletTransaction(account_id=row.highest_bidder_id,amount=row.highest_bid,kind="auction_refund",reason=f"Cancelled auction #{row.id}"))
    if row.item_type=="vehicle":
        vehicle=db.scalar(select(OwnedVehicle).where(OwnedVehicle.id==int(row.item_ref)).with_for_update())
        if vehicle and vehicle.owner_account_id==row.seller_id:
            vehicle.stored=True; vehicle.locked=True; vehicle.lease_token=None; vehicle.lease_until=0
    row.status="cancelled"; db.commit(); return {"success":True,"status":"cancelled"}

@app.post("/business/collect")
def collect_business_income(account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    rows=db.scalars(select(BusinessOwnership).where(BusinessOwnership.owner_id==account.id)).all()
    if not rows: raise HTTPException(404,"No business owned")
    now=int(time.time()); total=0
    for row in rows:
        if now-row.last_collect>=3600:
            base={"market_01":220,"garage_01":300,"cafe_01":260,"fuel_01":420}.get(row.business_key,150)
            earned=base*row.level; row.balance+=earned; row.last_collect=now; total+=earned
    db.commit(); return {"success":True,"collected":total,"businesses":[{"id":r.id,"balance":r.balance,"level":r.level} for r in rows]}

@app.post("/business/withdraw")
def withdraw_business_income(account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    rows=db.scalars(select(BusinessOwnership).where(BusinessOwnership.owner_id==account.id)).all()
    total=sum(r.balance for r in rows)
    if total<=0: raise HTTPException(400,"No business balance available")
    profile=db.scalar(select(Profile).where(Profile.account_id==account.id)); profile.bank+=total
    for row in rows: row.balance=0
    db.add(WalletTransaction(account_id=account.id,amount=total,kind="business_income",reason="Business income withdrawal")); db.commit()
    return {"success":True,"amount":total,"bank":profile.bank}


@app.get("/character/appearance")
def get_appearance(account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    row=db.get(CharacterAppearance,account.id)
    if not row: return {"gender":"male","skin_tone":"medium","hair_style":"short","hair_color":"black","outfit":{}}
    return {"gender":row.gender,"skin_tone":row.skin_tone,"hair_style":row.hair_style,"hair_color":row.hair_color,"outfit":json.loads(row.outfit_json or "{}")}

@app.put("/character/appearance")
def save_appearance(data:AppearanceIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    member = db.get(FactionMembership, account.id)
    if member:
        now = int(time.time())
        _expire_faction_leave(db, account.id, now)
        active_leave = db.scalar(select(FactionLeave).where(
            FactionLeave.account_id == account.id, FactionLeave.status == "approved",
            FactionLeave.starts_at <= now, FactionLeave.ends_at > now
        ).order_by(FactionLeave.id.desc()).limit(1))
        if not active_leave:
            raise HTTPException(403, "Civilian appearance changes require approved faction leave")
    # Only allow known cosmetic slots and short identifiers; client cannot inject arbitrary scene paths.
    allowed_slots={"top","bottom","shoes","accessory","hat","body_type","age_group"}
    if any(k not in allowed_slots or not isinstance(v,str) or len(v)>48 for k,v in data.outfit.items()): raise HTTPException(400,"Invalid outfit selection")
    row=db.get(CharacterAppearance,account.id)
    if not row: row=CharacterAppearance(account_id=account.id); db.add(row)
    row.gender=data.gender; row.skin_tone=data.skin_tone; row.hair_style=data.hair_style; row.hair_color=data.hair_color; row.outfit_json=json.dumps(data.outfit); row.updated_at=datetime.now(timezone.utc); db.commit()
    return {"success":True,"appearance":{ "gender":row.gender,"skin_tone":row.skin_tone,"hair_style":row.hair_style,"hair_color":row.hair_color,"outfit":data.outfit}}

@app.get("/onboarding/progress")
def get_onboarding_progress(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    row = db.get(CharacterOnboarding, account.id)
    if row is None:
        return {"step": 0, "completed": False, "server_id": account.server_id}
    return {"step": int(row.step), "completed": bool(row.completed), "server_id": account.server_id}


@app.put("/onboarding/progress")
def save_onboarding_progress(data: OnboardingProgressIn, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    row = db.get(CharacterOnboarding, account.id)
    if row is None:
        row = CharacterOnboarding(account_id=account.id, step=0, completed=False)
        db.add(row)
        db.flush()
    if data.completed and data.step != 7:
        raise HTTPException(422, "The orientation can only complete at step 7")
    if row.completed:
        if data.step == 7 and data.completed:
            return {"success": True, "step": 7, "completed": True, "duplicate": True}
        raise HTTPException(409, "The orientation is already complete")
    if data.step < row.step:
        raise HTTPException(409, "Orientation progress cannot move backwards")
    if data.step > row.step + 1:
        raise HTTPException(409, "Complete the orientation steps in order")
    row.step = data.step
    row.completed = bool(data.completed and data.step == 7)
    row.updated_at = datetime.now(timezone.utc)
    if row.completed:
        # Persist the first-entry spawn before issuing the completion response.
        # A client closing immediately after this response must still resume at the hospital.
        profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
        if profile:
            profile.last_x, profile.last_y, profile.last_z = 0.0, 0.15, -1330.0
        state = db.get(PlayerState, account.id)
        if state:
            state.x, state.y, state.z, state.heading = 0.0, 0.15, -1330.0, 0.0
            state.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"success": True, "step": int(row.step), "completed": bool(row.completed)}


@app.patch("/vehicles/{vehicle_id}/garage")
def vehicle_garage(vehicle_id:int,stored:bool,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    row=db.scalar(select(OwnedVehicle).where(OwnedVehicle.id==vehicle_id).with_for_update())
    if not row or row.owner_account_id!=account.id: raise HTTPException(404,"Owned vehicle not found")
    active_auction=db.scalar(select(AuctionListing).where(AuctionListing.item_type=="vehicle",AuctionListing.item_ref==str(row.id),AuctionListing.status=="open"))
    if active_auction: raise HTTPException(409,"Cancel or settle the active vehicle auction before changing garage state")
    if not stored:
        now=int(time.time())
        if not row.stored and row.lease_token and row.lease_until>now: raise HTTPException(409,"Vehicle already has an active driving lease")
        token=secrets.token_urlsafe(36)
        row.stored=False; row.locked=False; row.lease_token=token; row.lease_until=now+90; row.last_state_at=now
        db.commit(); return {"success":True,"stored":False,"plate":row.plate,"lease_token":token,"vehicle_id":row.id,"lease_expires_at":row.lease_until}
    row.stored=True; row.locked=True; row.lease_token=None; row.lease_until=0; row.last_state_at=0
    db.commit(); return {"success":True,"stored":row.stored,"plate":row.plate}

@app.post("/vehicles/{vehicle_id}/service")
def service_vehicle(vehicle_id:int,data:VehicleServiceIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    row=db.get(OwnedVehicle,vehicle_id)
    if not row or row.owner_account_id!=account.id: raise HTTPException(404,"Owned vehicle not found")
    active_auction=db.scalar(select(AuctionListing).where(AuctionListing.item_type=="vehicle",AuctionListing.item_ref==str(row.id),AuctionListing.status=="open"))
    if active_auction: raise HTTPException(409,"Cancel or settle the active vehicle auction before service")
    if row.stored: raise HTTPException(400,"Take the vehicle out of the garage first")
    profile=db.scalar(select(Profile).where(Profile.account_id==account.id))
    if data.action=="repair":
        cost=max(0,(1000-row.health)*2)
        if cost<=0: return {"success":True,"cost":0,"health":row.health}
        if profile.cash<cost: raise HTTPException(400,"Insufficient cash for repair")
        profile.cash-=cost; row.health=1000
    else:
        cost=int((100.0-row.fuel)*15)
        if cost<=0: return {"success":True,"cost":0,"fuel":row.fuel}
        if profile.cash<cost: raise HTTPException(400,"Insufficient cash for refuel")
        profile.cash-=cost; row.fuel=100.0
    db.add(WalletTransaction(account_id=account.id,amount=-cost,kind="vehicle_service",reason=data.action)); db.commit()
    return {"success":True,"cost":cost,"cash":profile.cash,"health":row.health,"fuel":row.fuel}

# V19: server-issued vehicle leases. Clients never choose owners, fuel, health or odometer values.
@app.post("/vehicles/{vehicle_id}/spawn")
def spawn_owned_vehicle(vehicle_id:int,data:Optional[VehicleSpawnIn]=None,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    row=db.scalar(select(OwnedVehicle).where(OwnedVehicle.id==vehicle_id).with_for_update())
    if not row or row.owner_account_id!=account.id: raise HTTPException(404,"Owned vehicle not found")
    active_auction=db.scalar(select(AuctionListing).where(AuctionListing.item_type=="vehicle",AuctionListing.item_ref==str(row.id),AuctionListing.status=="open"))
    if active_auction: raise HTTPException(409,"Cancel or settle the active vehicle auction before driving")
    impound=db.scalar(select(VehicleImpound).where(VehicleImpound.vehicle_id==row.id,VehicleImpound.released==False))
    if impound: raise HTTPException(403,"Vehicle is impounded")
    now=int(time.time())
    if not row.stored and row.lease_until>now: raise HTTPException(409,"Vehicle already has an active driving lease")
    saved_position=db.get(PlayerState,account.id)
    requested_coordinates = (data.x, data.y, data.z) if data is not None else (None, None, None)
    if any(value is not None for value in requested_coordinates):
        if any(value is None for value in requested_coordinates) or not saved_position:
            raise HTTPException(400,"A complete parking position and saved player position are required")
        spawn_distance = math.sqrt((data.x-saved_position.x)**2 + (data.y-saved_position.y)**2 + (data.z-saved_position.z)**2)
        if spawn_distance > 12.0:
            raise HTTPException(403,"Vehicle spawn point is too far from your last saved position")
        row.world_x=data.x; row.world_y=data.y; row.world_z=data.z; row.world_heading=saved_position.heading
    elif saved_position:
        row.world_x=saved_position.x+3.0; row.world_y=saved_position.y; row.world_z=saved_position.z; row.world_heading=saved_position.heading
    row.stored=False; row.locked=False; row.lease_token=secrets.token_hex(24); row.lease_until=now+90; row.last_state_at=now
    db.commit()
    return {"success":True,"vehicle":vehicle_payload(row),"lease_token":row.lease_token,"lease_expires_at":row.lease_until,"model":VEHICLE_CATALOG.get(row.model_id,{})}

@app.post("/vehicles/{vehicle_id}/state")
def save_owned_vehicle_state(vehicle_id:int,data:VehicleStateIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    row=db.scalar(select(OwnedVehicle).where(OwnedVehicle.id==vehicle_id).with_for_update())
    now=int(time.time())
    if not row or row.owner_account_id!=account.id: raise HTTPException(404,"Owned vehicle not found")
    if row.stored or not row.lease_token or not hmac.compare_digest(row.lease_token,data.lease_token) or row.lease_until<=now: raise HTTPException(409,"Driving lease is invalid or expired")
    catalog=VEHICLE_CATALOG.get(row.model_id)
    if not catalog: raise HTTPException(400,"Unknown vehicle model")
    max_speed=float(catalog["max_speed"])*(1.0+0.06*row.engine_level+0.05*row.performance_level)
    if data.speed>min(80.0,max_speed*1.35): raise HTTPException(400,"Reported speed exceeds the server vehicle limit")
    elapsed=max(1,min(90,now-row.last_state_at))
    dx,dy,dz=data.x-row.world_x,data.y-row.world_y,data.z-row.world_z
    distance=math.sqrt(dx*dx+dy*dy+dz*dz)
    max_distance=min(650.0,max_speed*1.35*elapsed+12.0)
    if distance>max_distance: raise HTTPException(409,"Vehicle movement rejected by server validation")
    fuel_used=(distance/1000.0)*float(catalog["fuel_rate"])
    if fuel_used>row.fuel+0.001: raise HTTPException(400,"Vehicle has insufficient fuel")
    row.world_x,row.world_y,row.world_z=data.x,data.y,data.z; row.world_heading=data.heading
    row.odometer+=distance; row.fuel=max(0.0,row.fuel-fuel_used)
    row.last_state_at=now; row.last_reported_speed=data.speed; row.lease_until=now+90
    _v64_progression["record_vehicle_distance"](db, account.id, distance)
    db.commit()
    return {"success":True,"vehicle_id":row.id,"position":{"x":row.world_x,"y":row.world_y,"z":row.world_z,"heading":row.world_heading},"fuel":round(row.fuel,2),"odometer":round(row.odometer,2),"lease_expires_at":row.lease_until}

@app.post("/vehicles/{vehicle_id}/damage")
def report_vehicle_collision(vehicle_id:int,data:VehicleDamageIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    row=db.scalar(select(OwnedVehicle).where(OwnedVehicle.id==vehicle_id).with_for_update())
    now=int(time.time())
    if not row or row.owner_account_id!=account.id: raise HTTPException(404,"Owned vehicle not found")
    if row.stored or not row.lease_token or not hmac.compare_digest(row.lease_token,data.lease_token) or row.lease_until<=now: raise HTTPException(409,"Driving lease is invalid or expired")
    catalog=VEHICLE_CATALOG.get(row.model_id)
    if not catalog or data.impact_speed<8.0 or data.impact_speed>min(80.0,float(catalog["max_speed"])*1.1): raise HTTPException(400,"Impact speed exceeds the vehicle model limit")
    maximum=int(max(1.0,min(100.0,(data.impact_speed-7.0)*1.8)))
    if data.damage>maximum+2: raise HTTPException(400,"Reported collision damage exceeds the server limit")
    row.health=max(0,row.health-data.damage*10); row.last_state_at=now; row.lease_until=now+90
    db.commit(); return {"success":True,"health":row.health,"damage":data.damage,"lease_expires_at":row.lease_until}

@app.post("/vehicles/{vehicle_id}/store")
def store_owned_vehicle(vehicle_id:int,data:LeaseTokenIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    row=db.scalar(select(OwnedVehicle).where(OwnedVehicle.id==vehicle_id).with_for_update())
    if not row or row.owner_account_id!=account.id: raise HTTPException(404,"Owned vehicle not found")
    if row.stored or not row.lease_token or not hmac.compare_digest(row.lease_token,data.lease_token): raise HTTPException(409,"No matching active vehicle lease")
    row.stored=True; row.locked=True; row.lease_token=None; row.lease_until=0; row.last_state_at=0
    db.commit(); return {"success":True,"stored":True,"vehicle":vehicle_payload(row)}

@app.patch("/vehicles/{vehicle_id}/lock")
def set_owned_vehicle_lock(vehicle_id:int,data:VehicleLockIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    row=db.get(OwnedVehicle,vehicle_id)
    if not row or row.owner_account_id!=account.id: raise HTTPException(404,"Owned vehicle not found")
    row.locked=data.locked; db.commit(); return {"success":True,"locked":row.locked}

@app.patch("/vehicles/{vehicle_id}/customize")
def customize_owned_vehicle(vehicle_id:int,data:VehicleCustomizeIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    row=db.scalar(select(OwnedVehicle).where(OwnedVehicle.id==vehicle_id).with_for_update())
    if not row or row.owner_account_id!=account.id: raise HTTPException(404,"Owned vehicle not found")
    if not row.stored: raise HTTPException(409,"Store the vehicle before customization")
    if not any([data.color,data.wheel_style,data.plate,data.extras is not None]): raise HTTPException(400,"No customization selected")
    extras_allowed={"spoiler","roof_rack","bullbar","lightbar","siren","taxi_sign","tow_hook"}
    if data.extras is not None and (len(data.extras)>7 or any(x not in extras_allowed for x in data.extras)): raise HTTPException(400,"Invalid exterior accessory")
    cost=(100 if data.color is not None else 0)+(3500 if data.wheel_style is not None else 0)+(500 if data.plate is not None else 0)+(800*len(data.extras) if data.extras is not None else 0)
    profile=db.scalar(select(Profile).where(Profile.account_id==account.id).with_for_update())
    if not profile or profile.bank<cost: raise HTTPException(400,"Insufficient bank balance for customization")
    if data.plate is not None:
        existing=db.scalar(select(OwnedVehicle).where(OwnedVehicle.plate==data.plate,OwnedVehicle.id!=row.id))
        if existing: raise HTTPException(409,"Plate is already registered")
        row.plate=data.plate
    if data.color is not None: row.color=data.color.upper()
    if data.wheel_style is not None: row.wheel_style=data.wheel_style
    if data.extras is not None: row.extras_json=json.dumps(data.extras)
    profile.bank-=cost
    if cost: db.add(WalletTransaction(account_id=account.id,amount=-cost,kind="vehicle_custom",reason=f"Vehicle #{vehicle_id}"))
    db.commit(); return {"success":True,"cost":cost,"bank":profile.bank,"vehicle":vehicle_payload(row)}

@app.post("/vehicles/{vehicle_id}/upgrade")
def upgrade_owned_vehicle(vehicle_id:int,data:VehicleUpgradeIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    row=db.scalar(select(OwnedVehicle).where(OwnedVehicle.id==vehicle_id).with_for_update())
    if not row or row.owner_account_id!=account.id: raise HTTPException(404,"Owned vehicle not found")
    if not row.stored: raise HTTPException(409,"Store the vehicle before upgrading")
    fields={"engine":"engine_level","brakes":"brakes_level","suspension":"suspension_level","performance":"performance_level"}
    field=fields[data.upgrade]; level=int(getattr(row,field))
    if level>=5: raise HTTPException(409,"Upgrade already at maximum level")
    costs={"engine":2400,"brakes":1600,"suspension":1800,"performance":3000}; cost=costs[data.upgrade]*(level+1)
    profile=db.scalar(select(Profile).where(Profile.account_id==account.id).with_for_update())
    if not profile or profile.bank<cost: raise HTTPException(400,"Insufficient bank balance")
    profile.bank-=cost; setattr(row,field,level+1)
    db.add(WalletTransaction(account_id=account.id,amount=-cost,kind="vehicle_upgrade",reason=f"{data.upgrade};vehicle={vehicle_id};level={level+1}"))
    db.commit(); return {"success":True,"upgrade":data.upgrade,"level":level+1,"cost":cost,"bank":profile.bank}

@app.post("/vehicles/{vehicle_id}/insurance")
def vehicle_insurance(vehicle_id:int,data:VehicleInsuranceIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    row=db.scalar(select(OwnedVehicle).where(OwnedVehicle.id==vehicle_id).with_for_update())
    if not row or row.owner_account_id!=account.id: raise HTTPException(404,"Owned vehicle not found")
    active_auction=db.scalar(select(AuctionListing).where(AuctionListing.item_type=="vehicle",AuctionListing.item_ref==str(row.id),AuctionListing.status=="open"))
    if active_auction: raise HTTPException(409,"Cancel or settle the active vehicle auction before insurance service")
    profile=db.scalar(select(Profile).where(Profile.account_id==account.id).with_for_update()); now=int(time.time())
    if data.action=="renew":
        cost=1500
        if not row.stored: raise HTTPException(409,"Store the vehicle before renewing insurance")
        if not profile or profile.bank<cost: raise HTTPException(400,"Insufficient bank balance")
        profile.bank-=cost; row.insurance_until=max(now,row.insurance_until)+7*86400
        db.add(WalletTransaction(account_id=account.id,amount=-cost,kind="vehicle_insurance",reason=f"Vehicle #{vehicle_id}")); db.commit()
        return {"success":True,"insurance_until":row.insurance_until,"bank":profile.bank,"cost":cost}
    if row.insurance_until<=now: raise HTTPException(403,"Vehicle insurance is inactive")
    if row.health>=1000: raise HTTPException(400,"Vehicle does not need an insurance repair")
    deductible=500
    if not profile or profile.bank<deductible: raise HTTPException(400,"Insufficient bank balance for deductible")
    profile.bank-=deductible; row.health=1000; row.stored=True; row.locked=True; row.lease_token=None; row.lease_until=0
    db.add(WalletTransaction(account_id=account.id,amount=-deductible,kind="vehicle_claim",reason=f"Vehicle #{vehicle_id}")); db.commit()
    return {"success":True,"health":row.health,"stored":True,"deductible":deductible,"bank":profile.bank}

@app.post("/vehicles/{vehicle_id}/sale-offers")
def create_vehicle_sale_offer(vehicle_id:int,data:VehicleSaleOfferIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    row=db.scalar(select(OwnedVehicle).where(OwnedVehicle.id==vehicle_id).with_for_update())
    if not row or row.owner_account_id!=account.id: raise HTTPException(404,"Owned vehicle not found")
    if data.buyer_account_id==account.id or not db.get(Account,data.buyer_account_id): raise HTTPException(400,"Invalid buyer")
    if not row.stored: raise HTTPException(409,"Store the vehicle before sale")
    impound=db.scalar(select(VehicleImpound).where(VehicleImpound.vehicle_id==row.id,VehicleImpound.released==False))
    auction=db.scalar(select(AuctionListing).where(AuctionListing.item_type=="vehicle",AuctionListing.item_ref==str(row.id),AuctionListing.status=="open"))
    pending=db.scalar(select(VehicleSaleOffer).where(VehicleSaleOffer.vehicle_id==row.id,VehicleSaleOffer.status=="pending",VehicleSaleOffer.expires_at>int(time.time())))
    if impound or auction or pending: raise HTTPException(409,"Vehicle is impounded, auction-listed or already has a pending offer")
    offer=VehicleSaleOffer(vehicle_id=row.id,seller_id=account.id,buyer_id=data.buyer_account_id,price=data.price,expires_at=int(time.time())+86400)
    db.add(offer); db.commit(); db.refresh(offer)
    return {"success":True,"offer_id":offer.id,"seller_confirmed":False,"buyer_confirmed":False,"expires_at":offer.expires_at}

@app.get("/vehicles/sale-offers")
def my_vehicle_sale_offers(account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    rows=db.scalars(select(VehicleSaleOffer).where(VehicleSaleOffer.status=="pending",VehicleSaleOffer.expires_at>int(time.time()),or_(VehicleSaleOffer.seller_id==account.id,VehicleSaleOffer.buyer_id==account.id)).order_by(VehicleSaleOffer.id.desc()).limit(100)).all()
    return [{"id":r.id,"vehicle_id":r.vehicle_id,"seller_id":r.seller_id,"buyer_id":r.buyer_id,"price":r.price,"seller_confirmed":r.seller_confirmed,"buyer_confirmed":r.buyer_confirmed,"expires_at":r.expires_at} for r in rows]

@app.post("/vehicles/sale-offers/{offer_id}/confirm")
def confirm_vehicle_sale_offer(offer_id:int,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    offer=db.scalar(select(VehicleSaleOffer).where(VehicleSaleOffer.id==offer_id).with_for_update())
    now=int(time.time())
    if not offer or offer.status!="pending" or offer.expires_at<=now: raise HTTPException(404,"Pending sale offer not found")
    if account.id==offer.seller_id: offer.seller_confirmed=True
    elif account.id==offer.buyer_id: offer.buyer_confirmed=True
    else: raise HTTPException(403,"Only the named seller and buyer can confirm")
    if offer.seller_confirmed and offer.buyer_confirmed:
        vehicle=db.scalar(select(OwnedVehicle).where(OwnedVehicle.id==offer.vehicle_id).with_for_update())
        seller=db.scalar(select(Profile).where(Profile.account_id==offer.seller_id).with_for_update())
        buyer=db.scalar(select(Profile).where(Profile.account_id==offer.buyer_id).with_for_update())
        if not vehicle or vehicle.owner_account_id!=offer.seller_id or not vehicle.stored: raise HTTPException(409,"Vehicle ownership or storage changed")
        if not seller or not buyer or buyer.bank<offer.price: raise HTTPException(400,"Buyer has insufficient bank balance")
        vehicle.owner_account_id=offer.buyer_id; vehicle.stored=True; vehicle.locked=True; vehicle.lease_token=None; vehicle.lease_until=0
        buyer.bank-=offer.price; seller.bank+=offer.price; offer.status="completed"
        db.add(WalletTransaction(account_id=offer.buyer_id,amount=-offer.price,kind="vehicle_sale_buy",reason=f"Sale offer #{offer.id}"))
        db.add(WalletTransaction(account_id=offer.seller_id,amount=offer.price,kind="vehicle_sale_sell",reason=f"Sale offer #{offer.id}"))
    db.commit()
    return {"success":True,"offer_id":offer.id,"status":offer.status,"seller_confirmed":offer.seller_confirmed,"buyer_confirmed":offer.buyer_confirmed,"owner_account_id":vehicle.owner_account_id if offer.status=="completed" else None}

@app.post("/vehicles/sale-offers/{offer_id}/cancel")
def cancel_vehicle_sale_offer(offer_id:int,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    offer=db.scalar(select(VehicleSaleOffer).where(VehicleSaleOffer.id==offer_id).with_for_update())
    if not offer or offer.status!="pending" or account.id not in (offer.seller_id,offer.buyer_id): raise HTTPException(404,"Pending offer not found")
    offer.status="cancelled"; db.commit(); return {"success":True,"status":offer.status}

@app.get("/factions/garage")
def faction_vehicle_garage(account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    member=db.get(FactionMembership,account.id)
    if not member or not member.on_duty: raise HTTPException(403,"Approved on-duty faction membership required")
    models=FACTION_FLEET.get(member.faction_id,[])
    if not models: raise HTTPException(403,"This faction has no vehicle garage")
    if member.faction_id=="police":
        models=[m for m in models if not m.startswith("swat_")]
        if member.rank<2: models=[m for m in models if m not in ("police_interceptor","police_traffic_bike")]
    if member.faction_id=="republican_guard":
        if member.rank<2: models=[m for m in models if m not in ("guard_suv","guard_motorcade")]
        if member.rank<10: models=[m for m in models if m!="guard_armored"]
    if member.faction_id=="ems" and member.rank<2: models=[]
    return {"faction_id":member.faction_id,"vehicles":[{"id":m,**VEHICLE_CATALOG[m]} for m in models]}

@app.post("/factions/garage/dispatch")
def dispatch_faction_vehicle(data:FactionVehicleDispatchIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    member=db.get(FactionMembership,account.id)
    if not member or not member.on_duty: raise HTTPException(403,"Approved on-duty faction membership required")
    allowed=FACTION_FLEET.get(member.faction_id,[])
    if data.model_id not in allowed: raise HTTPException(403,"Vehicle is not available to this faction")
    if member.faction_id=="police" and data.model_id.startswith("swat_"):
        require_v23_capability(account, db, "swat.deploy", "police", unit_id="swat")
        if not db.scalar(select(V23FactionTraining).where(V23FactionTraining.account_id==account.id,V23FactionTraining.course_id=="swat_qualification",V23FactionTraining.passed==True)):
            raise HTTPException(403,"SWAT qualification is required")
    if member.faction_id=="army": require_v23_capability(account, db, "army.vehicle_access", "army")
    if member.faction_id=="army" and data.model_id=="army_supply_truck":
        permit=db.scalar(select(FactionVehiclePermit).where(FactionVehiclePermit.account_id==account.id,FactionVehiclePermit.active==True,FactionVehiclePermit.vehicle_class=="transport",or_(FactionVehiclePermit.expires_at==0,FactionVehiclePermit.expires_at>int(time.time()))))
        if not permit: raise HTTPException(403,"Army transport vehicle requires an active permit")
    if member.faction_id=="police" and data.model_id=="police_traffic_bike":
        unit=db.get(FactionMemberUnit,account.id)
        if not unit or unit.unit_id!="traffic": raise HTTPException(403,"Traffic unit required")
    if data.model_id=="guard_armored":
        permit=db.scalar(select(FactionVehiclePermit).where(FactionVehiclePermit.account_id==account.id,FactionVehiclePermit.active==True,FactionVehiclePermit.vehicle_class.in_(["armored","heavy"]),or_(FactionVehiclePermit.expires_at==0,FactionVehiclePermit.expires_at>int(time.time()))))
        require_v23_capability(account, db, "guard.vehicle_heavy", "republican_guard")
        if not permit: raise HTTPException(403,"Armored Guard vehicle requires an active permit")
    if member.faction_id=="republican_guard" and data.model_id in ("guard_suv","guard_motorcade"):
        require_v23_capability(account, db, "guard.vehicle_light", "republican_guard")
    if member.faction_id=="ems": require_v23_capability(account, db, "ems.transport", "ems")
    now=int(time.time())
    active=db.scalar(select(FactionVehicleLease).where(FactionVehicleLease.account_id==account.id,FactionVehicleLease.active==True,FactionVehicleLease.expires_at>now).with_for_update())
    if active: raise HTTPException(409,"Return the active faction vehicle first")
    for old in db.scalars(select(FactionVehicleLease).where(FactionVehicleLease.account_id==account.id,FactionVehicleLease.active==True)).all(): old.active=False
    lease=FactionVehicleLease(account_id=account.id,faction_id=member.faction_id,model_id=data.model_id,lease_token=secrets.token_hex(24),active=True,expires_at=now+1800)
    db.add(lease); db.add(FactionActionLog(account_id=account.id,faction_id=member.faction_id,action_key="vehicle.dispatch",details=data.model_id)); db.commit(); db.refresh(lease)
    return {"success":True,"lease_id":lease.id,"model_id":lease.model_id,"lease_token":lease.lease_token,"expires_at":lease.expires_at}

@app.post("/factions/garage/return")
def return_faction_vehicle(data:LeaseTokenIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    lease=db.scalar(select(FactionVehicleLease).where(FactionVehicleLease.lease_token==data.lease_token,FactionVehicleLease.account_id==account.id,FactionVehicleLease.active==True).with_for_update())
    if not lease: raise HTTPException(404,"Active faction fleet lease not found")
    lease.active=False; db.add(FactionActionLog(account_id=account.id,faction_id=lease.faction_id,action_key="vehicle.return",details=lease.model_id)); db.commit()
    return {"success":True,"returned":lease.model_id}

@app.post("/inventory/use")
def use_inventory_item(data:UseItemIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    effects={"water":(0,35),"soda":(0,25),"sandwich":(30,5),"burger":(40,0),"meal":(50,20)}
    if data.item_id not in effects: raise HTTPException(400,"This item cannot be consumed")
    item=db.scalar(select(PlayerItem).where(PlayerItem.account_id==account.id,PlayerItem.item_id==data.item_id))
    if not item or item.quantity<=0: raise HTTPException(404,"Item not in inventory")
    needs=db.get(PlayerNeeds,account.id)
    if not needs: needs=PlayerNeeds(account_id=account.id,last_update=int(time.time())); db.add(needs)
    hunger,thirst=effects[data.item_id]; needs.hunger=min(100,needs.hunger+hunger); needs.thirst=min(100,needs.thirst+thirst); needs.last_update=int(time.time())
    item.quantity-=1
    if item.quantity<=0: db.delete(item)
    db.commit(); return {"success":True,"hunger":needs.hunger,"thirst":needs.thirst}


# V13 expansion: driving licenses, player reports, gang territory control and daily rewards.
class LicenseRequestIn(BaseModel):
    license_type: str = Field(pattern="^(car|motorcycle|truck|pilot|boat)$")
class ReportIn(BaseModel):
    target_account_id: int = Field(gt=0)
    category: str = Field(pattern="^(cheating|harassment|bug|rule_break|other)$")
    description: str = Field(min_length=10, max_length=1000)
class ReportReviewIn(BaseModel):
    status: str = Field(pattern="^(investigating|resolved|rejected)$")
class TerritoryUpdateIn(BaseModel):
    controlling_gang: str = Field(min_length=2, max_length=32)
    influence: int = Field(ge=0, le=100)
class LicenseReviewIn(BaseModel):
    status: str = Field(pattern="^(approved|rejected|revoked)$")

@app.get("/licenses")
def list_licenses(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    rows = db.scalars(select(PlayerLicense).where(PlayerLicense.account_id == account.id).order_by(PlayerLicense.id.desc())).all()
    return [{"id":r.id,"type":r.license_type,"status":r.status} for r in rows]

@app.post("/licenses/request")
def request_license(data: LicenseRequestIn, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    existing = db.scalar(select(PlayerLicense).where(PlayerLicense.account_id == account.id, PlayerLicense.license_type == data.license_type, PlayerLicense.status.in_(["pending","approved"])))
    if existing: raise HTTPException(409, "License request already exists")
    row = PlayerLicense(account_id=account.id, license_type=data.license_type)
    db.add(row); db.commit(); db.refresh(row)
    return {"id":row.id,"type":row.license_type,"status":row.status}

@app.get("/admin/licenses")
def admin_licenses(actor: Account = Depends(admin_account), db: Session = Depends(db_dep)):
    rows = db.scalars(select(PlayerLicense).order_by(PlayerLicense.id.desc()).limit(300)).all()
    return [{"id":r.id,"account_id":r.account_id,"type":r.license_type,"status":r.status} for r in rows]

@app.patch("/admin/licenses/{license_id}")
def review_license(license_id:int, data:LicenseReviewIn, actor:Account=Depends(admin_account), db:Session=Depends(db_dep)):
    row=db.get(PlayerLicense,license_id)
    if not row: raise HTTPException(404,"License request not found")
    row.status=data.status; row.reviewed_by=actor.id; db.commit()
    db.add(AdminAudit(actor_account_id=actor.id,target_account_id=row.account_id,action="license_"+data.status,reason="License review")); db.commit()
    return {"success":True,"id":row.id,"status":row.status}

@app.post("/player-reports")
def create_player_report(data:ReportIn, account:Account=Depends(current_account), db:Session=Depends(db_dep)):
    if data.target_account_id == account.id: raise HTTPException(400,"Cannot report yourself")
    if not db.get(Account,data.target_account_id): raise HTTPException(404,"Player not found")
    row=PlayerReport(reporter_id=account.id,target_id=data.target_account_id,category=data.category,description=data.description.strip())
    db.add(row); db.commit(); db.refresh(row)
    return {"id":row.id,"status":row.status}

@app.get("/admin/player-reports")
def admin_player_reports(actor:Account=Depends(admin_account), db:Session=Depends(db_dep)):
    rows=db.scalars(select(PlayerReport).order_by(PlayerReport.id.desc()).limit(300)).all()
    return [{"id":r.id,"reporter_id":r.reporter_id,"target_id":r.target_id,"category":r.category,"description":r.description,"status":r.status} for r in rows]

@app.patch("/admin/player-reports/{report_id}")
def review_player_report(report_id:int,data:ReportReviewIn,actor:Account=Depends(admin_account),db:Session=Depends(db_dep)):
    row=db.get(PlayerReport,report_id)
    if not row: raise HTTPException(404,"Report not found")
    row.status=data.status; row.reviewed_by=actor.id
    db.add(AdminAudit(actor_account_id=actor.id,target_account_id=row.target_id,action="report_"+data.status,reason="Player report review")); db.commit()
    return {"success":True,"status":row.status}

@app.get("/gangs/territories")
def list_territories(db:Session=Depends(db_dep)):
    defaults = [
        ("market_district","الحي التجاري"),("industrial_zone","المنطقة الصناعية"),
        ("old_town","المدينة القديمة"),("harbor","الميناء"),
        ("harbor_yard","استيلاء الميناء"),("desert_relay","استيلاء الجبل"),
        ("north_market","استيلاء المدينة")
    ]
    rows=db.scalars(select(GangTerritory).order_by(GangTerritory.id)).all()
    # Preserve prior ownership/influence while migrating stale territory labels in place.
    legacy_names = {"desert_relay": ("استيلاء الجبل", {"محطة الإرسال القديمة", "محطة الإرسال الصحراوية"}),
                    "north_market": ("استيلاء المدينة", {"الحي الشمالي", "السوق الشمالي"}),
                    "harbor_yard": ("استيلاء الميناء", {"ساحة الحاويات"})}
    renamed = False
    for row in rows:
        migration = legacy_names.get(row.territory_key)
        if migration and row.display_name in migration[1]:
            row.display_name = migration[0]
            db.add(row)
            renamed = True
    existing={row.territory_key for row in rows}
    missing=[GangTerritory(territory_key=key,display_name=name) for key,name in defaults if key not in existing]
    if missing or renamed:
        if missing:
            db.add_all(missing)
        db.commit()
        rows=db.scalars(select(GangTerritory).order_by(GangTerritory.id)).all()
    return [{"id":r.id,"key":r.territory_key,"name":r.display_name,"gang":r.controlling_gang,"influence":r.influence} for r in rows]

@app.patch("/admin/gangs/territories/{territory_id}")
def update_territory(territory_id:int,data:TerritoryUpdateIn,actor:Account=Depends(admin_account),db:Session=Depends(db_dep)):
    row=db.get(GangTerritory,territory_id)
    if not row: raise HTTPException(404,"Territory not found")
    row.controlling_gang=data.controlling_gang; row.influence=data.influence; row.updated_at=datetime.now(timezone.utc)
    db.add(AdminAudit(actor_account_id=actor.id,action="territory_update",reason=f"{row.territory_key}: {data.controlling_gang} / {data.influence}")); db.commit()
    return {"success":True,"key":row.territory_key,"gang":row.controlling_gang,"influence":row.influence}

GANG_TERRITORY_CAPTURE_POINTS = {
    "harbor_yard": (-4200.0, 0.0, 120.0),
    "desert_relay": (0.0, -3200.0, 120.0),
    "north_market": (0.0, 0.0, 120.0),
}

@app.post("/gangs/territories/{territory_key}/capture")
def capture_gang_territory(territory_key: str, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    if territory_key not in GANG_TERRITORY_CAPTURE_POINTS:
        raise HTTPException(404, "Unknown territory")
    membership = db.execute(text(
        "SELECT g.name AS gang_name, m.rank AS rank FROM v24_gang_members m "
        "JOIN v24_gangs g ON g.id=m.gang_id "
        "WHERE m.account_id=:aid AND m.active=1 LIMIT 1"
    ), {"aid": account.id}).mappings().first()
    if not membership:
        raise HTTPException(403, "Active gang membership is required")
    rank = {"member": 1, "officer": 3, "deputy": 5, "leader": 6}.get(str(membership["rank"]), 1)
    if rank < 3:
        raise HTTPException(403, "Gang officer rank or higher is required to lead a territory action")
    session = live_world.by_account.get(account.id)
    pose = live_world.last_pose.get(account.id)
    if not session or not pose or time.monotonic() - float(pose[3]) > 8.0:
        raise HTTPException(409, "An active multiplayer session and fresh server pose are required")
    center_x, center_z, radius = GANG_TERRITORY_CAPTURE_POINTS[territory_key]
    if math.hypot(float(pose[0]) - center_x, float(pose[2]) - center_z) > radius:
        raise HTTPException(403, "Move into the territory before starting a capture")
    row = db.scalar(select(GangTerritory).where(GangTerritory.territory_key == territory_key).with_for_update())
    if row is None:
        raise HTTPException(404, "Territory record not found")
    now = datetime.now(timezone.utc)
    last_update = row.updated_at
    if last_update.tzinfo is None:
        last_update = last_update.replace(tzinfo=timezone.utc)
    if row.controlling_gang not in ("", "none") and (now - last_update).total_seconds() < 15:
        raise HTTPException(429, "Territory is contested; wait before the next action")
    gang_name = str(membership["gang_name"])
    if row.controlling_gang in ("", "none", gang_name):
        row.controlling_gang = gang_name
        row.influence = min(100, int(row.influence) + 20)
    else:
        row.influence = max(0, int(row.influence) - 20)
        if row.influence == 0:
            row.controlling_gang = gang_name
            row.influence = 20
    row.updated_at = now
    db.commit()
    return {
        "success": True,
        "key": row.territory_key,
        "gang": row.controlling_gang,
        "influence": row.influence,
        "captured": row.influence >= 100 and row.controlling_gang == gang_name,
        "next_action_seconds": 15,
    }

@app.post("/rewards/daily")
def claim_daily_reward(account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    today=datetime.now(timezone.utc).date().isoformat(); row=db.get(DailyClaim,account.id)
    if row and row.claim_day==today: raise HTTPException(409,"Daily reward already claimed")
    yesterday=(datetime.now(timezone.utc).date()).fromordinal(datetime.now(timezone.utc).date().toordinal()-1).isoformat()
    streak=(row.streak+1 if row and row.claim_day==yesterday else 1) if row else 1
    reward=min(2500,500+max(0,streak-1)*100)
    if row: row.claim_day=today; row.streak=streak
    else: db.add(DailyClaim(account_id=account.id,claim_day=today,streak=streak))
    profile=db.scalar(select(Profile).where(Profile.account_id==account.id))
    profile.cash += reward
    db.add(WalletTransaction(account_id=account.id,amount=reward,kind="daily_reward",reason=f"Daily reward streak {streak}"))
    db.commit()
    return {"success":True,"reward":reward,"streak":streak,"cash":profile.cash}


# V14: medical, traffic enforcement and vehicle impound gameplay services.
class FineCreateIn(BaseModel):
    target_account_id: int = Field(gt=0)
    reason: str = Field(min_length=5, max_length=240)
    amount: int = Field(gt=0, le=100000)

class ImpoundIn(BaseModel):
    vehicle_id: int = Field(gt=0)
    reason: str = Field(min_length=5, max_length=240)
    fee: int = Field(default=500, ge=0, le=50000)

class HealIn(BaseModel):
    target_account_id: int = Field(gt=0)

@app.get("/medical/status")
def medical_status(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    row = db.get(MedicalState, account.id)
    if not row:
        row = MedicalState(account_id=account.id, health=100, is_down=False)
        db.add(row); db.commit()
    return {"health": row.health, "is_down": row.is_down}

@app.post("/medical/damage")
def medical_damage(amount: int = 10, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    # Server clamps damage; client cannot submit negative healing or lethal overflow.
    if amount < 1 or amount > 50: raise HTTPException(400, "Damage must be between 1 and 50")
    row = db.get(MedicalState, account.id)
    if not row: row = MedicalState(account_id=account.id); db.add(row)
    if row.is_down: raise HTTPException(409, "Player is already down")
    row.health = max(0, row.health - amount)
    row.is_down = row.health == 0
    row.updated_at = datetime.now(timezone.utc); db.commit()
    return {"health": row.health, "is_down": row.is_down}

@app.post("/medical/hospital")
def hospital_treatment(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
    if not profile: raise HTTPException(404, "Profile not found")
    row = db.get(MedicalState, account.id)
    if not row: row = MedicalState(account_id=account.id); db.add(row)
    cost = 300
    if profile.cash < cost: raise HTTPException(400, "Insufficient cash for hospital treatment")
    profile.cash -= cost; row.health = 100; row.is_down = False; row.updated_at = datetime.now(timezone.utc)
    db.add(WalletTransaction(account_id=account.id, amount=-cost, kind="hospital", reason="Hospital treatment"))
    db.commit()
    return {"success": True, "health": 100, "cost": cost, "cash": profile.cash}

@app.post("/medical/revive")
def revive_player(data: HealIn, actor: Account = Depends(current_account), db: Session = Depends(db_dep)):
    require_v23_capability(actor, db, "ems.revive", "ems", allow_admin=True)
    target = db.get(Account, data.target_account_id)
    if not target: raise HTTPException(404, "Player not found")
    row = db.get(MedicalState, target.id)
    if not row: row = MedicalState(account_id=target.id); db.add(row)
    row.health = 50; row.is_down = False; row.updated_at = datetime.now(timezone.utc)
    db.add(AdminAudit(actor_account_id=actor.id, target_account_id=target.id, action="medical_revive", reason="EMS revive"))
    db.commit()
    return {"success": True, "target_account_id": target.id, "health": 50}

# V61: roleplay law-enforcement actions. All actions are server-authoritative.
POLICE_JAIL_CAPACITY = 20
GUARD_CIVILIAN_JAIL_CAPACITY = 40
GUARD_GOVERNMENT_JAIL_CAPACITY = 40
GUARD_SERIOUS_WANTED_LEVEL = 3
GUARD_PROTECTED_FACTIONS = {"police", "army", "ems", "medical", "emergency medical services", "government", "republican_guard", "mechanic", "taxi", "media"}

def _require_law_enforcement(account: Account, db: Session, guard_allowed: bool = True) -> FactionMembership:
    # FactionMembership.account_id is the model primary key.
    member = db.get(FactionMembership, account.id)
    if not member or not member.on_duty:
        raise HTTPException(403, "Active on-duty law-enforcement membership required")
    faction_id = str(member.faction_id or "").strip().lower()
    try:
        rank = int(member.rank or 0)
    except (TypeError, ValueError):
        rank = 0
    thresholds = FACTION_CAPABILITY_THRESHOLDS.get(faction_id, {})
    police_custody_rank = int(thresholds.get("police.detain", 3))
    # Guard custody is a fixed constitutional authority threshold (rank 5+).
    # Keep it explicit so changes to unrelated capability catalogues cannot
    # silently remove the Guard's legal custody authority.
    guard_custody_rank = 5
    if faction_id == "police" and rank >= police_custody_rank:
        return member
    if guard_allowed and faction_id == "republican_guard" and rank >= guard_custody_rank:
        return member
    raise HTTPException(403, "Your faction rank does not grant custody authority")

def _target_profile(db: Session, target_id: int) -> tuple[Account, Profile]:
    target = db.get(Account, target_id)
    profile = db.scalar(select(Profile).where(Profile.account_id == target_id))
    if not target or not profile:
        raise HTTPException(404, "Target player not found")
    return target, profile

def _require_nearby_live_target(actor_id: int, target_id: int, radius: float = 12.0) -> float:
    actor_session = live_world.by_account.get(actor_id)
    target_session = live_world.by_account.get(target_id)
    actor_pose = live_world.last_pose.get(actor_id)
    target_pose = live_world.last_pose.get(target_id)
    now_mono = time.monotonic()
    if not actor_session or not target_session or actor_session[0] != target_session[0]:
        raise HTTPException(409, "Target must be connected to your current world room")
    if not actor_pose or not target_pose or len(actor_pose) < 4 or len(target_pose) < 4:
        raise HTTPException(409, "Fresh live positions are required for this action")
    if now_mono - float(actor_pose[3]) > 8.0 or now_mono - float(target_pose[3]) > 8.0:
        raise HTTPException(409, "Live position is stale; try again")
    dx = float(target_pose[0]) - float(actor_pose[0])
    dy = float(target_pose[1]) - float(actor_pose[1])
    dz = float(target_pose[2]) - float(actor_pose[2])
    distance = math.sqrt(dx * dx + dy * dy + dz * dz)
    if distance > max(1.0, min(float(radius), 20.0)):
        raise HTTPException(403, "Target is outside the permitted interaction distance")
    return distance


@app.get("/rp/nearby-players")
def rp_nearby_players(account: Account = Depends(current_account), db: Session = Depends(db_dep), radius: float = 12.0):
    """Return privacy-minimal online players in the caller's current world room and nearby radius."""
    own_session = live_world.by_account.get(account.id)
    own_pose = live_world.last_pose.get(account.id)
    now_mono = time.monotonic()
    safe_radius = max(1.0, min(float(radius), 20.0))
    if not own_session or not own_pose or len(own_pose) < 4 or now_mono - float(own_pose[3]) > 8.0:
        raise HTTPException(409, "A fresh live-world position is required to list nearby players")
    own_room = own_session[0]
    ox, oy, oz = (float(own_pose[index]) for index in range(3))
    results = []
    for target_id, target_session in list(live_world.by_account.items()):
        if target_id == account.id or not target_session or target_session[0] != own_room:
            continue
        target_pose = live_world.last_pose.get(target_id)
        if not target_pose or len(target_pose) < 4 or now_mono - float(target_pose[3]) > 8.0:
            continue
        dx = float(target_pose[0]) - ox
        dy = float(target_pose[1]) - oy
        dz = float(target_pose[2]) - oz
        distance = math.sqrt(dx * dx + dy * dy + dz * dz)
        if distance > safe_radius:
            continue
        profile = db.get(Profile, target_id)
        if profile is None:
            continue
        membership = db.get(FactionMembership, target_id)
        results.append({
            "account_id": target_id,
            "display_name": str(profile.display_name or "Player")[:48],
            "faction_id": str(membership.faction_id if membership else "civilian"),
            "distance_m": round(distance, 1),
        })
    results.sort(key=lambda item: (item["distance_m"], item["display_name"].casefold()))
    return {"players": results, "radius_m": safe_radius, "room": str(own_room)}


@app.post("/police/restraints")
async def police_restraints(data: RestraintIn, actor: Account = Depends(current_account), db: Session = Depends(db_dep)):
    member = _require_law_enforcement(actor, db)
    target, profile = _target_profile(db, data.target_account_id)
    if target.id == actor.id:
        raise HTTPException(400, "You cannot restrain yourself")
    _require_nearby_live_target(actor.id, target.id)
    if profile.jail_until > int(time.time()):
        raise HTTPException(409, "Target is already in custody")
    active = db.scalar(select(Punishment).where(Punishment.target_account_id == target.id, Punishment.action == "cuff", Punishment.active == True, Punishment.expires_at > int(time.time())).order_by(Punishment.id.desc()).limit(1))
    if data.action == "cuff":
        if active:
            raise HTTPException(409, "Target is already handcuffed")
        row = Punishment(target_account_id=target.id, actor_account_id=actor.id, action="cuff", reason=f"{member.faction_id}: {data.reason}", expires_at=int(time.time()) + 1800, active=True)
        db.add(row)
    else:
        if not active:
            raise HTTPException(409, "Target is not handcuffed")
        active.active = False
        active.reason = active.reason[:220] + " | released: " + data.reason
    db.add(FactionActionLog(account_id=actor.id, faction_id=member.faction_id, action_key="custody." + data.action, target_account_id=target.id, details=data.reason))
    db.commit()
    await live_world.notify_account(target.id, {"type":"restraint_update","restrained":data.action == "cuff","actor_id":actor.id})
    return {"success":True,"target_account_id":target.id,"restrained":data.action == "cuff"}

@app.get("/police/wanted")
def police_wanted_list(actor: Account = Depends(current_account), db: Session = Depends(db_dep), limit: int = 100):
    _require_law_enforcement(actor, db)
    rows = db.scalars(select(Profile).where(Profile.wanted > 0).order_by(Profile.wanted.desc(), Profile.account_id.asc()).limit(max(1,min(limit,200)))).all()
    return [{"account_id":p.account_id,"display_name":p.display_name,"wanted_level":p.wanted,"faction":p.faction,"jail_until":p.jail_until} for p in rows]

@app.post("/police/wanted")
def police_update_wanted(data: WantedUpdateIn, actor: Account = Depends(current_account), db: Session = Depends(db_dep)):
    # Wanted-list authority is intentionally checked independently from custody
    # actions: the Guard may issue ordinary civilian wanted levels, while its
    # custody capability remains governed by the stricter detention policy.
    member = db.get(FactionMembership, actor.id)
    if not member or not member.on_duty:
        raise HTTPException(403, "Active on-duty law-enforcement membership required")
    actor_faction = str(member.faction_id or "").strip().lower()
    try:
        actor_rank = int(member.rank or 0)
    except (TypeError, ValueError):
        actor_rank = 0
    wanted_rank = {"police": 3, "republican_guard": 5}.get(actor_faction)
    if wanted_rank is None or actor_rank < wanted_rank:
        raise HTTPException(403, "Your faction rank does not grant wanted-list authority")
    target, profile = _target_profile(db, data.target_account_id)
    if target.id == actor.id:
        raise HTTPException(400, "You cannot issue a wanted status to yourself")
    actor_faction = str(member.faction_id or "").strip().lower()
    if actor_faction == "republican_guard":
        target_membership = db.get(FactionMembership, target.id)
        target_faction = str(
            target_membership.faction_id if target_membership else profile.faction
        ).strip().lower()
        # Membership is authoritative: even if the legacy Profile.faction is
        # stale ("Civilian"), an active member of any non-civilian faction is
        # protected from ordinary Guard wanted levels.
        target_is_faction_personnel = (
            target_faction in GUARD_PROTECTED_FACTIONS
            or (target_membership is not None and target_faction not in {"", "civilian", "none"})
        )
        if data.level > 0 and target_is_faction_personnel and data.level < GUARD_SERIOUS_WANTED_LEVEL:
            raise HTTPException(403, "Guard jurisdiction requires a serious offense for faction personnel")
    elif actor_faction != "police":
        raise HTTPException(403, "Police wanted-list authority required")
    previous_wanted = int(profile.wanted)
    profile.wanted = data.level
    if data.level > previous_wanted:
        _v64_progression["record_offence"](
            db, target.id, actor.id, "wanted_status", data.reason,
            max(1, min(5, data.level - previous_wanted)),
        )
    db.add(FactionActionLog(account_id=actor.id, faction_id=member.faction_id, action_key="wanted.update", target_account_id=target.id, details=f"level={data.level}; {data.reason}"))
    db.commit()
    return {"success":True,"target_account_id":target.id,"wanted_level":profile.wanted}

@app.post("/police/custody")
async def police_custody(data: CustodyIn, actor: Account = Depends(current_account), db: Session = Depends(serialized_write_db_dep)):
    member = _require_law_enforcement(actor, db)
    target, profile = _target_profile(db, data.target_account_id)
    now = int(time.time())
    if target.id == actor.id:
        raise HTTPException(400, "You cannot arrest yourself")
    _require_nearby_live_target(actor.id, target.id)
    cuff = db.scalar(select(Punishment).where(Punishment.target_account_id == target.id, Punishment.action == "cuff", Punishment.active == True, Punishment.expires_at > int(time.time())).order_by(Punishment.id.desc()).limit(1))
    if not cuff:
        raise HTTPException(409, "Target must be handcuffed before custody transfer")
    if profile.jail_until > now:
        raise HTTPException(409, "Target is already in custody")
    target_membership = db.get(FactionMembership, target.id)
    target_faction = target_membership.faction_id if target_membership else profile.faction.strip().lower()
    if member.faction_id == "police":
        if data.duration_minutes not in {5, 10, 20}:
            raise HTTPException(400, "Police custody duration must be 5, 10 or 20 minutes")
        if data.prison_type != "civilian":
            raise HTTPException(403, "Police custody is limited to the city detention facility")
        if target_faction in GUARD_PROTECTED_FACTIONS and profile.wanted < 1:
            raise HTTPException(403, "Faction personnel require a recorded wanted status")
        facility = "police_civilian"
        capacity = POLICE_JAIL_CAPACITY
    else:
        if target_faction in GUARD_PROTECTED_FACTIONS:
            if data.prison_type != "government":
                raise HTTPException(403, "Faction personnel must be transferred to the government prison")
            facility = "guard_government"
            capacity = GUARD_GOVERNMENT_JAIL_CAPACITY
            if profile.wanted < GUARD_SERIOUS_WANTED_LEVEL:
                raise HTTPException(403, "Guard government custody requires a serious recorded offense")
        else:
            if data.prison_type != "civilian":
                raise HTTPException(403, "Civilians must be transferred to the civilian prison")
            facility = "guard_civilian"
            capacity = GUARD_CIVILIAN_JAIL_CAPACITY
            if profile.wanted < GUARD_SERIOUS_WANTED_LEVEL:
                raise HTTPException(403, "Guard civilian custody requires a serious recorded offense")
    count = db.scalar(select(func.count(Punishment.id)).where(
        Punishment.action == "jail",
        Punishment.active == True,
        Punishment.expires_at > now,
        Punishment.reason.like(f"facility={facility};%"),
    )) or 0
    if count >= capacity:
        raise HTTPException(409, "Selected detention facility is at capacity")
    # Republican Guard custody has a strict two-hour minimum sentence.
    # Ordinary police custody keeps its own configured duration.
    if member.faction_id == "republican_guard" and data.duration_minutes < 120:
        raise HTTPException(400, "Republican Guard minimum custody is 120 minutes")
    seconds = data.duration_minutes * 60
    profile.jail_until = now + seconds
    profile.wanted = 0
    cuff.active = False
    custody = Punishment(target_account_id=target.id, actor_account_id=actor.id, action="jail", reason=f"facility={facility}; {data.reason}", expires_at=profile.jail_until, active=True)
    db.add(custody)
    db.flush()
    guard_event = None
    if member.faction_id == "republican_guard":
        guard_event = _guard_record_discipline_event(db, target.id, "guard_jail", str(custody.id), actor.id, now)
    db.add(FactionActionLog(account_id=actor.id, faction_id=member.faction_id, action_key="custody.jail", target_account_id=target.id, details=f"{facility};duration={seconds};{data.reason}"))
    cell = GUARD_CIVILIAN_CUSTODY_POSITION if facility == "guard_civilian" else GUARD_GOVERNMENT_CUSTODY_POSITION if facility == "guard_government" else POLICE_CUSTODY_POSITION
    profile.last_x, profile.last_y, profile.last_z = cell["x"], cell["y"], cell["z"]
    state = db.get(PlayerState, target.id)
    if state is None:
        db.add(PlayerState(account_id=target.id, x=cell["x"], y=cell["y"], z=cell["z"], heading=cell["heading"]))
    else:
        state.x, state.y, state.z, state.heading = cell["x"], cell["y"], cell["z"], cell["heading"]
    db.commit()
    await live_world.notify_account(target.id, {"type":"admin_teleport","x":cell["x"],"y":cell["y"],"z":cell["z"]})
    if guard_event and guard_event.get("banned"):
        await live_world.notify_account(target.id, {"type":"admin_notice","action":"ban","reason":"تجاوز حد مخالفات/توقيف الحرس الجمهوري","duration_seconds":10 * 3600})
    return {"success":True,"target_account_id":target.id,"facility":facility,"capacity":capacity,"jail_until":profile.jail_until,"position":[cell["x"],cell["y"],cell["z"]],"guard_discipline":guard_event}

@app.get("/police/custody/status")
def custody_status(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
    if not profile:
        raise HTTPException(404, "Profile not found")
    now = int(time.time())
    row = db.scalar(select(Punishment).where(Punishment.target_account_id == account.id, Punishment.action == "jail", Punishment.active == True).order_by(Punishment.id.desc()).limit(1))
    if profile.jail_until <= now:
        if row:
            row.active = False
        profile.jail_until = 0
        db.commit()
        return {"in_custody":False,"remaining_seconds":0}
    facility = "unknown"
    if row and row.reason.startswith("facility="):
        facility = row.reason.split(";",1)[0].split("=",1)[1]
    return {"in_custody":True,"facility":facility,"jail_until":profile.jail_until,"remaining_seconds":profile.jail_until-now}


@app.post("/police/fines")
async def issue_traffic_fine(data: FineCreateIn, actor: Account = Depends(current_account), db: Session = Depends(serialized_write_db_dep)):
    member = db.get(FactionMembership, actor.id)
    if member and member.faction_id == "republican_guard":
        if not member.on_duty or "guard.detain" not in faction_capabilities(member):
            raise HTTPException(403, "Republican Guard rank 5 and active duty are required to issue a fine")
        fine_reason = "الحرس الجمهوري | " + data.reason.strip()
        action_faction = "republican_guard"
    else:
        require_v23_capability(actor, db, "traffic.issue_fine", "police", allow_admin=True, unit_id="traffic")
        fine_reason = data.reason.strip()
        action_faction = "police"
    target = db.get(Account, data.target_account_id)
    if not target: raise HTTPException(404, "Player not found")
    if target.id == actor.id: raise HTTPException(400, "You cannot fine yourself")
    fine = TrafficFine(account_id=target.id, issued_by=actor.id, reason=fine_reason, amount=data.amount)
    db.add(fine)
    db.flush()
    guard_event = _guard_record_discipline_event(db, target.id, "guard_fine", str(fine.id), actor.id, int(time.time())) if action_faction == "republican_guard" else None
    db.add(FactionActionLog(account_id=actor.id, faction_id=action_faction, action_key="discipline.issue_fine", target_account_id=target.id, details=f"amount={data.amount};reason={data.reason.strip()}"))
    db.commit(); db.refresh(fine)
    if guard_event and guard_event.get("banned"):
        await live_world.notify_account(target.id, {"type":"admin_notice","action":"ban","reason":"تجاوز 5 مخالفات من الحرس الجمهوري خلال يوم واحد","duration_seconds":10 * 3600})
    return {"success": True, "fine_id": fine.id, "amount": fine.amount, "issued_by_faction": action_faction, "guard_discipline": guard_event}

@app.get("/police/fines")
def my_fines(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    rows = db.scalars(select(TrafficFine).where(TrafficFine.account_id == account.id).order_by(TrafficFine.id.desc()).limit(100)).all()
    return [{"id": r.id, "reason": r.reason, "amount": r.amount, "paid": r.paid, "created_at": r.created_at.isoformat()} for r in rows]

@app.post("/police/fines/{fine_id}/pay")
def pay_fine(fine_id: int, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    fine = db.get(TrafficFine, fine_id)
    if not fine or fine.account_id != account.id: raise HTTPException(404, "Fine not found")
    if fine.paid: raise HTTPException(409, "Fine already paid")
    profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
    if not profile or profile.cash < fine.amount: raise HTTPException(400, "Insufficient cash")
    profile.cash -= fine.amount; fine.paid = True
    db.add(WalletTransaction(account_id=account.id, amount=-fine.amount, kind="traffic_fine", reason=fine.reason))
    db.commit()
    return {"success": True, "cash": profile.cash}

@app.post("/admin/vehicles/impound")
def impound_vehicle(data: ImpoundIn, actor: Account = Depends(admin_account), db: Session = Depends(db_dep)):
    vehicle = db.get(OwnedVehicle, data.vehicle_id)
    if not vehicle: raise HTTPException(404, "Vehicle not found")
    existing = db.scalar(select(VehicleImpound).where(VehicleImpound.vehicle_id == vehicle.id, VehicleImpound.released == False))
    if existing: raise HTTPException(409, "Vehicle already impounded")
    vehicle.stored = True; vehicle.locked = True; vehicle.lease_token = None; vehicle.lease_until = 0; vehicle.last_state_at = 0
    row = VehicleImpound(vehicle_id=vehicle.id, owner_account_id=vehicle.owner_account_id, reason=data.reason, fee=data.fee)
    db.add(row); db.add(AdminAudit(actor_account_id=actor.id, target_account_id=vehicle.owner_account_id, action="vehicle_impound", reason=data.reason)); db.commit()
    return {"success": True, "impound_id": row.id, "fee": row.fee}

@app.get("/vehicles/impounded")
def my_impounded_vehicles(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    rows = db.scalars(select(VehicleImpound).where(VehicleImpound.owner_account_id == account.id, VehicleImpound.released == False)).all()
    return [{"id": r.id, "vehicle_id": r.vehicle_id, "reason": r.reason, "fee": r.fee} for r in rows]

@app.post("/vehicles/impounded/{impound_id}/release")
def release_impounded_vehicle(impound_id: int, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    row = db.get(VehicleImpound, impound_id)
    if not row or row.owner_account_id != account.id or row.released: raise HTTPException(404, "Impound record not found")
    profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
    if not profile or profile.cash < row.fee: raise HTTPException(400, "Insufficient cash")
    vehicle = db.get(OwnedVehicle, row.vehicle_id)
    profile.cash -= row.fee; row.released = True
    if vehicle: vehicle.stored = True
    db.add(WalletTransaction(account_id=account.id, amount=-row.fee, kind="impound_release", reason="Vehicle impound release"))
    db.commit()
    return {"success": True, "cash": profile.cash}


# V15: expanded staff player directory and controlled teleport action.
@app.get("/admin/players")
def admin_players(search: str = "", limit: int = 50, actor: Account = Depends(admin_account), db: Session = Depends(db_dep)):
    safe_limit = max(1, min(limit, 100))
    query = select(Account).order_by(Account.id.desc())
    if search.strip():
        term = "%" + search.strip().lower()[:64] + "%"
        query = query.where(or_(Account.email.ilike(term), Account.id.in_(select(Profile.account_id).where(Profile.display_name.ilike(term)))))
    accounts = db.scalars(query.limit(safe_limit)).all()
    result = []
    for item in accounts:
        profile = db.scalar(select(Profile).where(Profile.account_id == item.id))
        result.append({"account_id":item.id,"email":item.email,"role":item.role,
            "display_name":profile.display_name if profile else "",
            "level":profile.level if profile else 0,"faction":profile.faction if profile else "",
            "job":profile.job if profile else "","wanted":profile.wanted if profile else 0,
            "online":live_world.is_online(item.id)})
    return result

@app.get("/admin/players/{target_account_id}")
def admin_player_detail(target_account_id: int, actor: Account = Depends(admin_account), db: Session = Depends(db_dep)):
    target = db.get(Account, target_account_id)
    if not target: raise HTTPException(404, "Player not found")
    profile = db.scalar(select(Profile).where(Profile.account_id == target.id))
    state = db.get(PlayerState, target.id)
    punishments = db.scalars(select(Punishment).where(Punishment.target_account_id == target.id).order_by(Punishment.id.desc()).limit(20)).all()
    return {"account_id":target.id,"email":target.email,"role":target.role,
        "profile":{"display_name":profile.display_name,"level":profile.level,"xp":profile.xp,"cash":profile.cash,"bank":profile.bank,"faction":profile.faction,"job":profile.job,"wanted":profile.wanted,"jail_until":profile.jail_until} if profile else None,
        "online":live_world.is_online(target.id),
        "last_position":{"x":state.x,"y":state.y,"z":state.z,"heading":state.heading} if state else None,
        "recent_punishments":[{"action":p.action,"reason":p.reason,"active":p.active,"expires_at":p.expires_at} for p in punishments]}

@app.post("/admin/players/teleport")
async def admin_teleport(data: AdminTeleportIn, actor: Account = Depends(admin_account), db: Session = Depends(db_dep)):
    target = db.get(Account, data.target_account_id)
    if not target: raise HTTPException(404, "Player not found")
    state = db.get(PlayerState, target.id)
    if state is None:
        state = PlayerState(account_id=target.id,x=data.x,y=data.y,z=data.z)
        db.add(state)
    else:
        state.x,state.y,state.z=data.x,data.y,data.z
    profile = db.scalar(select(Profile).where(Profile.account_id == target.id))
    if profile: profile.last_x,profile.last_y,profile.last_z=data.x,data.y,data.z
    db.add(AdminAudit(actor_account_id=actor.id,target_account_id=target.id,action="teleport",reason="Admin teleport to configured coordinates"))
    db.commit()
    await live_world.notify_account(target.id,{"type":"admin_teleport","x":data.x,"y":data.y,"z":data.z})
    return {"success":True,"target_account_id":target.id,"online":live_world.is_online(target.id),"position":[data.x,data.y,data.z]}

# V15: persistent phone inbox, crafting, achievements and player-to-player market.
PHONE_MESSAGE_COOLDOWN_SECONDS = 3

@app.post("/phone/messages")
def phone_send(data: PhoneMessageIn, account: Account = Depends(current_account), db: Session = Depends(serialized_write_db_dep)):
    body = data.message.strip()
    if not body:
        raise HTTPException(400, "Message cannot be empty")
    recipient = db.scalar(select(Account).where(Account.id == data.recipient_account_id))
    if data.recipient_account_id == account.id or not recipient or recipient.server_id != account.server_id:
        raise HTTPException(404, "Recipient not found")
    sender_profile = db.scalar(select(Profile).where(Profile.account_id == account.id).with_for_update())
    if not sender_profile:
        raise HTTPException(404, "Sender profile not found")
    now = datetime.now(timezone.utc)
    recent = db.scalar(select(PhoneMessage).where(PhoneMessage.sender_id == account.id).order_by(PhoneMessage.id.desc()).limit(1))
    if recent and (now - recent.created_at.replace(tzinfo=timezone.utc)).total_seconds() < PHONE_MESSAGE_COOLDOWN_SECONDS:
        raise HTTPException(429, "Please wait before sending another message")
    row = PhoneMessage(sender_id=account.id, recipient_id=data.recipient_account_id, body=body)
    db.add(row); db.commit(); db.refresh(row)
    return {"success": True, "message_id": row.id, "created_at": row.created_at.isoformat()}

@app.get("/phone/messages")
def phone_inbox(unread_only: bool = False, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    query = select(PhoneMessage).where((PhoneMessage.sender_id == account.id) | (PhoneMessage.recipient_id == account.id))
    if unread_only: query = query.where(PhoneMessage.recipient_id == account.id, PhoneMessage.read_at.is_(None))
    rows = db.scalars(query.order_by(PhoneMessage.id.desc()).limit(100)).all()
    return [{"id":r.id,"sender_id":r.sender_id,"recipient_id":r.recipient_id,"message":r.body,"read":r.read_at is not None,"created_at":r.created_at.isoformat()} for r in reversed(rows)]

@app.post("/phone/messages/{message_id}/read")
def phone_mark_read(message_id: int, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    row = db.get(PhoneMessage, message_id)
    if not row or row.recipient_id != account.id: raise HTTPException(404, "Message not found")
    if row.read_at is None: row.read_at = datetime.now(timezone.utc); db.commit()
    return {"success": True, "read": True}

CRAFT_RECIPES = {
    "basic_medkit": {"requires": {"bandage": 2, "water": 1}, "gives": {"medkit": 1}, "label": "حقيبة إسعاف بسيطة"},
    "repair_kit": {"requires": {"metal_scrap": 3, "toolbox": 1}, "gives": {"repair_kit": 1}, "label": "عدة إصلاح"},
    "sandwich": {"requires": {"bread": 1, "water": 1}, "gives": {"sandwich": 2}, "label": "شطيرتان"},
}

@app.get("/crafting/recipes")
def crafting_recipes(account: Account = Depends(current_account)):
    return [{"recipe_id":k,"name":v["label"],"requires":v["requires"],"gives":v["gives"]} for k,v in CRAFT_RECIPES.items()]

@app.post("/crafting/craft")
def crafting_craft(data: CraftIn, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    recipe = CRAFT_RECIPES.get(data.recipe_id)
    if not recipe: raise HTTPException(404, "Recipe not found")
    rows = {r.item_id:r for r in db.scalars(select(PlayerItem).where(PlayerItem.account_id == account.id)).all()}
    for item_id, needed in recipe["requires"].items():
        if not rows.get(item_id) or rows[item_id].quantity < needed * data.quantity:
            raise HTTPException(400, "Missing crafting materials: " + item_id)
    for item_id, needed in recipe["requires"].items():
        rows[item_id].quantity -= needed * data.quantity
        if rows[item_id].quantity == 0: db.delete(rows[item_id])
    for item_id, amount in recipe["gives"].items():
        output = rows.get(item_id)
        if output: output.quantity += amount * data.quantity
        else: db.add(PlayerItem(account_id=account.id,item_id=item_id,quantity=amount*data.quantity))
    db.commit()
    return {"success":True,"crafted":recipe["gives"],"quantity":data.quantity}

ACHIEVEMENT_CATALOG = {
    "first_job": (250, 50, "أول وظيفة"),
    "social_butterfly": (500, 100, "تكوين صداقات"),
    "first_property": (1500, 250, "أول عقار"),
    "first_vehicle": (1000, 150, "أول مركبة"),
    "law_abiding": (300, 75, "مواطن ملتزم"),
    "veteran_10": (2500, 500, "مخضرم المستوى 10"),
}

@app.get("/progression/achievements")
def progression_achievements(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    unlocked = {r.achievement_key:r for r in db.scalars(select(Achievement).where(Achievement.account_id == account.id)).all()}
    return [{"key":k,"name":v[2],"reward_cash":v[0],"reward_xp":v[1],"unlocked":k in unlocked,"unlocked_at":unlocked[k].unlocked_at.isoformat() if k in unlocked else None} for k,v in ACHIEVEMENT_CATALOG.items()]

@app.post("/progression/achievements/{achievement_key}/claim")
def progression_claim(achievement_key: str, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    reward = ACHIEVEMENT_CATALOG.get(achievement_key)
    if not reward: raise HTTPException(404, "Achievement not found")
    if db.scalar(select(Achievement).where(Achievement.account_id == account.id, Achievement.achievement_key == achievement_key)):
        raise HTTPException(409, "Achievement already claimed")
    profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
    if not profile: raise HTTPException(404, "Profile missing")
    eligible = {
        "first_job": db.scalar(select(JobRun).where(JobRun.account_id == account.id, JobRun.status == "completed")) is not None,
        "social_butterfly": db.scalar(select(Friendship).where(((Friendship.requester_id == account.id) | (Friendship.addressee_id == account.id)), Friendship.status == "accepted")) is not None,
        "first_property": db.scalar(select(OwnedProperty).where(OwnedProperty.owner_account_id == account.id)) is not None,
        "first_vehicle": db.scalar(select(OwnedVehicle).where(OwnedVehicle.owner_account_id == account.id)) is not None,
        "law_abiding": profile.wanted == 0,
        "veteran_10": profile.level >= 10,
    }
    if not eligible[achievement_key]: raise HTTPException(400, "Achievement requirements not met")
    cash, xp, _ = reward
    profile.cash += cash; profile.xp += xp
    while profile.xp >= profile.level * 1000:
        profile.xp -= profile.level * 1000; profile.level += 1
    db.add(Achievement(account_id=account.id,achievement_key=achievement_key,reward_cash=cash,reward_xp=xp))
    db.add(WalletTransaction(account_id=account.id,amount=cash,kind="achievement",reason=achievement_key))
    db.commit()
    return {"success":True,"cash_reward":cash,"xp_reward":xp,"level":profile.level,"xp":profile.xp}

@app.post("/market/trades")
def market_create(data: TradeCreateIn, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    item = db.scalar(select(PlayerItem).where(PlayerItem.account_id == account.id, PlayerItem.item_id == data.item_id))
    if not item or item.quantity < data.quantity: raise HTTPException(400, "Insufficient item quantity")
    item.quantity -= data.quantity
    if item.quantity == 0: db.delete(item)
    listing = TradeListing(seller_id=account.id,item_id=data.item_id,quantity=data.quantity,price=data.price)
    db.add(listing); db.commit(); db.refresh(listing)
    return {"success":True,"listing_id":listing.id,"status":listing.status}

@app.get("/market/trades")
def market_list(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    rows = db.scalars(select(TradeListing).where(TradeListing.status == "active").order_by(TradeListing.id.desc()).limit(100)).all()
    return [{"id":r.id,"seller_id":r.seller_id,"item_id":r.item_id,"quantity":r.quantity,"price":r.price,"created_at":r.created_at.isoformat()} for r in rows]

@app.post("/market/trades/{listing_id}/buy")
def market_buy(listing_id: int, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    listing = db.scalar(select(TradeListing).where(TradeListing.id == listing_id).with_for_update())
    if not listing or listing.status != "active": raise HTTPException(404, "Active listing not found")
    if listing.seller_id == account.id: raise HTTPException(400, "Cannot buy your own listing")
    buyer = db.scalar(select(Profile).where(Profile.account_id == account.id).with_for_update())
    seller = db.scalar(select(Profile).where(Profile.account_id == listing.seller_id).with_for_update())
    if not buyer or not seller or buyer.bank < listing.price: raise HTTPException(400, "Insufficient bank balance")
    buyer.bank -= listing.price; seller.bank += listing.price; listing.status = "sold"; listing.buyer_id = account.id
    item = db.scalar(select(PlayerItem).where(PlayerItem.account_id == account.id, PlayerItem.item_id == listing.item_id))
    if item: item.quantity += listing.quantity
    else: db.add(PlayerItem(account_id=account.id,item_id=listing.item_id,quantity=listing.quantity))
    db.add(WalletTransaction(account_id=account.id,amount=-listing.price,kind="market_purchase",reason=f"listing:{listing.id}"))
    db.add(WalletTransaction(account_id=listing.seller_id,amount=listing.price,kind="market_sale",reason=f"listing:{listing.id}"))
    db.commit()
    return {"success":True,"listing_id":listing.id,"bank_balance":buyer.bank,"item_id":listing.item_id,"quantity":listing.quantity}

@app.post("/market/trades/{listing_id}/cancel")
def market_cancel(listing_id: int, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    listing = db.get(TradeListing, listing_id)
    if not listing or listing.seller_id != account.id or listing.status != "active": raise HTTPException(404, "Active listing not found")
    listing.status = "cancelled"
    item = db.scalar(select(PlayerItem).where(PlayerItem.account_id == account.id, PlayerItem.item_id == listing.item_id))
    if item: item.quantity += listing.quantity
    else: db.add(PlayerItem(account_id=account.id,item_id=listing.item_id,quantity=listing.quantity))
    db.commit()
    return {"success":True,"returned_item":listing.item_id,"quantity":listing.quantity}


# V18: server-side zone policy. Coordinates are read from persisted player states, never from this request.
def _zone_for_position(db: Session, state: Optional[PlayerState]):
    if state is None:
        return None
    zones = db.scalars(select(WorldZone).where(WorldZone.active == True).order_by(WorldZone.radius.asc())).all()
    for zone in zones:
        dx = state.x - zone.center_x
        dy = state.y - zone.center_y
        dz = state.z - zone.center_z
        if dx*dx + dy*dy + dz*dz <= zone.radius*zone.radius:
            return zone
    return None

@app.post("/admin/world-zones")
def admin_create_world_zone(data: WorldZoneIn, actor: Account = Depends(admin_account), db: Session = Depends(db_dep)):
    if db.scalar(select(WorldZone).where(WorldZone.zone_key == data.zone_key)):
        raise HTTPException(409, "Zone key already exists")
    zone = WorldZone(zone_key=data.zone_key, display_name=data.display_name.strip(), zone_type=data.zone_type,
                     center_x=data.x, center_y=data.y, center_z=data.z, radius=data.radius,
                     active=data.active, created_by=actor.id)
    db.add(zone); db.flush()
    db.add(AdminAudit(actor_account_id=actor.id, target_account_id=None, action="zone_create", reason=f"{zone.zone_key}:{zone.zone_type}", duration_seconds=0))
    db.commit(); db.refresh(zone)
    return {"success":True,"zone":_zone_payload(zone)}

def _zone_payload(zone: WorldZone):
    return {"id":zone.id,"zone_key":zone.zone_key,"display_name":zone.display_name,"zone_type":zone.zone_type,
            "center":[zone.center_x,zone.center_y,zone.center_z],"radius":zone.radius,"active":zone.active}

@app.get("/world-zones")
def list_world_zones(db: Session = Depends(db_dep)):
    rows = db.scalars(select(WorldZone).where(WorldZone.active == True).order_by(WorldZone.id)).all()
    return {"zones":[_zone_payload(z) for z in rows],"policy":{"safe":"لا يسمح بالاعتداء","public":"منطقة عامة؛ لا يسمح بالاعتداء","red":"منطقة خطرة؛ يسمح بالقتال وفق قواعد اللعبة"}}

@app.patch("/admin/world-zones/{zone_id}")
def admin_update_world_zone(zone_id: int, data: WorldZoneIn, actor: Account = Depends(admin_account), db: Session = Depends(db_dep)):
    zone = db.get(WorldZone, zone_id)
    if not zone: raise HTTPException(404, "Zone not found")
    duplicate = db.scalar(select(WorldZone).where(WorldZone.zone_key == data.zone_key, WorldZone.id != zone_id))
    if duplicate: raise HTTPException(409, "Zone key already exists")
    zone.zone_key=data.zone_key; zone.display_name=data.display_name.strip(); zone.zone_type=data.zone_type
    zone.center_x=data.x; zone.center_y=data.y; zone.center_z=data.z; zone.radius=data.radius; zone.active=data.active
    db.add(AdminAudit(actor_account_id=actor.id, target_account_id=None, action="zone_update", reason=f"{zone.zone_key}:{zone.zone_type}:active={zone.active}", duration_seconds=0))
    db.commit(); db.refresh(zone)
    return {"success":True,"zone":_zone_payload(zone)}

@app.get("/world-zones/me")
def my_world_zone(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    state = db.get(PlayerState, account.id)
    zone = _zone_for_position(db, state)
    return {"inside_zone":zone is not None,"zone":_zone_payload(zone) if zone else None,
            "combat_allowed":bool(zone and zone.zone_type == "red"),"position_source":"server_saved_player_state"}

@app.post("/combat/authorize")
def authorize_pvp(data: CombatAuthorizeIn, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    if data.target_account_id == account.id: raise HTTPException(400, "Cannot target yourself")
    if not db.get(Account, data.target_account_id): raise HTTPException(404, "Target player not found")
    attacker_state = db.get(PlayerState, account.id)
    target_state = db.get(PlayerState, data.target_account_id)
    attacker_zone = _zone_for_position(db, attacker_state)
    target_zone = _zone_for_position(db, target_state)
    allowed = bool(attacker_zone and target_zone and attacker_zone.id == target_zone.id and attacker_zone.zone_type == "red")
    reason = "both_players_inside_same_active_red_zone" if allowed else "pvp_requires_both_players_inside_same_red_zone"
    db.add(ZoneSecurityLog(actor_account_id=account.id,target_account_id=data.target_account_id,
                           zone_id=attacker_zone.id if attacker_zone else None,action=data.action,
                           decision="allowed" if allowed else "blocked",reason=reason))
    db.commit()
    if not allowed: raise HTTPException(403, "القتال مسموح فقط عندما يكون اللاعبان داخل نفس المنطقة الحمراء")
    return {"authorized":True,"zone":_zone_payload(attacker_zone),"logged":True}

@app.get("/admin/world-zones/security-log")
def admin_zone_security_log(limit: int = 100, actor: Account = Depends(admin_account), db: Session = Depends(db_dep)):
    rows = db.scalars(select(ZoneSecurityLog).order_by(ZoneSecurityLog.id.desc()).limit(max(1,min(limit,500)))).all()
    return [{"id":r.id,"actor":r.actor_account_id,"target":r.target_account_id,"zone_id":r.zone_id,
             "action":r.action,"decision":r.decision,"reason":r.reason,"created_at":r.created_at.isoformat()} for r in rows]
# V22 cumulative economy, civic jobs, property rentals, businesses, and auditable money.
import uuid
from sqlalchemy import event

JOB_CATALOG_V22 = {
 "taxi_driver":("سائق أجرة","موقف سيارات الأجرة","مطار ← وسط المدينة",95,185,1,["استلام راكب","توصيل الراكب"]),
 "bus_driver":("سائق حافلة","محطة الحافلات المركزية","المحطة ← الجامعة ← الميناء",130,240,1,["مرّ بالمحطة الجامعية","أكمل الجولة"]),
 "delivery_driver":("توصيل الطلبات","مركز التوصيل","المتجر ← الحي السكني",90,190,1,["استلم الطرد","سلّم الطرد"]),
 "trucker":("نقل البضائع","مستودع الميناء","الميناء ← المنطقة الصناعية",180,340,2,["حمّل الشحنة","سلّم الشحنة"]),
 "mechanic":("ميكانيكي","ورشة المدينة","الورشة ← موقع المركبة المعطلة",150,280,2,["افحص المركبة","أكمل الإصلاح"]),
 "medic":("مسعف","المستشفى المركزي","المستشفى ← نقطة البلاغ",160,300,2,["استلم نداء الإسعاف","أكمل الاستجابة"]),
 "cleaner":("عامل نظافة","مستودع البلدية","ساحة البلدية ← الحديقة العامة",75,145,1,["نظّف الموقع الأول","نظّف الموقع الثاني"]),
 "farmer":("مزارع","مزارع الوادي","الحقل ← سوق المزارعين",100,205,1,["احصد المحصول","ورّد المحصول"]),
 "miner":("عامل مناجم","منجم التلال","المنجم ← مصنع الصهر",155,310,2,["استخرج الخام","ورّد الخام"]),
 "builder":("عامل بناء","مكتب المقاولات","موقع البناء ← مستودع المواد",145,290,2,["استلم المواد","أنجز مرحلة البناء"]),
 "government":("موظف حكومي","مبنى البلدية","البلدية ← مكتب الخدمات",170,320,3,["استقبل معاملة","أنجز المعاملة"]),
 "pilot":("طيار مدني","مطار المدينة","المطار ← مطار الساحل",280,520,4,["أكمل فحص ما قبل الرحلة","أكمل مسار الرحلة"]),
 "courier_bike":("مندوب دراجة","سوق المدينة","السوق ← الحي القديم",80,170,1,["استلم الطلب","سلّم الطلب"]),
 "security":("حارس أمن","مركز الأمن الخاص","المركز ← نقطة الحراسة",130,250,2,["استلم الموقع","أكمل الدورية"]),
 "street_racer":("متسابق سيارات","حلبة سباقات المدينة","منطقة الفحص الفني ← بوابة الانطلاق ← نقاط المسار ← خط النهاية",140,320,2,["اجتياز فحص المركبة والسلامة","الانطلاق بعد إشارة السباق","اجتياز نقاط المسار بالترتيب","عبور خط النهاية وتسجيل الزمن"]),
}

# Server-owned GPS checkpoints for every civilian job. Street racing is handled
# by the dedicated weekly race system, never by generic job progress.
JOB_STAGE_WAYPOINTS_V22 = {
    "taxi_driver": [
        {"name": "موقف سيارات الأجرة بالمطار", "x": 4250.0, "z": -300.0},
        {"name": "وسط المدينة — المسرح", "x": 62.0, "z": 14.0},
    ],
    "bus_driver": [
        {"name": "مأوى الحافلات وسط المدينة", "x": -82.0, "z": -18.0},
        {"name": "محطة الميناء", "x": -4050.0, "z": 600.0},
    ],
    "delivery_driver": [
        {"name": "شارع المطاعم", "x": 150.0, "z": -100.0},
        {"name": "سوق السيارات وسط المدينة", "x": -14.0, "z": -14.0},
    ],
    "trucker": [
        {"name": "مجمع الميناء", "x": -4200.0, "z": 0.0},
        {"name": "ساحة الحاويات", "x": -4050.0, "z": 600.0},
    ],
    "mechanic": [
        {"name": "معرض السيارات القياسي", "x": 112.0, "z": 30.0},
        {"name": "مزاد المركبات", "x": -120.0, "z": -20.0},
    ],
    "medic": [
        {"name": "المستشفى المركزي", "x": 0.0, "z": -1362.0},
        {"name": "عيادة الإسعاف", "x": 180.0, "z": -1362.0},
    ],
    "cleaner": [
        {"name": "ملحق البلدية", "x": 500.0, "z": -800.0},
        {"name": "حديقة السوق القديم", "x": 125.0, "z": -125.0},
    ],
    "farmer": [
        {"name": "مشتل السوق القديم", "x": 125.0, "z": -125.0},
        {"name": "مركز توريد المنتجات — شارع المطاعم", "x": 150.0, "z": -100.0},
    ],
    "miner": [
        {"name": "منطقة الجبال", "x": -2800.0, "z": -2800.0},
        {"name": "الساحة الصناعية", "x": -3300.0, "z": -3300.0},
    ],
    "builder": [
        {"name": "الساحة الصناعية", "x": -3300.0, "z": -3300.0},
        {"name": "ملحق البلدية", "x": 500.0, "z": -800.0},
    ],
    "government": [
        {"name": "ملحق البلدية", "x": 500.0, "z": -800.0},
        {"name": "مقر البرلمان", "x": 900.0, "z": -800.0},
    ],
    "pilot": [
        {"name": "حظيرة الطائرات", "x": 3900.0, "z": -300.0},
        {"name": "مبنى المطار الدولي", "x": 4250.0, "z": -300.0},
    ],
    "courier_bike": [
        {"name": "سوق السيارات وسط المدينة", "x": -14.0, "z": -14.0},
        {"name": "شارع المطاعم", "x": 150.0, "z": -100.0},
    ],
    "security": [
        {"name": "مقر الشرطة", "x": -2800.0, "z": 2800.0},
        {"name": "مقر الحرس الجمهوري", "x": 2750.0, "z": -4075.0},
    ],
}
JOB_STAGE_WAYPOINT_RADIUS_V22 = 18.0
JOB_STAGE_POSE_MAX_AGE_SECONDS_V22 = 12.0


def _v22_waypoint_payload(job_id: str, stage_index: int):
    route = JOB_STAGE_WAYPOINTS_V22.get(job_id, [])
    if stage_index < 0 or stage_index >= len(route):
        return None
    point = route[stage_index]
    return {
        "stage": stage_index + 1,
        "name": point["name"],
        "x": float(point["x"]),
        "z": float(point["z"]),
        "radius_m": JOB_STAGE_WAYPOINT_RADIUS_V22,
    }


def _v22_current_world_position(account_id: int):
    session = live_world.by_account.get(account_id)
    if not session:
        return None
    room, ws = session
    entry = live_world.rooms.get(room, {}).get(account_id)
    if not entry or entry.get("ws") is not ws:
        return None
    state = entry.get("state")
    last_pose = live_world.last_pose.get(account_id)
    if not state or not last_pose:
        return None
    age = time.monotonic() - float(last_pose[3])
    if age > JOB_STAGE_POSE_MAX_AGE_SECONDS_V22:
        return None
    return {"x": float(state.get("x", 0.0)), "z": float(state.get("z", 0.0)), "age": age}


class V22EconomyAudit(Base):
    __tablename__="v22_economy_audit"
    id: Mapped[int]=mapped_column(Integer,primary_key=True)
    reference: Mapped[str]=mapped_column(String(64),unique=True,index=True)
    account_id: Mapped[int]=mapped_column(ForeignKey("accounts.id"),index=True)
    actor_account_id: Mapped[Optional[int]]=mapped_column(Integer,nullable=True)
    currency: Mapped[str]=mapped_column(String(8))
    pocket: Mapped[str]=mapped_column(String(12))
    delta: Mapped[int]=mapped_column(Integer)
    before_balance: Mapped[int]=mapped_column(Integer)
    after_balance: Mapped[int]=mapped_column(Integer)
    kind: Mapped[str]=mapped_column(String(32),index=True)
    memo: Mapped[str]=mapped_column(String(180))
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
class V22JobProgress(Base):
    __tablename__="v22_job_progress"
    id: Mapped[int]=mapped_column(Integer,primary_key=True)
    run_id: Mapped[int]=mapped_column(ForeignKey("job_runs.id"),index=True)
    stage: Mapped[str]=mapped_column(String(40))
    reference: Mapped[str]=mapped_column(String(64),unique=True)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
class V22Rental(Base):
    __tablename__="v22_rentals"
    id: Mapped[int]=mapped_column(Integer,primary_key=True)
    property_id: Mapped[int]=mapped_column(ForeignKey("owned_properties.id"),index=True)
    landlord_id: Mapped[int]=mapped_column(ForeignKey("accounts.id"),index=True)
    tenant_id: Mapped[int]=mapped_column(ForeignKey("accounts.id"),index=True)
    weekly_rent: Mapped[int]=mapped_column(Integer)
    expires_at: Mapped[int]=mapped_column(Integer)
    status: Mapped[str]=mapped_column(String(16),default="active",index=True)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
class V22BusinessEmployee(Base):
    __tablename__="v22_business_employees"
    id: Mapped[int]=mapped_column(Integer,primary_key=True)
    business_id: Mapped[int]=mapped_column(ForeignKey("business_ownership.id"),index=True)
    account_id: Mapped[int]=mapped_column(ForeignKey("accounts.id"),index=True)
    role: Mapped[str]=mapped_column(String(24),default="staff")
    salary: Mapped[int]=mapped_column(Integer,default=0)
    active: Mapped[bool]=mapped_column(default=True)
    __table_args__=(UniqueConstraint("business_id","account_id",name="uq_v22_business_employee"),)
class V22BusinessStock(Base):
    __tablename__="v22_business_stock"
    id: Mapped[int]=mapped_column(Integer,primary_key=True)
    business_id: Mapped[int]=mapped_column(ForeignKey("business_ownership.id"),index=True)
    item_id: Mapped[str]=mapped_column(String(40))
    quantity: Mapped[int]=mapped_column(Integer,default=0)
    __table_args__=(UniqueConstraint("business_id","item_id",name="uq_v22_business_stock"),)
class V22Invoice(Base):
    __tablename__="v22_invoices"
    id: Mapped[int]=mapped_column(Integer,primary_key=True)
    issuer_id: Mapped[int]=mapped_column(ForeignKey("accounts.id"),index=True)
    payer_id: Mapped[int]=mapped_column(ForeignKey("accounts.id"),index=True)
    business_id: Mapped[Optional[int]]=mapped_column(ForeignKey("business_ownership.id"),nullable=True)
    amount: Mapped[int]=mapped_column(Integer)
    memo: Mapped[str]=mapped_column(String(160))
    status: Mapped[str]=mapped_column(String(16),default="open",index=True)
    due_at: Mapped[int]=mapped_column(Integer)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
class V22Input(BaseModel):
    idempotency_key: str=Field(min_length=12,max_length=64)
class V22TransferIn(V22Input): recipient_account_id:int=Field(gt=0); amount:int=Field(gt=0,le=1000000); from_pocket:str=Field(default="bank",pattern="^(cash|bank)$"); to_pocket:str=Field(default="bank",pattern="^(cash|bank)$"); memo:str=Field(default="تحويل لاعب",max_length=120)
class V22JobStartIn(BaseModel): job_id:str=Field(min_length=2,max_length=32)
class V22JobProgressIn(V22Input): run_id:int=Field(gt=0); stage:str=Field(min_length=1,max_length=40)
class V22RentIn(V22Input): tenant_id:int=Field(gt=0); weekly_rent:int=Field(gt=50,le=50000)
class V22InvoiceIn(BaseModel): payer_id:int=Field(gt=0); amount:int=Field(gt=1,le=500000); memo:str=Field(min_length=2,max_length=160)
class V22HireIn(BaseModel): account_id:int=Field(gt=0); salary:int=Field(ge=50,le=50000); role:str=Field(default="staff",pattern="^(staff|manager)$")
class V22StockIn(BaseModel): item_id:str=Field(min_length=2,max_length=40); quantity:int=Field(gt=0,le=10000)
class V22TradeIn(BaseModel): recipient_account_id:int=Field(gt=0); amount:int=Field(gt=0,le=1000000)

# Global ORM guard: every persisted cash/bank mutation, including older V21 codepaths,
# receives immutable before/after evidence in the same database transaction.
@event.listens_for(Session,"before_flush")
def _v22_audit_profile_balance_changes(session, flush_context, instances):
    if session.info.get("v22_auditing"): return
    session.info["v22_auditing"]=True
    try:
        for obj in list(session.dirty):
            if not isinstance(obj,Profile): continue
            for pocket in ("cash","bank"):
                hist=__import__("sqlalchemy").inspect(obj).attrs[pocket].history
                if hist.has_changes() and hist.deleted and hist.added:
                    before,after=int(hist.deleted[0]),int(hist.added[0])
                    if before!=after:
                        if after < 0 or after > 2_000_000_000:
                            raise HTTPException(409,"Balance mutation rejected by V22 wallet bounds")
                        session.add(V22EconomyAudit(reference="V22-"+uuid.uuid4().hex,account_id=obj.account_id,actor_account_id=session.info.get("actor_account_id"),currency="USD",pocket=pocket,delta=after-before,before_balance=before,after_balance=after,kind="balance_mutation",memo="تسجيل تلقائي لتغيير رصيد"))
    finally: session.info.pop("v22_auditing",None)

def _v22_money(session, profile, pocket, delta, kind, memo, actor_id=None):
    if pocket not in ("cash","bank") or not isinstance(delta,int) or delta==0: raise HTTPException(400,"Invalid monetary posting")
    before=int(getattr(profile,pocket)); after=before+delta
    if after<0 or after>2_000_000_000: raise HTTPException(400,"Insufficient funds or wallet cap exceeded")
    setattr(profile,pocket,after)
    session.add(V22EconomyAudit(reference="V22-"+uuid.uuid4().hex,account_id=profile.account_id,actor_account_id=actor_id,currency="USD",pocket=pocket,delta=delta,before_balance=before,after_balance=after,kind=kind,memo=memo[:180]))
    return after

def _v22_profile(db, account_id):
    return db.scalar(select(Profile).where(Profile.account_id==account_id).with_for_update())

@app.get("/v22/economy/account")
def v22_account(account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    p=_v22_profile(db,account.id)
    return {"cash":p.cash,"bank":p.bank,"currency":"USD","tax_rate":0.05,"transaction_policy":"all_profile_balance_changes_audited"}
@app.get("/v22/economy/ledger")
def v22_ledger(limit:int=100,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    rows=db.scalars(select(V22EconomyAudit).where(V22EconomyAudit.account_id==account.id).order_by(V22EconomyAudit.id.desc()).limit(max(1,min(limit,200)))).all()
    return [dict(reference=r.reference,currency=("USD" if r.currency in ("WCR","USD") else r.currency),pocket=r.pocket,delta=r.delta,before=r.before_balance,after=r.after_balance,kind=r.kind,memo=r.memo,created_at=r.created_at.isoformat()) for r in rows]
@app.post("/v22/economy/transfer")
def v22_transfer(data:V22TransferIn,account:Account=Depends(current_account),db:Session=Depends(serialized_write_db_dep)):
    # Idempotency is enforced by the audit reference, and both sides commit together.
    ref="V22-XFER-"+data.idempotency_key
    request_fingerprint=f"to:{data.recipient_account_id}|amount:{data.amount}|from:{data.from_pocket}|to:{data.to_pocket}|memo:{data.memo}"
    existing=db.scalar(select(V22EconomyAudit).where(V22EconomyAudit.reference==ref))
    if existing:
        if existing.actor_account_id!=account.id or existing.memo!=request_fingerprint:
            raise HTTPException(409,"Idempotency key already used for a different transfer")
        return {"success":True,"reference":ref,"duplicate":True}
    if account.id==data.recipient_account_id: raise HTTPException(400,"Cannot transfer to yourself")
    recipient_account = db.scalar(select(Account).where(Account.id == data.recipient_account_id))
    if not recipient_account or recipient_account.server_id != account.server_id:
        raise HTTPException(404, "Recipient profile not found on this server")
    payer=_v22_profile(db,account.id); payee=_v22_profile(db,data.recipient_account_id)
    if not payer or not payee: raise HTTPException(404,"Account profile not found")
    if data.amount>50000: raise HTTPException(400,"Per-transfer anti-inflation limit is 50000")
    _v22_money(db,payer,data.from_pocket,-data.amount,"player_transfer",data.memo,account.id)
    _v22_money(db,payee,data.to_pocket,data.amount,"player_transfer",data.memo,account.id)
    db.add(V22EconomyAudit(reference=ref,account_id=account.id,actor_account_id=account.id,currency="USD",pocket="bank",delta=0,before_balance=payer.bank,after_balance=payer.bank,kind="transfer_reference",memo=request_fingerprint))
    db.commit(); return {"success":True,"reference":ref,"amount":data.amount,"tax":0}
@app.get("/v22/jobs")
def v22_jobs():
    return [{"id":k,"name":v[0],"location":v[1],"route":v[2],"pay_min":v[3],"pay_max":v[4],"min_level":v[5],"stages":v[6],"progression":"rank increases every 10 completed tasks; +3% pay per rank capped at 30%"} for k,v in JOB_CATALOG_V22.items()]
@app.get("/v22/jobs/me")
def v22_my_job(account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    profile=_v22_profile(db,account.id)
    # Retire legacy fishing jobs without leaving players locked in an active run.
    legacy_runs=db.scalars(select(JobRun).where(JobRun.account_id==account.id,JobRun.job_id=="fisher",JobRun.status=="active")).all()
    changed=bool(legacy_runs)
    for legacy_run in legacy_runs:
        legacy_run.status="cancelled"
        legacy_run.completed_at=int(time.time())
    if profile.job == "fisher":
        profile.job = "Unemployed"
        changed=True
    if changed:
        db.commit()
    run=db.scalar(select(JobRun).where(JobRun.account_id==account.id,JobRun.status=="active"))
    active_stages=db.query(V22JobProgress).filter(V22JobProgress.run_id==run.id).count() if run else 0
    required_stages=len(JOB_CATALOG_V22.get(run.job_id,(None,None,None,0,0,0,[]))[6]) if run else 0
    now_utc = datetime.now(timezone.utc)
    day_start = int(now_utc.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
    daily_runs = db.scalars(select(JobRun).where(
        JobRun.account_id == account.id,
        JobRun.status == "completed",
        JobRun.completed_at >= day_start,
    )).all()
    total_completed = db.query(JobRun).filter(JobRun.account_id==account.id,JobRun.status=="completed").count()
    return {
        "job_id":profile.job,
        "active_run":run.id if run else None,
        "active_stages":active_stages,
        "required_stages":required_stages,
        "next_stage":active_stages+1 if run else None,
        "completed":total_completed,
        "daily_completed":len(daily_runs),
        "daily_limit":8,
        "daily_remaining":max(0, 8-len(daily_runs)),
        "daily_earnings":sum(int(item.reward or 0) for item in daily_runs),
        "career_rank":1 + total_completed // 10,
        "career_progress":total_completed % 10,
        "career_next_rank_at":10 - (total_completed % 10),
        "next_waypoint": _v22_waypoint_payload(run.job_id, active_stages) if run else None,
    }
@app.post("/v22/jobs/accept")
def v22_accept_job(data:V22JobStartIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    if data.job_id not in JOB_CATALOG_V22: raise HTTPException(404,"Unknown job")
    if data.job_id=="street_racer": raise HTTPException(409,"استخدم لوحة سباقات المدينة لاختيار سباق السيارات")
    p=_v22_profile(db,account.id); cat=JOB_CATALOG_V22[data.job_id]
    if p.level<cat[5]: raise HTTPException(403,"Character level is too low")
    # A running shift is bound to the job selected when it started. Prevent
    # switching careers mid-shift and changing the reward/stage contract.
    active_run=db.scalar(select(JobRun).where(JobRun.account_id==account.id,JobRun.status=="active"))
    if active_run:
        raise HTTPException(409,"Finish or abandon the active shift before changing jobs")
    p.job=data.job_id; db.commit(); return {"success":True,"job_id":data.job_id,"name":cat[0],"location":cat[1]}
@app.post("/v22/jobs/start")
def v22_start_job(account:Account=Depends(current_account),db:Session=Depends(serialized_write_db_dep)):
    p=_v22_profile(db,account.id); jid=p.job if p.job in JOB_CATALOG_V22 else None
    if not jid: raise HTTPException(400,"Choose an eligible V22 job first")
    if jid=="street_racer": raise HTTPException(409,"استخدم لوحة سباقات المدينة؛ لا تُحتسب مهنة السباق عبر مهام عامة")
    if db.scalar(select(JobRun).where(JobRun.account_id==account.id,JobRun.status=="active")): raise HTTPException(409,"A job run is already active")
    run=JobRun(account_id=account.id,job_id=jid,started_at=int(time.time())); db.add(run); db.commit(); db.refresh(run)
    return {"run_id":run.id,"job_id":jid,"location":JOB_CATALOG_V22[jid][1],"stages":JOB_CATALOG_V22[jid][6],"started_at":run.started_at,"first_waypoint":_v22_waypoint_payload(jid,0)}
JOB_STAGE_MIN_GAP_SECONDS = 8

@app.post("/v22/jobs/progress")
def v22_job_progress(data:V22JobProgressIn,account:Account=Depends(current_account),db:Session=Depends(serialized_write_db_dep)):
    # Lock the run while checking and appending its next stage. This prevents
    # concurrent requests from both advancing the same run at once on PostgreSQL.
    run=db.scalar(select(JobRun).where(JobRun.id==data.run_id).with_for_update())
    if not run or run.account_id!=account.id or run.status!="active": raise HTTPException(404,"Active job run not found")
    if run.job_id=="street_racer": raise HTTPException(409,"سباق السيارات لا يقبل مراحل الوظائف العامة؛ استخدم نقاط السباق المعتمدة")
    stages=JOB_CATALOG_V22.get(run.job_id,(None,None,None,0,0,0,[]))[6]
    done=db.scalars(select(V22JobProgress).where(V22JobProgress.run_id==run.id).order_by(V22JobProgress.id)).all()
    idx=len(done)
    if idx>=len(stages) or data.stage!=f"{idx+1}": raise HTTPException(409,"Submit the next server-defined stage number")
    route = JOB_STAGE_WAYPOINTS_V22.get(run.job_id, [])
    if idx >= len(route):
        raise HTTPException(409, "No server route is configured for this job stage")
    current_position = _v22_current_world_position(account.id)
    if current_position is None:
        raise HTTPException(409, detail={"message": "يجب الاتصال بالعالم وإرسال موقع حديث قبل اعتماد نقطة العمل", "reason": "fresh_world_pose_required"})
    waypoint = route[idx]
    distance = math.hypot(current_position["x"] - float(waypoint["x"]), current_position["z"] - float(waypoint["z"]))
    if distance > JOB_STAGE_WAYPOINT_RADIUS_V22:
        raise HTTPException(409, detail={"message": "أنت بعيد عن نقطة العمل المحددة على الخريطة", "distance_m": round(distance, 1), "required_radius_m": JOB_STAGE_WAYPOINT_RADIUS_V22})
    if done:
        last_stage=done[-1]
        last_created=last_stage.created_at
        if last_created.tzinfo is None:
            last_created=last_created.replace(tzinfo=timezone.utc)
        elapsed_since_stage=(datetime.now(timezone.utc)-last_created).total_seconds()
        if elapsed_since_stage<JOB_STAGE_MIN_GAP_SECONDS:
            retry_after=max(1,int(JOB_STAGE_MIN_GAP_SECONDS-elapsed_since_stage))
            raise HTTPException(429,detail={"message":"تم تسجيل المرحلة السابقة؛ انتظر قبل تسجيل المرحلة التالية","retry_after":retry_after})
    ref="V22-STAGE-"+data.idempotency_key
    if db.scalar(select(V22JobProgress).where(V22JobProgress.reference==ref)): raise HTTPException(409,"Stage already recorded")
    db.add(V22JobProgress(run_id=run.id,stage=str(idx+1),reference=ref)); db.commit()
    return {"success":True,"completed_stages":idx+1,"required_stages":len(stages),"stage_name":stages[idx],"next_waypoint":_v22_waypoint_payload(run.job_id,idx+1)}
@app.post("/v22/jobs/complete/{run_id}")
def v22_complete_job(run_id:int,account:Account=Depends(current_account),db:Session=Depends(serialized_write_db_dep)):
    run=db.scalar(select(JobRun).where(JobRun.id==run_id).with_for_update())
    if not run or run.account_id!=account.id: raise HTTPException(404,"Job run not found")
    if run.status!="active": raise HTTPException(409,"Job already completed")
    if run.job_id=="street_racer": raise HTTPException(409,"لا تُصرف مكافأة السباق عبر إكمال الوظائف العامة")
    # Serialize all paid completions for this account, not merely this run.
    # Locking only JobRun allows two different active runs to pass the daily
    # cap check concurrently and both issue a payout at the limit.
    p=_v22_profile(db,account.id)
    if not p:
        raise HTTPException(404,"Account profile not found")
    cat=JOB_CATALOG_V22.get(run.job_id)
    if not cat: raise HTTPException(400,"Unsupported legacy run")
    count=db.query(V22JobProgress).filter(V22JobProgress.run_id==run.id).count()
    if count<len(cat[6]) or int(time.time())-run.started_at<30: raise HTTPException(400,"Complete all work stages and minimum 30 seconds")
    day_start = int(datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
    daily_completed = db.query(JobRun).filter(
        JobRun.account_id == account.id,
        JobRun.status == "completed",
        JobRun.completed_at >= day_start,
    ).count()
    if daily_completed >= 8:
        raise HTTPException(429, detail={"message":"بلغت الحد اليومي لإكمال 8 ورديات مدفوعة","daily_limit":8,"retry_after_utc":"00:00"})
    completed=db.query(JobRun).filter(JobRun.account_id==account.id,JobRun.job_id==run.job_id,JobRun.status=="completed").count()
    rank=completed//10; reward=min(cat[4]*1.3,int((cat[3]+(account.id*17+run.id*13)%(cat[4]-cat[3]+1))*(1+min(.30,rank*.03))))
    _v22_money(db,p,"cash",reward,"job_salary",f"{run.job_id} run:{run.id}",account.id)
    p.xp+=max(5,reward//10); run.status="completed"; run.completed_at=int(time.time()); run.reward=reward
    db.add(WalletTransaction(account_id=account.id,amount=reward,kind="job_reward",reason=f"v22:{run.job_id}:{run.id}"))
    db.commit(); return {"success":True,"reward":reward,"cash":p.cash,"xp":p.xp,"rank":rank+1}
@app.post("/v22/jobs/abandon/{run_id}")
def v22_abandon_job(run_id:int,account:Account=Depends(current_account),db:Session=Depends(serialized_write_db_dep)):
    run=db.scalar(select(JobRun).where(JobRun.id==run_id).with_for_update())
    if not run or run.account_id!=account.id:
        raise HTTPException(404,"Job run not found")
    if run.status!="active":
        raise HTTPException(409,"Only an active shift can be abandoned")
    run.status="cancelled"
    run.completed_at=int(time.time())
    db.commit()
    return {"success":True,"run_id":run.id,"status":"cancelled","message":"تم إلغاء الوردية دون مكافأة"}

@app.post("/v22/properties/{property_id}/rent")
def v22_offer_rent(property_id:int,data:V22RentIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    prop=db.get(OwnedProperty,property_id)
    if not prop or prop.owner_account_id!=account.id: raise HTTPException(404,"Property not owned")
    if data.tenant_id==account.id or not db.get(Account,data.tenant_id): raise HTTPException(400,"Invalid tenant")
    rental=V22Rental(property_id=property_id,landlord_id=account.id,tenant_id=data.tenant_id,weekly_rent=data.weekly_rent,expires_at=int(time.time())+86400,status="pending")
    db.add(rental); db.commit(); db.refresh(rental); return {"rental_id":rental.id,"status":"pending","expires_at":rental.expires_at}
@app.post("/v22/properties/{property_id}/keys")
def v22_property_key(property_id:int,data:PropertyAccessIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    prop=db.get(OwnedProperty,property_id)
    if not prop or prop.owner_account_id!=account.id: raise HTTPException(404,"Property not owned")
    if not db.get(Account,data.account_id): raise HTTPException(404,"Player not found")
    row=db.scalar(select(PropertyAccess).where(PropertyAccess.property_id==property_id,PropertyAccess.account_id==data.account_id))
    if row: row.access_level=data.access_level
    else: db.add(PropertyAccess(property_id=property_id,account_id=data.account_id,access_level=data.access_level))
    db.commit(); return {"success":True,"account_id":data.account_id,"access_level":data.access_level}
@app.post("/v22/properties/{property_id}/sell")
def v22_sell_property(property_id:int,data:V22TradeIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    prop=db.scalar(select(OwnedProperty).where(OwnedProperty.id==property_id).with_for_update())
    buyer=_v22_profile(db,data.recipient_account_id); seller=_v22_profile(db,account.id)
    if not prop or prop.owner_account_id!=account.id: raise HTTPException(404,"Property not owned")
    if not buyer or data.recipient_account_id==account.id: raise HTTPException(404,"Buyer invalid")
    if data.amount>10000000: raise HTTPException(400,"Sale price exceeds cap")
    _v22_money(db,buyer,"bank",-data.amount,"property_sale",f"property:{property_id}",account.id)
    _v22_money(db,seller,"bank",data.amount,"property_sale",f"property:{property_id}",account.id)
    prop.owner_account_id=data.recipient_account_id; db.commit(); return {"success":True,"property_id":property_id,"new_owner":data.recipient_account_id,"price":data.amount}
@app.get("/v22/businesses/me")
def v22_businesses(account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    rows=db.scalars(select(BusinessOwnership).where(BusinessOwnership.owner_id==account.id)).all()
    return [{"id":b.id,"business_key":b.business_key,"name":b.name,"balance":b.balance,"level":b.level,"employees":db.query(V22BusinessEmployee).filter(V22BusinessEmployee.business_id==b.id,V22BusinessEmployee.active==True).count(),"stock":[{"item_id":s.item_id,"quantity":s.quantity} for s in db.scalars(select(V22BusinessStock).where(V22BusinessStock.business_id==b.id)).all()]} for b in rows]
@app.post("/v22/businesses/{business_id}/hire")
def v22_hire(business_id:int,data:V22HireIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    b=db.get(BusinessOwnership,business_id)
    if not b or b.owner_id!=account.id: raise HTTPException(404,"Business not managed")
    if data.account_id==account.id or not db.get(Account,data.account_id): raise HTTPException(400,"Invalid employee")
    row=db.scalar(select(V22BusinessEmployee).where(V22BusinessEmployee.business_id==business_id,V22BusinessEmployee.account_id==data.account_id))
    if row: row.salary=data.salary; row.role=data.role; row.active=True
    else: db.add(V22BusinessEmployee(business_id=business_id,account_id=data.account_id,salary=data.salary,role=data.role))
    db.commit(); return {"success":True,"employee_id":data.account_id,"salary":data.salary}
@app.post("/v22/businesses/{business_id}/payroll")
def v22_payroll(business_id:int,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    b=db.scalar(select(BusinessOwnership).where(BusinessOwnership.id==business_id).with_for_update())
    if not b or b.owner_id!=account.id: raise HTTPException(404,"Business not managed")
    day=datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if db.scalar(select(V22PayrollLog).where(V22PayrollLog.business_id==business_id,V22PayrollLog.day_key==day)): raise HTTPException(409,"Payroll already issued for this UTC day")
    staff=db.scalars(select(V22BusinessEmployee).where(V22BusinessEmployee.business_id==business_id,V22BusinessEmployee.active==True).with_for_update()).all()
    total=sum(e.salary for e in staff)
    if total<=0 or b.balance<total: raise HTTPException(400,"Insufficient business balance")
    b.balance-=total
    for e in staff:
        p=_v22_profile(db,e.account_id); _v22_money(db,p,"bank",e.salary,"business_payroll",f"business:{business_id}",account.id)
    db.add(V22EconomyAudit(reference="V22-BPAY-"+uuid.uuid4().hex,account_id=account.id,actor_account_id=account.id,currency="USD",pocket="business",delta=-total,before_balance=b.balance+total,after_balance=b.balance,kind="business_payroll",memo=f"business:{business_id}"))
    db.add(V22PayrollLog(business_id=business_id,day_key=day,amount=total))
    db.commit(); return {"success":True,"paid":total,"employees":len(staff),"business_balance":b.balance,"day":day}
@app.post("/v22/businesses/{business_id}/stock")
def v22_stock(business_id:int,data:V22StockIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    b=db.get(BusinessOwnership,business_id)
    if not b or b.owner_id!=account.id: raise HTTPException(404,"Business not managed")
    row=db.scalar(select(V22BusinessStock).where(V22BusinessStock.business_id==business_id,V22BusinessStock.item_id==data.item_id))
    if not row: row=V22BusinessStock(business_id=business_id,item_id=data.item_id,quantity=0); db.add(row)
    row.quantity=min(100000,row.quantity+data.quantity); db.commit(); return {"success":True,"item_id":data.item_id,"quantity":row.quantity}
@app.post("/v22/invoices")
def v22_create_invoice(data:V22InvoiceIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    if data.payer_id==account.id or not db.get(Account,data.payer_id): raise HTTPException(400,"Invalid payer")
    row=V22Invoice(issuer_id=account.id,payer_id=data.payer_id,amount=data.amount,memo=data.memo.strip(),due_at=int(time.time())+7*86400)
    db.add(row); db.commit(); db.refresh(row); return {"invoice_id":row.id,"status":row.status,"due_at":row.due_at}
@app.get("/v22/invoices")
def v22_invoices(account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    rows=db.scalars(select(V22Invoice).where(or_(V22Invoice.issuer_id==account.id,V22Invoice.payer_id==account.id)).order_by(V22Invoice.id.desc()).limit(100)).all()
    return [{"id":r.id,"issuer_id":r.issuer_id,"payer_id":r.payer_id,"amount":r.amount,"memo":r.memo,"status":r.status,"due_at":r.due_at} for r in rows]
@app.post("/v22/invoices/{invoice_id}/pay")
def v22_pay_invoice(invoice_id:int,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    row=db.scalar(select(V22Invoice).where(V22Invoice.id==invoice_id).with_for_update())
    if not row or row.payer_id!=account.id: raise HTTPException(404,"Invoice not found")
    if row.status!="open": raise HTTPException(409,"Invoice already paid or closed")
    payer=_v22_profile(db,account.id); issuer=_v22_profile(db,row.issuer_id)
    tax=(row.amount*5)//100
    _v22_money(db,payer,"bank",-row.amount,"invoice_payment",f"invoice:{row.id}",account.id)
    _v22_money(db,issuer,"bank",row.amount-tax,"invoice_income",f"invoice:{row.id}",account.id)
    # Tax is sunk into a system account entry; it cannot be claimed by a player.
    db.add(V22EconomyAudit(reference="V22-TAX-"+uuid.uuid4().hex,account_id=account.id,actor_account_id=account.id,currency="USD",pocket="treasury",delta=tax,before_balance=0,after_balance=tax,kind="tax",memo=f"invoice:{row.id}"))
    row.status="paid"; db.commit(); return {"success":True,"paid":row.amount,"tax":tax,"credited":row.amount-tax}
@app.get("/v22/economy/taxes")
def v22_tax_summary(account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    rows=db.scalars(select(V22EconomyAudit).where(V22EconomyAudit.account_id==account.id,V22EconomyAudit.kind=="tax").order_by(V22EconomyAudit.id.desc()).limit(100)).all()
    return {"paid_total":sum(r.delta for r in rows),"records":len(rows),"rate":0.05}

Base.metadata.create_all(engine)

# V22 civic ownership extensions (created alongside the initial V22 models).
class V22PropertyDoor(Base):
    __tablename__="v22_property_doors"
    id: Mapped[int]=mapped_column(Integer,primary_key=True)
    property_id: Mapped[int]=mapped_column(ForeignKey("owned_properties.id"),index=True)
    door_key: Mapped[str]=mapped_column(String(48))
    locked: Mapped[bool]=mapped_column(default=True)
    __table_args__=(UniqueConstraint("property_id","door_key",name="uq_v22_property_door"),)
class V22FoundBusinessIn(BaseModel):
    business_key:str=Field(min_length=3,max_length=48,pattern="^[a-z0-9_]+$")
    name:str=Field(min_length=3,max_length=100)
class V22DoorIn(BaseModel):
    door_key:str=Field(min_length=2,max_length=48)
    locked:bool
class V22AcceptRentIn(BaseModel): pass

@app.post("/v22/businesses/found")
def v22_found_business(data:V22FoundBusinessIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    if db.scalar(select(BusinessOwnership).where(BusinessOwnership.business_key==data.business_key)): raise HTTPException(409,"Business name is already registered")
    p=_v22_profile(db,account.id)
    if p.bank<10000: raise HTTPException(400,"Founding capital requires 10000 bank credits")
    _v22_money(db,p,"bank",-10000,"business_foundation",data.business_key,account.id)
    b=BusinessOwnership(owner_id=account.id,business_key=data.business_key,name=data.name.strip(),balance=0,level=1)
    db.add(b); db.flush()
    db.add(V22EconomyAudit(reference="V22-BFOUND-"+uuid.uuid4().hex,account_id=account.id,actor_account_id=account.id,currency="USD",pocket="business",delta=0,before_balance=0,after_balance=0,kind="business_foundation",memo=f"business:{b.id}"))
    db.commit(); db.refresh(b); return {"success":True,"business_id":b.id,"business_key":b.business_key,"startup_fee":10000,"balance":b.balance}
@app.post("/v22/properties/{property_id}/rent/{rental_id}/accept")
def v22_accept_rent(property_id:int,rental_id:int,data:V22AcceptRentIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    rent=db.scalar(select(V22Rental).where(V22Rental.id==rental_id,V22Rental.property_id==property_id).with_for_update())
    if not rent or rent.tenant_id!=account.id: raise HTTPException(404,"Rental offer not found")
    if rent.status!="pending": raise HTTPException(409,"Rental offer is not pending")
    tenant=_v22_profile(db,account.id); landlord=_v22_profile(db,rent.landlord_id)
    _v22_money(db,tenant,"bank",-rent.weekly_rent,"rent_payment",f"rental:{rent.id}",account.id)
    _v22_money(db,landlord,"bank",rent.weekly_rent,"rent_income",f"rental:{rent.id}",account.id)
    rent.status="active"; rent.expires_at=int(time.time())+7*86400
    access=db.scalar(select(PropertyAccess).where(PropertyAccess.property_id==property_id,PropertyAccess.account_id==account.id))
    if access: access.access_level="resident"
    else: db.add(PropertyAccess(property_id=property_id,account_id=account.id,access_level="resident"))
    db.commit(); return {"success":True,"rental_id":rent.id,"paid":rent.weekly_rent,"expires_at":rent.expires_at}
@app.post("/v22/properties/{property_id}/doors")
def v22_set_door(property_id:int,data:V22DoorIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    prop=db.get(OwnedProperty,property_id)
    if not prop or prop.owner_account_id!=account.id: raise HTTPException(404,"Property not owned")
    door=db.scalar(select(V22PropertyDoor).where(V22PropertyDoor.property_id==property_id,V22PropertyDoor.door_key==data.door_key))
    if not door: door=V22PropertyDoor(property_id=property_id,door_key=data.door_key,locked=data.locked); db.add(door)
    else: door.locked=data.locked
    db.commit(); return {"success":True,"door_key":door.door_key,"locked":door.locked}
@app.get("/v22/properties/{property_id}/doors")
def v22_list_doors(property_id:int,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    prop=db.get(OwnedProperty,property_id)
    permitted=prop and (prop.owner_account_id==account.id or db.scalar(select(PropertyAccess).where(PropertyAccess.property_id==property_id,PropertyAccess.account_id==account.id)))
    if not permitted: raise HTTPException(403,"Property access denied")
    rows=db.scalars(select(V22PropertyDoor).where(V22PropertyDoor.property_id==property_id)).all()
    return [{"door_key":r.door_key,"locked":r.locked} for r in rows]
# Re-run create_all after V22 classes declared; create_all is additive and preserves V21 tables/data.
Base.metadata.create_all(engine)
@app.post("/v22/businesses/{business_id}/deposit")
def v22_business_deposit(business_id:int,data:V22Input,amount:int=Query(gt=0,le=50000),account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    b=db.scalar(select(BusinessOwnership).where(BusinessOwnership.id==business_id).with_for_update())
    p=_v22_profile(db,account.id)
    if not b or b.owner_id!=account.id: raise HTTPException(404,"Business not managed")
    ref="V22-BDEP-"+data.idempotency_key
    if db.scalar(select(V22EconomyAudit).where(V22EconomyAudit.reference==ref)): return {"success":True,"duplicate":True,"business_balance":b.balance}
    _v22_money(db,p,"bank",-amount,"business_deposit",f"business:{business_id}",account.id)
    before=b.balance; b.balance+=amount
    db.add(V22EconomyAudit(reference=ref,account_id=account.id,actor_account_id=account.id,currency="USD",pocket="business",delta=amount,before_balance=before,after_balance=b.balance,kind="business_deposit",memo=f"business:{business_id}"))
    db.commit(); return {"success":True,"deposited":amount,"business_balance":b.balance}
class V22CommercialSite(Base):
    __tablename__="v22_commercial_sites"
    id: Mapped[int]=mapped_column(Integer,primary_key=True)
    site_key: Mapped[str]=mapped_column(String(48),unique=True,index=True)
    owner_id: Mapped[int]=mapped_column(ForeignKey("accounts.id"),index=True)
    property_id: Mapped[int]=mapped_column(ForeignKey("owned_properties.id"),unique=True)
    purchase_price: Mapped[int]=mapped_column(Integer)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
class V22CommercialBuyIn(V22Input): site_key:str=Field(pattern="^(market_stall|workshop_lot|office_suite)$")
COMMERCIAL_SITES={"market_stall":("كشك السوق المركزي",80000),"workshop_lot":("قطعة ورشة تجارية",180000),"office_suite":("مكتب خدمات مدني",320000)}
@app.get("/v22/properties/commercial/catalog")
def v22_commercial_catalog(db:Session=Depends(db_dep)):
    owned={r.site_key for r in db.scalars(select(V22CommercialSite)).all()}
    return [{"site_key":k,"name":v[0],"price":v[1],"available":k not in owned} for k,v in COMMERCIAL_SITES.items()]
@app.post("/v22/properties/commercial/buy")
def v22_commercial_buy(data:V22CommercialBuyIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    if db.scalar(select(V22CommercialSite).where(V22CommercialSite.site_key==data.site_key).with_for_update()): raise HTTPException(409,"Commercial site already owned")
    p=_v22_profile(db,account.id); name,price=COMMERCIAL_SITES[data.site_key]
    _v22_money(db,p,"bank",-price,"commercial_property_purchase",data.site_key,account.id)
    prop=OwnedProperty(owner_account_id=account.id,property_key="commercial_"+data.site_key,display_name=name)
    db.add(prop); db.flush()
    site=V22CommercialSite(site_key=data.site_key,owner_id=account.id,property_id=prop.id,purchase_price=price); db.add(site)
    db.commit(); return {"success":True,"site_key":site.site_key,"property_id":prop.id,"price":price,"bank":p.bank}
Base.metadata.create_all(engine)
class V22PayrollLog(Base):
    __tablename__="v22_payroll_logs"
    id: Mapped[int]=mapped_column(Integer,primary_key=True)
    business_id: Mapped[int]=mapped_column(ForeignKey("business_ownership.id"),index=True)
    day_key: Mapped[str]=mapped_column(String(10))
    amount: Mapped[int]=mapped_column(Integer)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
    __table_args__=(UniqueConstraint("business_id","day_key",name="uq_v22_payroll_daily"),)

Base.metadata.create_all(engine)


# V23 official faction operations are additive and retain all V22 rows.
from . import factions_v23 as _factions_v23
_factions_v23.install(app, globals())
Base.metadata.create_all(engine)

# V24 additive crime, gang, combat and justice systems. Imported after V23 definitions
# so it can reuse the existing authentication, database session and ORM entities.
from app.v24_systems import register_v24
register_v24(app, engine, SessionLocal, Account, Profile, WalletTransaction, CourtCase, EvidenceRecord, current_account, db_dep, admin_account)

# V25 administration, support, permissions and immutable action audit.
from app.v25_admin import register_v25
register_v25(app, engine, SessionLocal, Account, Profile, Punishment, PlayerState, OwnedVehicle, OwnedProperty, FactionMembership, FactionApplication, AuctionListing, current_account, db_dep, live_world)
from app.v26_world import register_v26
register_v26(app, engine, SessionLocal, Account, Profile, PlayerItem, FactionMembership, current_account, db_dep, live_world)
from app.factions_v27 import register_v27
register_v27(app, engine, Account, current_account, db_dep, globals())


# V28.4: server-authoritative emergency dispatch workflow and medical field-care records.
class RpEmergencyIncident(Base):
    __tablename__ = "rp_emergency_incidents"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    caller_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    service: Mapped[str] = mapped_column(String(16), index=True)
    category: Mapped[str] = mapped_column(String(24))
    description: Mapped[str] = mapped_column(String(500))
    x: Mapped[float] = mapped_column(Float, default=0.0)
    y: Mapped[float] = mapped_column(Float, default=0.0)
    z: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(16), default="open", index=True)
    assigned_to: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    created_at: Mapped[int] = mapped_column(Integer, default=0)
    accepted_at: Mapped[int] = mapped_column(Integer, default=0)
    resolved_at: Mapped[int] = mapped_column(Integer, default=0)
    outcome: Mapped[str] = mapped_column(String(300), default="")

class RpEmergencyEvent(Base):
    __tablename__ = "rp_emergency_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    incident_id: Mapped[int] = mapped_column(ForeignKey("rp_emergency_incidents.id"), index=True)
    actor_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    event: Mapped[str] = mapped_column(String(24))
    details: Mapped[str] = mapped_column(String(300), default="")
    created_at: Mapped[int] = mapped_column(Integer, default=0)

class RpMedicalCareLog(Base):
    __tablename__ = "rp_medical_care_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    incident_id: Mapped[int] = mapped_column(ForeignKey("rp_emergency_incidents.id"), index=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    medic_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    treatment: Mapped[str] = mapped_column(String(24))
    health_before: Mapped[int] = mapped_column(Integer)
    health_after: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[int] = mapped_column(Integer, default=0)

class RpMedicalSupplyIssue(Base):
    __tablename__ = "rp_medical_supply_issues"
    __table_args__ = (UniqueConstraint("account_id", "issue_day", name="uq_ems_medical_supply_daily"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    issue_day: Mapped[str] = mapped_column(String(10), index=True)
    item_id: Mapped[str] = mapped_column(String(40), default="medical_kit")
    created_at: Mapped[int] = mapped_column(Integer, default=0)

Base.metadata.create_all(engine)

# Additive migration for existing SQLite development databases. PostgreSQL
# deployments use schema_postgresql.sql; both paths preserve existing records.
with engine.begin() as _migration_conn:
    for _column, _definition in [("assignment", "VARCHAR(64) DEFAULT 'general'"), ("mission_profile", "VARCHAR(64) DEFAULT 'standard'")]:
        try:
            _migration_conn.execute(text(f"ALTER TABLE faction_member_units ADD COLUMN {_column} {_definition}"))
        except Exception:
            pass

class RpEmergencyCreateIn(BaseModel):
    service: str = Field(pattern="^(police|ems|mechanic|security)$")
    category: str = Field(default="assistance", pattern="^(assistance|medical|traffic|crime|fire|vehicle|security|other)$")
    description: str = Field(min_length=5, max_length=500)

class RpEmergencyStatusIn(BaseModel):
    status: str = Field(pattern="^(enroute|on_scene|transporting|resolved|cancelled)$")
    outcome: str = Field(default="", max_length=300)

class RpMedicalCareIn(BaseModel):
    treatment: str = Field(pattern="^(first_aid|stabilize|revive|medical_kit)$")

_RP_EMERGENCY_FACTIONS = {
    "police": ("police", 2),
    "ems": ("ems", 1),
    "mechanic": ("mechanic", 1),
    "security": ("republican_guard", 2),
}

def _rp_emergency_responder(account: Account, db: Session, service: str) -> FactionMembership:
    expected, min_rank = _RP_EMERGENCY_FACTIONS[service]
    member = db.get(FactionMembership, account.id)
    if not member or member.faction_id != expected or member.rank < min_rank or not member.on_duty:
        raise HTTPException(403, "Responder must be an eligible on-duty member of this service")
    return member

def _rp_player_position(db: Session, account_id: int) -> tuple[float, float, float]:
    state = db.get(PlayerState, account_id)
    if state:
        return (float(state.x), float(state.y), float(state.z))
    profile = db.scalar(select(Profile).where(Profile.account_id == account_id))
    if profile:
        return (float(profile.last_x), float(profile.last_y), float(profile.last_z))
    raise HTTPException(409, "Player location is not available yet")

def _rp_incident_payload(row: RpEmergencyIncident) -> dict:
    return {
        "id": row.id, "caller_id": row.caller_id, "service": row.service,
        "category": row.category, "description": row.description,
        "position": {"x": row.x, "y": row.y, "z": row.z},
        "status": row.status, "assigned_to": row.assigned_to,
        "created_at": row.created_at, "outcome": row.outcome,
    }

def _rp_incident_distance(db: Session, incident: RpEmergencyIncident, account_id: int) -> float:
    x, y, z = _rp_player_position(db, account_id)
    return math.sqrt((x - incident.x) ** 2 + (y - incident.y) ** 2 + (z - incident.z) ** 2)

@app.post("/rp/emergency/incidents")
def rp_create_emergency_incident(data: RpEmergencyCreateIn, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    now = int(time.time())
    active = db.scalar(select(RpEmergencyIncident).where(
        RpEmergencyIncident.caller_id == account.id,
        RpEmergencyIncident.status.in_(["open", "accepted", "enroute", "on_scene", "transporting"])
    ).order_by(RpEmergencyIncident.id.desc()))
    if active:
        raise HTTPException(409, f"An active incident already exists: {active.id}")
    recent = db.scalar(select(RpEmergencyIncident).where(
        RpEmergencyIncident.caller_id == account.id,
        RpEmergencyIncident.created_at > now - 15
    ).order_by(RpEmergencyIncident.id.desc()))
    if recent:
        raise HTTPException(429, "Please wait before creating another emergency call")
    x, y, z = _rp_player_position(db, account.id)
    row = RpEmergencyIncident(
        caller_id=account.id, service=data.service, category=data.category,
        description=data.description.strip(), x=x, y=y, z=z, status="open", created_at=now
    )
    db.add(row)
    db.flush()
    db.add(RpEmergencyEvent(incident_id=row.id, actor_id=account.id, event="created", details=data.description.strip()[:300], created_at=now))
    db.commit()
    db.refresh(row)
    return {"success": True, "incident": _rp_incident_payload(row)}

@app.get("/rp/emergency/incidents")
def rp_list_emergency_incidents(service: str, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    if service not in _RP_EMERGENCY_FACTIONS:
        raise HTTPException(400, "Unsupported emergency service")
    _rp_emergency_responder(account, db, service)
    rows = db.scalars(select(RpEmergencyIncident).where(
        RpEmergencyIncident.service == service,
        RpEmergencyIncident.status.in_(["open", "accepted", "enroute", "on_scene", "transporting"])
    ).order_by(RpEmergencyIncident.created_at.asc()).limit(100)).all()
    return {"service": service, "incidents": [_rp_incident_payload(row) for row in rows]}

@app.post("/rp/emergency/incidents/{incident_id}/claim")
def rp_claim_emergency_incident(incident_id: int, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    row = db.get(RpEmergencyIncident, incident_id)
    if not row:
        raise HTTPException(404, "Emergency incident not found")
    _rp_emergency_responder(account, db, row.service)
    now = int(time.time())
    claimed = db.execute(update(RpEmergencyIncident).where(
        RpEmergencyIncident.id == incident_id,
        RpEmergencyIncident.status == "open",
        RpEmergencyIncident.assigned_to.is_(None)
    ).values(assigned_to=account.id, status="accepted", accepted_at=now))
    if claimed.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "Incident is no longer available")
    row = db.get(RpEmergencyIncident, incident_id)
    db.add(RpEmergencyEvent(incident_id=row.id, actor_id=account.id, event="accepted", details="Responder accepted the call", created_at=now))
    db.commit()
    return {"success": True, "incident": _rp_incident_payload(row)}

@app.patch("/rp/emergency/incidents/{incident_id}/status")
def rp_update_emergency_status(incident_id: int, data: RpEmergencyStatusIn, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    row = db.get(RpEmergencyIncident, incident_id)
    if not row:
        raise HTTPException(404, "Emergency incident not found")
    if data.status == "cancelled":
        if row.caller_id != account.id or row.status != "open":
            raise HTTPException(403, "Only the caller can cancel an unassigned open incident")
    else:
        _rp_emergency_responder(account, db, row.service)
        if row.assigned_to != account.id:
            raise HTTPException(403, "Only the assigned responder can update this incident")
        allowed = {"accepted": "enroute", "enroute": "on_scene", "on_scene": "transporting", "transporting": "resolved"}
        if allowed.get(row.status) != data.status:
            raise HTTPException(409, "Invalid incident status transition")
        if data.status == "on_scene":
            if _rp_incident_distance(db, row, account.id) > 35.0:
                raise HTTPException(409, "Responder must be at the incident location")
        elif data.status == "transporting":
            if row.status != "on_scene" or _rp_incident_distance(db, row, account.id) > 45.0:
                raise HTTPException(409, "Responder must be at the incident before transport")
        elif data.status == "resolved":
            if row.service == "ems":
                x, y, z = _rp_player_position(db, account.id)
                hospital_distance = math.sqrt((x - 14.0) ** 2 + y ** 2 + (z + 14.0) ** 2)
                # Hospital interior is isolated below the city at y=-150.
                inside_hospital_interior = abs(x) <= 18.0 and -160.0 <= y <= -140.0 and -15.0 <= z <= 15.0
                if row.status != "transporting" or (hospital_distance > 30.0 and not inside_hospital_interior):
                    raise HTTPException(409, "EMS responder must complete patient handoff at the hospital")
            elif _rp_incident_distance(db, row, account.id) > 45.0:
                raise HTTPException(409, "Responder must be at the incident location")
    now = int(time.time())
    row.status = data.status
    if data.status == "resolved":
        row.resolved_at = now
        row.outcome = data.outcome.strip() or "Service completed"
    elif data.outcome.strip():
        row.outcome = data.outcome.strip()
    db.add(RpEmergencyEvent(incident_id=row.id, actor_id=account.id, event=data.status, details=data.outcome.strip()[:300], created_at=now))
    db.commit()
    return {"success": True, "incident": _rp_incident_payload(row)}

@app.post("/medical/supplies/issue")
def issue_ems_medical_supply(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    member = db.get(FactionMembership, account.id)
    if not member or member.faction_id != "ems" or member.rank < 1 or not member.on_duty:
        raise HTTPException(403, "Medical supplies require an on-duty EMS member")
    today = datetime.now(timezone.utc).date().isoformat()
    previous = db.scalar(select(RpMedicalSupplyIssue).where(
        RpMedicalSupplyIssue.account_id == account.id,
        RpMedicalSupplyIssue.issue_day == today
    ).with_for_update())
    if previous:
        raise HTTPException(409, "Daily medical supply allowance already issued")
    item = db.scalar(select(PlayerItem).where(
        PlayerItem.account_id == account.id,
        PlayerItem.item_id == "medical_kit"
    ).with_for_update())
    if item is None:
        item = PlayerItem(account_id=account.id, item_id="medical_kit", quantity=0)
        db.add(item)
    item.quantity += 1
    db.add(RpMedicalSupplyIssue(account_id=account.id, issue_day=today, item_id="medical_kit", created_at=int(time.time())))
    db.add(FactionActionLog(account_id=account.id, faction_id="ems", action_key="ems.medical_supply_issue", details="medical_kit;daily_allowance=1"))
    try:
        db.commit()
    except IntegrityError:
        # A concurrent request may win the unique daily-allowance constraint.
        # Roll back the item increment too, then return the same clear conflict.
        db.rollback()
        raise HTTPException(409, "Daily medical supply allowance already issued")
    return {"success": True, "item_id": "medical_kit", "quantity": item.quantity, "issue_day": today}


@app.post("/rp/emergency/incidents/{incident_id}/treat")
def rp_treat_emergency_patient(incident_id: int, data: RpMedicalCareIn, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    row = db.get(RpEmergencyIncident, incident_id)
    if not row:
        raise HTTPException(404, "Emergency incident not found")
    if row.service != "ems" or row.status != "on_scene" or row.assigned_to != account.id:
        raise HTTPException(403, "Treatment requires the assigned EMS responder to be on scene")
    member = _rp_emergency_responder(account, db, "ems")
    if data.treatment == "revive" and member.rank < 4:
        raise HTTPException(403, "Advanced resuscitation requires EMS rank 4 or higher")
    if _rp_incident_distance(db, row, account.id) > 20.0:
        raise HTTPException(409, "Medic must be within 20 metres of the patient")
    patient = db.get(MedicalState, row.caller_id)
    if not patient:
        patient = MedicalState(account_id=row.caller_id, health=100, is_down=False)
        db.add(patient)
        db.flush()
    before = int(patient.health)
    previous_treatment = db.scalar(select(RpMedicalCareLog).where(
        RpMedicalCareLog.incident_id == row.id,
        RpMedicalCareLog.patient_id == row.caller_id,
        RpMedicalCareLog.treatment == data.treatment
    ))
    if previous_treatment:
        raise HTTPException(409, "This treatment has already been recorded for this incident")
    if data.treatment == "medical_kit":
        if member.rank < 2:
            raise HTTPException(403, "Medical kit treatment requires EMS rank 2 or higher")
        item = db.scalar(select(PlayerItem).where(
            PlayerItem.account_id == account.id,
            PlayerItem.item_id == "medical_kit"
        ).with_for_update())
        if not item or item.quantity <= 0:
            raise HTTPException(409, "An issued medical kit is required")
        if patient.is_down:
            raise HTTPException(409, "Unconscious patient requires stabilization or resuscitation")
        patient.health = min(100, patient.health + 22)
        item.quantity -= 1
        if item.quantity <= 0:
            db.delete(item)
    elif data.treatment == "first_aid":
        if patient.is_down:
            raise HTTPException(409, "Unconscious patient requires stabilization or resuscitation")
        patient.health = min(100, patient.health + 20)
    elif data.treatment == "stabilize":
        if not patient.is_down:
            raise HTTPException(409, "Patient is not unconscious")
        patient.health = max(10, patient.health)
        patient.is_down = True
    elif data.treatment == "revive":
        if not patient.is_down:
            raise HTTPException(409, "Patient is not unconscious")
        patient.health = max(35, patient.health)
        patient.is_down = False
    patient.updated_at = datetime.now(timezone.utc)
    now = int(time.time())
    db.add(RpMedicalCareLog(
        incident_id=row.id, patient_id=row.caller_id, medic_id=account.id,
        treatment=data.treatment, health_before=before, health_after=int(patient.health), created_at=now
    ))
    db.add(RpEmergencyEvent(incident_id=row.id, actor_id=account.id, event="medical_treatment", details=data.treatment, created_at=now))
    db.commit()
    return {"success": True, "patient_id": row.caller_id, "treatment": data.treatment, "health_before": before, "health_after": patient.health, "is_down": patient.is_down}

@app.get("/rp/emergency/incidents/{incident_id}/history")
def rp_emergency_history(incident_id: int, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    row = db.get(RpEmergencyIncident, incident_id)
    if not row:
        raise HTTPException(404, "Emergency incident not found")
    if account.id not in (row.caller_id, row.assigned_to) and account.role not in ("owner", "administrator", "senior_admin"):
        raise HTTPException(403, "Incident history is private")
    events = db.scalars(select(RpEmergencyEvent).where(RpEmergencyEvent.incident_id == incident_id).order_by(RpEmergencyEvent.id.asc())).all()
    care = db.scalars(select(RpMedicalCareLog).where(RpMedicalCareLog.incident_id == incident_id).order_by(RpMedicalCareLog.id.asc())).all()
    return {
        "incident": _rp_incident_payload(row),
        "events": [{"event": e.event, "details": e.details, "actor_id": e.actor_id, "created_at": e.created_at} for e in events],
        "medical_care": [{"treatment": c.treatment, "patient_id": c.patient_id, "medic_id": c.medic_id, "health_before": c.health_before, "health_after": c.health_after, "created_at": c.created_at} for c in care],
    }

# V28.5 additive civic identity, driver licensing, vehicle registration and police road checks.
from app.v28_civic import register_v28
register_v28(app, engine, current_account, db_dep, Profile, WalletTransaction, FactionMembership, OwnedVehicle)

# V39: playable mechanic workshop and taxi dispatch, billing and trip records.
from app.v39_services import register_v39
register_v39(app, engine, current_account, db_dep, Profile, WalletTransaction, FactionMembership, OwnedVehicle)

# V40: one authoritative command/uniform contract for the four main factions.
from app.faction_command_v40 import register_v40
register_v40(app, {"Base": Base, "engine": engine, "FactionMembership": FactionMembership,
                   "FactionMemberUnit": FactionMemberUnit, "CharacterAppearance": CharacterAppearance,
                   "FactionActionLog": FactionActionLog, "FactionLeave": FactionLeave,
                   "V23FactionRecord": V23FactionRecord, "V23_FACTIONS": V23_FACTIONS,
                   "FACTION_FLEET": FACTION_FLEET, "current_account": current_account,
                   "db_dep": db_dep, "official_uniform_payload": official_uniform_payload})


# V41: server-scoped faction roster and rank progression read API.
from app.faction_progression_v41 import register_v41
register_v41(app, {"Account": Account, "Profile": Profile, "FactionMembership": FactionMembership,
                    "current_account": current_account, "db_dep": db_dep, "live_world": live_world,
                    "engine": engine})
from app.faction_command_v42 import register_v42
register_v42(app, {"Account": Account, "Profile": Profile, "FactionMembership": FactionMembership,
                   "FactionMemberUnit": FactionMemberUnit, "FactionActionLog": FactionActionLog,
                   "current_account": current_account, "db_dep": db_dep, "engine": engine})


# V50: city challenge registration and server-side run lifecycle.
# These modules were present and covered by backend tests but were not wired into the FastAPI app.
from app.v50_challenge_league import register_v50
register_v50(app, engine, SessionLocal, current_account, admin_account)

from app.v50_challenge_runs import register_v50_runs
register_v50_runs(app, engine, SessionLocal, current_account, Profile, live_world, _v22_money)


# V53: player-owned businesses, employee invitations and business payroll.
from app.v53_player_businesses import register_v53_businesses
register_v53_businesses(app, Base, engine, current_account, db_dep, Profile, Account, WalletTransaction)


# V52: authoritative weekly street-racing API and Gold prize ledger.
from app.v52_racing import register_v52
register_v52(app, {"Base": Base, "engine": engine, "Account": Account, "Profile": Profile,
                   "WalletTransaction": WalletTransaction, "OwnedVehicle": OwnedVehicle,
                   "PlayerState": PlayerState, "current_account": current_account,
                   "admin_account": admin_account, "db_dep": db_dep})


# V64 persistent progression: created after all legacy models are registered.
from app.v64_progression import register_v64
_v64_progression = register_v64(app, {
    "Base": Base, "engine": engine, "Account": Account, "Profile": Profile,
    "WalletTransaction": WalletTransaction, "current_account": current_account,
    "db_dep": db_dep,
})

# V65: server-authoritative four-faction recruitment, voice interview permissions and rank-one onboarding.
from app.faction_recruitment_v65 import register_v65
register_v65(app, {
    "Base": Base, "engine": engine, "Account": Account, "Profile": Profile,
    "FactionMembership": FactionMembership, "GuardPermanentExclusion": GuardPermanentExclusion,
    "CharacterAppearance": CharacterAppearance, "current_account": current_account,
    "db_dep": db_dep, "live_world": live_world,
    "livekit_access_token": livekit_access_token,
    "configured_livekit_public_url": configured_livekit_public_url,
    "official_uniform_payload": official_uniform_payload,
})


# V66: authenticated, non-faction city-wide push-to-talk voice room.
from app.world_voice_v66 import register_v66_voice
register_v66_voice(app, current_account, livekit_access_token, configured_livekit_public_url)

# V67: membership-authorized faction and gang radio channels.
from app.faction_radio_v67 import register_v67_radio
register_v67_radio(app, current_account, db_dep, FactionMembership, livekit_access_token, configured_livekit_public_url)


# V56: fixed weekly Friday 20:00 race schedule (+01:00 game clock).
from app.v56_weekly_race_schedule import register_v56_weekly_race
register_v56_weekly_race(app)

# V57: separate USD/Gold balances and admin-reviewed weekly city sprint prizes.
from app.v57_economy_and_race_prizes import register_v57_economy
register_v57_economy(app, engine, SessionLocal, current_account, admin_account, Profile, WalletTransaction)


# Ported V51/V52 and V54-V57 server-authoritative systems from the legacy foundation PR.
from app.v51_activity_board import register_v51_activity_board
register_v51_activity_board(app, engine, current_account)

from app.v52_daily_missions import register_v52_daily_missions
register_v52_daily_missions(app, Base, engine, current_account, db_dep, Profile, WalletTransaction, JobRun)

from app.v54_service_contracts import register_v54_contracts
register_v54_contracts(app, Base, engine, current_account, db_dep, Profile, Account, WalletTransaction)

from app.v55_gang_mentorship import register_v55_mentorship
register_v55_mentorship(app, Base, engine, current_account, db_dep, Profile, WalletTransaction, JobRun, JOB_CATALOG_V22)

from app.v56_faction_professions import register_v56
register_v56(app, Base, engine, current_account, db_dep, FactionMembership, FactionMemberUnit, FactionActionLog)

from app.v57_faction_fleet import register_v57_fleet
register_v57_fleet(app, Base, engine, current_account, db_dep, FactionMembership, FactionVehicleLease, FactionActionLog)
(data: RestraintIn, actor: Account = Depends(current_account), db: Session = Depends(db_dep)):
    member = _require_law_enforcement(actor, db)
    target, profile = _target_profile(db, data.target_account_id)
    if target.id == actor.id:
        raise HTTPException(400, "You cannot restrain yourself")
    if profile.jail_until > int(time.time()):
        raise HTTPException(409, "Target is already in custody")
    active = db.scalar(select(Punishment).where(Punishment.target_account_id == target.id, Punishment.action == "cuff", Punishment.active == True, Punishment.expires_at > int(time.time())).order_by(Punishment.id.desc()).limit(1))
    if data.action == "cuff":
        if active:
            raise HTTPException(409, "Target is already handcuffed")
        row = Punishment(target_account_id=target.id, actor_account_id=actor.id, action="cuff", reason=f"{member.faction_id}: {data.reason}", expires_at=int(time.time()) + 1800, active=True)
        db.add(row)
    else:
        if not active:
            raise HTTPException(409, "Target is not handcuffed")
        active.active = False
        active.reason = active.reason[:220] + " | released: " + data.reason
    db.add(FactionActionLog(account_id=actor.id, faction_id=member.faction_id, action_key="custody." + data.action, target_account_id=target.id, details=data.reason))
    db.commit()
    await live_world.notify_account(target.id, {"type":"restraint_update","restrained":data.action == "cuff","actor_id":actor.id})
    return {"success":True,"target_account_id":target.id,"restrained":data.action == "cuff"}

@app.get("/police/wanted")
def police_wanted_list(actor: Account = Depends(current_account), db: Session = Depends(db_dep), limit: int = 100):
    _require_law_enforcement(actor, db)
    rows = db.scalars(select(Profile).where(Profile.wanted > 0).order_by(Profile.wanted.desc(), Profile.account_id.asc()).limit(max(1,min(limit,200)))).all()
    return [{"account_id":p.account_id,"display_name":p.display_name,"wanted_level":p.wanted,"faction":p.faction,"jail_until":p.jail_until} for p in rows]

@app.post("/police/wanted")
def police_update_wanted(data: WantedUpdateIn, actor: Account = Depends(current_account), db: Session = Depends(db_dep)):
    # Wanted-list authority is intentionally checked independently from custody
    # actions: the Guard may issue ordinary civilian wanted levels, while its
    # custody capability remains governed by the stricter detention policy.
    member = db.get(FactionMembership, actor.id)
    if not member or not member.on_duty:
        raise HTTPException(403, "Active on-duty law-enforcement membership required")
    actor_faction = str(member.faction_id or "").strip().lower()
    try:
        actor_rank = int(member.rank or 0)
    except (TypeError, ValueError):
        actor_rank = 0
    wanted_rank = {"police": 3, "republican_guard": 5}.get(actor_faction)
    if wanted_rank is None or actor_rank < wanted_rank:
        raise HTTPException(403, "Your faction rank does not grant wanted-list authority")
    target, profile = _target_profile(db, data.target_account_id)
    if target.id == actor.id:
        raise HTTPException(400, "You cannot issue a wanted status to yourself")
    actor_faction = str(member.faction_id or "").strip().lower()
    if actor_faction == "republican_guard":
        target_membership = db.get(FactionMembership, target.id)
        target_faction = str(
            target_membership.faction_id if target_membership else profile.faction
        ).strip().lower()
        # Membership is authoritative: even if the legacy Profile.faction is
        # stale ("Civilian"), an active member of any non-civilian faction is
        # protected from ordinary Guard wanted levels.
        target_is_faction_personnel = (
            target_faction in GUARD_PROTECTED_FACTIONS
            or (target_membership is not None and target_faction not in {"", "civilian", "none"})
        )
        if data.level > 0 and target_is_faction_personnel and data.level < GUARD_SERIOUS_WANTED_LEVEL:
            raise HTTPException(403, "Guard jurisdiction requires a serious offense for faction personnel")
    elif actor_faction != "police":
        raise HTTPException(403, "Police wanted-list authority required")
    previous_wanted = int(profile.wanted)
    profile.wanted = data.level
    if data.level > previous_wanted:
        _v64_progression["record_offence"](
            db, target.id, actor.id, "wanted_status", data.reason,
            max(1, min(5, data.level - previous_wanted)),
        )
    db.add(FactionActionLog(account_id=actor.id, faction_id=member.faction_id, action_key="wanted.update", target_account_id=target.id, details=f"level={data.level}; {data.reason}"))
    db.commit()
    return {"success":True,"target_account_id":target.id,"wanted_level":profile.wanted}

@app.post("/police/custody")
async def police_custody(data: CustodyIn, actor: Account = Depends(current_account), db: Session = Depends(serialized_write_db_dep)):
    member = _require_law_enforcement(actor, db)
    target, profile = _target_profile(db, data.target_account_id)
    now = int(time.time())
    if target.id == actor.id:
        raise HTTPException(400, "You cannot arrest yourself")
    cuff = db.scalar(select(Punishment).where(Punishment.target_account_id == target.id, Punishment.action == "cuff", Punishment.active == True, Punishment.expires_at > int(time.time())).order_by(Punishment.id.desc()).limit(1))
    if not cuff:
        raise HTTPException(409, "Target must be handcuffed before custody transfer")
    if profile.jail_until > now:
        raise HTTPException(409, "Target is already in custody")
    target_membership = db.get(FactionMembership, target.id)
    target_faction = target_membership.faction_id if target_membership else profile.faction.strip().lower()
    if member.faction_id == "police":
        if data.duration_minutes not in {5, 10, 20}:
            raise HTTPException(400, "Police custody duration must be 5, 10 or 20 minutes")
        if data.prison_type != "civilian":
            raise HTTPException(403, "Police custody is limited to the city detention facility")
        if target_faction in GUARD_PROTECTED_FACTIONS and profile.wanted < 1:
            raise HTTPException(403, "Faction personnel require a recorded wanted status")
        facility = "police_civilian"
        capacity = POLICE_JAIL_CAPACITY
    else:
        if target_faction in GUARD_PROTECTED_FACTIONS:
            if data.prison_type != "government":
                raise HTTPException(403, "Faction personnel must be transferred to the government prison")
            facility = "guard_government"
            capacity = GUARD_GOVERNMENT_JAIL_CAPACITY
            if profile.wanted < GUARD_SERIOUS_WANTED_LEVEL:
                raise HTTPException(403, "Guard government custody requires a serious recorded offense")
        else:
            if data.prison_type != "civilian":
                raise HTTPException(403, "Civilians must be transferred to the civilian prison")
            facility = "guard_civilian"
            capacity = GUARD_CIVILIAN_JAIL_CAPACITY
            if profile.wanted < GUARD_SERIOUS_WANTED_LEVEL:
                raise HTTPException(403, "Guard civilian custody requires a serious recorded offense")
    count = db.scalar(select(func.count(Punishment.id)).where(
        Punishment.action == "jail",
        Punishment.active == True,
        Punishment.expires_at > now,
        Punishment.reason.like(f"facility={facility};%"),
    )) or 0
    if count >= capacity:
        raise HTTPException(409, "Selected detention facility is at capacity")
    # Republican Guard custody has a strict two-hour minimum sentence.
    # Ordinary police custody keeps its own configured duration.
    if member.faction_id == "republican_guard" and data.duration_minutes < 120:
        raise HTTPException(400, "Republican Guard minimum custody is 120 minutes")
    seconds = data.duration_minutes * 60
    profile.jail_until = now + seconds
    profile.wanted = 0
    cuff.active = False
    custody = Punishment(target_account_id=target.id, actor_account_id=actor.id, action="jail", reason=f"facility={facility}; {data.reason}", expires_at=profile.jail_until, active=True)
    db.add(custody)
    db.flush()
    guard_event = None
    if member.faction_id == "republican_guard":
        guard_event = _guard_record_discipline_event(db, target.id, "guard_jail", str(custody.id), actor.id, now)
    db.add(FactionActionLog(account_id=actor.id, faction_id=member.faction_id, action_key="custody.jail", target_account_id=target.id, details=f"{facility};duration={seconds};{data.reason}"))
    cell = GUARD_CIVILIAN_CUSTODY_POSITION if facility == "guard_civilian" else GUARD_GOVERNMENT_CUSTODY_POSITION if facility == "guard_government" else POLICE_CUSTODY_POSITION
    profile.last_x, profile.last_y, profile.last_z = cell["x"], cell["y"], cell["z"]
    state = db.get(PlayerState, target.id)
    if state is None:
        db.add(PlayerState(account_id=target.id, x=cell["x"], y=cell["y"], z=cell["z"], heading=cell["heading"]))
    else:
        state.x, state.y, state.z, state.heading = cell["x"], cell["y"], cell["z"], cell["heading"]
    db.commit()
    await live_world.notify_account(target.id, {"type":"admin_teleport","x":cell["x"],"y":cell["y"],"z":cell["z"]})
    if guard_event and guard_event.get("banned"):
        await live_world.notify_account(target.id, {"type":"admin_notice","action":"ban","reason":"تجاوز حد مخالفات/توقيف الحرس الجمهوري","duration_seconds":10 * 3600})
    return {"success":True,"target_account_id":target.id,"facility":facility,"capacity":capacity,"jail_until":profile.jail_until,"position":[cell["x"],cell["y"],cell["z"]],"guard_discipline":guard_event}

@app.get("/police/custody/status")
def custody_status(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
    if not profile:
        raise HTTPException(404, "Profile not found")
    now = int(time.time())
    row = db.scalar(select(Punishment).where(Punishment.target_account_id == account.id, Punishment.action == "jail", Punishment.active == True).order_by(Punishment.id.desc()).limit(1))
    if profile.jail_until <= now:
        if row:
            row.active = False
        profile.jail_until = 0
        db.commit()
        return {"in_custody":False,"remaining_seconds":0}
    facility = "unknown"
    if row and row.reason.startswith("facility="):
        facility = row.reason.split(";",1)[0].split("=",1)[1]
    return {"in_custody":True,"facility":facility,"jail_until":profile.jail_until,"remaining_seconds":profile.jail_until-now}


@app.post("/police/fines")
async def issue_traffic_fine(data: FineCreateIn, actor: Account = Depends(current_account), db: Session = Depends(serialized_write_db_dep)):
    member = db.get(FactionMembership, actor.id)
    if member and member.faction_id == "republican_guard":
        if not member.on_duty or "guard.detain" not in faction_capabilities(member):
            raise HTTPException(403, "Republican Guard rank 5 and active duty are required to issue a fine")
        fine_reason = "الحرس الجمهوري | " + data.reason.strip()
        action_faction = "republican_guard"
    else:
        require_v23_capability(actor, db, "traffic.issue_fine", "police", allow_admin=True, unit_id="traffic")
        fine_reason = data.reason.strip()
        action_faction = "police"
    target = db.get(Account, data.target_account_id)
    if not target: raise HTTPException(404, "Player not found")
    if target.id == actor.id: raise HTTPException(400, "You cannot fine yourself")
    fine = TrafficFine(account_id=target.id, issued_by=actor.id, reason=fine_reason, amount=data.amount)
    db.add(fine)
    db.flush()
    guard_event = _guard_record_discipline_event(db, target.id, "guard_fine", str(fine.id), actor.id, int(time.time())) if action_faction == "republican_guard" else None
    db.add(FactionActionLog(account_id=actor.id, faction_id=action_faction, action_key="discipline.issue_fine", target_account_id=target.id, details=f"amount={data.amount};reason={data.reason.strip()}"))
    db.commit(); db.refresh(fine)
    if guard_event and guard_event.get("banned"):
        await live_world.notify_account(target.id, {"type":"admin_notice","action":"ban","reason":"تجاوز 5 مخالفات من الحرس الجمهوري خلال يوم واحد","duration_seconds":10 * 3600})
    return {"success": True, "fine_id": fine.id, "amount": fine.amount, "issued_by_faction": action_faction, "guard_discipline": guard_event}

@app.get("/police/fines")
def my_fines(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    rows = db.scalars(select(TrafficFine).where(TrafficFine.account_id == account.id).order_by(TrafficFine.id.desc()).limit(100)).all()
    return [{"id": r.id, "reason": r.reason, "amount": r.amount, "paid": r.paid, "created_at": r.created_at.isoformat()} for r in rows]

@app.post("/police/fines/{fine_id}/pay")
def pay_fine(fine_id: int, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    fine = db.get(TrafficFine, fine_id)
    if not fine or fine.account_id != account.id: raise HTTPException(404, "Fine not found")
    if fine.paid: raise HTTPException(409, "Fine already paid")
    profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
    if not profile or profile.cash < fine.amount: raise HTTPException(400, "Insufficient cash")
    profile.cash -= fine.amount; fine.paid = True
    db.add(WalletTransaction(account_id=account.id, amount=-fine.amount, kind="traffic_fine", reason=fine.reason))
    db.commit()
    return {"success": True, "cash": profile.cash}

@app.post("/admin/vehicles/impound")
def impound_vehicle(data: ImpoundIn, actor: Account = Depends(admin_account), db: Session = Depends(db_dep)):
    vehicle = db.get(OwnedVehicle, data.vehicle_id)
    if not vehicle: raise HTTPException(404, "Vehicle not found")
    existing = db.scalar(select(VehicleImpound).where(VehicleImpound.vehicle_id == vehicle.id, VehicleImpound.released == False))
    if existing: raise HTTPException(409, "Vehicle already impounded")
    vehicle.stored = True; vehicle.locked = True; vehicle.lease_token = None; vehicle.lease_until = 0; vehicle.last_state_at = 0
    row = VehicleImpound(vehicle_id=vehicle.id, owner_account_id=vehicle.owner_account_id, reason=data.reason, fee=data.fee)
    db.add(row); db.add(AdminAudit(actor_account_id=actor.id, target_account_id=vehicle.owner_account_id, action="vehicle_impound", reason=data.reason)); db.commit()
    return {"success": True, "impound_id": row.id, "fee": row.fee}

@app.get("/vehicles/impounded")
def my_impounded_vehicles(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    rows = db.scalars(select(VehicleImpound).where(VehicleImpound.owner_account_id == account.id, VehicleImpound.released == False)).all()
    return [{"id": r.id, "vehicle_id": r.vehicle_id, "reason": r.reason, "fee": r.fee} for r in rows]

@app.post("/vehicles/impounded/{impound_id}/release")
def release_impounded_vehicle(impound_id: int, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    row = db.get(VehicleImpound, impound_id)
    if not row or row.owner_account_id != account.id or row.released: raise HTTPException(404, "Impound record not found")
    profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
    if not profile or profile.cash < row.fee: raise HTTPException(400, "Insufficient cash")
    vehicle = db.get(OwnedVehicle, row.vehicle_id)
    profile.cash -= row.fee; row.released = True
    if vehicle: vehicle.stored = True
    db.add(WalletTransaction(account_id=account.id, amount=-row.fee, kind="impound_release", reason="Vehicle impound release"))
    db.commit()
    return {"success": True, "cash": profile.cash}


# V15: expanded staff player directory and controlled teleport action.
@app.get("/admin/players")
def admin_players(search: str = "", limit: int = 50, actor: Account = Depends(admin_account), db: Session = Depends(db_dep)):
    safe_limit = max(1, min(limit, 100))
    query = select(Account).order_by(Account.id.desc())
    if search.strip():
        term = "%" + search.strip().lower()[:64] + "%"
        query = query.where(or_(Account.email.ilike(term), Account.id.in_(select(Profile.account_id).where(Profile.display_name.ilike(term)))))
    accounts = db.scalars(query.limit(safe_limit)).all()
    result = []
    for item in accounts:
        profile = db.scalar(select(Profile).where(Profile.account_id == item.id))
        result.append({"account_id":item.id,"email":item.email,"role":item.role,
            "display_name":profile.display_name if profile else "",
            "level":profile.level if profile else 0,"faction":profile.faction if profile else "",
            "job":profile.job if profile else "","wanted":profile.wanted if profile else 0,
            "online":live_world.is_online(item.id)})
    return result

@app.get("/admin/players/{target_account_id}")
def admin_player_detail(target_account_id: int, actor: Account = Depends(admin_account), db: Session = Depends(db_dep)):
    target = db.get(Account, target_account_id)
    if not target: raise HTTPException(404, "Player not found")
    profile = db.scalar(select(Profile).where(Profile.account_id == target.id))
    state = db.get(PlayerState, target.id)
    punishments = db.scalars(select(Punishment).where(Punishment.target_account_id == target.id).order_by(Punishment.id.desc()).limit(20)).all()
    return {"account_id":target.id,"email":target.email,"role":target.role,
        "profile":{"display_name":profile.display_name,"level":profile.level,"xp":profile.xp,"cash":profile.cash,"bank":profile.bank,"faction":profile.faction,"job":profile.job,"wanted":profile.wanted,"jail_until":profile.jail_until} if profile else None,
        "online":live_world.is_online(target.id),
        "last_position":{"x":state.x,"y":state.y,"z":state.z,"heading":state.heading} if state else None,
        "recent_punishments":[{"action":p.action,"reason":p.reason,"active":p.active,"expires_at":p.expires_at} for p in punishments]}

@app.post("/admin/players/teleport")
async def admin_teleport(data: AdminTeleportIn, actor: Account = Depends(admin_account), db: Session = Depends(db_dep)):
    target = db.get(Account, data.target_account_id)
    if not target: raise HTTPException(404, "Player not found")
    state = db.get(PlayerState, target.id)
    if state is None:
        state = PlayerState(account_id=target.id,x=data.x,y=data.y,z=data.z)
        db.add(state)
    else:
        state.x,state.y,state.z=data.x,data.y,data.z
    profile = db.scalar(select(Profile).where(Profile.account_id == target.id))
    if profile: profile.last_x,profile.last_y,profile.last_z=data.x,data.y,data.z
    db.add(AdminAudit(actor_account_id=actor.id,target_account_id=target.id,action="teleport",reason="Admin teleport to configured coordinates"))
    db.commit()
    await live_world.notify_account(target.id,{"type":"admin_teleport","x":data.x,"y":data.y,"z":data.z})
    return {"success":True,"target_account_id":target.id,"online":live_world.is_online(target.id),"position":[data.x,data.y,data.z]}

# V15: persistent phone inbox, crafting, achievements and player-to-player market.
PHONE_MESSAGE_COOLDOWN_SECONDS = 3

@app.post("/phone/messages")
def phone_send(data: PhoneMessageIn, account: Account = Depends(current_account), db: Session = Depends(serialized_write_db_dep)):
    body = data.message.strip()
    if not body:
        raise HTTPException(400, "Message cannot be empty")
    recipient = db.scalar(select(Account).where(Account.id == data.recipient_account_id))
    if data.recipient_account_id == account.id or not recipient or recipient.server_id != account.server_id:
        raise HTTPException(404, "Recipient not found")
    sender_profile = db.scalar(select(Profile).where(Profile.account_id == account.id).with_for_update())
    if not sender_profile:
        raise HTTPException(404, "Sender profile not found")
    now = datetime.now(timezone.utc)
    recent = db.scalar(select(PhoneMessage).where(PhoneMessage.sender_id == account.id).order_by(PhoneMessage.id.desc()).limit(1))
    if recent and (now - recent.created_at.replace(tzinfo=timezone.utc)).total_seconds() < PHONE_MESSAGE_COOLDOWN_SECONDS:
        raise HTTPException(429, "Please wait before sending another message")
    row = PhoneMessage(sender_id=account.id, recipient_id=data.recipient_account_id, body=body)
    db.add(row); db.commit(); db.refresh(row)
    return {"success": True, "message_id": row.id, "created_at": row.created_at.isoformat()}

@app.get("/phone/messages")
def phone_inbox(unread_only: bool = False, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    query = select(PhoneMessage).where((PhoneMessage.sender_id == account.id) | (PhoneMessage.recipient_id == account.id))
    if unread_only: query = query.where(PhoneMessage.recipient_id == account.id, PhoneMessage.read_at.is_(None))
    rows = db.scalars(query.order_by(PhoneMessage.id.desc()).limit(100)).all()
    return [{"id":r.id,"sender_id":r.sender_id,"recipient_id":r.recipient_id,"message":r.body,"read":r.read_at is not None,"created_at":r.created_at.isoformat()} for r in reversed(rows)]

@app.post("/phone/messages/{message_id}/read")
def phone_mark_read(message_id: int, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    row = db.get(PhoneMessage, message_id)
    if not row or row.recipient_id != account.id: raise HTTPException(404, "Message not found")
    if row.read_at is None: row.read_at = datetime.now(timezone.utc); db.commit()
    return {"success": True, "read": True}

CRAFT_RECIPES = {
    "basic_medkit": {"requires": {"bandage": 2, "water": 1}, "gives": {"medkit": 1}, "label": "حقيبة إسعاف بسيطة"},
    "repair_kit": {"requires": {"metal_scrap": 3, "toolbox": 1}, "gives": {"repair_kit": 1}, "label": "عدة إصلاح"},
    "sandwich": {"requires": {"bread": 1, "water": 1}, "gives": {"sandwich": 2}, "label": "شطيرتان"},
}

@app.get("/crafting/recipes")
def crafting_recipes(account: Account = Depends(current_account)):
    return [{"recipe_id":k,"name":v["label"],"requires":v["requires"],"gives":v["gives"]} for k,v in CRAFT_RECIPES.items()]

@app.post("/crafting/craft")
def crafting_craft(data: CraftIn, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    recipe = CRAFT_RECIPES.get(data.recipe_id)
    if not recipe: raise HTTPException(404, "Recipe not found")
    rows = {r.item_id:r for r in db.scalars(select(PlayerItem).where(PlayerItem.account_id == account.id)).all()}
    for item_id, needed in recipe["requires"].items():
        if not rows.get(item_id) or rows[item_id].quantity < needed * data.quantity:
            raise HTTPException(400, "Missing crafting materials: " + item_id)
    for item_id, needed in recipe["requires"].items():
        rows[item_id].quantity -= needed * data.quantity
        if rows[item_id].quantity == 0: db.delete(rows[item_id])
    for item_id, amount in recipe["gives"].items():
        output = rows.get(item_id)
        if output: output.quantity += amount * data.quantity
        else: db.add(PlayerItem(account_id=account.id,item_id=item_id,quantity=amount*data.quantity))
    db.commit()
    return {"success":True,"crafted":recipe["gives"],"quantity":data.quantity}

ACHIEVEMENT_CATALOG = {
    "first_job": (250, 50, "أول وظيفة"),
    "social_butterfly": (500, 100, "تكوين صداقات"),
    "first_property": (1500, 250, "أول عقار"),
    "first_vehicle": (1000, 150, "أول مركبة"),
    "law_abiding": (300, 75, "مواطن ملتزم"),
    "veteran_10": (2500, 500, "مخضرم المستوى 10"),
}

@app.get("/progression/achievements")
def progression_achievements(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    unlocked = {r.achievement_key:r for r in db.scalars(select(Achievement).where(Achievement.account_id == account.id)).all()}
    return [{"key":k,"name":v[2],"reward_cash":v[0],"reward_xp":v[1],"unlocked":k in unlocked,"unlocked_at":unlocked[k].unlocked_at.isoformat() if k in unlocked else None} for k,v in ACHIEVEMENT_CATALOG.items()]

@app.post("/progression/achievements/{achievement_key}/claim")
def progression_claim(achievement_key: str, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    reward = ACHIEVEMENT_CATALOG.get(achievement_key)
    if not reward: raise HTTPException(404, "Achievement not found")
    if db.scalar(select(Achievement).where(Achievement.account_id == account.id, Achievement.achievement_key == achievement_key)):
        raise HTTPException(409, "Achievement already claimed")
    profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
    if not profile: raise HTTPException(404, "Profile missing")
    eligible = {
        "first_job": db.scalar(select(JobRun).where(JobRun.account_id == account.id, JobRun.status == "completed")) is not None,
        "social_butterfly": db.scalar(select(Friendship).where(((Friendship.requester_id == account.id) | (Friendship.addressee_id == account.id)), Friendship.status == "accepted")) is not None,
        "first_property": db.scalar(select(OwnedProperty).where(OwnedProperty.owner_account_id == account.id)) is not None,
        "first_vehicle": db.scalar(select(OwnedVehicle).where(OwnedVehicle.owner_account_id == account.id)) is not None,
        "law_abiding": profile.wanted == 0,
        "veteran_10": profile.level >= 10,
    }
    if not eligible[achievement_key]: raise HTTPException(400, "Achievement requirements not met")
    cash, xp, _ = reward
    profile.cash += cash; profile.xp += xp
    while profile.xp >= profile.level * 1000:
        profile.xp -= profile.level * 1000; profile.level += 1
    db.add(Achievement(account_id=account.id,achievement_key=achievement_key,reward_cash=cash,reward_xp=xp))
    db.add(WalletTransaction(account_id=account.id,amount=cash,kind="achievement",reason=achievement_key))
    db.commit()
    return {"success":True,"cash_reward":cash,"xp_reward":xp,"level":profile.level,"xp":profile.xp}

@app.post("/market/trades")
def market_create(data: TradeCreateIn, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    item = db.scalar(select(PlayerItem).where(PlayerItem.account_id == account.id, PlayerItem.item_id == data.item_id))
    if not item or item.quantity < data.quantity: raise HTTPException(400, "Insufficient item quantity")
    item.quantity -= data.quantity
    if item.quantity == 0: db.delete(item)
    listing = TradeListing(seller_id=account.id,item_id=data.item_id,quantity=data.quantity,price=data.price)
    db.add(listing); db.commit(); db.refresh(listing)
    return {"success":True,"listing_id":listing.id,"status":listing.status}

@app.get("/market/trades")
def market_list(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    rows = db.scalars(select(TradeListing).where(TradeListing.status == "active").order_by(TradeListing.id.desc()).limit(100)).all()
    return [{"id":r.id,"seller_id":r.seller_id,"item_id":r.item_id,"quantity":r.quantity,"price":r.price,"created_at":r.created_at.isoformat()} for r in rows]

@app.post("/market/trades/{listing_id}/buy")
def market_buy(listing_id: int, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    listing = db.scalar(select(TradeListing).where(TradeListing.id == listing_id).with_for_update())
    if not listing or listing.status != "active": raise HTTPException(404, "Active listing not found")
    if listing.seller_id == account.id: raise HTTPException(400, "Cannot buy your own listing")
    buyer = db.scalar(select(Profile).where(Profile.account_id == account.id).with_for_update())
    seller = db.scalar(select(Profile).where(Profile.account_id == listing.seller_id).with_for_update())
    if not buyer or not seller or buyer.bank < listing.price: raise HTTPException(400, "Insufficient bank balance")
    buyer.bank -= listing.price; seller.bank += listing.price; listing.status = "sold"; listing.buyer_id = account.id
    item = db.scalar(select(PlayerItem).where(PlayerItem.account_id == account.id, PlayerItem.item_id == listing.item_id))
    if item: item.quantity += listing.quantity
    else: db.add(PlayerItem(account_id=account.id,item_id=listing.item_id,quantity=listing.quantity))
    db.add(WalletTransaction(account_id=account.id,amount=-listing.price,kind="market_purchase",reason=f"listing:{listing.id}"))
    db.add(WalletTransaction(account_id=listing.seller_id,amount=listing.price,kind="market_sale",reason=f"listing:{listing.id}"))
    db.commit()
    return {"success":True,"listing_id":listing.id,"bank_balance":buyer.bank,"item_id":listing.item_id,"quantity":listing.quantity}

@app.post("/market/trades/{listing_id}/cancel")
def market_cancel(listing_id: int, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    listing = db.get(TradeListing, listing_id)
    if not listing or listing.seller_id != account.id or listing.status != "active": raise HTTPException(404, "Active listing not found")
    listing.status = "cancelled"
    item = db.scalar(select(PlayerItem).where(PlayerItem.account_id == account.id, PlayerItem.item_id == listing.item_id))
    if item: item.quantity += listing.quantity
    else: db.add(PlayerItem(account_id=account.id,item_id=listing.item_id,quantity=listing.quantity))
    db.commit()
    return {"success":True,"returned_item":listing.item_id,"quantity":listing.quantity}


# V18: server-side zone policy. Coordinates are read from persisted player states, never from this request.
def _zone_for_position(db: Session, state: Optional[PlayerState]):
    if state is None:
        return None
    zones = db.scalars(select(WorldZone).where(WorldZone.active == True).order_by(WorldZone.radius.asc())).all()
    for zone in zones:
        dx = state.x - zone.center_x
        dy = state.y - zone.center_y
        dz = state.z - zone.center_z
        if dx*dx + dy*dy + dz*dz <= zone.radius*zone.radius:
            return zone
    return None

@app.post("/admin/world-zones")
def admin_create_world_zone(data: WorldZoneIn, actor: Account = Depends(admin_account), db: Session = Depends(db_dep)):
    if db.scalar(select(WorldZone).where(WorldZone.zone_key == data.zone_key)):
        raise HTTPException(409, "Zone key already exists")
    zone = WorldZone(zone_key=data.zone_key, display_name=data.display_name.strip(), zone_type=data.zone_type,
                     center_x=data.x, center_y=data.y, center_z=data.z, radius=data.radius,
                     active=data.active, created_by=actor.id)
    db.add(zone); db.flush()
    db.add(AdminAudit(actor_account_id=actor.id, target_account_id=None, action="zone_create", reason=f"{zone.zone_key}:{zone.zone_type}", duration_seconds=0))
    db.commit(); db.refresh(zone)
    return {"success":True,"zone":_zone_payload(zone)}

def _zone_payload(zone: WorldZone):
    return {"id":zone.id,"zone_key":zone.zone_key,"display_name":zone.display_name,"zone_type":zone.zone_type,
            "center":[zone.center_x,zone.center_y,zone.center_z],"radius":zone.radius,"active":zone.active}

@app.get("/world-zones")
def list_world_zones(db: Session = Depends(db_dep)):
    rows = db.scalars(select(WorldZone).where(WorldZone.active == True).order_by(WorldZone.id)).all()
    return {"zones":[_zone_payload(z) for z in rows],"policy":{"safe":"لا يسمح بالاعتداء","public":"منطقة عامة؛ لا يسمح بالاعتداء","red":"منطقة خطرة؛ يسمح بالقتال وفق قواعد اللعبة"}}

@app.patch("/admin/world-zones/{zone_id}")
def admin_update_world_zone(zone_id: int, data: WorldZoneIn, actor: Account = Depends(admin_account), db: Session = Depends(db_dep)):
    zone = db.get(WorldZone, zone_id)
    if not zone: raise HTTPException(404, "Zone not found")
    duplicate = db.scalar(select(WorldZone).where(WorldZone.zone_key == data.zone_key, WorldZone.id != zone_id))
    if duplicate: raise HTTPException(409, "Zone key already exists")
    zone.zone_key=data.zone_key; zone.display_name=data.display_name.strip(); zone.zone_type=data.zone_type
    zone.center_x=data.x; zone.center_y=data.y; zone.center_z=data.z; zone.radius=data.radius; zone.active=data.active
    db.add(AdminAudit(actor_account_id=actor.id, target_account_id=None, action="zone_update", reason=f"{zone.zone_key}:{zone.zone_type}:active={zone.active}", duration_seconds=0))
    db.commit(); db.refresh(zone)
    return {"success":True,"zone":_zone_payload(zone)}

@app.get("/world-zones/me")
def my_world_zone(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    state = db.get(PlayerState, account.id)
    zone = _zone_for_position(db, state)
    return {"inside_zone":zone is not None,"zone":_zone_payload(zone) if zone else None,
            "combat_allowed":bool(zone and zone.zone_type == "red"),"position_source":"server_saved_player_state"}

@app.post("/combat/authorize")
def authorize_pvp(data: CombatAuthorizeIn, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    if data.target_account_id == account.id: raise HTTPException(400, "Cannot target yourself")
    if not db.get(Account, data.target_account_id): raise HTTPException(404, "Target player not found")
    attacker_state = db.get(PlayerState, account.id)
    target_state = db.get(PlayerState, data.target_account_id)
    attacker_zone = _zone_for_position(db, attacker_state)
    target_zone = _zone_for_position(db, target_state)
    allowed = bool(attacker_zone and target_zone and attacker_zone.id == target_zone.id and attacker_zone.zone_type == "red")
    reason = "both_players_inside_same_active_red_zone" if allowed else "pvp_requires_both_players_inside_same_red_zone"
    db.add(ZoneSecurityLog(actor_account_id=account.id,target_account_id=data.target_account_id,
                           zone_id=attacker_zone.id if attacker_zone else None,action=data.action,
                           decision="allowed" if allowed else "blocked",reason=reason))
    db.commit()
    if not allowed: raise HTTPException(403, "القتال مسموح فقط عندما يكون اللاعبان داخل نفس المنطقة الحمراء")
    return {"authorized":True,"zone":_zone_payload(attacker_zone),"logged":True}

@app.get("/admin/world-zones/security-log")
def admin_zone_security_log(limit: int = 100, actor: Account = Depends(admin_account), db: Session = Depends(db_dep)):
    rows = db.scalars(select(ZoneSecurityLog).order_by(ZoneSecurityLog.id.desc()).limit(max(1,min(limit,500)))).all()
    return [{"id":r.id,"actor":r.actor_account_id,"target":r.target_account_id,"zone_id":r.zone_id,
             "action":r.action,"decision":r.decision,"reason":r.reason,"created_at":r.created_at.isoformat()} for r in rows]
# V22 cumulative economy, civic jobs, property rentals, businesses, and auditable money.
import uuid
from sqlalchemy import event

JOB_CATALOG_V22 = {
 "taxi_driver":("سائق أجرة","موقف سيارات الأجرة","مطار ← وسط المدينة",95,185,1,["استلام راكب","توصيل الراكب"]),
 "bus_driver":("سائق حافلة","محطة الحافلات المركزية","المحطة ← الجامعة ← الميناء",130,240,1,["مرّ بالمحطة الجامعية","أكمل الجولة"]),
 "delivery_driver":("توصيل الطلبات","مركز التوصيل","المتجر ← الحي السكني",90,190,1,["استلم الطرد","سلّم الطرد"]),
 "trucker":("نقل البضائع","مستودع الميناء","الميناء ← المنطقة الصناعية",180,340,2,["حمّل الشحنة","سلّم الشحنة"]),
 "mechanic":("ميكانيكي","ورشة المدينة","الورشة ← موقع المركبة المعطلة",150,280,2,["افحص المركبة","أكمل الإصلاح"]),
 "medic":("مسعف","المستشفى المركزي","المستشفى ← نقطة البلاغ",160,300,2,["استلم نداء الإسعاف","أكمل الاستجابة"]),
 "cleaner":("عامل نظافة","مستودع البلدية","ساحة البلدية ← الحديقة العامة",75,145,1,["نظّف الموقع الأول","نظّف الموقع الثاني"]),
 "farmer":("مزارع","مزارع الوادي","الحقل ← سوق المزارعين",100,205,1,["احصد المحصول","ورّد المحصول"]),
 "miner":("عامل مناجم","منجم التلال","المنجم ← مصنع الصهر",155,310,2,["استخرج الخام","ورّد الخام"]),
 "builder":("عامل بناء","مكتب المقاولات","موقع البناء ← مستودع المواد",145,290,2,["استلم المواد","أنجز مرحلة البناء"]),
 "government":("موظف حكومي","مبنى البلدية","البلدية ← مكتب الخدمات",170,320,3,["استقبل معاملة","أنجز المعاملة"]),
 "pilot":("طيار مدني","مطار المدينة","المطار ← مطار الساحل",280,520,4,["أكمل فحص ما قبل الرحلة","أكمل مسار الرحلة"]),
 "courier_bike":("مندوب دراجة","سوق المدينة","السوق ← الحي القديم",80,170,1,["استلم الطلب","سلّم الطلب"]),
 "security":("حارس أمن","مركز الأمن الخاص","المركز ← نقطة الحراسة",130,250,2,["استلم الموقع","أكمل الدورية"]),
 "street_racer":("متسابق سيارات","حلبة سباقات المدينة","منطقة الفحص الفني ← بوابة الانطلاق ← نقاط المسار ← خط النهاية",140,320,2,["اجتياز فحص المركبة والسلامة","الانطلاق بعد إشارة السباق","اجتياز نقاط المسار بالترتيب","عبور خط النهاية وتسجيل الزمن"]),
}

# Server-owned GPS checkpoints for every civilian job. Street racing is handled
# by the dedicated weekly race system, never by generic job progress.
JOB_STAGE_WAYPOINTS_V22 = {
    "taxi_driver": [
        {"name": "موقف سيارات الأجرة بالمطار", "x": 4250.0, "z": -300.0},
        {"name": "وسط المدينة — المسرح", "x": 62.0, "z": 14.0},
    ],
    "bus_driver": [
        {"name": "مأوى الحافلات وسط المدينة", "x": -82.0, "z": -18.0},
        {"name": "محطة الميناء", "x": -4050.0, "z": 600.0},
    ],
    "delivery_driver": [
        {"name": "شارع المطاعم", "x": 150.0, "z": -100.0},
        {"name": "سوق السيارات وسط المدينة", "x": -14.0, "z": -14.0},
    ],
    "trucker": [
        {"name": "مجمع الميناء", "x": -4200.0, "z": 0.0},
        {"name": "ساحة الحاويات", "x": -4050.0, "z": 600.0},
    ],
    "mechanic": [
        {"name": "معرض السيارات القياسي", "x": 112.0, "z": 30.0},
        {"name": "مزاد المركبات", "x": -120.0, "z": -20.0},
    ],
    "medic": [
        {"name": "المستشفى المركزي", "x": 0.0, "z": -1362.0},
        {"name": "عيادة الإسعاف", "x": 180.0, "z": -1362.0},
    ],
    "cleaner": [
        {"name": "ملحق البلدية", "x": 500.0, "z": -800.0},
        {"name": "حديقة السوق القديم", "x": 125.0, "z": -125.0},
    ],
    "farmer": [
        {"name": "مشتل السوق القديم", "x": 125.0, "z": -125.0},
        {"name": "مركز توريد المنتجات — شارع المطاعم", "x": 150.0, "z": -100.0},
    ],
    "miner": [
        {"name": "منطقة الجبال", "x": -2800.0, "z": -2800.0},
        {"name": "الساحة الصناعية", "x": -3300.0, "z": -3300.0},
    ],
    "builder": [
        {"name": "الساحة الصناعية", "x": -3300.0, "z": -3300.0},
        {"name": "ملحق البلدية", "x": 500.0, "z": -800.0},
    ],
    "government": [
        {"name": "ملحق البلدية", "x": 500.0, "z": -800.0},
        {"name": "مقر البرلمان", "x": 900.0, "z": -800.0},
    ],
    "pilot": [
        {"name": "حظيرة الطائرات", "x": 3900.0, "z": -300.0},
        {"name": "مبنى المطار الدولي", "x": 4250.0, "z": -300.0},
    ],
    "courier_bike": [
        {"name": "سوق السيارات وسط المدينة", "x": -14.0, "z": -14.0},
        {"name": "شارع المطاعم", "x": 150.0, "z": -100.0},
    ],
    "security": [
        {"name": "مقر الشرطة", "x": -2800.0, "z": 2800.0},
        {"name": "مقر الحرس الجمهوري", "x": 2750.0, "z": -4075.0},
    ],
}
JOB_STAGE_WAYPOINT_RADIUS_V22 = 18.0
JOB_STAGE_POSE_MAX_AGE_SECONDS_V22 = 12.0


def _v22_waypoint_payload(job_id: str, stage_index: int):
    route = JOB_STAGE_WAYPOINTS_V22.get(job_id, [])
    if stage_index < 0 or stage_index >= len(route):
        return None
    point = route[stage_index]
    return {
        "stage": stage_index + 1,
        "name": point["name"],
        "x": float(point["x"]),
        "z": float(point["z"]),
        "radius_m": JOB_STAGE_WAYPOINT_RADIUS_V22,
    }


def _v22_current_world_position(account_id: int):
    session = live_world.by_account.get(account_id)
    if not session:
        return None
    room, ws = session
    entry = live_world.rooms.get(room, {}).get(account_id)
    if not entry or entry.get("ws") is not ws:
        return None
    state = entry.get("state")
    last_pose = live_world.last_pose.get(account_id)
    if not state or not last_pose:
        return None
    age = time.monotonic() - float(last_pose[3])
    if age > JOB_STAGE_POSE_MAX_AGE_SECONDS_V22:
        return None
    return {"x": float(state.get("x", 0.0)), "z": float(state.get("z", 0.0)), "age": age}


class V22EconomyAudit(Base):
    __tablename__="v22_economy_audit"
    id: Mapped[int]=mapped_column(Integer,primary_key=True)
    reference: Mapped[str]=mapped_column(String(64),unique=True,index=True)
    account_id: Mapped[int]=mapped_column(ForeignKey("accounts.id"),index=True)
    actor_account_id: Mapped[Optional[int]]=mapped_column(Integer,nullable=True)
    currency: Mapped[str]=mapped_column(String(8))
    pocket: Mapped[str]=mapped_column(String(12))
    delta: Mapped[int]=mapped_column(Integer)
    before_balance: Mapped[int]=mapped_column(Integer)
    after_balance: Mapped[int]=mapped_column(Integer)
    kind: Mapped[str]=mapped_column(String(32),index=True)
    memo: Mapped[str]=mapped_column(String(180))
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
class V22JobProgress(Base):
    __tablename__="v22_job_progress"
    id: Mapped[int]=mapped_column(Integer,primary_key=True)
    run_id: Mapped[int]=mapped_column(ForeignKey("job_runs.id"),index=True)
    stage: Mapped[str]=mapped_column(String(40))
    reference: Mapped[str]=mapped_column(String(64),unique=True)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
class V22Rental(Base):
    __tablename__="v22_rentals"
    id: Mapped[int]=mapped_column(Integer,primary_key=True)
    property_id: Mapped[int]=mapped_column(ForeignKey("owned_properties.id"),index=True)
    landlord_id: Mapped[int]=mapped_column(ForeignKey("accounts.id"),index=True)
    tenant_id: Mapped[int]=mapped_column(ForeignKey("accounts.id"),index=True)
    weekly_rent: Mapped[int]=mapped_column(Integer)
    expires_at: Mapped[int]=mapped_column(Integer)
    status: Mapped[str]=mapped_column(String(16),default="active",index=True)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
class V22BusinessEmployee(Base):
    __tablename__="v22_business_employees"
    id: Mapped[int]=mapped_column(Integer,primary_key=True)
    business_id: Mapped[int]=mapped_column(ForeignKey("business_ownership.id"),index=True)
    account_id: Mapped[int]=mapped_column(ForeignKey("accounts.id"),index=True)
    role: Mapped[str]=mapped_column(String(24),default="staff")
    salary: Mapped[int]=mapped_column(Integer,default=0)
    active: Mapped[bool]=mapped_column(default=True)
    __table_args__=(UniqueConstraint("business_id","account_id",name="uq_v22_business_employee"),)
class V22BusinessStock(Base):
    __tablename__="v22_business_stock"
    id: Mapped[int]=mapped_column(Integer,primary_key=True)
    business_id: Mapped[int]=mapped_column(ForeignKey("business_ownership.id"),index=True)
    item_id: Mapped[str]=mapped_column(String(40))
    quantity: Mapped[int]=mapped_column(Integer,default=0)
    __table_args__=(UniqueConstraint("business_id","item_id",name="uq_v22_business_stock"),)
class V22Invoice(Base):
    __tablename__="v22_invoices"
    id: Mapped[int]=mapped_column(Integer,primary_key=True)
    issuer_id: Mapped[int]=mapped_column(ForeignKey("accounts.id"),index=True)
    payer_id: Mapped[int]=mapped_column(ForeignKey("accounts.id"),index=True)
    business_id: Mapped[Optional[int]]=mapped_column(ForeignKey("business_ownership.id"),nullable=True)
    amount: Mapped[int]=mapped_column(Integer)
    memo: Mapped[str]=mapped_column(String(160))
    status: Mapped[str]=mapped_column(String(16),default="open",index=True)
    due_at: Mapped[int]=mapped_column(Integer)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
class V22Input(BaseModel):
    idempotency_key: str=Field(min_length=12,max_length=64)
class V22TransferIn(V22Input): recipient_account_id:int=Field(gt=0); amount:int=Field(gt=0,le=1000000); from_pocket:str=Field(default="bank",pattern="^(cash|bank)$"); to_pocket:str=Field(default="bank",pattern="^(cash|bank)$"); memo:str=Field(default="تحويل لاعب",max_length=120)
class V22JobStartIn(BaseModel): job_id:str=Field(min_length=2,max_length=32)
class V22JobProgressIn(V22Input): run_id:int=Field(gt=0); stage:str=Field(min_length=1,max_length=40)
class V22RentIn(V22Input): tenant_id:int=Field(gt=0); weekly_rent:int=Field(gt=50,le=50000)
class V22InvoiceIn(BaseModel): payer_id:int=Field(gt=0); amount:int=Field(gt=1,le=500000); memo:str=Field(min_length=2,max_length=160)
class V22HireIn(BaseModel): account_id:int=Field(gt=0); salary:int=Field(ge=50,le=50000); role:str=Field(default="staff",pattern="^(staff|manager)$")
class V22StockIn(BaseModel): item_id:str=Field(min_length=2,max_length=40); quantity:int=Field(gt=0,le=10000)
class V22TradeIn(BaseModel): recipient_account_id:int=Field(gt=0); amount:int=Field(gt=0,le=1000000)

# Global ORM guard: every persisted cash/bank mutation, including older V21 codepaths,
# receives immutable before/after evidence in the same database transaction.
@event.listens_for(Session,"before_flush")
def _v22_audit_profile_balance_changes(session, flush_context, instances):
    if session.info.get("v22_auditing"): return
    session.info["v22_auditing"]=True
    try:
        for obj in list(session.dirty):
            if not isinstance(obj,Profile): continue
            for pocket in ("cash","bank"):
                hist=__import__("sqlalchemy").inspect(obj).attrs[pocket].history
                if hist.has_changes() and hist.deleted and hist.added:
                    before,after=int(hist.deleted[0]),int(hist.added[0])
                    if before!=after:
                        if after < 0 or after > 2_000_000_000:
                            raise HTTPException(409,"Balance mutation rejected by V22 wallet bounds")
                        session.add(V22EconomyAudit(reference="V22-"+uuid.uuid4().hex,account_id=obj.account_id,actor_account_id=session.info.get("actor_account_id"),currency="USD",pocket=pocket,delta=after-before,before_balance=before,after_balance=after,kind="balance_mutation",memo="تسجيل تلقائي لتغيير رصيد"))
    finally: session.info.pop("v22_auditing",None)

def _v22_money(session, profile, pocket, delta, kind, memo, actor_id=None):
    if pocket not in ("cash","bank") or not isinstance(delta,int) or delta==0: raise HTTPException(400,"Invalid monetary posting")
    before=int(getattr(profile,pocket)); after=before+delta
    if after<0 or after>2_000_000_000: raise HTTPException(400,"Insufficient funds or wallet cap exceeded")
    setattr(profile,pocket,after)
    session.add(V22EconomyAudit(reference="V22-"+uuid.uuid4().hex,account_id=profile.account_id,actor_account_id=actor_id,currency="USD",pocket=pocket,delta=delta,before_balance=before,after_balance=after,kind=kind,memo=memo[:180]))
    return after

def _v22_profile(db, account_id):
    return db.scalar(select(Profile).where(Profile.account_id==account_id).with_for_update())

@app.get("/v22/economy/account")
def v22_account(account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    p=_v22_profile(db,account.id)
    return {"cash":p.cash,"bank":p.bank,"currency":"USD","tax_rate":0.05,"transaction_policy":"all_profile_balance_changes_audited"}
@app.get("/v22/economy/ledger")
def v22_ledger(limit:int=100,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    rows=db.scalars(select(V22EconomyAudit).where(V22EconomyAudit.account_id==account.id).order_by(V22EconomyAudit.id.desc()).limit(max(1,min(limit,200)))).all()
    return [dict(reference=r.reference,currency=("USD" if r.currency in ("WCR","USD") else r.currency),pocket=r.pocket,delta=r.delta,before=r.before_balance,after=r.after_balance,kind=r.kind,memo=r.memo,created_at=r.created_at.isoformat()) for r in rows]
@app.post("/v22/economy/transfer")
def v22_transfer(data:V22TransferIn,account:Account=Depends(current_account),db:Session=Depends(serialized_write_db_dep)):
    # Idempotency is enforced by the audit reference, and both sides commit together.
    ref="V22-XFER-"+data.idempotency_key
    request_fingerprint=f"to:{data.recipient_account_id}|amount:{data.amount}|from:{data.from_pocket}|to:{data.to_pocket}|memo:{data.memo}"
    existing=db.scalar(select(V22EconomyAudit).where(V22EconomyAudit.reference==ref))
    if existing:
        if existing.actor_account_id!=account.id or existing.memo!=request_fingerprint:
            raise HTTPException(409,"Idempotency key already used for a different transfer")
        return {"success":True,"reference":ref,"duplicate":True}
    if account.id==data.recipient_account_id: raise HTTPException(400,"Cannot transfer to yourself")
    recipient_account = db.scalar(select(Account).where(Account.id == data.recipient_account_id))
    if not recipient_account or recipient_account.server_id != account.server_id:
        raise HTTPException(404, "Recipient profile not found on this server")
    payer=_v22_profile(db,account.id); payee=_v22_profile(db,data.recipient_account_id)
    if not payer or not payee: raise HTTPException(404,"Account profile not found")
    if data.amount>50000: raise HTTPException(400,"Per-transfer anti-inflation limit is 50000")
    _v22_money(db,payer,data.from_pocket,-data.amount,"player_transfer",data.memo,account.id)
    _v22_money(db,payee,data.to_pocket,data.amount,"player_transfer",data.memo,account.id)
    db.add(V22EconomyAudit(reference=ref,account_id=account.id,actor_account_id=account.id,currency="USD",pocket="bank",delta=0,before_balance=payer.bank,after_balance=payer.bank,kind="transfer_reference",memo=request_fingerprint))
    db.commit(); return {"success":True,"reference":ref,"amount":data.amount,"tax":0}
@app.get("/v22/jobs")
def v22_jobs():
    return [{"id":k,"name":v[0],"location":v[1],"route":v[2],"pay_min":v[3],"pay_max":v[4],"min_level":v[5],"stages":v[6],"progression":"rank increases every 10 completed tasks; +3% pay per rank capped at 30%"} for k,v in JOB_CATALOG_V22.items()]
@app.get("/v22/jobs/me")
def v22_my_job(account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    profile=_v22_profile(db,account.id)
    # Retire legacy fishing jobs without leaving players locked in an active run.
    legacy_runs=db.scalars(select(JobRun).where(JobRun.account_id==account.id,JobRun.job_id=="fisher",JobRun.status=="active")).all()
    changed=bool(legacy_runs)
    for legacy_run in legacy_runs:
        legacy_run.status="cancelled"
        legacy_run.completed_at=int(time.time())
    if profile.job == "fisher":
        profile.job = "Unemployed"
        changed=True
    if changed:
        db.commit()
    run=db.scalar(select(JobRun).where(JobRun.account_id==account.id,JobRun.status=="active"))
    active_stages=db.query(V22JobProgress).filter(V22JobProgress.run_id==run.id).count() if run else 0
    required_stages=len(JOB_CATALOG_V22.get(run.job_id,(None,None,None,0,0,0,[]))[6]) if run else 0
    now_utc = datetime.now(timezone.utc)
    day_start = int(now_utc.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
    daily_runs = db.scalars(select(JobRun).where(
        JobRun.account_id == account.id,
        JobRun.status == "completed",
        JobRun.completed_at >= day_start,
    )).all()
    total_completed = db.query(JobRun).filter(JobRun.account_id==account.id,JobRun.status=="completed").count()
    return {
        "job_id":profile.job,
        "active_run":run.id if run else None,
        "active_stages":active_stages,
        "required_stages":required_stages,
        "next_stage":active_stages+1 if run else None,
        "completed":total_completed,
        "daily_completed":len(daily_runs),
        "daily_limit":8,
        "daily_remaining":max(0, 8-len(daily_runs)),
        "daily_earnings":sum(int(item.reward or 0) for item in daily_runs),
        "career_rank":1 + total_completed // 10,
        "career_progress":total_completed % 10,
        "career_next_rank_at":10 - (total_completed % 10),
        "next_waypoint": _v22_waypoint_payload(run.job_id, active_stages) if run else None,
    }
@app.post("/v22/jobs/accept")
def v22_accept_job(data:V22JobStartIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    if data.job_id not in JOB_CATALOG_V22: raise HTTPException(404,"Unknown job")
    if data.job_id=="street_racer": raise HTTPException(409,"استخدم لوحة سباقات المدينة لاختيار سباق السيارات")
    p=_v22_profile(db,account.id); cat=JOB_CATALOG_V22[data.job_id]
    if p.level<cat[5]: raise HTTPException(403,"Character level is too low")
    # A running shift is bound to the job selected when it started. Prevent
    # switching careers mid-shift and changing the reward/stage contract.
    active_run=db.scalar(select(JobRun).where(JobRun.account_id==account.id,JobRun.status=="active"))
    if active_run:
        raise HTTPException(409,"Finish or abandon the active shift before changing jobs")
    p.job=data.job_id; db.commit(); return {"success":True,"job_id":data.job_id,"name":cat[0],"location":cat[1]}
@app.post("/v22/jobs/start")
def v22_start_job(account:Account=Depends(current_account),db:Session=Depends(serialized_write_db_dep)):
    p=_v22_profile(db,account.id); jid=p.job if p.job in JOB_CATALOG_V22 else None
    if not jid: raise HTTPException(400,"Choose an eligible V22 job first")
    if jid=="street_racer": raise HTTPException(409,"استخدم لوحة سباقات المدينة؛ لا تُحتسب مهنة السباق عبر مهام عامة")
    if db.scalar(select(JobRun).where(JobRun.account_id==account.id,JobRun.status=="active")): raise HTTPException(409,"A job run is already active")
    run=JobRun(account_id=account.id,job_id=jid,started_at=int(time.time())); db.add(run); db.commit(); db.refresh(run)
    return {"run_id":run.id,"job_id":jid,"location":JOB_CATALOG_V22[jid][1],"stages":JOB_CATALOG_V22[jid][6],"started_at":run.started_at,"first_waypoint":_v22_waypoint_payload(jid,0)}
JOB_STAGE_MIN_GAP_SECONDS = 8

@app.post("/v22/jobs/progress")
def v22_job_progress(data:V22JobProgressIn,account:Account=Depends(current_account),db:Session=Depends(serialized_write_db_dep)):
    # Lock the run while checking and appending its next stage. This prevents
    # concurrent requests from both advancing the same run at once on PostgreSQL.
    run=db.scalar(select(JobRun).where(JobRun.id==data.run_id).with_for_update())
    if not run or run.account_id!=account.id or run.status!="active": raise HTTPException(404,"Active job run not found")
    if run.job_id=="street_racer": raise HTTPException(409,"سباق السيارات لا يقبل مراحل الوظائف العامة؛ استخدم نقاط السباق المعتمدة")
    stages=JOB_CATALOG_V22.get(run.job_id,(None,None,None,0,0,0,[]))[6]
    done=db.scalars(select(V22JobProgress).where(V22JobProgress.run_id==run.id).order_by(V22JobProgress.id)).all()
    idx=len(done)
    if idx>=len(stages) or data.stage!=f"{idx+1}": raise HTTPException(409,"Submit the next server-defined stage number")
    route = JOB_STAGE_WAYPOINTS_V22.get(run.job_id, [])
    if idx >= len(route):
        raise HTTPException(409, "No server route is configured for this job stage")
    current_position = _v22_current_world_position(account.id)
    if current_position is None:
        raise HTTPException(409, detail={"message": "يجب الاتصال بالعالم وإرسال موقع حديث قبل اعتماد نقطة العمل", "reason": "fresh_world_pose_required"})
    waypoint = route[idx]
    distance = math.hypot(current_position["x"] - float(waypoint["x"]), current_position["z"] - float(waypoint["z"]))
    if distance > JOB_STAGE_WAYPOINT_RADIUS_V22:
        raise HTTPException(409, detail={"message": "أنت بعيد عن نقطة العمل المحددة على الخريطة", "distance_m": round(distance, 1), "required_radius_m": JOB_STAGE_WAYPOINT_RADIUS_V22})
    if done:
        last_stage=done[-1]
        last_created=last_stage.created_at
        if last_created.tzinfo is None:
            last_created=last_created.replace(tzinfo=timezone.utc)
        elapsed_since_stage=(datetime.now(timezone.utc)-last_created).total_seconds()
        if elapsed_since_stage<JOB_STAGE_MIN_GAP_SECONDS:
            retry_after=max(1,int(JOB_STAGE_MIN_GAP_SECONDS-elapsed_since_stage))
            raise HTTPException(429,detail={"message":"تم تسجيل المرحلة السابقة؛ انتظر قبل تسجيل المرحلة التالية","retry_after":retry_after})
    ref="V22-STAGE-"+data.idempotency_key
    if db.scalar(select(V22JobProgress).where(V22JobProgress.reference==ref)): raise HTTPException(409,"Stage already recorded")
    db.add(V22JobProgress(run_id=run.id,stage=str(idx+1),reference=ref)); db.commit()
    return {"success":True,"completed_stages":idx+1,"required_stages":len(stages),"stage_name":stages[idx],"next_waypoint":_v22_waypoint_payload(run.job_id,idx+1)}
@app.post("/v22/jobs/complete/{run_id}")
def v22_complete_job(run_id:int,account:Account=Depends(current_account),db:Session=Depends(serialized_write_db_dep)):
    run=db.scalar(select(JobRun).where(JobRun.id==run_id).with_for_update())
    if not run or run.account_id!=account.id: raise HTTPException(404,"Job run not found")
    if run.status!="active": raise HTTPException(409,"Job already completed")
    if run.job_id=="street_racer": raise HTTPException(409,"لا تُصرف مكافأة السباق عبر إكمال الوظائف العامة")
    # Serialize all paid completions for this account, not merely this run.
    # Locking only JobRun allows two different active runs to pass the daily
    # cap check concurrently and both issue a payout at the limit.
    p=_v22_profile(db,account.id)
    if not p:
        raise HTTPException(404,"Account profile not found")
    cat=JOB_CATALOG_V22.get(run.job_id)
    if not cat: raise HTTPException(400,"Unsupported legacy run")
    count=db.query(V22JobProgress).filter(V22JobProgress.run_id==run.id).count()
    if count<len(cat[6]) or int(time.time())-run.started_at<30: raise HTTPException(400,"Complete all work stages and minimum 30 seconds")
    day_start = int(datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
    daily_completed = db.query(JobRun).filter(
        JobRun.account_id == account.id,
        JobRun.status == "completed",
        JobRun.completed_at >= day_start,
    ).count()
    if daily_completed >= 8:
        raise HTTPException(429, detail={"message":"بلغت الحد اليومي لإكمال 8 ورديات مدفوعة","daily_limit":8,"retry_after_utc":"00:00"})
    completed=db.query(JobRun).filter(JobRun.account_id==account.id,JobRun.job_id==run.job_id,JobRun.status=="completed").count()
    rank=completed//10; reward=min(cat[4]*1.3,int((cat[3]+(account.id*17+run.id*13)%(cat[4]-cat[3]+1))*(1+min(.30,rank*.03))))
    _v22_money(db,p,"cash",reward,"job_salary",f"{run.job_id} run:{run.id}",account.id)
    p.xp+=max(5,reward//10); run.status="completed"; run.completed_at=int(time.time()); run.reward=reward
    db.add(WalletTransaction(account_id=account.id,amount=reward,kind="job_reward",reason=f"v22:{run.job_id}:{run.id}"))
    db.commit(); return {"success":True,"reward":reward,"cash":p.cash,"xp":p.xp,"rank":rank+1}
@app.post("/v22/jobs/abandon/{run_id}")
def v22_abandon_job(run_id:int,account:Account=Depends(current_account),db:Session=Depends(serialized_write_db_dep)):
    run=db.scalar(select(JobRun).where(JobRun.id==run_id).with_for_update())
    if not run or run.account_id!=account.id:
        raise HTTPException(404,"Job run not found")
    if run.status!="active":
        raise HTTPException(409,"Only an active shift can be abandoned")
    run.status="cancelled"
    run.completed_at=int(time.time())
    db.commit()
    return {"success":True,"run_id":run.id,"status":"cancelled","message":"تم إلغاء الوردية دون مكافأة"}

@app.post("/v22/properties/{property_id}/rent")
def v22_offer_rent(property_id:int,data:V22RentIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    prop=db.get(OwnedProperty,property_id)
    if not prop or prop.owner_account_id!=account.id: raise HTTPException(404,"Property not owned")
    if data.tenant_id==account.id or not db.get(Account,data.tenant_id): raise HTTPException(400,"Invalid tenant")
    rental=V22Rental(property_id=property_id,landlord_id=account.id,tenant_id=data.tenant_id,weekly_rent=data.weekly_rent,expires_at=int(time.time())+86400,status="pending")
    db.add(rental); db.commit(); db.refresh(rental); return {"rental_id":rental.id,"status":"pending","expires_at":rental.expires_at}
@app.post("/v22/properties/{property_id}/keys")
def v22_property_key(property_id:int,data:PropertyAccessIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    prop=db.get(OwnedProperty,property_id)
    if not prop or prop.owner_account_id!=account.id: raise HTTPException(404,"Property not owned")
    if not db.get(Account,data.account_id): raise HTTPException(404,"Player not found")
    row=db.scalar(select(PropertyAccess).where(PropertyAccess.property_id==property_id,PropertyAccess.account_id==data.account_id))
    if row: row.access_level=data.access_level
    else: db.add(PropertyAccess(property_id=property_id,account_id=data.account_id,access_level=data.access_level))
    db.commit(); return {"success":True,"account_id":data.account_id,"access_level":data.access_level}
@app.post("/v22/properties/{property_id}/sell")
def v22_sell_property(property_id:int,data:V22TradeIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    prop=db.scalar(select(OwnedProperty).where(OwnedProperty.id==property_id).with_for_update())
    buyer=_v22_profile(db,data.recipient_account_id); seller=_v22_profile(db,account.id)
    if not prop or prop.owner_account_id!=account.id: raise HTTPException(404,"Property not owned")
    if not buyer or data.recipient_account_id==account.id: raise HTTPException(404,"Buyer invalid")
    if data.amount>10000000: raise HTTPException(400,"Sale price exceeds cap")
    _v22_money(db,buyer,"bank",-data.amount,"property_sale",f"property:{property_id}",account.id)
    _v22_money(db,seller,"bank",data.amount,"property_sale",f"property:{property_id}",account.id)
    prop.owner_account_id=data.recipient_account_id; db.commit(); return {"success":True,"property_id":property_id,"new_owner":data.recipient_account_id,"price":data.amount}
@app.get("/v22/businesses/me")
def v22_businesses(account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    rows=db.scalars(select(BusinessOwnership).where(BusinessOwnership.owner_id==account.id)).all()
    return [{"id":b.id,"business_key":b.business_key,"name":b.name,"balance":b.balance,"level":b.level,"employees":db.query(V22BusinessEmployee).filter(V22BusinessEmployee.business_id==b.id,V22BusinessEmployee.active==True).count(),"stock":[{"item_id":s.item_id,"quantity":s.quantity} for s in db.scalars(select(V22BusinessStock).where(V22BusinessStock.business_id==b.id)).all()]} for b in rows]
@app.post("/v22/businesses/{business_id}/hire")
def v22_hire(business_id:int,data:V22HireIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    b=db.get(BusinessOwnership,business_id)
    if not b or b.owner_id!=account.id: raise HTTPException(404,"Business not managed")
    if data.account_id==account.id or not db.get(Account,data.account_id): raise HTTPException(400,"Invalid employee")
    row=db.scalar(select(V22BusinessEmployee).where(V22BusinessEmployee.business_id==business_id,V22BusinessEmployee.account_id==data.account_id))
    if row: row.salary=data.salary; row.role=data.role; row.active=True
    else: db.add(V22BusinessEmployee(business_id=business_id,account_id=data.account_id,salary=data.salary,role=data.role))
    db.commit(); return {"success":True,"employee_id":data.account_id,"salary":data.salary}
@app.post("/v22/businesses/{business_id}/payroll")
def v22_payroll(business_id:int,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    b=db.scalar(select(BusinessOwnership).where(BusinessOwnership.id==business_id).with_for_update())
    if not b or b.owner_id!=account.id: raise HTTPException(404,"Business not managed")
    day=datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if db.scalar(select(V22PayrollLog).where(V22PayrollLog.business_id==business_id,V22PayrollLog.day_key==day)): raise HTTPException(409,"Payroll already issued for this UTC day")
    staff=db.scalars(select(V22BusinessEmployee).where(V22BusinessEmployee.business_id==business_id,V22BusinessEmployee.active==True).with_for_update()).all()
    total=sum(e.salary for e in staff)
    if total<=0 or b.balance<total: raise HTTPException(400,"Insufficient business balance")
    b.balance-=total
    for e in staff:
        p=_v22_profile(db,e.account_id); _v22_money(db,p,"bank",e.salary,"business_payroll",f"business:{business_id}",account.id)
    db.add(V22EconomyAudit(reference="V22-BPAY-"+uuid.uuid4().hex,account_id=account.id,actor_account_id=account.id,currency="USD",pocket="business",delta=-total,before_balance=b.balance+total,after_balance=b.balance,kind="business_payroll",memo=f"business:{business_id}"))
    db.add(V22PayrollLog(business_id=business_id,day_key=day,amount=total))
    db.commit(); return {"success":True,"paid":total,"employees":len(staff),"business_balance":b.balance,"day":day}
@app.post("/v22/businesses/{business_id}/stock")
def v22_stock(business_id:int,data:V22StockIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    b=db.get(BusinessOwnership,business_id)
    if not b or b.owner_id!=account.id: raise HTTPException(404,"Business not managed")
    row=db.scalar(select(V22BusinessStock).where(V22BusinessStock.business_id==business_id,V22BusinessStock.item_id==data.item_id))
    if not row: row=V22BusinessStock(business_id=business_id,item_id=data.item_id,quantity=0); db.add(row)
    row.quantity=min(100000,row.quantity+data.quantity); db.commit(); return {"success":True,"item_id":data.item_id,"quantity":row.quantity}
@app.post("/v22/invoices")
def v22_create_invoice(data:V22InvoiceIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    if data.payer_id==account.id or not db.get(Account,data.payer_id): raise HTTPException(400,"Invalid payer")
    row=V22Invoice(issuer_id=account.id,payer_id=data.payer_id,amount=data.amount,memo=data.memo.strip(),due_at=int(time.time())+7*86400)
    db.add(row); db.commit(); db.refresh(row); return {"invoice_id":row.id,"status":row.status,"due_at":row.due_at}
@app.get("/v22/invoices")
def v22_invoices(account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    rows=db.scalars(select(V22Invoice).where(or_(V22Invoice.issuer_id==account.id,V22Invoice.payer_id==account.id)).order_by(V22Invoice.id.desc()).limit(100)).all()
    return [{"id":r.id,"issuer_id":r.issuer_id,"payer_id":r.payer_id,"amount":r.amount,"memo":r.memo,"status":r.status,"due_at":r.due_at} for r in rows]
@app.post("/v22/invoices/{invoice_id}/pay")
def v22_pay_invoice(invoice_id:int,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    row=db.scalar(select(V22Invoice).where(V22Invoice.id==invoice_id).with_for_update())
    if not row or row.payer_id!=account.id: raise HTTPException(404,"Invoice not found")
    if row.status!="open": raise HTTPException(409,"Invoice already paid or closed")
    payer=_v22_profile(db,account.id); issuer=_v22_profile(db,row.issuer_id)
    tax=(row.amount*5)//100
    _v22_money(db,payer,"bank",-row.amount,"invoice_payment",f"invoice:{row.id}",account.id)
    _v22_money(db,issuer,"bank",row.amount-tax,"invoice_income",f"invoice:{row.id}",account.id)
    # Tax is sunk into a system account entry; it cannot be claimed by a player.
    db.add(V22EconomyAudit(reference="V22-TAX-"+uuid.uuid4().hex,account_id=account.id,actor_account_id=account.id,currency="USD",pocket="treasury",delta=tax,before_balance=0,after_balance=tax,kind="tax",memo=f"invoice:{row.id}"))
    row.status="paid"; db.commit(); return {"success":True,"paid":row.amount,"tax":tax,"credited":row.amount-tax}
@app.get("/v22/economy/taxes")
def v22_tax_summary(account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    rows=db.scalars(select(V22EconomyAudit).where(V22EconomyAudit.account_id==account.id,V22EconomyAudit.kind=="tax").order_by(V22EconomyAudit.id.desc()).limit(100)).all()
    return {"paid_total":sum(r.delta for r in rows),"records":len(rows),"rate":0.05}

Base.metadata.create_all(engine)

# V22 civic ownership extensions (created alongside the initial V22 models).
class V22PropertyDoor(Base):
    __tablename__="v22_property_doors"
    id: Mapped[int]=mapped_column(Integer,primary_key=True)
    property_id: Mapped[int]=mapped_column(ForeignKey("owned_properties.id"),index=True)
    door_key: Mapped[str]=mapped_column(String(48))
    locked: Mapped[bool]=mapped_column(default=True)
    __table_args__=(UniqueConstraint("property_id","door_key",name="uq_v22_property_door"),)
class V22FoundBusinessIn(BaseModel):
    business_key:str=Field(min_length=3,max_length=48,pattern="^[a-z0-9_]+$")
    name:str=Field(min_length=3,max_length=100)
class V22DoorIn(BaseModel):
    door_key:str=Field(min_length=2,max_length=48)
    locked:bool
class V22AcceptRentIn(BaseModel): pass

@app.post("/v22/businesses/found")
def v22_found_business(data:V22FoundBusinessIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    if db.scalar(select(BusinessOwnership).where(BusinessOwnership.business_key==data.business_key)): raise HTTPException(409,"Business name is already registered")
    p=_v22_profile(db,account.id)
    if p.bank<10000: raise HTTPException(400,"Founding capital requires 10000 bank credits")
    _v22_money(db,p,"bank",-10000,"business_foundation",data.business_key,account.id)
    b=BusinessOwnership(owner_id=account.id,business_key=data.business_key,name=data.name.strip(),balance=0,level=1)
    db.add(b); db.flush()
    db.add(V22EconomyAudit(reference="V22-BFOUND-"+uuid.uuid4().hex,account_id=account.id,actor_account_id=account.id,currency="USD",pocket="business",delta=0,before_balance=0,after_balance=0,kind="business_foundation",memo=f"business:{b.id}"))
    db.commit(); db.refresh(b); return {"success":True,"business_id":b.id,"business_key":b.business_key,"startup_fee":10000,"balance":b.balance}
@app.post("/v22/properties/{property_id}/rent/{rental_id}/accept")
def v22_accept_rent(property_id:int,rental_id:int,data:V22AcceptRentIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    rent=db.scalar(select(V22Rental).where(V22Rental.id==rental_id,V22Rental.property_id==property_id).with_for_update())
    if not rent or rent.tenant_id!=account.id: raise HTTPException(404,"Rental offer not found")
    if rent.status!="pending": raise HTTPException(409,"Rental offer is not pending")
    tenant=_v22_profile(db,account.id); landlord=_v22_profile(db,rent.landlord_id)
    _v22_money(db,tenant,"bank",-rent.weekly_rent,"rent_payment",f"rental:{rent.id}",account.id)
    _v22_money(db,landlord,"bank",rent.weekly_rent,"rent_income",f"rental:{rent.id}",account.id)
    rent.status="active"; rent.expires_at=int(time.time())+7*86400
    access=db.scalar(select(PropertyAccess).where(PropertyAccess.property_id==property_id,PropertyAccess.account_id==account.id))
    if access: access.access_level="resident"
    else: db.add(PropertyAccess(property_id=property_id,account_id=account.id,access_level="resident"))
    db.commit(); return {"success":True,"rental_id":rent.id,"paid":rent.weekly_rent,"expires_at":rent.expires_at}
@app.post("/v22/properties/{property_id}/doors")
def v22_set_door(property_id:int,data:V22DoorIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    prop=db.get(OwnedProperty,property_id)
    if not prop or prop.owner_account_id!=account.id: raise HTTPException(404,"Property not owned")
    door=db.scalar(select(V22PropertyDoor).where(V22PropertyDoor.property_id==property_id,V22PropertyDoor.door_key==data.door_key))
    if not door: door=V22PropertyDoor(property_id=property_id,door_key=data.door_key,locked=data.locked); db.add(door)
    else: door.locked=data.locked
    db.commit(); return {"success":True,"door_key":door.door_key,"locked":door.locked}
@app.get("/v22/properties/{property_id}/doors")
def v22_list_doors(property_id:int,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    prop=db.get(OwnedProperty,property_id)
    permitted=prop and (prop.owner_account_id==account.id or db.scalar(select(PropertyAccess).where(PropertyAccess.property_id==property_id,PropertyAccess.account_id==account.id)))
    if not permitted: raise HTTPException(403,"Property access denied")
    rows=db.scalars(select(V22PropertyDoor).where(V22PropertyDoor.property_id==property_id)).all()
    return [{"door_key":r.door_key,"locked":r.locked} for r in rows]
# Re-run create_all after V22 classes declared; create_all is additive and preserves V21 tables/data.
Base.metadata.create_all(engine)
@app.post("/v22/businesses/{business_id}/deposit")
def v22_business_deposit(business_id:int,data:V22Input,amount:int=Query(gt=0,le=50000),account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    b=db.scalar(select(BusinessOwnership).where(BusinessOwnership.id==business_id).with_for_update())
    p=_v22_profile(db,account.id)
    if not b or b.owner_id!=account.id: raise HTTPException(404,"Business not managed")
    ref="V22-BDEP-"+data.idempotency_key
    if db.scalar(select(V22EconomyAudit).where(V22EconomyAudit.reference==ref)): return {"success":True,"duplicate":True,"business_balance":b.balance}
    _v22_money(db,p,"bank",-amount,"business_deposit",f"business:{business_id}",account.id)
    before=b.balance; b.balance+=amount
    db.add(V22EconomyAudit(reference=ref,account_id=account.id,actor_account_id=account.id,currency="USD",pocket="business",delta=amount,before_balance=before,after_balance=b.balance,kind="business_deposit",memo=f"business:{business_id}"))
    db.commit(); return {"success":True,"deposited":amount,"business_balance":b.balance}
class V22CommercialSite(Base):
    __tablename__="v22_commercial_sites"
    id: Mapped[int]=mapped_column(Integer,primary_key=True)
    site_key: Mapped[str]=mapped_column(String(48),unique=True,index=True)
    owner_id: Mapped[int]=mapped_column(ForeignKey("accounts.id"),index=True)
    property_id: Mapped[int]=mapped_column(ForeignKey("owned_properties.id"),unique=True)
    purchase_price: Mapped[int]=mapped_column(Integer)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
class V22CommercialBuyIn(V22Input): site_key:str=Field(pattern="^(market_stall|workshop_lot|office_suite)$")
COMMERCIAL_SITES={"market_stall":("كشك السوق المركزي",80000),"workshop_lot":("قطعة ورشة تجارية",180000),"office_suite":("مكتب خدمات مدني",320000)}
@app.get("/v22/properties/commercial/catalog")
def v22_commercial_catalog(db:Session=Depends(db_dep)):
    owned={r.site_key for r in db.scalars(select(V22CommercialSite)).all()}
    return [{"site_key":k,"name":v[0],"price":v[1],"available":k not in owned} for k,v in COMMERCIAL_SITES.items()]
@app.post("/v22/properties/commercial/buy")
def v22_commercial_buy(data:V22CommercialBuyIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    if db.scalar(select(V22CommercialSite).where(V22CommercialSite.site_key==data.site_key).with_for_update()): raise HTTPException(409,"Commercial site already owned")
    p=_v22_profile(db,account.id); name,price=COMMERCIAL_SITES[data.site_key]
    _v22_money(db,p,"bank",-price,"commercial_property_purchase",data.site_key,account.id)
    prop=OwnedProperty(owner_account_id=account.id,property_key="commercial_"+data.site_key,display_name=name)
    db.add(prop); db.flush()
    site=V22CommercialSite(site_key=data.site_key,owner_id=account.id,property_id=prop.id,purchase_price=price); db.add(site)
    db.commit(); return {"success":True,"site_key":site.site_key,"property_id":prop.id,"price":price,"bank":p.bank}
Base.metadata.create_all(engine)
class V22PayrollLog(Base):
    __tablename__="v22_payroll_logs"
    id: Mapped[int]=mapped_column(Integer,primary_key=True)
    business_id: Mapped[int]=mapped_column(ForeignKey("business_ownership.id"),index=True)
    day_key: Mapped[str]=mapped_column(String(10))
    amount: Mapped[int]=mapped_column(Integer)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
    __table_args__=(UniqueConstraint("business_id","day_key",name="uq_v22_payroll_daily"),)

Base.metadata.create_all(engine)


# V23 official faction operations are additive and retain all V22 rows.
from . import factions_v23 as _factions_v23
_factions_v23.install(app, globals())
Base.metadata.create_all(engine)

# V24 additive crime, gang, combat and justice systems. Imported after V23 definitions
# so it can reuse the existing authentication, database session and ORM entities.
from app.v24_systems import register_v24
register_v24(app, engine, SessionLocal, Account, Profile, WalletTransaction, CourtCase, EvidenceRecord, current_account, db_dep, admin_account)

# V25 administration, support, permissions and immutable action audit.
from app.v25_admin import register_v25
register_v25(app, engine, SessionLocal, Account, Profile, Punishment, PlayerState, OwnedVehicle, OwnedProperty, FactionMembership, FactionApplication, AuctionListing, current_account, db_dep, live_world)
from app.v26_world import register_v26
register_v26(app, engine, SessionLocal, Account, Profile, PlayerItem, FactionMembership, current_account, db_dep, live_world)
from app.factions_v27 import register_v27
register_v27(app, engine, Account, current_account, db_dep, globals())


# V28.4: server-authoritative emergency dispatch workflow and medical field-care records.
class RpEmergencyIncident(Base):
    __tablename__ = "rp_emergency_incidents"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    caller_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    service: Mapped[str] = mapped_column(String(16), index=True)
    category: Mapped[str] = mapped_column(String(24))
    description: Mapped[str] = mapped_column(String(500))
    x: Mapped[float] = mapped_column(Float, default=0.0)
    y: Mapped[float] = mapped_column(Float, default=0.0)
    z: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(16), default="open", index=True)
    assigned_to: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    created_at: Mapped[int] = mapped_column(Integer, default=0)
    accepted_at: Mapped[int] = mapped_column(Integer, default=0)
    resolved_at: Mapped[int] = mapped_column(Integer, default=0)
    outcome: Mapped[str] = mapped_column(String(300), default="")

class RpEmergencyEvent(Base):
    __tablename__ = "rp_emergency_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    incident_id: Mapped[int] = mapped_column(ForeignKey("rp_emergency_incidents.id"), index=True)
    actor_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    event: Mapped[str] = mapped_column(String(24))
    details: Mapped[str] = mapped_column(String(300), default="")
    created_at: Mapped[int] = mapped_column(Integer, default=0)

class RpMedicalCareLog(Base):
    __tablename__ = "rp_medical_care_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    incident_id: Mapped[int] = mapped_column(ForeignKey("rp_emergency_incidents.id"), index=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    medic_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    treatment: Mapped[str] = mapped_column(String(24))
    health_before: Mapped[int] = mapped_column(Integer)
    health_after: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[int] = mapped_column(Integer, default=0)

class RpMedicalSupplyIssue(Base):
    __tablename__ = "rp_medical_supply_issues"
    __table_args__ = (UniqueConstraint("account_id", "issue_day", name="uq_ems_medical_supply_daily"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    issue_day: Mapped[str] = mapped_column(String(10), index=True)
    item_id: Mapped[str] = mapped_column(String(40), default="medical_kit")
    created_at: Mapped[int] = mapped_column(Integer, default=0)

Base.metadata.create_all(engine)

# Additive migration for existing SQLite development databases. PostgreSQL
# deployments use schema_postgresql.sql; both paths preserve existing records.
with engine.begin() as _migration_conn:
    for _column, _definition in [("assignment", "VARCHAR(64) DEFAULT 'general'"), ("mission_profile", "VARCHAR(64) DEFAULT 'standard'")]:
        try:
            _migration_conn.execute(text(f"ALTER TABLE faction_member_units ADD COLUMN {_column} {_definition}"))
        except Exception:
            pass

class RpEmergencyCreateIn(BaseModel):
    service: str = Field(pattern="^(police|ems|mechanic|security)$")
    category: str = Field(default="assistance", pattern="^(assistance|medical|traffic|crime|fire|vehicle|security|other)$")
    description: str = Field(min_length=5, max_length=500)

class RpEmergencyStatusIn(BaseModel):
    status: str = Field(pattern="^(enroute|on_scene|transporting|resolved|cancelled)$")
    outcome: str = Field(default="", max_length=300)

class RpMedicalCareIn(BaseModel):
    treatment: str = Field(pattern="^(first_aid|stabilize|revive|medical_kit)$")

_RP_EMERGENCY_FACTIONS = {
    "police": ("police", 2),
    "ems": ("ems", 1),
    "mechanic": ("mechanic", 1),
    "security": ("republican_guard", 2),
}

def _rp_emergency_responder(account: Account, db: Session, service: str) -> FactionMembership:
    expected, min_rank = _RP_EMERGENCY_FACTIONS[service]
    member = db.get(FactionMembership, account.id)
    if not member or member.faction_id != expected or member.rank < min_rank or not member.on_duty:
        raise HTTPException(403, "Responder must be an eligible on-duty member of this service")
    return member

def _rp_player_position(db: Session, account_id: int) -> tuple[float, float, float]:
    state = db.get(PlayerState, account_id)
    if state:
        return (float(state.x), float(state.y), float(state.z))
    profile = db.scalar(select(Profile).where(Profile.account_id == account_id))
    if profile:
        return (float(profile.last_x), float(profile.last_y), float(profile.last_z))
    raise HTTPException(409, "Player location is not available yet")

def _rp_incident_payload(row: RpEmergencyIncident) -> dict:
    return {
        "id": row.id, "caller_id": row.caller_id, "service": row.service,
        "category": row.category, "description": row.description,
        "position": {"x": row.x, "y": row.y, "z": row.z},
        "status": row.status, "assigned_to": row.assigned_to,
        "created_at": row.created_at, "outcome": row.outcome,
    }

def _rp_incident_distance(db: Session, incident: RpEmergencyIncident, account_id: int) -> float:
    x, y, z = _rp_player_position(db, account_id)
    return math.sqrt((x - incident.x) ** 2 + (y - incident.y) ** 2 + (z - incident.z) ** 2)

@app.post("/rp/emergency/incidents")
def rp_create_emergency_incident(data: RpEmergencyCreateIn, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    now = int(time.time())
    active = db.scalar(select(RpEmergencyIncident).where(
        RpEmergencyIncident.caller_id == account.id,
        RpEmergencyIncident.status.in_(["open", "accepted", "enroute", "on_scene", "transporting"])
    ).order_by(RpEmergencyIncident.id.desc()))
    if active:
        raise HTTPException(409, f"An active incident already exists: {active.id}")
    recent = db.scalar(select(RpEmergencyIncident).where(
        RpEmergencyIncident.caller_id == account.id,
        RpEmergencyIncident.created_at > now - 15
    ).order_by(RpEmergencyIncident.id.desc()))
    if recent:
        raise HTTPException(429, "Please wait before creating another emergency call")
    x, y, z = _rp_player_position(db, account.id)
    row = RpEmergencyIncident(
        caller_id=account.id, service=data.service, category=data.category,
        description=data.description.strip(), x=x, y=y, z=z, status="open", created_at=now
    )
    db.add(row)
    db.flush()
    db.add(RpEmergencyEvent(incident_id=row.id, actor_id=account.id, event="created", details=data.description.strip()[:300], created_at=now))
    db.commit()
    db.refresh(row)
    return {"success": True, "incident": _rp_incident_payload(row)}

@app.get("/rp/emergency/incidents")
def rp_list_emergency_incidents(service: str, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    if service not in _RP_EMERGENCY_FACTIONS:
        raise HTTPException(400, "Unsupported emergency service")
    _rp_emergency_responder(account, db, service)
    rows = db.scalars(select(RpEmergencyIncident).where(
        RpEmergencyIncident.service == service,
        RpEmergencyIncident.status.in_(["open", "accepted", "enroute", "on_scene", "transporting"])
    ).order_by(RpEmergencyIncident.created_at.asc()).limit(100)).all()
    return {"service": service, "incidents": [_rp_incident_payload(row) for row in rows]}

@app.post("/rp/emergency/incidents/{incident_id}/claim")
def rp_claim_emergency_incident(incident_id: int, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    row = db.get(RpEmergencyIncident, incident_id)
    if not row:
        raise HTTPException(404, "Emergency incident not found")
    _rp_emergency_responder(account, db, row.service)
    now = int(time.time())
    claimed = db.execute(update(RpEmergencyIncident).where(
        RpEmergencyIncident.id == incident_id,
        RpEmergencyIncident.status == "open",
        RpEmergencyIncident.assigned_to.is_(None)
    ).values(assigned_to=account.id, status="accepted", accepted_at=now))
    if claimed.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "Incident is no longer available")
    row = db.get(RpEmergencyIncident, incident_id)
    db.add(RpEmergencyEvent(incident_id=row.id, actor_id=account.id, event="accepted", details="Responder accepted the call", created_at=now))
    db.commit()
    return {"success": True, "incident": _rp_incident_payload(row)}

@app.patch("/rp/emergency/incidents/{incident_id}/status")
def rp_update_emergency_status(incident_id: int, data: RpEmergencyStatusIn, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    row = db.get(RpEmergencyIncident, incident_id)
    if not row:
        raise HTTPException(404, "Emergency incident not found")
    if data.status == "cancelled":
        if row.caller_id != account.id or row.status != "open":
            raise HTTPException(403, "Only the caller can cancel an unassigned open incident")
    else:
        _rp_emergency_responder(account, db, row.service)
        if row.assigned_to != account.id:
            raise HTTPException(403, "Only the assigned responder can update this incident")
        allowed = {"accepted": "enroute", "enroute": "on_scene", "on_scene": "transporting", "transporting": "resolved"}
        if allowed.get(row.status) != data.status:
            raise HTTPException(409, "Invalid incident status transition")
        if data.status == "on_scene":
            if _rp_incident_distance(db, row, account.id) > 35.0:
                raise HTTPException(409, "Responder must be at the incident location")
        elif data.status == "transporting":
            if row.status != "on_scene" or _rp_incident_distance(db, row, account.id) > 45.0:
                raise HTTPException(409, "Responder must be at the incident before transport")
        elif data.status == "resolved":
            if row.service == "ems":
                x, y, z = _rp_player_position(db, account.id)
                hospital_distance = math.sqrt((x - 14.0) ** 2 + y ** 2 + (z + 14.0) ** 2)
                # Hospital interior is isolated below the city at y=-150.
                inside_hospital_interior = abs(x) <= 18.0 and -160.0 <= y <= -140.0 and -15.0 <= z <= 15.0
                if row.status != "transporting" or (hospital_distance > 30.0 and not inside_hospital_interior):
                    raise HTTPException(409, "EMS responder must complete patient handoff at the hospital")
            elif _rp_incident_distance(db, row, account.id) > 45.0:
                raise HTTPException(409, "Responder must be at the incident location")
    now = int(time.time())
    row.status = data.status
    if data.status == "resolved":
        row.resolved_at = now
        row.outcome = data.outcome.strip() or "Service completed"
    elif data.outcome.strip():
        row.outcome = data.outcome.strip()
    db.add(RpEmergencyEvent(incident_id=row.id, actor_id=account.id, event=data.status, details=data.outcome.strip()[:300], created_at=now))
    db.commit()
    return {"success": True, "incident": _rp_incident_payload(row)}

@app.post("/medical/supplies/issue")
def issue_ems_medical_supply(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    member = db.get(FactionMembership, account.id)
    if not member or member.faction_id != "ems" or member.rank < 1 or not member.on_duty:
        raise HTTPException(403, "Medical supplies require an on-duty EMS member")
    today = datetime.now(timezone.utc).date().isoformat()
    previous = db.scalar(select(RpMedicalSupplyIssue).where(
        RpMedicalSupplyIssue.account_id == account.id,
        RpMedicalSupplyIssue.issue_day == today
    ).with_for_update())
    if previous:
        raise HTTPException(409, "Daily medical supply allowance already issued")
    item = db.scalar(select(PlayerItem).where(
        PlayerItem.account_id == account.id,
        PlayerItem.item_id == "medical_kit"
    ).with_for_update())
    if item is None:
        item = PlayerItem(account_id=account.id, item_id="medical_kit", quantity=0)
        db.add(item)
    item.quantity += 1
    db.add(RpMedicalSupplyIssue(account_id=account.id, issue_day=today, item_id="medical_kit", created_at=int(time.time())))
    db.add(FactionActionLog(account_id=account.id, faction_id="ems", action_key="ems.medical_supply_issue", details="medical_kit;daily_allowance=1"))
    try:
        db.commit()
    except IntegrityError:
        # A concurrent request may win the unique daily-allowance constraint.
        # Roll back the item increment too, then return the same clear conflict.
        db.rollback()
        raise HTTPException(409, "Daily medical supply allowance already issued")
    return {"success": True, "item_id": "medical_kit", "quantity": item.quantity, "issue_day": today}


@app.post("/rp/emergency/incidents/{incident_id}/treat")
def rp_treat_emergency_patient(incident_id: int, data: RpMedicalCareIn, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    row = db.get(RpEmergencyIncident, incident_id)
    if not row:
        raise HTTPException(404, "Emergency incident not found")
    if row.service != "ems" or row.status != "on_scene" or row.assigned_to != account.id:
        raise HTTPException(403, "Treatment requires the assigned EMS responder to be on scene")
    member = _rp_emergency_responder(account, db, "ems")
    if data.treatment == "revive" and member.rank < 4:
        raise HTTPException(403, "Advanced resuscitation requires EMS rank 4 or higher")
    if _rp_incident_distance(db, row, account.id) > 20.0:
        raise HTTPException(409, "Medic must be within 20 metres of the patient")
    patient = db.get(MedicalState, row.caller_id)
    if not patient:
        patient = MedicalState(account_id=row.caller_id, health=100, is_down=False)
        db.add(patient)
        db.flush()
    before = int(patient.health)
    previous_treatment = db.scalar(select(RpMedicalCareLog).where(
        RpMedicalCareLog.incident_id == row.id,
        RpMedicalCareLog.patient_id == row.caller_id,
        RpMedicalCareLog.treatment == data.treatment
    ))
    if previous_treatment:
        raise HTTPException(409, "This treatment has already been recorded for this incident")
    if data.treatment == "medical_kit":
        if member.rank < 2:
            raise HTTPException(403, "Medical kit treatment requires EMS rank 2 or higher")
        item = db.scalar(select(PlayerItem).where(
            PlayerItem.account_id == account.id,
            PlayerItem.item_id == "medical_kit"
        ).with_for_update())
        if not item or item.quantity <= 0:
            raise HTTPException(409, "An issued medical kit is required")
        if patient.is_down:
            raise HTTPException(409, "Unconscious patient requires stabilization or resuscitation")
        patient.health = min(100, patient.health + 22)
        item.quantity -= 1
        if item.quantity <= 0:
            db.delete(item)
    elif data.treatment == "first_aid":
        if patient.is_down:
            raise HTTPException(409, "Unconscious patient requires stabilization or resuscitation")
        patient.health = min(100, patient.health + 20)
    elif data.treatment == "stabilize":
        if not patient.is_down:
            raise HTTPException(409, "Patient is not unconscious")
        patient.health = max(10, patient.health)
        patient.is_down = True
    elif data.treatment == "revive":
        if not patient.is_down:
            raise HTTPException(409, "Patient is not unconscious")
        patient.health = max(35, patient.health)
        patient.is_down = False
    patient.updated_at = datetime.now(timezone.utc)
    now = int(time.time())
    db.add(RpMedicalCareLog(
        incident_id=row.id, patient_id=row.caller_id, medic_id=account.id,
        treatment=data.treatment, health_before=before, health_after=int(patient.health), created_at=now
    ))
    db.add(RpEmergencyEvent(incident_id=row.id, actor_id=account.id, event="medical_treatment", details=data.treatment, created_at=now))
    db.commit()
    return {"success": True, "patient_id": row.caller_id, "treatment": data.treatment, "health_before": before, "health_after": patient.health, "is_down": patient.is_down}

@app.get("/rp/emergency/incidents/{incident_id}/history")
def rp_emergency_history(incident_id: int, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    row = db.get(RpEmergencyIncident, incident_id)
    if not row:
        raise HTTPException(404, "Emergency incident not found")
    if account.id not in (row.caller_id, row.assigned_to) and account.role not in ("owner", "administrator", "senior_admin"):
        raise HTTPException(403, "Incident history is private")
    events = db.scalars(select(RpEmergencyEvent).where(RpEmergencyEvent.incident_id == incident_id).order_by(RpEmergencyEvent.id.asc())).all()
    care = db.scalars(select(RpMedicalCareLog).where(RpMedicalCareLog.incident_id == incident_id).order_by(RpMedicalCareLog.id.asc())).all()
    return {
        "incident": _rp_incident_payload(row),
        "events": [{"event": e.event, "details": e.details, "actor_id": e.actor_id, "created_at": e.created_at} for e in events],
        "medical_care": [{"treatment": c.treatment, "patient_id": c.patient_id, "medic_id": c.medic_id, "health_before": c.health_before, "health_after": c.health_after, "created_at": c.created_at} for c in care],
    }

# V28.5 additive civic identity, driver licensing, vehicle registration and police road checks.
from app.v28_civic import register_v28
register_v28(app, engine, current_account, db_dep, Profile, WalletTransaction, FactionMembership, OwnedVehicle)

# V39: playable mechanic workshop and taxi dispatch, billing and trip records.
from app.v39_services import register_v39
register_v39(app, engine, current_account, db_dep, Profile, WalletTransaction, FactionMembership, OwnedVehicle)

# V40: one authoritative command/uniform contract for the four main factions.
from app.faction_command_v40 import register_v40
register_v40(app, {"Base": Base, "engine": engine, "FactionMembership": FactionMembership,
                   "FactionMemberUnit": FactionMemberUnit, "CharacterAppearance": CharacterAppearance,
                   "FactionActionLog": FactionActionLog, "FactionLeave": FactionLeave,
                   "V23FactionRecord": V23FactionRecord, "V23_FACTIONS": V23_FACTIONS,
                   "FACTION_FLEET": FACTION_FLEET, "current_account": current_account,
                   "db_dep": db_dep, "official_uniform_payload": official_uniform_payload})


# V41: server-scoped faction roster and rank progression read API.
from app.faction_progression_v41 import register_v41
register_v41(app, {"Account": Account, "Profile": Profile, "FactionMembership": FactionMembership,
                    "current_account": current_account, "db_dep": db_dep, "live_world": live_world,
                    "engine": engine})
from app.faction_command_v42 import register_v42
register_v42(app, {"Account": Account, "Profile": Profile, "FactionMembership": FactionMembership,
                   "FactionMemberUnit": FactionMemberUnit, "FactionActionLog": FactionActionLog,
                   "current_account": current_account, "db_dep": db_dep, "engine": engine})


# V50: city challenge registration and server-side run lifecycle.
# These modules were present and covered by backend tests but were not wired into the FastAPI app.
from app.v50_challenge_league import register_v50
register_v50(app, engine, SessionLocal, current_account, admin_account)

from app.v50_challenge_runs import register_v50_runs
register_v50_runs(app, engine, SessionLocal, current_account, Profile, live_world, _v22_money)


# V53: player-owned businesses, employee invitations and business payroll.
from app.v53_player_businesses import register_v53_businesses
register_v53_businesses(app, Base, engine, current_account, db_dep, Profile, Account, WalletTransaction)


# V52: authoritative weekly street-racing API and Gold prize ledger.
from app.v52_racing import register_v52
register_v52(app, {"Base": Base, "engine": engine, "Account": Account, "Profile": Profile,
                   "WalletTransaction": WalletTransaction, "OwnedVehicle": OwnedVehicle,
                   "PlayerState": PlayerState, "current_account": current_account,
                   "admin_account": admin_account, "db_dep": db_dep})


# V64 persistent progression: created after all legacy models are registered.
from app.v64_progression import register_v64
_v64_progression = register_v64(app, {
    "Base": Base, "engine": engine, "Account": Account, "Profile": Profile,
    "WalletTransaction": WalletTransaction, "current_account": current_account,
    "db_dep": db_dep,
})

# V65: server-authoritative four-faction recruitment, voice interview permissions and rank-one onboarding.
from app.faction_recruitment_v65 import register_v65
register_v65(app, {
    "Base": Base, "engine": engine, "Account": Account, "Profile": Profile,
    "FactionMembership": FactionMembership, "GuardPermanentExclusion": GuardPermanentExclusion,
    "CharacterAppearance": CharacterAppearance, "current_account": current_account,
    "db_dep": db_dep, "live_world": live_world,
    "livekit_access_token": livekit_access_token,
    "configured_livekit_public_url": configured_livekit_public_url,
    "official_uniform_payload": official_uniform_payload,
})


# V66: authenticated, non-faction city-wide push-to-talk voice room.
from app.world_voice_v66 import register_v66_voice
register_v66_voice(app, current_account, livekit_access_token, configured_livekit_public_url)

# V67: membership-authorized faction and gang radio channels.
from app.faction_radio_v67 import register_v67_radio
register_v67_radio(app, current_account, db_dep, FactionMembership, livekit_access_token, configured_livekit_public_url)


# V56: fixed weekly Friday 20:00 race schedule (+01:00 game clock).
from app.v56_weekly_race_schedule import register_v56_weekly_race
register_v56_weekly_race(app)

# V57: separate USD/Gold balances and admin-reviewed weekly city sprint prizes.
from app.v57_economy_and_race_prizes import register_v57_economy
register_v57_economy(app, engine, SessionLocal, current_account, admin_account, Profile, WalletTransaction)


# Ported V51/V52 and V54-V57 server-authoritative systems from the legacy foundation PR.
from app.v51_activity_board import register_v51_activity_board
register_v51_activity_board(app, engine, current_account)

from app.v52_daily_missions import register_v52_daily_missions
register_v52_daily_missions(app, Base, engine, current_account, db_dep, Profile, WalletTransaction, JobRun)

from app.v54_service_contracts import register_v54_contracts
register_v54_contracts(app, Base, engine, current_account, db_dep, Profile, Account, WalletTransaction)

from app.v55_gang_mentorship import register_v55_mentorship
register_v55_mentorship(app, Base, engine, current_account, db_dep, Profile, WalletTransaction, JobRun, JOB_CATALOG_V22)

from app.v56_faction_professions import register_v56
register_v56(app, Base, engine, current_account, db_dep, FactionMembership, FactionMemberUnit, FactionActionLog)

from app.v57_faction_fleet import register_v57_fleet
register_v57_fleet(app, Base, engine, current_account, db_dep, FactionMembership, FactionVehicleLease, FactionActionLog)
(account: Account = Depends(current_account), db: Session = Depends(db_dep), radius: float = 12.0):
    """Return privacy-minimal online players in the caller's current world room and nearby radius."""
    own_session = live_world.by_account.get(account.id)
    own_pose = live_world.last_pose.get(account.id)
    now_mono = time.monotonic()
    safe_radius = max(1.0, min(float(radius), 20.0))
    if not own_session or not own_pose or len(own_pose) < 4 or now_mono - float(own_pose[3]) > 8.0:
        raise HTTPException(409, "A fresh live-world position is required to list nearby players")
    own_room = own_session[0]
    ox, oy, oz = (float(own_pose[index]) for index in range(3))
    results = []
    for target_id, target_session in list(live_world.by_account.items()):
        if target_id == account.id or not target_session or target_session[0] != own_room:
            continue
        target_pose = live_world.last_pose.get(target_id)
        if not target_pose or len(target_pose) < 4 or now_mono - float(target_pose[3]) > 8.0:
            continue
        dx = float(target_pose[0]) - ox
        dy = float(target_pose[1]) - oy
        dz = float(target_pose[2]) - oz
        distance = math.sqrt(dx * dx + dy * dy + dz * dz)
        if distance > safe_radius:
            continue
        profile = db.get(Profile, target_id)
        if profile is None:
            continue
        membership = db.get(FactionMembership, target_id)
        results.append({
            "account_id": target_id,
            "display_name": str(profile.display_name or "Player")[:48],
            "faction_id": str(membership.faction_id if membership else "civilian"),
            "distance_m": round(distance, 1),
        })
    results.sort(key=lambda item: (item["distance_m"], item["display_name"].casefold()))
    return {"players": results, "radius_m": safe_radius, "room": str(own_room)}


@app.post("/police/restraints")
async def police_restraints(data: RestraintIn, actor: Account = Depends(current_account), db: Session = Depends(db_dep)):
    member = _require_law_enforcement(actor, db)
    target, profile = _target_profile(db, data.target_account_id)
    if target.id == actor.id:
        raise HTTPException(400, "You cannot restrain yourself")
    if profile.jail_until > int(time.time()):
        raise HTTPException(409, "Target is already in custody")
    active = db.scalar(select(Punishment).where(Punishment.target_account_id == target.id, Punishment.action == "cuff", Punishment.active == True, Punishment.expires_at > int(time.time())).order_by(Punishment.id.desc()).limit(1))
    if data.action == "cuff":
        if active:
            raise HTTPException(409, "Target is already handcuffed")
        row = Punishment(target_account_id=target.id, actor_account_id=actor.id, action="cuff", reason=f"{member.faction_id}: {data.reason}", expires_at=int(time.time()) + 1800, active=True)
        db.add(row)
    else:
        if not active:
            raise HTTPException(409, "Target is not handcuffed")
        active.active = False
        active.reason = active.reason[:220] + " | released: " + data.reason
    db.add(FactionActionLog(account_id=actor.id, faction_id=member.faction_id, action_key="custody." + data.action, target_account_id=target.id, details=data.reason))
    db.commit()
    await live_world.notify_account(target.id, {"type":"restraint_update","restrained":data.action == "cuff","actor_id":actor.id})
    return {"success":True,"target_account_id":target.id,"restrained":data.action == "cuff"}

@app.get("/police/wanted")
def police_wanted_list(actor: Account = Depends(current_account), db: Session = Depends(db_dep), limit: int = 100):
    _require_law_enforcement(actor, db)
    rows = db.scalars(select(Profile).where(Profile.wanted > 0).order_by(Profile.wanted.desc(), Profile.account_id.asc()).limit(max(1,min(limit,200)))).all()
    return [{"account_id":p.account_id,"display_name":p.display_name,"wanted_level":p.wanted,"faction":p.faction,"jail_until":p.jail_until} for p in rows]

@app.post("/police/wanted")
def police_update_wanted(data: WantedUpdateIn, actor: Account = Depends(current_account), db: Session = Depends(db_dep)):
    # Wanted-list authority is intentionally checked independently from custody
    # actions: the Guard may issue ordinary civilian wanted levels, while its
    # custody capability remains governed by the stricter detention policy.
    member = db.get(FactionMembership, actor.id)
    if not member or not member.on_duty:
        raise HTTPException(403, "Active on-duty law-enforcement membership required")
    actor_faction = str(member.faction_id or "").strip().lower()
    try:
        actor_rank = int(member.rank or 0)
    except (TypeError, ValueError):
        actor_rank = 0
    wanted_rank = {"police": 3, "republican_guard": 5}.get(actor_faction)
    if wanted_rank is None or actor_rank < wanted_rank:
        raise HTTPException(403, "Your faction rank does not grant wanted-list authority")
    target, profile = _target_profile(db, data.target_account_id)
    if target.id == actor.id:
        raise HTTPException(400, "You cannot issue a wanted status to yourself")
    actor_faction = str(member.faction_id or "").strip().lower()
    if actor_faction == "republican_guard":
        target_membership = db.get(FactionMembership, target.id)
        target_faction = str(
            target_membership.faction_id if target_membership else profile.faction
        ).strip().lower()
        # Membership is authoritative: even if the legacy Profile.faction is
        # stale ("Civilian"), an active member of any non-civilian faction is
        # protected from ordinary Guard wanted levels.
        target_is_faction_personnel = (
            target_faction in GUARD_PROTECTED_FACTIONS
            or (target_membership is not None and target_faction not in {"", "civilian", "none"})
        )
        if data.level > 0 and target_is_faction_personnel and data.level < GUARD_SERIOUS_WANTED_LEVEL:
            raise HTTPException(403, "Guard jurisdiction requires a serious offense for faction personnel")
    elif actor_faction != "police":
        raise HTTPException(403, "Police wanted-list authority required")
    previous_wanted = int(profile.wanted)
    profile.wanted = data.level
    if data.level > previous_wanted:
        _v64_progression["record_offence"](
            db, target.id, actor.id, "wanted_status", data.reason,
            max(1, min(5, data.level - previous_wanted)),
        )
    db.add(FactionActionLog(account_id=actor.id, faction_id=member.faction_id, action_key="wanted.update", target_account_id=target.id, details=f"level={data.level}; {data.reason}"))
    db.commit()
    return {"success":True,"target_account_id":target.id,"wanted_level":profile.wanted}

@app.post("/police/custody")
async def police_custody(data: CustodyIn, actor: Account = Depends(current_account), db: Session = Depends(serialized_write_db_dep)):
    member = _require_law_enforcement(actor, db)
    target, profile = _target_profile(db, data.target_account_id)
    now = int(time.time())
    if target.id == actor.id:
        raise HTTPException(400, "You cannot arrest yourself")
    cuff = db.scalar(select(Punishment).where(Punishment.target_account_id == target.id, Punishment.action == "cuff", Punishment.active == True, Punishment.expires_at > int(time.time())).order_by(Punishment.id.desc()).limit(1))
    if not cuff:
        raise HTTPException(409, "Target must be handcuffed before custody transfer")
    if profile.jail_until > now:
        raise HTTPException(409, "Target is already in custody")
    target_membership = db.get(FactionMembership, target.id)
    target_faction = target_membership.faction_id if target_membership else profile.faction.strip().lower()
    if member.faction_id == "police":
        if data.duration_minutes not in {5, 10, 20}:
            raise HTTPException(400, "Police custody duration must be 5, 10 or 20 minutes")
        if data.prison_type != "civilian":
            raise HTTPException(403, "Police custody is limited to the city detention facility")
        if target_faction in GUARD_PROTECTED_FACTIONS and profile.wanted < 1:
            raise HTTPException(403, "Faction personnel require a recorded wanted status")
        facility = "police_civilian"
        capacity = POLICE_JAIL_CAPACITY
    else:
        if target_faction in GUARD_PROTECTED_FACTIONS:
            if data.prison_type != "government":
                raise HTTPException(403, "Faction personnel must be transferred to the government prison")
            facility = "guard_government"
            capacity = GUARD_GOVERNMENT_JAIL_CAPACITY
            if profile.wanted < GUARD_SERIOUS_WANTED_LEVEL:
                raise HTTPException(403, "Guard government custody requires a serious recorded offense")
        else:
            if data.prison_type != "civilian":
                raise HTTPException(403, "Civilians must be transferred to the civilian prison")
            facility = "guard_civilian"
            capacity = GUARD_CIVILIAN_JAIL_CAPACITY
            if profile.wanted < GUARD_SERIOUS_WANTED_LEVEL:
                raise HTTPException(403, "Guard civilian custody requires a serious recorded offense")
    count = db.scalar(select(func.count(Punishment.id)).where(
        Punishment.action == "jail",
        Punishment.active == True,
        Punishment.expires_at > now,
        Punishment.reason.like(f"facility={facility};%"),
    )) or 0
    if count >= capacity:
        raise HTTPException(409, "Selected detention facility is at capacity")
    # Republican Guard custody has a strict two-hour minimum sentence.
    # Ordinary police custody keeps its own configured duration.
    if member.faction_id == "republican_guard" and data.duration_minutes < 120:
        raise HTTPException(400, "Republican Guard minimum custody is 120 minutes")
    seconds = data.duration_minutes * 60
    profile.jail_until = now + seconds
    profile.wanted = 0
    cuff.active = False
    custody = Punishment(target_account_id=target.id, actor_account_id=actor.id, action="jail", reason=f"facility={facility}; {data.reason}", expires_at=profile.jail_until, active=True)
    db.add(custody)
    db.flush()
    guard_event = None
    if member.faction_id == "republican_guard":
        guard_event = _guard_record_discipline_event(db, target.id, "guard_jail", str(custody.id), actor.id, now)
    db.add(FactionActionLog(account_id=actor.id, faction_id=member.faction_id, action_key="custody.jail", target_account_id=target.id, details=f"{facility};duration={seconds};{data.reason}"))
    cell = GUARD_CIVILIAN_CUSTODY_POSITION if facility == "guard_civilian" else GUARD_GOVERNMENT_CUSTODY_POSITION if facility == "guard_government" else POLICE_CUSTODY_POSITION
    profile.last_x, profile.last_y, profile.last_z = cell["x"], cell["y"], cell["z"]
    state = db.get(PlayerState, target.id)
    if state is None:
        db.add(PlayerState(account_id=target.id, x=cell["x"], y=cell["y"], z=cell["z"], heading=cell["heading"]))
    else:
        state.x, state.y, state.z, state.heading = cell["x"], cell["y"], cell["z"], cell["heading"]
    db.commit()
    await live_world.notify_account(target.id, {"type":"admin_teleport","x":cell["x"],"y":cell["y"],"z":cell["z"]})
    if guard_event and guard_event.get("banned"):
        await live_world.notify_account(target.id, {"type":"admin_notice","action":"ban","reason":"تجاوز حد مخالفات/توقيف الحرس الجمهوري","duration_seconds":10 * 3600})
    return {"success":True,"target_account_id":target.id,"facility":facility,"capacity":capacity,"jail_until":profile.jail_until,"position":[cell["x"],cell["y"],cell["z"]],"guard_discipline":guard_event}

@app.get("/police/custody/status")
def custody_status(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
    if not profile:
        raise HTTPException(404, "Profile not found")
    now = int(time.time())
    row = db.scalar(select(Punishment).where(Punishment.target_account_id == account.id, Punishment.action == "jail", Punishment.active == True).order_by(Punishment.id.desc()).limit(1))
    if profile.jail_until <= now:
        if row:
            row.active = False
        profile.jail_until = 0
        db.commit()
        return {"in_custody":False,"remaining_seconds":0}
    facility = "unknown"
    if row and row.reason.startswith("facility="):
        facility = row.reason.split(";",1)[0].split("=",1)[1]
    return {"in_custody":True,"facility":facility,"jail_until":profile.jail_until,"remaining_seconds":profile.jail_until-now}


@app.post("/police/fines")
async def issue_traffic_fine(data: FineCreateIn, actor: Account = Depends(current_account), db: Session = Depends(serialized_write_db_dep)):
    member = db.get(FactionMembership, actor.id)
    if member and member.faction_id == "republican_guard":
        if not member.on_duty or "guard.detain" not in faction_capabilities(member):
            raise HTTPException(403, "Republican Guard rank 5 and active duty are required to issue a fine")
        fine_reason = "الحرس الجمهوري | " + data.reason.strip()
        action_faction = "republican_guard"
    else:
        require_v23_capability(actor, db, "traffic.issue_fine", "police", allow_admin=True, unit_id="traffic")
        fine_reason = data.reason.strip()
        action_faction = "police"
    target = db.get(Account, data.target_account_id)
    if not target: raise HTTPException(404, "Player not found")
    if target.id == actor.id: raise HTTPException(400, "You cannot fine yourself")
    fine = TrafficFine(account_id=target.id, issued_by=actor.id, reason=fine_reason, amount=data.amount)
    db.add(fine)
    db.flush()
    guard_event = _guard_record_discipline_event(db, target.id, "guard_fine", str(fine.id), actor.id, int(time.time())) if action_faction == "republican_guard" else None
    db.add(FactionActionLog(account_id=actor.id, faction_id=action_faction, action_key="discipline.issue_fine", target_account_id=target.id, details=f"amount={data.amount};reason={data.reason.strip()}"))
    db.commit(); db.refresh(fine)
    if guard_event and guard_event.get("banned"):
        await live_world.notify_account(target.id, {"type":"admin_notice","action":"ban","reason":"تجاوز 5 مخالفات من الحرس الجمهوري خلال يوم واحد","duration_seconds":10 * 3600})
    return {"success": True, "fine_id": fine.id, "amount": fine.amount, "issued_by_faction": action_faction, "guard_discipline": guard_event}

@app.get("/police/fines")
def my_fines(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    rows = db.scalars(select(TrafficFine).where(TrafficFine.account_id == account.id).order_by(TrafficFine.id.desc()).limit(100)).all()
    return [{"id": r.id, "reason": r.reason, "amount": r.amount, "paid": r.paid, "created_at": r.created_at.isoformat()} for r in rows]

@app.post("/police/fines/{fine_id}/pay")
def pay_fine(fine_id: int, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    fine = db.get(TrafficFine, fine_id)
    if not fine or fine.account_id != account.id: raise HTTPException(404, "Fine not found")
    if fine.paid: raise HTTPException(409, "Fine already paid")
    profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
    if not profile or profile.cash < fine.amount: raise HTTPException(400, "Insufficient cash")
    profile.cash -= fine.amount; fine.paid = True
    db.add(WalletTransaction(account_id=account.id, amount=-fine.amount, kind="traffic_fine", reason=fine.reason))
    db.commit()
    return {"success": True, "cash": profile.cash}

@app.post("/admin/vehicles/impound")
def impound_vehicle(data: ImpoundIn, actor: Account = Depends(admin_account), db: Session = Depends(db_dep)):
    vehicle = db.get(OwnedVehicle, data.vehicle_id)
    if not vehicle: raise HTTPException(404, "Vehicle not found")
    existing = db.scalar(select(VehicleImpound).where(VehicleImpound.vehicle_id == vehicle.id, VehicleImpound.released == False))
    if existing: raise HTTPException(409, "Vehicle already impounded")
    vehicle.stored = True; vehicle.locked = True; vehicle.lease_token = None; vehicle.lease_until = 0; vehicle.last_state_at = 0
    row = VehicleImpound(vehicle_id=vehicle.id, owner_account_id=vehicle.owner_account_id, reason=data.reason, fee=data.fee)
    db.add(row); db.add(AdminAudit(actor_account_id=actor.id, target_account_id=vehicle.owner_account_id, action="vehicle_impound", reason=data.reason)); db.commit()
    return {"success": True, "impound_id": row.id, "fee": row.fee}

@app.get("/vehicles/impounded")
def my_impounded_vehicles(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    rows = db.scalars(select(VehicleImpound).where(VehicleImpound.owner_account_id == account.id, VehicleImpound.released == False)).all()
    return [{"id": r.id, "vehicle_id": r.vehicle_id, "reason": r.reason, "fee": r.fee} for r in rows]

@app.post("/vehicles/impounded/{impound_id}/release")
def release_impounded_vehicle(impound_id: int, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    row = db.get(VehicleImpound, impound_id)
    if not row or row.owner_account_id != account.id or row.released: raise HTTPException(404, "Impound record not found")
    profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
    if not profile or profile.cash < row.fee: raise HTTPException(400, "Insufficient cash")
    vehicle = db.get(OwnedVehicle, row.vehicle_id)
    profile.cash -= row.fee; row.released = True
    if vehicle: vehicle.stored = True
    db.add(WalletTransaction(account_id=account.id, amount=-row.fee, kind="impound_release", reason="Vehicle impound release"))
    db.commit()
    return {"success": True, "cash": profile.cash}


# V15: expanded staff player directory and controlled teleport action.
@app.get("/admin/players")
def admin_players(search: str = "", limit: int = 50, actor: Account = Depends(admin_account), db: Session = Depends(db_dep)):
    safe_limit = max(1, min(limit, 100))
    query = select(Account).order_by(Account.id.desc())
    if search.strip():
        term = "%" + search.strip().lower()[:64] + "%"
        query = query.where(or_(Account.email.ilike(term), Account.id.in_(select(Profile.account_id).where(Profile.display_name.ilike(term)))))
    accounts = db.scalars(query.limit(safe_limit)).all()
    result = []
    for item in accounts:
        profile = db.scalar(select(Profile).where(Profile.account_id == item.id))
        result.append({"account_id":item.id,"email":item.email,"role":item.role,
            "display_name":profile.display_name if profile else "",
            "level":profile.level if profile else 0,"faction":profile.faction if profile else "",
            "job":profile.job if profile else "","wanted":profile.wanted if profile else 0,
            "online":live_world.is_online(item.id)})
    return result

@app.get("/admin/players/{target_account_id}")
def admin_player_detail(target_account_id: int, actor: Account = Depends(admin_account), db: Session = Depends(db_dep)):
    target = db.get(Account, target_account_id)
    if not target: raise HTTPException(404, "Player not found")
    profile = db.scalar(select(Profile).where(Profile.account_id == target.id))
    state = db.get(PlayerState, target.id)
    punishments = db.scalars(select(Punishment).where(Punishment.target_account_id == target.id).order_by(Punishment.id.desc()).limit(20)).all()
    return {"account_id":target.id,"email":target.email,"role":target.role,
        "profile":{"display_name":profile.display_name,"level":profile.level,"xp":profile.xp,"cash":profile.cash,"bank":profile.bank,"faction":profile.faction,"job":profile.job,"wanted":profile.wanted,"jail_until":profile.jail_until} if profile else None,
        "online":live_world.is_online(target.id),
        "last_position":{"x":state.x,"y":state.y,"z":state.z,"heading":state.heading} if state else None,
        "recent_punishments":[{"action":p.action,"reason":p.reason,"active":p.active,"expires_at":p.expires_at} for p in punishments]}

@app.post("/admin/players/teleport")
async def admin_teleport(data: AdminTeleportIn, actor: Account = Depends(admin_account), db: Session = Depends(db_dep)):
    target = db.get(Account, data.target_account_id)
    if not target: raise HTTPException(404, "Player not found")
    state = db.get(PlayerState, target.id)
    if state is None:
        state = PlayerState(account_id=target.id,x=data.x,y=data.y,z=data.z)
        db.add(state)
    else:
        state.x,state.y,state.z=data.x,data.y,data.z
    profile = db.scalar(select(Profile).where(Profile.account_id == target.id))
    if profile: profile.last_x,profile.last_y,profile.last_z=data.x,data.y,data.z
    db.add(AdminAudit(actor_account_id=actor.id,target_account_id=target.id,action="teleport",reason="Admin teleport to configured coordinates"))
    db.commit()
    await live_world.notify_account(target.id,{"type":"admin_teleport","x":data.x,"y":data.y,"z":data.z})
    return {"success":True,"target_account_id":target.id,"online":live_world.is_online(target.id),"position":[data.x,data.y,data.z]}

# V15: persistent phone inbox, crafting, achievements and player-to-player market.
PHONE_MESSAGE_COOLDOWN_SECONDS = 3

@app.post("/phone/messages")
def phone_send(data: PhoneMessageIn, account: Account = Depends(current_account), db: Session = Depends(serialized_write_db_dep)):
    body = data.message.strip()
    if not body:
        raise HTTPException(400, "Message cannot be empty")
    recipient = db.scalar(select(Account).where(Account.id == data.recipient_account_id))
    if data.recipient_account_id == account.id or not recipient or recipient.server_id != account.server_id:
        raise HTTPException(404, "Recipient not found")
    sender_profile = db.scalar(select(Profile).where(Profile.account_id == account.id).with_for_update())
    if not sender_profile:
        raise HTTPException(404, "Sender profile not found")
    now = datetime.now(timezone.utc)
    recent = db.scalar(select(PhoneMessage).where(PhoneMessage.sender_id == account.id).order_by(PhoneMessage.id.desc()).limit(1))
    if recent and (now - recent.created_at.replace(tzinfo=timezone.utc)).total_seconds() < PHONE_MESSAGE_COOLDOWN_SECONDS:
        raise HTTPException(429, "Please wait before sending another message")
    row = PhoneMessage(sender_id=account.id, recipient_id=data.recipient_account_id, body=body)
    db.add(row); db.commit(); db.refresh(row)
    return {"success": True, "message_id": row.id, "created_at": row.created_at.isoformat()}

@app.get("/phone/messages")
def phone_inbox(unread_only: bool = False, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    query = select(PhoneMessage).where((PhoneMessage.sender_id == account.id) | (PhoneMessage.recipient_id == account.id))
    if unread_only: query = query.where(PhoneMessage.recipient_id == account.id, PhoneMessage.read_at.is_(None))
    rows = db.scalars(query.order_by(PhoneMessage.id.desc()).limit(100)).all()
    return [{"id":r.id,"sender_id":r.sender_id,"recipient_id":r.recipient_id,"message":r.body,"read":r.read_at is not None,"created_at":r.created_at.isoformat()} for r in reversed(rows)]

@app.post("/phone/messages/{message_id}/read")
def phone_mark_read(message_id: int, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    row = db.get(PhoneMessage, message_id)
    if not row or row.recipient_id != account.id: raise HTTPException(404, "Message not found")
    if row.read_at is None: row.read_at = datetime.now(timezone.utc); db.commit()
    return {"success": True, "read": True}

CRAFT_RECIPES = {
    "basic_medkit": {"requires": {"bandage": 2, "water": 1}, "gives": {"medkit": 1}, "label": "حقيبة إسعاف بسيطة"},
    "repair_kit": {"requires": {"metal_scrap": 3, "toolbox": 1}, "gives": {"repair_kit": 1}, "label": "عدة إصلاح"},
    "sandwich": {"requires": {"bread": 1, "water": 1}, "gives": {"sandwich": 2}, "label": "شطيرتان"},
}

@app.get("/crafting/recipes")
def crafting_recipes(account: Account = Depends(current_account)):
    return [{"recipe_id":k,"name":v["label"],"requires":v["requires"],"gives":v["gives"]} for k,v in CRAFT_RECIPES.items()]

@app.post("/crafting/craft")
def crafting_craft(data: CraftIn, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    recipe = CRAFT_RECIPES.get(data.recipe_id)
    if not recipe: raise HTTPException(404, "Recipe not found")
    rows = {r.item_id:r for r in db.scalars(select(PlayerItem).where(PlayerItem.account_id == account.id)).all()}
    for item_id, needed in recipe["requires"].items():
        if not rows.get(item_id) or rows[item_id].quantity < needed * data.quantity:
            raise HTTPException(400, "Missing crafting materials: " + item_id)
    for item_id, needed in recipe["requires"].items():
        rows[item_id].quantity -= needed * data.quantity
        if rows[item_id].quantity == 0: db.delete(rows[item_id])
    for item_id, amount in recipe["gives"].items():
        output = rows.get(item_id)
        if output: output.quantity += amount * data.quantity
        else: db.add(PlayerItem(account_id=account.id,item_id=item_id,quantity=amount*data.quantity))
    db.commit()
    return {"success":True,"crafted":recipe["gives"],"quantity":data.quantity}

ACHIEVEMENT_CATALOG = {
    "first_job": (250, 50, "أول وظيفة"),
    "social_butterfly": (500, 100, "تكوين صداقات"),
    "first_property": (1500, 250, "أول عقار"),
    "first_vehicle": (1000, 150, "أول مركبة"),
    "law_abiding": (300, 75, "مواطن ملتزم"),
    "veteran_10": (2500, 500, "مخضرم المستوى 10"),
}

@app.get("/progression/achievements")
def progression_achievements(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    unlocked = {r.achievement_key:r for r in db.scalars(select(Achievement).where(Achievement.account_id == account.id)).all()}
    return [{"key":k,"name":v[2],"reward_cash":v[0],"reward_xp":v[1],"unlocked":k in unlocked,"unlocked_at":unlocked[k].unlocked_at.isoformat() if k in unlocked else None} for k,v in ACHIEVEMENT_CATALOG.items()]

@app.post("/progression/achievements/{achievement_key}/claim")
def progression_claim(achievement_key: str, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    reward = ACHIEVEMENT_CATALOG.get(achievement_key)
    if not reward: raise HTTPException(404, "Achievement not found")
    if db.scalar(select(Achievement).where(Achievement.account_id == account.id, Achievement.achievement_key == achievement_key)):
        raise HTTPException(409, "Achievement already claimed")
    profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
    if not profile: raise HTTPException(404, "Profile missing")
    eligible = {
        "first_job": db.scalar(select(JobRun).where(JobRun.account_id == account.id, JobRun.status == "completed")) is not None,
        "social_butterfly": db.scalar(select(Friendship).where(((Friendship.requester_id == account.id) | (Friendship.addressee_id == account.id)), Friendship.status == "accepted")) is not None,
        "first_property": db.scalar(select(OwnedProperty).where(OwnedProperty.owner_account_id == account.id)) is not None,
        "first_vehicle": db.scalar(select(OwnedVehicle).where(OwnedVehicle.owner_account_id == account.id)) is not None,
        "law_abiding": profile.wanted == 0,
        "veteran_10": profile.level >= 10,
    }
    if not eligible[achievement_key]: raise HTTPException(400, "Achievement requirements not met")
    cash, xp, _ = reward
    profile.cash += cash; profile.xp += xp
    while profile.xp >= profile.level * 1000:
        profile.xp -= profile.level * 1000; profile.level += 1
    db.add(Achievement(account_id=account.id,achievement_key=achievement_key,reward_cash=cash,reward_xp=xp))
    db.add(WalletTransaction(account_id=account.id,amount=cash,kind="achievement",reason=achievement_key))
    db.commit()
    return {"success":True,"cash_reward":cash,"xp_reward":xp,"level":profile.level,"xp":profile.xp}

@app.post("/market/trades")
def market_create(data: TradeCreateIn, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    item = db.scalar(select(PlayerItem).where(PlayerItem.account_id == account.id, PlayerItem.item_id == data.item_id))
    if not item or item.quantity < data.quantity: raise HTTPException(400, "Insufficient item quantity")
    item.quantity -= data.quantity
    if item.quantity == 0: db.delete(item)
    listing = TradeListing(seller_id=account.id,item_id=data.item_id,quantity=data.quantity,price=data.price)
    db.add(listing); db.commit(); db.refresh(listing)
    return {"success":True,"listing_id":listing.id,"status":listing.status}

@app.get("/market/trades")
def market_list(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    rows = db.scalars(select(TradeListing).where(TradeListing.status == "active").order_by(TradeListing.id.desc()).limit(100)).all()
    return [{"id":r.id,"seller_id":r.seller_id,"item_id":r.item_id,"quantity":r.quantity,"price":r.price,"created_at":r.created_at.isoformat()} for r in rows]

@app.post("/market/trades/{listing_id}/buy")
def market_buy(listing_id: int, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    listing = db.scalar(select(TradeListing).where(TradeListing.id == listing_id).with_for_update())
    if not listing or listing.status != "active": raise HTTPException(404, "Active listing not found")
    if listing.seller_id == account.id: raise HTTPException(400, "Cannot buy your own listing")
    buyer = db.scalar(select(Profile).where(Profile.account_id == account.id).with_for_update())
    seller = db.scalar(select(Profile).where(Profile.account_id == listing.seller_id).with_for_update())
    if not buyer or not seller or buyer.bank < listing.price: raise HTTPException(400, "Insufficient bank balance")
    buyer.bank -= listing.price; seller.bank += listing.price; listing.status = "sold"; listing.buyer_id = account.id
    item = db.scalar(select(PlayerItem).where(PlayerItem.account_id == account.id, PlayerItem.item_id == listing.item_id))
    if item: item.quantity += listing.quantity
    else: db.add(PlayerItem(account_id=account.id,item_id=listing.item_id,quantity=listing.quantity))
    db.add(WalletTransaction(account_id=account.id,amount=-listing.price,kind="market_purchase",reason=f"listing:{listing.id}"))
    db.add(WalletTransaction(account_id=listing.seller_id,amount=listing.price,kind="market_sale",reason=f"listing:{listing.id}"))
    db.commit()
    return {"success":True,"listing_id":listing.id,"bank_balance":buyer.bank,"item_id":listing.item_id,"quantity":listing.quantity}

@app.post("/market/trades/{listing_id}/cancel")
def market_cancel(listing_id: int, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    listing = db.get(TradeListing, listing_id)
    if not listing or listing.seller_id != account.id or listing.status != "active": raise HTTPException(404, "Active listing not found")
    listing.status = "cancelled"
    item = db.scalar(select(PlayerItem).where(PlayerItem.account_id == account.id, PlayerItem.item_id == listing.item_id))
    if item: item.quantity += listing.quantity
    else: db.add(PlayerItem(account_id=account.id,item_id=listing.item_id,quantity=listing.quantity))
    db.commit()
    return {"success":True,"returned_item":listing.item_id,"quantity":listing.quantity}


# V18: server-side zone policy. Coordinates are read from persisted player states, never from this request.
def _zone_for_position(db: Session, state: Optional[PlayerState]):
    if state is None:
        return None
    zones = db.scalars(select(WorldZone).where(WorldZone.active == True).order_by(WorldZone.radius.asc())).all()
    for zone in zones:
        dx = state.x - zone.center_x
        dy = state.y - zone.center_y
        dz = state.z - zone.center_z
        if dx*dx + dy*dy + dz*dz <= zone.radius*zone.radius:
            return zone
    return None

@app.post("/admin/world-zones")
def admin_create_world_zone(data: WorldZoneIn, actor: Account = Depends(admin_account), db: Session = Depends(db_dep)):
    if db.scalar(select(WorldZone).where(WorldZone.zone_key == data.zone_key)):
        raise HTTPException(409, "Zone key already exists")
    zone = WorldZone(zone_key=data.zone_key, display_name=data.display_name.strip(), zone_type=data.zone_type,
                     center_x=data.x, center_y=data.y, center_z=data.z, radius=data.radius,
                     active=data.active, created_by=actor.id)
    db.add(zone); db.flush()
    db.add(AdminAudit(actor_account_id=actor.id, target_account_id=None, action="zone_create", reason=f"{zone.zone_key}:{zone.zone_type}", duration_seconds=0))
    db.commit(); db.refresh(zone)
    return {"success":True,"zone":_zone_payload(zone)}

def _zone_payload(zone: WorldZone):
    return {"id":zone.id,"zone_key":zone.zone_key,"display_name":zone.display_name,"zone_type":zone.zone_type,
            "center":[zone.center_x,zone.center_y,zone.center_z],"radius":zone.radius,"active":zone.active}

@app.get("/world-zones")
def list_world_zones(db: Session = Depends(db_dep)):
    rows = db.scalars(select(WorldZone).where(WorldZone.active == True).order_by(WorldZone.id)).all()
    return {"zones":[_zone_payload(z) for z in rows],"policy":{"safe":"لا يسمح بالاعتداء","public":"منطقة عامة؛ لا يسمح بالاعتداء","red":"منطقة خطرة؛ يسمح بالقتال وفق قواعد اللعبة"}}

@app.patch("/admin/world-zones/{zone_id}")
def admin_update_world_zone(zone_id: int, data: WorldZoneIn, actor: Account = Depends(admin_account), db: Session = Depends(db_dep)):
    zone = db.get(WorldZone, zone_id)
    if not zone: raise HTTPException(404, "Zone not found")
    duplicate = db.scalar(select(WorldZone).where(WorldZone.zone_key == data.zone_key, WorldZone.id != zone_id))
    if duplicate: raise HTTPException(409, "Zone key already exists")
    zone.zone_key=data.zone_key; zone.display_name=data.display_name.strip(); zone.zone_type=data.zone_type
    zone.center_x=data.x; zone.center_y=data.y; zone.center_z=data.z; zone.radius=data.radius; zone.active=data.active
    db.add(AdminAudit(actor_account_id=actor.id, target_account_id=None, action="zone_update", reason=f"{zone.zone_key}:{zone.zone_type}:active={zone.active}", duration_seconds=0))
    db.commit(); db.refresh(zone)
    return {"success":True,"zone":_zone_payload(zone)}

@app.get("/world-zones/me")
def my_world_zone(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    state = db.get(PlayerState, account.id)
    zone = _zone_for_position(db, state)
    return {"inside_zone":zone is not None,"zone":_zone_payload(zone) if zone else None,
            "combat_allowed":bool(zone and zone.zone_type == "red"),"position_source":"server_saved_player_state"}

@app.post("/combat/authorize")
def authorize_pvp(data: CombatAuthorizeIn, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    if data.target_account_id == account.id: raise HTTPException(400, "Cannot target yourself")
    if not db.get(Account, data.target_account_id): raise HTTPException(404, "Target player not found")
    attacker_state = db.get(PlayerState, account.id)
    target_state = db.get(PlayerState, data.target_account_id)
    attacker_zone = _zone_for_position(db, attacker_state)
    target_zone = _zone_for_position(db, target_state)
    allowed = bool(attacker_zone and target_zone and attacker_zone.id == target_zone.id and attacker_zone.zone_type == "red")
    reason = "both_players_inside_same_active_red_zone" if allowed else "pvp_requires_both_players_inside_same_red_zone"
    db.add(ZoneSecurityLog(actor_account_id=account.id,target_account_id=data.target_account_id,
                           zone_id=attacker_zone.id if attacker_zone else None,action=data.action,
                           decision="allowed" if allowed else "blocked",reason=reason))
    db.commit()
    if not allowed: raise HTTPException(403, "القتال مسموح فقط عندما يكون اللاعبان داخل نفس المنطقة الحمراء")
    return {"authorized":True,"zone":_zone_payload(attacker_zone),"logged":True}

@app.get("/admin/world-zones/security-log")
def admin_zone_security_log(limit: int = 100, actor: Account = Depends(admin_account), db: Session = Depends(db_dep)):
    rows = db.scalars(select(ZoneSecurityLog).order_by(ZoneSecurityLog.id.desc()).limit(max(1,min(limit,500)))).all()
    return [{"id":r.id,"actor":r.actor_account_id,"target":r.target_account_id,"zone_id":r.zone_id,
             "action":r.action,"decision":r.decision,"reason":r.reason,"created_at":r.created_at.isoformat()} for r in rows]
# V22 cumulative economy, civic jobs, property rentals, businesses, and auditable money.
import uuid
from sqlalchemy import event

JOB_CATALOG_V22 = {
 "taxi_driver":("سائق أجرة","موقف سيارات الأجرة","مطار ← وسط المدينة",95,185,1,["استلام راكب","توصيل الراكب"]),
 "bus_driver":("سائق حافلة","محطة الحافلات المركزية","المحطة ← الجامعة ← الميناء",130,240,1,["مرّ بالمحطة الجامعية","أكمل الجولة"]),
 "delivery_driver":("توصيل الطلبات","مركز التوصيل","المتجر ← الحي السكني",90,190,1,["استلم الطرد","سلّم الطرد"]),
 "trucker":("نقل البضائع","مستودع الميناء","الميناء ← المنطقة الصناعية",180,340,2,["حمّل الشحنة","سلّم الشحنة"]),
 "mechanic":("ميكانيكي","ورشة المدينة","الورشة ← موقع المركبة المعطلة",150,280,2,["افحص المركبة","أكمل الإصلاح"]),
 "medic":("مسعف","المستشفى المركزي","المستشفى ← نقطة البلاغ",160,300,2,["استلم نداء الإسعاف","أكمل الاستجابة"]),
 "cleaner":("عامل نظافة","مستودع البلدية","ساحة البلدية ← الحديقة العامة",75,145,1,["نظّف الموقع الأول","نظّف الموقع الثاني"]),
 "farmer":("مزارع","مزارع الوادي","الحقل ← سوق المزارعين",100,205,1,["احصد المحصول","ورّد المحصول"]),
 "miner":("عامل مناجم","منجم التلال","المنجم ← مصنع الصهر",155,310,2,["استخرج الخام","ورّد الخام"]),
 "builder":("عامل بناء","مكتب المقاولات","موقع البناء ← مستودع المواد",145,290,2,["استلم المواد","أنجز مرحلة البناء"]),
 "government":("موظف حكومي","مبنى البلدية","البلدية ← مكتب الخدمات",170,320,3,["استقبل معاملة","أنجز المعاملة"]),
 "pilot":("طيار مدني","مطار المدينة","المطار ← مطار الساحل",280,520,4,["أكمل فحص ما قبل الرحلة","أكمل مسار الرحلة"]),
 "courier_bike":("مندوب دراجة","سوق المدينة","السوق ← الحي القديم",80,170,1,["استلم الطلب","سلّم الطلب"]),
 "security":("حارس أمن","مركز الأمن الخاص","المركز ← نقطة الحراسة",130,250,2,["استلم الموقع","أكمل الدورية"]),
 "street_racer":("متسابق سيارات","حلبة سباقات المدينة","منطقة الفحص الفني ← بوابة الانطلاق ← نقاط المسار ← خط النهاية",140,320,2,["اجتياز فحص المركبة والسلامة","الانطلاق بعد إشارة السباق","اجتياز نقاط المسار بالترتيب","عبور خط النهاية وتسجيل الزمن"]),
}

# Server-owned GPS checkpoints for every civilian job. Street racing is handled
# by the dedicated weekly race system, never by generic job progress.
JOB_STAGE_WAYPOINTS_V22 = {
    "taxi_driver": [
        {"name": "موقف سيارات الأجرة بالمطار", "x": 4250.0, "z": -300.0},
        {"name": "وسط المدينة — المسرح", "x": 62.0, "z": 14.0},
    ],
    "bus_driver": [
        {"name": "مأوى الحافلات وسط المدينة", "x": -82.0, "z": -18.0},
        {"name": "محطة الميناء", "x": -4050.0, "z": 600.0},
    ],
    "delivery_driver": [
        {"name": "شارع المطاعم", "x": 150.0, "z": -100.0},
        {"name": "سوق السيارات وسط المدينة", "x": -14.0, "z": -14.0},
    ],
    "trucker": [
        {"name": "مجمع الميناء", "x": -4200.0, "z": 0.0},
        {"name": "ساحة الحاويات", "x": -4050.0, "z": 600.0},
    ],
    "mechanic": [
        {"name": "معرض السيارات القياسي", "x": 112.0, "z": 30.0},
        {"name": "مزاد المركبات", "x": -120.0, "z": -20.0},
    ],
    "medic": [
        {"name": "المستشفى المركزي", "x": 0.0, "z": -1362.0},
        {"name": "عيادة الإسعاف", "x": 180.0, "z": -1362.0},
    ],
    "cleaner": [
        {"name": "ملحق البلدية", "x": 500.0, "z": -800.0},
        {"name": "حديقة السوق القديم", "x": 125.0, "z": -125.0},
    ],
    "farmer": [
        {"name": "مشتل السوق القديم", "x": 125.0, "z": -125.0},
        {"name": "مركز توريد المنتجات — شارع المطاعم", "x": 150.0, "z": -100.0},
    ],
    "miner": [
        {"name": "منطقة الجبال", "x": -2800.0, "z": -2800.0},
        {"name": "الساحة الصناعية", "x": -3300.0, "z": -3300.0},
    ],
    "builder": [
        {"name": "الساحة الصناعية", "x": -3300.0, "z": -3300.0},
        {"name": "ملحق البلدية", "x": 500.0, "z": -800.0},
    ],
    "government": [
        {"name": "ملحق البلدية", "x": 500.0, "z": -800.0},
        {"name": "مقر البرلمان", "x": 900.0, "z": -800.0},
    ],
    "pilot": [
        {"name": "حظيرة الطائرات", "x": 3900.0, "z": -300.0},
        {"name": "مبنى المطار الدولي", "x": 4250.0, "z": -300.0},
    ],
    "courier_bike": [
        {"name": "سوق السيارات وسط المدينة", "x": -14.0, "z": -14.0},
        {"name": "شارع المطاعم", "x": 150.0, "z": -100.0},
    ],
    "security": [
        {"name": "مقر الشرطة", "x": -2800.0, "z": 2800.0},
        {"name": "مقر الحرس الجمهوري", "x": 2750.0, "z": -4075.0},
    ],
}
JOB_STAGE_WAYPOINT_RADIUS_V22 = 18.0
JOB_STAGE_POSE_MAX_AGE_SECONDS_V22 = 12.0


def _v22_waypoint_payload(job_id: str, stage_index: int):
    route = JOB_STAGE_WAYPOINTS_V22.get(job_id, [])
    if stage_index < 0 or stage_index >= len(route):
        return None
    point = route[stage_index]
    return {
        "stage": stage_index + 1,
        "name": point["name"],
        "x": float(point["x"]),
        "z": float(point["z"]),
        "radius_m": JOB_STAGE_WAYPOINT_RADIUS_V22,
    }


def _v22_current_world_position(account_id: int):
    session = live_world.by_account.get(account_id)
    if not session:
        return None
    room, ws = session
    entry = live_world.rooms.get(room, {}).get(account_id)
    if not entry or entry.get("ws") is not ws:
        return None
    state = entry.get("state")
    last_pose = live_world.last_pose.get(account_id)
    if not state or not last_pose:
        return None
    age = time.monotonic() - float(last_pose[3])
    if age > JOB_STAGE_POSE_MAX_AGE_SECONDS_V22:
        return None
    return {"x": float(state.get("x", 0.0)), "z": float(state.get("z", 0.0)), "age": age}


class V22EconomyAudit(Base):
    __tablename__="v22_economy_audit"
    id: Mapped[int]=mapped_column(Integer,primary_key=True)
    reference: Mapped[str]=mapped_column(String(64),unique=True,index=True)
    account_id: Mapped[int]=mapped_column(ForeignKey("accounts.id"),index=True)
    actor_account_id: Mapped[Optional[int]]=mapped_column(Integer,nullable=True)
    currency: Mapped[str]=mapped_column(String(8))
    pocket: Mapped[str]=mapped_column(String(12))
    delta: Mapped[int]=mapped_column(Integer)
    before_balance: Mapped[int]=mapped_column(Integer)
    after_balance: Mapped[int]=mapped_column(Integer)
    kind: Mapped[str]=mapped_column(String(32),index=True)
    memo: Mapped[str]=mapped_column(String(180))
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
class V22JobProgress(Base):
    __tablename__="v22_job_progress"
    id: Mapped[int]=mapped_column(Integer,primary_key=True)
    run_id: Mapped[int]=mapped_column(ForeignKey("job_runs.id"),index=True)
    stage: Mapped[str]=mapped_column(String(40))
    reference: Mapped[str]=mapped_column(String(64),unique=True)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
class V22Rental(Base):
    __tablename__="v22_rentals"
    id: Mapped[int]=mapped_column(Integer,primary_key=True)
    property_id: Mapped[int]=mapped_column(ForeignKey("owned_properties.id"),index=True)
    landlord_id: Mapped[int]=mapped_column(ForeignKey("accounts.id"),index=True)
    tenant_id: Mapped[int]=mapped_column(ForeignKey("accounts.id"),index=True)
    weekly_rent: Mapped[int]=mapped_column(Integer)
    expires_at: Mapped[int]=mapped_column(Integer)
    status: Mapped[str]=mapped_column(String(16),default="active",index=True)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
class V22BusinessEmployee(Base):
    __tablename__="v22_business_employees"
    id: Mapped[int]=mapped_column(Integer,primary_key=True)
    business_id: Mapped[int]=mapped_column(ForeignKey("business_ownership.id"),index=True)
    account_id: Mapped[int]=mapped_column(ForeignKey("accounts.id"),index=True)
    role: Mapped[str]=mapped_column(String(24),default="staff")
    salary: Mapped[int]=mapped_column(Integer,default=0)
    active: Mapped[bool]=mapped_column(default=True)
    __table_args__=(UniqueConstraint("business_id","account_id",name="uq_v22_business_employee"),)
class V22BusinessStock(Base):
    __tablename__="v22_business_stock"
    id: Mapped[int]=mapped_column(Integer,primary_key=True)
    business_id: Mapped[int]=mapped_column(ForeignKey("business_ownership.id"),index=True)
    item_id: Mapped[str]=mapped_column(String(40))
    quantity: Mapped[int]=mapped_column(Integer,default=0)
    __table_args__=(UniqueConstraint("business_id","item_id",name="uq_v22_business_stock"),)
class V22Invoice(Base):
    __tablename__="v22_invoices"
    id: Mapped[int]=mapped_column(Integer,primary_key=True)
    issuer_id: Mapped[int]=mapped_column(ForeignKey("accounts.id"),index=True)
    payer_id: Mapped[int]=mapped_column(ForeignKey("accounts.id"),index=True)
    business_id: Mapped[Optional[int]]=mapped_column(ForeignKey("business_ownership.id"),nullable=True)
    amount: Mapped[int]=mapped_column(Integer)
    memo: Mapped[str]=mapped_column(String(160))
    status: Mapped[str]=mapped_column(String(16),default="open",index=True)
    due_at: Mapped[int]=mapped_column(Integer)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
class V22Input(BaseModel):
    idempotency_key: str=Field(min_length=12,max_length=64)
class V22TransferIn(V22Input): recipient_account_id:int=Field(gt=0); amount:int=Field(gt=0,le=1000000); from_pocket:str=Field(default="bank",pattern="^(cash|bank)$"); to_pocket:str=Field(default="bank",pattern="^(cash|bank)$"); memo:str=Field(default="تحويل لاعب",max_length=120)
class V22JobStartIn(BaseModel): job_id:str=Field(min_length=2,max_length=32)
class V22JobProgressIn(V22Input): run_id:int=Field(gt=0); stage:str=Field(min_length=1,max_length=40)
class V22RentIn(V22Input): tenant_id:int=Field(gt=0); weekly_rent:int=Field(gt=50,le=50000)
class V22InvoiceIn(BaseModel): payer_id:int=Field(gt=0); amount:int=Field(gt=1,le=500000); memo:str=Field(min_length=2,max_length=160)
class V22HireIn(BaseModel): account_id:int=Field(gt=0); salary:int=Field(ge=50,le=50000); role:str=Field(default="staff",pattern="^(staff|manager)$")
class V22StockIn(BaseModel): item_id:str=Field(min_length=2,max_length=40); quantity:int=Field(gt=0,le=10000)
class V22TradeIn(BaseModel): recipient_account_id:int=Field(gt=0); amount:int=Field(gt=0,le=1000000)

# Global ORM guard: every persisted cash/bank mutation, including older V21 codepaths,
# receives immutable before/after evidence in the same database transaction.
@event.listens_for(Session,"before_flush")
def _v22_audit_profile_balance_changes(session, flush_context, instances):
    if session.info.get("v22_auditing"): return
    session.info["v22_auditing"]=True
    try:
        for obj in list(session.dirty):
            if not isinstance(obj,Profile): continue
            for pocket in ("cash","bank"):
                hist=__import__("sqlalchemy").inspect(obj).attrs[pocket].history
                if hist.has_changes() and hist.deleted and hist.added:
                    before,after=int(hist.deleted[0]),int(hist.added[0])
                    if before!=after:
                        if after < 0 or after > 2_000_000_000:
                            raise HTTPException(409,"Balance mutation rejected by V22 wallet bounds")
                        session.add(V22EconomyAudit(reference="V22-"+uuid.uuid4().hex,account_id=obj.account_id,actor_account_id=session.info.get("actor_account_id"),currency="USD",pocket=pocket,delta=after-before,before_balance=before,after_balance=after,kind="balance_mutation",memo="تسجيل تلقائي لتغيير رصيد"))
    finally: session.info.pop("v22_auditing",None)

def _v22_money(session, profile, pocket, delta, kind, memo, actor_id=None):
    if pocket not in ("cash","bank") or not isinstance(delta,int) or delta==0: raise HTTPException(400,"Invalid monetary posting")
    before=int(getattr(profile,pocket)); after=before+delta
    if after<0 or after>2_000_000_000: raise HTTPException(400,"Insufficient funds or wallet cap exceeded")
    setattr(profile,pocket,after)
    session.add(V22EconomyAudit(reference="V22-"+uuid.uuid4().hex,account_id=profile.account_id,actor_account_id=actor_id,currency="USD",pocket=pocket,delta=delta,before_balance=before,after_balance=after,kind=kind,memo=memo[:180]))
    return after

def _v22_profile(db, account_id):
    return db.scalar(select(Profile).where(Profile.account_id==account_id).with_for_update())

@app.get("/v22/economy/account")
def v22_account(account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    p=_v22_profile(db,account.id)
    return {"cash":p.cash,"bank":p.bank,"currency":"USD","tax_rate":0.05,"transaction_policy":"all_profile_balance_changes_audited"}
@app.get("/v22/economy/ledger")
def v22_ledger(limit:int=100,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    rows=db.scalars(select(V22EconomyAudit).where(V22EconomyAudit.account_id==account.id).order_by(V22EconomyAudit.id.desc()).limit(max(1,min(limit,200)))).all()
    return [dict(reference=r.reference,currency=("USD" if r.currency in ("WCR","USD") else r.currency),pocket=r.pocket,delta=r.delta,before=r.before_balance,after=r.after_balance,kind=r.kind,memo=r.memo,created_at=r.created_at.isoformat()) for r in rows]
@app.post("/v22/economy/transfer")
def v22_transfer(data:V22TransferIn,account:Account=Depends(current_account),db:Session=Depends(serialized_write_db_dep)):
    # Idempotency is enforced by the audit reference, and both sides commit together.
    ref="V22-XFER-"+data.idempotency_key
    request_fingerprint=f"to:{data.recipient_account_id}|amount:{data.amount}|from:{data.from_pocket}|to:{data.to_pocket}|memo:{data.memo}"
    existing=db.scalar(select(V22EconomyAudit).where(V22EconomyAudit.reference==ref))
    if existing:
        if existing.actor_account_id!=account.id or existing.memo!=request_fingerprint:
            raise HTTPException(409,"Idempotency key already used for a different transfer")
        return {"success":True,"reference":ref,"duplicate":True}
    if account.id==data.recipient_account_id: raise HTTPException(400,"Cannot transfer to yourself")
    recipient_account = db.scalar(select(Account).where(Account.id == data.recipient_account_id))
    if not recipient_account or recipient_account.server_id != account.server_id:
        raise HTTPException(404, "Recipient profile not found on this server")
    payer=_v22_profile(db,account.id); payee=_v22_profile(db,data.recipient_account_id)
    if not payer or not payee: raise HTTPException(404,"Account profile not found")
    if data.amount>50000: raise HTTPException(400,"Per-transfer anti-inflation limit is 50000")
    _v22_money(db,payer,data.from_pocket,-data.amount,"player_transfer",data.memo,account.id)
    _v22_money(db,payee,data.to_pocket,data.amount,"player_transfer",data.memo,account.id)
    db.add(V22EconomyAudit(reference=ref,account_id=account.id,actor_account_id=account.id,currency="USD",pocket="bank",delta=0,before_balance=payer.bank,after_balance=payer.bank,kind="transfer_reference",memo=request_fingerprint))
    db.commit(); return {"success":True,"reference":ref,"amount":data.amount,"tax":0}
@app.get("/v22/jobs")
def v22_jobs():
    return [{"id":k,"name":v[0],"location":v[1],"route":v[2],"pay_min":v[3],"pay_max":v[4],"min_level":v[5],"stages":v[6],"progression":"rank increases every 10 completed tasks; +3% pay per rank capped at 30%"} for k,v in JOB_CATALOG_V22.items()]
@app.get("/v22/jobs/me")
def v22_my_job(account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    profile=_v22_profile(db,account.id)
    # Retire legacy fishing jobs without leaving players locked in an active run.
    legacy_runs=db.scalars(select(JobRun).where(JobRun.account_id==account.id,JobRun.job_id=="fisher",JobRun.status=="active")).all()
    changed=bool(legacy_runs)
    for legacy_run in legacy_runs:
        legacy_run.status="cancelled"
        legacy_run.completed_at=int(time.time())
    if profile.job == "fisher":
        profile.job = "Unemployed"
        changed=True
    if changed:
        db.commit()
    run=db.scalar(select(JobRun).where(JobRun.account_id==account.id,JobRun.status=="active"))
    active_stages=db.query(V22JobProgress).filter(V22JobProgress.run_id==run.id).count() if run else 0
    required_stages=len(JOB_CATALOG_V22.get(run.job_id,(None,None,None,0,0,0,[]))[6]) if run else 0
    now_utc = datetime.now(timezone.utc)
    day_start = int(now_utc.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
    daily_runs = db.scalars(select(JobRun).where(
        JobRun.account_id == account.id,
        JobRun.status == "completed",
        JobRun.completed_at >= day_start,
    )).all()
    total_completed = db.query(JobRun).filter(JobRun.account_id==account.id,JobRun.status=="completed").count()
    return {
        "job_id":profile.job,
        "active_run":run.id if run else None,
        "active_stages":active_stages,
        "required_stages":required_stages,
        "next_stage":active_stages+1 if run else None,
        "completed":total_completed,
        "daily_completed":len(daily_runs),
        "daily_limit":8,
        "daily_remaining":max(0, 8-len(daily_runs)),
        "daily_earnings":sum(int(item.reward or 0) for item in daily_runs),
        "career_rank":1 + total_completed // 10,
        "career_progress":total_completed % 10,
        "career_next_rank_at":10 - (total_completed % 10),
        "next_waypoint": _v22_waypoint_payload(run.job_id, active_stages) if run else None,
    }
@app.post("/v22/jobs/accept")
def v22_accept_job(data:V22JobStartIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    if data.job_id not in JOB_CATALOG_V22: raise HTTPException(404,"Unknown job")
    if data.job_id=="street_racer": raise HTTPException(409,"استخدم لوحة سباقات المدينة لاختيار سباق السيارات")
    p=_v22_profile(db,account.id); cat=JOB_CATALOG_V22[data.job_id]
    if p.level<cat[5]: raise HTTPException(403,"Character level is too low")
    # A running shift is bound to the job selected when it started. Prevent
    # switching careers mid-shift and changing the reward/stage contract.
    active_run=db.scalar(select(JobRun).where(JobRun.account_id==account.id,JobRun.status=="active"))
    if active_run:
        raise HTTPException(409,"Finish or abandon the active shift before changing jobs")
    p.job=data.job_id; db.commit(); return {"success":True,"job_id":data.job_id,"name":cat[0],"location":cat[1]}
@app.post("/v22/jobs/start")
def v22_start_job(account:Account=Depends(current_account),db:Session=Depends(serialized_write_db_dep)):
    p=_v22_profile(db,account.id); jid=p.job if p.job in JOB_CATALOG_V22 else None
    if not jid: raise HTTPException(400,"Choose an eligible V22 job first")
    if jid=="street_racer": raise HTTPException(409,"استخدم لوحة سباقات المدينة؛ لا تُحتسب مهنة السباق عبر مهام عامة")
    if db.scalar(select(JobRun).where(JobRun.account_id==account.id,JobRun.status=="active")): raise HTTPException(409,"A job run is already active")
    run=JobRun(account_id=account.id,job_id=jid,started_at=int(time.time())); db.add(run); db.commit(); db.refresh(run)
    return {"run_id":run.id,"job_id":jid,"location":JOB_CATALOG_V22[jid][1],"stages":JOB_CATALOG_V22[jid][6],"started_at":run.started_at,"first_waypoint":_v22_waypoint_payload(jid,0)}
JOB_STAGE_MIN_GAP_SECONDS = 8

@app.post("/v22/jobs/progress")
def v22_job_progress(data:V22JobProgressIn,account:Account=Depends(current_account),db:Session=Depends(serialized_write_db_dep)):
    # Lock the run while checking and appending its next stage. This prevents
    # concurrent requests from both advancing the same run at once on PostgreSQL.
    run=db.scalar(select(JobRun).where(JobRun.id==data.run_id).with_for_update())
    if not run or run.account_id!=account.id or run.status!="active": raise HTTPException(404,"Active job run not found")
    if run.job_id=="street_racer": raise HTTPException(409,"سباق السيارات لا يقبل مراحل الوظائف العامة؛ استخدم نقاط السباق المعتمدة")
    stages=JOB_CATALOG_V22.get(run.job_id,(None,None,None,0,0,0,[]))[6]
    done=db.scalars(select(V22JobProgress).where(V22JobProgress.run_id==run.id).order_by(V22JobProgress.id)).all()
    idx=len(done)
    if idx>=len(stages) or data.stage!=f"{idx+1}": raise HTTPException(409,"Submit the next server-defined stage number")
    route = JOB_STAGE_WAYPOINTS_V22.get(run.job_id, [])
    if idx >= len(route):
        raise HTTPException(409, "No server route is configured for this job stage")
    current_position = _v22_current_world_position(account.id)
    if current_position is None:
        raise HTTPException(409, detail={"message": "يجب الاتصال بالعالم وإرسال موقع حديث قبل اعتماد نقطة العمل", "reason": "fresh_world_pose_required"})
    waypoint = route[idx]
    distance = math.hypot(current_position["x"] - float(waypoint["x"]), current_position["z"] - float(waypoint["z"]))
    if distance > JOB_STAGE_WAYPOINT_RADIUS_V22:
        raise HTTPException(409, detail={"message": "أنت بعيد عن نقطة العمل المحددة على الخريطة", "distance_m": round(distance, 1), "required_radius_m": JOB_STAGE_WAYPOINT_RADIUS_V22})
    if done:
        last_stage=done[-1]
        last_created=last_stage.created_at
        if last_created.tzinfo is None:
            last_created=last_created.replace(tzinfo=timezone.utc)
        elapsed_since_stage=(datetime.now(timezone.utc)-last_created).total_seconds()
        if elapsed_since_stage<JOB_STAGE_MIN_GAP_SECONDS:
            retry_after=max(1,int(JOB_STAGE_MIN_GAP_SECONDS-elapsed_since_stage))
            raise HTTPException(429,detail={"message":"تم تسجيل المرحلة السابقة؛ انتظر قبل تسجيل المرحلة التالية","retry_after":retry_after})
    ref="V22-STAGE-"+data.idempotency_key
    if db.scalar(select(V22JobProgress).where(V22JobProgress.reference==ref)): raise HTTPException(409,"Stage already recorded")
    db.add(V22JobProgress(run_id=run.id,stage=str(idx+1),reference=ref)); db.commit()
    return {"success":True,"completed_stages":idx+1,"required_stages":len(stages),"stage_name":stages[idx],"next_waypoint":_v22_waypoint_payload(run.job_id,idx+1)}
@app.post("/v22/jobs/complete/{run_id}")
def v22_complete_job(run_id:int,account:Account=Depends(current_account),db:Session=Depends(serialized_write_db_dep)):
    run=db.scalar(select(JobRun).where(JobRun.id==run_id).with_for_update())
    if not run or run.account_id!=account.id: raise HTTPException(404,"Job run not found")
    if run.status!="active": raise HTTPException(409,"Job already completed")
    if run.job_id=="street_racer": raise HTTPException(409,"لا تُصرف مكافأة السباق عبر إكمال الوظائف العامة")
    # Serialize all paid completions for this account, not merely this run.
    # Locking only JobRun allows two different active runs to pass the daily
    # cap check concurrently and both issue a payout at the limit.
    p=_v22_profile(db,account.id)
    if not p:
        raise HTTPException(404,"Account profile not found")
    cat=JOB_CATALOG_V22.get(run.job_id)
    if not cat: raise HTTPException(400,"Unsupported legacy run")
    count=db.query(V22JobProgress).filter(V22JobProgress.run_id==run.id).count()
    if count<len(cat[6]) or int(time.time())-run.started_at<30: raise HTTPException(400,"Complete all work stages and minimum 30 seconds")
    day_start = int(datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
    daily_completed = db.query(JobRun).filter(
        JobRun.account_id == account.id,
        JobRun.status == "completed",
        JobRun.completed_at >= day_start,
    ).count()
    if daily_completed >= 8:
        raise HTTPException(429, detail={"message":"بلغت الحد اليومي لإكمال 8 ورديات مدفوعة","daily_limit":8,"retry_after_utc":"00:00"})
    completed=db.query(JobRun).filter(JobRun.account_id==account.id,JobRun.job_id==run.job_id,JobRun.status=="completed").count()
    rank=completed//10; reward=min(cat[4]*1.3,int((cat[3]+(account.id*17+run.id*13)%(cat[4]-cat[3]+1))*(1+min(.30,rank*.03))))
    _v22_money(db,p,"cash",reward,"job_salary",f"{run.job_id} run:{run.id}",account.id)
    p.xp+=max(5,reward//10); run.status="completed"; run.completed_at=int(time.time()); run.reward=reward
    db.add(WalletTransaction(account_id=account.id,amount=reward,kind="job_reward",reason=f"v22:{run.job_id}:{run.id}"))
    db.commit(); return {"success":True,"reward":reward,"cash":p.cash,"xp":p.xp,"rank":rank+1}
@app.post("/v22/jobs/abandon/{run_id}")
def v22_abandon_job(run_id:int,account:Account=Depends(current_account),db:Session=Depends(serialized_write_db_dep)):
    run=db.scalar(select(JobRun).where(JobRun.id==run_id).with_for_update())
    if not run or run.account_id!=account.id:
        raise HTTPException(404,"Job run not found")
    if run.status!="active":
        raise HTTPException(409,"Only an active shift can be abandoned")
    run.status="cancelled"
    run.completed_at=int(time.time())
    db.commit()
    return {"success":True,"run_id":run.id,"status":"cancelled","message":"تم إلغاء الوردية دون مكافأة"}

@app.post("/v22/properties/{property_id}/rent")
def v22_offer_rent(property_id:int,data:V22RentIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    prop=db.get(OwnedProperty,property_id)
    if not prop or prop.owner_account_id!=account.id: raise HTTPException(404,"Property not owned")
    if data.tenant_id==account.id or not db.get(Account,data.tenant_id): raise HTTPException(400,"Invalid tenant")
    rental=V22Rental(property_id=property_id,landlord_id=account.id,tenant_id=data.tenant_id,weekly_rent=data.weekly_rent,expires_at=int(time.time())+86400,status="pending")
    db.add(rental); db.commit(); db.refresh(rental); return {"rental_id":rental.id,"status":"pending","expires_at":rental.expires_at}
@app.post("/v22/properties/{property_id}/keys")
def v22_property_key(property_id:int,data:PropertyAccessIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    prop=db.get(OwnedProperty,property_id)
    if not prop or prop.owner_account_id!=account.id: raise HTTPException(404,"Property not owned")
    if not db.get(Account,data.account_id): raise HTTPException(404,"Player not found")
    row=db.scalar(select(PropertyAccess).where(PropertyAccess.property_id==property_id,PropertyAccess.account_id==data.account_id))
    if row: row.access_level=data.access_level
    else: db.add(PropertyAccess(property_id=property_id,account_id=data.account_id,access_level=data.access_level))
    db.commit(); return {"success":True,"account_id":data.account_id,"access_level":data.access_level}
@app.post("/v22/properties/{property_id}/sell")
def v22_sell_property(property_id:int,data:V22TradeIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    prop=db.scalar(select(OwnedProperty).where(OwnedProperty.id==property_id).with_for_update())
    buyer=_v22_profile(db,data.recipient_account_id); seller=_v22_profile(db,account.id)
    if not prop or prop.owner_account_id!=account.id: raise HTTPException(404,"Property not owned")
    if not buyer or data.recipient_account_id==account.id: raise HTTPException(404,"Buyer invalid")
    if data.amount>10000000: raise HTTPException(400,"Sale price exceeds cap")
    _v22_money(db,buyer,"bank",-data.amount,"property_sale",f"property:{property_id}",account.id)
    _v22_money(db,seller,"bank",data.amount,"property_sale",f"property:{property_id}",account.id)
    prop.owner_account_id=data.recipient_account_id; db.commit(); return {"success":True,"property_id":property_id,"new_owner":data.recipient_account_id,"price":data.amount}
@app.get("/v22/businesses/me")
def v22_businesses(account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    rows=db.scalars(select(BusinessOwnership).where(BusinessOwnership.owner_id==account.id)).all()
    return [{"id":b.id,"business_key":b.business_key,"name":b.name,"balance":b.balance,"level":b.level,"employees":db.query(V22BusinessEmployee).filter(V22BusinessEmployee.business_id==b.id,V22BusinessEmployee.active==True).count(),"stock":[{"item_id":s.item_id,"quantity":s.quantity} for s in db.scalars(select(V22BusinessStock).where(V22BusinessStock.business_id==b.id)).all()]} for b in rows]
@app.post("/v22/businesses/{business_id}/hire")
def v22_hire(business_id:int,data:V22HireIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    b=db.get(BusinessOwnership,business_id)
    if not b or b.owner_id!=account.id: raise HTTPException(404,"Business not managed")
    if data.account_id==account.id or not db.get(Account,data.account_id): raise HTTPException(400,"Invalid employee")
    row=db.scalar(select(V22BusinessEmployee).where(V22BusinessEmployee.business_id==business_id,V22BusinessEmployee.account_id==data.account_id))
    if row: row.salary=data.salary; row.role=data.role; row.active=True
    else: db.add(V22BusinessEmployee(business_id=business_id,account_id=data.account_id,salary=data.salary,role=data.role))
    db.commit(); return {"success":True,"employee_id":data.account_id,"salary":data.salary}
@app.post("/v22/businesses/{business_id}/payroll")
def v22_payroll(business_id:int,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    b=db.scalar(select(BusinessOwnership).where(BusinessOwnership.id==business_id).with_for_update())
    if not b or b.owner_id!=account.id: raise HTTPException(404,"Business not managed")
    day=datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if db.scalar(select(V22PayrollLog).where(V22PayrollLog.business_id==business_id,V22PayrollLog.day_key==day)): raise HTTPException(409,"Payroll already issued for this UTC day")
    staff=db.scalars(select(V22BusinessEmployee).where(V22BusinessEmployee.business_id==business_id,V22BusinessEmployee.active==True).with_for_update()).all()
    total=sum(e.salary for e in staff)
    if total<=0 or b.balance<total: raise HTTPException(400,"Insufficient business balance")
    b.balance-=total
    for e in staff:
        p=_v22_profile(db,e.account_id); _v22_money(db,p,"bank",e.salary,"business_payroll",f"business:{business_id}",account.id)
    db.add(V22EconomyAudit(reference="V22-BPAY-"+uuid.uuid4().hex,account_id=account.id,actor_account_id=account.id,currency="USD",pocket="business",delta=-total,before_balance=b.balance+total,after_balance=b.balance,kind="business_payroll",memo=f"business:{business_id}"))
    db.add(V22PayrollLog(business_id=business_id,day_key=day,amount=total))
    db.commit(); return {"success":True,"paid":total,"employees":len(staff),"business_balance":b.balance,"day":day}
@app.post("/v22/businesses/{business_id}/stock")
def v22_stock(business_id:int,data:V22StockIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    b=db.get(BusinessOwnership,business_id)
    if not b or b.owner_id!=account.id: raise HTTPException(404,"Business not managed")
    row=db.scalar(select(V22BusinessStock).where(V22BusinessStock.business_id==business_id,V22BusinessStock.item_id==data.item_id))
    if not row: row=V22BusinessStock(business_id=business_id,item_id=data.item_id,quantity=0); db.add(row)
    row.quantity=min(100000,row.quantity+data.quantity); db.commit(); return {"success":True,"item_id":data.item_id,"quantity":row.quantity}
@app.post("/v22/invoices")
def v22_create_invoice(data:V22InvoiceIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    if data.payer_id==account.id or not db.get(Account,data.payer_id): raise HTTPException(400,"Invalid payer")
    row=V22Invoice(issuer_id=account.id,payer_id=data.payer_id,amount=data.amount,memo=data.memo.strip(),due_at=int(time.time())+7*86400)
    db.add(row); db.commit(); db.refresh(row); return {"invoice_id":row.id,"status":row.status,"due_at":row.due_at}
@app.get("/v22/invoices")
def v22_invoices(account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    rows=db.scalars(select(V22Invoice).where(or_(V22Invoice.issuer_id==account.id,V22Invoice.payer_id==account.id)).order_by(V22Invoice.id.desc()).limit(100)).all()
    return [{"id":r.id,"issuer_id":r.issuer_id,"payer_id":r.payer_id,"amount":r.amount,"memo":r.memo,"status":r.status,"due_at":r.due_at} for r in rows]
@app.post("/v22/invoices/{invoice_id}/pay")
def v22_pay_invoice(invoice_id:int,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    row=db.scalar(select(V22Invoice).where(V22Invoice.id==invoice_id).with_for_update())
    if not row or row.payer_id!=account.id: raise HTTPException(404,"Invoice not found")
    if row.status!="open": raise HTTPException(409,"Invoice already paid or closed")
    payer=_v22_profile(db,account.id); issuer=_v22_profile(db,row.issuer_id)
    tax=(row.amount*5)//100
    _v22_money(db,payer,"bank",-row.amount,"invoice_payment",f"invoice:{row.id}",account.id)
    _v22_money(db,issuer,"bank",row.amount-tax,"invoice_income",f"invoice:{row.id}",account.id)
    # Tax is sunk into a system account entry; it cannot be claimed by a player.
    db.add(V22EconomyAudit(reference="V22-TAX-"+uuid.uuid4().hex,account_id=account.id,actor_account_id=account.id,currency="USD",pocket="treasury",delta=tax,before_balance=0,after_balance=tax,kind="tax",memo=f"invoice:{row.id}"))
    row.status="paid"; db.commit(); return {"success":True,"paid":row.amount,"tax":tax,"credited":row.amount-tax}
@app.get("/v22/economy/taxes")
def v22_tax_summary(account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    rows=db.scalars(select(V22EconomyAudit).where(V22EconomyAudit.account_id==account.id,V22EconomyAudit.kind=="tax").order_by(V22EconomyAudit.id.desc()).limit(100)).all()
    return {"paid_total":sum(r.delta for r in rows),"records":len(rows),"rate":0.05}

Base.metadata.create_all(engine)

# V22 civic ownership extensions (created alongside the initial V22 models).
class V22PropertyDoor(Base):
    __tablename__="v22_property_doors"
    id: Mapped[int]=mapped_column(Integer,primary_key=True)
    property_id: Mapped[int]=mapped_column(ForeignKey("owned_properties.id"),index=True)
    door_key: Mapped[str]=mapped_column(String(48))
    locked: Mapped[bool]=mapped_column(default=True)
    __table_args__=(UniqueConstraint("property_id","door_key",name="uq_v22_property_door"),)
class V22FoundBusinessIn(BaseModel):
    business_key:str=Field(min_length=3,max_length=48,pattern="^[a-z0-9_]+$")
    name:str=Field(min_length=3,max_length=100)
class V22DoorIn(BaseModel):
    door_key:str=Field(min_length=2,max_length=48)
    locked:bool
class V22AcceptRentIn(BaseModel): pass

@app.post("/v22/businesses/found")
def v22_found_business(data:V22FoundBusinessIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    if db.scalar(select(BusinessOwnership).where(BusinessOwnership.business_key==data.business_key)): raise HTTPException(409,"Business name is already registered")
    p=_v22_profile(db,account.id)
    if p.bank<10000: raise HTTPException(400,"Founding capital requires 10000 bank credits")
    _v22_money(db,p,"bank",-10000,"business_foundation",data.business_key,account.id)
    b=BusinessOwnership(owner_id=account.id,business_key=data.business_key,name=data.name.strip(),balance=0,level=1)
    db.add(b); db.flush()
    db.add(V22EconomyAudit(reference="V22-BFOUND-"+uuid.uuid4().hex,account_id=account.id,actor_account_id=account.id,currency="USD",pocket="business",delta=0,before_balance=0,after_balance=0,kind="business_foundation",memo=f"business:{b.id}"))
    db.commit(); db.refresh(b); return {"success":True,"business_id":b.id,"business_key":b.business_key,"startup_fee":10000,"balance":b.balance}
@app.post("/v22/properties/{property_id}/rent/{rental_id}/accept")
def v22_accept_rent(property_id:int,rental_id:int,data:V22AcceptRentIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    rent=db.scalar(select(V22Rental).where(V22Rental.id==rental_id,V22Rental.property_id==property_id).with_for_update())
    if not rent or rent.tenant_id!=account.id: raise HTTPException(404,"Rental offer not found")
    if rent.status!="pending": raise HTTPException(409,"Rental offer is not pending")
    tenant=_v22_profile(db,account.id); landlord=_v22_profile(db,rent.landlord_id)
    _v22_money(db,tenant,"bank",-rent.weekly_rent,"rent_payment",f"rental:{rent.id}",account.id)
    _v22_money(db,landlord,"bank",rent.weekly_rent,"rent_income",f"rental:{rent.id}",account.id)
    rent.status="active"; rent.expires_at=int(time.time())+7*86400
    access=db.scalar(select(PropertyAccess).where(PropertyAccess.property_id==property_id,PropertyAccess.account_id==account.id))
    if access: access.access_level="resident"
    else: db.add(PropertyAccess(property_id=property_id,account_id=account.id,access_level="resident"))
    db.commit(); return {"success":True,"rental_id":rent.id,"paid":rent.weekly_rent,"expires_at":rent.expires_at}
@app.post("/v22/properties/{property_id}/doors")
def v22_set_door(property_id:int,data:V22DoorIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    prop=db.get(OwnedProperty,property_id)
    if not prop or prop.owner_account_id!=account.id: raise HTTPException(404,"Property not owned")
    door=db.scalar(select(V22PropertyDoor).where(V22PropertyDoor.property_id==property_id,V22PropertyDoor.door_key==data.door_key))
    if not door: door=V22PropertyDoor(property_id=property_id,door_key=data.door_key,locked=data.locked); db.add(door)
    else: door.locked=data.locked
    db.commit(); return {"success":True,"door_key":door.door_key,"locked":door.locked}
@app.get("/v22/properties/{property_id}/doors")
def v22_list_doors(property_id:int,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    prop=db.get(OwnedProperty,property_id)
    permitted=prop and (prop.owner_account_id==account.id or db.scalar(select(PropertyAccess).where(PropertyAccess.property_id==property_id,PropertyAccess.account_id==account.id)))
    if not permitted: raise HTTPException(403,"Property access denied")
    rows=db.scalars(select(V22PropertyDoor).where(V22PropertyDoor.property_id==property_id)).all()
    return [{"door_key":r.door_key,"locked":r.locked} for r in rows]
# Re-run create_all after V22 classes declared; create_all is additive and preserves V21 tables/data.
Base.metadata.create_all(engine)
@app.post("/v22/businesses/{business_id}/deposit")
def v22_business_deposit(business_id:int,data:V22Input,amount:int=Query(gt=0,le=50000),account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    b=db.scalar(select(BusinessOwnership).where(BusinessOwnership.id==business_id).with_for_update())
    p=_v22_profile(db,account.id)
    if not b or b.owner_id!=account.id: raise HTTPException(404,"Business not managed")
    ref="V22-BDEP-"+data.idempotency_key
    if db.scalar(select(V22EconomyAudit).where(V22EconomyAudit.reference==ref)): return {"success":True,"duplicate":True,"business_balance":b.balance}
    _v22_money(db,p,"bank",-amount,"business_deposit",f"business:{business_id}",account.id)
    before=b.balance; b.balance+=amount
    db.add(V22EconomyAudit(reference=ref,account_id=account.id,actor_account_id=account.id,currency="USD",pocket="business",delta=amount,before_balance=before,after_balance=b.balance,kind="business_deposit",memo=f"business:{business_id}"))
    db.commit(); return {"success":True,"deposited":amount,"business_balance":b.balance}
class V22CommercialSite(Base):
    __tablename__="v22_commercial_sites"
    id: Mapped[int]=mapped_column(Integer,primary_key=True)
    site_key: Mapped[str]=mapped_column(String(48),unique=True,index=True)
    owner_id: Mapped[int]=mapped_column(ForeignKey("accounts.id"),index=True)
    property_id: Mapped[int]=mapped_column(ForeignKey("owned_properties.id"),unique=True)
    purchase_price: Mapped[int]=mapped_column(Integer)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
class V22CommercialBuyIn(V22Input): site_key:str=Field(pattern="^(market_stall|workshop_lot|office_suite)$")
COMMERCIAL_SITES={"market_stall":("كشك السوق المركزي",80000),"workshop_lot":("قطعة ورشة تجارية",180000),"office_suite":("مكتب خدمات مدني",320000)}
@app.get("/v22/properties/commercial/catalog")
def v22_commercial_catalog(db:Session=Depends(db_dep)):
    owned={r.site_key for r in db.scalars(select(V22CommercialSite)).all()}
    return [{"site_key":k,"name":v[0],"price":v[1],"available":k not in owned} for k,v in COMMERCIAL_SITES.items()]
@app.post("/v22/properties/commercial/buy")
def v22_commercial_buy(data:V22CommercialBuyIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    if db.scalar(select(V22CommercialSite).where(V22CommercialSite.site_key==data.site_key).with_for_update()): raise HTTPException(409,"Commercial site already owned")
    p=_v22_profile(db,account.id); name,price=COMMERCIAL_SITES[data.site_key]
    _v22_money(db,p,"bank",-price,"commercial_property_purchase",data.site_key,account.id)
    prop=OwnedProperty(owner_account_id=account.id,property_key="commercial_"+data.site_key,display_name=name)
    db.add(prop); db.flush()
    site=V22CommercialSite(site_key=data.site_key,owner_id=account.id,property_id=prop.id,purchase_price=price); db.add(site)
    db.commit(); return {"success":True,"site_key":site.site_key,"property_id":prop.id,"price":price,"bank":p.bank}
Base.metadata.create_all(engine)
class V22PayrollLog(Base):
    __tablename__="v22_payroll_logs"
    id: Mapped[int]=mapped_column(Integer,primary_key=True)
    business_id: Mapped[int]=mapped_column(ForeignKey("business_ownership.id"),index=True)
    day_key: Mapped[str]=mapped_column(String(10))
    amount: Mapped[int]=mapped_column(Integer)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
    __table_args__=(UniqueConstraint("business_id","day_key",name="uq_v22_payroll_daily"),)

Base.metadata.create_all(engine)


# V23 official faction operations are additive and retain all V22 rows.
from . import factions_v23 as _factions_v23
_factions_v23.install(app, globals())
Base.metadata.create_all(engine)

# V24 additive crime, gang, combat and justice systems. Imported after V23 definitions
# so it can reuse the existing authentication, database session and ORM entities.
from app.v24_systems import register_v24
register_v24(app, engine, SessionLocal, Account, Profile, WalletTransaction, CourtCase, EvidenceRecord, current_account, db_dep, admin_account)

# V25 administration, support, permissions and immutable action audit.
from app.v25_admin import register_v25
register_v25(app, engine, SessionLocal, Account, Profile, Punishment, PlayerState, OwnedVehicle, OwnedProperty, FactionMembership, FactionApplication, AuctionListing, current_account, db_dep, live_world)
from app.v26_world import register_v26
register_v26(app, engine, SessionLocal, Account, Profile, PlayerItem, FactionMembership, current_account, db_dep, live_world)
from app.factions_v27 import register_v27
register_v27(app, engine, Account, current_account, db_dep, globals())


# V28.4: server-authoritative emergency dispatch workflow and medical field-care records.
class RpEmergencyIncident(Base):
    __tablename__ = "rp_emergency_incidents"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    caller_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    service: Mapped[str] = mapped_column(String(16), index=True)
    category: Mapped[str] = mapped_column(String(24))
    description: Mapped[str] = mapped_column(String(500))
    x: Mapped[float] = mapped_column(Float, default=0.0)
    y: Mapped[float] = mapped_column(Float, default=0.0)
    z: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(16), default="open", index=True)
    assigned_to: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    created_at: Mapped[int] = mapped_column(Integer, default=0)
    accepted_at: Mapped[int] = mapped_column(Integer, default=0)
    resolved_at: Mapped[int] = mapped_column(Integer, default=0)
    outcome: Mapped[str] = mapped_column(String(300), default="")

class RpEmergencyEvent(Base):
    __tablename__ = "rp_emergency_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    incident_id: Mapped[int] = mapped_column(ForeignKey("rp_emergency_incidents.id"), index=True)
    actor_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    event: Mapped[str] = mapped_column(String(24))
    details: Mapped[str] = mapped_column(String(300), default="")
    created_at: Mapped[int] = mapped_column(Integer, default=0)

class RpMedicalCareLog(Base):
    __tablename__ = "rp_medical_care_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    incident_id: Mapped[int] = mapped_column(ForeignKey("rp_emergency_incidents.id"), index=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    medic_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    treatment: Mapped[str] = mapped_column(String(24))
    health_before: Mapped[int] = mapped_column(Integer)
    health_after: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[int] = mapped_column(Integer, default=0)

class RpMedicalSupplyIssue(Base):
    __tablename__ = "rp_medical_supply_issues"
    __table_args__ = (UniqueConstraint("account_id", "issue_day", name="uq_ems_medical_supply_daily"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    issue_day: Mapped[str] = mapped_column(String(10), index=True)
    item_id: Mapped[str] = mapped_column(String(40), default="medical_kit")
    created_at: Mapped[int] = mapped_column(Integer, default=0)

Base.metadata.create_all(engine)

# Additive migration for existing SQLite development databases. PostgreSQL
# deployments use schema_postgresql.sql; both paths preserve existing records.
with engine.begin() as _migration_conn:
    for _column, _definition in [("assignment", "VARCHAR(64) DEFAULT 'general'"), ("mission_profile", "VARCHAR(64) DEFAULT 'standard'")]:
        try:
            _migration_conn.execute(text(f"ALTER TABLE faction_member_units ADD COLUMN {_column} {_definition}"))
        except Exception:
            pass

class RpEmergencyCreateIn(BaseModel):
    service: str = Field(pattern="^(police|ems|mechanic|security)$")
    category: str = Field(default="assistance", pattern="^(assistance|medical|traffic|crime|fire|vehicle|security|other)$")
    description: str = Field(min_length=5, max_length=500)

class RpEmergencyStatusIn(BaseModel):
    status: str = Field(pattern="^(enroute|on_scene|transporting|resolved|cancelled)$")
    outcome: str = Field(default="", max_length=300)

class RpMedicalCareIn(BaseModel):
    treatment: str = Field(pattern="^(first_aid|stabilize|revive|medical_kit)$")

_RP_EMERGENCY_FACTIONS = {
    "police": ("police", 2),
    "ems": ("ems", 1),
    "mechanic": ("mechanic", 1),
    "security": ("republican_guard", 2),
}

def _rp_emergency_responder(account: Account, db: Session, service: str) -> FactionMembership:
    expected, min_rank = _RP_EMERGENCY_FACTIONS[service]
    member = db.get(FactionMembership, account.id)
    if not member or member.faction_id != expected or member.rank < min_rank or not member.on_duty:
        raise HTTPException(403, "Responder must be an eligible on-duty member of this service")
    return member

def _rp_player_position(db: Session, account_id: int) -> tuple[float, float, float]:
    state = db.get(PlayerState, account_id)
    if state:
        return (float(state.x), float(state.y), float(state.z))
    profile = db.scalar(select(Profile).where(Profile.account_id == account_id))
    if profile:
        return (float(profile.last_x), float(profile.last_y), float(profile.last_z))
    raise HTTPException(409, "Player location is not available yet")

def _rp_incident_payload(row: RpEmergencyIncident) -> dict:
    return {
        "id": row.id, "caller_id": row.caller_id, "service": row.service,
        "category": row.category, "description": row.description,
        "position": {"x": row.x, "y": row.y, "z": row.z},
        "status": row.status, "assigned_to": row.assigned_to,
        "created_at": row.created_at, "outcome": row.outcome,
    }

def _rp_incident_distance(db: Session, incident: RpEmergencyIncident, account_id: int) -> float:
    x, y, z = _rp_player_position(db, account_id)
    return math.sqrt((x - incident.x) ** 2 + (y - incident.y) ** 2 + (z - incident.z) ** 2)

@app.post("/rp/emergency/incidents")
def rp_create_emergency_incident(data: RpEmergencyCreateIn, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    now = int(time.time())
    active = db.scalar(select(RpEmergencyIncident).where(
        RpEmergencyIncident.caller_id == account.id,
        RpEmergencyIncident.status.in_(["open", "accepted", "enroute", "on_scene", "transporting"])
    ).order_by(RpEmergencyIncident.id.desc()))
    if active:
        raise HTTPException(409, f"An active incident already exists: {active.id}")
    recent = db.scalar(select(RpEmergencyIncident).where(
        RpEmergencyIncident.caller_id == account.id,
        RpEmergencyIncident.created_at > now - 15
    ).order_by(RpEmergencyIncident.id.desc()))
    if recent:
        raise HTTPException(429, "Please wait before creating another emergency call")
    x, y, z = _rp_player_position(db, account.id)
    row = RpEmergencyIncident(
        caller_id=account.id, service=data.service, category=data.category,
        description=data.description.strip(), x=x, y=y, z=z, status="open", created_at=now
    )
    db.add(row)
    db.flush()
    db.add(RpEmergencyEvent(incident_id=row.id, actor_id=account.id, event="created", details=data.description.strip()[:300], created_at=now))
    db.commit()
    db.refresh(row)
    return {"success": True, "incident": _rp_incident_payload(row)}

@app.get("/rp/emergency/incidents")
def rp_list_emergency_incidents(service: str, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    if service not in _RP_EMERGENCY_FACTIONS:
        raise HTTPException(400, "Unsupported emergency service")
    _rp_emergency_responder(account, db, service)
    rows = db.scalars(select(RpEmergencyIncident).where(
        RpEmergencyIncident.service == service,
        RpEmergencyIncident.status.in_(["open", "accepted", "enroute", "on_scene", "transporting"])
    ).order_by(RpEmergencyIncident.created_at.asc()).limit(100)).all()
    return {"service": service, "incidents": [_rp_incident_payload(row) for row in rows]}

@app.post("/rp/emergency/incidents/{incident_id}/claim")
def rp_claim_emergency_incident(incident_id: int, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    row = db.get(RpEmergencyIncident, incident_id)
    if not row:
        raise HTTPException(404, "Emergency incident not found")
    _rp_emergency_responder(account, db, row.service)
    now = int(time.time())
    claimed = db.execute(update(RpEmergencyIncident).where(
        RpEmergencyIncident.id == incident_id,
        RpEmergencyIncident.status == "open",
        RpEmergencyIncident.assigned_to.is_(None)
    ).values(assigned_to=account.id, status="accepted", accepted_at=now))
    if claimed.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "Incident is no longer available")
    row = db.get(RpEmergencyIncident, incident_id)
    db.add(RpEmergencyEvent(incident_id=row.id, actor_id=account.id, event="accepted", details="Responder accepted the call", created_at=now))
    db.commit()
    return {"success": True, "incident": _rp_incident_payload(row)}

@app.patch("/rp/emergency/incidents/{incident_id}/status")
def rp_update_emergency_status(incident_id: int, data: RpEmergencyStatusIn, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    row = db.get(RpEmergencyIncident, incident_id)
    if not row:
        raise HTTPException(404, "Emergency incident not found")
    if data.status == "cancelled":
        if row.caller_id != account.id or row.status != "open":
            raise HTTPException(403, "Only the caller can cancel an unassigned open incident")
    else:
        _rp_emergency_responder(account, db, row.service)
        if row.assigned_to != account.id:
            raise HTTPException(403, "Only the assigned responder can update this incident")
        allowed = {"accepted": "enroute", "enroute": "on_scene", "on_scene": "transporting", "transporting": "resolved"}
        if allowed.get(row.status) != data.status:
            raise HTTPException(409, "Invalid incident status transition")
        if data.status == "on_scene":
            if _rp_incident_distance(db, row, account.id) > 35.0:
                raise HTTPException(409, "Responder must be at the incident location")
        elif data.status == "transporting":
            if row.status != "on_scene" or _rp_incident_distance(db, row, account.id) > 45.0:
                raise HTTPException(409, "Responder must be at the incident before transport")
        elif data.status == "resolved":
            if row.service == "ems":
                x, y, z = _rp_player_position(db, account.id)
                hospital_distance = math.sqrt((x - 14.0) ** 2 + y ** 2 + (z + 14.0) ** 2)
                # Hospital interior is isolated below the city at y=-150.
                inside_hospital_interior = abs(x) <= 18.0 and -160.0 <= y <= -140.0 and -15.0 <= z <= 15.0
                if row.status != "transporting" or (hospital_distance > 30.0 and not inside_hospital_interior):
                    raise HTTPException(409, "EMS responder must complete patient handoff at the hospital")
            elif _rp_incident_distance(db, row, account.id) > 45.0:
                raise HTTPException(409, "Responder must be at the incident location")
    now = int(time.time())
    row.status = data.status
    if data.status == "resolved":
        row.resolved_at = now
        row.outcome = data.outcome.strip() or "Service completed"
    elif data.outcome.strip():
        row.outcome = data.outcome.strip()
    db.add(RpEmergencyEvent(incident_id=row.id, actor_id=account.id, event=data.status, details=data.outcome.strip()[:300], created_at=now))
    db.commit()
    return {"success": True, "incident": _rp_incident_payload(row)}

@app.post("/medical/supplies/issue")
def issue_ems_medical_supply(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    member = db.get(FactionMembership, account.id)
    if not member or member.faction_id != "ems" or member.rank < 1 or not member.on_duty:
        raise HTTPException(403, "Medical supplies require an on-duty EMS member")
    today = datetime.now(timezone.utc).date().isoformat()
    previous = db.scalar(select(RpMedicalSupplyIssue).where(
        RpMedicalSupplyIssue.account_id == account.id,
        RpMedicalSupplyIssue.issue_day == today
    ).with_for_update())
    if previous:
        raise HTTPException(409, "Daily medical supply allowance already issued")
    item = db.scalar(select(PlayerItem).where(
        PlayerItem.account_id == account.id,
        PlayerItem.item_id == "medical_kit"
    ).with_for_update())
    if item is None:
        item = PlayerItem(account_id=account.id, item_id="medical_kit", quantity=0)
        db.add(item)
    item.quantity += 1
    db.add(RpMedicalSupplyIssue(account_id=account.id, issue_day=today, item_id="medical_kit", created_at=int(time.time())))
    db.add(FactionActionLog(account_id=account.id, faction_id="ems", action_key="ems.medical_supply_issue", details="medical_kit;daily_allowance=1"))
    try:
        db.commit()
    except IntegrityError:
        # A concurrent request may win the unique daily-allowance constraint.
        # Roll back the item increment too, then return the same clear conflict.
        db.rollback()
        raise HTTPException(409, "Daily medical supply allowance already issued")
    return {"success": True, "item_id": "medical_kit", "quantity": item.quantity, "issue_day": today}


@app.post("/rp/emergency/incidents/{incident_id}/treat")
def rp_treat_emergency_patient(incident_id: int, data: RpMedicalCareIn, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    row = db.get(RpEmergencyIncident, incident_id)
    if not row:
        raise HTTPException(404, "Emergency incident not found")
    if row.service != "ems" or row.status != "on_scene" or row.assigned_to != account.id:
        raise HTTPException(403, "Treatment requires the assigned EMS responder to be on scene")
    member = _rp_emergency_responder(account, db, "ems")
    if data.treatment == "revive" and member.rank < 4:
        raise HTTPException(403, "Advanced resuscitation requires EMS rank 4 or higher")
    if _rp_incident_distance(db, row, account.id) > 20.0:
        raise HTTPException(409, "Medic must be within 20 metres of the patient")
    patient = db.get(MedicalState, row.caller_id)
    if not patient:
        patient = MedicalState(account_id=row.caller_id, health=100, is_down=False)
        db.add(patient)
        db.flush()
    before = int(patient.health)
    previous_treatment = db.scalar(select(RpMedicalCareLog).where(
        RpMedicalCareLog.incident_id == row.id,
        RpMedicalCareLog.patient_id == row.caller_id,
        RpMedicalCareLog.treatment == data.treatment
    ))
    if previous_treatment:
        raise HTTPException(409, "This treatment has already been recorded for this incident")
    if data.treatment == "medical_kit":
        if member.rank < 2:
            raise HTTPException(403, "Medical kit treatment requires EMS rank 2 or higher")
        item = db.scalar(select(PlayerItem).where(
            PlayerItem.account_id == account.id,
            PlayerItem.item_id == "medical_kit"
        ).with_for_update())
        if not item or item.quantity <= 0:
            raise HTTPException(409, "An issued medical kit is required")
        if patient.is_down:
            raise HTTPException(409, "Unconscious patient requires stabilization or resuscitation")
        patient.health = min(100, patient.health + 22)
        item.quantity -= 1
        if item.quantity <= 0:
            db.delete(item)
    elif data.treatment == "first_aid":
        if patient.is_down:
            raise HTTPException(409, "Unconscious patient requires stabilization or resuscitation")
        patient.health = min(100, patient.health + 20)
    elif data.treatment == "stabilize":
        if not patient.is_down:
            raise HTTPException(409, "Patient is not unconscious")
        patient.health = max(10, patient.health)
        patient.is_down = True
    elif data.treatment == "revive":
        if not patient.is_down:
            raise HTTPException(409, "Patient is not unconscious")
        patient.health = max(35, patient.health)
        patient.is_down = False
    patient.updated_at = datetime.now(timezone.utc)
    now = int(time.time())
    db.add(RpMedicalCareLog(
        incident_id=row.id, patient_id=row.caller_id, medic_id=account.id,
        treatment=data.treatment, health_before=before, health_after=int(patient.health), created_at=now
    ))
    db.add(RpEmergencyEvent(incident_id=row.id, actor_id=account.id, event="medical_treatment", details=data.treatment, created_at=now))
    db.commit()
    return {"success": True, "patient_id": row.caller_id, "treatment": data.treatment, "health_before": before, "health_after": patient.health, "is_down": patient.is_down}

@app.get("/rp/emergency/incidents/{incident_id}/history")
def rp_emergency_history(incident_id: int, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    row = db.get(RpEmergencyIncident, incident_id)
    if not row:
        raise HTTPException(404, "Emergency incident not found")
    if account.id not in (row.caller_id, row.assigned_to) and account.role not in ("owner", "administrator", "senior_admin"):
        raise HTTPException(403, "Incident history is private")
    events = db.scalars(select(RpEmergencyEvent).where(RpEmergencyEvent.incident_id == incident_id).order_by(RpEmergencyEvent.id.asc())).all()
    care = db.scalars(select(RpMedicalCareLog).where(RpMedicalCareLog.incident_id == incident_id).order_by(RpMedicalCareLog.id.asc())).all()
    return {
        "incident": _rp_incident_payload(row),
        "events": [{"event": e.event, "details": e.details, "actor_id": e.actor_id, "created_at": e.created_at} for e in events],
        "medical_care": [{"treatment": c.treatment, "patient_id": c.patient_id, "medic_id": c.medic_id, "health_before": c.health_before, "health_after": c.health_after, "created_at": c.created_at} for c in care],
    }

# V28.5 additive civic identity, driver licensing, vehicle registration and police road checks.
from app.v28_civic import register_v28
register_v28(app, engine, current_account, db_dep, Profile, WalletTransaction, FactionMembership, OwnedVehicle)

# V39: playable mechanic workshop and taxi dispatch, billing and trip records.
from app.v39_services import register_v39
register_v39(app, engine, current_account, db_dep, Profile, WalletTransaction, FactionMembership, OwnedVehicle)

# V40: one authoritative command/uniform contract for the four main factions.
from app.faction_command_v40 import register_v40
register_v40(app, {"Base": Base, "engine": engine, "FactionMembership": FactionMembership,
                   "FactionMemberUnit": FactionMemberUnit, "CharacterAppearance": CharacterAppearance,
                   "FactionActionLog": FactionActionLog, "FactionLeave": FactionLeave,
                   "V23FactionRecord": V23FactionRecord, "V23_FACTIONS": V23_FACTIONS,
                   "FACTION_FLEET": FACTION_FLEET, "current_account": current_account,
                   "db_dep": db_dep, "official_uniform_payload": official_uniform_payload})


# V41: server-scoped faction roster and rank progression read API.
from app.faction_progression_v41 import register_v41
register_v41(app, {"Account": Account, "Profile": Profile, "FactionMembership": FactionMembership,
                    "current_account": current_account, "db_dep": db_dep, "live_world": live_world,
                    "engine": engine})
from app.faction_command_v42 import register_v42
register_v42(app, {"Account": Account, "Profile": Profile, "FactionMembership": FactionMembership,
                   "FactionMemberUnit": FactionMemberUnit, "FactionActionLog": FactionActionLog,
                   "current_account": current_account, "db_dep": db_dep, "engine": engine})


# V50: city challenge registration and server-side run lifecycle.
# These modules were present and covered by backend tests but were not wired into the FastAPI app.
from app.v50_challenge_league import register_v50
register_v50(app, engine, SessionLocal, current_account, admin_account)

from app.v50_challenge_runs import register_v50_runs
register_v50_runs(app, engine, SessionLocal, current_account, Profile, live_world, _v22_money)


# V53: player-owned businesses, employee invitations and business payroll.
from app.v53_player_businesses import register_v53_businesses
register_v53_businesses(app, Base, engine, current_account, db_dep, Profile, Account, WalletTransaction)


# V52: authoritative weekly street-racing API and Gold prize ledger.
from app.v52_racing import register_v52
register_v52(app, {"Base": Base, "engine": engine, "Account": Account, "Profile": Profile,
                   "WalletTransaction": WalletTransaction, "OwnedVehicle": OwnedVehicle,
                   "PlayerState": PlayerState, "current_account": current_account,
                   "admin_account": admin_account, "db_dep": db_dep})


# V64 persistent progression: created after all legacy models are registered.
from app.v64_progression import register_v64
_v64_progression = register_v64(app, {
    "Base": Base, "engine": engine, "Account": Account, "Profile": Profile,
    "WalletTransaction": WalletTransaction, "current_account": current_account,
    "db_dep": db_dep,
})

# V65: server-authoritative four-faction recruitment, voice interview permissions and rank-one onboarding.
from app.faction_recruitment_v65 import register_v65
register_v65(app, {
    "Base": Base, "engine": engine, "Account": Account, "Profile": Profile,
    "FactionMembership": FactionMembership, "GuardPermanentExclusion": GuardPermanentExclusion,
    "CharacterAppearance": CharacterAppearance, "current_account": current_account,
    "db_dep": db_dep, "live_world": live_world,
    "livekit_access_token": livekit_access_token,
    "configured_livekit_public_url": configured_livekit_public_url,
    "official_uniform_payload": official_uniform_payload,
})


# V66: authenticated, non-faction city-wide push-to-talk voice room.
from app.world_voice_v66 import register_v66_voice
register_v66_voice(app, current_account, livekit_access_token, configured_livekit_public_url)

# V67: membership-authorized faction and gang radio channels.
from app.faction_radio_v67 import register_v67_radio
register_v67_radio(app, current_account, db_dep, FactionMembership, livekit_access_token, configured_livekit_public_url)


# V56: fixed weekly Friday 20:00 race schedule (+01:00 game clock).
from app.v56_weekly_race_schedule import register_v56_weekly_race
register_v56_weekly_race(app)

# V57: separate USD/Gold balances and admin-reviewed weekly city sprint prizes.
from app.v57_economy_and_race_prizes import register_v57_economy
register_v57_economy(app, engine, SessionLocal, current_account, admin_account, Profile, WalletTransaction)


# Ported V51/V52 and V54-V57 server-authoritative systems from the legacy foundation PR.
from app.v51_activity_board import register_v51_activity_board
register_v51_activity_board(app, engine, current_account)

from app.v52_daily_missions import register_v52_daily_missions
register_v52_daily_missions(app, Base, engine, current_account, db_dep, Profile, WalletTransaction, JobRun)

from app.v54_service_contracts import register_v54_contracts
register_v54_contracts(app, Base, engine, current_account, db_dep, Profile, Account, WalletTransaction)

from app.v55_gang_mentorship import register_v55_mentorship
register_v55_mentorship(app, Base, engine, current_account, db_dep, Profile, WalletTransaction, JobRun, JOB_CATALOG_V22)

from app.v56_faction_professions import register_v56
register_v56(app, Base, engine, current_account, db_dep, FactionMembership, FactionMemberUnit, FactionActionLog)

from app.v57_faction_fleet import register_v57_fleet
register_v57_fleet(app, Base, engine, current_account, db_dep, FactionMembership, FactionVehicleLease, FactionActionLog)
(data: RestraintIn, actor: Account = Depends(current_account), db: Session = Depends(db_dep)):
    member = _require_law_enforcement(actor, db)
    target, profile = _target_profile(db, data.target_account_id)
    if target.id == actor.id:
        raise HTTPException(400, "You cannot restrain yourself")
    if profile.jail_until > int(time.time()):
        raise HTTPException(409, "Target is already in custody")
    active = db.scalar(select(Punishment).where(Punishment.target_account_id == target.id, Punishment.action == "cuff", Punishment.active == True, Punishment.expires_at > int(time.time())).order_by(Punishment.id.desc()).limit(1))
    if data.action == "cuff":
        if active:
            raise HTTPException(409, "Target is already handcuffed")
        row = Punishment(target_account_id=target.id, actor_account_id=actor.id, action="cuff", reason=f"{member.faction_id}: {data.reason}", expires_at=int(time.time()) + 1800, active=True)
        db.add(row)
    else:
        if not active:
            raise HTTPException(409, "Target is not handcuffed")
        active.active = False
        active.reason = active.reason[:220] + " | released: " + data.reason
    db.add(FactionActionLog(account_id=actor.id, faction_id=member.faction_id, action_key="custody." + data.action, target_account_id=target.id, details=data.reason))
    db.commit()
    await live_world.notify_account(target.id, {"type":"restraint_update","restrained":data.action == "cuff","actor_id":actor.id})
    return {"success":True,"target_account_id":target.id,"restrained":data.action == "cuff"}

@app.get("/police/wanted")
def police_wanted_list(actor: Account = Depends(current_account), db: Session = Depends(db_dep), limit: int = 100):
    _require_law_enforcement(actor, db)
    rows = db.scalars(select(Profile).where(Profile.wanted > 0).order_by(Profile.wanted.desc(), Profile.account_id.asc()).limit(max(1,min(limit,200)))).all()
    return [{"account_id":p.account_id,"display_name":p.display_name,"wanted_level":p.wanted,"faction":p.faction,"jail_until":p.jail_until} for p in rows]

@app.post("/police/wanted")
def police_update_wanted(data: WantedUpdateIn, actor: Account = Depends(current_account), db: Session = Depends(db_dep)):
    # Wanted-list authority is intentionally checked independently from custody
    # actions: the Guard may issue ordinary civilian wanted levels, while its
    # custody capability remains governed by the stricter detention policy.
    member = db.get(FactionMembership, actor.id)
    if not member or not member.on_duty:
        raise HTTPException(403, "Active on-duty law-enforcement membership required")
    actor_faction = str(member.faction_id or "").strip().lower()
    try:
        actor_rank = int(member.rank or 0)
    except (TypeError, ValueError):
        actor_rank = 0
    wanted_rank = {"police": 3, "republican_guard": 5}.get(actor_faction)
    if wanted_rank is None or actor_rank < wanted_rank:
        raise HTTPException(403, "Your faction rank does not grant wanted-list authority")
    target, profile = _target_profile(db, data.target_account_id)
    if target.id == actor.id:
        raise HTTPException(400, "You cannot issue a wanted status to yourself")
    actor_faction = str(member.faction_id or "").strip().lower()
    if actor_faction == "republican_guard":
        target_membership = db.get(FactionMembership, target.id)
        target_faction = str(
            target_membership.faction_id if target_membership else profile.faction
        ).strip().lower()
        # Membership is authoritative: even if the legacy Profile.faction is
        # stale ("Civilian"), an active member of any non-civilian faction is
        # protected from ordinary Guard wanted levels.
        target_is_faction_personnel = (
            target_faction in GUARD_PROTECTED_FACTIONS
            or (target_membership is not None and target_faction not in {"", "civilian", "none"})
        )
        if data.level > 0 and target_is_faction_personnel and data.level < GUARD_SERIOUS_WANTED_LEVEL:
            raise HTTPException(403, "Guard jurisdiction requires a serious offense for faction personnel")
    elif actor_faction != "police":
        raise HTTPException(403, "Police wanted-list authority required")
    previous_wanted = int(profile.wanted)
    profile.wanted = data.level
    if data.level > previous_wanted:
        _v64_progression["record_offence"](
            db, target.id, actor.id, "wanted_status", data.reason,
            max(1, min(5, data.level - previous_wanted)),
        )
    db.add(FactionActionLog(account_id=actor.id, faction_id=member.faction_id, action_key="wanted.update", target_account_id=target.id, details=f"level={data.level}; {data.reason}"))
    db.commit()
    return {"success":True,"target_account_id":target.id,"wanted_level":profile.wanted}

@app.post("/police/custody")
async def police_custody(data: CustodyIn, actor: Account = Depends(current_account), db: Session = Depends(serialized_write_db_dep)):
    member = _require_law_enforcement(actor, db)
    target, profile = _target_profile(db, data.target_account_id)
    now = int(time.time())
    if target.id == actor.id:
        raise HTTPException(400, "You cannot arrest yourself")
    cuff = db.scalar(select(Punishment).where(Punishment.target_account_id == target.id, Punishment.action == "cuff", Punishment.active == True, Punishment.expires_at > int(time.time())).order_by(Punishment.id.desc()).limit(1))
    if not cuff:
        raise HTTPException(409, "Target must be handcuffed before custody transfer")
    if profile.jail_until > now:
        raise HTTPException(409, "Target is already in custody")
    target_membership = db.get(FactionMembership, target.id)
    target_faction = target_membership.faction_id if target_membership else profile.faction.strip().lower()
    if member.faction_id == "police":
        if data.duration_minutes not in {5, 10, 20}:
            raise HTTPException(400, "Police custody duration must be 5, 10 or 20 minutes")
        if data.prison_type != "civilian":
            raise HTTPException(403, "Police custody is limited to the city detention facility")
        if target_faction in GUARD_PROTECTED_FACTIONS and profile.wanted < 1:
            raise HTTPException(403, "Faction personnel require a recorded wanted status")
        facility = "police_civilian"
        capacity = POLICE_JAIL_CAPACITY
    else:
        if target_faction in GUARD_PROTECTED_FACTIONS:
            if data.prison_type != "government":
                raise HTTPException(403, "Faction personnel must be transferred to the government prison")
            facility = "guard_government"
            capacity = GUARD_GOVERNMENT_JAIL_CAPACITY
            if profile.wanted < GUARD_SERIOUS_WANTED_LEVEL:
                raise HTTPException(403, "Guard government custody requires a serious recorded offense")
        else:
            if data.prison_type != "civilian":
                raise HTTPException(403, "Civilians must be transferred to the civilian prison")
            facility = "guard_civilian"
            capacity = GUARD_CIVILIAN_JAIL_CAPACITY
            if profile.wanted < GUARD_SERIOUS_WANTED_LEVEL:
                raise HTTPException(403, "Guard civilian custody requires a serious recorded offense")
    count = db.scalar(select(func.count(Punishment.id)).where(
        Punishment.action == "jail",
        Punishment.active == True,
        Punishment.expires_at > now,
        Punishment.reason.like(f"facility={facility};%"),
    )) or 0
    if count >= capacity:
        raise HTTPException(409, "Selected detention facility is at capacity")
    # Republican Guard custody has a strict two-hour minimum sentence.
    # Ordinary police custody keeps its own configured duration.
    if member.faction_id == "republican_guard" and data.duration_minutes < 120:
        raise HTTPException(400, "Republican Guard minimum custody is 120 minutes")
    seconds = data.duration_minutes * 60
    profile.jail_until = now + seconds
    profile.wanted = 0
    cuff.active = False
    custody = Punishment(target_account_id=target.id, actor_account_id=actor.id, action="jail", reason=f"facility={facility}; {data.reason}", expires_at=profile.jail_until, active=True)
    db.add(custody)
    db.flush()
    guard_event = None
    if member.faction_id == "republican_guard":
        guard_event = _guard_record_discipline_event(db, target.id, "guard_jail", str(custody.id), actor.id, now)
    db.add(FactionActionLog(account_id=actor.id, faction_id=member.faction_id, action_key="custody.jail", target_account_id=target.id, details=f"{facility};duration={seconds};{data.reason}"))
    cell = GUARD_CIVILIAN_CUSTODY_POSITION if facility == "guard_civilian" else GUARD_GOVERNMENT_CUSTODY_POSITION if facility == "guard_government" else POLICE_CUSTODY_POSITION
    profile.last_x, profile.last_y, profile.last_z = cell["x"], cell["y"], cell["z"]
    state = db.get(PlayerState, target.id)
    if state is None:
        db.add(PlayerState(account_id=target.id, x=cell["x"], y=cell["y"], z=cell["z"], heading=cell["heading"]))
    else:
        state.x, state.y, state.z, state.heading = cell["x"], cell["y"], cell["z"], cell["heading"]
    db.commit()
    await live_world.notify_account(target.id, {"type":"admin_teleport","x":cell["x"],"y":cell["y"],"z":cell["z"]})
    if guard_event and guard_event.get("banned"):
        await live_world.notify_account(target.id, {"type":"admin_notice","action":"ban","reason":"تجاوز حد مخالفات/توقيف الحرس الجمهوري","duration_seconds":10 * 3600})
    return {"success":True,"target_account_id":target.id,"facility":facility,"capacity":capacity,"jail_until":profile.jail_until,"position":[cell["x"],cell["y"],cell["z"]],"guard_discipline":guard_event}

@app.get("/police/custody/status")
def custody_status(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
    if not profile:
        raise HTTPException(404, "Profile not found")
    now = int(time.time())
    row = db.scalar(select(Punishment).where(Punishment.target_account_id == account.id, Punishment.action == "jail", Punishment.active == True).order_by(Punishment.id.desc()).limit(1))
    if profile.jail_until <= now:
        if row:
            row.active = False
        profile.jail_until = 0
        db.commit()
        return {"in_custody":False,"remaining_seconds":0}
    facility = "unknown"
    if row and row.reason.startswith("facility="):
        facility = row.reason.split(";",1)[0].split("=",1)[1]
    return {"in_custody":True,"facility":facility,"jail_until":profile.jail_until,"remaining_seconds":profile.jail_until-now}


@app.post("/police/fines")
async def issue_traffic_fine(data: FineCreateIn, actor: Account = Depends(current_account), db: Session = Depends(serialized_write_db_dep)):
    member = db.get(FactionMembership, actor.id)
    if member and member.faction_id == "republican_guard":
        if not member.on_duty or "guard.detain" not in faction_capabilities(member):
            raise HTTPException(403, "Republican Guard rank 5 and active duty are required to issue a fine")
        fine_reason = "الحرس الجمهوري | " + data.reason.strip()
        action_faction = "republican_guard"
    else:
        require_v23_capability(actor, db, "traffic.issue_fine", "police", allow_admin=True, unit_id="traffic")
        fine_reason = data.reason.strip()
        action_faction = "police"
    target = db.get(Account, data.target_account_id)
    if not target: raise HTTPException(404, "Player not found")
    if target.id == actor.id: raise HTTPException(400, "You cannot fine yourself")
    fine = TrafficFine(account_id=target.id, issued_by=actor.id, reason=fine_reason, amount=data.amount)
    db.add(fine)
    db.flush()
    guard_event = _guard_record_discipline_event(db, target.id, "guard_fine", str(fine.id), actor.id, int(time.time())) if action_faction == "republican_guard" else None
    db.add(FactionActionLog(account_id=actor.id, faction_id=action_faction, action_key="discipline.issue_fine", target_account_id=target.id, details=f"amount={data.amount};reason={data.reason.strip()}"))
    db.commit(); db.refresh(fine)
    if guard_event and guard_event.get("banned"):
        await live_world.notify_account(target.id, {"type":"admin_notice","action":"ban","reason":"تجاوز 5 مخالفات من الحرس الجمهوري خلال يوم واحد","duration_seconds":10 * 3600})
    return {"success": True, "fine_id": fine.id, "amount": fine.amount, "issued_by_faction": action_faction, "guard_discipline": guard_event}

@app.get("/police/fines")
def my_fines(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    rows = db.scalars(select(TrafficFine).where(TrafficFine.account_id == account.id).order_by(TrafficFine.id.desc()).limit(100)).all()
    return [{"id": r.id, "reason": r.reason, "amount": r.amount, "paid": r.paid, "created_at": r.created_at.isoformat()} for r in rows]

@app.post("/police/fines/{fine_id}/pay")
def pay_fine(fine_id: int, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    fine = db.get(TrafficFine, fine_id)
    if not fine or fine.account_id != account.id: raise HTTPException(404, "Fine not found")
    if fine.paid: raise HTTPException(409, "Fine already paid")
    profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
    if not profile or profile.cash < fine.amount: raise HTTPException(400, "Insufficient cash")
    profile.cash -= fine.amount; fine.paid = True
    db.add(WalletTransaction(account_id=account.id, amount=-fine.amount, kind="traffic_fine", reason=fine.reason))
    db.commit()
    return {"success": True, "cash": profile.cash}

@app.post("/admin/vehicles/impound")
def impound_vehicle(data: ImpoundIn, actor: Account = Depends(admin_account), db: Session = Depends(db_dep)):
    vehicle = db.get(OwnedVehicle, data.vehicle_id)
    if not vehicle: raise HTTPException(404, "Vehicle not found")
    existing = db.scalar(select(VehicleImpound).where(VehicleImpound.vehicle_id == vehicle.id, VehicleImpound.released == False))
    if existing: raise HTTPException(409, "Vehicle already impounded")
    vehicle.stored = True; vehicle.locked = True; vehicle.lease_token = None; vehicle.lease_until = 0; vehicle.last_state_at = 0
    row = VehicleImpound(vehicle_id=vehicle.id, owner_account_id=vehicle.owner_account_id, reason=data.reason, fee=data.fee)
    db.add(row); db.add(AdminAudit(actor_account_id=actor.id, target_account_id=vehicle.owner_account_id, action="vehicle_impound", reason=data.reason)); db.commit()
    return {"success": True, "impound_id": row.id, "fee": row.fee}

@app.get("/vehicles/impounded")
def my_impounded_vehicles(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    rows = db.scalars(select(VehicleImpound).where(VehicleImpound.owner_account_id == account.id, VehicleImpound.released == False)).all()
    return [{"id": r.id, "vehicle_id": r.vehicle_id, "reason": r.reason, "fee": r.fee} for r in rows]

@app.post("/vehicles/impounded/{impound_id}/release")
def release_impounded_vehicle(impound_id: int, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    row = db.get(VehicleImpound, impound_id)
    if not row or row.owner_account_id != account.id or row.released: raise HTTPException(404, "Impound record not found")
    profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
    if not profile or profile.cash < row.fee: raise HTTPException(400, "Insufficient cash")
    vehicle = db.get(OwnedVehicle, row.vehicle_id)
    profile.cash -= row.fee; row.released = True
    if vehicle: vehicle.stored = True
    db.add(WalletTransaction(account_id=account.id, amount=-row.fee, kind="impound_release", reason="Vehicle impound release"))
    db.commit()
    return {"success": True, "cash": profile.cash}


# V15: expanded staff player directory and controlled teleport action.
@app.get("/admin/players")
def admin_players(search: str = "", limit: int = 50, actor: Account = Depends(admin_account), db: Session = Depends(db_dep)):
    safe_limit = max(1, min(limit, 100))
    query = select(Account).order_by(Account.id.desc())
    if search.strip():
        term = "%" + search.strip().lower()[:64] + "%"
        query = query.where(or_(Account.email.ilike(term), Account.id.in_(select(Profile.account_id).where(Profile.display_name.ilike(term)))))
    accounts = db.scalars(query.limit(safe_limit)).all()
    result = []
    for item in accounts:
        profile = db.scalar(select(Profile).where(Profile.account_id == item.id))
        result.append({"account_id":item.id,"email":item.email,"role":item.role,
            "display_name":profile.display_name if profile else "",
            "level":profile.level if profile else 0,"faction":profile.faction if profile else "",
            "job":profile.job if profile else "","wanted":profile.wanted if profile else 0,
            "online":live_world.is_online(item.id)})
    return result

@app.get("/admin/players/{target_account_id}")
def admin_player_detail(target_account_id: int, actor: Account = Depends(admin_account), db: Session = Depends(db_dep)):
    target = db.get(Account, target_account_id)
    if not target: raise HTTPException(404, "Player not found")
    profile = db.scalar(select(Profile).where(Profile.account_id == target.id))
    state = db.get(PlayerState, target.id)
    punishments = db.scalars(select(Punishment).where(Punishment.target_account_id == target.id).order_by(Punishment.id.desc()).limit(20)).all()
    return {"account_id":target.id,"email":target.email,"role":target.role,
        "profile":{"display_name":profile.display_name,"level":profile.level,"xp":profile.xp,"cash":profile.cash,"bank":profile.bank,"faction":profile.faction,"job":profile.job,"wanted":profile.wanted,"jail_until":profile.jail_until} if profile else None,
        "online":live_world.is_online(target.id),
        "last_position":{"x":state.x,"y":state.y,"z":state.z,"heading":state.heading} if state else None,
        "recent_punishments":[{"action":p.action,"reason":p.reason,"active":p.active,"expires_at":p.expires_at} for p in punishments]}

@app.post("/admin/players/teleport")
async def admin_teleport(data: AdminTeleportIn, actor: Account = Depends(admin_account), db: Session = Depends(db_dep)):
    target = db.get(Account, data.target_account_id)
    if not target: raise HTTPException(404, "Player not found")
    state = db.get(PlayerState, target.id)
    if state is None:
        state = PlayerState(account_id=target.id,x=data.x,y=data.y,z=data.z)
        db.add(state)
    else:
        state.x,state.y,state.z=data.x,data.y,data.z
    profile = db.scalar(select(Profile).where(Profile.account_id == target.id))
    if profile: profile.last_x,profile.last_y,profile.last_z=data.x,data.y,data.z
    db.add(AdminAudit(actor_account_id=actor.id,target_account_id=target.id,action="teleport",reason="Admin teleport to configured coordinates"))
    db.commit()
    await live_world.notify_account(target.id,{"type":"admin_teleport","x":data.x,"y":data.y,"z":data.z})
    return {"success":True,"target_account_id":target.id,"online":live_world.is_online(target.id),"position":[data.x,data.y,data.z]}

# V15: persistent phone inbox, crafting, achievements and player-to-player market.
PHONE_MESSAGE_COOLDOWN_SECONDS = 3

@app.post("/phone/messages")
def phone_send(data: PhoneMessageIn, account: Account = Depends(current_account), db: Session = Depends(serialized_write_db_dep)):
    body = data.message.strip()
    if not body:
        raise HTTPException(400, "Message cannot be empty")
    recipient = db.scalar(select(Account).where(Account.id == data.recipient_account_id))
    if data.recipient_account_id == account.id or not recipient or recipient.server_id != account.server_id:
        raise HTTPException(404, "Recipient not found")
    sender_profile = db.scalar(select(Profile).where(Profile.account_id == account.id).with_for_update())
    if not sender_profile:
        raise HTTPException(404, "Sender profile not found")
    now = datetime.now(timezone.utc)
    recent = db.scalar(select(PhoneMessage).where(PhoneMessage.sender_id == account.id).order_by(PhoneMessage.id.desc()).limit(1))
    if recent and (now - recent.created_at.replace(tzinfo=timezone.utc)).total_seconds() < PHONE_MESSAGE_COOLDOWN_SECONDS:
        raise HTTPException(429, "Please wait before sending another message")
    row = PhoneMessage(sender_id=account.id, recipient_id=data.recipient_account_id, body=body)
    db.add(row); db.commit(); db.refresh(row)
    return {"success": True, "message_id": row.id, "created_at": row.created_at.isoformat()}

@app.get("/phone/messages")
def phone_inbox(unread_only: bool = False, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    query = select(PhoneMessage).where((PhoneMessage.sender_id == account.id) | (PhoneMessage.recipient_id == account.id))
    if unread_only: query = query.where(PhoneMessage.recipient_id == account.id, PhoneMessage.read_at.is_(None))
    rows = db.scalars(query.order_by(PhoneMessage.id.desc()).limit(100)).all()
    return [{"id":r.id,"sender_id":r.sender_id,"recipient_id":r.recipient_id,"message":r.body,"read":r.read_at is not None,"created_at":r.created_at.isoformat()} for r in reversed(rows)]

@app.post("/phone/messages/{message_id}/read")
def phone_mark_read(message_id: int, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    row = db.get(PhoneMessage, message_id)
    if not row or row.recipient_id != account.id: raise HTTPException(404, "Message not found")
    if row.read_at is None: row.read_at = datetime.now(timezone.utc); db.commit()
    return {"success": True, "read": True}

CRAFT_RECIPES = {
    "basic_medkit": {"requires": {"bandage": 2, "water": 1}, "gives": {"medkit": 1}, "label": "حقيبة إسعاف بسيطة"},
    "repair_kit": {"requires": {"metal_scrap": 3, "toolbox": 1}, "gives": {"repair_kit": 1}, "label": "عدة إصلاح"},
    "sandwich": {"requires": {"bread": 1, "water": 1}, "gives": {"sandwich": 2}, "label": "شطيرتان"},
}

@app.get("/crafting/recipes")
def crafting_recipes(account: Account = Depends(current_account)):
    return [{"recipe_id":k,"name":v["label"],"requires":v["requires"],"gives":v["gives"]} for k,v in CRAFT_RECIPES.items()]

@app.post("/crafting/craft")
def crafting_craft(data: CraftIn, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    recipe = CRAFT_RECIPES.get(data.recipe_id)
    if not recipe: raise HTTPException(404, "Recipe not found")
    rows = {r.item_id:r for r in db.scalars(select(PlayerItem).where(PlayerItem.account_id == account.id)).all()}
    for item_id, needed in recipe["requires"].items():
        if not rows.get(item_id) or rows[item_id].quantity < needed * data.quantity:
            raise HTTPException(400, "Missing crafting materials: " + item_id)
    for item_id, needed in recipe["requires"].items():
        rows[item_id].quantity -= needed * data.quantity
        if rows[item_id].quantity == 0: db.delete(rows[item_id])
    for item_id, amount in recipe["gives"].items():
        output = rows.get(item_id)
        if output: output.quantity += amount * data.quantity
        else: db.add(PlayerItem(account_id=account.id,item_id=item_id,quantity=amount*data.quantity))
    db.commit()
    return {"success":True,"crafted":recipe["gives"],"quantity":data.quantity}

ACHIEVEMENT_CATALOG = {
    "first_job": (250, 50, "أول وظيفة"),
    "social_butterfly": (500, 100, "تكوين صداقات"),
    "first_property": (1500, 250, "أول عقار"),
    "first_vehicle": (1000, 150, "أول مركبة"),
    "law_abiding": (300, 75, "مواطن ملتزم"),
    "veteran_10": (2500, 500, "مخضرم المستوى 10"),
}

@app.get("/progression/achievements")
def progression_achievements(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    unlocked = {r.achievement_key:r for r in db.scalars(select(Achievement).where(Achievement.account_id == account.id)).all()}
    return [{"key":k,"name":v[2],"reward_cash":v[0],"reward_xp":v[1],"unlocked":k in unlocked,"unlocked_at":unlocked[k].unlocked_at.isoformat() if k in unlocked else None} for k,v in ACHIEVEMENT_CATALOG.items()]

@app.post("/progression/achievements/{achievement_key}/claim")
def progression_claim(achievement_key: str, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    reward = ACHIEVEMENT_CATALOG.get(achievement_key)
    if not reward: raise HTTPException(404, "Achievement not found")
    if db.scalar(select(Achievement).where(Achievement.account_id == account.id, Achievement.achievement_key == achievement_key)):
        raise HTTPException(409, "Achievement already claimed")
    profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
    if not profile: raise HTTPException(404, "Profile missing")
    eligible = {
        "first_job": db.scalar(select(JobRun).where(JobRun.account_id == account.id, JobRun.status == "completed")) is not None,
        "social_butterfly": db.scalar(select(Friendship).where(((Friendship.requester_id == account.id) | (Friendship.addressee_id == account.id)), Friendship.status == "accepted")) is not None,
        "first_property": db.scalar(select(OwnedProperty).where(OwnedProperty.owner_account_id == account.id)) is not None,
        "first_vehicle": db.scalar(select(OwnedVehicle).where(OwnedVehicle.owner_account_id == account.id)) is not None,
        "law_abiding": profile.wanted == 0,
        "veteran_10": profile.level >= 10,
    }
    if not eligible[achievement_key]: raise HTTPException(400, "Achievement requirements not met")
    cash, xp, _ = reward
    profile.cash += cash; profile.xp += xp
    while profile.xp >= profile.level * 1000:
        profile.xp -= profile.level * 1000; profile.level += 1
    db.add(Achievement(account_id=account.id,achievement_key=achievement_key,reward_cash=cash,reward_xp=xp))
    db.add(WalletTransaction(account_id=account.id,amount=cash,kind="achievement",reason=achievement_key))
    db.commit()
    return {"success":True,"cash_reward":cash,"xp_reward":xp,"level":profile.level,"xp":profile.xp}

@app.post("/market/trades")
def market_create(data: TradeCreateIn, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    item = db.scalar(select(PlayerItem).where(PlayerItem.account_id == account.id, PlayerItem.item_id == data.item_id))
    if not item or item.quantity < data.quantity: raise HTTPException(400, "Insufficient item quantity")
    item.quantity -= data.quantity
    if item.quantity == 0: db.delete(item)
    listing = TradeListing(seller_id=account.id,item_id=data.item_id,quantity=data.quantity,price=data.price)
    db.add(listing); db.commit(); db.refresh(listing)
    return {"success":True,"listing_id":listing.id,"status":listing.status}

@app.get("/market/trades")
def market_list(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    rows = db.scalars(select(TradeListing).where(TradeListing.status == "active").order_by(TradeListing.id.desc()).limit(100)).all()
    return [{"id":r.id,"seller_id":r.seller_id,"item_id":r.item_id,"quantity":r.quantity,"price":r.price,"created_at":r.created_at.isoformat()} for r in rows]

@app.post("/market/trades/{listing_id}/buy")
def market_buy(listing_id: int, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    listing = db.scalar(select(TradeListing).where(TradeListing.id == listing_id).with_for_update())
    if not listing or listing.status != "active": raise HTTPException(404, "Active listing not found")
    if listing.seller_id == account.id: raise HTTPException(400, "Cannot buy your own listing")
    buyer = db.scalar(select(Profile).where(Profile.account_id == account.id).with_for_update())
    seller = db.scalar(select(Profile).where(Profile.account_id == listing.seller_id).with_for_update())
    if not buyer or not seller or buyer.bank < listing.price: raise HTTPException(400, "Insufficient bank balance")
    buyer.bank -= listing.price; seller.bank += listing.price; listing.status = "sold"; listing.buyer_id = account.id
    item = db.scalar(select(PlayerItem).where(PlayerItem.account_id == account.id, PlayerItem.item_id == listing.item_id))
    if item: item.quantity += listing.quantity
    else: db.add(PlayerItem(account_id=account.id,item_id=listing.item_id,quantity=listing.quantity))
    db.add(WalletTransaction(account_id=account.id,amount=-listing.price,kind="market_purchase",reason=f"listing:{listing.id}"))
    db.add(WalletTransaction(account_id=listing.seller_id,amount=listing.price,kind="market_sale",reason=f"listing:{listing.id}"))
    db.commit()
    return {"success":True,"listing_id":listing.id,"bank_balance":buyer.bank,"item_id":listing.item_id,"quantity":listing.quantity}

@app.post("/market/trades/{listing_id}/cancel")
def market_cancel(listing_id: int, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    listing = db.get(TradeListing, listing_id)
    if not listing or listing.seller_id != account.id or listing.status != "active": raise HTTPException(404, "Active listing not found")
    listing.status = "cancelled"
    item = db.scalar(select(PlayerItem).where(PlayerItem.account_id == account.id, PlayerItem.item_id == listing.item_id))
    if item: item.quantity += listing.quantity
    else: db.add(PlayerItem(account_id=account.id,item_id=listing.item_id,quantity=listing.quantity))
    db.commit()
    return {"success":True,"returned_item":listing.item_id,"quantity":listing.quantity}


# V18: server-side zone policy. Coordinates are read from persisted player states, never from this request.
def _zone_for_position(db: Session, state: Optional[PlayerState]):
    if state is None:
        return None
    zones = db.scalars(select(WorldZone).where(WorldZone.active == True).order_by(WorldZone.radius.asc())).all()
    for zone in zones:
        dx = state.x - zone.center_x
        dy = state.y - zone.center_y
        dz = state.z - zone.center_z
        if dx*dx + dy*dy + dz*dz <= zone.radius*zone.radius:
            return zone
    return None

@app.post("/admin/world-zones")
def admin_create_world_zone(data: WorldZoneIn, actor: Account = Depends(admin_account), db: Session = Depends(db_dep)):
    if db.scalar(select(WorldZone).where(WorldZone.zone_key == data.zone_key)):
        raise HTTPException(409, "Zone key already exists")
    zone = WorldZone(zone_key=data.zone_key, display_name=data.display_name.strip(), zone_type=data.zone_type,
                     center_x=data.x, center_y=data.y, center_z=data.z, radius=data.radius,
                     active=data.active, created_by=actor.id)
    db.add(zone); db.flush()
    db.add(AdminAudit(actor_account_id=actor.id, target_account_id=None, action="zone_create", reason=f"{zone.zone_key}:{zone.zone_type}", duration_seconds=0))
    db.commit(); db.refresh(zone)
    return {"success":True,"zone":_zone_payload(zone)}

def _zone_payload(zone: WorldZone):
    return {"id":zone.id,"zone_key":zone.zone_key,"display_name":zone.display_name,"zone_type":zone.zone_type,
            "center":[zone.center_x,zone.center_y,zone.center_z],"radius":zone.radius,"active":zone.active}

@app.get("/world-zones")
def list_world_zones(db: Session = Depends(db_dep)):
    rows = db.scalars(select(WorldZone).where(WorldZone.active == True).order_by(WorldZone.id)).all()
    return {"zones":[_zone_payload(z) for z in rows],"policy":{"safe":"لا يسمح بالاعتداء","public":"منطقة عامة؛ لا يسمح بالاعتداء","red":"منطقة خطرة؛ يسمح بالقتال وفق قواعد اللعبة"}}

@app.patch("/admin/world-zones/{zone_id}")
def admin_update_world_zone(zone_id: int, data: WorldZoneIn, actor: Account = Depends(admin_account), db: Session = Depends(db_dep)):
    zone = db.get(WorldZone, zone_id)
    if not zone: raise HTTPException(404, "Zone not found")
    duplicate = db.scalar(select(WorldZone).where(WorldZone.zone_key == data.zone_key, WorldZone.id != zone_id))
    if duplicate: raise HTTPException(409, "Zone key already exists")
    zone.zone_key=data.zone_key; zone.display_name=data.display_name.strip(); zone.zone_type=data.zone_type
    zone.center_x=data.x; zone.center_y=data.y; zone.center_z=data.z; zone.radius=data.radius; zone.active=data.active
    db.add(AdminAudit(actor_account_id=actor.id, target_account_id=None, action="zone_update", reason=f"{zone.zone_key}:{zone.zone_type}:active={zone.active}", duration_seconds=0))
    db.commit(); db.refresh(zone)
    return {"success":True,"zone":_zone_payload(zone)}

@app.get("/world-zones/me")
def my_world_zone(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    state = db.get(PlayerState, account.id)
    zone = _zone_for_position(db, state)
    return {"inside_zone":zone is not None,"zone":_zone_payload(zone) if zone else None,
            "combat_allowed":bool(zone and zone.zone_type == "red"),"position_source":"server_saved_player_state"}

@app.post("/combat/authorize")
def authorize_pvp(data: CombatAuthorizeIn, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    if data.target_account_id == account.id: raise HTTPException(400, "Cannot target yourself")
    if not db.get(Account, data.target_account_id): raise HTTPException(404, "Target player not found")
    attacker_state = db.get(PlayerState, account.id)
    target_state = db.get(PlayerState, data.target_account_id)
    attacker_zone = _zone_for_position(db, attacker_state)
    target_zone = _zone_for_position(db, target_state)
    allowed = bool(attacker_zone and target_zone and attacker_zone.id == target_zone.id and attacker_zone.zone_type == "red")
    reason = "both_players_inside_same_active_red_zone" if allowed else "pvp_requires_both_players_inside_same_red_zone"
    db.add(ZoneSecurityLog(actor_account_id=account.id,target_account_id=data.target_account_id,
                           zone_id=attacker_zone.id if attacker_zone else None,action=data.action,
                           decision="allowed" if allowed else "blocked",reason=reason))
    db.commit()
    if not allowed: raise HTTPException(403, "القتال مسموح فقط عندما يكون اللاعبان داخل نفس المنطقة الحمراء")
    return {"authorized":True,"zone":_zone_payload(attacker_zone),"logged":True}

@app.get("/admin/world-zones/security-log")
def admin_zone_security_log(limit: int = 100, actor: Account = Depends(admin_account), db: Session = Depends(db_dep)):
    rows = db.scalars(select(ZoneSecurityLog).order_by(ZoneSecurityLog.id.desc()).limit(max(1,min(limit,500)))).all()
    return [{"id":r.id,"actor":r.actor_account_id,"target":r.target_account_id,"zone_id":r.zone_id,
             "action":r.action,"decision":r.decision,"reason":r.reason,"created_at":r.created_at.isoformat()} for r in rows]
# V22 cumulative economy, civic jobs, property rentals, businesses, and auditable money.
import uuid
from sqlalchemy import event

JOB_CATALOG_V22 = {
 "taxi_driver":("سائق أجرة","موقف سيارات الأجرة","مطار ← وسط المدينة",95,185,1,["استلام راكب","توصيل الراكب"]),
 "bus_driver":("سائق حافلة","محطة الحافلات المركزية","المحطة ← الجامعة ← الميناء",130,240,1,["مرّ بالمحطة الجامعية","أكمل الجولة"]),
 "delivery_driver":("توصيل الطلبات","مركز التوصيل","المتجر ← الحي السكني",90,190,1,["استلم الطرد","سلّم الطرد"]),
 "trucker":("نقل البضائع","مستودع الميناء","الميناء ← المنطقة الصناعية",180,340,2,["حمّل الشحنة","سلّم الشحنة"]),
 "mechanic":("ميكانيكي","ورشة المدينة","الورشة ← موقع المركبة المعطلة",150,280,2,["افحص المركبة","أكمل الإصلاح"]),
 "medic":("مسعف","المستشفى المركزي","المستشفى ← نقطة البلاغ",160,300,2,["استلم نداء الإسعاف","أكمل الاستجابة"]),
 "cleaner":("عامل نظافة","مستودع البلدية","ساحة البلدية ← الحديقة العامة",75,145,1,["نظّف الموقع الأول","نظّف الموقع الثاني"]),
 "farmer":("مزارع","مزارع الوادي","الحقل ← سوق المزارعين",100,205,1,["احصد المحصول","ورّد المحصول"]),
 "miner":("عامل مناجم","منجم التلال","المنجم ← مصنع الصهر",155,310,2,["استخرج الخام","ورّد الخام"]),
 "builder":("عامل بناء","مكتب المقاولات","موقع البناء ← مستودع المواد",145,290,2,["استلم المواد","أنجز مرحلة البناء"]),
 "government":("موظف حكومي","مبنى البلدية","البلدية ← مكتب الخدمات",170,320,3,["استقبل معاملة","أنجز المعاملة"]),
 "pilot":("طيار مدني","مطار المدينة","المطار ← مطار الساحل",280,520,4,["أكمل فحص ما قبل الرحلة","أكمل مسار الرحلة"]),
 "courier_bike":("مندوب دراجة","سوق المدينة","السوق ← الحي القديم",80,170,1,["استلم الطلب","سلّم الطلب"]),
 "security":("حارس أمن","مركز الأمن الخاص","المركز ← نقطة الحراسة",130,250,2,["استلم الموقع","أكمل الدورية"]),
 "street_racer":("متسابق سيارات","حلبة سباقات المدينة","منطقة الفحص الفني ← بوابة الانطلاق ← نقاط المسار ← خط النهاية",140,320,2,["اجتياز فحص المركبة والسلامة","الانطلاق بعد إشارة السباق","اجتياز نقاط المسار بالترتيب","عبور خط النهاية وتسجيل الزمن"]),
}

# Server-owned GPS checkpoints for every civilian job. Street racing is handled
# by the dedicated weekly race system, never by generic job progress.
JOB_STAGE_WAYPOINTS_V22 = {
    "taxi_driver": [
        {"name": "موقف سيارات الأجرة بالمطار", "x": 4250.0, "z": -300.0},
        {"name": "وسط المدينة — المسرح", "x": 62.0, "z": 14.0},
    ],
    "bus_driver": [
        {"name": "مأوى الحافلات وسط المدينة", "x": -82.0, "z": -18.0},
        {"name": "محطة الميناء", "x": -4050.0, "z": 600.0},
    ],
    "delivery_driver": [
        {"name": "شارع المطاعم", "x": 150.0, "z": -100.0},
        {"name": "سوق السيارات وسط المدينة", "x": -14.0, "z": -14.0},
    ],
    "trucker": [
        {"name": "مجمع الميناء", "x": -4200.0, "z": 0.0},
        {"name": "ساحة الحاويات", "x": -4050.0, "z": 600.0},
    ],
    "mechanic": [
        {"name": "معرض السيارات القياسي", "x": 112.0, "z": 30.0},
        {"name": "مزاد المركبات", "x": -120.0, "z": -20.0},
    ],
    "medic": [
        {"name": "المستشفى المركزي", "x": 0.0, "z": -1362.0},
        {"name": "عيادة الإسعاف", "x": 180.0, "z": -1362.0},
    ],
    "cleaner": [
        {"name": "ملحق البلدية", "x": 500.0, "z": -800.0},
        {"name": "حديقة السوق القديم", "x": 125.0, "z": -125.0},
    ],
    "farmer": [
        {"name": "مشتل السوق القديم", "x": 125.0, "z": -125.0},
        {"name": "مركز توريد المنتجات — شارع المطاعم", "x": 150.0, "z": -100.0},
    ],
    "miner": [
        {"name": "منطقة الجبال", "x": -2800.0, "z": -2800.0},
        {"name": "الساحة الصناعية", "x": -3300.0, "z": -3300.0},
    ],
    "builder": [
        {"name": "الساحة الصناعية", "x": -3300.0, "z": -3300.0},
        {"name": "ملحق البلدية", "x": 500.0, "z": -800.0},
    ],
    "government": [
        {"name": "ملحق البلدية", "x": 500.0, "z": -800.0},
        {"name": "مقر البرلمان", "x": 900.0, "z": -800.0},
    ],
    "pilot": [
        {"name": "حظيرة الطائرات", "x": 3900.0, "z": -300.0},
        {"name": "مبنى المطار الدولي", "x": 4250.0, "z": -300.0},
    ],
    "courier_bike": [
        {"name": "سوق السيارات وسط المدينة", "x": -14.0, "z": -14.0},
        {"name": "شارع المطاعم", "x": 150.0, "z": -100.0},
    ],
    "security": [
        {"name": "مقر الشرطة", "x": -2800.0, "z": 2800.0},
        {"name": "مقر الحرس الجمهوري", "x": 2750.0, "z": -4075.0},
    ],
}
JOB_STAGE_WAYPOINT_RADIUS_V22 = 18.0
JOB_STAGE_POSE_MAX_AGE_SECONDS_V22 = 12.0


def _v22_waypoint_payload(job_id: str, stage_index: int):
    route = JOB_STAGE_WAYPOINTS_V22.get(job_id, [])
    if stage_index < 0 or stage_index >= len(route):
        return None
    point = route[stage_index]
    return {
        "stage": stage_index + 1,
        "name": point["name"],
        "x": float(point["x"]),
        "z": float(point["z"]),
        "radius_m": JOB_STAGE_WAYPOINT_RADIUS_V22,
    }


def _v22_current_world_position(account_id: int):
    session = live_world.by_account.get(account_id)
    if not session:
        return None
    room, ws = session
    entry = live_world.rooms.get(room, {}).get(account_id)
    if not entry or entry.get("ws") is not ws:
        return None
    state = entry.get("state")
    last_pose = live_world.last_pose.get(account_id)
    if not state or not last_pose:
        return None
    age = time.monotonic() - float(last_pose[3])
    if age > JOB_STAGE_POSE_MAX_AGE_SECONDS_V22:
        return None
    return {"x": float(state.get("x", 0.0)), "z": float(state.get("z", 0.0)), "age": age}


class V22EconomyAudit(Base):
    __tablename__="v22_economy_audit"
    id: Mapped[int]=mapped_column(Integer,primary_key=True)
    reference: Mapped[str]=mapped_column(String(64),unique=True,index=True)
    account_id: Mapped[int]=mapped_column(ForeignKey("accounts.id"),index=True)
    actor_account_id: Mapped[Optional[int]]=mapped_column(Integer,nullable=True)
    currency: Mapped[str]=mapped_column(String(8))
    pocket: Mapped[str]=mapped_column(String(12))
    delta: Mapped[int]=mapped_column(Integer)
    before_balance: Mapped[int]=mapped_column(Integer)
    after_balance: Mapped[int]=mapped_column(Integer)
    kind: Mapped[str]=mapped_column(String(32),index=True)
    memo: Mapped[str]=mapped_column(String(180))
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
class V22JobProgress(Base):
    __tablename__="v22_job_progress"
    id: Mapped[int]=mapped_column(Integer,primary_key=True)
    run_id: Mapped[int]=mapped_column(ForeignKey("job_runs.id"),index=True)
    stage: Mapped[str]=mapped_column(String(40))
    reference: Mapped[str]=mapped_column(String(64),unique=True)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
class V22Rental(Base):
    __tablename__="v22_rentals"
    id: Mapped[int]=mapped_column(Integer,primary_key=True)
    property_id: Mapped[int]=mapped_column(ForeignKey("owned_properties.id"),index=True)
    landlord_id: Mapped[int]=mapped_column(ForeignKey("accounts.id"),index=True)
    tenant_id: Mapped[int]=mapped_column(ForeignKey("accounts.id"),index=True)
    weekly_rent: Mapped[int]=mapped_column(Integer)
    expires_at: Mapped[int]=mapped_column(Integer)
    status: Mapped[str]=mapped_column(String(16),default="active",index=True)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
class V22BusinessEmployee(Base):
    __tablename__="v22_business_employees"
    id: Mapped[int]=mapped_column(Integer,primary_key=True)
    business_id: Mapped[int]=mapped_column(ForeignKey("business_ownership.id"),index=True)
    account_id: Mapped[int]=mapped_column(ForeignKey("accounts.id"),index=True)
    role: Mapped[str]=mapped_column(String(24),default="staff")
    salary: Mapped[int]=mapped_column(Integer,default=0)
    active: Mapped[bool]=mapped_column(default=True)
    __table_args__=(UniqueConstraint("business_id","account_id",name="uq_v22_business_employee"),)
class V22BusinessStock(Base):
    __tablename__="v22_business_stock"
    id: Mapped[int]=mapped_column(Integer,primary_key=True)
    business_id: Mapped[int]=mapped_column(ForeignKey("business_ownership.id"),index=True)
    item_id: Mapped[str]=mapped_column(String(40))
    quantity: Mapped[int]=mapped_column(Integer,default=0)
    __table_args__=(UniqueConstraint("business_id","item_id",name="uq_v22_business_stock"),)
class V22Invoice(Base):
    __tablename__="v22_invoices"
    id: Mapped[int]=mapped_column(Integer,primary_key=True)
    issuer_id: Mapped[int]=mapped_column(ForeignKey("accounts.id"),index=True)
    payer_id: Mapped[int]=mapped_column(ForeignKey("accounts.id"),index=True)
    business_id: Mapped[Optional[int]]=mapped_column(ForeignKey("business_ownership.id"),nullable=True)
    amount: Mapped[int]=mapped_column(Integer)
    memo: Mapped[str]=mapped_column(String(160))
    status: Mapped[str]=mapped_column(String(16),default="open",index=True)
    due_at: Mapped[int]=mapped_column(Integer)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
class V22Input(BaseModel):
    idempotency_key: str=Field(min_length=12,max_length=64)
class V22TransferIn(V22Input): recipient_account_id:int=Field(gt=0); amount:int=Field(gt=0,le=1000000); from_pocket:str=Field(default="bank",pattern="^(cash|bank)$"); to_pocket:str=Field(default="bank",pattern="^(cash|bank)$"); memo:str=Field(default="تحويل لاعب",max_length=120)
class V22JobStartIn(BaseModel): job_id:str=Field(min_length=2,max_length=32)
class V22JobProgressIn(V22Input): run_id:int=Field(gt=0); stage:str=Field(min_length=1,max_length=40)
class V22RentIn(V22Input): tenant_id:int=Field(gt=0); weekly_rent:int=Field(gt=50,le=50000)
class V22InvoiceIn(BaseModel): payer_id:int=Field(gt=0); amount:int=Field(gt=1,le=500000); memo:str=Field(min_length=2,max_length=160)
class V22HireIn(BaseModel): account_id:int=Field(gt=0); salary:int=Field(ge=50,le=50000); role:str=Field(default="staff",pattern="^(staff|manager)$")
class V22StockIn(BaseModel): item_id:str=Field(min_length=2,max_length=40); quantity:int=Field(gt=0,le=10000)
class V22TradeIn(BaseModel): recipient_account_id:int=Field(gt=0); amount:int=Field(gt=0,le=1000000)

# Global ORM guard: every persisted cash/bank mutation, including older V21 codepaths,
# receives immutable before/after evidence in the same database transaction.
@event.listens_for(Session,"before_flush")
def _v22_audit_profile_balance_changes(session, flush_context, instances):
    if session.info.get("v22_auditing"): return
    session.info["v22_auditing"]=True
    try:
        for obj in list(session.dirty):
            if not isinstance(obj,Profile): continue
            for pocket in ("cash","bank"):
                hist=__import__("sqlalchemy").inspect(obj).attrs[pocket].history
                if hist.has_changes() and hist.deleted and hist.added:
                    before,after=int(hist.deleted[0]),int(hist.added[0])
                    if before!=after:
                        if after < 0 or after > 2_000_000_000:
                            raise HTTPException(409,"Balance mutation rejected by V22 wallet bounds")
                        session.add(V22EconomyAudit(reference="V22-"+uuid.uuid4().hex,account_id=obj.account_id,actor_account_id=session.info.get("actor_account_id"),currency="USD",pocket=pocket,delta=after-before,before_balance=before,after_balance=after,kind="balance_mutation",memo="تسجيل تلقائي لتغيير رصيد"))
    finally: session.info.pop("v22_auditing",None)

def _v22_money(session, profile, pocket, delta, kind, memo, actor_id=None):
    if pocket not in ("cash","bank") or not isinstance(delta,int) or delta==0: raise HTTPException(400,"Invalid monetary posting")
    before=int(getattr(profile,pocket)); after=before+delta
    if after<0 or after>2_000_000_000: raise HTTPException(400,"Insufficient funds or wallet cap exceeded")
    setattr(profile,pocket,after)
    session.add(V22EconomyAudit(reference="V22-"+uuid.uuid4().hex,account_id=profile.account_id,actor_account_id=actor_id,currency="USD",pocket=pocket,delta=delta,before_balance=before,after_balance=after,kind=kind,memo=memo[:180]))
    return after

def _v22_profile(db, account_id):
    return db.scalar(select(Profile).where(Profile.account_id==account_id).with_for_update())

@app.get("/v22/economy/account")
def v22_account(account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    p=_v22_profile(db,account.id)
    return {"cash":p.cash,"bank":p.bank,"currency":"USD","tax_rate":0.05,"transaction_policy":"all_profile_balance_changes_audited"}
@app.get("/v22/economy/ledger")
def v22_ledger(limit:int=100,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    rows=db.scalars(select(V22EconomyAudit).where(V22EconomyAudit.account_id==account.id).order_by(V22EconomyAudit.id.desc()).limit(max(1,min(limit,200)))).all()
    return [dict(reference=r.reference,currency=("USD" if r.currency in ("WCR","USD") else r.currency),pocket=r.pocket,delta=r.delta,before=r.before_balance,after=r.after_balance,kind=r.kind,memo=r.memo,created_at=r.created_at.isoformat()) for r in rows]
@app.post("/v22/economy/transfer")
def v22_transfer(data:V22TransferIn,account:Account=Depends(current_account),db:Session=Depends(serialized_write_db_dep)):
    # Idempotency is enforced by the audit reference, and both sides commit together.
    ref="V22-XFER-"+data.idempotency_key
    request_fingerprint=f"to:{data.recipient_account_id}|amount:{data.amount}|from:{data.from_pocket}|to:{data.to_pocket}|memo:{data.memo}"
    existing=db.scalar(select(V22EconomyAudit).where(V22EconomyAudit.reference==ref))
    if existing:
        if existing.actor_account_id!=account.id or existing.memo!=request_fingerprint:
            raise HTTPException(409,"Idempotency key already used for a different transfer")
        return {"success":True,"reference":ref,"duplicate":True}
    if account.id==data.recipient_account_id: raise HTTPException(400,"Cannot transfer to yourself")
    recipient_account = db.scalar(select(Account).where(Account.id == data.recipient_account_id))
    if not recipient_account or recipient_account.server_id != account.server_id:
        raise HTTPException(404, "Recipient profile not found on this server")
    payer=_v22_profile(db,account.id); payee=_v22_profile(db,data.recipient_account_id)
    if not payer or not payee: raise HTTPException(404,"Account profile not found")
    if data.amount>50000: raise HTTPException(400,"Per-transfer anti-inflation limit is 50000")
    _v22_money(db,payer,data.from_pocket,-data.amount,"player_transfer",data.memo,account.id)
    _v22_money(db,payee,data.to_pocket,data.amount,"player_transfer",data.memo,account.id)
    db.add(V22EconomyAudit(reference=ref,account_id=account.id,actor_account_id=account.id,currency="USD",pocket="bank",delta=0,before_balance=payer.bank,after_balance=payer.bank,kind="transfer_reference",memo=request_fingerprint))
    db.commit(); return {"success":True,"reference":ref,"amount":data.amount,"tax":0}
@app.get("/v22/jobs")
def v22_jobs():
    return [{"id":k,"name":v[0],"location":v[1],"route":v[2],"pay_min":v[3],"pay_max":v[4],"min_level":v[5],"stages":v[6],"progression":"rank increases every 10 completed tasks; +3% pay per rank capped at 30%"} for k,v in JOB_CATALOG_V22.items()]
@app.get("/v22/jobs/me")
def v22_my_job(account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    profile=_v22_profile(db,account.id)
    # Retire legacy fishing jobs without leaving players locked in an active run.
    legacy_runs=db.scalars(select(JobRun).where(JobRun.account_id==account.id,JobRun.job_id=="fisher",JobRun.status=="active")).all()
    changed=bool(legacy_runs)
    for legacy_run in legacy_runs:
        legacy_run.status="cancelled"
        legacy_run.completed_at=int(time.time())
    if profile.job == "fisher":
        profile.job = "Unemployed"
        changed=True
    if changed:
        db.commit()
    run=db.scalar(select(JobRun).where(JobRun.account_id==account.id,JobRun.status=="active"))
    active_stages=db.query(V22JobProgress).filter(V22JobProgress.run_id==run.id).count() if run else 0
    required_stages=len(JOB_CATALOG_V22.get(run.job_id,(None,None,None,0,0,0,[]))[6]) if run else 0
    now_utc = datetime.now(timezone.utc)
    day_start = int(now_utc.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
    daily_runs = db.scalars(select(JobRun).where(
        JobRun.account_id == account.id,
        JobRun.status == "completed",
        JobRun.completed_at >= day_start,
    )).all()
    total_completed = db.query(JobRun).filter(JobRun.account_id==account.id,JobRun.status=="completed").count()
    return {
        "job_id":profile.job,
        "active_run":run.id if run else None,
        "active_stages":active_stages,
        "required_stages":required_stages,
        "next_stage":active_stages+1 if run else None,
        "completed":total_completed,
        "daily_completed":len(daily_runs),
        "daily_limit":8,
        "daily_remaining":max(0, 8-len(daily_runs)),
        "daily_earnings":sum(int(item.reward or 0) for item in daily_runs),
        "career_rank":1 + total_completed // 10,
        "career_progress":total_completed % 10,
        "career_next_rank_at":10 - (total_completed % 10),
        "next_waypoint": _v22_waypoint_payload(run.job_id, active_stages) if run else None,
    }
@app.post("/v22/jobs/accept")
def v22_accept_job(data:V22JobStartIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    if data.job_id not in JOB_CATALOG_V22: raise HTTPException(404,"Unknown job")
    if data.job_id=="street_racer": raise HTTPException(409,"استخدم لوحة سباقات المدينة لاختيار سباق السيارات")
    p=_v22_profile(db,account.id); cat=JOB_CATALOG_V22[data.job_id]
    if p.level<cat[5]: raise HTTPException(403,"Character level is too low")
    # A running shift is bound to the job selected when it started. Prevent
    # switching careers mid-shift and changing the reward/stage contract.
    active_run=db.scalar(select(JobRun).where(JobRun.account_id==account.id,JobRun.status=="active"))
    if active_run:
        raise HTTPException(409,"Finish or abandon the active shift before changing jobs")
    p.job=data.job_id; db.commit(); return {"success":True,"job_id":data.job_id,"name":cat[0],"location":cat[1]}
@app.post("/v22/jobs/start")
def v22_start_job(account:Account=Depends(current_account),db:Session=Depends(serialized_write_db_dep)):
    p=_v22_profile(db,account.id); jid=p.job if p.job in JOB_CATALOG_V22 else None
    if not jid: raise HTTPException(400,"Choose an eligible V22 job first")
    if jid=="street_racer": raise HTTPException(409,"استخدم لوحة سباقات المدينة؛ لا تُحتسب مهنة السباق عبر مهام عامة")
    if db.scalar(select(JobRun).where(JobRun.account_id==account.id,JobRun.status=="active")): raise HTTPException(409,"A job run is already active")
    run=JobRun(account_id=account.id,job_id=jid,started_at=int(time.time())); db.add(run); db.commit(); db.refresh(run)
    return {"run_id":run.id,"job_id":jid,"location":JOB_CATALOG_V22[jid][1],"stages":JOB_CATALOG_V22[jid][6],"started_at":run.started_at,"first_waypoint":_v22_waypoint_payload(jid,0)}
JOB_STAGE_MIN_GAP_SECONDS = 8

@app.post("/v22/jobs/progress")
def v22_job_progress(data:V22JobProgressIn,account:Account=Depends(current_account),db:Session=Depends(serialized_write_db_dep)):
    # Lock the run while checking and appending its next stage. This prevents
    # concurrent requests from both advancing the same run at once on PostgreSQL.
    run=db.scalar(select(JobRun).where(JobRun.id==data.run_id).with_for_update())
    if not run or run.account_id!=account.id or run.status!="active": raise HTTPException(404,"Active job run not found")
    if run.job_id=="street_racer": raise HTTPException(409,"سباق السيارات لا يقبل مراحل الوظائف العامة؛ استخدم نقاط السباق المعتمدة")
    stages=JOB_CATALOG_V22.get(run.job_id,(None,None,None,0,0,0,[]))[6]
    done=db.scalars(select(V22JobProgress).where(V22JobProgress.run_id==run.id).order_by(V22JobProgress.id)).all()
    idx=len(done)
    if idx>=len(stages) or data.stage!=f"{idx+1}": raise HTTPException(409,"Submit the next server-defined stage number")
    route = JOB_STAGE_WAYPOINTS_V22.get(run.job_id, [])
    if idx >= len(route):
        raise HTTPException(409, "No server route is configured for this job stage")
    current_position = _v22_current_world_position(account.id)
    if current_position is None:
        raise HTTPException(409, detail={"message": "يجب الاتصال بالعالم وإرسال موقع حديث قبل اعتماد نقطة العمل", "reason": "fresh_world_pose_required"})
    waypoint = route[idx]
    distance = math.hypot(current_position["x"] - float(waypoint["x"]), current_position["z"] - float(waypoint["z"]))
    if distance > JOB_STAGE_WAYPOINT_RADIUS_V22:
        raise HTTPException(409, detail={"message": "أنت بعيد عن نقطة العمل المحددة على الخريطة", "distance_m": round(distance, 1), "required_radius_m": JOB_STAGE_WAYPOINT_RADIUS_V22})
    if done:
        last_stage=done[-1]
        last_created=last_stage.created_at
        if last_created.tzinfo is None:
            last_created=last_created.replace(tzinfo=timezone.utc)
        elapsed_since_stage=(datetime.now(timezone.utc)-last_created).total_seconds()
        if elapsed_since_stage<JOB_STAGE_MIN_GAP_SECONDS:
            retry_after=max(1,int(JOB_STAGE_MIN_GAP_SECONDS-elapsed_since_stage))
            raise HTTPException(429,detail={"message":"تم تسجيل المرحلة السابقة؛ انتظر قبل تسجيل المرحلة التالية","retry_after":retry_after})
    ref="V22-STAGE-"+data.idempotency_key
    if db.scalar(select(V22JobProgress).where(V22JobProgress.reference==ref)): raise HTTPException(409,"Stage already recorded")
    db.add(V22JobProgress(run_id=run.id,stage=str(idx+1),reference=ref)); db.commit()
    return {"success":True,"completed_stages":idx+1,"required_stages":len(stages),"stage_name":stages[idx],"next_waypoint":_v22_waypoint_payload(run.job_id,idx+1)}
@app.post("/v22/jobs/complete/{run_id}")
def v22_complete_job(run_id:int,account:Account=Depends(current_account),db:Session=Depends(serialized_write_db_dep)):
    run=db.scalar(select(JobRun).where(JobRun.id==run_id).with_for_update())
    if not run or run.account_id!=account.id: raise HTTPException(404,"Job run not found")
    if run.status!="active": raise HTTPException(409,"Job already completed")
    if run.job_id=="street_racer": raise HTTPException(409,"لا تُصرف مكافأة السباق عبر إكمال الوظائف العامة")
    # Serialize all paid completions for this account, not merely this run.
    # Locking only JobRun allows two different active runs to pass the daily
    # cap check concurrently and both issue a payout at the limit.
    p=_v22_profile(db,account.id)
    if not p:
        raise HTTPException(404,"Account profile not found")
    cat=JOB_CATALOG_V22.get(run.job_id)
    if not cat: raise HTTPException(400,"Unsupported legacy run")
    count=db.query(V22JobProgress).filter(V22JobProgress.run_id==run.id).count()
    if count<len(cat[6]) or int(time.time())-run.started_at<30: raise HTTPException(400,"Complete all work stages and minimum 30 seconds")
    day_start = int(datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
    daily_completed = db.query(JobRun).filter(
        JobRun.account_id == account.id,
        JobRun.status == "completed",
        JobRun.completed_at >= day_start,
    ).count()
    if daily_completed >= 8:
        raise HTTPException(429, detail={"message":"بلغت الحد اليومي لإكمال 8 ورديات مدفوعة","daily_limit":8,"retry_after_utc":"00:00"})
    completed=db.query(JobRun).filter(JobRun.account_id==account.id,JobRun.job_id==run.job_id,JobRun.status=="completed").count()
    rank=completed//10; reward=min(cat[4]*1.3,int((cat[3]+(account.id*17+run.id*13)%(cat[4]-cat[3]+1))*(1+min(.30,rank*.03))))
    _v22_money(db,p,"cash",reward,"job_salary",f"{run.job_id} run:{run.id}",account.id)
    p.xp+=max(5,reward//10); run.status="completed"; run.completed_at=int(time.time()); run.reward=reward
    db.add(WalletTransaction(account_id=account.id,amount=reward,kind="job_reward",reason=f"v22:{run.job_id}:{run.id}"))
    db.commit(); return {"success":True,"reward":reward,"cash":p.cash,"xp":p.xp,"rank":rank+1}
@app.post("/v22/jobs/abandon/{run_id}")
def v22_abandon_job(run_id:int,account:Account=Depends(current_account),db:Session=Depends(serialized_write_db_dep)):
    run=db.scalar(select(JobRun).where(JobRun.id==run_id).with_for_update())
    if not run or run.account_id!=account.id:
        raise HTTPException(404,"Job run not found")
    if run.status!="active":
        raise HTTPException(409,"Only an active shift can be abandoned")
    run.status="cancelled"
    run.completed_at=int(time.time())
    db.commit()
    return {"success":True,"run_id":run.id,"status":"cancelled","message":"تم إلغاء الوردية دون مكافأة"}

@app.post("/v22/properties/{property_id}/rent")
def v22_offer_rent(property_id:int,data:V22RentIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    prop=db.get(OwnedProperty,property_id)
    if not prop or prop.owner_account_id!=account.id: raise HTTPException(404,"Property not owned")
    if data.tenant_id==account.id or not db.get(Account,data.tenant_id): raise HTTPException(400,"Invalid tenant")
    rental=V22Rental(property_id=property_id,landlord_id=account.id,tenant_id=data.tenant_id,weekly_rent=data.weekly_rent,expires_at=int(time.time())+86400,status="pending")
    db.add(rental); db.commit(); db.refresh(rental); return {"rental_id":rental.id,"status":"pending","expires_at":rental.expires_at}
@app.post("/v22/properties/{property_id}/keys")
def v22_property_key(property_id:int,data:PropertyAccessIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    prop=db.get(OwnedProperty,property_id)
    if not prop or prop.owner_account_id!=account.id: raise HTTPException(404,"Property not owned")
    if not db.get(Account,data.account_id): raise HTTPException(404,"Player not found")
    row=db.scalar(select(PropertyAccess).where(PropertyAccess.property_id==property_id,PropertyAccess.account_id==data.account_id))
    if row: row.access_level=data.access_level
    else: db.add(PropertyAccess(property_id=property_id,account_id=data.account_id,access_level=data.access_level))
    db.commit(); return {"success":True,"account_id":data.account_id,"access_level":data.access_level}
@app.post("/v22/properties/{property_id}/sell")
def v22_sell_property(property_id:int,data:V22TradeIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    prop=db.scalar(select(OwnedProperty).where(OwnedProperty.id==property_id).with_for_update())
    buyer=_v22_profile(db,data.recipient_account_id); seller=_v22_profile(db,account.id)
    if not prop or prop.owner_account_id!=account.id: raise HTTPException(404,"Property not owned")
    if not buyer or data.recipient_account_id==account.id: raise HTTPException(404,"Buyer invalid")
    if data.amount>10000000: raise HTTPException(400,"Sale price exceeds cap")
    _v22_money(db,buyer,"bank",-data.amount,"property_sale",f"property:{property_id}",account.id)
    _v22_money(db,seller,"bank",data.amount,"property_sale",f"property:{property_id}",account.id)
    prop.owner_account_id=data.recipient_account_id; db.commit(); return {"success":True,"property_id":property_id,"new_owner":data.recipient_account_id,"price":data.amount}
@app.get("/v22/businesses/me")
def v22_businesses(account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    rows=db.scalars(select(BusinessOwnership).where(BusinessOwnership.owner_id==account.id)).all()
    return [{"id":b.id,"business_key":b.business_key,"name":b.name,"balance":b.balance,"level":b.level,"employees":db.query(V22BusinessEmployee).filter(V22BusinessEmployee.business_id==b.id,V22BusinessEmployee.active==True).count(),"stock":[{"item_id":s.item_id,"quantity":s.quantity} for s in db.scalars(select(V22BusinessStock).where(V22BusinessStock.business_id==b.id)).all()]} for b in rows]
@app.post("/v22/businesses/{business_id}/hire")
def v22_hire(business_id:int,data:V22HireIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    b=db.get(BusinessOwnership,business_id)
    if not b or b.owner_id!=account.id: raise HTTPException(404,"Business not managed")
    if data.account_id==account.id or not db.get(Account,data.account_id): raise HTTPException(400,"Invalid employee")
    row=db.scalar(select(V22BusinessEmployee).where(V22BusinessEmployee.business_id==business_id,V22BusinessEmployee.account_id==data.account_id))
    if row: row.salary=data.salary; row.role=data.role; row.active=True
    else: db.add(V22BusinessEmployee(business_id=business_id,account_id=data.account_id,salary=data.salary,role=data.role))
    db.commit(); return {"success":True,"employee_id":data.account_id,"salary":data.salary}
@app.post("/v22/businesses/{business_id}/payroll")
def v22_payroll(business_id:int,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    b=db.scalar(select(BusinessOwnership).where(BusinessOwnership.id==business_id).with_for_update())
    if not b or b.owner_id!=account.id: raise HTTPException(404,"Business not managed")
    day=datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if db.scalar(select(V22PayrollLog).where(V22PayrollLog.business_id==business_id,V22PayrollLog.day_key==day)): raise HTTPException(409,"Payroll already issued for this UTC day")
    staff=db.scalars(select(V22BusinessEmployee).where(V22BusinessEmployee.business_id==business_id,V22BusinessEmployee.active==True).with_for_update()).all()
    total=sum(e.salary for e in staff)
    if total<=0 or b.balance<total: raise HTTPException(400,"Insufficient business balance")
    b.balance-=total
    for e in staff:
        p=_v22_profile(db,e.account_id); _v22_money(db,p,"bank",e.salary,"business_payroll",f"business:{business_id}",account.id)
    db.add(V22EconomyAudit(reference="V22-BPAY-"+uuid.uuid4().hex,account_id=account.id,actor_account_id=account.id,currency="USD",pocket="business",delta=-total,before_balance=b.balance+total,after_balance=b.balance,kind="business_payroll",memo=f"business:{business_id}"))
    db.add(V22PayrollLog(business_id=business_id,day_key=day,amount=total))
    db.commit(); return {"success":True,"paid":total,"employees":len(staff),"business_balance":b.balance,"day":day}
@app.post("/v22/businesses/{business_id}/stock")
def v22_stock(business_id:int,data:V22StockIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    b=db.get(BusinessOwnership,business_id)
    if not b or b.owner_id!=account.id: raise HTTPException(404,"Business not managed")
    row=db.scalar(select(V22BusinessStock).where(V22BusinessStock.business_id==business_id,V22BusinessStock.item_id==data.item_id))
    if not row: row=V22BusinessStock(business_id=business_id,item_id=data.item_id,quantity=0); db.add(row)
    row.quantity=min(100000,row.quantity+data.quantity); db.commit(); return {"success":True,"item_id":data.item_id,"quantity":row.quantity}
@app.post("/v22/invoices")
def v22_create_invoice(data:V22InvoiceIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    if data.payer_id==account.id or not db.get(Account,data.payer_id): raise HTTPException(400,"Invalid payer")
    row=V22Invoice(issuer_id=account.id,payer_id=data.payer_id,amount=data.amount,memo=data.memo.strip(),due_at=int(time.time())+7*86400)
    db.add(row); db.commit(); db.refresh(row); return {"invoice_id":row.id,"status":row.status,"due_at":row.due_at}
@app.get("/v22/invoices")
def v22_invoices(account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    rows=db.scalars(select(V22Invoice).where(or_(V22Invoice.issuer_id==account.id,V22Invoice.payer_id==account.id)).order_by(V22Invoice.id.desc()).limit(100)).all()
    return [{"id":r.id,"issuer_id":r.issuer_id,"payer_id":r.payer_id,"amount":r.amount,"memo":r.memo,"status":r.status,"due_at":r.due_at} for r in rows]
@app.post("/v22/invoices/{invoice_id}/pay")
def v22_pay_invoice(invoice_id:int,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    row=db.scalar(select(V22Invoice).where(V22Invoice.id==invoice_id).with_for_update())
    if not row or row.payer_id!=account.id: raise HTTPException(404,"Invoice not found")
    if row.status!="open": raise HTTPException(409,"Invoice already paid or closed")
    payer=_v22_profile(db,account.id); issuer=_v22_profile(db,row.issuer_id)
    tax=(row.amount*5)//100
    _v22_money(db,payer,"bank",-row.amount,"invoice_payment",f"invoice:{row.id}",account.id)
    _v22_money(db,issuer,"bank",row.amount-tax,"invoice_income",f"invoice:{row.id}",account.id)
    # Tax is sunk into a system account entry; it cannot be claimed by a player.
    db.add(V22EconomyAudit(reference="V22-TAX-"+uuid.uuid4().hex,account_id=account.id,actor_account_id=account.id,currency="USD",pocket="treasury",delta=tax,before_balance=0,after_balance=tax,kind="tax",memo=f"invoice:{row.id}"))
    row.status="paid"; db.commit(); return {"success":True,"paid":row.amount,"tax":tax,"credited":row.amount-tax}
@app.get("/v22/economy/taxes")
def v22_tax_summary(account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    rows=db.scalars(select(V22EconomyAudit).where(V22EconomyAudit.account_id==account.id,V22EconomyAudit.kind=="tax").order_by(V22EconomyAudit.id.desc()).limit(100)).all()
    return {"paid_total":sum(r.delta for r in rows),"records":len(rows),"rate":0.05}

Base.metadata.create_all(engine)

# V22 civic ownership extensions (created alongside the initial V22 models).
class V22PropertyDoor(Base):
    __tablename__="v22_property_doors"
    id: Mapped[int]=mapped_column(Integer,primary_key=True)
    property_id: Mapped[int]=mapped_column(ForeignKey("owned_properties.id"),index=True)
    door_key: Mapped[str]=mapped_column(String(48))
    locked: Mapped[bool]=mapped_column(default=True)
    __table_args__=(UniqueConstraint("property_id","door_key",name="uq_v22_property_door"),)
class V22FoundBusinessIn(BaseModel):
    business_key:str=Field(min_length=3,max_length=48,pattern="^[a-z0-9_]+$")
    name:str=Field(min_length=3,max_length=100)
class V22DoorIn(BaseModel):
    door_key:str=Field(min_length=2,max_length=48)
    locked:bool
class V22AcceptRentIn(BaseModel): pass

@app.post("/v22/businesses/found")
def v22_found_business(data:V22FoundBusinessIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    if db.scalar(select(BusinessOwnership).where(BusinessOwnership.business_key==data.business_key)): raise HTTPException(409,"Business name is already registered")
    p=_v22_profile(db,account.id)
    if p.bank<10000: raise HTTPException(400,"Founding capital requires 10000 bank credits")
    _v22_money(db,p,"bank",-10000,"business_foundation",data.business_key,account.id)
    b=BusinessOwnership(owner_id=account.id,business_key=data.business_key,name=data.name.strip(),balance=0,level=1)
    db.add(b); db.flush()
    db.add(V22EconomyAudit(reference="V22-BFOUND-"+uuid.uuid4().hex,account_id=account.id,actor_account_id=account.id,currency="USD",pocket="business",delta=0,before_balance=0,after_balance=0,kind="business_foundation",memo=f"business:{b.id}"))
    db.commit(); db.refresh(b); return {"success":True,"business_id":b.id,"business_key":b.business_key,"startup_fee":10000,"balance":b.balance}
@app.post("/v22/properties/{property_id}/rent/{rental_id}/accept")
def v22_accept_rent(property_id:int,rental_id:int,data:V22AcceptRentIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    rent=db.scalar(select(V22Rental).where(V22Rental.id==rental_id,V22Rental.property_id==property_id).with_for_update())
    if not rent or rent.tenant_id!=account.id: raise HTTPException(404,"Rental offer not found")
    if rent.status!="pending": raise HTTPException(409,"Rental offer is not pending")
    tenant=_v22_profile(db,account.id); landlord=_v22_profile(db,rent.landlord_id)
    _v22_money(db,tenant,"bank",-rent.weekly_rent,"rent_payment",f"rental:{rent.id}",account.id)
    _v22_money(db,landlord,"bank",rent.weekly_rent,"rent_income",f"rental:{rent.id}",account.id)
    rent.status="active"; rent.expires_at=int(time.time())+7*86400
    access=db.scalar(select(PropertyAccess).where(PropertyAccess.property_id==property_id,PropertyAccess.account_id==account.id))
    if access: access.access_level="resident"
    else: db.add(PropertyAccess(property_id=property_id,account_id=account.id,access_level="resident"))
    db.commit(); return {"success":True,"rental_id":rent.id,"paid":rent.weekly_rent,"expires_at":rent.expires_at}
@app.post("/v22/properties/{property_id}/doors")
def v22_set_door(property_id:int,data:V22DoorIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    prop=db.get(OwnedProperty,property_id)
    if not prop or prop.owner_account_id!=account.id: raise HTTPException(404,"Property not owned")
    door=db.scalar(select(V22PropertyDoor).where(V22PropertyDoor.property_id==property_id,V22PropertyDoor.door_key==data.door_key))
    if not door: door=V22PropertyDoor(property_id=property_id,door_key=data.door_key,locked=data.locked); db.add(door)
    else: door.locked=data.locked
    db.commit(); return {"success":True,"door_key":door.door_key,"locked":door.locked}
@app.get("/v22/properties/{property_id}/doors")
def v22_list_doors(property_id:int,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    prop=db.get(OwnedProperty,property_id)
    permitted=prop and (prop.owner_account_id==account.id or db.scalar(select(PropertyAccess).where(PropertyAccess.property_id==property_id,PropertyAccess.account_id==account.id)))
    if not permitted: raise HTTPException(403,"Property access denied")
    rows=db.scalars(select(V22PropertyDoor).where(V22PropertyDoor.property_id==property_id)).all()
    return [{"door_key":r.door_key,"locked":r.locked} for r in rows]
# Re-run create_all after V22 classes declared; create_all is additive and preserves V21 tables/data.
Base.metadata.create_all(engine)
@app.post("/v22/businesses/{business_id}/deposit")
def v22_business_deposit(business_id:int,data:V22Input,amount:int=Query(gt=0,le=50000),account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    b=db.scalar(select(BusinessOwnership).where(BusinessOwnership.id==business_id).with_for_update())
    p=_v22_profile(db,account.id)
    if not b or b.owner_id!=account.id: raise HTTPException(404,"Business not managed")
    ref="V22-BDEP-"+data.idempotency_key
    if db.scalar(select(V22EconomyAudit).where(V22EconomyAudit.reference==ref)): return {"success":True,"duplicate":True,"business_balance":b.balance}
    _v22_money(db,p,"bank",-amount,"business_deposit",f"business:{business_id}",account.id)
    before=b.balance; b.balance+=amount
    db.add(V22EconomyAudit(reference=ref,account_id=account.id,actor_account_id=account.id,currency="USD",pocket="business",delta=amount,before_balance=before,after_balance=b.balance,kind="business_deposit",memo=f"business:{business_id}"))
    db.commit(); return {"success":True,"deposited":amount,"business_balance":b.balance}
class V22CommercialSite(Base):
    __tablename__="v22_commercial_sites"
    id: Mapped[int]=mapped_column(Integer,primary_key=True)
    site_key: Mapped[str]=mapped_column(String(48),unique=True,index=True)
    owner_id: Mapped[int]=mapped_column(ForeignKey("accounts.id"),index=True)
    property_id: Mapped[int]=mapped_column(ForeignKey("owned_properties.id"),unique=True)
    purchase_price: Mapped[int]=mapped_column(Integer)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
class V22CommercialBuyIn(V22Input): site_key:str=Field(pattern="^(market_stall|workshop_lot|office_suite)$")
COMMERCIAL_SITES={"market_stall":("كشك السوق المركزي",80000),"workshop_lot":("قطعة ورشة تجارية",180000),"office_suite":("مكتب خدمات مدني",320000)}
@app.get("/v22/properties/commercial/catalog")
def v22_commercial_catalog(db:Session=Depends(db_dep)):
    owned={r.site_key for r in db.scalars(select(V22CommercialSite)).all()}
    return [{"site_key":k,"name":v[0],"price":v[1],"available":k not in owned} for k,v in COMMERCIAL_SITES.items()]
@app.post("/v22/properties/commercial/buy")
def v22_commercial_buy(data:V22CommercialBuyIn,account:Account=Depends(current_account),db:Session=Depends(db_dep)):
    if db.scalar(select(V22CommercialSite).where(V22CommercialSite.site_key==data.site_key).with_for_update()): raise HTTPException(409,"Commercial site already owned")
    p=_v22_profile(db,account.id); name,price=COMMERCIAL_SITES[data.site_key]
    _v22_money(db,p,"bank",-price,"commercial_property_purchase",data.site_key,account.id)
    prop=OwnedProperty(owner_account_id=account.id,property_key="commercial_"+data.site_key,display_name=name)
    db.add(prop); db.flush()
    site=V22CommercialSite(site_key=data.site_key,owner_id=account.id,property_id=prop.id,purchase_price=price); db.add(site)
    db.commit(); return {"success":True,"site_key":site.site_key,"property_id":prop.id,"price":price,"bank":p.bank}
Base.metadata.create_all(engine)
class V22PayrollLog(Base):
    __tablename__="v22_payroll_logs"
    id: Mapped[int]=mapped_column(Integer,primary_key=True)
    business_id: Mapped[int]=mapped_column(ForeignKey("business_ownership.id"),index=True)
    day_key: Mapped[str]=mapped_column(String(10))
    amount: Mapped[int]=mapped_column(Integer)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
    __table_args__=(UniqueConstraint("business_id","day_key",name="uq_v22_payroll_daily"),)

Base.metadata.create_all(engine)


# V23 official faction operations are additive and retain all V22 rows.
from . import factions_v23 as _factions_v23
_factions_v23.install(app, globals())
Base.metadata.create_all(engine)

# V24 additive crime, gang, combat and justice systems. Imported after V23 definitions
# so it can reuse the existing authentication, database session and ORM entities.
from app.v24_systems import register_v24
register_v24(app, engine, SessionLocal, Account, Profile, WalletTransaction, CourtCase, EvidenceRecord, current_account, db_dep, admin_account)

# V25 administration, support, permissions and immutable action audit.
from app.v25_admin import register_v25
register_v25(app, engine, SessionLocal, Account, Profile, Punishment, PlayerState, OwnedVehicle, OwnedProperty, FactionMembership, FactionApplication, AuctionListing, current_account, db_dep, live_world)
from app.v26_world import register_v26
register_v26(app, engine, SessionLocal, Account, Profile, PlayerItem, FactionMembership, current_account, db_dep, live_world)
from app.factions_v27 import register_v27
register_v27(app, engine, Account, current_account, db_dep, globals())


# V28.4: server-authoritative emergency dispatch workflow and medical field-care records.
class RpEmergencyIncident(Base):
    __tablename__ = "rp_emergency_incidents"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    caller_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    service: Mapped[str] = mapped_column(String(16), index=True)
    category: Mapped[str] = mapped_column(String(24))
    description: Mapped[str] = mapped_column(String(500))
    x: Mapped[float] = mapped_column(Float, default=0.0)
    y: Mapped[float] = mapped_column(Float, default=0.0)
    z: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(16), default="open", index=True)
    assigned_to: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    created_at: Mapped[int] = mapped_column(Integer, default=0)
    accepted_at: Mapped[int] = mapped_column(Integer, default=0)
    resolved_at: Mapped[int] = mapped_column(Integer, default=0)
    outcome: Mapped[str] = mapped_column(String(300), default="")

class RpEmergencyEvent(Base):
    __tablename__ = "rp_emergency_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    incident_id: Mapped[int] = mapped_column(ForeignKey("rp_emergency_incidents.id"), index=True)
    actor_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    event: Mapped[str] = mapped_column(String(24))
    details: Mapped[str] = mapped_column(String(300), default="")
    created_at: Mapped[int] = mapped_column(Integer, default=0)

class RpMedicalCareLog(Base):
    __tablename__ = "rp_medical_care_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    incident_id: Mapped[int] = mapped_column(ForeignKey("rp_emergency_incidents.id"), index=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    medic_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    treatment: Mapped[str] = mapped_column(String(24))
    health_before: Mapped[int] = mapped_column(Integer)
    health_after: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[int] = mapped_column(Integer, default=0)

class RpMedicalSupplyIssue(Base):
    __tablename__ = "rp_medical_supply_issues"
    __table_args__ = (UniqueConstraint("account_id", "issue_day", name="uq_ems_medical_supply_daily"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    issue_day: Mapped[str] = mapped_column(String(10), index=True)
    item_id: Mapped[str] = mapped_column(String(40), default="medical_kit")
    created_at: Mapped[int] = mapped_column(Integer, default=0)

Base.metadata.create_all(engine)

# Additive migration for existing SQLite development databases. PostgreSQL
# deployments use schema_postgresql.sql; both paths preserve existing records.
with engine.begin() as _migration_conn:
    for _column, _definition in [("assignment", "VARCHAR(64) DEFAULT 'general'"), ("mission_profile", "VARCHAR(64) DEFAULT 'standard'")]:
        try:
            _migration_conn.execute(text(f"ALTER TABLE faction_member_units ADD COLUMN {_column} {_definition}"))
        except Exception:
            pass

class RpEmergencyCreateIn(BaseModel):
    service: str = Field(pattern="^(police|ems|mechanic|security)$")
    category: str = Field(default="assistance", pattern="^(assistance|medical|traffic|crime|fire|vehicle|security|other)$")
    description: str = Field(min_length=5, max_length=500)

class RpEmergencyStatusIn(BaseModel):
    status: str = Field(pattern="^(enroute|on_scene|transporting|resolved|cancelled)$")
    outcome: str = Field(default="", max_length=300)

class RpMedicalCareIn(BaseModel):
    treatment: str = Field(pattern="^(first_aid|stabilize|revive|medical_kit)$")

_RP_EMERGENCY_FACTIONS = {
    "police": ("police", 2),
    "ems": ("ems", 1),
    "mechanic": ("mechanic", 1),
    "security": ("republican_guard", 2),
}

def _rp_emergency_responder(account: Account, db: Session, service: str) -> FactionMembership:
    expected, min_rank = _RP_EMERGENCY_FACTIONS[service]
    member = db.get(FactionMembership, account.id)
    if not member or member.faction_id != expected or member.rank < min_rank or not member.on_duty:
        raise HTTPException(403, "Responder must be an eligible on-duty member of this service")
    return member

def _rp_player_position(db: Session, account_id: int) -> tuple[float, float, float]:
    state = db.get(PlayerState, account_id)
    if state:
        return (float(state.x), float(state.y), float(state.z))
    profile = db.scalar(select(Profile).where(Profile.account_id == account_id))
    if profile:
        return (float(profile.last_x), float(profile.last_y), float(profile.last_z))
    raise HTTPException(409, "Player location is not available yet")

def _rp_incident_payload(row: RpEmergencyIncident) -> dict:
    return {
        "id": row.id, "caller_id": row.caller_id, "service": row.service,
        "category": row.category, "description": row.description,
        "position": {"x": row.x, "y": row.y, "z": row.z},
        "status": row.status, "assigned_to": row.assigned_to,
        "created_at": row.created_at, "outcome": row.outcome,
    }

def _rp_incident_distance(db: Session, incident: RpEmergencyIncident, account_id: int) -> float:
    x, y, z = _rp_player_position(db, account_id)
    return math.sqrt((x - incident.x) ** 2 + (y - incident.y) ** 2 + (z - incident.z) ** 2)

@app.post("/rp/emergency/incidents")
def rp_create_emergency_incident(data: RpEmergencyCreateIn, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    now = int(time.time())
    active = db.scalar(select(RpEmergencyIncident).where(
        RpEmergencyIncident.caller_id == account.id,
        RpEmergencyIncident.status.in_(["open", "accepted", "enroute", "on_scene", "transporting"])
    ).order_by(RpEmergencyIncident.id.desc()))
    if active:
        raise HTTPException(409, f"An active incident already exists: {active.id}")
    recent = db.scalar(select(RpEmergencyIncident).where(
        RpEmergencyIncident.caller_id == account.id,
        RpEmergencyIncident.created_at > now - 15
    ).order_by(RpEmergencyIncident.id.desc()))
    if recent:
        raise HTTPException(429, "Please wait before creating another emergency call")
    x, y, z = _rp_player_position(db, account.id)
    row = RpEmergencyIncident(
        caller_id=account.id, service=data.service, category=data.category,
        description=data.description.strip(), x=x, y=y, z=z, status="open", created_at=now
    )
    db.add(row)
    db.flush()
    db.add(RpEmergencyEvent(incident_id=row.id, actor_id=account.id, event="created", details=data.description.strip()[:300], created_at=now))
    db.commit()
    db.refresh(row)
    return {"success": True, "incident": _rp_incident_payload(row)}

@app.get("/rp/emergency/incidents")
def rp_list_emergency_incidents(service: str, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    if service not in _RP_EMERGENCY_FACTIONS:
        raise HTTPException(400, "Unsupported emergency service")
    _rp_emergency_responder(account, db, service)
    rows = db.scalars(select(RpEmergencyIncident).where(
        RpEmergencyIncident.service == service,
        RpEmergencyIncident.status.in_(["open", "accepted", "enroute", "on_scene", "transporting"])
    ).order_by(RpEmergencyIncident.created_at.asc()).limit(100)).all()
    return {"service": service, "incidents": [_rp_incident_payload(row) for row in rows]}

@app.post("/rp/emergency/incidents/{incident_id}/claim")
def rp_claim_emergency_incident(incident_id: int, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    row = db.get(RpEmergencyIncident, incident_id)
    if not row:
        raise HTTPException(404, "Emergency incident not found")
    _rp_emergency_responder(account, db, row.service)
    now = int(time.time())
    claimed = db.execute(update(RpEmergencyIncident).where(
        RpEmergencyIncident.id == incident_id,
        RpEmergencyIncident.status == "open",
        RpEmergencyIncident.assigned_to.is_(None)
    ).values(assigned_to=account.id, status="accepted", accepted_at=now))
    if claimed.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "Incident is no longer available")
    row = db.get(RpEmergencyIncident, incident_id)
    db.add(RpEmergencyEvent(incident_id=row.id, actor_id=account.id, event="accepted", details="Responder accepted the call", created_at=now))
    db.commit()
    return {"success": True, "incident": _rp_incident_payload(row)}

@app.patch("/rp/emergency/incidents/{incident_id}/status")
def rp_update_emergency_status(incident_id: int, data: RpEmergencyStatusIn, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    row = db.get(RpEmergencyIncident, incident_id)
    if not row:
        raise HTTPException(404, "Emergency incident not found")
    if data.status == "cancelled":
        if row.caller_id != account.id or row.status != "open":
            raise HTTPException(403, "Only the caller can cancel an unassigned open incident")
    else:
        _rp_emergency_responder(account, db, row.service)
        if row.assigned_to != account.id:
            raise HTTPException(403, "Only the assigned responder can update this incident")
        allowed = {"accepted": "enroute", "enroute": "on_scene", "on_scene": "transporting", "transporting": "resolved"}
        if allowed.get(row.status) != data.status:
            raise HTTPException(409, "Invalid incident status transition")
        if data.status == "on_scene":
            if _rp_incident_distance(db, row, account.id) > 35.0:
                raise HTTPException(409, "Responder must be at the incident location")
        elif data.status == "transporting":
            if row.status != "on_scene" or _rp_incident_distance(db, row, account.id) > 45.0:
                raise HTTPException(409, "Responder must be at the incident before transport")
        elif data.status == "resolved":
            if row.service == "ems":
                x, y, z = _rp_player_position(db, account.id)
                hospital_distance = math.sqrt((x - 14.0) ** 2 + y ** 2 + (z + 14.0) ** 2)
                # Hospital interior is isolated below the city at y=-150.
                inside_hospital_interior = abs(x) <= 18.0 and -160.0 <= y <= -140.0 and -15.0 <= z <= 15.0
                if row.status != "transporting" or (hospital_distance > 30.0 and not inside_hospital_interior):
                    raise HTTPException(409, "EMS responder must complete patient handoff at the hospital")
            elif _rp_incident_distance(db, row, account.id) > 45.0:
                raise HTTPException(409, "Responder must be at the incident location")
    now = int(time.time())
    row.status = data.status
    if data.status == "resolved":
        row.resolved_at = now
        row.outcome = data.outcome.strip() or "Service completed"
    elif data.outcome.strip():
        row.outcome = data.outcome.strip()
    db.add(RpEmergencyEvent(incident_id=row.id, actor_id=account.id, event=data.status, details=data.outcome.strip()[:300], created_at=now))
    db.commit()
    return {"success": True, "incident": _rp_incident_payload(row)}

@app.post("/medical/supplies/issue")
def issue_ems_medical_supply(account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    member = db.get(FactionMembership, account.id)
    if not member or member.faction_id != "ems" or member.rank < 1 or not member.on_duty:
        raise HTTPException(403, "Medical supplies require an on-duty EMS member")
    today = datetime.now(timezone.utc).date().isoformat()
    previous = db.scalar(select(RpMedicalSupplyIssue).where(
        RpMedicalSupplyIssue.account_id == account.id,
        RpMedicalSupplyIssue.issue_day == today
    ).with_for_update())
    if previous:
        raise HTTPException(409, "Daily medical supply allowance already issued")
    item = db.scalar(select(PlayerItem).where(
        PlayerItem.account_id == account.id,
        PlayerItem.item_id == "medical_kit"
    ).with_for_update())
    if item is None:
        item = PlayerItem(account_id=account.id, item_id="medical_kit", quantity=0)
        db.add(item)
    item.quantity += 1
    db.add(RpMedicalSupplyIssue(account_id=account.id, issue_day=today, item_id="medical_kit", created_at=int(time.time())))
    db.add(FactionActionLog(account_id=account.id, faction_id="ems", action_key="ems.medical_supply_issue", details="medical_kit;daily_allowance=1"))
    try:
        db.commit()
    except IntegrityError:
        # A concurrent request may win the unique daily-allowance constraint.
        # Roll back the item increment too, then return the same clear conflict.
        db.rollback()
        raise HTTPException(409, "Daily medical supply allowance already issued")
    return {"success": True, "item_id": "medical_kit", "quantity": item.quantity, "issue_day": today}


@app.post("/rp/emergency/incidents/{incident_id}/treat")
def rp_treat_emergency_patient(incident_id: int, data: RpMedicalCareIn, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    row = db.get(RpEmergencyIncident, incident_id)
    if not row:
        raise HTTPException(404, "Emergency incident not found")
    if row.service != "ems" or row.status != "on_scene" or row.assigned_to != account.id:
        raise HTTPException(403, "Treatment requires the assigned EMS responder to be on scene")
    member = _rp_emergency_responder(account, db, "ems")
    if data.treatment == "revive" and member.rank < 4:
        raise HTTPException(403, "Advanced resuscitation requires EMS rank 4 or higher")
    if _rp_incident_distance(db, row, account.id) > 20.0:
        raise HTTPException(409, "Medic must be within 20 metres of the patient")
    patient = db.get(MedicalState, row.caller_id)
    if not patient:
        patient = MedicalState(account_id=row.caller_id, health=100, is_down=False)
        db.add(patient)
        db.flush()
    before = int(patient.health)
    previous_treatment = db.scalar(select(RpMedicalCareLog).where(
        RpMedicalCareLog.incident_id == row.id,
        RpMedicalCareLog.patient_id == row.caller_id,
        RpMedicalCareLog.treatment == data.treatment
    ))
    if previous_treatment:
        raise HTTPException(409, "This treatment has already been recorded for this incident")
    if data.treatment == "medical_kit":
        if member.rank < 2:
            raise HTTPException(403, "Medical kit treatment requires EMS rank 2 or higher")
        item = db.scalar(select(PlayerItem).where(
            PlayerItem.account_id == account.id,
            PlayerItem.item_id == "medical_kit"
        ).with_for_update())
        if not item or item.quantity <= 0:
            raise HTTPException(409, "An issued medical kit is required")
        if patient.is_down:
            raise HTTPException(409, "Unconscious patient requires stabilization or resuscitation")
        patient.health = min(100, patient.health + 22)
        item.quantity -= 1
        if item.quantity <= 0:
            db.delete(item)
    elif data.treatment == "first_aid":
        if patient.is_down:
            raise HTTPException(409, "Unconscious patient requires stabilization or resuscitation")
        patient.health = min(100, patient.health + 20)
    elif data.treatment == "stabilize":
        if not patient.is_down:
            raise HTTPException(409, "Patient is not unconscious")
        patient.health = max(10, patient.health)
        patient.is_down = True
    elif data.treatment == "revive":
        if not patient.is_down:
            raise HTTPException(409, "Patient is not unconscious")
        patient.health = max(35, patient.health)
        patient.is_down = False
    patient.updated_at = datetime.now(timezone.utc)
    now = int(time.time())
    db.add(RpMedicalCareLog(
        incident_id=row.id, patient_id=row.caller_id, medic_id=account.id,
        treatment=data.treatment, health_before=before, health_after=int(patient.health), created_at=now
    ))
    db.add(RpEmergencyEvent(incident_id=row.id, actor_id=account.id, event="medical_treatment", details=data.treatment, created_at=now))
    db.commit()
    return {"success": True, "patient_id": row.caller_id, "treatment": data.treatment, "health_before": before, "health_after": patient.health, "is_down": patient.is_down}

@app.get("/rp/emergency/incidents/{incident_id}/history")
def rp_emergency_history(incident_id: int, account: Account = Depends(current_account), db: Session = Depends(db_dep)):
    row = db.get(RpEmergencyIncident, incident_id)
    if not row:
        raise HTTPException(404, "Emergency incident not found")
    if account.id not in (row.caller_id, row.assigned_to) and account.role not in ("owner", "administrator", "senior_admin"):
        raise HTTPException(403, "Incident history is private")
    events = db.scalars(select(RpEmergencyEvent).where(RpEmergencyEvent.incident_id == incident_id).order_by(RpEmergencyEvent.id.asc())).all()
    care = db.scalars(select(RpMedicalCareLog).where(RpMedicalCareLog.incident_id == incident_id).order_by(RpMedicalCareLog.id.asc())).all()
    return {
        "incident": _rp_incident_payload(row),
        "events": [{"event": e.event, "details": e.details, "actor_id": e.actor_id, "created_at": e.created_at} for e in events],
        "medical_care": [{"treatment": c.treatment, "patient_id": c.patient_id, "medic_id": c.medic_id, "health_before": c.health_before, "health_after": c.health_after, "created_at": c.created_at} for c in care],
    }

# V28.5 additive civic identity, driver licensing, vehicle registration and police road checks.
from app.v28_civic import register_v28
register_v28(app, engine, current_account, db_dep, Profile, WalletTransaction, FactionMembership, OwnedVehicle)

# V39: playable mechanic workshop and taxi dispatch, billing and trip records.
from app.v39_services import register_v39
register_v39(app, engine, current_account, db_dep, Profile, WalletTransaction, FactionMembership, OwnedVehicle)

# V40: one authoritative command/uniform contract for the four main factions.
from app.faction_command_v40 import register_v40
register_v40(app, {"Base": Base, "engine": engine, "FactionMembership": FactionMembership,
                   "FactionMemberUnit": FactionMemberUnit, "CharacterAppearance": CharacterAppearance,
                   "FactionActionLog": FactionActionLog, "FactionLeave": FactionLeave,
                   "V23FactionRecord": V23FactionRecord, "V23_FACTIONS": V23_FACTIONS,
                   "FACTION_FLEET": FACTION_FLEET, "current_account": current_account,
                   "db_dep": db_dep, "official_uniform_payload": official_uniform_payload})


# V41: server-scoped faction roster and rank progression read API.
from app.faction_progression_v41 import register_v41
register_v41(app, {"Account": Account, "Profile": Profile, "FactionMembership": FactionMembership,
                    "current_account": current_account, "db_dep": db_dep, "live_world": live_world,
                    "engine": engine})
from app.faction_command_v42 import register_v42
register_v42(app, {"Account": Account, "Profile": Profile, "FactionMembership": FactionMembership,
                   "FactionMemberUnit": FactionMemberUnit, "FactionActionLog": FactionActionLog,
                   "current_account": current_account, "db_dep": db_dep, "engine": engine})


# V50: city challenge registration and server-side run lifecycle.
# These modules were present and covered by backend tests but were not wired into the FastAPI app.
from app.v50_challenge_league import register_v50
register_v50(app, engine, SessionLocal, current_account, admin_account)

from app.v50_challenge_runs import register_v50_runs
register_v50_runs(app, engine, SessionLocal, current_account, Profile, live_world, _v22_money)


# V53: player-owned businesses, employee invitations and business payroll.
from app.v53_player_businesses import register_v53_businesses
register_v53_businesses(app, Base, engine, current_account, db_dep, Profile, Account, WalletTransaction)


# V52: authoritative weekly street-racing API and Gold prize ledger.
from app.v52_racing import register_v52
register_v52(app, {"Base": Base, "engine": engine, "Account": Account, "Profile": Profile,
                   "WalletTransaction": WalletTransaction, "OwnedVehicle": OwnedVehicle,
                   "PlayerState": PlayerState, "current_account": current_account,
                   "admin_account": admin_account, "db_dep": db_dep})


# V64 persistent progression: created after all legacy models are registered.
from app.v64_progression import register_v64
_v64_progression = register_v64(app, {
    "Base": Base, "engine": engine, "Account": Account, "Profile": Profile,
    "WalletTransaction": WalletTransaction, "current_account": current_account,
    "db_dep": db_dep,
})

# V65: server-authoritative four-faction recruitment, voice interview permissions and rank-one onboarding.
from app.faction_recruitment_v65 import register_v65
register_v65(app, {
    "Base": Base, "engine": engine, "Account": Account, "Profile": Profile,
    "FactionMembership": FactionMembership, "GuardPermanentExclusion": GuardPermanentExclusion,
    "CharacterAppearance": CharacterAppearance, "current_account": current_account,
    "db_dep": db_dep, "live_world": live_world,
    "livekit_access_token": livekit_access_token,
    "configured_livekit_public_url": configured_livekit_public_url,
    "official_uniform_payload": official_uniform_payload,
})


# V66: authenticated, non-faction city-wide push-to-talk voice room.
from app.world_voice_v66 import register_v66_voice
register_v66_voice(app, current_account, livekit_access_token, configured_livekit_public_url)

# V67: membership-authorized faction and gang radio channels.
from app.faction_radio_v67 import register_v67_radio
register_v67_radio(app, current_account, db_dep, FactionMembership, livekit_access_token, configured_livekit_public_url)


# V56: fixed weekly Friday 20:00 race schedule (+01:00 game clock).
from app.v56_weekly_race_schedule import register_v56_weekly_race
register_v56_weekly_race(app)

# V57: separate USD/Gold balances and admin-reviewed weekly city sprint prizes.
from app.v57_economy_and_race_prizes import register_v57_economy
register_v57_economy(app, engine, SessionLocal, current_account, admin_account, Profile, WalletTransaction)


# Ported V51/V52 and V54-V57 server-authoritative systems from the legacy foundation PR.
from app.v51_activity_board import register_v51_activity_board
register_v51_activity_board(app, engine, current_account)

from app.v52_daily_missions import register_v52_daily_missions
register_v52_daily_missions(app, Base, engine, current_account, db_dep, Profile, WalletTransaction, JobRun)

from app.v54_service_contracts import register_v54_contracts
register_v54_contracts(app, Base, engine, current_account, db_dep, Profile, Account, WalletTransaction)

from app.v55_gang_mentorship import register_v55_mentorship
register_v55_mentorship(app, Base, engine, current_account, db_dep, Profile, WalletTransaction, JobRun, JOB_CATALOG_V22)

from app.v56_faction_professions import register_v56
register_v56(app, Base, engine, current_account, db_dep, FactionMembership, FactionMemberUnit, FactionActionLog)

from app.v57_faction_fleet import register_v57_fleet
register_v57_fleet(app, Base, engine, current_account, db_dep, FactionMembership, FactionVehicleLease, FactionActionLog)
