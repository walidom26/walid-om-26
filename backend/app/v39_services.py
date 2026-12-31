"""V39 mechanic and taxi service workflows. All money and state transitions are server-authoritative."""
from __future__ import annotations
import math, time, json
from datetime import datetime, timezone
from typing import Optional
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import Integer, String, Float, select, or_
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, Session

class Base(DeclarativeBase): pass

class ServiceOrder(Base):
    __tablename__ = "v39_service_orders"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int] = mapped_column(Integer, index=True)
    mechanic_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    vehicle_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(16), index=True) # repair / tow
    repair_type: Mapped[str] = mapped_column(String(16), default="body")
    status: Mapped[str] = mapped_column(String(20), default="open", index=True)
    x: Mapped[float] = mapped_column(Float, default=0)
    z: Mapped[float] = mapped_column(Float, default=0)
    health_before: Mapped[int] = mapped_column(Integer, default=1000)
    parts_cost: Mapped[int] = mapped_column(Integer, default=0)
    labor_cost: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[int] = mapped_column(Integer, default=0)
    completed_at: Mapped[int] = mapped_column(Integer, default=0)

class TaxiRide(Base):
    __tablename__ = "v39_taxi_rides"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    passenger_id: Mapped[int] = mapped_column(Integer, index=True)
    driver_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(20), default="open", index=True)
    start_x: Mapped[float] = mapped_column(Float, default=0)
    start_z: Mapped[float] = mapped_column(Float, default=0)
    dest_x: Mapped[float] = mapped_column(Float, default=0)
    dest_z: Mapped[float] = mapped_column(Float, default=0)
    last_x: Mapped[float] = mapped_column(Float, default=0)
    last_z: Mapped[float] = mapped_column(Float, default=0)
    distance: Mapped[float] = mapped_column(Float, default=0)
    fare: Mapped[int] = mapped_column(Integer, default=0)
    rating: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[int] = mapped_column(Integer, default=0)
    completed_at: Mapped[int] = mapped_column(Integer, default=0)

class TaxiDriver(Base):
    __tablename__ = "v39_taxi_drivers"
    account_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    active: Mapped[bool] = mapped_column(default=False)
    rating_sum: Mapped[int] = mapped_column(Integer, default=0)
    rating_count: Mapped[int] = mapped_column(Integer, default=0)
    rides: Mapped[int] = mapped_column(Integer, default=0)

class PositionIn(BaseModel):
    x: float = Field(ge=-100000, le=100000)
    z: float = Field(ge=-100000, le=100000)
class RepairIn(PositionIn):
    vehicle_id: Optional[int] = Field(default=None, gt=0)
    kind: str = Field(default="repair", pattern="^(repair|tow)$")
    repair_type: str = Field(default="body", pattern="^(body|engine|tires)$")
class RideIn(PositionIn):
    dest_x: float = Field(ge=-100000, le=100000)
    dest_z: float = Field(ge=-100000, le=100000)
class RatingIn(BaseModel):
    rating: int = Field(ge=1, le=5)

