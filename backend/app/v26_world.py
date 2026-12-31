"""WISE CITY RP V26 social and live-world services.
Voice and calls are opt-in signaling/session records only. No audio is claimed without a media server.
"""
import time, secrets, math
from typing import Optional
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text, select

def install(engine):
    ddl=[
    "CREATE TABLE IF NOT EXISTS v26_preferences (account_id INTEGER PRIMARY KEY, social_enabled INTEGER NOT NULL DEFAULT 1, voice_enabled INTEGER NOT NULL DEFAULT 0, weather_effects INTEGER NOT NULL DEFAULT 1, crowd_effects INTEGER NOT NULL DEFAULT 1, low_end_mode INTEGER NOT NULL DEFAULT 0, muted_until INTEGER NOT NULL DEFAULT 0, updated_at INTEGER NOT NULL)",
    "CREATE TABLE IF NOT EXISTS v26_relationships (id INTEGER PRIMARY KEY AUTOINCREMENT, requester_id INTEGER NOT NULL, target_id INTEGER NOT NULL, kind VARCHAR(20) NOT NULL, status VARCHAR(16) NOT NULL DEFAULT 'pending', created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL)",
    "CREATE TABLE IF NOT EXISTS v26_visits (id INTEGER PRIMARY KEY AUTOINCREMENT, host_id INTEGER NOT NULL, visitor_id INTEGER NOT NULL, location_key VARCHAR(48) NOT NULL, starts_at INTEGER NOT NULL, ends_at INTEGER NOT NULL, status VARCHAR(16) NOT NULL DEFAULT 'planned')",
    "CREATE TABLE IF NOT EXISTS v26_gifts (id INTEGER PRIMARY KEY AUTOINCREMENT, sender_id INTEGER NOT NULL, receiver_id INTEGER NOT NULL, item_id VARCHAR(48) NOT NULL, quantity INTEGER NOT NULL, message VARCHAR(300) NOT NULL DEFAULT '', created_at INTEGER NOT NULL)",
    "CREATE TABLE IF NOT EXISTS v26_groups (id INTEGER PRIMARY KEY AUTOINCREMENT, owner_id INTEGER NOT NULL, name VARCHAR(80) NOT NULL, activity_key VARCHAR(48) NOT NULL, status VARCHAR(16) NOT NULL DEFAULT 'open', created_at INTEGER NOT NULL)",
    "CREATE TABLE IF NOT EXISTS v26_group_members (group_id INTEGER NOT NULL, account_id INTEGER NOT NULL, status VARCHAR(16) NOT NULL DEFAULT 'joined', joined_at INTEGER NOT NULL, PRIMARY KEY(group_id,account_id))",
    "CREATE TABLE IF NOT EXISTS v26_voice_sessions (id INTEGER PRIMARY KEY AUTOINCREMENT, owner_id INTEGER NOT NULL, channel_type VARCHAR(24) NOT NULL, channel_key VARCHAR(64) NOT NULL, media_backend VARCHAR(24) NOT NULL DEFAULT 'signaling_only', active INTEGER NOT NULL DEFAULT 1, created_at INTEGER NOT NULL, expires_at INTEGER NOT NULL)",
    "CREATE TABLE IF NOT EXISTS v26_voice_members (session_id INTEGER NOT NULL, account_id INTEGER NOT NULL, muted INTEGER NOT NULL DEFAULT 0, joined_at INTEGER NOT NULL, PRIMARY KEY(session_id,account_id))",
    "CREATE TABLE IF NOT EXISTS v26_calls (id INTEGER PRIMARY KEY AUTOINCREMENT, caller_id INTEGER NOT NULL, callee_id INTEGER NOT NULL, status VARCHAR(16) NOT NULL DEFAULT 'ringing', signaling_token VARCHAR(96) NOT NULL, started_at INTEGER NOT NULL, ended_at INTEGER)",
    "CREATE TABLE IF NOT EXISTS v26_radio_channels (channel_key VARCHAR(64) PRIMARY KEY, channel_type VARCHAR(24) NOT NULL, faction_id VARCHAR(32), vehicle_id INTEGER, active INTEGER NOT NULL DEFAULT 1)",
    "CREATE TABLE IF NOT EXISTS v26_events (id INTEGER PRIMARY KEY AUTOINCREMENT, creator_id INTEGER NOT NULL, event_type VARCHAR(32) NOT NULL, title VARCHAR(120) NOT NULL, location_key VARCHAR(48) NOT NULL, starts_at INTEGER NOT NULL, ends_at INTEGER NOT NULL, status VARCHAR(16) NOT NULL DEFAULT 'scheduled', reward INTEGER NOT NULL DEFAULT 0, weather_override VARCHAR(24), created_at INTEGER NOT NULL)",
    "CREATE TABLE IF NOT EXISTS v26_event_members (event_id INTEGER NOT NULL, account_id INTEGER NOT NULL, score INTEGER NOT NULL DEFAULT 0, completed INTEGER NOT NULL DEFAULT 0, joined_at INTEGER NOT NULL, PRIMARY KEY(event_id,account_id))",
    "CREATE TABLE IF NOT EXISTS v26_world_state (id INTEGER PRIMARY KEY, day_seconds INTEGER NOT NULL DEFAULT 43200, weather VARCHAR(24) NOT NULL DEFAULT 'clear', intensity INTEGER NOT NULL DEFAULT 0, traffic_level INTEGER NOT NULL DEFAULT 1, updated_at INTEGER NOT NULL)",
    "CREATE TABLE IF NOT EXISTS v26_incidents (id INTEGER PRIMARY KEY AUTOINCREMENT, incident_type VARCHAR(32) NOT NULL, location_key VARCHAR(48) NOT NULL, severity INTEGER NOT NULL, starts_at INTEGER NOT NULL, ends_at INTEGER NOT NULL, status VARCHAR(16) NOT NULL DEFAULT 'active', created_at INTEGER NOT NULL)",
    "CREATE TABLE IF NOT EXISTS v26_location_events (id INTEGER PRIMARY KEY AUTOINCREMENT, location_key VARCHAR(48) NOT NULL, event_key VARCHAR(48) NOT NULL, min_hour INTEGER NOT NULL, max_hour INTEGER NOT NULL, weather VARCHAR(24) NOT NULL DEFAULT 'any', reward INTEGER NOT NULL DEFAULT 0, active INTEGER NOT NULL DEFAULT 1)",
    "CREATE TABLE IF NOT EXISTS v26_audit (id INTEGER PRIMARY KEY AUTOINCREMENT, account_id INTEGER NOT NULL, operation VARCHAR(64) NOT NULL, target_id INTEGER, payload VARCHAR(1000) NOT NULL DEFAULT '', created_at INTEGER NOT NULL)",
    ]
    ddl.extend([
    "CREATE TABLE IF NOT EXISTS v26_server_world_state (server_id VARCHAR(64) PRIMARY KEY, day_seconds INTEGER NOT NULL DEFAULT 43200, weather VARCHAR(24) NOT NULL DEFAULT 'clear', intensity INTEGER NOT NULL DEFAULT 0, traffic_level INTEGER NOT NULL DEFAULT 1, updated_at INTEGER NOT NULL)",
    "CREATE TABLE IF NOT EXISTS v26_server_incidents (id INTEGER PRIMARY KEY AUTOINCREMENT, server_id VARCHAR(64) NOT NULL, incident_type VARCHAR(32) NOT NULL, location_key VARCHAR(48) NOT NULL, severity INTEGER NOT NULL, starts_at INTEGER NOT NULL, ends_at INTEGER NOT NULL, status VARCHAR(16) NOT NULL DEFAULT 'active', created_at INTEGER NOT NULL)",
    "CREATE TABLE IF NOT EXISTS v26_server_radio_channels (server_id VARCHAR(64) NOT NULL, channel_key VARCHAR(64) NOT NULL, channel_type VARCHAR(24) NOT NULL, faction_id VARCHAR(32), active INTEGER NOT NULL DEFAULT 1, PRIMARY KEY(server_id,channel_key))",
    ])
    with engine.begin() as c:
        for q in ddl: c.execute(text(q))

