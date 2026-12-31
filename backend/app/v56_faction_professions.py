"""V56 faction facilities and professional certification.

This is a server-side access and qualification contract. It does not pretend
that a Godot 3D interior exists until a matching scene is integrated.
"""
from __future__ import annotations
import time
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import Integer, String, UniqueConstraint, select
from sqlalchemy.orm import Mapped, mapped_column

FACILITIES = {
    "police_hq": {"faction":"police","name":"مقر شرطة المدينة","scene":"police_hq_main","floors":[
        {"floor":0,"name":"الاستقبال والتحقيق الأولي","rooms":[("public_lobby","الاستقبال",1,"public"),("report_desk","مكتب البلاغات",1,"public"),("evidence_intake","استلام الأدلة",3,"investigations")]},
        {"floor":1,"name":"العمليات والإدارات","rooms":[("dispatch","غرفة العمليات",2,"general"),("traffic_office","مكتب المرور",2,"traffic"),("investigation_lab","مختبر الأدلة",5,"investigations")]},
        {"floor":2,"name":"القيادة والتدريب","rooms":[("briefing_room","قاعة الإحاطة",7,"general"),("command_suite","مكتب القيادة",12,"general"),("swat_armory","مستودع العمليات الخاصة",7,"swat")]}]},
    "city_hospital": {"faction":"ems","name":"المستشفى المركزي","scene":"city_hospital_main","floors":[
        {"floor":0,"name":"الطوارئ والاستقبال","rooms":[("triage","فرز الحالات",1,"triage"),("emergency_bay","قسم الطوارئ",1,"emergency"),("ambulance_bay","مرآب الإسعاف",1,"ambulance")]},
        {"floor":1,"name":"الأقسام الطبية","rooms":[("clinical_ward","الأجنحة الطبية",2,"medical_center"),("surgery","غرف العمليات",5,"medical_center")]},
        {"floor":2,"name":"الإدارة والتعليم الطبي","rooms":[("medical_admin","الإدارة الطبية",8,"medical_center"),("training_lab","مركز التدريب",4,"medical_center")]}]},
    "army_base": {"faction":"army","name":"القاعدة العسكرية","scene":"army_base_main","floors":[
        {"floor":0,"name":"الدخول والإمداد","rooms":[("base_gate","بوابة القاعدة",1,"base_security"),("logistics_depot","مستودع الإمداد",2,"logistics")]},
        {"floor":1,"name":"التدريب والعمليات","rooms":[("training_ground","مركز التدريب",3,"training"),("operations_center","مركز العمليات",4,"operations")]},
        {"floor":2,"name":"القيادة","rooms":[("command_hall","قاعة القيادة",11,"general")]}]},
    "republican_guard_hq": {"faction":"republican_guard","name":"مقر الحرس الجمهوري","scene":"republican_guard_hq_main","floors":[
        {"floor":0,"name":"المرائب والصيانة والتجهيز","rooms":[("motor_pool","مرآب الأسطول",2,"heavy_vehicles"),("maintenance","الصيانة",2,"heavy_vehicles"),("equipment","التجهيز",5,"general")]},
        {"floor":1,"name":"القيادة والعمليات","rooms":[("operations","غرفة العمليات",4,"operations"),("convoy_planning","تخطيط المواكب",4,"convoy"),("command","مكتب القيادة",16,"general")]},
        {"floor":2,"name":"المراسم والاجتماعات الرسمية","rooms":[("ceremonial","قاعة المراسم",3,"ceremonial"),("official_meetings","قاعة الاجتماعات",10,"general")]}]},
    "mechanic_depot": {"faction":"mechanic","name":"مركز الخدمات والورش","scene":"mechanic_depot_main","floors":[
        {"floor":0,"name":"استقبال العملاء والورش","rooms":[("service_counter","استقبال طلبات الصيانة",1,"workshop"),("repair_bays","حظائر الإصلاح",1,"workshop"),("parts_store","مخزن القطع",3,"parts")]},
        {"floor":1,"name":"الإدارة والمساعدة الميدانية","rooms":[("dispatch","تنسيق السحب",2,"roadside_assistance"),("manager_office","إدارة الورشة",7,"workshop")]}]},
    "taxi_depot": {"faction":"taxi","name":"مركز النقل وسيارات الأجرة","scene":"taxi_depot_main","floors":[
        {"floor":0,"name":"الأسطول والانطلاق","rooms":[("driver_lounge","استراحة السائقين",1,"city_taxi"),("dispatch","مركز توزيع الرحلات",3,"city_taxi")]},
        {"floor":1,"name":"النقل التنفيذي والمطار","rooms":[("airport_desk","مكتب المطار",2,"airport"),("executive_office","النقل التنفيذي",3,"executive"),("fleet_manager","إدارة الأسطول",5,"city_taxi")]}]},
    "government_hall": {"faction":"government","name":"القصر الإداري ومركز خدمات المواطنين","scene":"government_hall_main","floors":[
        {"floor":0,"name":"الخدمات العامة","rooms":[("citizen_services","مركز خدمات المواطنين",1,"public"),("public_records","السجلات المدنية",2,"administration")]},
        {"floor":1,"name":"الإدارات والمالية","rooms":[("finance_office","الإدارة المالية",5,"finance"),("department_offices","مكاتب الإدارات",3,"administration")]},
        {"floor":2,"name":"المجلس والقيادة","rooms":[("council_chamber","قاعة المجلس",8,"general"),("executive_suite","مكتب السلطة التنفيذية",12,"general")]}]},
    "media_center": {"faction":"media","name":"مركز الإعلام والبث","scene":"media_center_main","floors":[
        {"floor":0,"name":"الاستقبال وغرفة الأخبار","rooms":[("press_lobby","استقبال الصحافة",1,"public"),("newsroom","غرفة الأخبار",1,"general")]},
        {"floor":1,"name":"الإنتاج والاستوديوهات","rooms":[("studio_a","استوديو البث الرئيسي",2,"broadcast"),("editing_suite","غرفة المونتاج",3,"production")]},
        {"floor":2,"name":"الإدارة والأرشيف","rooms":[("editor_office","مكتب رئيس التحرير",6,"general"),("archive_room","أرشيف المواد",4,"production")]}]},
    "gang_hq": {"faction":"gang","name":"مقر العصابة","scene":"gang_hq_main","floors":[
        {"floor":0,"name":"المقر والاستقبال","rooms":[("common_room","قاعة الأعضاء",1,"public"),("garage_control","إدارة المرآب",2,"general")]},
        {"floor":1,"name":"التخطيط وإدارة الموارد","rooms":[("planning_room","غرفة التخطيط",3,"general"),("treasury_office","إدارة الخزينة",5,"finance")]},
        {"floor":2,"name":"قيادة العصابة","rooms":[("leader_suite","مكتب القيادة",8,"general"),("council_room","مجلس كبار الأعضاء",6,"general")]}]},
}

