"""V27 faction operations expansion: facilities, room access and fleet checkout."""
from __future__ import annotations
import time, secrets
from datetime import datetime, timezone
from sqlalchemy import Table, Column, Integer, String, ForeignKey, select, insert, update, and_, or_, text
from pydantic import BaseModel, Field
from fastapi import Depends, HTTPException
from app.faction_service_points_v41 import install_service_point_tables, award_task_points, SERVICE_POINTS_DAILY_CAP, SERVICE_POINTS_SOURCE_COOLDOWN_SECONDS
from app.faction_progression_v41 import RANKS as CANONICAL_FACTION_RANKS

FACILITIES = {
 "police":{"name":"مجمّع قيادة الشرطة","site":"الحي الحكومي","rooms":[
  {"id":"public_lobby","name":"الاستقبال والبلاغات","floor":0,"min_rank":1,"public":True},
  {"id":"patrol_dispatch","name":"مركز توزيع الدوريات","floor":0,"min_rank":2},
  {"id":"traffic_office","name":"إدارة المرور","floor":1,"min_rank":3},
  {"id":"investigation_lab","name":"مختبر الأدلة والتحقيق","floor":1,"min_rank":5,"unit":"investigations"},
  {"id":"operations_command","name":"غرفة العمليات المركزية","floor":2,"min_rank":7},
  {"id":"swat_briefing","name":"غرفة إحاطة SWAT","floor":2,"min_rank":7,"unit":"swat"},
  {"id":"secure_evidence","name":"مستودع الأدلة المؤمّن","floor":1,"min_rank":5,"unit":"investigations"},
  {"id":"chief_office","name":"مكتب قائد الشرطة","floor":3,"min_rank":12}]},
 "army":{"name":"القاعدة العسكرية الرئيسية","site":"القطاع العسكري شمال المدينة","rooms":[
  {"id":"gate","name":"بوابة التفتيش","floor":0,"min_rank":1,"public":True},
  {"id":"barracks","name":"الثكنات","floor":0,"min_rank":1},
  {"id":"training_yard","name":"ميدان التدريب","floor":0,"min_rank":1},
  {"id":"logistics_depot","name":"مستودع الإمداد","floor":1,"min_rank":2,"unit":"logistics"},
  {"id":"operations_center","name":"مركز العمليات","floor":1,"min_rank":4,"unit":"operations"},
  {"id":"armory","name":"مستودع التجهيزات","floor":1,"min_rank":4},
  {"id":"vehicle_motorpool","name":"مرآب الآليات","floor":0,"min_rank":2},
  {"id":"commander_hq","name":"قيادة القاعدة","floor":2,"min_rank":11}]},
 "republican_guard":{"name":"مقر قيادة الحرس الجمهوري","site":"الحي الحكومي – المنطقة المحمية","rooms":[
  {"id":"reception","name":"الاستقبال الأمني","floor":0,"min_rank":1,"public":True},
  {"id":"motorcade_garage","name":"مرآب المواكب","floor":0,"min_rank":2},
  {"id":"protection_office","name":"مكتب الحماية الشخصية","floor":1,"min_rank":3,"unit":"personal_protection"},
  {"id":"convoy_ops","name":"تنسيق المواكب","floor":1,"min_rank":4,"unit":"convoy"},
  {"id":"ceremonial_hall","name":"قاعة المراسم","floor":2,"min_rank":10},
  {"id":"commander_suite","name":"مكتب قائد الحرس","floor":2,"min_rank":14}]},
 "ems":{"name":"المستشفى المركزي ومركز الإسعاف","site":"وسط المدينة – المنطقة الطبية","rooms":[
  {"id":"reception","name":"الاستقبال والفرز","floor":0,"min_rank":1,"public":True},
  {"id":"triage","name":"فرز الحالات","floor":0,"min_rank":1},
  {"id":"first_aid","name":"الإسعاف الأولي","floor":0,"min_rank":2},
  {"id":"treatment","name":"غرف العلاج","floor":1,"min_rank":2},
  {"id":"emergency","name":"الإنعاش والطوارئ","floor":1,"min_rank":4},
  {"id":"medical_records","name":"السجلات الطبية","floor":2,"min_rank":5},
  {"id":"medical_director","name":"مكتب المدير الطبي","floor":2,"min_rank":8},
  {"id":"ambulance_bay","name":"مرآب سيارات الإسعاف","floor":0,"min_rank":2}]},
 "government":{"name":"مجمع الإدارة والمحاكم","site":"وسط المدينة – الحي الحكومي","rooms":[
  {"id":"citizen_services","name":"خدمات المواطنين","floor":0,"min_rank":1,"public":True},
  {"id":"civil_registry","name":"السجل المدني","floor":1,"min_rank":2},
  {"id":"courtroom","name":"قاعة المحكمة","floor":1,"min_rank":2},
  {"id":"prosecution_office","name":"مكتب النيابة","floor":2,"min_rank":4},
  {"id":"judge_chambers","name":"مكاتب القضاة","floor":2,"min_rank":5},
  {"id":"records_archive","name":"أرشيف القضايا","floor":2,"min_rank":4},
  {"id":"governor_office","name":"مكتب الإدارة العليا","floor":3,"min_rank":8}]},
 "mechanic":{"name":"مركز الصيانة والميكانيك","site":"المنطقة الصناعية","rooms":[
  {"id":"service_reception","name":"استقبال طلبات الصيانة","floor":0,"min_rank":1,"public":True},
  {"id":"repair_bays","name":"حظائر الإصلاح","floor":0,"min_rank":1},
  {"id":"parts_store","name":"مخزن قطع الغيار","floor":1,"min_rank":2},
  {"id":"diagnostics","name":"قسم التشخيص","floor":1,"min_rank":3},
  {"id":"workshop_manager","name":"مكتب مدير الورشة","floor":1,"min_rank":5}]},
 "taxi":{"name":"مركز سيارات الأجرة","site":"المركز التجاري","rooms":[
  {"id":"dispatch_desk","name":"مكتب توزيع الطلبات","floor":0,"min_rank":1,"public":True},
  {"id":"driver_lounge","name":"استراحة السائقين","floor":0,"min_rank":1},
  {"id":"fleet_yard","name":"ساحة سيارات الأجرة","floor":0,"min_rank":1},
  {"id":"taxi_manager","name":"مكتب مدير النقل","floor":1,"min_rank":4}]},
 "media":{"name":"مركز الإعلام والبث","site":"الحي التجاري","rooms":[
  {"id":"news_reception","name":"استقبال الأخبار","floor":0,"min_rank":1,"public":True},
  {"id":"newsroom","name":"غرفة التحرير","floor":1,"min_rank":1},
  {"id":"studio","name":"استوديو البث","floor":1,"min_rank":2},
  {"id":"media_archive","name":"أرشيف التسجيلات","floor":2,"min_rank":3},
  {"id":"editor_office","name":"مكتب رئيس التحرير","floor":2,"min_rank":5}]},
 
}
FLEET = {
 "police_sedan":("police",1,"general",None,"دورية سيدان"),
 "police_suv":("police",4,"patrol",None,"دورية دفع رباعي"),
 "swat_van":("police",7,"swat","swat_qualification","ناقلة SWAT"),
 "army_suv":("army",2,"infantry","army_basic","مركبة ميدانية"),
 "army_transport":("army",3,"logistics","army_logistics","ناقلة عسكرية"),
 "guard_suv":("republican_guard",2,"general","guard_security","مركبة حماية"),
 "guard_armored":("republican_guard",10,"heavy_vehicles","guard_security","مركبة مدرعة"),
 "ems_van":("ems",2,"general",None,"سيارة إسعاف"),
 "mechanic_tow":("mechanic",1,"general",None,"شاحنة سحب وصيانة"),
 "taxi_minivan":("taxi",1,"general",None,"سيارة أجرة جماعية")
}
ANIMATIONS = {"salute":"تحية رسمية","briefing":"وقوف وإحاطة","radio_call":"استخدام جهاز الاتصال","inspect_vehicle":"فحص مركبة","search_person":"تفتيش ضمن RP","escort_walk":"مرافقة لاعب","carry_patient":"حمل مصاب","medical_treatment":"إسعاف وعلاج","seat_vehicle":"دخول المركبة","exit_vehicle":"الخروج من المركبة","door_access":"استخدام بطاقة دخول","arrest_pose":"إجراء توقيف"}
FACTION_RANKS = {
 "government":["متدرب إداري","موظف","موظف أول","كاتب","رئيس قسم","مدير إدارة","وكيل","وزير","رئيس الحكومة"],
 "mechanic":["متدرب","ميكانيكي","ميكانيكي أول","فني تشخيص","رئيس ورشة"],
 "taxi":["سائق متدرب","سائق","سائق أول","مشرف","مدير النقل"],
 "media":["متدرب","مراسل","صحفي","محرر","رئيس التحرير"],
 "gang":["عضو جديد","عضو","عضو موثوق","مسؤول","نائب القائد","القائد"]
}

