# تشغيل WISE CITY RP V29

## تشغيل الخادم الرئيسي

انسخ `backend/.env.example` إلى ملف `.env` داخل بيئة التشغيل، ثم غيّر `DATABASE_URL` و`JWT_SECRET` و`WISE_CITY_GAME_SERVER_TOKEN` وكلمات مرور الخدمات. يجب أن يكون رمز اللعبة والخادم مطابقاً في Backend وDedicated Server، ولا يوضع داخل APK. لا تضع ملف `.env` داخل ZIP أو Git. شغّل PostgreSQL ثم:

```bash
cd backend
pip install -r requirements.txt
set -a; source .env; set +a
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

اختبر جاهزية API من `/health`، وبعد تسجيل الدخول يستطيع العميل جلب دليل الخوادم من `/multiplayer/servers`.

## إضافة خادم مستقبلي

أنشئ نسخة تشغيل مستقلة بنفس إصدار المشروع وبقاعدة PostgreSQL مشتركة أو بنموذج بيانات مضبوط، واختر `GAME_SERVER_ID=city-2` و`GAME_SERVER_WS_URL=wss://...`. أضف الخادم إلى `GAME_SERVERS_JSON` في بوابة الدليل. العميل يحفظ `server_id` وهدف WSS، ورسالة `welcome` تعيد هوية الخادم المتصل.

## تنبيه مهم

هذه النسخة أصبحت جاهزة تنظيميًا لإضافة خوادم، لكنها لا تنفذ بعد مزامنة حضور مشتركة بين عمليات Backend. لا تشغل عدة workers أو نسخًا خلف موازن حمل كأنها غرفة واحدة؛ الحالة اللحظية الحالية داخل الذاكرة. قبل الإطلاق متعدد الخوادم يجب إضافة Redis Pub/Sub أو تقسيم الغرف إلى Shards، ثم اختبار WSS مستمر وPostgreSQL حقيقي.
