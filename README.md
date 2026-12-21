# WISE CITY RP

**مشروع لعب أدوار ثلاثي الأبعاد بعالم مفتوح — Godot 4.7 / Android-first**

WISE CITY RP مشروع مستقل قيد التطوير، يهدف إلى بناء تجربة Multiplayer Roleplay عربية بواجهة RTL وعالم حضري متصل وأنظمة اقتصاد ومركبات وفصائل وخدمات مدنية. هذا المستودع هو مصدر المشروع؛ لا يحتوي على أصول أو شيفرات OneState.

> **الحالة:** Development / Pre-release. وجود الأنظمة أو اختبارات العقود لا يعني أن جميعها مكتملة داخل اللعبة أو أن الخوادم الإنتاجية أو إصدار Android النهائي جاهزة. راجع [بوابة الإصدار](docs/BETA_RELEASE_GATE_V63_AR.md) وآخر نتائج GitHub Actions قبل اعتماد أي نسخة.

## المحتويات

- [نظرة عامة](#نظرة-عامة)
- [التقنيات](#التقنيات)
- [خريطة المستودع](#خريطة-المستودع)
- [تشغيل المشروع](#تشغيل-المشروع)
- [الاختبارات والتحقق](#الاختبارات-والتحقق)
- [إعداد الخادم](#إعداد-الخادم)
- [بناء Android](#بناء-android)
- [قواعد تنظيم الملفات](#قواعد-تنظيم-الملفات)
- [الأمان والمساهمات](#الأمان-والمساهمات)
- [الوثائق](#الوثائق)

## نظرة عامة

- عميل لعبة ثلاثي الأبعاد مبني على Godot، مع إعداد عرض محمول باستخدام GL Compatibility.
- واجهات عربية واتجاه RTL وتجربة مصممة أساساً لشاشات Android.
- أنظمة لعب تشمل الحسابات والشخصيات والفصائل والدردشة والمركبات والعقارات والمخزون والاقتصاد والوظائف.
- Backend مبني على FastAPI وSQLAlchemy، مع SQLite للتطوير ودعم PostgreSQL لبيئات الإنتاج.
- اختبارات Python وGDScript وفحوص عقود المصدر، إضافة إلى مسارات GitHub Actions للبناء والتحقق.

## التقنيات

| الطبقة | التقنية |
|---|---|
| Game client | Godot 4.7.x، GDScript، Scenes/Resources |
| Rendering | GL Compatibility |
| Backend API | Python، FastAPI، Pydantic |
| Persistence | SQLAlchemy، SQLite للتطوير، PostgreSQL للإنتاج |
| Realtime / supporting services | WebSocket، إعدادات Redis وLiveKit حسب الخدمة |
| Android | Godot Android export، ARM64 حسب إعدادات التصدير |
| Quality | pytest، سكربتات Python، اختبارات Godot، GitHub Actions |

لا تعتبر أي خدمة خارجية مفعّلة لمجرد وجود ملف إعداد لها؛ يلزم عنوان خدمة وأسرار صالحة واختبار اتصال فعلي.

## خريطة المستودع

```text
.
├── assets/                 # الصور والخامات والنماذج والموارد الفنية
├── audio/                  # موارد الصوت ومزج الصوت
├── backend/
│   ├── app/                # تطبيق API ومنطق الخادم
│   ├── migrations/         # ترحيلات قاعدة البيانات
│   ├── sql/                # SQL ومخططات مساعدة
│   ├── deploy/             # ملفات النشر
│   └── tests/              # اختبارات Backend ومشغّل العزل
├── data/                   # كتالوجات وبيانات اللعبة
├── docs/                   # الهندسة، التشغيل، التدقيق، وسجل التغييرات
├── resources/              # موارد Godot القابلة لإعادة الاستخدام
├── scenes/                 # مشاهد Godot
├── scripts/
│   ├── systems/            # أنظمة اللعب والخدمات المحلية
│   ├── ui/                 # واجهات المستخدم
│   ├── factions/           # منطق الفصائل
│   ├── assets/             # تكاملات/مصانع الأصول
│   ├── audio/              # منطق الصوت
│   └── tools/              # أدوات مساعدة داخل المشروع
├── tests/                  # اختبارات تكامل Godot وعقود Python
├── tools/                  # أدوات التدقيق والاستيراد والبناء
├── voice/                  # إعدادات خدمات الصوت
├── .github/workflows/      # CI وبناء Android وفحوص الأنظمة
├── project.godot           # إعدادات مشروع Godot
└── export_presets.cfg      # إعدادات تصدير المنصات
```

تفاصيل المسؤوليات وقواعد النقل موجودة في [دليل بنية المشروع](docs/PROJECT_STRUCTURE_AR.md).

## تشغيل المشروع

### متطلبات عميل اللعبة
- Godot 4.7.x مع قوالب التصدير المطابقة عند بناء Android.
- فتح مجلد المستودع الذي يحتوي على `project.godot` من Godot Project Manager.
- تشغيل المشروع من المحرر بعد اكتمال استيراد الموارد.

### متطلبات Backend
- Python 3.11 أو 3.12.
- تثبيت التبعيات من `backend/requirements.txt`.
- للاختبارات استخدم `backend/requirements-dev.txt` إن كانت بيئة الاختبار تحتاج تبعيات التطوير.

مثال إعداد محلي:

```bash
python -m venv .venv
# Linux / macOS
source .venv/bin/activate
# Windows PowerShell: .venv\\Scripts\\Activate.ps1

python -m pip install -r backend/requirements.txt
python -m pip install -r backend/requirements-dev.txt
```

شغّل API من مجلد `backend`:

```bash
cd backend
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

هذا تشغيل تطوير محلي فقط. لا تعرض خادم التطوير مباشرة على الإنترنت.

## الاختبارات والتحقق

من جذر المستودع:

```bash
# فحص تكامل المشروع الثابت
python -m pytest -q tests/test_project_integrity.py

# مجموعة اختبارات Backend المعزولة (كل ملف في عملية وقاعدة مؤقتة مستقلة)
python backend/tests/run_suite.py

# مجموعة اختبارات محددة
python -m pytest -q tests/test_survival_needs_hud.py
python -m pytest -q tests/test_inventory_dashboard.py
```

فحص Godot headless (إذا كان Godot متاحاً في PATH):

```bash
godot --headless --path . --editor --quit
godot --headless --path . --quit
```

قد يتطلب فحص Godot الأول استيراد الموارد وقتاً، ويجب استخدام نسخة المحرك المطابقة للمشروع. لا تستبدل اختبارات CI الناجحة بفحص محلي واحد؛ راجع جميع الوظائف المطلوبة للـPR وسجلها.

## إعداد الخادم

الإعدادات النموذجية موجودة في `backend/.env.production.example` و`backend/.env.livekit.example`. قبل الإنتاج:
1. استخدم PostgreSQL بعنوان اتصال مخصص وآمن.
2. عيّن `APP_ENV=production` و`JWT_SECRET` عشوائياً بطول لا يقل عن 32 محرفاً.
3. استخدم HTTPS/WSS عبر reverse proxy مضبوط، وحدد CORS والمضيفين المسموحين.
4. جهّز Redis/LiveKit فقط عند تشغيل الميزات التي تعتمد عليهما.
5. نفّذ الترحيلات والنسخ الاحتياطي ومراقبة السجلات واختبارات الاستعادة.
6. لا تضع كلمات المرور أو مفاتيح التوقيع أو ملفات الأسرار داخل Git.

راجع [دليل Backend](backend/README_AR.md) وملفات الأمثلة قبل التشغيل.

## بناء Android

مسار البناء الآلي: `.github/workflows/android-build.yml`.

راجع [دليل تصدير Android](docs/ANDROID_EXPORT_GUIDE_AR.md). لا يُعلن عن APK جاهز إلا بعد نجاح التصدير والتحقق من الملف ورفع Artifact، ثم تثبيته واختباره على جهاز Android فعلي. إعداد التصدير وحده ليس دليلاً على إصدار قابل للتوزيع.

## قواعد تنظيم الملفات

- أبقِ ملفات Godot ومواردها في مساراتها الحالية ما لم تُحدّث كل المراجع وملفات `.import` وUIDs والاختبارات معاً.
- لا تنقل ملفات `scripts/` أو `scenes/` أو `resources/` لمجرد تحسين شكل الشجرة؛ مسارات `res://` جزء من عقد التشغيل.
- اجمع الوثائق الجديدة في `docs/` وصنّفها في فهارس موضوعية قبل أي نقل جماعي.
- اجعل أدوات البناء والتدقيق في `tools/`، واختبارات Python/GDScript في مواقع الاختبار الحالية.
- لا ترفع كاش Godot أو قواعد بيانات محلية أو ملفات APK/مخرجات مؤقتة أو أسرار.
- أي إعادة تسمية/نقل يجب أن تتضمن تحديث الروابط والمسارات والـworkflows، ثم فحصاً شاملاً قبل الدمج.

## الأمان والمساهمات

- لا تضع أسراراً حقيقية في Issues أو Pull Requests أو ملفات الإعداد.
- اجعل صلاحيات المال والملكية والمخزون والفصائل والتحقق من الجلسات خادمية؛ لا تعتمد على قيمة يرسلها العميل.
- أرفق مع كل تغيير اختباراً مناسباً، واذكر ما لم يتم اختباره بوضوح.
- لا تدمج PR قبل مراجعة التعارضات ونجاح فحوص CI المطلوبة وبناء Android عند تأثره.

راجع [SECURITY.md](SECURITY.md) وإرشادات GitHub في `.github/`.

## الوثائق

- [فهرس الوثائق](docs/README.md)
- [خريطة البنية وقواعد التنظيم](docs/PROJECT_STRUCTURE_AR.md)
- [دليل البنية المعماري القديم/المرجعي](docs/ARCHITECTURE_AR.md)
- [دليل تصدير Android](docs/ANDROID_EXPORT_GUIDE_AR.md)
- [بوابة جاهزية النسخة التجريبية](docs/BETA_RELEASE_GATE_V63_AR.md)
- [README العربي التاريخي](README_AR.md)

---

**WISE CITY RP** — مشروع مستقل قيد التطوير. المعلومات في الوثائق التاريخية مرتبطة بإصداراتها وتواريخها؛ لا تُعامل كحالة حالية إلا بعد مطابقتها مع الشيفرة والاختبارات الحالية.
