import os,tempfile
fd,path=tempfile.mkstemp(suffix='.db'); os.close(fd)
os.environ['DATABASE_URL']='sqlite:///'+path; os.environ['JWT_SECRET']='v26-test-secret'
from fastapi.testclient import TestClient
from app.main import app,SessionLocal,Account,PlayerItem
c=TestClient(app)
def reg(email,name):
 r=c.post('/auth/register',json={'email':email,'password':'StrongPass123!','display_name':name}); assert r.status_code==200,r.text; return r.json()
def h(x): return {'Authorization':'Bearer '+x['access_token']}
a=reg('v26-a@example.com','V26A'); b=reg('v26-b@example.com','V26B')
with SessionLocal() as db:
 db.get(Account,a['account_id']).role='owner'
 db.add(PlayerItem(account_id=a['account_id'],item_id='gift_box',quantity=2)); db.commit()
ah,bh=h(a),h(b)
assert c.get('/v26/catalog').json()['optional_features']['voice']['available'] is False
assert c.put('/v26/preferences',headers=ah,json={'social_enabled':True,'voice_enabled':False,'weather_effects':True,'crowd_effects':False,'low_end_mode':True}).status_code==200
rel=c.post('/v26/social/relationships',headers=ah,json={'target_id':b['account_id'],'kind':'friend'}); assert rel.status_code==200
rid=rel.json().get('id',1)
assert c.get('/v26/social/relationships',headers=bh).status_code==200
assert c.patch('/v26/social/relationships/'+str(rid),headers=bh,json={'decision':'accept'}).status_code==200
rels=c.get('/v26/social/relationships',headers=ah); assert rels.status_code==200 and rels.json()[0]['peer_online'] is False
assert c.post('/v26/social/visits',headers=ah,json={'visitor_id':b['account_id'],'location_key':'city_plaza','starts_at':2000000000,'ends_at':2000003600}).status_code==200
assert c.post('/v26/social/gifts',headers=ah,json={'receiver_id':b['account_id'],'item_id':'gift_box','quantity':1,'message':'welcome'}).status_code==200
assert c.get('/v26/social/gifts',headers=bh).status_code==200
g=c.post('/v26/social/groups',headers=ah,json={'name':'Weekend Crew','activity_key':'race'}); assert g.status_code==200
assert c.post('/v26/social/groups/'+str(g.json()['group_id'])+'/join',headers=bh).status_code==200
gid=g.json()['group_id']; assert c.get('/v26/social/groups',headers=bh).status_code==200
assert c.get('/v26/social/groups/'+str(gid),headers=ah).json()['is_owner'] is True
assert c.patch('/v26/social/groups/'+str(gid)+'/members/'+str(b['account_id']),headers=ah,json={'action':'promote'}).status_code==200
assert c.post('/v26/social/groups/'+str(gid)+'/leave',headers=bh).status_code==200
assert c.post('/v26/voice/sessions',headers=ah,json={'channel_type':'proximity','channel_key':'city_plaza'}).status_code==403
assert c.post('/v26/calls',headers=ah,json={'callee_id':b['account_id']}).status_code==403
assert c.post('/v26/radio/channels',headers=ah,json={'channel_type':'private','channel_key':'crew-1'}).status_code==200
ev=c.post('/v26/events',headers=ah,json={'event_type':'race','title':'V26 City Race','location_key':'track_a','starts_at':2000000000,'ends_at':2000003600,'reward':500}); assert ev.status_code==200
assert c.post('/v26/events/'+str(ev.json()['event_id']),headers=bh,json={'decision':'join','score':0}).status_code==200
assert c.get('/v26/events',headers=bh).status_code==200
assert c.put('/v26/world/state',headers=ah,json={'day_seconds':61200,'weather':'rain','intensity':2,'traffic_level':4}).status_code==200
inc=c.post('/v26/world/incidents',headers=ah,json={'incident_type':'traffic_accident','location_key':'track_a','severity':3,'duration_seconds':600}); assert inc.status_code==200
world=c.get('/v26/world/location/track_a',headers=bh); assert world.status_code==200 and world.json()['weather']=='rain'
assert c.get('/v26/audit',headers=ah).status_code==200

other=reg('v26-other-server@example.com','V26Other')
with SessionLocal() as db:
 db.get(Account,other['account_id']).server_id='isolated-server'
 db.get(Account,other['account_id']).role='owner'
 db.commit()
oh=h(other)
assert c.post('/v26/social/relationships',headers=ah,json={'target_id':other['account_id'],'kind':'friend'}).status_code==404
assert c.post('/v26/social/visits',headers=ah,json={'visitor_id':other['account_id'],'location_key':'city_plaza','starts_at':2000000000,'ends_at':2000003600}).status_code==404
assert c.post('/v26/social/gifts',headers=ah,json={'receiver_id':other['account_id'],'item_id':'gift_box','quantity':1}).status_code==404
other_group=c.post('/v26/social/groups',headers=oh,json={'name':'Isolated Crew','activity_key':'race'}); assert other_group.status_code==200
other_gid=other_group.json()['group_id']
assert c.post('/v26/social/groups/'+str(other_gid)+'/join',headers=ah).status_code==404
assert c.get('/v26/social/groups/'+str(other_gid),headers=ah).status_code==404
other_event=c.post('/v26/events',headers=oh,json={'event_type':'festival','title':'Private Server Festival','location_key':'server_two','starts_at':2000000000,'ends_at':2000003600,'reward':500}); assert other_event.status_code==200
other_eid=other_event.json()['event_id']
assert all(x['id']!=other_eid for x in c.get('/v26/events',headers=ah).json())
assert c.post('/v26/events/'+str(other_eid),headers=ah,json={'decision':'join','score':0}).status_code==404
assert c.put('/v26/world/state',headers=oh,json={'day_seconds':1000,'weather':'snow','intensity':5,'traffic_level':0}).status_code==200
assert c.get('/v26/world/state',headers=ah).json()['state']['weather']=='rain'
assert c.get('/v26/world/state',headers=oh).json()['state']['weather']=='snow'
other_incident=c.post('/v26/world/incidents',headers=oh,json={'incident_type':'server_two_event','location_key':'server_two','severity':4,'duration_seconds':600}); assert other_incident.status_code==200
assert all(x['id']!=other_incident.json()['incident_id'] for x in c.get('/v26/world/incidents',headers=ah).json())
assert c.post('/v26/events/'+str(ev.json()['event_id']),headers=ah,json={'decision':'complete','score':100000}).status_code==403

print('PASS V26: optional preferences, relationships/visits/gifts/groups, signaling-only voice/calls gate, radio, events, day-weather-traffic, incidents and location state')
os.unlink(path)
