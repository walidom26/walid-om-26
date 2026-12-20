import os, tempfile
fd, dbpath = tempfile.mkstemp(suffix='.db'); os.close(fd)
os.environ['DATABASE_URL'] = 'sqlite:///' + dbpath
os.environ['JWT_SECRET'] = 'test-secret-v15-only'
from fastapi.testclient import TestClient
from sqlalchemy import select
from app.main import app, SessionLocal, Profile, PhoneMessage, TradeListing, Achievement, Friendship
c=TestClient(app)
def register(email,name):
 r=c.post('/auth/register',json={'email':email,'password':'StrongPass123!','display_name':name}); assert r.status_code==200,r.text
 return r.json()['access_token'],r.json()['account_id']
def h(t): return {'Authorization':'Bearer '+t}
a, aid=register('v15a@example.com','PlayerA')
b, bid=register('v15b@example.com','PlayerB')
admin, admin_id=register('v15admin@example.com','AdminV15')
with SessionLocal() as db:
    from app.main import Account
    db.get(Account,admin_id).role='owner'
    db.add(Friendship(requester_id=aid, addressee_id=bid, status='accepted'))
    db.commit()
# Private phone messages: only sender/recipient can see; only recipient can mark read.
r=c.post('/phone/messages',headers=h(a),json={'recipient_account_id':bid,'message':'Meet at the city hall.'}); assert r.status_code==200,r.text
mid=r.json()['message_id']
assert len(c.get('/phone/messages',headers=h(b)).json())==1
assert c.get('/phone/messages',headers=h(a)).json()[0]['message']=='Meet at the city hall.'
assert c.post(f'/phone/messages/{mid}/read',headers=h(a)).status_code==404
assert c.post(f'/phone/messages/{mid}/read',headers=h(b)).status_code==200
assert c.get('/phone/messages?unread_only=true',headers=h(b)).json()==[]
# Crafting: buy ingredients, craft, and verify exact inventory changes.
for item in ['bandage','bandage','water']:
 assert c.post('/shop/buy',headers=h(a),json={'item_id':item}).status_code==200
r=c.post('/crafting/craft',headers=h(a),json={'recipe_id':'basic_medkit','quantity':1}); assert r.status_code==200,r.text
inv={x['item_id']:x['quantity'] for x in c.get('/inventory',headers=h(a)).json()}
assert inv.get('medkit')==1 and inv.get('bandage',0)==0 and inv.get('water',0)==0
assert c.post('/crafting/craft',headers=h(a),json={'recipe_id':'basic_medkit','quantity':1}).status_code==400
# Escrow-style player market: item removed from seller, buyer pays once, seller receives proceeds.
listing=c.post('/market/trades',headers=h(a),json={'item_id':'medkit','quantity':1,'price':150}); assert listing.status_code==200,listing.text
lid=listing.json()['listing_id']
assert c.post(f'/market/trades/{lid}/buy',headers=h(a)).status_code==400
before=c.get('/me',headers=h(b)).json()['profile']['bank']
buy=c.post(f'/market/trades/{lid}/buy',headers=h(b)); assert buy.status_code==200,buy.text
assert c.post(f'/market/trades/{lid}/buy',headers=h(b)).status_code==404
assert any(x['item_id']=='medkit' and x['quantity']==1 for x in c.get('/inventory',headers=h(b)).json())
assert c.get('/me',headers=h(b)).json()['profile']['bank']==before-150
# A separate listing can be cancelled and its reserved item restored.
with SessionLocal() as db:
 from app.main import PlayerItem
 db.add(PlayerItem(account_id=aid,item_id='sandwich',quantity=2)); db.commit()
l=c.post('/market/trades',headers=h(a),json={'item_id':'sandwich','quantity':2,'price':90}); assert l.status_code==200
assert c.post(f"/market/trades/{l.json()['listing_id']}/cancel",headers=h(a)).status_code==200
assert any(x['item_id']=='sandwich' and x['quantity']==2 for x in c.get('/inventory',headers=h(a)).json())
# Achievement conditions and anti-repeat reward.
claim=c.post('/progression/achievements/law_abiding/claim',headers=h(a)); assert claim.status_code==200,claim.text
assert c.post('/progression/achievements/law_abiding/claim',headers=h(a)).status_code==409
assert any(x['key']=='law_abiding' and x['unlocked'] for x in c.get('/progression/achievements',headers=h(a)).json())
# Admin directory, player inspection and live teleport delivery.
assert c.get('/admin/players',headers=h(a)).status_code==403
players=c.get('/admin/players?search=v15a@example.com',headers=h(admin)); assert players.status_code==200 and len(players.json())==1
assert c.get(f'/admin/players/{aid}',headers=h(admin)).status_code==200
with c.websocket_connect('/ws/world/main?token='+a) as ws:
    assert ws.receive_json()['type']=='welcome'
    tele=c.post('/admin/players/teleport',headers=h(admin),json={'target_account_id':aid,'x':42,'y':1,'z':-12})
    assert tele.status_code==200,tele.text
    packet=ws.receive_json(); assert packet['type']=='admin_teleport' and packet['x']==42 and packet['z']==-12
assert c.get(f'/admin/players/{aid}',headers=h(admin)).json()['last_position']['x']==42
print('PASS: V15 private phone inbox/read permissions, crafting, player market, achievements, admin directory/detail and live teleport')
os.unlink(dbpath)
