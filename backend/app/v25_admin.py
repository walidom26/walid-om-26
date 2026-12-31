"""WISE CITY RP V25 administration layer.
Server-authoritative admin levels, confirmation gates, durable audit and support workflow.
"""
import secrets, time
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text

LEVELS = {"helper": 1, "moderator": 2, "administrator": 3, "senior_admin": 4, "owner": 5}
PERMISSIONS = {
    "helper": {"players.read", "tickets.read", "tickets.reply", "reports.read"},
    "moderator": {"players.read", "tickets.read", "tickets.reply", "reports.read", "players.warn", "players.mute", "players.freeze", "players.spectate"},
    "administrator": {"players.read", "tickets.read", "tickets.reply", "tickets.assign", "reports.read", "players.warn", "players.mute", "players.freeze", "players.spectate", "players.teleport", "players.bring", "players.kick", "factions.manage", "vehicles.manage", "properties.manage", "auctions.review", "announcements.create", "events.manage"},
    "senior_admin": {"players.read", "tickets.read", "tickets.reply", "tickets.assign", "reports.read", "players.warn", "players.mute", "players.freeze", "players.spectate", "players.teleport", "players.bring", "players.kick", "players.jail", "players.ban", "players.pardon", "factions.manage", "economy.manage", "vehicles.manage", "properties.manage", "auctions.review", "announcements.create", "notifications.send", "events.manage", "roles.manage"},
    "owner": {"*"},
}
SENSITIVE = {"players.teleport", "players.bring", "players.kick", "players.jail", "players.ban", "players.pardon", "roles.manage", "economy.manage"}

def install(engine):
    ddl = [
    "CREATE TABLE IF NOT EXISTS v25_admin_roles (account_id INTEGER PRIMARY KEY, level VARCHAR(24) NOT NULL, assigned_by INTEGER, reason VARCHAR(300) NOT NULL DEFAULT '', active INTEGER NOT NULL DEFAULT 1, updated_at INTEGER NOT NULL)",
    "CREATE TABLE IF NOT EXISTS v25_admin_state (account_id INTEGER PRIMARY KEY, frozen INTEGER NOT NULL DEFAULT 0, spectating_target INTEGER, muted_until INTEGER NOT NULL DEFAULT 0, updated_at INTEGER NOT NULL)",
    "CREATE TABLE IF NOT EXISTS v25_confirmations (token VARCHAR(96) PRIMARY KEY, admin_id INTEGER NOT NULL, action VARCHAR(64) NOT NULL, target_id INTEGER, expires_at INTEGER NOT NULL, used INTEGER NOT NULL DEFAULT 0, created_at INTEGER NOT NULL)",
    "CREATE TABLE IF NOT EXISTS v25_audit (id INTEGER PRIMARY KEY AUTOINCREMENT, admin_id INTEGER NOT NULL, target_id INTEGER, action VARCHAR(64) NOT NULL, reason VARCHAR(500) NOT NULL, before_json TEXT NOT NULL DEFAULT '{}', after_json TEXT NOT NULL DEFAULT '{}', created_at INTEGER NOT NULL)",
    "CREATE TABLE IF NOT EXISTS v25_tickets (id INTEGER PRIMARY KEY AUTOINCREMENT, requester_id INTEGER NOT NULL, category VARCHAR(32) NOT NULL, subject VARCHAR(120) NOT NULL, status VARCHAR(20) NOT NULL DEFAULT 'open', assigned_admin_id INTEGER, rating INTEGER, closed_by INTEGER, created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL)",
    "CREATE TABLE IF NOT EXISTS v25_ticket_messages (id INTEGER PRIMARY KEY AUTOINCREMENT, ticket_id INTEGER NOT NULL, author_id INTEGER NOT NULL, body VARCHAR(2000) NOT NULL, created_at INTEGER NOT NULL)",
    "CREATE TABLE IF NOT EXISTS v25_reports (id INTEGER PRIMARY KEY AUTOINCREMENT, reporter_id INTEGER NOT NULL, target_id INTEGER, category VARCHAR(32) NOT NULL, description VARCHAR(1000) NOT NULL, status VARCHAR(20) NOT NULL DEFAULT 'open', assigned_admin_id INTEGER, created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL)",
    "CREATE TABLE IF NOT EXISTS v25_announcements (id INTEGER PRIMARY KEY AUTOINCREMENT, admin_id INTEGER NOT NULL, title VARCHAR(120) NOT NULL, body VARCHAR(1000) NOT NULL, audience VARCHAR(24) NOT NULL DEFAULT 'all', active INTEGER NOT NULL DEFAULT 1, created_at INTEGER NOT NULL)",
    "CREATE TABLE IF NOT EXISTS v25_notifications (id INTEGER PRIMARY KEY AUTOINCREMENT, admin_id INTEGER NOT NULL, target_id INTEGER, title VARCHAR(120) NOT NULL, body VARCHAR(1000) NOT NULL, read_at INTEGER, created_at INTEGER NOT NULL)",
    "CREATE TABLE IF NOT EXISTS v25_events (id INTEGER PRIMARY KEY AUTOINCREMENT, admin_id INTEGER NOT NULL, title VARCHAR(120) NOT NULL, details VARCHAR(1000) NOT NULL, starts_at INTEGER NOT NULL, ends_at INTEGER NOT NULL, status VARCHAR(20) NOT NULL DEFAULT 'scheduled', created_at INTEGER NOT NULL)",
    "CREATE TABLE IF NOT EXISTS v25_economy_actions (id INTEGER PRIMARY KEY AUTOINCREMENT, admin_id INTEGER NOT NULL, target_id INTEGER, action VARCHAR(32) NOT NULL, amount INTEGER NOT NULL DEFAULT 0, reason VARCHAR(300) NOT NULL, created_at INTEGER NOT NULL)",
    ]
    with engine.begin() as c:
        for q in ddl: c.execute(text(q))

