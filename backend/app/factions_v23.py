"""V23 official-faction operations. All sensitive actions are authorized on the server."""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone


def install(app, ns):
    """Register V23 models and routes against the established V22 application namespace."""
    globals().update(ns)
    from app.faction_service_points_v41 import install_service_point_tables, award_task_points
    service_point_balances, service_point_ledger = install_service_point_tables(Base.metadata, engine)
    from sqlalchemy import Boolean, Column, ForeignKey, Integer, String, Text, DateTime, UniqueConstraint, select, or_, inspect, text
    from sqlalchemy.orm import Mapped, mapped_column
    from pydantic import BaseModel, Field
    from fastapi import Depends, HTTPException

    # Explicit capabilities: rank thresholds are stable policy, never client-provided data.
    from app.faction_progression_v41 import RANKS as CANONICAL_RANKS

    definitions = {
        "police": {
            "name": "الشرطة", "units": ["patrol", "traffic", "investigations", "fto", "swat", "ufs"],
            "ranks": list(CANONICAL_RANKS["police"]),
            "salary": [300, 375, 450, 550, 650, 750, 850, 975, 1100, 1250, 1400, 1600, 1800, 2000],
            "caps": {"dispatch.respond": 2, "police.report": 1, "police.search": 2, "police.cuff": 2, "police.detain": 3, "police.transport": 3, "police.chase": 3, "police.barrier": 3, "traffic.issue_fine": 3, "police.checkpoint": 4, "police.armory.read": 1, "police.armory.withdraw": 4, "police.evidence": 4, "police.interrogate": 5, "police.investigate": 5, "swat.deploy": 7, "police.manage": 12},
            "facility": {"name": "مقر الشرطة", "floors": ["الاستقبال والبلاغات", "الدوريات والمرور", "التحقيق والأدلة", "غرفة العمليات", "تأهيل SWAT"]},
            "uniforms": ["زي متدرب", "زي طالب شرطة", "زي ضابط شرطة أول", "زي ضابط شرطة ثانٍ", "زي عريف", "زي رقيب", "زي رقيب أول", "زي ملازم", "زي نقيب", "زي لواء", "زي قائد قطاع", "زي نائب رئيس الشرطة الثاني", "زي نائب رئيس الشرطة الأول", "زي رئيس الشرطة"],
        },
        "army": {
            "name": "الجيش", "units": ["infantry", "training", "base_security", "logistics", "operations"],
            "ranks": list(CANONICAL_RANKS["army"]),
            "salary": [320, 400, 480, 580, 680, 800, 930, 1060, 1200, 1375, 1550, 1750, 2000, 2250],
            "caps": {"army.base_access": 1, "army.armory.read": 1, "army.vehicle_access": 2, "army.mission": 1, "army.training": 3, "army.armory.withdraw": 4, "army.permit.manage": 9, "army.command": 11},
            "facility": {"name": "القاعدة العسكرية", "floors": ["بوابة التفتيش", "ثكنات التدريب", "ميدان التدريب", "مركز العمليات", "مستودع الإمداد", "مرآب الآليات"]},
            "uniforms": ["زي مجند", "زي جندي", "زي جندي أول", "زي أخصائي", "زي عريف", "زي رقيب", "زي رقيب أول", "زي ملازم", "زي نقيب", "زي لواء", "زي فريق", "زي نائب القائد العام الثاني", "زي نائب القائد العام الأول", "زي القائد العام / جنرال"],
        },
        "republican_guard": {
            "name": "الحرس الجمهوري", "units": ["personal_protection", "government_protection", "convoy", "ceremonial", "operations", "heavy_vehicles"],
            "ranks": list(CANONICAL_RANKS["republican_guard"]),
            "salary": [400, 470, 540, 620, 700, 790, 880, 980, 1080, 1190, 1425, 1700, 2025, 2400],
            "caps": {"guard.checkpoint": 1, "guard.detain": 5, "guard.vehicle_light": 2, "guard.protect_person": 3, "guard.convoy": 4, "guard.armory": 5, "guard.building": 1, "guard.vehicle_heavy": 10, "guard.floor_1": 2, "guard.floor_2": 10, "guard.command": 14},
            "facility": {"name": "مقر الحرس الجمهوري", "floors": ["الأرضي: الاستقبال والمرائب والصيانة والمستودع", "الأول: مكاتب القيادة وغرفة العمليات ومكاتب الوحدات", "الثاني: المراسم والاجتماعات الرسمية ومكتب القائد"]},
            "uniforms": ["زي مجند", "زي جندي", "زي جندي أول", "زي أخصائي", "زي عريف", "زي رقيب", "زي رقيب أول", "زي ملازم", "زي نقيب", "زي لواء", "زي قائد قطاع / آمر حرس", "زي نائب قائد الحرس الجمهوري الثاني", "زي نائب قائد الحرس الجمهوري الأول", "الزي الرسمي للقائد"],
        },
        "ems": {
            "name": "الإسعاف والمستشفى", "units": ["ambulance", "emergency", "triage", "medical_center", "transport"],
            "ranks": list(CANONICAL_RANKS["ems"]),
            "salary": [280, 350, 430, 520, 620, 740, 870, 1020, 1200, 1350, 1500, 1650, 1800, 2000],
            "caps": {"ems.dispatch": 2, "ems.patient_intake": 1, "ems.treat": 2, "ems.transport": 1, "ems.revive": 4, "ems.manage": 8},
            "facility": {"name": "المستشفى المركزي", "floors": ["الاستقبال والفرز", "غرف الإسعاف الأولي", "غرف العلاج", "الإنعاش والطوارئ", "غرف التنويم", "مركز الإسعاف والمرائب"]},
            "uniforms": ["زي ممرض", "زي مسعف", "زي مسعف أول", "زي فني طبي", "زي طبيب متدرب", "زي طبيب مقيم", "زي طبيب", "زي طبيب أول", "زي أخصائي / جراح", "زي استشاري أول", "زي كبير الجراحين / رئيس قسم", "زي نائب كبير الأطباء الثاني", "زي نائب كبير الأطباء الأول", "زي كبير الأطباء"],
        },
    }
    ns["V23_FACTIONS"] = definitions

    class V23FactionRecord(Base):
        __tablename__ = "v23_faction_records"
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        faction_id: Mapped[str] = mapped_column(String(32), index=True)
        actor_account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        target_account_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
        action_key: Mapped[str] = mapped_column(String(64), index=True)
        details: Mapped[str] = mapped_column(Text, default="")
        status: Mapped[str] = mapped_column(String(20), default="open", index=True)
        created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    class V23ArmyOperation(Base):
        __tablename__ = "v23_army_operations"
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        server_id: Mapped[str] = mapped_column(String(40), default="main", nullable=False, index=True)
        leader_account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        unit_id: Mapped[str] = mapped_column(String(32), index=True)
        mission_id: Mapped[str] = mapped_column(String(48), index=True)
        status: Mapped[str] = mapped_column(String(24), default="active", index=True)
        completed_stages: Mapped[int] = mapped_column(Integer, default=0)
        last_stage_at: Mapped[int] = mapped_column(Integer, default=0)
        briefing: Mapped[str] = mapped_column(String(1000), default="")
        report: Mapped[str] = mapped_column(Text, default="")
        review_note: Mapped[str] = mapped_column(String(1000), default="")
        reviewed_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
        created_at: Mapped[int] = mapped_column(Integer, index=True)
        submitted_at: Mapped[int | None] = mapped_column(Integer, nullable=True)
        reviewed_at: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Existing deployments already have this table; backfill server ownership
    # from the operation leader before any V95 route can read the new field.
    if inspect(engine).has_table("v23_army_operations"):
        _operation_columns = {column["name"] for column in inspect(engine).get_columns("v23_army_operations")}
        with engine.begin() as _operation_conn:
            if "server_id" not in _operation_columns:
                _operation_conn.execute(text(
                    "ALTER TABLE v23_army_operations ADD COLUMN server_id VARCHAR(40) NOT NULL DEFAULT 'main'"
                ))
                _operation_conn.execute(text("""
                    UPDATE v23_army_operations
                    SET server_id = COALESCE(
                        (SELECT accounts.server_id FROM accounts
                         WHERE accounts.id = v23_army_operations.leader_account_id),
                        'main'
                    )
                """))
            _operation_conn.execute(text(
                "CREATE INDEX IF NOT EXISTS ix_v23_army_operations_server_id ON v23_army_operations (server_id)"
            ))
    class V23ArmyOperationMember(Base):
        __tablename__ = "v23_army_operation_members"
        __table_args__ = (UniqueConstraint("operation_id", "account_id", name="uq_v23_army_operation_member"),)
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        operation_id: Mapped[int] = mapped_column(ForeignKey("v23_army_operations.id"), index=True)
        account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        joined_at: Mapped[int] = mapped_column(Integer)
        is_leader: Mapped[bool] = mapped_column(Boolean, default=False)

    class V23FactionTraining(Base):
        __tablename__ = "v23_faction_training"
        __table_args__ = (UniqueConstraint("account_id", "course_id", name="uq_v23_training_account_course"),)
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        faction_id: Mapped[str] = mapped_column(String(32), index=True)
        course_id: Mapped[str] = mapped_column(String(48), index=True)
        score: Mapped[int] = mapped_column(Integer, default=0)
        passed: Mapped[bool] = mapped_column(Boolean, default=False)
        completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    class V23FactionAttendance(Base):
        __tablename__ = "v23_faction_attendance"
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        faction_id: Mapped[str] = mapped_column(String(32), index=True)
        started_at: Mapped[int] = mapped_column(Integer, index=True)
        ended_at: Mapped[int | None] = mapped_column(Integer, nullable=True)
        duration_seconds: Mapped[int] = mapped_column(Integer, default=0)

    # Preserve the legacy pool for one-time migration; live reads/writes use per-server stock.
    class V23FactionStockLegacy(Base):
        __tablename__ = "v23_faction_stock"
        __table_args__ = (UniqueConstraint("faction_id", "item_id", name="uq_v23_faction_stock"),)
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        faction_id: Mapped[str] = mapped_column(String(32), index=True)
        item_id: Mapped[str] = mapped_column(String(48))
        quantity: Mapped[int] = mapped_column(Integer, default=0)
        updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    class V23FactionStock(Base):
        __tablename__ = "v23_faction_stock_by_server"
        __table_args__ = (UniqueConstraint("server_id", "faction_id", "item_id", name="uq_v23_faction_stock_server_item"),)
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        server_id: Mapped[str] = mapped_column(String(40), default="main", index=True)
        faction_id: Mapped[str] = mapped_column(String(32), index=True)
        item_id: Mapped[str] = mapped_column(String(48))
        quantity: Mapped[int] = mapped_column(Integer, default=0)
        updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    class V23ArmyEquipmentLease(Base):
        __tablename__ = "v23_army_equipment_leases"
        __table_args__ = (UniqueConstraint("account_id", "item_id", name="uq_v23_army_equipment_lease"),)
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        item_id: Mapped[str] = mapped_column(String(48), index=True)
        quantity: Mapped[int] = mapped_column(Integer, default=0)
        active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
        issued_at: Mapped[int] = mapped_column(Integer)
        returned_at: Mapped[int | None] = mapped_column(Integer, nullable=True)

    class V23PolicePointBalance(Base):
        __tablename__ = "v23_police_point_balances"
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), unique=True, index=True)
        points: Mapped[int] = mapped_column(Integer, default=0)
        updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    class V23PolicePointLedger(Base):
        __tablename__ = "v23_police_point_ledger"
        __table_args__ = (UniqueConstraint("task_id", name="uq_v23_police_points_task"),)
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        task_id: Mapped[int] = mapped_column(Integer, unique=True, index=True)
        points: Mapped[int] = mapped_column(Integer)
        source: Mapped[str] = mapped_column(String(64))
        created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    class V23PoliceEquipmentStockLegacy(Base):
        __tablename__ = "v23_police_equipment_stock"
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        item_id: Mapped[str] = mapped_column(String(48), unique=True, index=True)
        quantity: Mapped[int] = mapped_column(Integer, default=0)
        updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    class V23PoliceEquipmentStock(Base):
        __tablename__ = "v23_police_equipment_stock_by_server"
        __table_args__ = (UniqueConstraint("server_id", "item_id", name="uq_v23_police_stock_server_item"),)
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        server_id: Mapped[str] = mapped_column(String(40), default="main", index=True)
        item_id: Mapped[str] = mapped_column(String(48), index=True)
        quantity: Mapped[int] = mapped_column(Integer, default=0)
        updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    class V23PoliceEquipmentLease(Base):
        __tablename__ = "v23_police_equipment_leases"
        __table_args__ = (UniqueConstraint("account_id", "item_id", name="uq_v23_police_equipment_lease"),)
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        item_id: Mapped[str] = mapped_column(String(48), index=True)
        quantity: Mapped[int] = mapped_column(Integer, default=1)
        active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
        issued_at: Mapped[int] = mapped_column(Integer)
        returned_at: Mapped[int | None] = mapped_column(Integer, nullable=True)

    class V23PoliceEquipmentPurchase(Base):
        __tablename__ = "v23_police_equipment_purchases"
        __table_args__ = (UniqueConstraint("account_id", "item_id", name="uq_v23_police_equipment_purchase"),)
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        item_id: Mapped[str] = mapped_column(String(48), index=True)
        points_paid: Mapped[int] = mapped_column(Integer)
        purchased_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    class V23PoliceCustody(Base):
        __tablename__ = "v23_police_custody"
        target_account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
        booked_by: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        reason: Mapped[str] = mapped_column(String(500))
        started_at: Mapped[int] = mapped_column(Integer)
        expires_at: Mapped[int] = mapped_column(Integer, index=True)
        status: Mapped[str] = mapped_column(String(16), default="active", index=True)
        released_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
        released_at: Mapped[int | None] = mapped_column(Integer, nullable=True)

    class V23PoliceWarrant(Base):
        __tablename__ = "v23_police_warrants"
        target_account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
        issued_by: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        reason: Mapped[str] = mapped_column(String(500))
        severity: Mapped[int] = mapped_column(Integer, default=1)
        active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
        created_at: Mapped[int] = mapped_column(Integer)
        closed_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
        closed_at: Mapped[int | None] = mapped_column(Integer, nullable=True)

    ns.update({"V23FactionRecord": V23FactionRecord, "V23ArmyOperation": V23ArmyOperation, "V23ArmyOperationMember": V23ArmyOperationMember, "V23FactionTraining": V23FactionTraining, "V23FactionAttendance": V23FactionAttendance, "V23FactionStock": V23FactionStock, "V23FactionStockLegacy": V23FactionStockLegacy, "V23ArmyEquipmentLease": V23ArmyEquipmentLease, "V23PolicePointBalance": V23PolicePointBalance, "V23PolicePointLedger": V23PolicePointLedger, "V23PoliceEquipmentStock": V23PoliceEquipmentStock, "V23PoliceEquipmentStockLegacy": V23PoliceEquipmentStockLegacy, "V23PoliceEquipmentLease": V23PoliceEquipmentLease, "V23PoliceEquipmentPurchase": V23PoliceEquipmentPurchase, "V23PoliceCustody": V23PoliceCustody, "V23PoliceWarrant": V23PoliceWarrant})

    # Course answer keys remain only on the server; clients receive prompts and option lists.
    courses = {
        "police_basic": ("police", "أساسيات الشرطة", 3, [
            ("ما الإجراء الصحيح قبل تفتيش شخص؟", ["إجراء التفتيش مع وجود سبب RP وتوثيقه", "مصادرة كل شيء بلا سبب", "تجاهل اللاعب"], 0),
            ("كيف تتعامل مع دليل قضية؟", ["تحفظه وتوثق مصدره", "تحذفه بعد التحقيق", "تنشره خارج السجل"], 0),
            ("ما قاعدة استخدام صلاحيات التوقيف؟", ["تُستخدم ضمن RP وبسبب مسجل", "تُستخدم للمزاح", "تُستخدم خارج الدوام"], 0),
        ]),
        "police_traffic": ("police", "تأهيل المرور", 2, [
            ("متى تصدر مخالفة؟", ["عند وجود مخالفة موثقة", "بلا سبب", "لكل مركبة"], 0),
            ("ما فائدة نقطة التفتيش؟", ["تنظيم المرور والتحقق وفق RP", "إغلاق المدينة بلا إذن", "مصادرة المركبات عشوائياً"], 0),
        ]),
        "swat_qualification": ("police", "تأهيل SWAT", 3, [
            ("ما صفة SWAT؟", ["وحدة خاصة تابعة للشرطة", "فصيل مستقل عن الشرطة", "وحدة إسعاف"], 0),
            ("متى تنتشر الوحدة؟", ["بأمر عملية وسجل تكليف", "في كل بلاغ عادي", "من دون قائد"], 0),
            ("ما الهدف من سجل العملية؟", ["المساءلة وتوثيق استخدام الموارد", "إخفاء المهمة", "منح صلاحيات دائمة"], 0),
        ]),
        "army_basic": ("army", "التدريب العسكري الأساسي", 3, [
            ("ما نطاق المهمة العسكرية؟", ["مهمة RP مصرح بها داخل اللعبة", "تجاوز قواعد الخادم", "استهداف مدنيين بلا سياق"], 0),
            ("كيف تُدار معدات المستودع؟", ["بصلاحية وسجل صرف", "بلا قيود", "بحذف الرصيد"], 0),
            ("ماذا تفعل عند انتهاء المهمة؟", ["تسجل الإنهاء وتعيد العهدة", "تحتفظ بكل عهدة", "تغلق السجل"], 0),
        ]),
        "army_logistics": ("army", "إمداد ومستودعات", 2, [
            ("ما شرط صرف العتاد؟", ["صلاحية رتبة وتسجيل كمية", "صرف غير محدود", "لا تحقق مطلوب"], 0),
            ("كيف توثق الإمداد؟", ["بقيد مخزون وسجل حركة", "شفهياً فقط", "لا يوثق"], 0),
        ]),
        "army_field_first_aid": ("army", "الإسعاف الميداني العسكري", 2, [
            ("ما الأولوية عند العثور على مصاب؟", ["تأمين المكان وطلب الإسعاف وتقديم المساعدة المسموحة", "تركه ومتابعة المهمة", "نقله دون تنسيق"], 0),
            ("كيف يتم تسليم الحالة؟", ["تسليم موثق لفريق EMS", "ترك المصاب دون بلاغ", "حذف سجل الحالة"], 0),
        ]),
        "army_security": ("army", "أمن المنشآت ونقاط التفتيش", 2, [
            ("كيف يتم التعامل مع زائر القاعدة؟", ["التحقق من التصريح وتسجيل الدخول", "السماح بالدخول للجميع", "مصادرة ممتلكاته"], 0),
            ("متى يتم تصعيد حادث أمني؟", ["عند وجود سبب موثق ووفق التسلسل القيادي", "بلا سبب", "بقرار فردي خارج الدوام"], 0),
        ]),
        "army_operations": ("army", "قيادة العمليات والتنسيق", 2, [
            ("ما المطلوب قبل بدء عملية مشتركة؟", ["موافقة وتحديد قائد ونطاق المهمة", "التحرك الفردي دون تنسيق", "تجاوز صلاحيات الفصائل الأخرى"], 0),
            ("كيف تغلق العملية؟", ["تقرير ومراجعة وإعادة العهدة", "حذف السجل", "صرف مكافأة ذاتية"], 0),
        ]),
        "guard_security": ("republican_guard", "حراسة المنشآت", 3, [
            ("كيف يمنح تصريح دخول؟", ["حسب الدور والرتبة والتحقق", "يدخل الجميع للمكاتب", "بلا سجل"], 0),
            ("ما مهمة نقطة التفتيش؟", ["تسجيل التحقق والحركة ضمن RP", "مصادرة كل الممتلكات", "منع الإسعاف"], 0),
            ("كيف تنفذ المرافقة؟", ["بأمر مهمة وخطة وسجل", "بلا تنسيق", "خارج قواعد المدينة"], 0),
        ]),
        "guard_convoy": ("republican_guard", "المرافقة والموكب", 2, [
            ("متى تبدأ المرافقة؟", ["بعد اعتماد المهمة", "بلا تكليف", "دائماً"], 0),
            ("أين تسجل تفاصيل الموكب؟", ["في سجل المهمة", "لا تسجل", "في سجل مدني سري"], 0),
        ]),
        "ems_first_aid": ("ems", "الإسعاف الأولي والفرز", 3, [
            ("ما أولوية الفرز؟", ["تقييم الحالة وتوثيقها", "العلاج العشوائي", "تجاهل الحالات الحرجة"], 0),
            ("من ينفذ الإنعاش داخل النظام؟", ["عضو مؤهل وصاحب صلاحية", "أي لاعب", "حساب مجهول"], 0),
            ("كيف ينقل المصاب؟", ["بتكليف نقل وسجل تسليم", "من دون تسجيل", "إلى موقع غير محدد"], 0),
        ]),
        "ems_advanced": ("ems", "تأهيل الطوارئ المتقدم", 3, [
            ("متى تستخدم إجراء إنعاش؟", ["لحالة مناسبة وصلاحية مطابقة", "كإجراء روتيني للجميع", "خارج سجل المريض"], 0),
            ("ما سرية ملف المريض؟", ["يقتصر على طاقم مخول", "ينشر في الدردشة العامة", "يعدل بلا أثر"], 0),
            ("كيف تنهي النقل؟", ["بتسليم موثق إلى المستشفى", "بترك الحالة بلا سجل", "بحذف البلاغ"], 0),
        ]),
    }
    ns["V23_FACTION_COURSES"] = courses

    thresholds = {fid: definition["caps"] for fid, definition in definitions.items()}
    ns["FACTION_CAPABILITY_THRESHOLDS"] = thresholds

    def membership_for(account, db):
        return db.get(FactionMembership, account.id)

    def require_v23_capability(account, db, capability, faction_id=None, require_duty=True, unit_id=None, allow_admin=False):
        member = membership_for(account, db)
        if allow_admin and account.role in ("owner", "administrator", "senior_admin") and member is None:
            return None
        if not member or (faction_id and member.faction_id != faction_id):
            raise HTTPException(403, "عضوية الفصيل المطلوبة غير موجودة")
        minimum = thresholds.get(member.faction_id, {}).get(capability)
        if minimum is None or member.rank < minimum:
            raise HTTPException(403, "رتبتك لا تمنح هذه الصلاحية")
        if require_duty and not member.on_duty:
            raise HTTPException(403, "يجب تسجيل بدء الدوام قبل تنفيذ الإجراء")
        if unit_id:
            unit = db.get(FactionMemberUnit, account.id)
            if not unit or unit.unit_id != unit_id:
                raise HTTPException(403, "هذا الإجراء مخصص لوحدة " + unit_id)
        return member

    ns["require_v23_capability"] = require_v23_capability

    def require_nearby_player(actor_id, target_id, radius=12.0, db=None):
        if db is None:
            raise HTTPException(500, "تعذر التحقق من خادم اللاعبين")
        actor_account = db.get(Account, actor_id)
        target_account = db.get(Account, target_id)
        if not actor_account or not target_account:
            raise HTTPException(404, "حساب اللاعب غير موجود")
        if actor_account.server_id != target_account.server_id:
            raise HTTPException(409, "يجب أن يكون اللاعبان على نفس خادم اللعب")
        actor_session = live_world.by_account.get(actor_id)
        target_session = live_world.by_account.get(target_id)
        actor_pose = live_world.last_pose.get(actor_id)
        target_pose = live_world.last_pose.get(target_id)
        now_mono = time.monotonic()
        if not actor_session or not target_session or actor_session[0] != target_session[0]:
            raise HTTPException(409, "اللاعب يجب أن يكون متصلاً في نفس الغرفة")
        if not actor_pose or not target_pose or len(actor_pose) < 4 or len(target_pose) < 4:
            raise HTTPException(409, "تعذر التحقق من موقع اللاعب الحالي")
        if now_mono - float(actor_pose[3]) > 8.0 or now_mono - float(target_pose[3]) > 8.0:
            raise HTTPException(409, "موقع اللاعب قديم؛ أعد المحاولة")
        dx = float(target_pose[0]) - float(actor_pose[0])
        dy = float(target_pose[1]) - float(actor_pose[1])
        dz = float(target_pose[2]) - float(actor_pose[2])
        distance = math.sqrt(dx * dx + dy * dy + dz * dz)
        if distance > radius:
            raise HTTPException(403, "اللاعب خارج نطاق الإسعاف القريب")
        return distance

    def require_same_server_target(actor_id, target_id, db=None):
        if db is None:
            raise HTTPException(500, "تعذر التحقق من خادم اللاعبين")
        actor_account = db.get(Account, actor_id)
        target_account = db.get(Account, target_id)
        if not actor_account or not target_account:
            raise HTTPException(404, "اللاعب غير موجود على هذا الخادم")
        if actor_account.server_id != target_account.server_id:
            raise HTTPException(404, "اللاعب غير موجود على هذا الخادم")
        return target_account


    def record_action(db, member, actor, key, target_id=None, details="", status="open"):
        faction_id = member.faction_id if member else ("police" if key.startswith(("police.", "swat.")) else "")
        row = V23FactionRecord(faction_id=faction_id, actor_account_id=actor.id, target_account_id=target_id, action_key=key, details=details[:4000], status=status)
        db.add(row)
        db.add(FactionActionLog(account_id=actor.id, faction_id=faction_id, action_key=key[:64], target_account_id=target_id, details=details[:500]))
        return row

    class V23TrainingSubmit(BaseModel):
        answers: dict[str, int] = Field(min_length=1, max_length=20)

    class V23TargetAction(BaseModel):
        action: str = Field(min_length=3, max_length=40)
        target_account_id: int | None = Field(default=None, gt=0)
        details: str = Field(default="", max_length=2000)

    class V23EquipmentRequest(BaseModel):
        item_id: str = Field(pattern="^(radio|body_armor|service_pistol|taser|swat_carbine)$")
        quantity: int = Field(default=1, ge=1, le=5)

    class V23CustodyRequest(BaseModel):
        target_account_id: int = Field(gt=0)
        reason: str = Field(min_length=5, max_length=500)
        duration_seconds: int = Field(ge=60, le=86400)

    class V23WarrantRequest(BaseModel):
        target_account_id: int = Field(gt=0)
        reason: str = Field(min_length=5, max_length=500)
        severity: int = Field(default=1, ge=1, le=5)
        action: str = Field(default="issue", pattern="^(issue|close)$")

    class V23ArmyMission(BaseModel):
        mission_id: str = Field(pattern="^(base_security|training_exercise|logistics|search_and_rescue|joint_ceremony)$")
        summary: str = Field(min_length=5, max_length=1000)

    class V23ArmoryChange(BaseModel):
        item_id: str = Field(pattern="^(medical_kit|radio|protective_gear|training_kit|supply_crate)$")
        quantity: int = Field(gt=0, le=20)
        action: str = Field(pattern="^(issue|return)$")

    class V23Permit(BaseModel):
        account_id: int = Field(gt=0)
        vehicle_class: str = Field(pattern="^(light|official|armored|heavy|transport)$")
        duration_hours: int = Field(default=24, ge=1, le=720)

    class V23MedicalIntake(BaseModel):
        target_account_id: int = Field(gt=0)
        symptoms: str = Field(min_length=4, max_length=500)
        triage: str = Field(default="routine", pattern="^(routine|urgent|critical)$")

    class V23MedicalAction(BaseModel):
        target_account_id: int = Field(gt=0)
        details: str = Field(default="", max_length=500)

    class V23GuardAccess(BaseModel):
        floor: int = Field(ge=0, le=2)
        room_id: str = Field(min_length=2, max_length=48)
        visitor_account_id: int | None = Field(default=None, gt=0)
        reason: str = Field(min_length=4, max_length=300)

    globals().update({
        "V23TrainingSubmit": V23TrainingSubmit,
        "V23TargetAction": V23TargetAction,
        "V23ArmyMission": V23ArmyMission,
        "V23ArmoryChange": V23ArmoryChange,
        "V23Permit": V23Permit,
        "V23MedicalIntake": V23MedicalIntake,
        "V23MedicalAction": V23MedicalAction,
        "V23GuardAccess": V23GuardAccess,
        "V23EquipmentRequest": V23EquipmentRequest,
        "V23CustodyRequest": V23CustodyRequest,
        "V23WarrantRequest": V23WarrantRequest,
    })

    @app.get("/v23/factions/catalog")
    def v23_faction_catalog():
        return {"factions": definitions, "swat": {"name": "SWAT", "parent": "police", "unit_id": "swat", "rank_source": "police", "independent_applications": False}}

    @app.get("/v23/factions/overview")
    def v23_faction_overview(account=Depends(current_account), db=Depends(db_dep)):
        member = membership_for(account, db)
        if not member:
            return {"member": False, "joinable_factions": list(definitions), "swat_is_police_unit": True}
        cfg = definitions.get(member.faction_id)
        unit = db.get(FactionMemberUnit, account.id)
        completed = db.scalars(select(V23FactionTraining).where(V23FactionTraining.account_id == account.id, V23FactionTraining.passed == True)).all()
        return {"member": True, "faction_id": member.faction_id, "faction_name": cfg["name"] if cfg else member.faction_id, "rank": member.rank, "rank_name": cfg["ranks"][max(0, min(member.rank - 1, len(cfg["ranks"]) - 1))] if cfg else "", "unit_id": unit.unit_id if unit else "general", "on_duty": member.on_duty, "capabilities": [key for key, rank in thresholds.get(member.faction_id, {}).items() if member.rank >= rank], "passed_courses": [row.course_id for row in completed], "uniform": cfg["uniforms"][max(0, min(member.rank - 1, len(cfg["uniforms"]) - 1))] if cfg else "", "salary_per_hour": cfg["salary"][max(0, min(member.rank - 1, len(cfg["salary"]) - 1))] if cfg else 0, "swat_is_police_unit": True}

    @app.get("/v23/factions/training/{course_id}")
    def v23_training_exam(course_id: str, account=Depends(current_account), db=Depends(db_dep)):
        course = courses.get(course_id)
        if not course:
            raise HTTPException(404, "الدورة غير موجودة")
        member = membership_for(account, db)
        if not member or member.faction_id != course[0]:
            raise HTTPException(403, "الدورة مخصصة لأعضاء الفصيل فقط")
        return {"course_id": course_id, "title": course[1], "pass_score": course[2], "questions": [{"id": str(i + 1), "prompt": q[0], "options": q[1]} for i, q in enumerate(course[3])]}

    @app.post("/v23/factions/training/{course_id}/submit")
    def v23_training_submit(course_id: str, data: V23TrainingSubmit, account=Depends(current_account), db=Depends(db_dep)):
        course = courses.get(course_id)
        member = membership_for(account, db)
        if not course or not member or member.faction_id != course[0]:
            raise HTTPException(403, "الدورة أو العضوية غير صالحة")
        score = 0
        for index, question in enumerate(course[3]):
            if data.answers.get(str(index + 1)) == question[2]:
                score += 1
        passed = score >= course[2]
        row = db.scalar(select(V23FactionTraining).where(V23FactionTraining.account_id == account.id, V23FactionTraining.course_id == course_id))
        if row is None:
            row = V23FactionTraining(account_id=account.id, faction_id=member.faction_id, course_id=course_id, score=score, passed=passed)
            db.add(row)
        else:
            row.score, row.passed, row.completed_at = score, passed, datetime.now(timezone.utc)
        record_action(db, member, account, "training.complete", None, f"{course_id};score={score}/{len(course[3])};passed={passed}", "passed" if passed else "failed")
        db.flush()
        training_points_awarded = 0
        if passed and member.faction_id in ("police", "army", "republican_guard", "ems"):
            training_points_awarded = award_task_points(
                db, service_point_balances, service_point_ledger,
                account.id, member.faction_id, -(row.id * 100 + max(0, min(13, int(member.rank) - 1)) + 1), 50, "training:" + course_id,
                rank_number=max(0, min(13, int(member.rank) - 1)),
            )
        db.commit()
        return {"course_id": course_id, "score": score, "total": len(course[3]), "passed": passed, "required": course[2], "service_points_awarded": training_points_awarded}

    # One authoritative operational action endpoint covers police detention, search, transport,
    # investigation and SWAT deployment. It persists an RP record; it is not a client-side button gate.
    police_rules = {
        "report": ("police.report", None), "search": ("police.search", None), "cuff": ("police.cuff", None),
        "uncuff": ("police.cuff", None), "detain": ("police.detain", None), "arrest": ("police.detain", None),
        "transport": ("police.transport", None), "chase": ("police.chase", None), "barrier": ("police.barrier", None),
        "checkpoint": ("police.checkpoint", None), "interrogate": ("police.interrogate", None),
        "traffic_control": ("police.report", None), "case_followup": ("police.report", None),
        "investigate": ("police.investigate", "investigations"), "evidence": ("police.evidence", "investigations"),
        "swat_deploy": ("swat.deploy", "swat"),
    }
    @app.post("/v23/police/actions")
    def v23_police_action(data: V23TargetAction, account=Depends(current_account), db=Depends(db_dep)):
        rule = police_rules.get(data.action)
        if not rule:
            raise HTTPException(400, "إجراء الشرطة غير معروف")
        member = require_v23_capability(account, db, rule[0], "police", unit_id=rule[1])
        if data.target_account_id == account.id:
            raise HTTPException(400, "لا يمكن استهداف الحساب نفسه")
        if data.target_account_id:
            require_same_server_target(account.id, data.target_account_id, db=db)
        if data.action in ("traffic_control","case_followup"):
            if not data.target_account_id:
                raise HTTPException(400, "هذا الإجراء يتطلب لاعباً مستهدفاً قريباً")
            require_nearby_player(account.id, data.target_account_id, 15.0, db=db)
        if data.action == "swat_deploy":
            cert = db.scalar(select(V23FactionTraining).where(V23FactionTraining.account_id == account.id, V23FactionTraining.course_id == "swat_qualification", V23FactionTraining.passed == True))
            if not cert:
                raise HTTPException(403, "اجتياز تأهيل SWAT مطلوب قبل الانتشار")
        record = record_action(db, member, account, "police." + data.action, data.target_account_id, data.details.strip())
        db.commit(); db.refresh(record)
        return {"success": True, "record_id": record.id, "action": data.action, "status": record.status, "faction_id": member.faction_id}

    police_equipment = {
        "radio": {"name": "جهاز اتصال شرطي", "points": 10, "rank": 1, "unit": None, "course": None, "stock": 40, "kind": "equipment"},
        "body_armor": {"name": "درع واقٍ", "points": 15, "rank": 2, "unit": None, "course": "police_basic", "stock": 18, "kind": "equipment"},
        "service_pistol": {"name": "مسدس خدمة (مخزون RP)", "points": 80, "rank": 2, "unit": None, "course": "police_basic", "stock": 12, "kind": "weapon_record"},
        "taser": {"name": "تيزر تدريبي (مخزون RP)", "points": 60, "rank": 3, "unit": "traffic", "course": "police_traffic", "stock": 8, "kind": "weapon_record"},
        "swat_carbine": {"name": "بندقية SWAT تدريبية (مخزون RP)", "points": 150, "rank": 7, "unit": "swat", "course": "swat_qualification", "stock": 4, "kind": "weapon_record"},
    }

    def police_points_row(db, account_id):
        row = db.scalar(select(V23PolicePointBalance).where(V23PolicePointBalance.account_id == account_id).with_for_update())
        if row is None:
            row = V23PolicePointBalance(account_id=account_id, points=0)
            db.add(row); db.flush()
        return row

    def check_police_equipment_eligibility(db, account, member, item_id):
        item = police_equipment[item_id]
        if member.rank < item["rank"]:
            raise HTTPException(403, "الرتبة المطلوبة لهذا العنصر هي %d" % item["rank"])
        unit = db.get(FactionMemberUnit, account.id)
        unit_id = unit.unit_id if unit else "general"
        if item["unit"] and unit_id != item["unit"]:
            raise HTTPException(403, "هذا العنصر مخصص لوحدة " + item["unit"])
        if item["course"] and not db.scalar(select(V23FactionTraining.id).where(V23FactionTraining.account_id == account.id, V23FactionTraining.course_id == item["course"], V23FactionTraining.passed == True)):
            raise HTTPException(403, "اجتياز الدورة " + item["course"] + " مطلوب")
        return item

    def faction_stock_row(db, server_id, faction_id, item_id, default_quantity=0):
        stock = db.scalar(select(V23FactionStock).where(
            V23FactionStock.server_id == server_id,
            V23FactionStock.faction_id == faction_id,
            V23FactionStock.item_id == item_id,
        ).with_for_update())
        if stock is None:
            quantity = max(0, int(default_quantity))
            if server_id == "main":
                legacy_quantity = db.scalar(select(V23FactionStockLegacy.quantity).where(
                    V23FactionStockLegacy.faction_id == faction_id,
                    V23FactionStockLegacy.item_id == item_id,
                ))
                if legacy_quantity is not None:
                    quantity = max(0, int(legacy_quantity))
            stock = V23FactionStock(server_id=server_id, faction_id=faction_id,
                                    item_id=item_id, quantity=quantity)
            db.add(stock)
            db.flush()
        return stock


    def police_stock_row(db, server_id, item_id):
        stock = db.scalar(select(V23PoliceEquipmentStock).where(
            V23PoliceEquipmentStock.server_id == server_id,
            V23PoliceEquipmentStock.item_id == item_id,
        ).with_for_update())
        if stock is None:
            quantity = max(0, int(police_equipment[item_id]["stock"]))
            if server_id == "main":
                legacy_quantity = db.scalar(select(V23PoliceEquipmentStockLegacy.quantity).where(
                    V23PoliceEquipmentStockLegacy.item_id == item_id,
                ))
                if legacy_quantity is not None:
                    quantity = max(0, int(legacy_quantity))
            stock = V23PoliceEquipmentStock(server_id=server_id, item_id=item_id, quantity=quantity)
            db.add(stock)
            db.flush()
        return stock

    @app.get("/v23/police/points")
    def v23_police_points(account=Depends(current_account), db=Depends(db_dep)):
        member = require_v23_capability(account, db, "police.armory.read", "police", require_duty=False)
        balance = police_points_row(db, account.id)
        db.commit()
        return {"faction_id": "police", "rank": member.rank, "points": balance.points}

    @app.get("/v23/police/equipment/catalog")
    def v23_police_equipment_catalog(account=Depends(current_account), db=Depends(db_dep)):
        member = require_v23_capability(account, db, "police.armory.read", "police", require_duty=False)
        balance = police_points_row(db, account.id)
        stock_values = {}
        for item_id in police_equipment:
            stock_values[item_id] = police_stock_row(db, account.server_id, item_id).quantity
        owned = {row.item_id for row in db.scalars(select(V23PoliceEquipmentPurchase).where(V23PoliceEquipmentPurchase.account_id == account.id)).all()}
        issued = {row.item_id: row.quantity for row in db.scalars(select(V23PoliceEquipmentLease).where(V23PoliceEquipmentLease.account_id == account.id, V23PoliceEquipmentLease.active == True)).all()}
        unit = db.get(FactionMemberUnit, account.id)
        unit_id = unit.unit_id if unit else "general"
        passed = {row.course_id for row in db.scalars(select(V23FactionTraining).where(V23FactionTraining.account_id == account.id, V23FactionTraining.passed == True)).all()}
        items = []
        for item_id, cfg in police_equipment.items():
            eligible = member.rank >= cfg["rank"] and (not cfg["unit"] or unit_id == cfg["unit"]) and (not cfg["course"] or cfg["course"] in passed)
            items.append({"item_id": item_id, **cfg, "quantity_available": stock_values[item_id], "owned": item_id in owned, "issued_quantity": issued.get(item_id, 0), "eligible": eligible})
        db.commit()
        return {"points": balance.points, "rank": member.rank, "unit_id": unit_id, "on_duty": member.on_duty, "items": items}

    @app.post("/v23/police/equipment/purchase")
    def v23_police_equipment_purchase(data: V23EquipmentRequest, account=Depends(current_account), db=Depends(db_dep)):
        member = require_v23_capability(account, db, "police.armory.read", "police", require_duty=False)
        item = check_police_equipment_eligibility(db, account, member, data.item_id)
        if data.quantity != 1:
            raise HTTPException(400, "يُشترى هذا العنصر قطعة واحدة في كل مرة")
        if db.scalar(select(V23PoliceEquipmentPurchase.id).where(V23PoliceEquipmentPurchase.account_id == account.id, V23PoliceEquipmentPurchase.item_id == data.item_id)):
            raise HTTPException(409, "سبق شراء هذا العنصر؛ لا يمكن استلام نسخة مكررة")
        balance = police_points_row(db, account.id)
        if balance.points < item["points"]:
            raise HTTPException(409, "نقاط الشرطة غير كافية؛ أكمل مهام الشرطة المعتمدة أولاً")
        balance.points -= item["points"]
        balance.updated_at = datetime.now(timezone.utc)
        purchase = V23PoliceEquipmentPurchase(account_id=account.id, item_id=data.item_id, points_paid=item["points"])
        db.add(purchase)
        record_action(db, member, account, "police.equipment.purchase", None, f"item={data.item_id};points={item['points']};quantity=1", "purchased")
        db.commit()
        return {"success": True, "item_id": data.item_id, "points_paid": item["points"], "points": balance.points, "owned": True}

    @app.post("/v23/police/equipment/issue")
    def v23_police_equipment_issue(data: V23EquipmentRequest, account=Depends(current_account), db=Depends(db_dep)):
        member = require_v23_capability(account, db, "police.armory.withdraw", "police")
        check_police_equipment_eligibility(db, account, member, data.item_id)
        stock = police_stock_row(db, account.server_id, data.item_id)
        if stock.quantity < data.quantity:
            raise HTTPException(409, "المخزون لا يحتوي على الكمية المطلوبة")
        lease = db.scalar(select(V23PoliceEquipmentLease).where(V23PoliceEquipmentLease.account_id == account.id, V23PoliceEquipmentLease.item_id == data.item_id).with_for_update())
        if lease and lease.active:
            raise HTTPException(409, "هذا العنصر مستلم بالفعل؛ أعده قبل طلب نسخة أخرى")
        if lease is None:
            lease = V23PoliceEquipmentLease(account_id=account.id, item_id=data.item_id, quantity=data.quantity, active=True, issued_at=int(time.time()))
            db.add(lease)
        else:
            lease.quantity = data.quantity; lease.active = True; lease.issued_at = int(time.time()); lease.returned_at = None
        stock.quantity -= data.quantity
        stock.updated_at = datetime.now(timezone.utc)
        record_action(db, member, account, "police.equipment.issue", None, f"item={data.item_id};quantity={data.quantity}", "issued")
        db.commit()
        return {"success": True, "item_id": data.item_id, "quantity": data.quantity, "quantity_available": stock.quantity, "duration": "حتى إنهاء الدوام أو الإرجاع"}

    @app.post("/v23/police/equipment/return")
    def v23_police_equipment_return(data: V23EquipmentRequest, account=Depends(current_account), db=Depends(db_dep)):
        member = membership_for(account, db)
        if not member or member.faction_id != "police":
            raise HTTPException(403, "عضوية الشرطة مطلوبة لإرجاع العهدة")
        lease = db.scalar(select(V23PoliceEquipmentLease).where(V23PoliceEquipmentLease.account_id == account.id, V23PoliceEquipmentLease.item_id == data.item_id, V23PoliceEquipmentLease.active == True).with_for_update())
        if not lease:
            raise HTTPException(404, "لا توجد عهدة نشطة لهذا العنصر")
        stock = police_stock_row(db, account.server_id, data.item_id)
        stock.quantity += lease.quantity; stock.updated_at = datetime.now(timezone.utc)
        lease.active = False; lease.returned_at = int(time.time())
        record_action(db, member, account, "police.equipment.return", None, f"item={data.item_id};quantity={lease.quantity}", "returned")
        db.commit()
        return {"success": True, "item_id": data.item_id, "quantity_returned": lease.quantity, "quantity_available": stock.quantity}

    def revoke_police_loadout(db, account_id, faction_id):
        if faction_id != "police":
            return 0
        member = db.get(FactionMembership, account_id)
        actor = db.get(Account, account_id)
        if not member or not actor or member.faction_id != "police":
            return 0
        leases = db.scalars(select(V23PoliceEquipmentLease).where(V23PoliceEquipmentLease.account_id == account_id, V23PoliceEquipmentLease.active == True).with_for_update()).all()
        returned = 0
        for lease in leases:
            stock = police_stock_row(db, actor.server_id, lease.item_id)
            stock.quantity += lease.quantity; stock.updated_at = datetime.now(timezone.utc)
            lease.active = False; lease.returned_at = int(time.time())
            record_action(db, member, actor, "police.equipment.auto_return", None, f"item={lease.item_id};quantity={lease.quantity};reason=duty_end", "returned")
            returned += 1
        return returned

    ns["revoke_police_loadout"] = revoke_police_loadout

    def revoke_army_equipment(db, account_id, faction_id):
        if faction_id != "army":
            return 0
        member = db.get(FactionMembership, account_id)
        actor = db.get(Account, account_id)
        if not member or not actor or member.faction_id != "army":
            return 0
        leases = db.scalars(select(V23ArmyEquipmentLease).where(
            V23ArmyEquipmentLease.account_id == account_id,
            V23ArmyEquipmentLease.active == True,
        ).with_for_update()).all()
        returned_quantity = 0
        now = int(time.time())
        for lease in leases:
            stock = faction_stock_row(db, actor.server_id, "army", lease.item_id, 0)
            stock.quantity += lease.quantity
            stock.updated_at = datetime.now(timezone.utc)
            lease.quantity = 0
            lease.active = False
            lease.returned_at = now
            record_action(db, member, actor, "army.armory.auto_return", None,
                          f"item={lease.item_id};reason=duty_end", "returned")
            returned_quantity += 1
        return returned_quantity

    ns["revoke_army_equipment"] = revoke_army_equipment

    @app.post("/v23/police/warrants")
    def v23_police_warrant(data: V23WarrantRequest, account=Depends(current_account), db=Depends(db_dep)):
        member = require_v23_capability(account, db, "police.investigate", "police", unit_id="investigations")
        target = require_same_server_target(account.id, data.target_account_id, db=db)
        if target.id == account.id:
            raise HTTPException(400, "لا يمكن إصدار أمر بحق حسابك")
        warrant = db.get(V23PoliceWarrant, target.id)
        now = int(time.time())
        if data.action == "issue":
            if warrant and warrant.active:
                raise HTTPException(409, "يوجد أمر بحث نشط لهذا الحساب")
            if warrant is None:
                warrant = V23PoliceWarrant(target_account_id=target.id, issued_by=account.id, reason=data.reason.strip(), severity=data.severity, active=True, created_at=now)
                db.add(warrant)
            else:
                warrant.issued_by = account.id; warrant.reason = data.reason.strip(); warrant.severity = data.severity; warrant.active = True; warrant.created_at = now; warrant.closed_by = None; warrant.closed_at = None
            profile = db.scalar(select(Profile).where(Profile.account_id == target.id))
            if profile:
                profile.wanted = data.severity
            record_action(db, member, account, "police.warrant.issue", target.id, f"severity={data.severity};reason={data.reason.strip()}", "active")
        else:
            if not warrant or not warrant.active:
                raise HTTPException(404, "لا يوجد أمر بحث نشط")
            warrant.active = False; warrant.closed_by = account.id; warrant.closed_at = now
            profile = db.scalar(select(Profile).where(Profile.account_id == target.id))
            if profile:
                profile.wanted = 0
            record_action(db, member, account, "police.warrant.close", target.id, f"reason={data.reason.strip()}", "closed")
        db.commit()
        return {"success": True, "target_account_id": target.id, "active": warrant.active, "severity": warrant.severity, "reason": warrant.reason}

    @app.get("/v23/police/warrants")
    def v23_police_warrants(account=Depends(current_account), db=Depends(db_dep)):
        require_v23_capability(account, db, "police.search", "police")
        rows = db.scalars(
            select(V23PoliceWarrant)
            .join(Account, Account.id == V23PoliceWarrant.target_account_id)
            .where(V23PoliceWarrant.active == True, Account.server_id == account.server_id)
            .order_by(V23PoliceWarrant.created_at.desc())
            .limit(100)
        ).all()
        return [{"target_account_id": row.target_account_id, "reason": row.reason, "severity": row.severity, "issued_by": row.issued_by, "created_at": row.created_at} for row in rows]

    @app.get("/v23/police/custody/me")
    def v23_police_custody_self(account=Depends(current_account), db=Depends(db_dep)):
        profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
        row = db.get(V23PoliceCustody, account.id)
        now = int(time.time())
        if row and row.status == "active" and row.expires_at <= now:
            row.status = "released"; row.released_at = now
            if profile: profile.jail_until = 0
            db.add(V23FactionRecord(faction_id="police", actor_account_id=row.booked_by, target_account_id=account.id, action_key="police.custody.auto_release", details=f"expired={row.expires_at};reason={row.reason}", status="released"))
            row = None
            db.commit()
        if row and row.status == "active" and row.expires_at > now:
            return {"active": True, "target_account_id": account.id, "reason": row.reason, "started_at": row.started_at, "expires_at": row.expires_at, "seconds_remaining": row.expires_at - now, "booked_by": row.booked_by}
        if profile and profile.jail_until > now:
            return {"active": True, "target_account_id": account.id, "reason": "حكم قضائي أو إجراء إداري مسجل", "started_at": None, "expires_at": profile.jail_until, "seconds_remaining": profile.jail_until - now, "authority": "court_or_admin"}
        return {"active": False, "target_account_id": account.id}

    @app.get("/v23/police/custody")
    def v23_police_custody_roster(account=Depends(current_account), db=Depends(db_dep)):
        require_v23_capability(account, db, "police.detain", "police")
        now = int(time.time())
        rows = db.scalars(
            select(V23PoliceCustody)
            .join(Account, Account.id == V23PoliceCustody.target_account_id)
            .where(
                V23PoliceCustody.status == "active",
                V23PoliceCustody.expires_at > now,
                Account.server_id == account.server_id,
            )
            .order_by(V23PoliceCustody.expires_at)
            .limit(100)
        ).all()
        return [{"target_account_id": row.target_account_id, "reason": row.reason, "started_at": row.started_at, "expires_at": row.expires_at, "seconds_remaining": row.expires_at - now, "booked_by": row.booked_by} for row in rows]

    @app.post("/v23/police/custody")
    def v23_police_custody_book(data: V23CustodyRequest, account=Depends(current_account), db=Depends(db_dep)):
        member = require_v23_capability(account, db, "police.detain", "police")
        target = require_same_server_target(account.id, data.target_account_id, db=db)
        if target.id == account.id:
            raise HTTPException(400, "لا يمكن توقيف حسابك بنفسك")
        now = int(time.time())
        profile = db.scalar(select(Profile).where(Profile.account_id == target.id).with_for_update())
        if profile and profile.jail_until > now:
            raise HTTPException(409, "اللاعب يقضي حكماً أو مدة توقيف نشطة بالفعل")
        row = db.get(V23PoliceCustody, target.id)
        if row and row.status == "active":
            raise HTTPException(409, "يوجد سجل توقيف نشط بالفعل")
        if profile is None:
            raise HTTPException(404, "ملف اللاعب غير موجود")
        expires = now + data.duration_seconds
        if row is None:
            row = V23PoliceCustody(target_account_id=target.id, booked_by=account.id, reason=data.reason.strip(), started_at=now, expires_at=expires, status="active")
            db.add(row)
        else:
            row.booked_by=account.id; row.reason=data.reason.strip(); row.started_at=now; row.expires_at=expires; row.status="active"; row.released_by=None; row.released_at=None
        profile.jail_until = expires
        record_action(db, member, account, "police.custody.book", target.id, f"duration={data.duration_seconds};reason={data.reason.strip()};expires={expires}", "active")
        db.commit()
        return {"success": True, "target_account_id": target.id, "started_at": now, "expires_at": expires, "duration_seconds": data.duration_seconds, "reason": data.reason.strip()}

    @app.post("/v23/police/custody/surrender")
    def v23_police_custody_surrender(account=Depends(current_account), db=Depends(db_dep)):
        profile = db.scalar(select(Profile).where(Profile.account_id == account.id).with_for_update())
        if not profile:
            raise HTTPException(404, "ملف اللاعب غير موجود")
        row = db.get(V23PoliceCustody, account.id)
        now = int(time.time())
        if row and row.status == "active" and row.expires_at > now:
            raise HTTPException(409, "لديك بالفعل سجل توقيف نشط")
        warrant = db.get(V23PoliceWarrant, account.id)
        active_warrant = bool(warrant and warrant.active)
        if not active_warrant and profile.jail_until <= now:
            raise HTTPException(403, "لا يوجد أمر بحث أو حكم سجن فعال يستوجب التسليم")
        if row is None:
            row = V23PoliceCustody(target_account_id=account.id, booked_by=account.id, reason="تسليم ذاتي لأمر بحث" if active_warrant else "تسليم ذاتي لحكم قضائي", started_at=now, expires_at=profile.jail_until if profile.jail_until > now else now + 300, status="active")
            db.add(row)
        else:
            row.booked_by=account.id; row.reason="تسليم ذاتي لأمر بحث" if active_warrant else "تسليم ذاتي لحكم قضائي"; row.started_at=now; row.expires_at=profile.jail_until if profile.jail_until > now else now + 300; row.status="active"; row.released_by=None; row.released_at=None
        profile.jail_until = row.expires_at
        if active_warrant:
            warrant.active=False; warrant.closed_by=account.id; warrant.closed_at=now
        db.add(V23FactionRecord(faction_id="police", actor_account_id=account.id, target_account_id=account.id, action_key="police.custody.surrender", details=f"reason={row.reason};expires={row.expires_at}", status="active"))
        db.commit()
        return {"success": True, "active": True, "expires_at": row.expires_at, "reason": row.reason}

    @app.post("/v23/police/custody/{target_account_id}/release")
    def v23_police_custody_release(target_account_id: int, account=Depends(current_account), db=Depends(db_dep)):
        member = require_v23_capability(account, db, "police.detain", "police")
        require_same_server_target(account.id, target_account_id, db=db)
        row = db.get(V23PoliceCustody, target_account_id)
        profile = db.scalar(select(Profile).where(Profile.account_id == target_account_id).with_for_update())
        if not profile:
            raise HTTPException(404, "ملف اللاعب غير موجود")
        now = int(time.time())
        if profile.jail_until <= now:
            if row and row.status == "active":
                row.status="released"; row.released_by=account.id; row.released_at=now
            raise HTTPException(409, "انتهت مدة الحكم بالفعل أو لا يوجد توقيف نشط")
        if row and row.status == "active":
            row.status="released"; row.released_by=account.id; row.released_at=now
        profile.jail_until = 0
        record_action(db, member, account, "police.custody.release", target_account_id, "إفراج مصرح به", "released")
        db.commit()
        return {"success": True, "target_account_id": target_account_id, "released_at": now}

    @app.get("/v23/factions/records")
    def v23_records(account=Depends(current_account), db=Depends(db_dep), limit: int = 50):
        member = membership_for(account, db)
        if not member and account.role not in ("owner", "administrator", "senior_admin"):
            raise HTTPException(403, "لا توجد عضوية فصيل")
        query = (
            select(V23FactionRecord)
            .join(Account, Account.id == V23FactionRecord.actor_account_id)
            .where(Account.server_id == account.server_id)
        )
        if member and member.rank < 10 and account.role not in ("owner", "administrator", "senior_admin"):
            query = query.where(V23FactionRecord.actor_account_id == account.id)
        elif member:
            query = query.where(V23FactionRecord.faction_id == member.faction_id)
        query = query.order_by(V23FactionRecord.id.desc()).limit(max(1, min(limit, 100)))
        rows = db.scalars(query).all()
        return [{"id": r.id, "faction_id": r.faction_id, "actor_account_id": r.actor_account_id, "target_account_id": r.target_account_id, "action": r.action_key, "details": r.details, "status": r.status, "created_at": r.created_at.isoformat()} for r in rows]

    @app.get("/v23/army/base/access")
    def v23_army_base_access(account=Depends(current_account), db=Depends(db_dep)):
        member = require_v23_capability(account, db, "army.base_access", "army", require_duty=False)
        record_action(db, member, account, "army.base.entry", None, "access_check=granted", "granted")
        db.commit()
        return {"allowed": True, "rank": member.rank, "unit_id": (db.get(FactionMemberUnit, account.id).unit_id if db.get(FactionMemberUnit, account.id) else "general"), "zones": definitions["army"]["facility"]["floors"]}

    @app.post("/v23/army/missions")
    def v23_army_mission(data: V23ArmyMission, account=Depends(current_account), db=Depends(db_dep)):
        member = require_v23_capability(account, db, "army.mission", "army")
        cert = db.scalar(select(V23FactionTraining).where(V23FactionTraining.account_id == account.id, V23FactionTraining.course_id == "army_basic", V23FactionTraining.passed == True))
        if not cert:
            raise HTTPException(403, "اجتياز التدريب العسكري الأساسي مطلوب")
        row = record_action(db, member, account, "army.mission." + data.mission_id, None, data.summary.strip())
        db.commit(); db.refresh(row)
        return {"success": True, "mission_id": data.mission_id, "record_id": row.id, "status": row.status, "note": "مهمة Roleplay داخل اللعبة فقط"}

    # V95: squad-based Army operations with server-owned stages and command review.
    army_operation_catalog = {
        "base_security": {"name":"تأمين القاعدة", "unit":"base_security", "min_rank":1, "course":"army_security", "stages":["briefing","checkpoint","perimeter_patrol","debrief"], "stage_names":["إحاطة المهمة","تفعيل نقطة التفتيش","دورية محيط القاعدة","تسليم التقرير"], "max_members":4},
        "training_exercise": {"name":"تمرين ميداني", "unit":"training", "min_rank":1, "course":"army_basic", "stages":["safety_briefing","practical_drill","instructor_review"], "stage_names":["إحاطة السلامة","تنفيذ التدريب","تقييم المدرب"], "max_members":6},
        "logistics": {"name":"قافلة إمداد", "unit":"logistics", "min_rank":2, "course":"army_logistics", "stages":["load_manifest","dispatch_convoy","delivery_confirmation","return_inventory"], "stage_names":["مطابقة الحمولة","انطلاق القافلة","تأكيد التسليم","إرجاع العهدة"], "max_members":4},
        "search_and_rescue": {"name":"بحث وإنقاذ مدني", "unit":"infantry", "min_rank":2, "course":"army_field_first_aid", "stages":["incident_briefing","search_area","assist_civilians","ems_handover"], "stage_names":["إحاطة البلاغ","تمشيط المنطقة","تقديم المساعدة","تسليم الحالة للإسعاف"], "max_members":6},
        "joint_ceremony": {"name":"تأمين فعالية رسمية مشتركة", "unit":"operations", "min_rank":4, "course":"army_operations", "stages":["command_briefing","site_sweep","joint_coordination","event_closeout"], "stage_names":["إحاطة القيادة","تجهيز الموقع","التنسيق مع الفصائل","إغلاق الفعالية"], "max_members":8},
    }
    class V95ArmyOperationStart(BaseModel):
        mission_id: str = Field(pattern="^(base_security|training_exercise|logistics|search_and_rescue|joint_ceremony)$")
        briefing: str = Field(min_length=8, max_length=1000)
    class V95ArmyOperationStage(BaseModel):
        stage_id: str = Field(min_length=3, max_length=48)
        note: str = Field(min_length=8, max_length=500)
    class V95ArmyOperationReport(BaseModel):
        report: str = Field(min_length=30, max_length=3000)
    class V95ArmyOperationReview(BaseModel):
        decision: str = Field(pattern="^(approve|reject)$")
        note: str = Field(min_length=8, max_length=1000)

    # FastAPI resolves postponed annotations against the module namespace.
    # These schemas are declared inside install(), so publish them before the
    # route decorators inspect the `data` annotations.
    globals().update({
        "V95ArmyOperationStart": V95ArmyOperationStart,
        "V95ArmyOperationStage": V95ArmyOperationStage,
        "V95ArmyOperationReport": V95ArmyOperationReport,
        "V95ArmyOperationReview": V95ArmyOperationReview,
    })

    def _v95_army_operation_same_server(db, operation, account) -> bool:
        leader = db.get(Account, operation.leader_account_id)
        return bool(
            operation.server_id == account.server_id
            and leader
            and leader.server_id == account.server_id
        )

    @app.get("/v95/army/operations/catalog")
    def v95_army_operation_catalog(account=Depends(current_account), db=Depends(db_dep)):
        member = require_v23_capability(account, db, "army.base_access", "army", require_duty=False)
        unit = db.get(FactionMemberUnit, account.id)
        unit_id = unit.unit_id if unit else "general"
        passed = {row.course_id for row in db.scalars(select(V23FactionTraining).where(V23FactionTraining.account_id == account.id, V23FactionTraining.passed == True)).all()}
        return {"unit_id":unit_id, "operations":[{"id":key, **cfg, "eligible":member.rank >= cfg["min_rank"] and unit_id == cfg["unit"] and cfg["course"] in passed} for key,cfg in army_operation_catalog.items()]}

    @app.post("/v95/army/operations")
    def v95_army_operation_start(data: V95ArmyOperationStart, account=Depends(current_account), db=Depends(db_dep)):
        member = require_v23_capability(account, db, "army.mission", "army")
        cfg = army_operation_catalog[data.mission_id]
        unit = db.get(FactionMemberUnit, account.id)
        unit_id = unit.unit_id if unit else "general"
        if member.rank < cfg["min_rank"] or unit_id != cfg["unit"]:
            raise HTTPException(403, "رتبتك أو وحدتك لا تسمح بهذه العملية")
        if not db.scalar(select(V23FactionTraining.id).where(V23FactionTraining.account_id == account.id, V23FactionTraining.course_id == cfg["course"], V23FactionTraining.passed == True)):
            raise HTTPException(403, "يجب اجتياز الدورة المطلوبة قبل استلام العملية")
        # Serialize concurrent starts for the same character on PostgreSQL.
        db.scalar(select(Account.id).where(Account.id == account.id).with_for_update())
        active_member = db.scalar(select(V23ArmyOperationMember).join(V23ArmyOperation, V23ArmyOperation.id == V23ArmyOperationMember.operation_id).where(V23ArmyOperationMember.account_id == account.id, V23ArmyOperation.server_id == account.server_id, V23ArmyOperation.status.in_(["active", "pending_review"])).limit(1))
        if active_member:
            raise HTTPException(409, "لديك عملية عسكرية نشطة أو بانتظار المراجعة")
        now = int(time.time())
        operation = V23ArmyOperation(server_id=account.server_id, leader_account_id=account.id, unit_id=unit_id, mission_id=data.mission_id, status="active", briefing=data.briefing.strip(), created_at=now)
        db.add(operation); db.flush()
        db.add(V23ArmyOperationMember(operation_id=operation.id, account_id=account.id, joined_at=now, is_leader=True))
        record_action(db, member, account, "army.operation.started", None, f"operation={operation.id};mission={data.mission_id};unit={unit_id}", "active")
        db.commit(); db.refresh(operation)
        return {"success":True,"operation_id":operation.id,"mission_id":operation.mission_id,"status":operation.status,"next_stage":cfg["stages"][0],"stage_name":cfg["stage_names"][0],"max_members":cfg["max_members"]}

    @app.post("/v95/army/operations/{operation_id}/join")
    def v95_army_operation_join(operation_id:int, account=Depends(current_account), db=Depends(db_dep)):
        member = require_v23_capability(account, db, "army.base_access", "army")
        operation = db.scalar(select(V23ArmyOperation).where(V23ArmyOperation.id == operation_id, V23ArmyOperation.server_id == account.server_id).with_for_update())
        if not operation or operation.status != "active":
            raise HTTPException(404, "العملية غير متاحة للانضمام")
        if not _v95_army_operation_same_server(db, operation, account):
            raise HTTPException(404, "العملية غير متاحة على هذا الخادم")
        unit = db.get(FactionMemberUnit, account.id)
        unit_id = unit.unit_id if unit else "general"
        cfg = army_operation_catalog[operation.mission_id]
        if unit_id != operation.unit_id or member.rank < cfg["min_rank"]:
            raise HTTPException(403, "يجب أن تكون من الوحدة والرتبة المؤهلة للعملية")
        if not db.scalar(select(V23FactionTraining.id).where(V23FactionTraining.account_id == account.id, V23FactionTraining.course_id == cfg["course"], V23FactionTraining.passed == True)):
            raise HTTPException(403, "يجب أن تجتاز الدورة المطلوبة قبل الانضمام إلى العملية")
        if db.scalar(select(V23ArmyOperationMember.id).where(V23ArmyOperationMember.operation_id == operation_id, V23ArmyOperationMember.account_id == account.id)):
            raise HTTPException(409, "أنت عضو بالفعل في هذه العملية")
        # A character cannot join two concurrent operations from parallel requests.
        db.scalar(select(Account.id).where(Account.id == account.id).with_for_update())
        active_member = db.scalar(select(V23ArmyOperationMember).join(V23ArmyOperation, V23ArmyOperation.id == V23ArmyOperationMember.operation_id).where(V23ArmyOperationMember.account_id == account.id, V23ArmyOperation.server_id == account.server_id, V23ArmyOperation.status.in_(["active", "pending_review"])).limit(1))
        if active_member:
            raise HTTPException(409, "أنت مشارك في عملية أخرى")
        count = len(db.scalars(select(V23ArmyOperationMember.id).where(V23ArmyOperationMember.operation_id == operation_id)).all())
        if count >= cfg["max_members"]:
            raise HTTPException(409, "اكتمل عدد أفراد فريق العملية")
        db.add(V23ArmyOperationMember(operation_id=operation_id, account_id=account.id, joined_at=int(time.time()), is_leader=False))
        record_action(db, member, account, "army.operation.joined", operation.leader_account_id, f"operation={operation.id}", "active")
        db.commit()
        return {"success":True,"operation_id":operation.id,"members":count+1}

    @app.post("/v95/army/operations/{operation_id}/stage")
    def v95_army_operation_stage(operation_id:int, data:V95ArmyOperationStage, account=Depends(current_account), db=Depends(db_dep)):
        member = require_v23_capability(account, db, "army.mission", "army")
        operation = db.scalar(select(V23ArmyOperation).where(V23ArmyOperation.id == operation_id, V23ArmyOperation.server_id == account.server_id).with_for_update())
        if not operation or operation.status != "active":
            raise HTTPException(404, "العملية غير نشطة")
        if not _v95_army_operation_same_server(db, operation, account):
            raise HTTPException(404, "العملية غير متاحة على هذا الخادم")
        participant = db.scalar(select(V23ArmyOperationMember).where(V23ArmyOperationMember.operation_id == operation_id, V23ArmyOperationMember.account_id == account.id))
        if not participant:
            raise HTTPException(403, "لست عضواً في فريق هذه العملية")
        cfg = army_operation_catalog[operation.mission_id]
        index = operation.completed_stages
        if index >= len(cfg["stages"]) or data.stage_id != cfg["stages"][index]:
            raise HTTPException(409, "يجب تنفيذ المرحلة التالية المحددة من الخادم")
        now = int(time.time())
        if operation.last_stage_at and now - operation.last_stage_at < 10:
            raise HTTPException(429, "انتظر قبل تسجيل المرحلة التالية")
        operation.completed_stages += 1
        operation.last_stage_at = now
        record_action(db, member, account, "army.operation.stage", operation.leader_account_id, f"operation={operation.id};stage={data.stage_id};note={data.note.strip()}", "completed")
        db.commit()
        next_index = operation.completed_stages
        return {"success":True,"completed_stages":operation.completed_stages,"required_stages":len(cfg["stages"]),"next_stage":cfg["stages"][next_index] if next_index < len(cfg["stages"]) else None,"next_stage_name":cfg["stage_names"][next_index] if next_index < len(cfg["stage_names"]) else None}

    @app.post("/v95/army/operations/{operation_id}/report")
    def v95_army_operation_report(operation_id:int, data:V95ArmyOperationReport, account=Depends(current_account), db=Depends(db_dep)):
        member = require_v23_capability(account, db, "army.mission", "army")
        operation = db.scalar(select(V23ArmyOperation).where(V23ArmyOperation.id == operation_id, V23ArmyOperation.server_id == account.server_id).with_for_update())
        if not operation or operation.status != "active":
            raise HTTPException(404, "العملية غير نشطة")
        if not _v95_army_operation_same_server(db, operation, account):
            raise HTTPException(404, "العملية غير متاحة على هذا الخادم")
        participant = db.scalar(select(V23ArmyOperationMember.id).where(V23ArmyOperationMember.operation_id == operation_id, V23ArmyOperationMember.account_id == account.id))
        if not participant:
            raise HTTPException(403, "لست عضواً في فريق هذه العملية")
        cfg = army_operation_catalog[operation.mission_id]
        if operation.completed_stages != len(cfg["stages"]):
            raise HTTPException(409, "لا يمكن رفع التقرير قبل إكمال جميع مراحل العملية")
        operation.report = data.report.strip()
        operation.status = "pending_review"
        operation.submitted_at = int(time.time())
        record_action(db, member, account, "army.operation.submitted", operation.leader_account_id, f"operation={operation.id};report={data.report.strip()}", "pending_review")
        db.commit()
        return {"success":True,"operation_id":operation.id,"status":operation.status}

    @app.post("/v95/army/operations/{operation_id}/cancel")
    def v95_army_operation_cancel(operation_id:int, account=Depends(current_account), db=Depends(db_dep)):
        member = require_v23_capability(account, db, "army.base_access", "army")
        operation = db.scalar(select(V23ArmyOperation).where(V23ArmyOperation.id == operation_id, V23ArmyOperation.server_id == account.server_id).with_for_update())
        if not operation or operation.status != "active":
            raise HTTPException(404, "لا توجد عملية نشطة لإلغائها")
        if not _v95_army_operation_same_server(db, operation, account):
            raise HTTPException(404, "العملية غير متاحة على هذا الخادم")
        if operation.leader_account_id != account.id and member.rank < 11:
            raise HTTPException(403, "إلغاء العملية متاح لقائدها أو القيادة العليا فقط")
        operation.status = "cancelled"
        operation.review_note = "تم إلغاء العملية بواسطة " + str(account.id)
        operation.reviewed_by = account.id
        operation.reviewed_at = int(time.time())
        record_action(db, member, account, "army.operation.cancelled", operation.leader_account_id, f"operation={operation.id}", "cancelled")
        db.commit()
        return {"success":True,"operation_id":operation.id,"status":"cancelled"}

    @app.get("/v95/army/operations/me")
    def v95_army_operations_me(account=Depends(current_account), db=Depends(db_dep)):
        require_v23_capability(account, db, "army.base_access", "army", require_duty=False)
        rows = db.scalars(select(V23ArmyOperation).join(V23ArmyOperationMember, V23ArmyOperationMember.operation_id == V23ArmyOperation.id).where(V23ArmyOperationMember.account_id == account.id, V23ArmyOperation.server_id == account.server_id).order_by(V23ArmyOperation.id.desc()).limit(30)).all()
        return [{"id":r.id,"mission_id":r.mission_id,"status":r.status,"unit_id":r.unit_id,"completed_stages":r.completed_stages,"required_stages":len(army_operation_catalog[r.mission_id]["stages"]),"leader_account_id":r.leader_account_id,"created_at":r.created_at,"report":r.report} for r in rows]

    @app.get("/v95/army/operations/pending")
    def v95_army_operations_pending(account=Depends(current_account), db=Depends(db_dep)):
        require_v23_capability(account, db, "army.command", "army")
        rows = db.scalars(
            select(V23ArmyOperation)
            .join(Account, Account.id == V23ArmyOperation.leader_account_id)
            .where(
                V23ArmyOperation.status == "pending_review",
                V23ArmyOperation.server_id == account.server_id,
                Account.server_id == account.server_id,
            )
            .order_by(V23ArmyOperation.submitted_at.asc())
            .limit(100)
        ).all()
        return [{"id":r.id,"mission_id":r.mission_id,"leader_account_id":r.leader_account_id,"unit_id":r.unit_id,"report":r.report,"submitted_at":r.submitted_at} for r in rows]

    @app.post("/v95/army/operations/{operation_id}/review")
    def v95_army_operation_review(operation_id:int, data:V95ArmyOperationReview, account=Depends(current_account), db=Depends(db_dep)):
        commander = require_v23_capability(account, db, "army.command", "army")
        operation = db.scalar(select(V23ArmyOperation).where(V23ArmyOperation.id == operation_id, V23ArmyOperation.server_id == account.server_id).with_for_update())
        if not operation or operation.status != "pending_review":
            raise HTTPException(404, "لا توجد عملية بانتظار المراجعة")
        if not _v95_army_operation_same_server(db, operation, account):
            raise HTTPException(404, "العملية غير متاحة على هذا الخادم")
        if operation.leader_account_id == account.id:
            raise HTTPException(403, "لا يمكنك مراجعة عملية كنت قائدها")
        operation.status = "approved" if data.decision == "approve" else "rejected"
        operation.review_note = data.note.strip()
        operation.reviewed_by = account.id
        operation.reviewed_at = int(time.time())
        points_per_member = 0
        if data.decision == "approve":
            rewards = {
                "base_security": 40,
                "training_exercise": 50,
                "logistics": 45,
                "search_and_rescue": 60,
                "joint_ceremony": 35,
            }
            points_per_member = rewards.get(operation.mission_id, 0)
            participants = db.scalars(
                select(V23ArmyOperationMember)
                .join(Account, Account.id == V23ArmyOperationMember.account_id)
                .where(
                    V23ArmyOperationMember.operation_id == operation.id,
                    Account.server_id == operation.server_id,
                )
                .order_by(V23ArmyOperationMember.account_id)
            ).all()
            for participant in participants:
                participant_membership = db.get(FactionMembership, participant.account_id)
                participant_rank = max(0, min(13, int(participant_membership.rank) - 1)) if participant_membership else -1
                award_task_points(
                    db, service_point_balances, service_point_ledger,
                    participant.account_id, "army",
                    -(10_000_000_000 + operation.id * 1000 + participant.account_id),
                    points_per_member, "army_operation:" + operation.mission_id,
                    rank_number=participant_rank,
                )
        record_action(db, commander, account, "army.operation.review." + data.decision, operation.leader_account_id, f"operation={operation.id};note={data.note.strip()};points_per_member={points_per_member}", operation.status)
        db.commit()
        return {"success":True,"operation_id":operation.id,"status":operation.status,"review_note":operation.review_note,"points_per_member":points_per_member}

    @app.get("/v23/army/armory")
    def v23_armory(account=Depends(current_account), db=Depends(db_dep)):
        require_v23_capability(account, db, "army.armory.read", "army", require_duty=False)
        defaults = {"medical_kit": 40, "radio": 20, "protective_gear": 30, "training_kit": 25, "supply_crate": 50}
        for item_id, quantity in defaults.items():
            faction_stock_row(db, account.server_id, "army", item_id, quantity)
        db.commit()
        rows = db.scalars(select(V23FactionStock).where(
            V23FactionStock.server_id == account.server_id,
            V23FactionStock.faction_id == "army",
        ).order_by(V23FactionStock.item_id)).all()
        return {"faction_id": "army", "items": [{"item_id": r.item_id, "quantity": r.quantity} for r in rows], "catalog": ["medical_kit", "radio", "protective_gear", "training_kit", "supply_crate"]}

    @app.post("/v23/army/armory")
    def v23_armory_change(data: V23ArmoryChange, account=Depends(current_account), db=Depends(db_dep)):
        cap = "army.armory.withdraw" if data.action == "issue" else "army.armory.read"
        member = require_v23_capability(account, db, cap, "army")
        row = faction_stock_row(db, account.server_id, "army", data.item_id, 0)
        lease = db.scalar(select(V23ArmyEquipmentLease).where(
            V23ArmyEquipmentLease.account_id == account.id,
            V23ArmyEquipmentLease.item_id == data.item_id,
        ).with_for_update())
        now = int(time.time())
        if data.action == "issue":
            if lease and lease.active:
                raise HTTPException(409, "لديك عهدة نشطة من هذا العنصر؛ أعدها قبل طلب كمية أخرى")
            if row.quantity < data.quantity:
                raise HTTPException(409, "الكمية غير متوفرة في المستودع")
            row.quantity -= data.quantity
            if lease is None:
                lease = V23ArmyEquipmentLease(
                    account_id=account.id, item_id=data.item_id, quantity=data.quantity,
                    active=True, issued_at=now, returned_at=None,
                )
                db.add(lease)
            else:
                lease.quantity = data.quantity
                lease.active = True
                lease.issued_at = now
                lease.returned_at = None
        else:
            if lease is None or not lease.active or lease.quantity < data.quantity:
                raise HTTPException(409, "لا توجد عهدة نشطة بهذه الكمية لإرجاعها")
            if row is None:
                raise HTTPException(409, "سجل مخزون المستودع غير موجود")
            row.quantity += data.quantity
            lease.quantity -= data.quantity
            if lease.quantity == 0:
                lease.active = False
                lease.returned_at = now
        row.updated_at = datetime.now(timezone.utc)
        record_action(
            db, member, account, "army.armory." + data.action, None,
            f"{data.item_id};quantity={data.quantity};lease_remaining={lease.quantity}",
        )
        db.commit()
        return {
            "success": True, "item_id": data.item_id, "action": data.action,
            "quantity": row.quantity, "issued_quantity": lease.quantity,
            "lease_active": lease.active,
        }

    @app.post("/v23/army/permits")
    def v23_army_permit(data: V23Permit, account=Depends(current_account), db=Depends(db_dep)):
        member = require_v23_capability(account, db, "army.permit.manage", "army")
        require_same_server_target(account.id, data.account_id, db=db)
        target = db.get(FactionMembership, data.account_id)
        if not target or target.faction_id != "army":
            raise HTTPException(400, "المستفيد يجب أن يكون عضواً في الجيش")
        expires = int(time.time()) + data.duration_hours * 3600
        permit = FactionVehiclePermit(account_id=data.account_id, vehicle_class=data.vehicle_class, granted_by=account.id, expires_at=expires, active=True)
        db.add(permit); record_action(db, member, account, "army.permit.vehicle", data.account_id, f"{data.vehicle_class};expires={expires}")
        db.commit(); db.refresh(permit)
        return {"success": True, "permit_id": permit.id, "expires_at": expires}

    guard_rooms = {"ground_lobby": 0, "vehicle_garage": 0, "armory": 0, "command_office": 1, "operations_room": 1, "unit_office": 1, "ceremony_hall": 2, "official_meeting": 2, "commander_office": 2}
    @app.get("/v23/guard/headquarters")
    def v23_guard_hq(account=Depends(current_account), db=Depends(db_dep)):
        member = membership_for(account, db)
        if not member or member.faction_id != "republican_guard":
            raise HTTPException(403, "عضوية الحرس الجمهوري مطلوبة")
        floors = [0]
        if member.rank >= definitions["republican_guard"]["caps"]["guard.floor_1"]:
            floors.append(1)
        if member.rank >= definitions["republican_guard"]["caps"]["guard.floor_2"]:
            floors.append(2)
        rooms = [{"id": key, "floor": floor, "allowed": floor == 0 or (floor == 1 and member.rank >= 2) or (floor == 2 and member.rank >= 10)} for key, floor in guard_rooms.items()]
        return {"facility": definitions["republican_guard"]["facility"], "floors": floors, "rooms": rooms, "uniform": definitions["republican_guard"]["uniforms"][min(member.rank - 1, len(definitions["republican_guard"]["uniforms"]) - 1)]}

    @app.post("/v23/guard/entry-permits")
    def v23_guard_entry_permit(data: V23GuardAccess, account=Depends(current_account), db=Depends(db_dep)):
        member = require_v23_capability(account, db, "guard.command", "republican_guard")
        allowed_floor = 0 if data.floor == 0 else (1 if data.floor == 1 else 10)
        if member.rank < allowed_floor or guard_rooms.get(data.room_id) != data.floor:
            raise HTTPException(403, "لا تملك صلاحية إصدار تصريح لهذا الطابق أو الغرفة")
        if data.visitor_account_id:
            require_same_server_target(account.id, data.visitor_account_id, db=db)
        row = record_action(db, member, account, "guard.entry_permit", data.visitor_account_id, f"floor={data.floor};room={data.room_id};reason={data.reason.strip()}", "issued")
        db.commit(); db.refresh(row)
        return {"success": True, "permit_record_id": row.id, "floor": data.floor, "room_id": data.room_id, "visitor_account_id": data.visitor_account_id}

    @app.post("/v23/guard/missions")
    def v23_guard_mission(data: V23TargetAction, account=Depends(current_account), db=Depends(db_dep)):
        actions = {"protect_person": "guard.protect_person", "convoy": "guard.convoy", "checkpoint": "guard.checkpoint", "building_guard": "guard.building", "escort": "guard.protect_person"}
        cap = actions.get(data.action)
        if not cap:
            raise HTTPException(400, "مهمة الحرس غير معروفة")
        member = require_v23_capability(account, db, cap, "republican_guard")
        if data.target_account_id:
            require_same_server_target(account.id, data.target_account_id, db=db)
        course = "guard_convoy" if data.action in ("convoy", "escort") else "guard_security"
        trained = db.scalar(select(V23FactionTraining).where(V23FactionTraining.account_id == account.id, V23FactionTraining.course_id == course, V23FactionTraining.passed == True))
        if not trained:
            raise HTTPException(403, "اجتياز الدورة المناسبة مطلوب قبل تنفيذ المهمة")
        row = record_action(db, member, account, "guard.mission." + data.action, data.target_account_id, data.details.strip())
        db.commit(); db.refresh(row)
        return {"success": True, "record_id": row.id, "mission": data.action, "status": row.status}

    @app.get("/v23/hospital/facilities")
    def v23_hospital_facilities():
        return {"facility": definitions["ems"]["facility"], "rooms": [{"id": "reception", "name": "الاستقبال والفرز", "access": "public"}, {"id": "first_aid", "name": "الإسعاف الأولي", "access": "staff"}, {"id": "treatment", "name": "غرف العلاج", "access": "staff"}, {"id": "emergency", "name": "الإنعاش والطوارئ", "access": "ems.revive"}, {"id": "inpatient", "name": "التنويم", "access": "staff"}, {"id": "ambulance_bay", "name": "مركز الإسعاف", "access": "ems.transport"}]}

    @app.post("/v23/ems/intake")
    def v23_ems_intake(data: V23MedicalIntake, account=Depends(current_account), db=Depends(db_dep)):
        member = require_v23_capability(account, db, "ems.patient_intake", "ems")
        target = require_same_server_target(account.id, data.target_account_id, db=db)
        record = record_action(db, member, account, "ems.patient_intake", target.id, f"triage={data.triage};symptoms={data.symptoms.strip()}")
        db.commit(); db.refresh(record)
        return {"success": True, "patient_id": target.id, "triage": data.triage, "record_id": record.id, "status": record.status}

    @app.post("/v23/ems/treat")
    def v23_ems_treat(data: V23MedicalAction, account=Depends(current_account), db=Depends(db_dep)):
        member = require_v23_capability(account, db, "ems.treat", "ems")
        course = db.scalar(select(V23FactionTraining).where(V23FactionTraining.account_id == account.id, V23FactionTraining.course_id == "ems_first_aid", V23FactionTraining.passed == True))
        if not course:
            raise HTTPException(403, "اجتياز الإسعاف الأولي مطلوب")
        if not db.get(Account, data.target_account_id):
            raise HTTPException(404, "المريض غير موجود")
        require_nearby_player(account.id, data.target_account_id, 12.0, db=db)
        state = db.get(MedicalState, data.target_account_id)
        if not state:
            state = MedicalState(account_id=data.target_account_id, health=100, is_down=False); db.add(state)
        state.health = min(100, max(state.health, 1) + 30)
        state.is_down = state.health <= 0
        state.updated_at = datetime.now(timezone.utc)
        row = record_action(db, member, account, "ems.treat", data.target_account_id, data.details.strip())
        db.commit()
        return {"success": True, "patient_id": data.target_account_id, "health": state.health, "record_id": row.id}

    @app.post("/v23/ems/revive")
    def v23_ems_revive(data: V23MedicalAction, account=Depends(current_account), db=Depends(db_dep)):
        member = require_v23_capability(account, db, "ems.revive", "ems")
        course = db.scalar(select(V23FactionTraining).where(V23FactionTraining.account_id == account.id, V23FactionTraining.course_id == "ems_advanced", V23FactionTraining.passed == True))
        if not course:
            raise HTTPException(403, "اجتياز تأهيل الطوارئ المتقدم مطلوب")
        if not db.get(Account, data.target_account_id):
            raise HTTPException(404, "المريض غير موجود")
        require_nearby_player(account.id, data.target_account_id, 12.0, db=db)
        state = db.get(MedicalState, data.target_account_id)
        if not state:
            state = MedicalState(account_id=data.target_account_id, health=50, is_down=False); db.add(state)
        state.health, state.is_down, state.updated_at = 50, False, datetime.now(timezone.utc)
        row = record_action(db, member, account, "ems.revive", data.target_account_id, data.details.strip())
        db.commit()
        return {"success": True, "patient_id": data.target_account_id, "health": 50, "record_id": row.id}

    @app.post("/v23/ems/transport")
    def v23_ems_transport(data: V23MedicalAction, account=Depends(current_account), db=Depends(db_dep)):
        member = require_v23_capability(account, db, "ems.transport", "ems")
        require_same_server_target(account.id, data.target_account_id, db=db)
        row = record_action(db, member, account, "ems.transport", data.target_account_id, data.details.strip() or "destination=hospital")
        db.commit(); db.refresh(row)
        return {"success": True, "transport_record_id": row.id, "patient_id": data.target_account_id, "destination": "hospital"}

    @app.get("/v23/factions/attendance")
    def v23_attendance(account=Depends(current_account), db=Depends(db_dep), limit: int = 50):
        member = membership_for(account, db)
        if not member:
            raise HTTPException(403, "لا توجد عضوية فصيل")
        query = (
            select(V23FactionAttendance)
            .join(Account, Account.id == V23FactionAttendance.account_id)
            .where(
                Account.server_id == account.server_id,
                V23FactionAttendance.account_id == account.id,
            )
        )
        if member.rank >= 10:
            query = query.where(V23FactionAttendance.faction_id == member.faction_id)
        query = query.order_by(V23FactionAttendance.id.desc()).limit(max(1, min(limit, 100)))
        rows = db.scalars(query).all()
        return [{"account_id": r.account_id, "faction_id": r.faction_id, "started_at": r.started_at, "ended_at": r.ended_at, "duration_seconds": r.duration_seconds} for r in rows]

    # Extend only the faction-owned list; SWAT vehicles remain attached to Police and require its unit.
    new_vehicles = {
        "police_interceptor": {"name": "Police Interceptor", "price": 0, "category": "police", "faction": "police", "seats": 5, "max_speed": 55, "acceleration": 12.0, "fuel_rate": 1.0},
        "police_traffic_bike": {"name": "Traffic Motorcycle", "price": 0, "category": "police", "faction": "police", "seats": 2, "max_speed": 58, "acceleration": 14.0, "fuel_rate": 0.5},
        "swat_suv": {"name": "SWAT Response SUV", "price": 0, "category": "swat", "faction": "police", "seats": 5, "max_speed": 48, "acceleration": 10.0, "fuel_rate": 1.1},
        "army_humvee": {"name": "Army Field Utility", "price": 0, "category": "army", "faction": "army", "seats": 6, "max_speed": 43, "acceleration": 9.0, "fuel_rate": 1.2},
        "army_supply_truck": {"name": "Army Supply Truck", "price": 0, "category": "army", "faction": "army", "seats": 8, "max_speed": 33, "acceleration": 6.0, "fuel_rate": 1.6},
        "guard_motorcade": {"name": "Guard Motorcade Sedan", "price": 0, "category": "republican_guard", "faction": "republican_guard", "seats": 5, "max_speed": 48, "acceleration": 11.0, "fuel_rate": 1.0},
        "ems_response": {"name": "EMS Response Vehicle", "price": 0, "category": "ambulance", "faction": "ems", "seats": 4, "max_speed": 48, "acceleration": 10.0, "fuel_rate": 0.95},
    }
    VEHICLE_CATALOG.update(new_vehicles)
    FACTION_FLEET["police"] += ["police_interceptor", "police_traffic_bike", "swat_suv"]
    FACTION_FLEET["army"] += ["army_humvee", "army_supply_truck"]
    FACTION_FLEET["republican_guard"] += ["guard_motorcade"]
    FACTION_FLEET["ems"] += ["ems_response"]

    # Rank-based permits for army and guard are checked by server APIs; FactionApplication remains admin-reviewed.
    def sync_unit_catalog():
        return None
    ns["v23_faction_defs_installed"] = True
