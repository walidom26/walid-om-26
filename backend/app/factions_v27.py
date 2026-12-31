"""V27 faction operations expansion: facilities, room access and fleet checkout."""
from __future__ import annotations
import time, secrets, math
from datetime import datetime, timezone
from sqlalchemy import Table, Column, Integer, String, ForeignKey, select, insert, update, and_, or_, text, func
from pydantic import BaseModel, Field
from fastapi import Depends, HTTPException
from app.faction_service_points_v41 import install_service_point_tables, award_task_points
from app.faction_progression_v41 import RANKS as CANONICAL_FACTION_RANKS

FACILITIES = {
 "police":{"name":"مجمّع قيادة الشرطة","site":"الحي الحكومي","rooms":[
  {"id":"public_lobby","name":"الاستقبال والبلاغات","floor":0,"min_rank":1,"public":True},
  {"id":"patrol_dispatch","name":"مركز توزيع الدوريات","floor":0,"min_rank":2},
  {"id":"police_armory","name":"مستودع تجهيز الشرطة","floor":0,"min_rank":2},
  {"id":"training_yard","name":"ميدان التدريب الشرطي","floor":0,"min_rank":1},
  {"id":"shooting_range","name":"ميدان الرماية والتأهيل","floor":0,"min_rank":2},
  {"id":"custody_office","name":"مكتب التوقيف والإجراءات","floor":1,"min_rank":4},
  {"id":"fleet_garage","name":"مرآب دوريات الشرطة","floor":0,"min_rank":1,"requires_duty":False},
  {"id":"traffic_office","name":"إدارة المرور","floor":1,"min_rank":3},
  {"id":"investigation_lab","name":"مختبر الأدلة والتحقيق","floor":1,"min_rank":5,"unit":"investigations","require_exact_unit":True},
  {"id":"operations_command","name":"غرفة العمليات المركزية","floor":2,"min_rank":7},
  {"id":"swat_briefing","name":"غرفة إحاطة SWAT","floor":2,"min_rank":7,"unit":"swat","require_exact_unit":True},
  {"id":"secure_evidence","name":"مستودع الأدلة المؤمّن","floor":1,"min_rank":5,"unit":"investigations","require_exact_unit":True},
  {"id":"chief_office","name":"مكتب قائد الشرطة","floor":3,"min_rank":12}]},
 "army":{"name":"القاعدة العسكرية الرئيسية","site":"القطاع العسكري شمال المدينة","rooms":[
  {"id":"gate","name":"بوابة التفتيش","floor":0,"min_rank":1,"public":True},
  {"id":"barracks","name":"الثكنات","floor":0,"min_rank":1},
  {"id":"training_yard","name":"ميدان التدريب","floor":0,"min_rank":1},
  {"id":"base_hall","name":"ممر الخدمات العسكري","floor":1,"min_rank":1},
  {"id":"command_hall","name":"ممر القيادة العسكرية","floor":2,"min_rank":1},
  {"id":"logistics_depot","name":"مستودع الإمداد","floor":1,"min_rank":2,"unit":"logistics","require_exact_unit":True},
  {"id":"operations_center","name":"مركز العمليات","floor":1,"min_rank":4,"unit":"operations","require_exact_unit":True},
  {"id":"armory","name":"مستودع التجهيزات","floor":1,"min_rank":1},
  {"id":"vehicle_motorpool","name":"مرآب الآليات","floor":0,"min_rank":2,"requires_duty":False},
  {"id":"commander_hq","name":"قيادة القاعدة","floor":2,"min_rank":11}]},
 "republican_guard":{"name":"مقر قيادة الحرس الجمهوري","site":"الحي الحكومي – المنطقة المحمية","rooms":[
  {"id":"reception","name":"الاستقبال الأمني","floor":0,"min_rank":1,"public":True},
  {"id":"motorcade_garage","name":"مرآب المواكب","floor":0,"min_rank":2,"requires_duty":False},
  {"id":"protection_office","name":"مكتب الحماية الشخصية","floor":1,"min_rank":3,"unit":"personal_protection","require_exact_unit":True},
  {"id":"convoy_ops","name":"تنسيق المواكب","floor":1,"min_rank":4,"unit":"convoy","require_exact_unit":True},
  {"id":"ceremonial_hall","name":"قاعة المراسم","floor":2,"min_rank":10},
  {"id":"commander_suite","name":"مكتب قائد الحرس","floor":2,"min_rank":14},
  {"id":"service_hall","name":"ممر الخدمات والحراسة","floor":1,"min_rank":1},
  {"id":"upper_hall","name":"الممر العلوي","floor":2,"min_rank":1},
  {"id":"guard_records","name":"سجل الخدمة والانضباط","floor":1,"min_rank":1},
  {"id":"civilian_cell","name":"الحجز المدني","floor":0,"min_rank":5,"unit":"operations","require_exact_unit":True},
  {"id":"government_cell","name":"الحجز الحكومي","floor":0,"min_rank":9,"unit":"operations","require_exact_unit":True}]},
 "ems":{"name":"المستشفى المركزي ومركز الإسعاف","site":"وسط المدينة – المنطقة الطبية","rooms":[
  {"id":"reception","name":"الاستقبال والفرز","floor":1,"min_rank":1,"public":True},
  {"id":"triage","name":"فرز الحالات","floor":1,"min_rank":1,"public":True},
  {"id":"first_aid","name":"الإسعاف الأولي","floor":1,"min_rank":3},
  {"id":"treatment","name":"غرف العلاج","floor":1,"min_rank":3},
  {"id":"emergency","name":"الإنعاش والطوارئ","floor":1,"min_rank":6,"unit":"emergency","require_exact_unit":True},
  {"id":"patient_ward","name":"جناح المرضى","floor":2,"min_rank":1,"public":True},
  {"id":"medical_records","name":"السجلات الطبية","floor":2,"min_rank":6},
  {"id":"medical_director","name":"مكتب المدير الطبي","floor":2,"min_rank":9},
  {"id":"ambulance_bay","name":"مرآب سيارات الإسعاف","floor":0,"min_rank":3,"requires_duty":False},
  {"id":"medical_supply_store","name":"مخزن المستلزمات الطبية","floor":0,"min_rank":1},
  {"id":"pharmacy","name":"صيدلية الموظفين الطبية","floor":1,"min_rank":5}]},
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
 "fire_engine":("ems",6,"emergency","ems_advanced","شاحنة إطفاء وإنقاذ"),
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
    class CheckoutRequest(BaseModel): model_id:str=Field(min_length=3,max_length=48)
    class LeaseReturnRequest(BaseModel): lease_token:str=Field(min_length=32,max_length=64)
    class RankUpdate(BaseModel): account_id:int=Field(gt=0); rank:int=Field(ge=1,le=14)
    class UnitUpdate(BaseModel): account_id:int=Field(gt=0); unit_id:str=Field(min_length=2,max_length=40)
    class MemberDismiss(BaseModel): account_id:int=Field(gt=0); reason:str=Field(min_length=5,max_length=300)
    class TaskClaim(BaseModel): task_id:int=Field(gt=0)
    class TaskComplete(BaseModel): task_id:int=Field(gt=0); report:str=Field(min_length=5,max_length=500)
    class TaskReview(BaseModel): task_id:int=Field(gt=0); decision:str=Field(pattern="^(approve|reject)$"); reason:str=Field(min_length=5,max_length=300)
    class RoomAccessCheck(BaseModel): faction_id:str=Field(min_length=2,max_length=32); room_id:str=Field(min_length=2,max_length=48)
    globals()["CheckoutRequest"] = CheckoutRequest
    globals()["LeaseReturnRequest"] = LeaseReturnRequest
    globals()["RankUpdate"] = RankUpdate
    globals()["UnitUpdate"] = UnitUpdate
    globals()["MemberDismiss"] = MemberDismiss
    globals()["TaskClaim"] = TaskClaim
    globals()["TaskComplete"] = TaskComplete
    globals()["TaskReview"] = TaskReview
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
    # These world-space approach points mirror the authoritative civic landmarks
    # in scripts/world_expansion.gd. Interior service requests are only accepted
    # while the authenticated live-world pose is still inside the matching site.
    # The client places generated interiors on separate local Y layers; the
    # gateway keeps the exterior world pose server-owned and therefore suitable
    # for this proximity check.
    faction_hq_approaches = {
      "police": ((-2800.0, 2800.0), 80.0),
      "army": ((-2800.0, -2800.0), 180.0),
      "republican_guard": ((2750.0, -4075.0), 150.0),
      "ems": ((90.0, -1362.0), 190.0),
    }
    faction_interior_ids = {
      "police": {"police_hq"},
      "army": {"army_hq"},
      "republican_guard": {"republican_guard_hq"},
      "ems": {"ems_hospital"},
    }

    def actor_near_faction_hq(account, faction_id):
      approach = faction_hq_approaches.get(faction_id)
      world = globals().get("live_world")
      if approach is None or world is None:
        return False
      session = world.by_account.get(account.id)
      if not session:
        return False
      active_room, ws = session
      account_server_id = str(getattr(account, "server_id", "main") or "main")
      if str(active_room).split(":", 1)[0] != account_server_id:
        return False
      entry = world.rooms.get(active_room, {}).get(account.id)
      if not entry or entry.get("ws") is not ws:
        return False
      # Once a server-authorized shared interior has been entered, permit the
      # same faction's elevator/service checks without pretending the local
      # interior coordinates are still exterior city coordinates.
      if str(entry.get("interior_id") or "") in faction_interior_ids.get(faction_id, set()):
        return True
      state = entry.get("state")
      if not isinstance(state, dict):
        return False
      try:
        x = float(state.get("x"))
        z = float(state.get("z"))
      except (TypeError, ValueError, OverflowError):
        return False
      if not math.isfinite(x) or not math.isfinite(z):
        return False
      (center_x, center_z), radius = approach
      return (x - center_x) ** 2 + (z - center_z) ** 2 <= radius ** 2

    def has_course(db,aid,cid):
      return bool(db.scalar(select(V23FactionTraining.id).where(V23FactionTraining.account_id==aid,V23FactionTraining.course_id==cid,V23FactionTraining.passed==True)))
    # Legacy stored rank 12 is public rank 11; all official factions share this leadership threshold.
    management_rank={"police":12,"army":12,"republican_guard":12,"ems":12,"government":8,"mechanic":4,"taxi":4,"media":5}
    allowed_units={"police":{"general","patrol","traffic","investigations","fto","swat","ufs"},"army":{"general","infantry","training","base_security","logistics","operations"},"republican_guard":{"general","personal_protection","government_protection","convoy","ceremonial","operations","heavy_vehicles"},"ems":{"general","ambulance","emergency","triage","medical_center","transport"},"mechanic":{"general","repair","towing","diagnostics"},"taxi":{"general","dispatch","driver"},"media":{"general","reporting","broadcast","editing"},"government":{"general","civil_registry","prosecution","judiciary"}}
    # Core factions use a shared 12-step, rank-stage task sequence.
    # Repeating a task type is allowed only at its designated sequence position.
    TASKS = {
      "police":[("patrol","دورية ميدانية","نفّذ دورية موثقة في الحي المحدد.","general",1),("traffic","تنظيم المرور","نظّم حركة المرور وسجّل إجراءً مؤكداً.","general",1),("investigation","متابعة بلاغ","تابع بلاغاً مفتوحاً ووثّق الإفادات.","general",1),("checkpoint","نقطة تفتيش","نفّذ نقطة تفتيش وفق تعليمات القيادة.","patrol",4)],
      "army":[("perimeter","حراسة المحيط","نفّذ جولة حراسة موثقة حول القاعدة.","general",1),("logistics","جولة إمداد","تحقق من الإمدادات وسجّل النواقص.","general",1),("training","تدريب الوحدة","أكمل تدريباً عملياً معتمداً.","general",1),("convoy","مرافقة إمداد","رافق قافلة إمداد إلى وجهتها.","logistics",2)],
      "republican_guard":[("facility_guard","حماية منشأة","نفّذ جولة حماية وسجّل نقاط التأمين.","general",1),("route_security","تأمين المسار","افحص مسار الموكب ونقاطه المحددة.","general",1),("ceremonial","مهمة بروتوكول","نفّذ واجباً بروتوكولياً موثقاً.","general",1),("convoy_escort","مرافقة موكب","رافق موكباً رسمياً وفق خطة الحماية.","convoy",4)],
      "ems":[("emergency_shift","استجابة طوارئ","استجب لنداء إسعاف وسجّل نتيجة الحالة.","general",1),("triage","فرز طبي","نفّذ فرزاً طبياً وسجّل الأولوية.","general",1),("patient_transport","نقل مريض","انقل مريضاً إلى المنشأة المناسبة بأمان.","general",1),("medical_supply","تجهيز طبي","جهّز حقيبة الإسعاف وسجّل النواقص.","ambulance",2)],
      "government":[("case_review","مراجعة ملف","راجع ملف قضية وتحقق من المستندات.","prosecution",2),("citizen_service","خدمة مواطن","أنجز معاملة مواطن وفق الإجراءات.","civil_registry",1)],
      "mechanic":[("roadside_repair","مساعدة طريق","نفّذ طلب صيانة وسجّل قطع الغيار.","towing",1),("diagnostics","تشخيص مركبة","أكمل فحصاً فنياً وسجّل العطل.","diagnostics",2)],
      "taxi":[("passenger_trip","رحلة عميل","أكمل رحلة عميل بأمان.","driver",1),("dispatch_support","دعم التوزيع","نظّم طلبات النقل وسجّل الرحلات.","dispatch",1)],
      "media":[("field_report","تقرير ميداني","أعد تقريراً ميدانياً موثقاً.","reporting",1),("studio_bulletin","نشرة إعلامية","جهّز مادة للنشرة داخل الاستوديو.","broadcast",2)],
      "gang":[("territory_watch","مراقبة النفوذ","سجّل حالة المنطقة ضمن نظام النفوذ.","gang",1),("crew_coordination","تنسيق الأفراد","نسّق نشاطاً داخلياً موثقاً للعصابة.","gang",2)]
    }
    TASK_SEQUENCES = {
      "police":["دورية ميدانية","تنظيم المرور","متابعة بلاغ","دورية ميدانية","نقطة تفتيش","تنظيم المرور","متابعة بلاغ","نقطة تفتيش","دورية ميدانية","متابعة بلاغ","تنظيم المرور","نقطة تفتيش"],
      "army":["حراسة المحيط","جولة إمداد","تدريب الوحدة","حراسة المحيط","مرافقة إمداد","جولة إمداد","تدريب الوحدة","مرافقة إمداد","حراسة المحيط","تدريب الوحدة","جولة إمداد","مرافقة إمداد"],
      "republican_guard":["حماية منشأة","تأمين المسار","مهمة بروتوكول","حماية منشأة","مرافقة موكب","تأمين المسار","مهمة بروتوكول","مرافقة موكب","حماية منشأة","مهمة بروتوكول","تأمين المسار","مرافقة موكب"],
      "ems":["استجابة طوارئ","فرز طبي","نقل مريض","استجابة طوارئ","تجهيز طبي","فرز طبي","نقل مريض","تجهيز طبي","استجابة طوارئ","نقل مريض","فرز طبي","تجهيز طبي"]
    }

    TASK_POINT_REWARDS = {
      ("police","دورية ميدانية"):20, ("police","تنظيم المرور"):30, ("police","متابعة بلاغ"):40, ("police","نقطة تفتيش"):35,
      ("army","حراسة المحيط"):20, ("army","جولة إمداد"):30, ("army","تدريب الوحدة"):25, ("army","مرافقة إمداد"):35,
      ("republican_guard","حماية منشأة"):25, ("republican_guard","تأمين المسار"):30, ("republican_guard","مهمة بروتوكول"):30, ("republican_guard","مرافقة موكب"):35,
      ("ems","استجابة طوارئ"):30, ("ems","فرز طبي"):25, ("ems","نقل مريض"):30, ("ems","تجهيز طبي"):25,
    }

    # A task report is accepted only when a real server-side faction action was recorded
    # after the task was claimed. Client text alone is never proof of completion.
    TASK_EVIDENCE_RULES = {
      ("police","دورية ميدانية"): (("police.report","police.checkpoint"), "سجّل بلاغاً ميدانياً أو نفّذ نقطة تفتيش عبر نظام الشرطة"),
      ("police","تنظيم المرور"): (("police.traffic_control",), "نفّذ إيقافاً مرورياً للاعب قريب عبر نظام الشرطة"),
      ("police","متابعة بلاغ"): (("police.case_followup","police.investigate","police.evidence"), "تابع بلاغ لاعب قريب وسجّل تحديثه عبر نظام الشرطة"),
      ("police","نقطة تفتيش"): (("police.checkpoint",), "سجّل نقطة تفتيش من نظام الشرطة"),
      ("army","حراسة المحيط"): (("army.mission.base_security",), "أكمل عملية تأمين القاعدة من نظام عمليات الجيش"),
      ("army","جولة إمداد"): (("army.mission.logistics",), "سجّل عملية إمداد عسكرية"),
      ("army","تدريب الوحدة"): (("army.mission.training_exercise",), "أكمل تمرين الوحدة المعتمد"),
      ("army","مرافقة إمداد"): (("army.mission.logistics",), "أكمل عملية قافلة الإمداد"),
      ("republican_guard","حماية منشأة"): (("guard.mission.building_guard",), "سجّل مهمة حماية منشأة من نظام الحرس"),
      ("republican_guard","تأمين المسار"): (("guard.mission.checkpoint",), "سجّل فحص نقطة على مسار الحماية"),
      ("republican_guard","مهمة بروتوكول"): (("guard.mission.checkpoint",), "سجّل نقطة استقبال وتأمين ضمن الواجب البروتوكولي"),
      ("republican_guard","مرافقة موكب"): (("guard.mission.convoy","guard.mission.escort"), "سجّل مهمة مرافقة موكب"),
      ("ems","استجابة طوارئ"): (("ems.patient_intake","ems.treat","ems.revive","ems.transport"), "استقبل بلاغاً طبياً أو نفّذ علاجاً أو إنعاشاً أو نقلاً إسعافياً"),
      ("ems","فرز طبي"): (("ems.patient_intake",), "سجّل استقبال وفرز مريض"),
      ("ems","نقل مريض"): (("ems.transport",), "سجّل تسليم مريض عبر نظام نقل الإسعاف"),
      ("ems","تجهيز طبي"): (("ems.medical_supply_issue",), "استلم حقيبة الإسعاف من مخزن المستشفى"),
    }

    TASK_EVIDENCE_UI_ACTIONS = {
      ("police","دورية ميدانية"): ("report",False),
      ("police","تنظيم المرور"): ("traffic_control",True),
      ("police","متابعة بلاغ"): ("case_followup",True),
      ("police","نقطة تفتيش"): ("checkpoint",True),
      ("army","حراسة المحيط"): ("base_security",False),
      ("army","جولة إمداد"): ("logistics",False),
      ("army","تدريب الوحدة"): ("training_exercise",False),
      ("army","مرافقة إمداد"): ("logistics",False),
      ("republican_guard","حماية منشأة"): ("building_guard",False),
      ("republican_guard","تأمين المسار"): ("checkpoint",False),
      ("republican_guard","مهمة بروتوكول"): ("checkpoint",False),
      ("republican_guard","مرافقة موكب"): ("convoy",True),
      ("ems","استجابة طوارئ"): ("patient_intake",True),
      ("ems","فرز طبي"): ("patient_intake",True),
      ("ems","نقل مريض"): ("transport",True),
      ("ems","تجهيز طبي"): ("medical_supply_issue",False),
    }

    def task_evidence(db, account_id, faction_id, title, claimed_at):
      rule=TASK_EVIDENCE_RULES.get((faction_id,title))
      if not rule:
        return {"required":False,"verified":True,"label":"لا يتطلب هذا النوع حدثاً إضافياً"}
      action_keys,label=rule
      claimed_value=int(claimed_at or 0)
      claimed_seconds=claimed_value/1000.0 if claimed_value>10_000_000_000 else float(claimed_value)
      claimed_time=datetime.fromtimestamp(claimed_seconds,timezone.utc)
      evidence=db.scalar(select(FactionActionLog.id).where(
        FactionActionLog.account_id==account_id,
        FactionActionLog.faction_id==faction_id,
        FactionActionLog.action_key.in_(action_keys),
        FactionActionLog.created_at>=claimed_time,
      ).order_by(FactionActionLog.id.desc()).limit(1))
      return {"required":True,"verified":evidence is not None,"label":label,"record_id":int(evidence) if evidence else None}

    def task_sequence_state(db, account_id, faction_id, legacy_rank):
      sequence=TASK_SEQUENCES.get(faction_id,[])
      rank_number=max(0,min(13,int(legacy_rank or 1)-1))
      if not sequence:
        return {"rank_number":rank_number,"completed":0,"required_next":None,"sequence_length":0}
      completed=int(db.scalar(select(func.count()).select_from(service_point_ledger).where(
        service_point_ledger.c.account_id==account_id,
        service_point_ledger.c.faction_id==faction_id,
        service_point_ledger.c.rank_number==rank_number,
        service_point_ledger.c.source.in_({"V103:" + title for title in sequence}),
      )) or 0)
      return {"rank_number":rank_number,"completed":completed,
        "required_next":sequence[completed] if completed<len(sequence) else None,
        "sequence_length":len(sequence)}

    def seed_tasks(db,faction_id):
      # Keep an open instance per template so one player's claim cannot block
      # another player's next required step.
      now=int(time.time())
      for key,title,desc,unit,min_rank in TASKS.get(faction_id,[]):
        exists=db.execute(select(faction_tasks.c.id).where(
          faction_tasks.c.faction_id==faction_id,
          faction_tasks.c.title==title,
          faction_tasks.c.status=="open",
        ).limit(1)).first()
        if not exists:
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
      # Public rooms do not require membership, but still require a verified
      # physical approach. Protected rooms first reject another faction.
      if room.get("public",False):
        if data.faction_id in faction_hq_approaches and not actor_near_faction_hq(account,data.faction_id):
          return {"allowed":False,"faction_id":data.faction_id,"room_id":data.room_id,"reason":"outside_facility"}
        return {"allowed":True,"faction_id":data.faction_id,"room_id":data.room_id,"reason":"public_access"}
      actor=task_actor(account,db)
      if not actor or actor["faction_id"]!=data.faction_id:
        return {"allowed":False,"faction_id":data.faction_id,"room_id":data.room_id,"reason":"wrong_faction"}
      if data.faction_id in faction_hq_approaches and not actor_near_faction_hq(account,data.faction_id):
        return {"allowed":False,"faction_id":data.faction_id,"room_id":data.room_id,"reason":"outside_facility"}
      if room.get("requires_duty",True) and not actor["on_duty"]:
        return {"allowed":False,"faction_id":data.faction_id,"room_id":data.room_id,"reason":"off_duty"}
      if int(actor["rank"]) < int(room.get("min_rank",1)):
        return {"allowed":False,"faction_id":data.faction_id,"room_id":data.room_id,"reason":"rank_too_low"}
      required_unit=room.get("unit")
      if required_unit:
        if room.get("require_exact_unit",False):
          unit_matches = actor["unit_id"] == required_unit
        else:
          unit_matches = actor["unit_id"] in (required_unit,"general")
        if not unit_matches:
          return {"allowed":False,"faction_id":data.faction_id,"room_id":data.room_id,"reason":"wrong_unit"}
      return {"allowed":True,"faction_id":data.faction_id,"room_id":data.room_id,"reason":"authorized"}

    # Reuse the exact same faction/rank/unit/duty/proximity authority when a
    # world-interior transition is requested. This keeps HTTP room checks and
    # world-instance transitions on one permission source.
    ns["v27_room_access_authority"] = lambda account, faction_id, room_id, db: faction_room_access(
      RoomAccessCheck(faction_id=faction_id, room_id=room_id), account=account, db=db
    )
    ns["v27_actor_near_faction_hq"] = actor_near_faction_hq

    @app.patch("/v27/factions/members/rank")
    def faction_rank_update(data:RankUpdate,account=Depends(current_account),db=Depends(db_dep)):
      actor=get_member(account,db)
      # V42 is the sole command authority for the four official factions. The
      # legacy arbitrary-rank setter bypasses V42's one-step promotion limits,
      # mandatory reason, server-scoped audit and reprimand/expulsion policy.
      if actor and actor.faction_id in {"police","army","republican_guard","ems"}:
        raise HTTPException(410,"إدارة رتب الفصائل الرسمية انتقلت إلى نظام القيادة V42")
      actor=require_command(account,db); target=db.get(FactionMembership,data.account_id)
      target_account=db.get(Account,data.account_id)
      if (not target or target.faction_id!=actor.faction_id or not target_account
          or target_account.server_id!=account.server_id):
        raise HTTPException(404,"العضو المستهدف ليس من فصيلك في هذا السيرفر")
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
      target_account=db.get(Account,data.account_id)
      # Account IDs are global, but faction memberships are not sufficient proof
      # that the target belongs to the commander's active game server.
      if (not target or target.faction_id!=actor.faction_id or not target_account
          or target_account.server_id!=account.server_id):
        raise HTTPException(404,"العضو المستهدف ليس من فصيلك في هذا السيرفر")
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
      target_account=db.get(Account,data.account_id)
      if (not target or target.faction_id!=actor.faction_id or not target_account
          or target_account.server_id!=account.server_id):
        raise HTTPException(404,"العضو المستهدف ليس من فصيلك في هذا السيرفر")
      if target.account_id==account.id or target.rank>=actor.rank:
        raise HTTPException(403,"لا يمكنك فصل نفسك أو عضواً برتبة مساوية أو أعلى")
      if target.on_duty:
        raise HTTPException(409,"يجب أن ينهي العضو دوامه قبل تنفيذ قرار الفصل")
      active_lease=db.scalar(select(FactionVehicleLease).where(FactionVehicleLease.account_id==target.account_id,FactionVehicleLease.active==True,FactionVehicleLease.expires_at>int(time.time())))
      if active_lease:
        raise HTTPException(409,"يجب إعادة مركبة الفصيل قبل فصل العضو")
      old_rank=target.rank
      pending=db.execute(update(faction_tasks).where(faction_tasks.c.faction_id==actor.faction_id,faction_tasks.c.assigned_account_id==target.account_id,faction_tasks.c.status=="claimed").values(status="open",assigned_account_id=None,claimed_at=None))
      unit=db.get(FactionMemberUnit,target.account_id)
      if unit: db.delete(unit)
      db.add(V23FactionRecord(faction_id=actor.faction_id,actor_account_id=account.id,target_account_id=target.account_id,action_key="command.dismiss",details=f"rank={old_rank};reason={data.reason};released_tasks={pending.rowcount or 0}",status="completed"))
      db.delete(target)
      db.commit()
      return {"success":True,"account_id":data.account_id,"faction_id":actor.faction_id,"released_tasks":pending.rowcount or 0}

    @app.post("/v27/factions/tasks/review")
    def faction_task_review(data:TaskReview,account=Depends(current_account),db=Depends(db_dep)):
      reviewer=task_actor(account,db)
      if not reviewer or reviewer["faction_id"]=="gang": raise HTTPException(403,"مراجعة مهام الفصائل الرسمية فقط")
      if not reviewer["on_duty"]: raise HTTPException(403,"يجب أن يكون المراجع على رأس العمل")
      required_rank=max(1,management_rank.get(reviewer["faction_id"],12))
      if reviewer["rank"]<required_rank: raise HTTPException(403,"مراجعة المهام تتطلب رتبة قيادية مخولة")
      row=db.execute(select(faction_tasks).where(faction_tasks.c.id==data.task_id).with_for_update()).mappings().first()
      if not row or row["faction_id"]!=reviewer["faction_id"]: raise HTTPException(404,"المهمة غير موجودة في فصيلك")
      if row["status"]!="pending_review" or not row["assigned_account_id"]: raise HTTPException(409,"لا يوجد تقرير ينتظر المراجعة")
      if row["assigned_account_id"]==account.id: raise HTTPException(403,"لا يمكنك مراجعة تقرير المهمة الذي أرسلته بنفسك")
      submitter_account=db.get(Account,row["assigned_account_id"])
      submitter=get_member(type("TaskReviewAccount",(),{"id":row["assigned_account_id"]})(),db)
      if (not submitter_account or submitter_account.server_id!=account.server_id
          or (data.decision=="approve" and (not submitter or submitter.faction_id!=reviewer["faction_id"]))):
        raise HTTPException(409,"صاحب التقرير لم يعد عضواً صالحاً في فصيلك وسيرفرك؛ يمكن رفض التقرير لإعادة المهمة")
      submitted=db.scalar(select(V23FactionRecord).where(
        V23FactionRecord.faction_id==reviewer["faction_id"],
        V23FactionRecord.actor_account_id==row["assigned_account_id"],
        V23FactionRecord.action_key=="task.complete",
        V23FactionRecord.details.like(f"task={data.task_id};%"),
        V23FactionRecord.status=="pending_review",
      ).order_by(V23FactionRecord.id.desc()).limit(1))
      if submitted is None: raise HTTPException(409,"تقرير المهمة غير موجود في سجل التدقيق")
      now=int(time.time())
      if data.decision=="approve":
        updated=db.execute(update(faction_tasks).where(faction_tasks.c.id==data.task_id,faction_tasks.c.status=="pending_review").values(status="completed",assigned_account_id=row["assigned_account_id"],completed_at=now))
        if updated.rowcount!=1: raise HTTPException(409,"سبق أن عولج تقرير المهمة")
        submitted.status="approved"
        try: completed_rank=int(submitted.details.split(";rank=",1)[1].split(";",1)[0])
        except (IndexError,ValueError): raise HTTPException(409,"سجل المهمة لا يحتوي على رتبة إتمام موثقة")
        awarded_points=award_task_points(db,service_point_balances,service_point_ledger,
          row["assigned_account_id"],reviewer["faction_id"],data.task_id,
          TASK_POINT_REWARDS.get((reviewer["faction_id"],row["title"]),0),
          "V103:"+row["title"],rank_number=max(0,min(13,completed_rank-1)))
        if awarded_points and reviewer["faction_id"]=="police":
          legacy_balance_model=globals().get("V23PolicePointBalance")
          legacy_ledger_model=globals().get("V23PolicePointLedger")
          if legacy_balance_model and legacy_ledger_model and db.scalar(select(legacy_ledger_model.id).where(legacy_ledger_model.task_id==data.task_id)) is None:
            legacy_balance=db.scalar(select(legacy_balance_model).where(legacy_balance_model.account_id==row["assigned_account_id"]).with_for_update())
            if legacy_balance is None:
              legacy_balance=legacy_balance_model(account_id=row["assigned_account_id"],points=0); db.add(legacy_balance); db.flush()
            legacy_balance.points+=awarded_points; legacy_balance.updated_at=datetime.now(timezone.utc)
            db.add(legacy_ledger_model(account_id=row["assigned_account_id"],task_id=data.task_id,points=awarded_points,source=row["title"]))
      else:
        updated=db.execute(update(faction_tasks).where(faction_tasks.c.id==data.task_id,faction_tasks.c.status=="pending_review").values(status="open",assigned_account_id=None,claimed_at=None,completed_at=None))
        if updated.rowcount!=1: raise HTTPException(409,"سبق أن عولج تقرير المهمة")
        submitted.status="rejected"
        awarded_points=0
      db.add(V23FactionRecord(faction_id=reviewer["faction_id"],actor_account_id=account.id,target_account_id=row["assigned_account_id"],
        action_key="task.review",details=f"task={data.task_id};decision={data.decision};reason={data.reason.strip()};points={awarded_points}",status=data.decision))
      db.commit()
      return {"success":True,"task_id":data.task_id,"decision":data.decision,"status":"completed" if data.decision=="approve" else "open","points_awarded":awarded_points,"reviewed_by":account.id}

    @app.get("/v27/factions/tasks")
    def faction_task_board(account=Depends(current_account),db=Depends(db_dep)):
      actor=task_actor(account,db)
      if not actor: raise HTTPException(403,"عضوية فصيل أو عصابة مطلوبة")
      seed_tasks(db,actor["faction_id"])
      sequence=task_sequence_state(db,account.id,actor["faction_id"],actor["rank"])
      db.commit()
      unit_id=actor["unit_id"]
      review_rank=max(1,management_rank.get(actor["faction_id"],12)) if actor["faction_id"]!="gang" else 99
      visible_statuses=["open","claimed","pending_review"]
      server_accounts=select(Account.id).where(Account.server_id==account.server_id)
      rows=db.execute(select(faction_tasks).where(
        faction_tasks.c.faction_id==actor["faction_id"],
        faction_tasks.c.status.in_(visible_statuses),
        or_(faction_tasks.c.status!="pending_review",
            faction_tasks.c.assigned_account_id==account.id,
            and_(actor["rank"]>=review_rank,faction_tasks.c.assigned_account_id.in_(server_accounts)))
      ).order_by(faction_tasks.c.id.asc()).limit(50)).mappings().all()
      active_task=db.execute(select(faction_tasks.c.id).where(faction_tasks.c.faction_id==actor["faction_id"],faction_tasks.c.status.in_(["claimed","pending_review"]),faction_tasks.c.assigned_account_id==account.id).limit(1)).first()
      has_active_task=active_task is not None
      tasks=[]
      for r in rows:
        unit_ok=(r["unit_id"] in ("general","gang") or unit_id==r["unit_id"] or unit_id=="general" and r["unit_id"] in ("patrol","driver","ambulance"))
        assigned=bool(r["assigned_account_id"]==account.id)
        next_in_order=bool(sequence["sequence_length"]==0 or (sequence["required_next"] and r["title"]==sequence["required_next"]))
        review_report=""
        review_submitted_by=None
        if r["status"]=="pending_review" and actor["rank"]>=review_rank:
          review_record=db.scalar(select(V23FactionRecord).where(
            V23FactionRecord.faction_id==actor["faction_id"],
            V23FactionRecord.actor_account_id==r["assigned_account_id"],
            V23FactionRecord.action_key=="task.complete",
            V23FactionRecord.details.like(f"task={r['id']};%"),
            V23FactionRecord.status=="pending_review",
          ).order_by(V23FactionRecord.id.desc()).limit(1))
          if review_record:
            review_submitted_by=review_record.actor_account_id
            review_report=review_record.details.split(";report=",1)[1] if ";report=" in review_record.details else ""
        evidence=task_evidence(db,account.id,actor["faction_id"],r["title"],r["claimed_at"]) if r["status"] in ("claimed","pending_review") and assigned else TASK_EVIDENCE_RULES.get((actor["faction_id"],r["title"]))
        evidence_label=evidence["label"] if isinstance(evidence,dict) else evidence[1] if evidence else "لا يتطلب حدثاً إضافياً"
        tasks.append({**dict(r),"review_available":bool(r["status"]=="pending_review" and actor["rank"]>=review_rank and actor["on_duty"]),
          "evidence_required":bool(evidence["required"] if isinstance(evidence,dict) else evidence is not None),
          "evidence_verified":bool(evidence["verified"] if isinstance(evidence,dict) else False),
          "evidence_label":evidence_label,
          "evidence_action":TASK_EVIDENCE_UI_ACTIONS.get((actor["faction_id"],r["title"]),("",False))[0],
          "evidence_target_required":TASK_EVIDENCE_UI_ACTIONS.get((actor["faction_id"],r["title"]),("",False))[1],
          "review_report":review_report,"review_submitted_by":review_submitted_by,"assigned_to_me":assigned,
          "sequence_required":bool(sequence["sequence_length"]>0 and next_in_order),
          "sequence_number":sequence["completed"]+1 if sequence["sequence_length"]>0 and next_in_order else None,
          "points_reward":TASK_POINT_REWARDS.get((actor["faction_id"],r["title"]),0),
          "available":bool(actor["on_duty"] and actor["rank"]>=r["min_rank"] and unit_ok and next_in_order and (assigned or (r["status"]=="open" and not has_active_task)))})
      return {"faction_id":actor["faction_id"],"on_duty":actor["on_duty"],"task_path_version":"V104","evidence_policy":"server_action_after_claim",
        "task_sequence":{"rank_number":sequence["rank_number"],"completed":sequence["completed"],
          "total":sequence["sequence_length"],"next_task":sequence["required_next"],
          "ordered":sequence["sequence_length"]>0},"tasks":tasks}

    @app.post("/v27/factions/tasks/claim")
    def faction_task_claim(data:TaskClaim,account=Depends(current_account),db=Depends(db_dep)):
      actor=task_actor(account,db)
      if not actor or not actor["on_duty"]: raise HTTPException(403,"يجب أن تكون عضواً وعلى رأس العمل")
      # Serialize claims per account so simultaneous requests cannot reserve two tasks.
      db.execute(select(Account.id).where(Account.id==account.id).with_for_update()).first()
      row=db.execute(select(faction_tasks).where(faction_tasks.c.id==data.task_id).with_for_update()).mappings().first()
      if not row or row["faction_id"]!=actor["faction_id"]: raise HTTPException(404,"المهمة غير موجودة في فصيلك")
      unit_id=actor["unit_id"]
      unit_ok=row["unit_id"] in ("general","gang") or unit_id==row["unit_id"] or unit_id=="general" and row["unit_id"] in ("patrol","driver","ambulance")
      sequence=task_sequence_state(db,account.id,actor["faction_id"],actor["rank"])
      if sequence["sequence_length"]>0 and row["title"]!=sequence["required_next"]:
        raise HTTPException(409,detail={"code":"faction_task_out_of_order","message":"هذه ليست المهمة التالية في مسار فصيلك","required_next":sequence["required_next"],"completed":sequence["completed"],"sequence_total":sequence["sequence_length"]})
      active_task=db.execute(select(faction_tasks.c.id).where(faction_tasks.c.faction_id==actor["faction_id"],faction_tasks.c.status.in_(["claimed","pending_review"]),faction_tasks.c.assigned_account_id==account.id).limit(1)).first()
      if active_task: raise HTTPException(409,"أكمل مهمتك الحالية أولاً قبل استلام مهمة أخرى")
      if actor["rank"]<row["min_rank"] or not unit_ok: raise HTTPException(403,"رتبتك أو وحدتك لا تسمح بهذه المهمة")
      result=db.execute(update(faction_tasks).where(faction_tasks.c.id==data.task_id,faction_tasks.c.status=="open").values(status="claimed",assigned_account_id=account.id,claimed_at=int(time.time()*1000)))
      if result.rowcount!=1: raise HTTPException(409,"المهمة استلمها لاعب آخر أو لم تعد متاحة")
      db.add(V23FactionRecord(faction_id=actor["faction_id"],actor_account_id=account.id,target_account_id=None,action_key="task.claim",details=f"task={data.task_id}",status="active"))
      db.commit(); return {"success":True,"task_id":data.task_id,"status":"claimed"}

    @app.post("/v27/factions/tasks/complete")
    def faction_task_complete(data:TaskComplete,account=Depends(current_account),db=Depends(db_dep)):
      actor=task_actor(account,db)
      if not actor or not actor["on_duty"]: raise HTTPException(403,"يجب أن تكون على رأس العمل لإتمام المهمة")
      row=db.execute(select(faction_tasks).where(faction_tasks.c.id==data.task_id).with_for_update()).mappings().first()
      if not row or row["faction_id"]!=actor["faction_id"]: raise HTTPException(404,"المهمة غير موجودة في فصيلك")
      if row["status"]!="claimed" or row["assigned_account_id"]!=account.id: raise HTTPException(403,"هذه المهمة ليست مسندة إليك")
      sequence=task_sequence_state(db,account.id,actor["faction_id"],actor["rank"])
      if sequence["sequence_length"]>0 and row["title"]!=sequence["required_next"]:
        raise HTTPException(409,detail={"code":"faction_task_out_of_order","message":"ترتيب المهام تغيّر؛ أنجز المهمة المطلوبة أولاً","required_next":sequence["required_next"]})
      evidence=task_evidence(db,account.id,actor["faction_id"],row["title"],row["claimed_at"])
      if evidence["required"] and not evidence["verified"]:
        raise HTTPException(409,detail={"code":"faction_task_evidence_missing","message":"لا يمكن إرسال المهمة دون تنفيذ حدثها الفعلي داخل نظام الفصيل","required_action":evidence["label"]})
      now=int(time.time())
      review_required=actor["faction_id"] in ("police","army","republican_guard","ems")
      final_status="pending_review" if review_required else "completed"
      completed=db.execute(update(faction_tasks).where(faction_tasks.c.id==data.task_id,faction_tasks.c.status=="claimed",faction_tasks.c.assigned_account_id==account.id).values(status=final_status,completed_at=now))
      if completed.rowcount!=1: raise HTTPException(409,"تعذر إرسال المهمة للمراجعة؛ تغيّرت حالتها أو أُغلقت بالفعل")
      db.add(V23FactionRecord(faction_id=actor["faction_id"],actor_account_id=account.id,target_account_id=None,action_key="task.complete",details=f"task={data.task_id};rank={actor['rank']};report={data.report}",status="pending_review" if review_required else "completed"))
      awarded_points=0
      if not review_required:
        awarded_points=award_task_points(db,service_point_balances,service_point_ledger,account.id,actor["faction_id"],data.task_id,
          TASK_POINT_REWARDS.get((actor["faction_id"],row["title"]),0),"V103:"+row["title"],
          rank_number=max(0,min(13,int(actor["rank"])-1)))
      sequence_after=task_sequence_state(db,account.id,actor["faction_id"],actor["rank"])
      db.commit(); return {"success":True,"task_id":data.task_id,"status":final_status,"completed_at":now,"report_recorded":True,
        "service_points_awarded":awarded_points,"faction_points_awarded":awarded_points,"review_required":review_required,
        "sequence":{"completed":sequence_after["completed"],"total":sequence_after["sequence_length"],
          "next_task":sequence_after["required_next"],"ordered":sequence_after["sequence_length"]>0}}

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
      lease=db.scalar(select(FactionVehicleLease).where(FactionVehicleLease.account_id==account.id,FactionVehicleLease.lease_token==data.lease_token).with_for_update())
      if not lease: raise HTTPException(404,"عهدة مركبة الفصيل غير موجودة أو انتهت")
      returns=metadata.tables.get("v57_fleet_returns")
      if returns is None: raise HTTPException(503,"Fleet return inspection storage is unavailable")
      prior=db.execute(select(returns).where(returns.c.lease_id==lease.id)).mappings().first()
      if prior:
        return {"success":True,"replayed":True,"model_id":lease.model_id,"returned_at":prior["returned_at"],"fuel_percent":prior["fuel_percent"],"condition":prior["condition"]}
      if not lease.active: raise HTTPException(409,"عهدة المركبة مغلقة دون سجل فحص مباشر")
      from app.v57_faction_fleet import live_vehicle_snapshot
      snapshot=live_vehicle_snapshot(db, metadata, lease)
      now=int(time.time())
      db.execute(insert(returns).values(
        lease_id=lease.id,account_id=account.id,faction_id=lease.faction_id,model_id=lease.model_id,
        fuel_percent=snapshot["fuel_percent"],condition=snapshot["condition"],
        damage_note=snapshot["damage_note"],returned_at=now))
      lease.active=False
      active=db.execute(select(checkouts).where(and_(checkouts.c.account_id==account.id,checkouts.c.returned_at.is_(None))).order_by(checkouts.c.id.desc())).mappings().first()
      if active: db.execute(update(checkouts).where(checkouts.c.id==active["id"]).values(returned_at=now))
      db.add(V23FactionRecord(faction_id=lease.faction_id,actor_account_id=account.id,target_account_id=None,action_key="fleet.return",details=f"{lease.model_id};live_fuel={snapshot['fuel_percent']};health={snapshot['health']}",status="returned"))
      db.commit()
      return {"success":True,"model_id":lease.model_id,"returned_at":now,"fuel_percent":snapshot["fuel_percent"],"condition":snapshot["condition"],"health":snapshot["health"]}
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
        {"id":"ems_first_aid","name":"الإسعاف الأولي والفرز","faction":"ems","unit":"ambulance"},
        {"id":"ems_advanced","name":"تأهيل الطوارئ المتقدم","faction":"ems","unit":"emergency"}
      ]
      return {"courses":courses,"exam_endpoint":"/v23/factions/training/{course_id}","completion_endpoint":"/v23/factions/training/{course_id}/submit","authority":"server_scored_and_persisted","practical_sessions":"not_yet_integrated"}
    @app.get("/v27/factions/animation-catalog")
    def animation_catalog():
      return {"animations":ANIMATIONS,"integration":"catalogue_only; animation assets and player-controller bindings are not included yet"}