def register_v27(app, engine, Account, current_account, db_dep, ns):
    globals().update(ns)
    metadata=Account.metadata
    faction_tasks=Table("v27_faction_tasks",metadata,
      Column("id",Integer,primary_key=True), Column("faction_id",String(32),nullable=False,index=True),
      Column("title",String(120),nullable=False), Column("description",String(500),nullable=False),
      Column("unit_id",String(40),nullable=False,default="general"), Column("min_rank",Integer,nullable=False,default=1),
      Column("status",String(16),nullable=False,default="open",index=True),
      Column("assigned_account_id",Integer,ForeignKey("accounts.id"),nullable=True,index=True),
      Column("created_at",Integer,nullable=False), Column("claimed_at",Integer,nullable=True),
      Column("completed_at",Integer,nullable=True), Column("created_by",Integer,ForeignKey("accounts.id"),nullable=True), extend_existing=True)
    checkouts=Table("v27_faction_vehicle_checkouts",metadata,
      Column("id",Integer,primary_key=True), Column("account_id",Integer,ForeignKey("accounts.id"),nullable=False),
      Column("faction_id",String(32),nullable=False), Column("model_id",String(48),nullable=False),
      Column("unit_id",String(40),nullable=False), Column("checked_out_at",Integer,nullable=False),
      Column("returned_at",Integer,nullable=True), extend_existing=True)
    metadata.create_all(engine,tables=[checkouts,faction_tasks])
    service_point_balances, service_point_ledger = install_service_point_tables(metadata, engine)
    write_db_dep = ns.get("serialized_write_db_dep", db_dep)
    class CheckoutRequest(BaseModel): model_id:str=Field(min_length=3,max_length=48)
    class LeaseReturnRequest(BaseModel): lease_token:str=Field(min_length=32,max_length=64)
    class RankUpdate(BaseModel): account_id:int=Field(gt=0); rank:int=Field(ge=1,le=14)
    class UnitUpdate(BaseModel): account_id:int=Field(gt=0); unit_id:str=Field(min_length=2,max_length=40)
    class MemberDismiss(BaseModel): account_id:int=Field(gt=0); reason:str=Field(min_length=5,max_length=300)
    class TaskClaim(BaseModel): task_id:int=Field(gt=0)
    class TaskComplete(BaseModel): task_id:int=Field(gt=0); report:str=Field(min_length=5,max_length=500)
    class RoomAccessCheck(BaseModel): faction_id:str=Field(min_length=2,max_length=32); room_id:str=Field(min_length=2,max_length=48)
    globals()["CheckoutRequest"] = CheckoutRequest
    globals()["LeaseReturnRequest"] = LeaseReturnRequest
    globals()["RankUpdate"] = RankUpdate
    globals()["UnitUpdate"] = UnitUpdate
    globals()["MemberDismiss"] = MemberDismiss
    globals()["TaskClaim"] = TaskClaim
    globals()["TaskComplete"] = TaskComplete
    globals()["RoomAccessCheck"] = RoomAccessCheck
    def get_member(account,db): return db.get(FactionMembership,account.id)
    def task_actor(account,db):
      member=get_member(account,db)
      if member:
        unit=db.get(FactionMemberUnit,account.id)
        return {"faction_id":member.faction_id,"rank":member.rank,"on_duty":member.on_duty,"unit_id":unit.unit_id if unit else "general"}
      gang=db.execute(text("SELECT m.rank FROM v24_gang_members m WHERE m.account_id=:aid AND m.active=1 LIMIT 1"),{"aid":account.id}).mappings().first()
      if gang:
        return {"faction_id":"gang","rank":{"member":1,"officer":3,"deputy":5,"leader":6}.get(gang["rank"],1),"on_duty":True,"unit_id":"gang"}
      return None
    def has_course(db,aid,cid):
      return bool(db.scalar(select(V23FactionTraining.id).where(V23FactionTraining.account_id==aid,V23FactionTraining.course_id==cid,V23FactionTraining.passed==True)))
    # Legacy stored rank 12 is public rank 11; all official factions share this leadership threshold.
    management_rank={"police":12,"army":12,"republican_guard":12,"ems":12,"government":8,"mechanic":4,"taxi":4,"media":5}
    allowed_units={"police":{"general","patrol","traffic","investigations","fto","swat","ufs"},"army":{"general","infantry","training","base_security","logistics","operations"},"republican_guard":{"general","personal_protection","government_protection","convoy","ceremonial","operations","heavy_vehicles"},"ems":{"general","ambulance","emergency","triage","medical_center","transport"},"mechanic":{"general","repair","towing","diagnostics"},"taxi":{"general","dispatch","driver"},"media":{"general","reporting","broadcast","editing"},"government":{"general","civil_registry","prosecution","judiciary"}}
    TASKS = {
      "police":[("patrol","دورية ميدانية","نفّذ دورية في أحد أحياء المدينة وسجّل ملاحظاتك.","patrol",1),("traffic","تنظيم المرور","راقب حركة المرور وسجّل المخالفات المؤكدة.","traffic",2),("investigation","متابعة بلاغ","راجع بلاغاً مفتوحاً واجمع إفادة موثقة.","investigations",5)],
      "army":[("perimeter","حراسة المحيط","نفّذ جولة حراسة على محيط القاعدة.","base_security",1),("logistics","جولة إمداد","تحقق من جاهزية الإمدادات وسجّل النواقص.","logistics",2),("training","تدريب الوحدة","أكمل نشاط تدريب معتمد للوحدة.","training",1)],
      "republican_guard":[("route_security","تأمين المسار","افحص نقاط مسار الموكب قبل انطلاقه.","convoy",2),("facility_guard","حماية منشأة","نفّذ جولة حماية في المنشأة المحددة.","general",1)],
      "ems":[("blood_bank","تنظيم بنك الدم","تحقق من مخزون بنك الدم وسجّل الوحدات الصالحة.","general",1),("triage","فرز طبي","نفّذ فرزاً موثقاً لحالة في قسم الاستقبال.","triage",3),("clinic_assist","مساعدة علاجية","قدّم إسعافاً أولياً موثقاً لمريض داخل المستشفى.","medical_center",3),("medical_inventory","جرد الصيدلية","راجع الأدوية والكميات وسجّل النواقص في الصيدلية.","medical_center",5),("emergency_shift","استجابة طوارئ","استلم نداءً معتمداً، انتقل للموقع، عالج الحالة وانقلها للمستشفى.","ambulance",6)],
      "government":[("case_review","مراجعة ملف","راجع ملف قضية وتحقق من اكتمال المستندات.","prosecution",2),("citizen_service","خدمة مواطن","أنجز معاملة مواطن وفق الإجراءات.","civil_registry",1)],
      "mechanic":[("roadside_repair","مساعدة طريق","نفّذ طلب صيانة طريق وسجّل قطع الغيار.","towing",1),("diagnostics","تشخيص مركبة","أكمل فحصاً فنياً وسجّل العطل.","diagnostics",2)],
      "taxi":[("passenger_trip","رحلة عميل","أكمل رحلة عميل بأمان.","driver",1),("dispatch_support","دعم التوزيع","ساعد في تنظيم طلبات النقل.","dispatch",1)],
      "media":[("field_report","تقرير ميداني","أعد تقريراً ميدانياً موثقاً.","reporting",1),("studio_bulletin","نشرة إعلامية","جهّز مادة للنشرة داخل الاستوديو.","broadcast",2)],
      "gang":[("territory_watch","مراقبة النفوذ","سجّل حالة المنطقة ضمن نظام النفوذ.","gang",1),("crew_coordination","تنسيق الأفراد","نسّق نشاطاً داخلياً موثقاً للعصابة.","gang",2)]
    }
    TASK_POINT_REWARDS = {
      ("police", "دورية ميدانية"):20, ("police", "تنظيم المرور"):30, ("police", "متابعة بلاغ"):40,
      ("army", "حراسة المحيط"):20, ("army", "جولة إمداد"):30, ("army", "تدريب الوحدة"):25,
      ("republican_guard", "تأمين المسار"):30, ("republican_guard", "حماية منشأة"):25,
      ("ems", "تنظيم بنك الدم"):15, ("ems", "فرز طبي"):25, ("ems", "مساعدة علاجية"):30,
      ("ems", "جرد الصيدلية"):25, ("ems", "استجابة طوارئ"):40,
    }

    TASK_EVIDENCE_ACTIONS = {
      ("police", "دورية ميدانية"): ("police.checkpoint", "police.report"),
      ("police", "تنظيم المرور"): ("police.checkpoint",),
      ("police", "متابعة بلاغ"): ("police.report",),
      ("army", "حراسة المحيط"): ("army.mission.base_security",),
      ("army", "جولة إمداد"): ("army.mission.logistics",),
      ("army", "تدريب الوحدة"): ("army.mission.training_exercise",),
      ("republican_guard", "تأمين المسار"): ("guard.mission.convoy",),
      ("republican_guard", "حماية منشأة"): ("guard.mission.building_guard",),
      ("ems", "فرز طبي"): ("ems.patient_intake",),
      ("ems", "مساعدة علاجية"): ("ems.treat",),
    }

    TASK_EVIDENCE_HINTS = {
      ("police", "دورية ميدانية"): "سجّل نقطة تفتيش أو تقرير دورية بعد الحجز.",
      ("police", "تنظيم المرور"): "نفّذ وسجّل حاجز مرور من إجراءات الشرطة.",
      ("police", "متابعة بلاغ"): "سجّل إجراء متابعة بلاغ في نظام الشرطة.",
      ("army", "حراسة المحيط"): "أكمل مهمة تأمين القاعدة وسجّلها.",
      ("army", "جولة إمداد"): "أكمل مهمة لوجستية مع تأكيد التسليم.",
      ("army", "تدريب الوحدة"): "سجّل تمريناً ميدانياً معتمداً.",
      ("republican_guard", "تأمين المسار"): "أكمل مهمة موكب أو مرافقة رسمية.",
      ("republican_guard", "حماية منشأة"): "أكمل مهمة حراسة منشأة.",
      ("ems", "تنظيم بنك الدم"): "اجمع كيس دم من المستودع الطبي بعد الحجز.",
      ("ems", "فرز طبي"): "استقبل مريضاً وسجّل فرزه في النظام.",
      ("ems", "مساعدة علاجية"): "نفّذ علاجاً أولياً موثقاً لمريض قريب.",
      ("ems", "جرد الصيدلية"): "اجمع دواءً أو حبوباً من المستودع الطبي.",
      ("ems", "استجابة طوارئ"): "استلم نداءً، استجب له، ثم أغلقه بعد تسليم المريض للمستشفى.",
    }

    def verified_task_evidence(db, account, actor, task):
      # Legacy civilian organizations and gangs retain their own mission workflow;
      # the strict evidence contract applies to the four official core factions.
      if actor["faction_id"] not in ("police", "army", "republican_guard", "ems"):
        return "legacy"
      claimed_at = int(task["claimed_at"] or task["created_at"])
      cutoff = datetime.fromtimestamp(claimed_at, timezone.utc)
      key = (actor["faction_id"], task["title"])
      action_keys = TASK_EVIDENCE_ACTIONS.get(key, ())
      record_model = ns.get("V23FactionRecord")
      if action_keys and record_model is not None:
        found = db.scalar(select(record_model.id).where(
          record_model.actor_account_id == account.id,
          record_model.faction_id == actor["faction_id"],
          record_model.action_key.in_(action_keys),
          record_model.created_at >= cutoff,
        ).limit(1))
        if found:
          token = f"v23:{int(found)}"
          reused = db.scalar(select(record_model.id).where(
            record_model.action_key == "task.complete",
            record_model.details.like(f"%evidence={token}%"),
          ).limit(1))
          return None if reused else token
        return None
      action_log = ns.get("FactionActionLog")
      if actor["faction_id"] == "ems" and action_log is not None and task["title"] in ("تنظيم بنك الدم", "جرد الصيدلية"):
        item_filter = action_log.details.like("%blood_bag%") if task["title"] == "تنظيم بنك الدم" else or_(
          action_log.details.like("%medicine%"), action_log.details.like("%pills%"),
          action_log.details.like("%painkiller%"),
        )
        found = db.scalar(select(action_log.id).where(
          action_log.account_id == account.id, action_log.faction_id == "ems",
          action_log.action_key == "ems.stockroom.collect",
          item_filter, action_log.created_at >= cutoff,
        ).limit(1))
        if found:
          token = f"action_log:{int(found)}"
          record_model = ns.get("V23FactionRecord")
          reused = db.scalar(select(record_model.id).where(
            record_model.action_key == "task.complete",
            record_model.details.like(f"%evidence={token}%"),
          ).limit(1)) if record_model is not None else None
          return None if reused else token
        return None
      incident_model = ns.get("RpEmergencyIncident")
      if actor["faction_id"] == "ems" and task["title"] == "استجابة طوارئ" and incident_model is not None:
        found = db.scalar(select(incident_model.id).where(
          incident_model.service == "ems", incident_model.assigned_to == account.id,
          incident_model.status == "resolved", incident_model.resolved_at >= claimed_at,
        ).limit(1))
        if found:
          token = f"incident:{int(found)}"
          record_model = ns.get("V23FactionRecord")
          reused = db.scalar(select(record_model.id).where(
            record_model.action_key == "task.complete",
            record_model.details.like(f"%evidence={token}%"),
          ).limit(1)) if record_model is not None else None
          return None if reused else token
        return None
      return None
    def seed_tasks(db,faction_id):
      now=int(time.time())
      # Release abandoned claims after two hours so the faction board cannot stall.
      db.execute(update(faction_tasks).where(
        faction_tasks.c.faction_id==faction_id,
        faction_tasks.c.status=="claimed",
        faction_tasks.c.claimed_at < now-7200,
      ).values(status="expired",assigned_account_id=None))
      # Bring already-seeded open tasks up to current rank policy.
      for key,title,desc,unit,min_rank in TASKS.get(faction_id,[]):
        db.execute(update(faction_tasks).where(
          faction_tasks.c.faction_id==faction_id,
          faction_tasks.c.title==title,
          faction_tasks.c.status=="open"
        ).values(min_rank=min_rank,unit_id=unit,description=desc))
      count=db.execute(select(faction_tasks.c.id).where(faction_tasks.c.faction_id==faction_id,faction_tasks.c.status.in_(["open","claimed"])).limit(1)).first()
      if count: return
      for key,title,desc,unit,min_rank in TASKS.get(faction_id,[]):
        db.execute(insert(faction_tasks).values(faction_id=faction_id,title=title,description=desc,unit_id=unit,min_rank=min_rank,status="open",created_at=now))
      db.flush()

    def require_command(account,db):
      actor=get_member(account,db)
      if not actor or actor.faction_id not in management_rank: raise HTTPException(403,"لا تملك عضوية قيادة فصيل")
      if not actor.on_duty or actor.rank<management_rank[actor.faction_id]: raise HTTPException(403,"تتطلب العملية رتبة قيادة ودواماً فعالاً")
      return actor
    @app.post("/v27/factions/duty/start")
    def faction_duty_start(account=Depends(current_account),db=Depends(db_dep)):
      member=get_member(account,db)
      if not member: raise HTTPException(403,"عضوية فصيل مطلوبة")
      if member.on_duty: raise HTTPException(409,"أنت مسجل في الدوام بالفعل")
      now=int(time.time())
      # Leave is authoritative across all factions; approved leave forces civilian status.
      leave_model=globals().get("FactionLeave")
      if leave_model:
        active_leave=db.scalar(select(leave_model).where(leave_model.account_id==account.id,leave_model.status=="approved",leave_model.starts_at<=now,leave_model.ends_at>now).order_by(leave_model.id.desc()))
        if active_leave:
          raise HTTPException(409,"لا يمكن بدء الدوام أثناء إجازة فصيل معتمدة")
      member.on_duty=True
      attendance=V23FactionAttendance(account_id=account.id,faction_id=member.faction_id,started_at=now,ended_at=None,duration_seconds=0)
      db.add(attendance)
      db.add(V23FactionRecord(faction_id=member.faction_id,actor_account_id=account.id,target_account_id=None,action_key="duty.start",details="بدأ الدوام",status="completed"))
      db.commit()
      return {"success":True,"on_duty":True,"started_at":now,"faction_id":member.faction_id}

    @app.post("/v27/factions/duty/end")
    def faction_duty_end(account=Depends(current_account),db=Depends(db_dep)):
      member=get_member(account,db)
      if not member: raise HTTPException(403,"عضوية فصيل مطلوبة")
      if not member.on_duty: raise HTTPException(409,"أنت لست في الدوام")
      now=int(time.time())
      active=db.scalar(select(V23FactionAttendance).where(V23FactionAttendance.account_id==account.id,V23FactionAttendance.faction_id==member.faction_id,V23FactionAttendance.ended_at.is_(None)).order_by(V23FactionAttendance.id.desc()))
      if active:
        active.ended_at=now
        active.duration_seconds=max(0,now-active.started_at)
      returned_equipment=globals().get("revoke_police_loadout",lambda _db,_aid,_fid:0)(db,account.id,member.faction_id)
      returned_equipment+=globals().get("revoke_army_equipment",lambda _db,_aid,_fid:0)(db,account.id,member.faction_id)
      active_vehicle_leases=db.scalars(select(FactionVehicleLease).where(
        FactionVehicleLease.account_id==account.id,
        FactionVehicleLease.faction_id==member.faction_id,
        FactionVehicleLease.active==True,
      ).with_for_update()).all()
      returned_vehicle_models=[]
      for lease in active_vehicle_leases:
        lease.active=False
        returned_vehicle_models.append(lease.model_id)
        db.execute(update(checkouts).where(
          checkouts.c.account_id==account.id,
          checkouts.c.model_id==lease.model_id,
          checkouts.c.returned_at.is_(None),
        ).values(returned_at=now))
      member.on_duty=False
      db.add(V23FactionRecord(faction_id=member.faction_id,actor_account_id=account.id,target_account_id=None,action_key="duty.end",details=f"أنهى الدوام؛ المدة={active.duration_seconds if active else 0};equipment_returned={returned_equipment};vehicles_returned={','.join(returned_vehicle_models)}",status="completed"))
      db.commit()
      return {"success":True,"faction_id":member.faction_id,"on_duty":False,"ended_at":now,"duration_seconds":active.duration_seconds if active else 0,"equipment_returned":returned_equipment,"vehicle_returned":bool(returned_vehicle_models),"returned_vehicles":returned_vehicle_models}

    @app.get("/v27/factions/duty/status")
    def faction_duty_status(account=Depends(current_account),db=Depends(db_dep)):
      member=get_member(account,db)
      if not member: raise HTTPException(403,"عضوية فصيل مطلوبة")
      active=db.scalar(select(V23FactionAttendance).where(V23FactionAttendance.account_id==account.id,V23FactionAttendance.faction_id==member.faction_id,V23FactionAttendance.ended_at.is_(None)).order_by(V23FactionAttendance.id.desc()))
      return {"faction_id":member.faction_id,"on_duty":bool(member.on_duty),"started_at":active.started_at if active else None,"elapsed_seconds":max(0,int(time.time())-active.started_at) if active else 0}

    @app.get("/v27/factions/roster")
    def faction_roster(account=Depends(current_account),db=Depends(db_dep)):
      actor=get_member(account,db)
      if not actor: raise HTTPException(403,"عضوية فصيل مطلوبة")
      rows=db.scalars(select(FactionMembership).where(FactionMembership.faction_id==actor.faction_id).order_by(FactionMembership.rank.desc()).limit(200)).all()
      return {"faction_id":actor.faction_id,"members":[{"account_id":r.account_id,"rank":r.rank,"on_duty":r.on_duty,"unit_id":(db.get(FactionMemberUnit,r.account_id).unit_id if db.get(FactionMemberUnit,r.account_id) else "general")} for r in rows]}

    @app.post("/v27/factions/rooms/access")
    def faction_room_access(data:RoomAccessCheck,account=Depends(current_account),db=Depends(db_dep)):
      facility=FACILITIES.get(data.faction_id)
      if not facility: raise HTTPException(404,"مقر الفصيل غير موجود")
      room=next((r for r in facility["rooms"] if r["id"]==data.room_id),None)
      if not room: raise HTTPException(404,"الغرفة غير موجودة في هذا المقر")
      if room.get("public",False):
        return {"allowed":True,"faction_id":data.faction_id,"room_id":data.room_id,"reason":"public_access"}
      actor=task_actor(account,db)
      if not actor or actor["faction_id"]!=data.faction_id:
        return {"allowed":False,"faction_id":data.faction_id,"room_id":data.room_id,"reason":"wrong_faction"}
      if not actor["on_duty"]:
        return {"allowed":False,"faction_id":data.faction_id,"room_id":data.room_id,"reason":"off_duty"}
      if int(actor["rank"]) < int(room.get("min_rank",1)):
        return {"allowed":False,"faction_id":data.faction_id,"room_id":data.room_id,"reason":"rank_too_low"}
      required_unit=room.get("unit")
      if required_unit and actor["unit_id"] not in (required_unit,"general"):
        return {"allowed":False,"faction_id":data.faction_id,"room_id":data.room_id,"reason":"wrong_unit"}
      return {"allowed":True,"faction_id":data.faction_id,"room_id":data.room_id,"reason":"authorized"}

    @app.patch("/v27/factions/members/rank")
    def faction_rank_update(data:RankUpdate,account=Depends(current_account),db=Depends(db_dep)):
      actor=get_member(account,db)
      # V42 is the sole command authority for the four official factions. The
      # legacy arbitrary-rank setter bypasses V42's one-step promotion limits,
      # mandatory reason, server-scoped audit and reprimand/expulsion policy.
      if actor and actor.faction_id in {"police","army","republican_guard","ems"}:
        raise HTTPException(410,"إدارة رتب الفصائل الرسمية انتقلت إلى نظام القيادة V42")
      actor=require_command(account,db); target=db.get(FactionMembership,data.account_id)
      if not target or target.faction_id!=actor.faction_id: raise HTTPException(404,"العضو المستهدف ليس من فصيلك")
      rank_names=CANONICAL_FACTION_RANKS.get(actor.faction_id,V23_FACTIONS.get(actor.faction_id,{}).get("ranks",FACTION_RANKS.get(actor.faction_id,[])))
      max_rank=len(rank_names) if rank_names else 10
      if data.rank>max_rank: raise HTTPException(400,"الرتبة تتجاوز الحد الأعلى للفصيل")
      if target.account_id==account.id or target.rank>=actor.rank or data.rank>=actor.rank: raise HTTPException(403,"لا يمكنك تعديل رتبة مساوية لرتبتك أو أعلى منها")
      old=target.rank; target.rank=data.rank
      db.add(V23FactionRecord(faction_id=actor.faction_id,actor_account_id=account.id,target_account_id=target.account_id,action_key="command.rank_change",details=f"{old}->{data.rank}",status="completed"))
      db.commit(); return {"success":True,"account_id":target.account_id,"old_rank":old,"new_rank":target.rank}
    @app.patch("/v27/factions/members/unit")
    def faction_unit_update(data:UnitUpdate,account=Depends(current_account),db=Depends(db_dep)):
      actor=require_command(account,db); target=db.get(FactionMembership,data.account_id)
      if not target or target.faction_id!=actor.faction_id: raise HTTPException(404,"العضو المستهدف ليس من فصيلك")
      if data.unit_id not in allowed_units.get(actor.faction_id,set()): raise HTTPException(400,"الوحدة غير معتمدة لهذا الفصيل")
      if target.account_id==account.id or target.rank>=actor.rank: raise HTTPException(403,"لا يمكنك تغيير وحدة رتبة مساوية لرتبتك أو أعلى منها")
      # Backend faction ranks are 1-based; the client visual registry is 0-based.
      if actor.faction_id == "police":
        eligible = {"fto": {5, 6}, "swat": {7, 8}, "ufs": {9}}
        band = eligible.get(data.unit_id)
        if band is not None and target.rank not in band:
          raise HTTPException(400, "رتبة العضو لا تسمح بالتعيين في هذه الوحدة")
      row=db.get(FactionMemberUnit,target.account_id)
      if row: row.unit_id=data.unit_id; row.updated_by=account.id; row.updated_at=datetime.now(timezone.utc)
      else: db.add(FactionMemberUnit(account_id=target.account_id,unit_id=data.unit_id,updated_by=account.id))
      db.add(V23FactionRecord(faction_id=actor.faction_id,actor_account_id=account.id,target_account_id=target.account_id,action_key="command.unit_change",details=data.unit_id,status="completed"))
      db.commit(); return {"success":True,"account_id":target.account_id,"unit_id":data.unit_id}

    @app.post("/v27/factions/members/dismiss")
    def faction_member_dismiss(data:MemberDismiss,account=Depends(current_account),db=Depends(db_dep)):
      actor=require_command(account,db)
      target=db.get(FactionMembership,data.account_id)
      if not target or target.faction_id!=actor.faction_id:
        raise HTTPException(404,"العضو المستهدف ليس من فصيلك")
      if target.account_id==account.id or target.rank>=actor.rank:
        raise HTTPException(403,"لا يمكنك فصل نفسك أو عضواً برتبة مساوية أو أعلى")
      if target.on_duty:
        raise HTTPException(409,"يجب أن ينهي العضو دوامه قبل تنفيذ قرار الفصل")
      active_lease=db.scalar(select(FactionVehicleLease).where(FactionVehicleLease.account_id==target.account_id,FactionVehicleLease.active==True,FactionVehicleLease.expires_at>int(time.time())))
      if active_lease:
        raise HTTPException(409,"يجب إعادة مركبة الفصيل قبل فصل العضو")
      old_rank=target.rank
      pending=db.execute(update(faction_tasks).where(faction_tasks.c.faction_id==actor.faction_id,faction_tasks.c.assigned_account_id==target.account_id,faction_tasks.c.status=="claimed").values(status="open",assigned_account_id=None,claimed_at=None))
      revoke_assets = ns.get("revoke_faction_armory_assets")
      if revoke_assets: revoke_assets(db, target.account_id, target.faction_id)
      unit=db.get(FactionMemberUnit,target.account_id)
      if unit: db.delete(unit)
      db.add(V23FactionRecord(faction_id=actor.faction_id,actor_account_id=account.id,target_account_id=target.account_id,action_key="command.dismiss",details=f"rank={old_rank};reason={data.reason};released_tasks={pending.rowcount or 0}",status="completed"))
      db.delete(target)
      db.commit()
      return {"success":True,"account_id":data.account_id,"faction_id":actor.faction_id,"released_tasks":pending.rowcount or 0}

    @app.get("/v27/factions/tasks")
    def faction_task_board(account=Depends(current_account),db=Depends(db_dep)):
      actor=task_actor(account,db)
      if not actor: raise HTTPException(403,"عضوية فصيل أو عصابة مطلوبة")
      seed_tasks(db,actor["faction_id"]); db.commit()
      unit_id=actor["unit_id"]
      rows=db.execute(select(faction_tasks).where(faction_tasks.c.faction_id==actor["faction_id"],faction_tasks.c.status.in_(["open","claimed"])).order_by(faction_tasks.c.id.asc()).limit(50)).mappings().all()
      return {"faction_id":actor["faction_id"],"on_duty":actor["on_duty"],"tasks":[{**dict(r),
        "assigned_to_me":bool(r["assigned_account_id"]==account.id),
        "service_points_reward":TASK_POINT_REWARDS.get((actor["faction_id"],r["title"]),0),
        "evidence_hint":TASK_EVIDENCE_HINTS.get((actor["faction_id"],r["title"]),""),
        "available":bool(actor["on_duty"] and actor["rank"]>=r["min_rank"] and
          (r["unit_id"] in ("general","gang") or unit_id==r["unit_id"] or unit_id=="general" and r["unit_id"] in ("patrol","driver","ambulance")) and
          (r["status"]=="open" or r["assigned_account_id"]==account.id))}
        for r in rows]}

    @app.post("/v27/factions/tasks/claim")
    def faction_task_claim(data:TaskClaim,account=Depends(current_account),db=Depends(write_db_dep)):
      actor=task_actor(account,db)
      if not actor or not actor["on_duty"]: raise HTTPException(403,"يجب أن تكون عضواً وعلى رأس العمل")
      row=db.execute(select(faction_tasks).where(faction_tasks.c.id==data.task_id).with_for_update()).mappings().first()
      if not row or row["faction_id"]!=actor["faction_id"]: raise HTTPException(404,"المهمة غير موجودة في فصيلك")
      unit_id=actor["unit_id"]
      unit_ok=row["unit_id"] in ("general","gang") or unit_id==row["unit_id"] or unit_id=="general" and row["unit_id"] in ("patrol","driver","ambulance")
      if actor["rank"]<row["min_rank"] or not unit_ok: raise HTTPException(403,"رتبتك أو وحدتك لا تسمح بهذه المهمة")
      result=db.execute(update(faction_tasks).where(faction_tasks.c.id==data.task_id,faction_tasks.c.status=="open").values(status="claimed",assigned_account_id=account.id,claimed_at=int(time.time())))
      if result.rowcount!=1: raise HTTPException(409,"المهمة استلمها لاعب آخر أو لم تعد متاحة")
      db.add(V23FactionRecord(faction_id=actor["faction_id"],actor_account_id=account.id,target_account_id=None,action_key="task.claim",details=f"task={data.task_id}",status="active"))
      db.commit(); return {"success":True,"task_id":data.task_id,"status":"claimed"}

    @app.post("/v27/factions/tasks/complete")
    def faction_task_complete(data:TaskComplete,account=Depends(current_account),db=Depends(write_db_dep)):
      actor=task_actor(account,db)
      if not actor or not actor["on_duty"]: raise HTTPException(403,"يجب أن تكون على رأس العمل لإتمام المهمة")
      row=db.execute(select(faction_tasks).where(faction_tasks.c.id==data.task_id).with_for_update()).mappings().first()
      if not row or row["faction_id"]!=actor["faction_id"]: raise HTTPException(404,"المهمة غير موجودة في فصيلك")
      if row["status"]!="claimed" or row["assigned_account_id"]!=account.id: raise HTTPException(403,"هذه المهمة ليست مسندة إليك")
      now=int(time.time())
      if int(row["claimed_at"] or now) < now-7200:
        db.execute(update(faction_tasks).where(faction_tasks.c.id==data.task_id,faction_tasks.c.status=="claimed").values(status="expired",assigned_account_id=None))
        db.commit()
        raise HTTPException(409, "انتهت مهلة المهمة؛ احجز مهمة جديدة من لوحة الفصيل.")
      evidence_token = verified_task_evidence(db, account, actor, row)
      if not evidence_token:
        raise HTTPException(409, "لم يسجل الخادم بعد الإجراء العملي المطلوب لهذه المهمة؛ نفّذ العمل من نظام الفصيل ثم أرسل التقرير.")
      completed=db.execute(update(faction_tasks).where(faction_tasks.c.id==data.task_id,faction_tasks.c.status=="claimed",faction_tasks.c.assigned_account_id==account.id).values(status="completed",completed_at=now))
      if completed.rowcount!=1: raise HTTPException(409,"تعذر إتمام المهمة؛ تغيّرت حالتها أو أُغلقت بالفعل")
      db.add(V23FactionRecord(faction_id=actor["faction_id"],actor_account_id=account.id,target_account_id=None,action_key="task.complete",details=f"task={data.task_id};evidence={evidence_token};report={data.report}",status="completed"))
      base_points = TASK_POINT_REWARDS.get((actor["faction_id"], row["title"]), 0)
      # Anti-farming: same task category has a 10-minute cooldown and all official
      # faction duties share a 240-point UTC daily ceiling. The ledger is immutable.
      day_start = now - (now % 86400)
      recent_same = db.execute(select(service_point_ledger.c.id).where(
        service_point_ledger.c.account_id==account.id,
        service_point_ledger.c.faction_id==actor["faction_id"],
        service_point_ledger.c.source==row["title"],
        service_point_ledger.c.created_at>=now-SERVICE_POINTS_SOURCE_COOLDOWN_SECONDS
      ).limit(1)).first()
      today_rows = db.execute(select(service_point_ledger.c.points).where(
        service_point_ledger.c.account_id==account.id,
        service_point_ledger.c.faction_id==actor["faction_id"],
        service_point_ledger.c.created_at>=day_start
      )).all()
      points_today = sum(int(entry[0]) for entry in today_rows)
      daily_remaining = max(0, SERVICE_POINTS_DAILY_CAP-points_today)
      eligible_points = 0 if recent_same else min(base_points, daily_remaining)
      awarded_points = award_task_points(
        db, service_point_balances, service_point_ledger,
        account.id, actor["faction_id"], data.task_id, eligible_points, row["title"],
      )
      # Keep the legacy police equipment-credit wallet in sync without using it
      # as the rank-progression balance (equipment purchases must not erase service).
      if awarded_points and actor["faction_id"] == "police":
        legacy_balance_model = globals().get("V23PolicePointBalance")
        legacy_ledger_model = globals().get("V23PolicePointLedger")
        if legacy_balance_model and legacy_ledger_model:
          legacy_entry = db.scalar(select(legacy_ledger_model).where(legacy_ledger_model.task_id == data.task_id))
          if legacy_entry is None:
            legacy_balance = db.scalar(select(legacy_balance_model).where(legacy_balance_model.account_id == account.id).with_for_update())
            if legacy_balance is None:
              legacy_balance = legacy_balance_model(account_id=account.id, points=0)
              db.add(legacy_balance); db.flush()
            legacy_balance.points += awarded_points
            legacy_balance.updated_at = datetime.now(timezone.utc)
            db.add(legacy_ledger_model(account_id=account.id, task_id=data.task_id, points=awarded_points, source=row["title"]))
      db.commit(); return {"success":True,"task_id":data.task_id,"status":"completed","completed_at":now,"report_recorded":True,"evidence_verified":True,"service_points_awarded":awarded_points,"faction_points_awarded":awarded_points,"daily_points_cap":SERVICE_POINTS_DAILY_CAP,"daily_points_remaining":max(0,SERVICE_POINTS_DAILY_CAP-points_today-awarded_points),"repeat_task_cooldown_seconds":SERVICE_POINTS_SOURCE_COOLDOWN_SECONDS,"police_points_awarded":awarded_points if actor["faction_id"] == "police" else 0}

    @app.get("/v27/factions/catalog")
    def v27_faction_catalog():
      catalog={}
      for faction_id,cfg in FACILITIES.items():
        base=V23_FACTIONS.get(faction_id,{})
        ranks=CANONICAL_FACTION_RANKS.get(faction_id,base.get("ranks",FACTION_RANKS.get(faction_id,[])))
        catalog[faction_id]={"name":base.get("name",cfg["name"]),"ranks":ranks,"uniforms":base.get("uniforms",[]),"salary":base.get("salary",[]),"units":base.get("units",sorted({r.get("unit","general") for r in cfg["rooms"]})),"facility":cfg["name"],"rooms":cfg["rooms"]}
      return {"factions":catalog,"swat":{"name":"SWAT","parent":"police","unit_id":"swat","independent_membership":False},"gang_membership":"V24 gang membership and rank records are authoritative","court_roles":"V24 active court roles are authoritative"}

    @app.get("/v27/factions/facilities")
    def facilities_catalog():
      return {"facilities":FACILITIES,"world_integration":"catalogue_only_until_scene_entry_points_are_connected","gang_facility_status":"retired; use the V73 server-assigned gang headquarters and private-room session routes"}
    @app.get("/v27/factions/facility/{faction_id}")
    def facility_access(faction_id:str,account=Depends(current_account),db=Depends(db_dep)):
      if faction_id == "gang":
        raise HTTPException(410,"مرافق العصابات القديمة أُوقفت؛ استخدم نظام V73 للمقرات الست والغرف الخاصة المخصصة من الخادم")
      cfg=FACILITIES.get(faction_id)
      if not cfg: raise HTTPException(404,"المقر غير موجود")
      member=get_member(account,db)
      rank=0; unit_id="general"; membership_source="faction_membership"
      if faction_id=="gang":
        gang=db.execute(text("SELECT g.id,g.name,g.headquarters_key,m.rank FROM v24_gang_members m JOIN v24_gangs g ON g.id=m.gang_id WHERE m.account_id=:aid AND m.active=1"),{"aid":account.id}).mappings().first()
        if not gang: raise HTTPException(403,"عضوية عصابة فعالة مطلوبة")
        rank={"member":1,"officer":3,"deputy":5,"leader":6}.get(gang["rank"],1)
        unit_id="gang"; membership_source="v24_gang_members"
      elif faction_id=="government" and (not member or member.faction_id!=faction_id):
        court_role=db.execute(text("SELECT role FROM v24_court_roles WHERE account_id=:aid AND active=1"),{"aid":account.id}).mappings().first()
        if not court_role: raise HTTPException(403,"عضوية الإدارة أو صفة قضائية فعالة مطلوبة")
        rank={"lawyer":4,"judge":6}.get(court_role["role"],1); unit_id=court_role["role"]; membership_source="v24_court_roles"
      else:
        if not member or member.faction_id!=faction_id:
          # Public reception rooms are visitable by civilians; protected rooms
          # remain denied because their minimum rank is above the civilian rank.
          rank=0; unit_id="general"; membership_source="none"
        else:
          rank=member.rank
          unit=db.get(FactionMemberUnit,account.id); unit_id=unit.unit_id if unit else "general"
      rooms=[]
      for room in cfg["rooms"]:
        allowed=bool(room.get("public",False)) or (rank>=room["min_rank"] and (not room.get("unit") or room["unit"]==unit_id))
        rooms.append({**room,"allowed":bool(allowed)})
      return {"faction_id":faction_id,"facility":cfg["name"],"site":cfg["site"],"rank":rank,"unit_id":unit_id,"membership_source":membership_source,"rooms":rooms}
    @app.get("/v27/factions/fleet")
    def faction_fleet(account=Depends(current_account),db=Depends(db_dep)):
      member=get_member(account,db)
      if not member: raise HTTPException(403,"عضوية فصيل مطلوبة")
      unit=db.get(FactionMemberUnit,account.id); unit_id=unit.unit_id if unit else "general"
      vehicles=[]
      for model_id,(fid,min_rank,unit_req,course,label) in FLEET.items():
        if fid!=member.faction_id: continue
        unit_ok=unit_id==unit_req or unit_id=="general" and unit_req in ("general","patrol","infantry","ambulance")
        vehicles.append({"model_id":model_id,"label":label,"min_rank":min_rank,"unit_id":unit_req,"training":course,
          "available_to_member":bool(member.on_duty and member.rank>=min_rank and unit_ok and (not course or has_course(db,account.id,course)))})
      active=db.execute(select(checkouts).where(and_(checkouts.c.account_id==account.id,checkouts.c.returned_at.is_(None)))).mappings().first()
      return {"faction_id":member.faction_id,"on_duty":member.on_duty,"vehicles":vehicles,"active_checkout":dict(active) if active else None}
    @app.post("/v27/factions/vehicles/checkout")
    def checkout_vehicle(data:CheckoutRequest,account=Depends(current_account),db=Depends(db_dep)):
      member=get_member(account,db); spec=FLEET.get(data.model_id)
      if not member or not spec or spec[0]!=member.faction_id: raise HTTPException(403,"المركبة ليست ضمن أسطول فصيلك")
      if not member.on_duty: raise HTTPException(403,"يجب بدء الدوام قبل استلام مركبة الفصيل")
      _,min_rank,unit_req,course,_=spec
      unit=db.get(FactionMemberUnit,account.id); unit_id=unit.unit_id if unit else "general"
      if member.rank<min_rank or not (unit_id==unit_req or unit_id=="general" and unit_req in ("general","patrol","infantry","ambulance")):
        raise HTTPException(403,"رتبتك أو وحدتك لا تسمح باستلام هذه المركبة")
      if course and not has_course(db,account.id,course): raise HTTPException(403,"يجب اجتياز التأهيل المطلوب أولاً")
      if member.faction_id=="army": require_v23_capability(account,db,"army.vehicle_access","army")
      if member.faction_id=="republican_guard" and data.model_id=="guard_suv": require_v23_capability(account,db,"guard.vehicle_light","republican_guard")
      if data.model_id=="guard_armored":
        require_v23_capability(account,db,"guard.vehicle_heavy","republican_guard")
        permit=db.scalar(select(FactionVehiclePermit).where(FactionVehiclePermit.account_id==account.id,FactionVehiclePermit.active==True,FactionVehiclePermit.vehicle_class.in_(["armored","heavy"]),or_(FactionVehiclePermit.expires_at==0,FactionVehiclePermit.expires_at>int(time.time()))))
        if not permit: raise HTTPException(403,"المركبة المدرعة تتطلب تصريحاً سارياً من القيادة")
      if member.faction_id=="ems": require_v23_capability(account,db,"ems.transport","ems")
      db.execute(select(Account).where(Account.id==account.id).with_for_update()).first()
      active=db.execute(select(checkouts).where(and_(checkouts.c.account_id==account.id,checkouts.c.returned_at.is_(None)))).mappings().first()
      if active: raise HTTPException(409,"لديك مركبة فصيل مستلمة بالفعل؛ أعدها أولاً")
      now=int(time.time())
      db.execute(update(FactionVehicleLease).where(FactionVehicleLease.account_id==account.id,FactionVehicleLease.active==True,FactionVehicleLease.expires_at<=now).values(active=False))
      active_lease=db.scalar(select(FactionVehicleLease).where(FactionVehicleLease.account_id==account.id,FactionVehicleLease.active==True,FactionVehicleLease.expires_at>now).with_for_update())
      if active_lease: raise HTTPException(409,"لديك عهدة مركبة فعالة؛ أعدها أولاً")
      active_row=db.execute(select(checkouts).where(and_(checkouts.c.account_id==account.id,checkouts.c.returned_at.is_(None)))).mappings().first()
      if active_row and int(active_row["checked_out_at"])+1800>now: raise HTTPException(409,"لديك مركبة فصيل مستلمة بالفعل؛ أعدها أولاً")
      if active_row: db.execute(update(checkouts).where(checkouts.c.id==active_row["id"]).values(returned_at=now))
      token=secrets.token_hex(24)
      lease=FactionVehicleLease(account_id=account.id,faction_id=member.faction_id,model_id=data.model_id,lease_token=token,active=True,expires_at=now+1800)
      db.add(lease)
      db.execute(insert(checkouts).values(account_id=account.id,faction_id=member.faction_id,model_id=data.model_id,unit_id=unit_id,checked_out_at=now,returned_at=None))
      db.add(V23FactionRecord(faction_id=member.faction_id,actor_account_id=account.id,target_account_id=None,action_key="fleet.checkout",details=f"{data.model_id};unit={unit_id}",status="active"))
      db.commit()
      return {"success":True,"model_id":data.model_id,"checked_out_at":now,"unit_id":unit_id,"lease_token":token,"expires_at":now+1800}
    @app.post("/v27/factions/vehicles/return")
    def return_vehicle(data:LeaseReturnRequest,account=Depends(current_account),db=Depends(db_dep)):
      lease=db.scalar(select(FactionVehicleLease).where(FactionVehicleLease.account_id==account.id,FactionVehicleLease.lease_token==data.lease_token,FactionVehicleLease.active==True).with_for_update())
      if not lease: raise HTTPException(404,"عهدة مركبة الفصيل غير موجودة أو انتهت")
      now=int(time.time()); lease.active=False
      active=db.execute(select(checkouts).where(and_(checkouts.c.account_id==account.id,checkouts.c.returned_at.is_(None))).order_by(checkouts.c.id.desc())).mappings().first()
      if active: db.execute(update(checkouts).where(checkouts.c.id==active["id"]).values(returned_at=now))
      db.add(V23FactionRecord(faction_id=lease.faction_id,actor_account_id=account.id,target_account_id=None,action_key="fleet.return",details=lease.model_id,status="returned"))
      db.commit()
      return {"success":True,"model_id":lease.model_id,"returned_at":now}
    @app.post("/v27/factions/duty/toggle")
    def faction_duty_toggle(account=Depends(current_account),db=Depends(db_dep)):
      member=get_member(account,db)
      if not member: raise HTTPException(403,"عضوية فصيل مطلوبة")
      member.on_duty=not bool(member.on_duty)
      db.add(V23FactionRecord(faction_id=member.faction_id,actor_account_id=account.id,target_account_id=None,action_key="duty.start" if member.on_duty else "duty.end",details="toggle",status="completed"))
      db.commit()
      return {"success":True,"faction_id":member.faction_id,"on_duty":member.on_duty}
    @app.get("/v27/factions/training-catalog")
    def training_catalog():
      # Keep this catalogue aligned with the authoritative V23 exam registry.
      courses = [
        {"id":"police_basic","name":"أساسيات الشرطة","faction":"police","unit":"general"},
        {"id":"police_traffic","name":"تأهيل المرور","faction":"police","unit":"traffic"},
        {"id":"swat_qualification","name":"تأهيل SWAT","faction":"police","unit":"swat"},
        {"id":"army_basic","name":"التدريب العسكري الأساسي","faction":"army","unit":"general"},
        {"id":"army_logistics","name":"تأهيل الإمداد والتموين","faction":"army","unit":"logistics"},
        {"id":"guard_security","name":"حراسة المنشآت","faction":"republican_guard","unit":"general"},
        {"id":"guard_convoy","name":"المرافقة والمواكب","faction":"republican_guard","unit":"convoy"},
        {"id":"guard_operations","name":"عمليات الحرس والتنسيق","faction":"republican_guard","unit":"convoy"},
        {"id":"ems_first_aid","name":"الإسعاف الأولي والفرز","faction":"ems","unit":"ambulance"},
        {"id":"ems_advanced","name":"تأهيل الطوارئ المتقدم","faction":"ems","unit":"emergency"},
        {"id":"ems_emergency","name":"تأهيل الاستجابة للطوارئ","faction":"ems","unit":"emergency"},
        {"id":"ems_surgery","name":"التأهيل الطبي التخصصي","faction":"ems","unit":"medical_center"}
      ]
      return {"courses":courses,"exam_endpoint":"/v23/factions/training/{course_id}","completion_endpoint":"/v23/factions/training/{course_id}/submit","authority":"server_scored_and_persisted","practical_sessions":"not_yet_integrated"}
    @app.get("/v27/factions/animation-catalog")
    def animation_catalog():
      return {"animations":ANIMATIONS,"integration":"catalogue_only; animation assets and player-controller bindings are not included yet"}