def register_v39(app, engine, current_account, db_dep, Profile, WalletTransaction, FactionMembership, OwnedVehicle):
    Base.metadata.create_all(engine, tables=[ServiceOrder.__table__, TaxiRide.__table__, TaxiDriver.__table__])
    AccountModel = __import__("app.main", fromlist=["Account"]).Account
    def service_order(db, order_id, server_id):
        return db.scalar(select(ServiceOrder).join(
            AccountModel, AccountModel.id == ServiceOrder.customer_id
        ).where(
            ServiceOrder.id == order_id,
            AccountModel.server_id == server_id,
            or_(ServiceOrder.mechanic_id.is_(None),
                ServiceOrder.mechanic_id.in_(select(AccountModel.id).where(AccountModel.server_id == server_id)))
        ).with_for_update())
    def taxi_ride(db, ride_id, server_id):
        return db.scalar(select(TaxiRide).join(
            AccountModel, AccountModel.id == TaxiRide.passenger_id
        ).where(
            TaxiRide.id == ride_id,
            AccountModel.server_id == server_id,
            or_(TaxiRide.driver_id.is_(None),
                TaxiRide.driver_id.in_(select(AccountModel.id).where(AccountModel.server_id == server_id)))
        ).with_for_update())
    def service_member(account, db):
        m=db.get(FactionMembership,account.id)
        if not m or m.faction_id!="mechanic" or not m.on_duty: raise HTTPException(403,"يجب أن تكون ميكانيكياً على رأس العمل")
        return m
    def payload_order(r):
        return {"id":r.id,"customer_id":r.customer_id,"mechanic_id":r.mechanic_id,"vehicle_id":r.vehicle_id,"kind":r.kind,"repair_type":r.repair_type,"status":r.status,"x":r.x,"z":r.z,"parts_cost":r.parts_cost,"labor_cost":r.labor_cost,"created_at":r.created_at}
    @app.post("/v39/mechanic/orders")
    def create_order(data: RepairIn, account=Depends(current_account), db:Session=Depends(db_dep)):
        vehicle=None
        if data.vehicle_id:
            vehicle=db.get(OwnedVehicle,data.vehicle_id)
            if not vehicle or vehicle.owner_account_id!=account.id: raise HTTPException(404,"لا تملك هذه المركبة")
            if vehicle.stored: raise HTTPException(409,"أخرج المركبة من المرآب قبل طلب الخدمة")
        if not vehicle: raise HTTPException(400,"اختر مركبتك المسجلة لطلب الإصلاح أو السحب")
        row=ServiceOrder(customer_id=account.id,vehicle_id=data.vehicle_id,kind=data.kind,repair_type=data.repair_type,x=data.x,z=data.z,health_before=vehicle.health if vehicle else 1000,created_at=int(time.time()))
        db.add(row); db.commit(); db.refresh(row); return payload_order(row)
    @app.get("/v39/mechanic/orders")
    def list_orders(account=Depends(current_account),db:Session=Depends(db_dep)):
        m=db.get(FactionMembership,account.id)
        q=select(ServiceOrder).join(AccountModel,AccountModel.id==ServiceOrder.customer_id).where(ServiceOrder.status.in_(["open","accepted"]),AccountModel.server_id==account.server_id,or_(ServiceOrder.mechanic_id.is_(None),ServiceOrder.mechanic_id.in_(select(AccountModel.id).where(AccountModel.server_id==account.server_id))))
        if not (m and m.faction_id=="mechanic" and m.on_duty): q=q.where(ServiceOrder.customer_id==account.id)
        return {"orders":[payload_order(r) for r in db.scalars(q.order_by(ServiceOrder.created_at.desc()).limit(100)).all()]}
    @app.get("/v39/mechanic/history")
    def mechanic_history(account=Depends(current_account),db:Session=Depends(db_dep)):
        m=db.get(FactionMembership,account.id)
        q=select(ServiceOrder).join(AccountModel,AccountModel.id==ServiceOrder.customer_id).where(ServiceOrder.customer_id==account.id,AccountModel.server_id==account.server_id)
        if m and m.faction_id=="mechanic": q=select(ServiceOrder).join(AccountModel,AccountModel.id==ServiceOrder.customer_id).where(ServiceOrder.mechanic_id==account.id,AccountModel.server_id==account.server_id)
        return {"orders":[{**payload_order(r),"health_before":r.health_before,"completed_at":r.completed_at,"invoice_total":r.parts_cost+r.labor_cost} for r in db.scalars(q.order_by(ServiceOrder.created_at.desc()).limit(100)).all()]}
    @app.post("/v39/mechanic/orders/{order_id}/accept")
    def accept_order(order_id:int,account=Depends(current_account),db:Session=Depends(db_dep)):
        service_member(account,db); r=service_order(db,order_id,account.server_id)
        if not r or r.status!="open": raise HTTPException(409,"الطلب غير متاح")
        r.mechanic_id=account.id; r.status="accepted"; db.commit(); return payload_order(r)
    @app.post("/v39/mechanic/orders/{order_id}/complete")
    def complete_order(order_id:int,data:PositionIn,account=Depends(current_account),db:Session=Depends(db_dep)):
        service_member(account,db); r=service_order(db,order_id,account.server_id)
        if not r or r.status!="accepted" or r.mechanic_id!=account.id: raise HTTPException(409,"الطلب ليس مسنداً إليك")
        if math.hypot(data.x-r.x,data.z-r.z)>30: raise HTTPException(400,"يجب الوصول إلى موقع المركبة قبل بدء العمل")
        vehicle=db.get(OwnedVehicle,r.vehicle_id) if r.vehicle_id else None
        if not vehicle or vehicle.owner_account_id!=r.customer_id: raise HTTPException(409,"مركبة الخدمة لم تعد مملوكة لصاحب الطلب")
        # Fixed transparent parts/labor formula; no client-submitted prices.
        r.parts_cost={"body":180,"engine":420,"tires":260}.get(r.repair_type,180) if r.kind=="repair" else 0
        r.labor_cost={"body":320,"engine":480,"tires":340}.get(r.repair_type,320) if r.kind=="repair" else 220
        total=r.parts_cost+r.labor_cost; profile=db.get(Profile,r.customer_id)
        if not profile or profile.cash<total: raise HTTPException(402,"رصيد نقدي غير كافٍ")
        profile.cash-=total
        if r.kind=="repair":
            components=json.loads(vehicle.extras_json or "[]")
            if not isinstance(components,dict): components={}
            components["%s_condition" % r.repair_type]=100
            vehicle.extras_json=json.dumps(components,separators=(",",":"))
            if r.repair_type=="body": vehicle.health=1000
            if r.repair_type=="engine": vehicle.engine_level=max(vehicle.engine_level,1)
        elif r.kind=="tow":
            vehicle.stored=True
            vehicle.locked=True
        db.add(WalletTransaction(account_id=r.customer_id,amount=-total,kind="service",reason=f"Mechanic order #{r.id}"))
        # Pay the mechanic a fixed labor share through the same wallet ledger.
        mp=db.get(Profile,account.id)
        if mp: mp.cash+=r.labor_cost; db.add(WalletTransaction(account_id=account.id,amount=r.labor_cost,kind="salary",reason=f"Mechanic labor #{r.id}"))
        r.status="completed"; r.completed_at=int(time.time()); db.commit()
        return {"order":payload_order(r),"total":total,"vehicle_health":vehicle.health if vehicle else None}
    @app.post("/v39/mechanic/orders/{order_id}/cancel")
    def cancel_order(order_id:int,account=Depends(current_account),db:Session=Depends(db_dep)):
        r=service_order(db,order_id,account.server_id)
        if not r or r.customer_id!=account.id or r.status!="open": raise HTTPException(409,"لا يمكن إلغاء هذا الطلب")
        r.status="cancelled"; db.commit(); return {"success":True}
    @app.post("/v39/taxi/driver/register")
    def driver_register(account=Depends(current_account),db:Session=Depends(db_dep)):
        row=db.get(TaxiDriver,account.id)
        if not row: row=TaxiDriver(account_id=account.id); db.add(row)
        row.active=True; db.commit(); return {"registered":True,"active":True,"rating":(row.rating_sum/row.rating_count if row.rating_count else 5.0)}
    @app.post("/v39/taxi/driver/offline")
    def driver_offline(account=Depends(current_account),db:Session=Depends(db_dep)):
        row=db.get(TaxiDriver,account.id)
        if not row: raise HTTPException(404,"سجل كسائق أولاً")
        if db.scalars(select(TaxiRide).where(TaxiRide.driver_id==account.id,TaxiRide.status.in_(["accepted","started"]))).first(): raise HTTPException(409,"لديك رحلة نشطة")
        row.active=False; db.commit(); return {"active":False}
    @app.post("/v39/taxi/rides")
    def create_ride(data:RideIn,account=Depends(current_account),db:Session=Depends(db_dep)):
        if math.hypot(data.dest_x-data.x,data.dest_z-data.z)<5: raise HTTPException(400,"الوجهة قريبة جداً")
        r=TaxiRide(passenger_id=account.id,start_x=data.x,start_z=data.z,last_x=data.x,last_z=data.z,dest_x=data.dest_x,dest_z=data.dest_z,created_at=int(time.time()))
        db.add(r); db.commit(); db.refresh(r); return {"id":r.id,"status":r.status,"start":{"x":r.start_x,"z":r.start_z},"destination":{"x":r.dest_x,"z":r.dest_z}}
    @app.get("/v39/taxi/rides")
    def taxi_rides(account=Depends(current_account),db:Session=Depends(db_dep)):
        driver=db.get(TaxiDriver,account.id)
        q=select(TaxiRide).join(AccountModel,AccountModel.id==TaxiRide.passenger_id).where(AccountModel.server_id==account.server_id,or_(TaxiRide.driver_id.is_(None),TaxiRide.driver_id.in_(select(AccountModel.id).where(AccountModel.server_id==account.server_id))))
        q=q.where(TaxiRide.status=="open") if driver and driver.active else q.where(TaxiRide.passenger_id==account.id)
        return {"rides":[{"id":r.id,"passenger_id":r.passenger_id,"driver_id":r.driver_id,"status":r.status,"x":r.start_x,"z":r.start_z,"dest_x":r.dest_x,"dest_z":r.dest_z,"distance":r.distance,"fare":r.fare} for r in db.scalars(q.order_by(TaxiRide.created_at).limit(100)).all()]}
    @app.get("/v39/taxi/history")
    def taxi_history(account=Depends(current_account),db:Session=Depends(db_dep)):
        return {"rides":[{"id":r.id,"passenger_id":r.passenger_id,"driver_id":r.driver_id,"status":r.status,"distance":round(r.distance,1),"fare":r.fare,"rating":r.rating,"created_at":r.created_at,"completed_at":r.completed_at} for r in db.scalars(select(TaxiRide).join(AccountModel,AccountModel.id==TaxiRide.passenger_id).where(((TaxiRide.passenger_id==account.id)|(TaxiRide.driver_id==account.id)),AccountModel.server_id==account.server_id,or_(TaxiRide.driver_id.is_(None),TaxiRide.driver_id.in_(select(AccountModel.id).where(AccountModel.server_id==account.server_id)))).order_by(TaxiRide.created_at.desc()).limit(100)).all()]}
    @app.get("/v39/taxi/driver/profile")
    def taxi_driver_profile(account=Depends(current_account),db:Session=Depends(db_dep)):
        d=db.get(TaxiDriver,account.id)
        if not d: return {"registered":False,"active":False,"rides":0,"rating":None}
        return {"registered":True,"active":d.active,"rides":d.rides,"rating":round(d.rating_sum/d.rating_count,2) if d.rating_count else None,"rating_count":d.rating_count}
    @app.post("/v39/taxi/rides/{ride_id}/accept")
    def accept_ride(ride_id:int,account=Depends(current_account),db:Session=Depends(db_dep)):
        d=db.get(TaxiDriver,account.id)
        if not d or not d.active: raise HTTPException(403,"سجّل كسائق نشط أولاً")
        busy=db.scalars(select(TaxiRide).where(TaxiRide.driver_id==account.id,TaxiRide.status.in_(["accepted","started"]))).first()
        r=taxi_ride(db,ride_id,account.server_id)
        if busy or not r or r.status!="open": raise HTTPException(409,"الطلب لم يعد متاحاً")
        r.driver_id=account.id;r.status="accepted";db.commit();return {"id":r.id,"status":r.status}
    @app.post("/v39/taxi/rides/{ride_id}/start")
    def start_ride(ride_id:int,data:PositionIn,account=Depends(current_account),db:Session=Depends(db_dep)):
        r=taxi_ride(db,ride_id,account.server_id)
        if not r or r.driver_id!=account.id or r.status!="accepted": raise HTTPException(409,"رحلة غير مسندة")
        if math.hypot(data.x-r.start_x,data.z-r.start_z)>250: raise HTTPException(400,"اقترب من موقع الراكب")
        r.status="started";r.last_x=data.x;r.last_z=data.z;r.started_at=int(time.time());db.commit();return {"status":r.status,"fare":0}
    @app.post("/v39/taxi/rides/{ride_id}/meter")
    def taxi_meter(ride_id:int,data:PositionIn,account=Depends(current_account),db:Session=Depends(db_dep)):
        r=taxi_ride(db,ride_id,account.server_id)
        if not r or r.driver_id!=account.id or r.status!="started": raise HTTPException(409,"العداد غير نشط")
        step=math.hypot(data.x-r.last_x,data.z-r.last_z)
        if step>100: raise HTTPException(400,"حركة غير صالحة للعداد")
        r.distance=min(100000,r.distance+step);r.last_x=data.x;r.last_z=data.z;r.fare=min(100000,100+int(r.distance*4));db.commit()
        return {"distance":round(r.distance,1),"fare":r.fare,"status":r.status}
    @app.post("/v39/taxi/rides/{ride_id}/complete")
    def complete_ride(ride_id:int,data:PositionIn,account=Depends(current_account),db:Session=Depends(db_dep)):
        r=taxi_ride(db,ride_id,account.server_id)
        if not r or r.driver_id!=account.id or r.status!="started": raise HTTPException(409,"رحلة غير نشطة")
        step=math.hypot(data.x-r.last_x,data.z-r.last_z)
        if step>100: raise HTTPException(400,"موقع غير صالح")
        r.distance+=step;r.fare=min(100000,100+int(r.distance*4));p=db.get(Profile,r.passenger_id)
        if not p or p.cash<r.fare: raise HTTPException(402,"الراكب لا يملك أجرة الرحلة")
        p.cash-=r.fare;d=db.get(Profile,account.id)
        if d:d.cash+=r.fare
        db.add(WalletTransaction(account_id=r.passenger_id,amount=-r.fare,kind="taxi",reason=f"Taxi ride #{r.id}"));db.add(WalletTransaction(account_id=account.id,amount=r.fare,kind="taxi",reason=f"Taxi ride #{r.id}"))
        r.last_x=data.x;r.last_z=data.z;r.status="completed";r.completed_at=int(time.time());db.commit();return {"status":r.status,"fare":r.fare,"distance":round(r.distance,1)}
    @app.post("/v39/taxi/rides/{ride_id}/rate")
    def rate_ride(ride_id:int,data:RatingIn,account=Depends(current_account),db:Session=Depends(db_dep)):
        r=taxi_ride(db,ride_id,account.server_id)
        if not r or r.passenger_id!=account.id or r.status!="completed" or r.rating is not None: raise HTTPException(409,"لا يمكن تقييم الرحلة")
        r.rating=data.rating;d=db.get(TaxiDriver,r.driver_id)
        if d:d.rating_sum+=data.rating;d.rating_count+=1;d.rides+=1
        db.commit();return {"success":True,"rating":data.rating}