COURSES = {
    "radio_protocol": {"name":"بروتوكول الاتصالات اللاسلكية","factions":["police","army","ems","republican_guard"],"min_rank":1,"unit":None,"hours":1},
    "field_first_aid": {"name":"الإسعافات الأولية الميدانية","factions":["police","army","republican_guard"],"min_rank":2,"unit":None,"hours":2},
    "incident_command": {"name":"إدارة الحوادث والقيادة الميدانية","factions":["police","army","ems","republican_guard"],"min_rank":4,"unit":None,"hours":3},
    "evidence_chain": {"name":"سلسلة حفظ الأدلة","factions":["police"],"min_rank":5,"unit":"investigations","hours":2},
    "advanced_resuscitation": {"name":"الإنعاش المتقدم","factions":["ems"],"min_rank":4,"unit":"emergency","hours":3},
    "armored_convoy": {"name":"قيادة المواكب والمركبات المحمية","factions":["republican_guard"],"min_rank":4,"unit":"convoy","hours":3},
    "fleet_maintenance": {"name":"سلامة وصيانة الأسطول","factions":["mechanic"],"min_rank":2,"unit":"workshop","hours":2},
    "professional_transport": {"name":"النقل التنفيذي وخدمة العملاء","factions":["taxi"],"min_rank":2,"unit":"executive","hours":2},
    "public_administration": {"name":"الإدارة العامة وخدمة المواطنين","factions":["government"],"min_rank":2,"unit":None,"hours":3},
    "field_reporting": {"name":"التغطية الصحفية وأخلاقيات النشر","factions":["media"],"min_rank":1,"unit":None,"hours":2},
    "broadcast_production": {"name":"الإنتاج التلفزيوني والبث المباشر","factions":["media"],"min_rank":2,"unit":"production","hours":3},
    "crew_leadership": {"name":"قيادة الفريق وإدارة الموارد","factions":["gang"],"min_rank":3,"unit":None,"hours":2},
}