def register_v26(app, engine, SessionLocal, Account, Profile, PlayerItem, FactionMembership, current_account, db_dep, live_world):
    install(engine); router=APIRouter(prefix="/v26",tags=["V26 Social and Live World"]); now=lambda:int(time.time())
    def one(db,sql,**p): return db.execute(text(sql),p).mappings().first()
    def many(db,sql,**p): return db.execute(text(sql),p).mappings().all()
    def audit(db,aid,op,target=None,payload=""): db.execute(text("INSERT INTO v26_audit(account_id,operation,target_id,payload,created_at) VALUES(:a,:o,:t,:p,:x)"),{"a":aid,"o":op,"t":target,"p":payload[:1000],"x":now()})
    def pref(db,aid):
        r=one(db,"SELECT * FROM v26_preferences WHERE account_id=:a",a=aid)
        if not r: db.execute(text("INSERT INTO v26_preferences(account_id,updated_at) VALUES(:a,:t)"),{"a":aid,"t":now()}); db.commit(); r=one(db,"SELECT * FROM v26_preferences WHERE account_id=:a",a=aid)
        return r
    def exists(db,aid,server_id=None):
        player=db.get(Account,aid)
        if not player or (server_id is not None and player.server_id!=server_id):
            raise HTTPException(404,"Player not found on this server")
    class PrefIn(BaseModel): social_enabled:bool=True; voice_enabled:bool=False; weather_effects:bool=True; crowd_effects:bool=True; low_end_mode:bool=False
    class RelationIn(BaseModel): target_id:int=Field(gt=0); kind:str=Field(pattern="^(friend|family|marriage)$")
    class DecisionIn(BaseModel): decision:str=Field(pattern="^(accept|reject|end)$")
    class VisitIn(BaseModel): visitor_id:int=Field(gt=0); location_key:str=Field(min_length=2,max_length=48); starts_at:int=Field(gt=0); ends_at:int=Field(gt=0)
    class GiftIn(BaseModel): receiver_id:int=Field(gt=0); item_id:str=Field(min_length=2,max_length=48); quantity:int=Field(gt=0,le=100); message:str=Field(default="",max_length=300)
    class GroupIn(BaseModel): name:str=Field(min_length=3,max_length=80); activity_key:str=Field(min_length=2,max_length=48)
    class ChannelIn(BaseModel): channel_type:str=Field(pattern="^(proximity|faction|private|vehicle|radio)$"); channel_key:str=Field(min_length=2,max_length=64)
    class CallIn(BaseModel): callee_id:int=Field(gt=0)
    class EventIn(BaseModel): event_type:str=Field(pattern="^(race|festival|contest|seasonal|city|challenge|police|army|guard)$"); title:str=Field(min_length=3,max_length=120); location_key:str=Field(min_length=2,max_length=48); starts_at:int=Field(gt=0); ends_at:int=Field(gt=0); reward:int=Field(default=0,ge=0,le=1000000); weather_override:str=Field(default="",max_length=24)
    class EventDecisionIn(BaseModel): decision:str=Field(pattern="^(join|leave|complete)$"); score:int=Field(default=0,ge=0,le=100000)
    class GroupMemberActionIn(BaseModel): action:str=Field(pattern="^(remove|promote|demote)$")
    class WorldIn(BaseModel): day_seconds:int=Field(ge=0,le=86399); weather:str=Field(pattern="^(clear|rain|snow|fog|storm)$"); intensity:int=Field(ge=0,le=5); traffic_level:int=Field(ge=0,le=5)
    class IncidentIn(BaseModel): incident_type:str=Field(min_length=2,max_length=32); location_key:str=Field(min_length=2,max_length=48); severity:int=Field(ge=1,le=5); duration_seconds:int=Field(default=900,ge=60,le=86400)
    @router.get("/catalog")
    def catalog(): return {"version":"V26","optional_features":{"voice":{"available":False,"mode":"signaling_only","requires_media_server":True},"calls":{"available":False,"mode":"signaling_only","requires_media_server":True},"weather_effects":True,"crowd_effects":True},"event_types":["race","festival","contest","seasonal","city","challenge","police","army","guard"]}
    @router.put("/preferences")
    def preferences(data:PrefIn,account=Depends(current_account),db=Depends(db_dep)):
        db.execute(text("INSERT INTO v26_preferences(account_id,social_enabled,voice_enabled,weather_effects,crowd_effects,low_end_mode,updated_at) VALUES(:a,:s,:v,:w,:c,:l,:t) ON CONFLICT(account_id) DO UPDATE SET social_enabled=:s,voice_enabled=:v,weather_effects=:w,crowd_effects=:c,low_end_mode=:l,updated_at=:t"),{"a":account.id,"s":int(data.social_enabled),"v":int(data.voice_enabled),"w":int(data.weather_effects),"c":int(data.crowd_effects),"l":int(data.low_end_mode),"t":now()}); audit(db,account.id,"preferences.update",None,str(data.model_dump())); db.commit(); return {"success":True,"preferences":dict(pref(db,account.id))}
    @router.get("/preferences")
    def get_preferences(account=Depends(current_account),db=Depends(db_dep)): return dict(pref(db,account.id))
    @router.post("/social/relationships")
    def relation(data:RelationIn,account=Depends(current_account),db=Depends(db_dep)):
        exists(db,data.target_id,account.server_id)
        if data.target_id==account.id: raise HTTPException(400,"Cannot relate to yourself")
        db.execute(text("INSERT INTO v26_relationships(requester_id,target_id,kind,created_at,updated_at) VALUES(:a,:t,:k,:x,:x)"),{"a":account.id,"t":data.target_id,"k":data.kind,"x":now()}); audit(db,account.id,"social.relationship.request",data.target_id,data.kind); db.commit(); return {"success":True,"status":"pending"}
    @router.get("/social/relationships")
    def relationships(account=Depends(current_account),db=Depends(db_dep)):
        rows=many(db,"SELECT r.*, CASE WHEN r.requester_id=:a THEN r.target_id ELSE r.requester_id END peer_id FROM v26_relationships r WHERE (r.requester_id=:a OR r.target_id=:a) AND EXISTS (SELECT 1 FROM accounts peer WHERE peer.id=CASE WHEN r.requester_id=:a THEN r.target_id ELSE r.requester_id END AND peer.server_id=:server) ORDER BY r.id DESC",a=account.id,server=account.server_id)
        return [{**dict(x),"peer_online":live_world.is_online(x["peer_id"])} for x in rows]
    @router.patch("/social/relationships/{relationship_id}")
    def relation_decision(relationship_id:int,data:DecisionIn,account=Depends(current_account),db=Depends(db_dep)):
        r=one(db,"SELECT * FROM v26_relationships WHERE id=:i AND (target_id=:a OR requester_id=:a) AND requester_id IN (SELECT id FROM accounts WHERE server_id=:server) AND target_id IN (SELECT id FROM accounts WHERE server_id=:server)",i=relationship_id,a=account.id,server=account.server_id)
        if not r: raise HTTPException(404,"Relationship not found")
        status="accepted" if data.decision=="accept" else "rejected" if data.decision=="reject" else "ended"; db.execute(text("UPDATE v26_relationships SET status=:s,updated_at=:t WHERE id=:i"),{"s":status,"t":now(),"i":relationship_id}); audit(db,account.id,"social.relationship."+data.decision,r["requester_id"]); db.commit(); return {"success":True,"status":status}
    @router.post("/social/visits")
    def visit(data:VisitIn,account=Depends(current_account),db=Depends(db_dep)):
        exists(db,data.visitor_id,account.server_id)
        if data.ends_at <= data.starts_at or data.starts_at < now():
            raise HTTPException(400, "Visit must have a future start and positive duration")
        db.execute(
            text("INSERT INTO v26_visits(host_id,visitor_id,location_key,starts_at,ends_at) VALUES(:h,:v,:l,:s,:e)"),
            {"h": account.id, "v": data.visitor_id, "l": data.location_key,
             "s": data.starts_at, "e": data.ends_at},
        )
        audit(db, account.id, "social.visit.create", data.visitor_id, data.location_key)
        db.commit()
        return {"success": True, "status": "planned"}
    @router.get("/social/visits")
    def visits(account=Depends(current_account),db=Depends(db_dep)): return [dict(x) for x in many(db,"SELECT * FROM v26_visits WHERE (host_id=:a OR visitor_id=:a) AND host_id IN (SELECT id FROM accounts WHERE server_id=:server) AND visitor_id IN (SELECT id FROM accounts WHERE server_id=:server) ORDER BY id DESC",a=account.id,server=account.server_id)]
    @router.post("/social/gifts")
    def gift(data:GiftIn,account=Depends(current_account),db=Depends(db_dep)):
        exists(db,data.receiver_id,account.server_id)
        row=db.scalar(select(PlayerItem).where(PlayerItem.account_id==account.id,PlayerItem.item_id==data.item_id).with_for_update())
        if not row or row.quantity<data.quantity: raise HTTPException(400,"Insufficient gift item")
        row.quantity-=data.quantity; receiver=db.scalar(select(PlayerItem).where(PlayerItem.account_id==data.receiver_id,PlayerItem.item_id==data.item_id).with_for_update());
        if receiver: receiver.quantity+=data.quantity
        else: db.add(PlayerItem(account_id=data.receiver_id,item_id=data.item_id,quantity=data.quantity))
        db.execute(text("INSERT INTO v26_gifts(sender_id,receiver_id,item_id,quantity,message,created_at) VALUES(:s,:r,:i,:q,:m,:t)"),{"s":account.id,"r":data.receiver_id,"i":data.item_id,"q":data.quantity,"m":data.message,"t":now()}); audit(db,account.id,"social.gift",data.receiver_id,data.item_id); db.commit(); return {"success":True,"item_id":data.item_id,"quantity":data.quantity}
    @router.get("/social/gifts")
    def gift_history(account=Depends(current_account),db=Depends(db_dep)):
        return [dict(x) for x in many(db,"SELECT * FROM v26_gifts WHERE (sender_id=:a OR receiver_id=:a) AND sender_id IN (SELECT id FROM accounts WHERE server_id=:server) AND receiver_id IN (SELECT id FROM accounts WHERE server_id=:server) ORDER BY id DESC LIMIT 200",a=account.id,server=account.server_id)]
    @router.post("/social/groups")
    def group(data:GroupIn,account=Depends(current_account),db=Depends(db_dep)):
        r=db.execute(text("INSERT INTO v26_groups(owner_id,name,activity_key,created_at) VALUES(:a,:n,:k,:t) RETURNING id"),{"a":account.id,"n":data.name,"k":data.activity_key,"t":now()}).first(); gid=r[0] if r else 0; db.execute(text("INSERT INTO v26_group_members(group_id,account_id,joined_at) VALUES(:g,:a,:t)"),{"g":gid,"a":account.id,"t":now()}); audit(db,account.id,"social.group.create",None,data.name); db.commit(); return {"group_id":gid}
    @router.post("/social/groups/{group_id}/join")
    def group_join(group_id:int,account=Depends(current_account),db=Depends(db_dep)):
        if not one(db,"SELECT g.id FROM v26_groups g JOIN accounts owner ON owner.id=g.owner_id WHERE g.id=:g AND g.status='open' AND owner.server_id=:server",g=group_id,server=account.server_id): raise HTTPException(404,"Group not found")
        db.execute(text("INSERT INTO v26_group_members(group_id,account_id,joined_at) VALUES(:g,:a,:t) ON CONFLICT(group_id,account_id) DO UPDATE SET status='joined'"),{"g":group_id,"a":account.id,"t":now()}); audit(db,account.id,"social.group.join",None,str(group_id)); db.commit(); return {"success":True}
    @router.get("/social/groups")
    def groups(account=Depends(current_account),db=Depends(db_dep)):
        return [dict(x) for x in many(db,"SELECT g.*, (SELECT COUNT(*) FROM v26_group_members m JOIN accounts member_account ON member_account.id=m.account_id WHERE m.group_id=g.id AND m.status='joined' AND member_account.server_id=:server) member_count, CASE WHEN g.owner_id=:a THEN 1 ELSE 0 END is_owner FROM v26_groups g WHERE g.status='open' AND EXISTS (SELECT 1 FROM accounts owner WHERE owner.id=g.owner_id AND owner.server_id=:server) ORDER BY g.id DESC",a=account.id,server=account.server_id)]
    @router.get("/social/groups/{group_id}")
    def group_detail(group_id:int,account=Depends(current_account),db=Depends(db_dep)):
        g=one(db,"SELECT * FROM v26_groups WHERE id=:g AND owner_id IN (SELECT id FROM accounts WHERE server_id=:server)",g=group_id,server=account.server_id)
        if not g: raise HTTPException(404,"Group not found")
        members=[dict(x) for x in many(db,"SELECT m.*, p.display_name FROM v26_group_members m LEFT JOIN profiles p ON p.account_id=m.account_id WHERE m.group_id=:g AND m.account_id IN (SELECT id FROM accounts WHERE server_id=:server) ORDER BY m.joined_at",g=group_id,server=account.server_id)]
        return {"group":dict(g),"members":members,"is_owner":g["owner_id"]==account.id}
    @router.post("/social/groups/{group_id}/leave")
    def group_leave(group_id:int,account=Depends(current_account),db=Depends(db_dep)):
        g=one(db,"SELECT g.* FROM v26_groups g JOIN accounts owner ON owner.id=g.owner_id WHERE g.id=:g AND owner.server_id=:server",g=group_id,server=account.server_id)
        if not g: raise HTTPException(404,"Group not found")
        if g["owner_id"]==account.id: raise HTTPException(400,"Owner must close or transfer the group before leaving")
        db.execute(text("UPDATE v26_group_members SET status='left' WHERE group_id=:g AND account_id=:a"),{"g":group_id,"a":account.id}); audit(db,account.id,"social.group.leave",None,str(group_id)); db.commit(); return {"success":True,"status":"left"}
    @router.patch("/social/groups/{group_id}/members/{member_id}")
    def group_member_action(group_id:int,member_id:int,data:GroupMemberActionIn,account=Depends(current_account),db=Depends(db_dep)):
        g=one(db,"SELECT g.* FROM v26_groups g JOIN accounts owner ON owner.id=g.owner_id WHERE g.id=:g AND owner.server_id=:server",g=group_id,server=account.server_id)
        if not g: raise HTTPException(404,"Group not found")
        exists(db,member_id,account.server_id)
        if g["owner_id"]!=account.id: raise HTTPException(403,"Only group owner can manage members")
        if member_id==account.id: raise HTTPException(400,"Owner cannot manage self")
        member=one(db,"SELECT * FROM v26_group_members WHERE group_id=:g AND account_id=:a AND status='joined' AND account_id IN (SELECT id FROM accounts WHERE server_id=:server)",g=group_id,a=member_id,server=account.server_id)
        if not member: raise HTTPException(404,"Member not found")
        status="removed" if data.action=="remove" else data.action
        db.execute(text("UPDATE v26_group_members SET status=:s WHERE group_id=:g AND account_id=:a"),{"s":status,"g":group_id,"a":member_id}); audit(db,account.id,"social.group.member."+data.action,member_id,str(group_id)); db.commit(); return {"success":True,"status":status}
    @router.post("/voice/sessions")
    def voice_session(data:ChannelIn,account=Depends(current_account),db=Depends(db_dep)):
        p=pref(db,account.id)
        if not p["voice_enabled"]: raise HTTPException(403,"Voice is opt-in and disabled")
        token=secrets.token_urlsafe(32); r=db.execute(text("INSERT INTO v26_voice_sessions(owner_id,channel_type,channel_key,created_at,expires_at) VALUES(:a,:t,:k,:x,:e) RETURNING id"),{"a":account.id,"t":data.channel_type,"k":data.channel_key,"x":now(),"e":now()+3600}).first(); sid=r[0] if r else 0; db.execute(text("INSERT INTO v26_voice_members(session_id,account_id,joined_at) VALUES(:s,:a,:t)"),{"s":sid,"a":account.id,"t":now()}); audit(db,account.id,"voice.session.create",None,data.channel_key); db.commit(); return {"session_id":sid,"signaling_token":token,"media_backend":"signaling_only","audio_active":False,"requires":"WebRTC/SFU media server"}
    @router.post("/voice/sessions/{session_id}/join")
    def voice_join(session_id:int,account=Depends(current_account),db=Depends(db_dep)):
        if not pref(db,account.id)["voice_enabled"]: raise HTTPException(403,"Voice is opt-in and disabled")
        s=one(db,"SELECT vs.* FROM v26_voice_sessions vs JOIN accounts owner ON owner.id=vs.owner_id WHERE vs.id=:s AND vs.active=1 AND vs.expires_at>:t AND owner.server_id=:server",s=session_id,t=now(),server=account.server_id)
        if not s: raise HTTPException(404,"Voice session not found")
        db.execute(text("INSERT INTO v26_voice_members(session_id,account_id,joined_at) VALUES(:s,:a,:t) ON CONFLICT(session_id,account_id) DO NOTHING"),{"s":session_id,"a":account.id,"t":now()}); db.commit(); return {"session_id":session_id,"media_backend":"signaling_only","audio_active":False}
    @router.post("/voice/sessions/{session_id}/mute")
    def voice_mute(session_id:int,account=Depends(current_account),db=Depends(db_dep)):
        member=one(db,"""SELECT vm.account_id FROM v26_voice_members vm
            JOIN v26_voice_sessions vs ON vs.id=vm.session_id
            JOIN accounts owner ON owner.id=vs.owner_id
            WHERE vm.session_id=:session AND vm.account_id=:account
              AND vs.active=1 AND vs.expires_at>:now AND owner.server_id=:server""",
            session=session_id,account=account.id,now=now(),server=account.server_id)
        if not member: raise HTTPException(404,"Voice session not found on this server")
        db.execute(text("UPDATE v26_voice_members SET muted=1 WHERE session_id=:s AND account_id=:a"),
                   {"s":session_id,"a":account.id})
        db.commit()
        return {"success":True,"session_id":session_id,"muted":True,"scope":"signaling_only","audio_active":False}
    @router.post("/calls")
    def call(data:CallIn,account=Depends(current_account),db=Depends(db_dep)):
        if not pref(db,account.id)["voice_enabled"]: raise HTTPException(403,"Calls are opt-in and disabled")
        exists(db,data.callee_id,account.server_id)
        token=secrets.token_urlsafe(32); r=db.execute(text("INSERT INTO v26_calls(caller_id,callee_id,signaling_token,started_at) VALUES(:a,:b,:t,:x) RETURNING id"),{"a":account.id,"b":data.callee_id,"t":token,"x":now()}).first(); audit(db,account.id,"call.start",data.callee_id); db.commit(); return {"call_id":r[0] if r else 0,"status":"ringing","media_backend":"signaling_only","audio_active":False,"requires":"WebRTC/SFU media server","signaling_token":token}
    @router.patch("/calls/{call_id}")
    def call_end(call_id:int,data:DecisionIn,account=Depends(current_account),db=Depends(db_dep)):
        c=one(db,"SELECT * FROM v26_calls WHERE id=:i AND (caller_id=:a OR callee_id=:a) AND caller_id IN (SELECT id FROM accounts WHERE server_id=:server) AND callee_id IN (SELECT id FROM accounts WHERE server_id=:server)",i=call_id,a=account.id,server=account.server_id)
        if not c: raise HTTPException(404,"Call not found")
        status="accepted" if data.decision=="accept" else "declined" if data.decision=="reject" else "ended"; db.execute(text("UPDATE v26_calls SET status=:s,ended_at=:t WHERE id=:i"),{"s":status,"t":now(),"i":call_id}); audit(db,account.id,"call."+status,c["caller_id"]); db.commit(); return {"call_id":call_id,"status":status,"audio_active":False}
    @router.post("/radio/channels")
    def radio(data:ChannelIn,account=Depends(current_account),db=Depends(db_dep)):
        channel_key=data.channel_key
        faction_id=None
        if data.channel_type=="faction":
            member=db.get(FactionMembership,account.id)
            if not member: raise HTTPException(403,"Faction radio required")
            faction_id=str(member.faction_id)
            channel_key="faction:"+faction_id
        db.execute(text("INSERT INTO v26_server_radio_channels(server_id,channel_key,channel_type,faction_id,active) VALUES(:s,:k,:t,:f,1) ON CONFLICT(server_id,channel_key) DO NOTHING"),{"s":account.server_id,"k":channel_key,"t":data.channel_type,"f":faction_id}); audit(db,account.id,"radio.join",None,channel_key); db.commit(); return {"channel_key":channel_key,"channel_type":data.channel_type,"joined":True,"voice_backend":"signaling_only"}
    @router.get("/events")
    def events(account=Depends(current_account),db=Depends(db_dep)): return [dict(x) for x in many(db,"SELECT e.* FROM v26_events e JOIN accounts creator ON creator.id=e.creator_id WHERE e.status='scheduled' AND creator.server_id=:server ORDER BY e.starts_at",server=account.server_id)]
    @router.post("/events")
    def create_event(data:EventIn,account=Depends(current_account),db=Depends(db_dep)):
        if account.role not in ("owner","administrator","senior_admin"):
            raise HTTPException(403,"Only server administration can publish official events")
        if data.ends_at<=data.starts_at or data.starts_at<now():
            raise HTTPException(400,"Event schedule must be in the future with a positive duration")
        r=db.execute(text("INSERT INTO v26_events(creator_id,event_type,title,location_key,starts_at,ends_at,reward,weather_override,created_at) VALUES(:a,:y,:t,:l,:s,:e,:r,:w,:x) RETURNING id"),{"a":account.id,"y":data.event_type,"t":data.title,"l":data.location_key,"s":data.starts_at,"e":data.ends_at,"r":data.reward,"w":data.weather_override,"x":now()}).first(); audit(db,account.id,"event.create",None,data.title); db.commit(); return {"event_id":r[0] if r else 0}
    @router.post("/events/{event_id}")
    def event_action(event_id:int,data:EventDecisionIn,account=Depends(current_account),db=Depends(db_dep)):
        e=one(db,"SELECT e.* FROM v26_events e JOIN accounts creator ON creator.id=e.creator_id WHERE e.id=:i AND creator.server_id=:server",i=event_id,server=account.server_id)
        if not e: raise HTTPException(404,"Event not found")
        if data.decision=="complete":
            raise HTTPException(403,"Event completion requires a server-verified result")
        if data.decision=="join" and now()>=int(e["ends_at"]):
            raise HTTPException(409,"Event is not currently open for participation")
        if data.decision=="leave":
            db.execute(text("DELETE FROM v26_event_members WHERE event_id=:e AND account_id=:a AND completed=0"),
                       {"e":event_id,"a":account.id})
        else:
            db.execute(text("INSERT INTO v26_event_members(event_id,account_id,score,completed,joined_at) VALUES(:e,:a,0,0,:t) ON CONFLICT(event_id,account_id) DO NOTHING"),
                       {"e":event_id,"a":account.id,"t":now()})
        audit(db,account.id,"event."+data.decision,None,str(event_id)); db.commit()
        return {"success":True,"event_id":event_id,"decision":data.decision,"reward":0}
    @router.get("/world/state")
    def world_state(account=Depends(current_account),db=Depends(db_dep)):
        r=one(db,"SELECT * FROM v26_server_world_state WHERE server_id=:server",server=account.server_id)
        if not r: db.execute(text("INSERT INTO v26_server_world_state(server_id,updated_at) VALUES(:server,:t)"),{"server":account.server_id,"t":now()}); db.commit(); r=one(db,"SELECT * FROM v26_server_world_state WHERE server_id=:server",server=account.server_id)
        p=pref(db,account.id); return {"state":dict(r),"effects_enabled":{"weather":bool(p["weather_effects"]),"crowd":bool(p["crowd_effects"]),"low_end_mode":bool(p["low_end_mode"])},"server_time":now()}
    @router.put("/world/state")
    def set_world(data:WorldIn,background_tasks:BackgroundTasks,account=Depends(current_account),db=Depends(db_dep)):
        if account.role not in ("owner","administrator","senior_admin"): raise HTTPException(403,"World control permission required")
        updated_at=now(); state={"day_seconds":data.day_seconds,"weather":data.weather,"intensity":data.intensity,"traffic_level":data.traffic_level,"updated_at":updated_at}
        db.execute(text("INSERT INTO v26_server_world_state(server_id,day_seconds,weather,intensity,traffic_level,updated_at) VALUES(:server,:d,:w,:i,:v,:t) ON CONFLICT(server_id) DO UPDATE SET day_seconds=:d,weather=:w,intensity=:i,traffic_level=:v,updated_at=:t"),{"server":account.server_id,"d":state["day_seconds"],"w":state["weather"],"i":state["intensity"],"v":state["traffic_level"],"t":updated_at}); audit(db,account.id,"world.state.set",None,data.weather); db.commit()
        background_tasks.add_task(live_world.broadcast_server,account.server_id,{"type":"world_state_update","state":state,"server_time":now()})
        return {"success":True,"state":state,"day_seconds":data.day_seconds,"weather":data.weather,"traffic_level":data.traffic_level}
    @router.post("/world/incidents")
    def incident(data:IncidentIn,background_tasks:BackgroundTasks,account=Depends(current_account),db=Depends(db_dep)):
        if account.role not in ("owner","administrator","senior_admin"): raise HTTPException(403,"World control permission required")
        starts_at=now(); ends_at=starts_at+data.duration_seconds
        r=db.execute(text("INSERT INTO v26_server_incidents(server_id,incident_type,location_key,severity,starts_at,ends_at,created_at) VALUES(:server,:i,:l,:s,:x,:e,:t) RETURNING id"),{"server":account.server_id,"i":data.incident_type,"l":data.location_key,"s":data.severity,"x":starts_at,"e":ends_at,"t":starts_at}).first(); audit(db,account.id,"world.incident.create",None,data.location_key); db.commit()
        incident_id=r[0] if r else 0
        background_tasks.add_task(live_world.broadcast_server,account.server_id,{"type":"world_incident","incident":{"id":incident_id,"incident_type":data.incident_type,"location_key":data.location_key,"severity":data.severity,"starts_at":starts_at,"ends_at":ends_at}})
        return {"incident_id":incident_id}
    @router.get("/world/incidents")
    def incidents(account=Depends(current_account),db=Depends(db_dep)): return [dict(x) for x in many(db,"SELECT * FROM v26_server_incidents WHERE server_id=:server AND status='active' AND ends_at>:t ORDER BY severity DESC",server=account.server_id,t=now())]
    @router.get("/world/location/{location_key}")
    def location(location_key:str,account=Depends(current_account),db=Depends(db_dep)):
        state=one(db,"SELECT * FROM v26_server_world_state WHERE server_id=:server",server=account.server_id); hour=int((state["day_seconds"] if state else 43200)/3600); weather=state["weather"] if state else "clear"; return {"location_key":location_key,"hour":hour,"weather":weather,"incidents":[dict(x) for x in many(db,"SELECT * FROM v26_server_incidents WHERE server_id=:server AND location_key=:l AND status='active' AND ends_at>:t",server=account.server_id,l=location_key,t=now())],"scheduled_events":[dict(x) for x in many(db,"SELECT * FROM v26_location_events WHERE location_key=:l AND active=1 AND (weather='any' OR weather=:w) AND min_hour<=:h AND max_hour>=:h",l=location_key,w=weather,h=hour)]}
    @router.get("/audit")
    def audit_log(account=Depends(current_account),db=Depends(db_dep)): return [dict(x) for x in many(db,"SELECT * FROM v26_audit WHERE account_id=:a ORDER BY id DESC LIMIT 200",a=account.id)]
    app.include_router(router)