def register_v25(app, engine, SessionLocal, Account, Profile, Punishment, PlayerState, OwnedVehicle, OwnedProperty, FactionMembership, FactionApplication, AuctionListing, current_account, db_dep, live_world):
    install(engine)
    router = APIRouter(prefix="/v25", tags=["V25 Administration"])
    now = lambda: int(time.time())
    def one(db, sql, **p): return db.execute(text(sql), p).mappings().first()
    def many(db, sql, **p): return db.execute(text(sql), p).mappings().all()
    def base_role(account): return account.role if account.role in LEVELS else "helper"
    def role(db, aid):
        r=one(db,"SELECT r.level FROM v25_admin_roles r JOIN accounts a ON a.id=r.account_id WHERE r.account_id=:a AND r.active=1",a=aid)
        return r["level"] if r and r["level"] in LEVELS else None
    def level(db, account): return LEVELS.get(role(db,account.id) or base_role(account), 0)
    def require(db, account, permission):
        name=role(db,account.id) or base_role(account); allowed=PERMISSIONS.get(name,set())
        if "*" not in allowed and permission not in allowed: raise HTTPException(403,"Insufficient V25 permission")
        return name
    def audit(db, admin_id, target_id, action, reason, before="{}", after="{}"):
        db.execute(text("INSERT INTO v25_audit(admin_id,target_id,action,reason,before_json,after_json,created_at) VALUES(:a,:t,:o,:r,:b,:f,:x)"), {"a":admin_id,"t":target_id,"o":action,"r":reason[:500],"b":before,"f":after,"x":now()})
    def account_or_404(db, aid, server_id=None):
        row=db.get(Account,aid)
        if not row or (server_id is not None and row.server_id != server_id): raise HTTPException(404,"Player not found on this server")
        return row
    def confirm(db, account, action, target, token):
        if action not in SENSITIVE: return
        row=one(db,"SELECT * FROM v25_confirmations WHERE token=:k AND admin_id=:a AND action=:o AND (target_id=:t OR target_id IS NULL) AND used=0 AND expires_at>:x",k=token or "",a=account.id,o=action,t=target,x=now())
        if not row: raise HTTPException(409,"Confirmation token required or expired")
        db.execute(text("UPDATE v25_confirmations SET used=1 WHERE token=:k"), {"k":token})
    class RoleIn(BaseModel): account_id:int=Field(gt=0); level:str=Field(pattern="^(helper|moderator|administrator|senior_admin|owner)$"); reason:str=Field(min_length=5,max_length=300)
    class ConfirmIn(BaseModel): action:str=Field(min_length=3,max_length=64); target_id:int=Field(default=0,ge=0)
    class ActionIn(BaseModel): action:str=Field(pattern="^(warn|mute|unmute|freeze|unfreeze|spectate|unspectate|teleport|bring|eject_vehicle|jail|kick|ban|pardon)$"); reason:str=Field(min_length=5,max_length=500); duration_seconds:int=Field(default=0,ge=0,le=31536000); confirmation_token:str=Field(default="",max_length=96); x:float=Field(default=0,ge=-10000,le=10000); y:float=Field(default=0,ge=-1000,le=10000); z:float=Field(default=0,ge=-10000,le=10000)
    class TicketIn(BaseModel): category:str=Field(pattern="^(technical|gameplay|report|billing|appeal|other)$"); subject:str=Field(min_length=3,max_length=120); body:str=Field(min_length=5,max_length=2000)
    class MessageIn(BaseModel): body:str=Field(min_length=1,max_length=2000)
    class AssignIn(BaseModel): admin_id:int=Field(gt=0)
    class StatusIn(BaseModel): status:str=Field(pattern="^(open|in_progress|waiting_player|closed)$")
    class RatingIn(BaseModel): rating:int=Field(ge=1,le=5)
    class ReportIn(BaseModel): target_id:Optional[int]=Field(default=None,gt=0); category:str=Field(min_length=2,max_length=32); description:str=Field(min_length=5,max_length=1000)
    class AnnouncementIn(BaseModel): title:str=Field(min_length=3,max_length=120); body:str=Field(min_length=5,max_length=1000); audience:str=Field(default="all",pattern="^(all|online|faction|staff)$")
    class EventIn(BaseModel): title:str=Field(min_length=3,max_length=120); details:str=Field(min_length=5,max_length=1000); starts_at:int=Field(gt=0); ends_at:int=Field(gt=0)
    class EconomyIn(BaseModel): target_id:int=Field(gt=0); amount:int=Field(le=1000000,ge=-1000000); reason:str=Field(min_length=5,max_length=300)
    class ReviewIn(BaseModel): status:str=Field(pattern="^(approved|rejected|resolved|dismissed|closed)$"); reason:str=Field(default="",max_length=300)
    class NoticeIn(BaseModel): target_id:Optional[int]=Field(default=None,gt=0); title:str=Field(min_length=3,max_length=120); body:str=Field(min_length=3,max_length=1000)
    @router.get("/admin/permissions")
    def permissions(account=Depends(current_account),db=Depends(db_dep)):
        r=role(db,account.id) or base_role(account); return {"account_id":account.id,"level":r,"numeric_level":LEVELS[r],"permissions":sorted(PERMISSIONS[r]) if "*" not in PERMISSIONS[r] else ["*"]}
    @router.post("/admin/confirm")
    def prepare(data:ConfirmIn,account=Depends(current_account),db=Depends(db_dep)):
        require(db,account,data.action); token=secrets.token_urlsafe(48); db.execute(text("INSERT INTO v25_confirmations(token,admin_id,action,target_id,expires_at,created_at) VALUES(:k,:a,:o,:t,:e,:x)"),{"k":token,"a":account.id,"o":data.action,"t":data.target_id or None,"e":now()+120,"x":now()}); db.commit(); return {"confirmation_token":token,"expires_in":120,"action":data.action,"target_id":data.target_id}
    @router.get("/admin/players")
    def players(search:str="",limit:int=50,account=Depends(current_account),db=Depends(db_dep)):
        require(db,account,"players.read"); lim=max(1,min(limit,200)); term="%"+search.strip().lower()[:64]+"%"; rows=many(db,"SELECT a.id,a.email,a.role,p.display_name,p.level,p.faction,p.job,p.wanted,p.jail_until,p.last_x,p.last_y,p.last_z FROM accounts a LEFT JOIN profiles p ON p.account_id=a.id WHERE a.server_id=:server AND (:s='' OR lower(p.display_name) LIKE :term OR lower(a.email) LIKE :term OR CAST(a.id AS TEXT) LIKE :term) ORDER BY a.id DESC LIMIT :lim",s=search.strip(),term=term,lim=lim,server=account.server_id)
        return [{**dict(x),"online":live_world.is_online(x["id"])} for x in rows]
    @router.get("/admin/players/{target_id}")
    def detail(target_id:int,account=Depends(current_account),db=Depends(db_dep)):
        require(db,account,"players.read"); target=account_or_404(db,target_id,account.server_id); p=db.scalar(__import__('app.main',fromlist=['Profile']).Profile.__table__.select().where(__import__('app.main',fromlist=['Profile']).Profile.account_id==target_id))
        profile=db.get(Profile,target_id); state=db.get(PlayerState,target_id); punish=many(db,"SELECT id,action,reason,expires_at,active,created_at FROM punishments WHERE target_account_id=:t ORDER BY id DESC LIMIT 100",t=target_id); admin_state=one(db,"SELECT * FROM v25_admin_state WHERE account_id=:a",a=target_id)
        return {"account":{"id":target.id,"email":target.email,"role":target.role},"profile": {"display_name":profile.display_name,"level":profile.level,"cash":profile.cash,"bank":profile.bank,"faction":profile.faction,"job":profile.job,"wanted":profile.wanted,"jail_until":profile.jail_until} if profile else None,"state":{"x":state.x,"y":state.y,"z":state.z,"heading":state.heading} if state else None,"online":live_world.is_online(target_id),"v25_state":dict(admin_state) if admin_state else None,"punishments":[dict(x) for x in punish]}
    @router.post("/admin/players/{target_id}/action")
    def action(target_id:int,data:ActionIn,account=Depends(current_account),db=Depends(db_dep)):
        perm={"warn":"players.warn","mute":"players.mute","unmute":"players.mute","freeze":"players.freeze","unfreeze":"players.freeze","spectate":"players.spectate","unspectate":"players.spectate","teleport":"players.teleport","bring":"players.bring","eject_vehicle":"vehicles.manage","jail":"players.jail","kick":"players.kick","ban":"players.ban","pardon":"players.pardon"}[data.action]; require(db,account,perm); target=account_or_404(db,target_id,account.server_id)
        if target_id==account.id and data.action not in ("spectate","unspectate"): raise HTTPException(400,"Cannot target yourself")
        confirm(db,account,perm,target_id,data.confirmation_token); before={}
        if data.action in ("freeze","unfreeze","spectate","unspectate"):
            current=one(db,"SELECT * FROM v25_admin_state WHERE account_id=:a",a=target_id) or {}; before=dict(current); frozen=1 if data.action=="freeze" else 0; spectate=target_id if data.action=="spectate" else None
            db.execute(text("INSERT INTO v25_admin_state(account_id,frozen,spectating_target,updated_at) VALUES(:a,:f,:s,:t) ON CONFLICT(account_id) DO UPDATE SET frozen=:f,spectating_target=:s,updated_at=:t"),{"a":target_id,"f":frozen,"s":spectate,"t":now()})
        elif data.action in ("warn","mute","unmute","jail","ban","pardon"):
            if data.action in ("unmute","pardon"):
                kind="mute" if data.action=="unmute" else "ban"; db.execute(text("UPDATE punishments SET active=0 WHERE target_account_id=:t AND action=:o AND active=1"),{"t":target_id,"o":kind})
            else:
                expires=0 if data.action=="ban" and data.duration_seconds==0 else now()+data.duration_seconds
                kind="ban" if data.action=="ban" else data.action; db.add(Punishment(target_account_id=target_id,actor_account_id=account.id,action=kind,reason=data.reason,expires_at=expires,active=True))
            if data.action=="jail":
                p=db.get(Profile,target_id); p.jail_until=max(p.jail_until,now()+max(data.duration_seconds,60))
        elif data.action in ("teleport","bring"):
            st=db.get(PlayerState,target_id) or PlayerState(account_id=target_id); st.x,st.y,st.z=data.x,data.y,data.z; db.add(st); p=db.get(Profile,target_id); p.last_x,p.last_y,p.last_z=data.x,data.y,data.z
        elif data.action=="eject_vehicle":
            db.execute(text("UPDATE owned_vehicles SET lease_token=NULL,lease_until=0,stored=1 WHERE owner_account_id=:a AND lease_until>:t"),{"a":target_id,"t":now()})
        audit(db,account.id,target_id,"player."+data.action,data.reason,"{}",str(before)); db.commit()
        return {"success":True,"action":data.action,"target_id":target_id,"recorded":True,"online":live_world.is_online(target_id)}
    @router.get("/admin/players/{target_id}/history")
    def history(target_id:int,limit:int=100,account=Depends(current_account),db=Depends(db_dep)):
        require(db,account,"players.read"); account_or_404(db,target_id,account.server_id); return {"admin_actions":[dict(x) for x in many(db,"SELECT * FROM v25_audit WHERE target_id=:t ORDER BY id DESC LIMIT :l",t=target_id,l=max(1,min(limit,300)))],"punishments":[dict(x) for x in many(db,"SELECT * FROM punishments WHERE target_account_id=:t ORDER BY id DESC LIMIT :l",t=target_id,l=max(1,min(limit,300)))],"reports":[dict(x) for x in many(db,"SELECT * FROM v25_reports WHERE target_id=:t ORDER BY id DESC",t=target_id)]}
    @router.post("/tickets")
    def create_ticket(data:TicketIn,account=Depends(current_account),db=Depends(db_dep)):
        r=db.execute(text("INSERT INTO v25_tickets(requester_id,category,subject,created_at,updated_at) VALUES(:a,:c,:s,:t,:t) RETURNING id"),{"a":account.id,"c":data.category,"s":data.subject,"t":now()}).first(); tid=r[0] if r else 0; db.execute(text("INSERT INTO v25_ticket_messages(ticket_id,author_id,body,created_at) VALUES(:i,:a,:b,:t)"),{"i":tid,"a":account.id,"b":data.body,"t":now()}); audit(db,account.id,None,"ticket.create",data.subject); db.commit(); return {"ticket_id":tid,"status":"open"}
    @router.get("/tickets")
    def tickets(account=Depends(current_account),db=Depends(db_dep)):
        admin=level(db,account)>=LEVELS["helper"]; q="SELECT t.* FROM v25_tickets t JOIN accounts requester ON requester.id=t.requester_id WHERE requester.server_id=:server" if admin else "SELECT t.* FROM v25_tickets t JOIN accounts requester ON requester.id=t.requester_id WHERE t.requester_id=:a AND requester.server_id=:server"; return [dict(x) for x in many(db,q,a=account.id,server=account.server_id)]
    @router.get("/tickets/{ticket_id}")
    def ticket(ticket_id:int,account=Depends(current_account),db=Depends(db_dep)):
        row=one(db,"SELECT t.* FROM v25_tickets t JOIN accounts requester ON requester.id=t.requester_id WHERE t.id=:i AND requester.server_id=:server",i=ticket_id,server=account.server_id)
        if not row or (row["requester_id"]!=account.id and level(db,account)<1): raise HTTPException(404,"Ticket not found")
        return {"ticket":dict(row),"messages":[dict(x) for x in many(db,"SELECT * FROM v25_ticket_messages WHERE ticket_id=:i ORDER BY id",i=ticket_id)]}
    @router.post("/tickets/{ticket_id}/messages")
    def ticket_message(ticket_id:int,data:MessageIn,account=Depends(current_account),db=Depends(db_dep)):
        row=one(db,"SELECT t.* FROM v25_tickets t JOIN accounts requester ON requester.id=t.requester_id WHERE t.id=:i AND requester.server_id=:server",i=ticket_id,server=account.server_id); admin=level(db,account)>=1
        if not row or (row["requester_id"]!=account.id and not admin): raise HTTPException(404,"Ticket not found")
        db.execute(text("INSERT INTO v25_ticket_messages(ticket_id,author_id,body,created_at) VALUES(:i,:a,:b,:t)"),{"i":ticket_id,"a":account.id,"b":data.body,"t":now()}); db.execute(text("UPDATE v25_tickets SET updated_at=:t,status=CASE WHEN :ad=1 THEN 'waiting_player' ELSE 'open' END WHERE id=:i"),{"t":now(),"ad":1 if admin else 0,"i":ticket_id}); audit(db,account.id,row["requester_id"],"ticket.message",data.body); db.commit(); return {"success":True}
    @router.patch("/tickets/{ticket_id}/assign")
    def assign(ticket_id:int,data:AssignIn,account=Depends(current_account),db=Depends(db_dep)):
        require(db,account,"tickets.assign")
        row=one(db,"SELECT t.id,t.requester_id FROM v25_tickets t JOIN accounts requester ON requester.id=t.requester_id WHERE t.id=:i AND requester.server_id=:server",i=ticket_id,server=account.server_id)
        if not row: raise HTTPException(404,"Ticket not found on this server")
        if not one(db,"SELECT r.account_id FROM v25_admin_roles r JOIN accounts a ON a.id=r.account_id WHERE r.account_id=:a AND r.active=1 AND a.server_id=:server",a=data.admin_id,server=account.server_id): raise HTTPException(400,"Target is not a V25 admin on this server")
        db.execute(text("UPDATE v25_tickets SET assigned_admin_id=:a,status='in_progress',updated_at=:t WHERE id=:i"),{"a":data.admin_id,"t":now(),"i":ticket_id})
        audit(db,account.id,row["requester_id"],"ticket.assign",str(data.admin_id)); db.commit()
        return {"success":True,"assigned_admin_id":data.admin_id}
    @router.patch("/tickets/{ticket_id}/status")
    def status(ticket_id:int,data:StatusIn,account=Depends(current_account),db=Depends(db_dep)):
        require(db,account,"tickets.reply"); row=one(db,"SELECT * FROM v25_tickets WHERE id=:i",i=ticket_id)
        if not row or (row["requester_id"]!=account.id and level(db,account)<1): raise HTTPException(404,"Ticket not found")
        db.execute(text("UPDATE v25_tickets SET status=:s,closed_by=:c,updated_at=:t WHERE id=:i"),{"s":data.status,"c":account.id if data.status=="closed" else None,"t":now(),"i":ticket_id}); audit(db,account.id,row["requester_id"],"ticket.status",data.status); db.commit(); return {"success":True,"status":data.status}
    @router.post("/tickets/{ticket_id}/rating")
    def rating(ticket_id:int,data:RatingIn,account=Depends(current_account),db=Depends(db_dep)):
        row=one(db,"SELECT * FROM v25_tickets WHERE id=:i AND requester_id=:a",i=ticket_id,a=account.id)
        if not row or row["status"]!="closed": raise HTTPException(400,"Only requester can rate a closed ticket")
        db.execute(text("UPDATE v25_tickets SET rating=:r,updated_at=:t WHERE id=:i"),{"r":data.rating,"t":now(),"i":ticket_id}); audit(db,account.id,None,"ticket.rating",str(data.rating)); db.commit(); return {"success":True,"rating":data.rating}
    @router.post("/reports")
    def report(data:ReportIn,account=Depends(current_account),db=Depends(db_dep)):
        if data.target_id is not None: account_or_404(db,data.target_id,account.server_id)
        r=db.execute(text("INSERT INTO v25_reports(reporter_id,target_id,category,description,created_at,updated_at) VALUES(:a,:t,:c,:d,:x,:x) RETURNING id"),{"a":account.id,"t":data.target_id,"c":data.category,"d":data.description,"x":now()}).first(); audit(db,account.id,data.target_id,"report.create",data.description); db.commit(); return {"report_id":r[0] if r else 0,"status":"open"}
    @router.get("/admin/dashboard")
    def dashboard(account=Depends(current_account),db=Depends(db_dep)):
        require(db,account,"players.read"); return {"players_total":one(db,"SELECT COUNT(*) n FROM accounts WHERE server_id=:server",server=account.server_id)["n"],"online_players":sum(1 for x in many(db,"SELECT id FROM accounts WHERE server_id=:server",server=account.server_id) if live_world.is_online(x["id"])),"open_tickets":one(db,"SELECT COUNT(*) n FROM v25_tickets t JOIN accounts a ON a.id=t.requester_id WHERE t.status!='closed' AND a.server_id=:server",server=account.server_id)["n"],"open_reports":one(db,"SELECT COUNT(*) n FROM v25_reports r JOIN accounts a ON a.id=r.reporter_id WHERE r.status='open' AND a.server_id=:server",server=account.server_id)["n"],"active_punishments":one(db,"SELECT COUNT(*) n FROM punishments p JOIN accounts a ON a.id=p.target_account_id WHERE p.active=1 AND a.server_id=:server",server=account.server_id)["n"]}
    @router.post("/admin/roles")
    def set_role(data:RoleIn,account=Depends(current_account),db=Depends(db_dep)):
        require(db,account,"roles.manage"); target=account_or_404(db,data.account_id,account.server_id)
        if LEVELS[data.level]>=level(db,account) and target.id!=account.id: raise HTTPException(403,"Cannot grant an equal or higher level")
        db.execute(text("INSERT INTO v25_admin_roles(account_id,level,assigned_by,reason,updated_at) VALUES(:a,:l,:b,:r,:t) ON CONFLICT(account_id) DO UPDATE SET level=:l,assigned_by=:b,reason=:r,active=1,updated_at=:t"),{"a":target.id,"l":data.level,"b":account.id,"r":data.reason,"t":now()}); audit(db,account.id,target.id,"role.set",data.reason,"{}",data.level); db.commit(); return {"success":True,"account_id":target.id,"level":data.level}
    @router.get("/admin/audit")
    def admin_audit(limit:int=200,account=Depends(current_account),db=Depends(db_dep)):
        require(db,account,"players.read"); return [dict(x) for x in many(db,"SELECT au.* FROM v25_audit au JOIN accounts actor ON actor.id=au.admin_id LEFT JOIN accounts target ON target.id=au.target_id WHERE actor.server_id=:server AND (target.id IS NULL OR target.server_id=:server) ORDER BY au.id DESC LIMIT :l",server=account.server_id,l=max(1,min(limit,500)))]
    @router.post("/admin/announcements")
    def announcement(data:AnnouncementIn,account=Depends(current_account),db=Depends(db_dep)):
        require(db,account,"announcements.create"); r=db.execute(text("INSERT INTO v25_announcements(admin_id,title,body,audience,created_at) VALUES(:a,:t,:b,:u,:x) RETURNING id"),{"a":account.id,"t":data.title,"b":data.body,"u":data.audience,"x":now()}).first(); audit(db,account.id,None,"announcement.create",data.title); db.commit(); return {"announcement_id":r[0] if r else 0}
    @router.get("/announcements")
    def announcements(account=Depends(current_account),db=Depends(db_dep)): return [dict(x) for x in many(db,"SELECT n.* FROM v25_announcements n JOIN accounts creator ON creator.id=n.admin_id WHERE n.active=1 AND creator.server_id=:server ORDER BY n.id DESC LIMIT 100",server=account.server_id)]
    @router.post("/admin/events")
    def event(data:EventIn,account=Depends(current_account),db=Depends(db_dep)):
        require(db,account,"events.manage"); r=db.execute(text("INSERT INTO v25_events(admin_id,title,details,starts_at,ends_at,created_at) VALUES(:a,:t,:d,:s,:e,:x) RETURNING id"),{"a":account.id,"t":data.title,"d":data.details,"s":data.starts_at,"e":data.ends_at,"x":now()}).first(); audit(db,account.id,None,"event.create",data.title); db.commit(); return {"event_id":r[0] if r else 0}
    @router.get("/events")
    def events(account=Depends(current_account),db=Depends(db_dep)): return [dict(x) for x in many(db,"SELECT e.* FROM v25_events e JOIN accounts creator ON creator.id=e.admin_id WHERE e.status='scheduled' AND creator.server_id=:server ORDER BY e.starts_at",server=account.server_id)]
    @router.get("/admin/factions/applications")
    def faction_applications(account=Depends(current_account),db=Depends(db_dep)):
        require(db,account,"factions.manage"); return [dict(x) for x in many(db,"SELECT fa.* FROM faction_applications fa JOIN accounts applicant ON applicant.id=fa.account_id WHERE applicant.server_id=:server ORDER BY fa.id DESC LIMIT 300",server=account.server_id)]
    @router.patch("/admin/factions/applications/{application_id}")
    def faction_application(application_id:int,data:ReviewIn,account=Depends(current_account),db=Depends(db_dep)):
        require(db,account,"factions.manage"); row=db.get(FactionApplication,application_id)
        if not row or not db.scalar(__import__('sqlalchemy').select(Account.id).where(Account.id==row.account_id,Account.server_id==account.server_id)): raise HTTPException(404,"Application not found on this server")
        row.status=data.status; row.reviewed_by=account.id; audit(db,account.id,row.account_id,"faction.application."+data.status,data.reason); db.commit(); return {"success":True,"status":row.status}
    @router.get("/admin/reports")
    def admin_reports(account=Depends(current_account),db=Depends(db_dep)):
        require(db,account,"reports.read"); return [dict(x) for x in many(db,"SELECT r.* FROM v25_reports r JOIN accounts reporter ON reporter.id=r.reporter_id LEFT JOIN accounts target ON target.id=r.target_id WHERE reporter.server_id=:server AND (target.id IS NULL OR target.server_id=:server) ORDER BY r.id DESC LIMIT 300",server=account.server_id)]
    @router.patch("/admin/reports/{report_id}")
    def review_report(report_id:int,data:ReviewIn,account=Depends(current_account),db=Depends(db_dep)):
        require(db,account,"reports.read"); row=one(db,"SELECT r.* FROM v25_reports r JOIN accounts reporter ON reporter.id=r.reporter_id LEFT JOIN accounts target ON target.id=r.target_id WHERE r.id=:i AND reporter.server_id=:server AND (target.id IS NULL OR target.server_id=:server)",i=report_id,server=account.server_id)
        if not row: raise HTTPException(404,"Report not found")
        db.execute(text("UPDATE v25_reports SET status=:s,assigned_admin_id=:a,updated_at=:t WHERE id=:i"),{"s":data.status,"a":account.id,"t":now(),"i":report_id}); audit(db,account.id,row["target_id"],"report."+data.status,data.reason); db.commit(); return {"success":True,"status":data.status}
    @router.get("/admin/assets")
    def assets(account=Depends(current_account),db=Depends(db_dep)):
        require(db,account,"vehicles.manage"); return {"vehicles":[dict(x) for x in many(db,"SELECT v.id,v.owner_account_id,v.model_id,v.plate,v.health,v.stored,v.locked FROM owned_vehicles v JOIN accounts owner ON owner.id=v.owner_account_id WHERE owner.server_id=:server ORDER BY v.id DESC LIMIT 300",server=account.server_id)],"properties":[dict(x) for x in many(db,"SELECT p.id,p.owner_account_id,p.property_key,p.display_name FROM owned_properties p JOIN accounts owner ON owner.id=p.owner_account_id WHERE owner.server_id=:server ORDER BY p.id DESC LIMIT 300",server=account.server_id)],"auctions":[dict(x) for x in many(db,"SELECT a.id,a.seller_id,a.title,a.status,a.highest_bid,a.ends_at FROM auction_listings a JOIN accounts seller ON seller.id=a.seller_id WHERE seller.server_id=:server ORDER BY a.id DESC LIMIT 300",server=account.server_id)]}
    @router.get("/admin/auctions")
    def auctions(account=Depends(current_account),db=Depends(db_dep)):
        require(db,account,"auctions.review"); return [dict(x) for x in many(db,"SELECT a.* FROM auction_listings a JOIN accounts seller ON seller.id=a.seller_id WHERE seller.server_id=:server ORDER BY a.id DESC LIMIT 300",server=account.server_id)]
    @router.patch("/admin/auctions/{listing_id}")
    def review_auction(listing_id:int,data:ReviewIn,account=Depends(current_account),db=Depends(db_dep)):
        require(db,account,"auctions.review"); row=db.get(AuctionListing,listing_id)
        if not row or not db.scalar(__import__('sqlalchemy').select(Account.id).where(Account.id==row.seller_id,Account.server_id==account.server_id)): raise HTTPException(404,"Auction not found on this server")
        row.status="cancelled" if data.status in ("rejected","closed","dismissed") else row.status; audit(db,account.id,row.seller_id,"auction.review",data.reason); db.commit(); return {"success":True,"status":row.status}
    @router.post("/admin/notifications")
    def notification(data:NoticeIn,account=Depends(current_account),db=Depends(db_dep)):
        require(db,account,"notifications.send")
        if data.target_id is not None: account_or_404(db,data.target_id,account.server_id)
        r=db.execute(text("INSERT INTO v25_notifications(admin_id,target_id,title,body,created_at) VALUES(:a,:t,:h,:b,:x) RETURNING id"),{"a":account.id,"t":data.target_id,"h":data.title,"b":data.body,"x":now()}).first(); audit(db,account.id,data.target_id,"notification.send",data.title); db.commit(); return {"notification_id":r[0] if r else 0}
    @router.get("/notifications")
    def notifications(account=Depends(current_account),db=Depends(db_dep)): return [dict(x) for x in many(db,"SELECT n.* FROM v25_notifications n JOIN accounts creator ON creator.id=n.admin_id WHERE (n.target_id=:a OR n.target_id IS NULL) AND creator.server_id=:server ORDER BY n.id DESC LIMIT 100",a=account.id,server=account.server_id)]
    @router.post("/admin/economy/adjust")
    def economy(data:EconomyIn,account=Depends(current_account),db=Depends(db_dep)):
        require(db,account,"economy.manage"); account_or_404(db,data.target_id,account.server_id); p=db.get(Profile,data.target_id)
        before=p.bank; after=before+data.amount
        if after<0 or after>2000000000: raise HTTPException(400,"Balance outside safe bounds")
        p.bank=after; db.execute(text("INSERT INTO v25_economy_actions(admin_id,target_id,action,amount,reason,created_at) VALUES(:a,:t,'bank_adjust',:n,:r,:x)"),{"a":account.id,"t":data.target_id,"n":data.amount,"r":data.reason,"x":now()}); audit(db,account.id,data.target_id,"economy.adjust",data.reason,str(before),str(after)); db.commit(); return {"success":True,"before":before,"after":after}
    @router.get("/admin/tools/summary")
    def tools(account=Depends(current_account),db=Depends(db_dep)):
        require(db,account,"players.read"); return {"factions":many(db,"SELECT fm.faction_id,COUNT(*) members FROM faction_memberships fm JOIN accounts a ON a.id=fm.account_id WHERE a.server_id=:server GROUP BY fm.faction_id",server=account.server_id),"applications":many(db,"SELECT fa.id,fa.account_id,fa.faction_id,fa.status FROM faction_applications fa JOIN accounts a ON a.id=fa.account_id WHERE fa.status='pending' AND a.server_id=:server ORDER BY fa.id DESC",server=account.server_id),"auctions":many(db,"SELECT al.id,al.seller_id,al.title,al.status,al.highest_bid FROM auction_listings al JOIN accounts seller ON seller.id=al.seller_id WHERE al.status='open' AND seller.server_id=:server ORDER BY al.id DESC",server=account.server_id),"vehicles":one(db,"SELECT COUNT(*) n FROM owned_vehicles v JOIN accounts a ON a.id=v.owner_account_id WHERE a.server_id=:server",server=account.server_id)["n"],"properties":one(db,"SELECT COUNT(*) n FROM owned_properties p JOIN accounts a ON a.id=p.owner_account_id WHERE a.server_id=:server",server=account.server_id)["n"],"reports":many(db,"SELECT r.* FROM v25_reports r JOIN accounts reporter ON reporter.id=r.reporter_id LEFT JOIN accounts target ON target.id=r.target_id WHERE r.status='open' AND reporter.server_id=:server AND (target.id IS NULL OR target.server_id=:server) ORDER BY r.id DESC LIMIT 100",server=account.server_id)}
    app.include_router(router)