class EnrollIn(BaseModel):
    course_key: str = Field(min_length=3,max_length=48)

class ReviewIn(BaseModel):
    decision: str = Field(pattern="^(approve|reject)$")
    note: str = Field(min_length=5,max_length=300)

class AssessmentIn(BaseModel):
    result: str = Field(pattern="^(passed|failed)$")
    note: str = Field(min_length=8,max_length=300)

def register_v56(app, Base, engine, current_account, db_dep, FactionMembership, FactionMemberUnit, FactionActionLog):
    class Enrollment(Base):
        __tablename__ = "v56_training_enrollments"
        __table_args__ = (UniqueConstraint("account_id","course_key",name="uq_v56_account_course"),)
        id: Mapped[int] = mapped_column(Integer,primary_key=True)
        account_id: Mapped[int] = mapped_column(Integer,index=True)
        faction_id: Mapped[str] = mapped_column(String(32),index=True)
        course_key: Mapped[str] = mapped_column(String(48))
        status: Mapped[str] = mapped_column(String(16),default="pending",index=True)
        reviewer_id: Mapped[int | None] = mapped_column(Integer,nullable=True)
        review_note: Mapped[str] = mapped_column(String(300),default="")
        created_at: Mapped[int] = mapped_column(Integer,index=True)
        reviewed_at: Mapped[int] = mapped_column(Integer,default=0)
    class FacilityVisit(Base):
        __tablename__ = "v56_facility_visits"
        id: Mapped[int] = mapped_column(Integer,primary_key=True)
        account_id: Mapped[int] = mapped_column(Integer,index=True)
        faction_id: Mapped[str] = mapped_column(String(32),index=True)
        facility_key: Mapped[str] = mapped_column(String(48),index=True)
        room_key: Mapped[str] = mapped_column(String(48),index=True)
        visited_at: Mapped[int] = mapped_column(Integer,index=True)
    Base.metadata.create_all(engine,tables=[Enrollment.__table__,FacilityVisit.__table__])
    command_rank={"police":12,"army":11,"ems":8,"republican_guard":16,"mechanic":7,"taxi":5,"government":12,"media":6,"gang":8}
    def unit_for(db, aid):
        row=db.get(FactionMemberUnit,aid)
        return row.unit_id if row else "general"
    def course_payload(key,cfg):
        return {"key":key,**cfg}
    @app.get("/v56/facilities")
    def v56_facilities(account=Depends(current_account),db=Depends(db_dep)):
        member=db.get(FactionMembership,account.id)
        fid=member.faction_id if member else None
        result=[]
        for key,facility in FACILITIES.items():
            if fid and facility["faction"]!=fid: continue
            floors=[]
            for floor in facility["floors"]:
                rooms=[]
                for room_key,label,min_rank,unit in floor["rooms"]:
                    allowed=bool(member and fid==facility["faction"] and member.on_duty and member.rank>=min_rank and (unit in ("public","general") or unit_for(db,account.id)==unit))
                    rooms.append({"key":room_key,"name":label,"min_rank":min_rank,"unit":unit,"accessible":allowed})
                floors.append({"floor":floor["floor"],"name":floor["name"],"rooms":rooms})
            result.append({"key":key,"faction":facility["faction"],"name":facility["name"],"scene_key":facility["scene"],"floors":floors})
        return {"version":"V56","facilities":result,"integration_status":"server_access_contract; matching_3d_scenes_must_be_verified_separately"}
    @app.post("/v56/facilities/{facility_key}/rooms/{room_key}/enter")
    def v56_enter_room(facility_key:str,room_key:str,account=Depends(current_account),db=Depends(db_dep)):
        facility=FACILITIES.get(facility_key)
        if not facility: raise HTTPException(404,"Facility not found")
        member=db.get(FactionMembership,account.id)
        if not member or member.faction_id!=facility["faction"]: raise HTTPException(403,"هذه المنشأة مخصصة لأفراد الفصيل")
        if not member.on_duty: raise HTTPException(403,"يجب تسجيل الحضور قبل دخول المرافق الوظيفية")
        selected=None
        for floor in facility["floors"]:
            for room in floor["rooms"]:
                if room[0]==room_key: selected=(floor,room)
        if not selected: raise HTTPException(404,"Room not found")
        floor,room=selected
        if member.rank<room[2] or (room[3] not in ("public","general") and unit_for(db,account.id)!=room[3]):
            raise HTTPException(403,"رتبتك أو تخصصك لا يسمح بدخول هذه الغرفة")
        visit=FacilityVisit(account_id=account.id,faction_id=member.faction_id,facility_key=facility_key,room_key=room_key,visited_at=int(time.time()))
        db.add(visit); db.add(FactionActionLog(account_id=account.id,faction_id=member.faction_id,action_key="facility.room_enter",details=f"{facility_key}:{room_key}")); db.commit()
        return {"success":True,"facility":facility_key,"room":room_key,"floor":floor["floor"],"scene_key":facility["scene"],"access":"granted"}
    @app.get("/v56/training/catalog")
    def v56_training_catalog(account=Depends(current_account),db=Depends(db_dep)):
        member=db.get(FactionMembership,account.id)
        if not member: return {"courses":[]}
        unit=unit_for(db,account.id)
        rows=[]
        for key,cfg in COURSES.items():
            if member.faction_id not in cfg["factions"]: continue
            eligible=member.rank>=cfg["min_rank"] and (cfg["unit"] is None or cfg["unit"]==unit)
            existing=db.scalar(select(Enrollment).where(Enrollment.account_id==account.id,Enrollment.course_key==key))
            rows.append({**course_payload(key,cfg),"eligible":eligible,"status":existing.status if existing else "not_enrolled"})
        return {"courses":rows}
    @app.get("/v56/training/me")
    def v56_training_me(account=Depends(current_account),db=Depends(db_dep)):
        rows=db.scalars(select(Enrollment).where(Enrollment.account_id==account.id).order_by(Enrollment.created_at.desc()).limit(50)).all()
        return {"enrollments":[{"id":r.id,"course_key":r.course_key,"faction_id":r.faction_id,"status":r.status,"review_note":r.review_note,"created_at":r.created_at,"reviewed_at":r.reviewed_at} for r in rows]}
    @app.post("/v56/training/enroll")
    def v56_training_enroll(data:EnrollIn,account=Depends(current_account),db=Depends(db_dep)):
        member=db.get(FactionMembership,account.id); cfg=COURSES.get(data.course_key)
        if not member or not cfg or member.faction_id not in cfg["factions"]: raise HTTPException(404,"Course unavailable to your faction")
        if member.rank<cfg["min_rank"] or (cfg["unit"] and unit_for(db,account.id)!=cfg["unit"]): raise HTTPException(403,"رتبتك أو تخصصك لا يسمح بالتسجيل في هذه الدورة")
        existing=db.scalar(select(Enrollment).where(Enrollment.account_id==account.id,Enrollment.course_key==data.course_key))
        if existing and existing.status in ("pending","scheduled","certified"): raise HTTPException(409,"لديك طلب قائم أو شهادة معتمدة لهذه الدورة")
        if existing: existing.status="pending"; existing.reviewer_id=None; existing.review_note=""; existing.created_at=int(time.time()); existing.reviewed_at=0; row=existing
        else:
            row=Enrollment(account_id=account.id,faction_id=member.faction_id,course_key=data.course_key,status="pending",created_at=int(time.time()))
            db.add(row)
        db.commit(); db.refresh(row)
        return {"success":True,"enrollment_id":row.id,"status":row.status,"course":cfg["name"]}
    @app.get("/v56/training/pending")
    def v56_training_pending(account=Depends(current_account),db=Depends(db_dep)):
        member=db.get(FactionMembership,account.id)
        if not member or member.rank<command_rank.get(member.faction_id,999): raise HTTPException(403,"صلاحية قيادة الفصيل مطلوبة")
        Account = __import__("app.main", fromlist=["Account"]).Account
        rows=db.scalars(select(Enrollment).join(Account,Account.id==Enrollment.account_id).where(
            Enrollment.faction_id==member.faction_id,Enrollment.status=="pending",
            Account.server_id==account.server_id
        ).order_by(Enrollment.created_at.asc()).limit(100)).all()
        return {"requests":[{"id":r.id,"account_id":r.account_id,"course_key":r.course_key,"created_at":r.created_at} for r in rows]}
    @app.post("/v56/training/{enrollment_id}/review")
    def v56_training_review(enrollment_id:int,data:ReviewIn,account=Depends(current_account),db=Depends(db_dep)):
        actor=db.get(FactionMembership,account.id)
        if not actor or not actor.on_duty or actor.rank<command_rank.get(actor.faction_id,999): raise HTTPException(403,"تتطلب مراجعة الشهادات قيادة الفصيل أثناء الدوام")
        Account = __import__("app.main", fromlist=["Account"]).Account
        row=db.scalar(select(Enrollment).join(Account,Account.id==Enrollment.account_id).where(
            Enrollment.id==enrollment_id,Account.server_id==account.server_id
        ))
        if not row or row.faction_id!=actor.faction_id or row.status!="pending": raise HTTPException(404,"Training request not found on this server")
        if row.account_id==account.id: raise HTTPException(403,"لا يمكنك اعتماد شهادتك بنفسك")
        row.status="scheduled" if data.decision=="approve" else "rejected"; row.reviewer_id=account.id; row.review_note=data.note.strip(); row.reviewed_at=int(time.time())
        db.add(FactionActionLog(account_id=account.id,faction_id=actor.faction_id,action_key="training."+row.status,target_account_id=row.account_id,details=f"{row.course_key}:{row.review_note}")); db.commit()
        return {"success":True,"enrollment_id":row.id,"status":row.status,"reviewer_id":row.reviewer_id}
    @app.post("/v56/training/{enrollment_id}/assess")
    def v56_training_assess(enrollment_id:int,data:AssessmentIn,account=Depends(current_account),db=Depends(db_dep)):
        actor=db.get(FactionMembership,account.id)
        if not actor or not actor.on_duty or actor.rank<command_rank.get(actor.faction_id,999): raise HTTPException(403,"تتطلب نتيجة التقييم قيادة الفصيل أثناء الدوام")
        Account = __import__("app.main", fromlist=["Account"]).Account
        row=db.scalar(select(Enrollment).join(Account,Account.id==Enrollment.account_id).where(
            Enrollment.id==enrollment_id,Account.server_id==account.server_id
        ))
        if not row or row.faction_id!=actor.faction_id or row.status!="scheduled": raise HTTPException(404,"Scheduled training request not found on this server")
        if row.account_id==account.id: raise HTTPException(403,"لا يمكنك تقييم نفسك")
        row.status="certified" if data.result=="passed" else "failed"
        row.reviewer_id=account.id; row.review_note=data.note.strip(); row.reviewed_at=int(time.time())
        db.add(FactionActionLog(account_id=account.id,faction_id=actor.faction_id,action_key="training.assessment_"+row.status,target_account_id=row.account_id,details=f"{row.course_key}:{row.review_note}")); db.commit()
        return {"success":True,"enrollment_id":row.id,"status":row.status,"reviewer_id":row.reviewer_id}
