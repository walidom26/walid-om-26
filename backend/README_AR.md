## دليل الخوادم والتوسع

يوفر `GET /multiplayer/servers` دليلًا يقرأه العميل. الإعداد البرمجي الافتراضي يعلن `main` بسعة ضبطية 1000؛ يمكن تعريف قائمة الخوادم عبر `GAME_SERVERS_JSON`، لكن كل سجل `online` يجب أن يقابل عملية خادم وعنوان WSS عاملين فعلًا:

```json
[
  {"server_id":"main","name":"WISE CITY الرئيسي","world":"wise-city","protocol":22,"capacity":1000,"status":"online","ws_url":"wss://main.example.com"},
  {"server_id":"elite","name":"WISE CITY ELITE","world":"wise-city","protocol":22,"capacity":1000,"status":"configured","ws_url":"wss://elite.example.com"}
]
```

يعيد العميل بناء المسار `/ws/world/{room}` بإلحاقه بعنوان `ws_url`. لذلك يكون `ws_url` أصل WSS مثل `wss://main.example.com`، وليس عنوان المسار النهائي. الخادم الذي حالته `configured` لا يقبل إنشاء شخصية عليه.

### حدود السعة والتشغيل

`WORLD_MAX_CONNECTIONS=1000` و`WORLD_ROOM_CAPACITY=1000` حدّان لكل عملية Uvicorn؛ هما إعداد قبول لا ضمان أداء. أُضيف رفض إنتاجي إذا وصل اتصال الشخصية إلى عملية ذات `GAME_SERVER_ID` غير مطابق، لأن حالة الغرف والمقابس وAOI محلية للعملية. Redis يحفظ ملكية الجلسة/الحضور فقط؛ لا يزامن بث العالم بين نسخ Backend. لذلك شغّل عملية authoritative واحدة لكل `server_id`، ولا توزّع shard نفسه على عدة workers أو نسخ round-robin حتى يُنفذ توجيه/حالة عالم مشتركة ويُختبر.

اجتاز اختبار loopback محلي على 1000 اتصال اصطناعي في عملية واحدة موجة fan-out واحدة (7,614/7,614 تسليمًا)، لكن زمن اكتمال الموجة كان نحو 2.48 ثانية. الاختبار لا يثبت سلاسة تحديث 20 Hz أو سعة الإنترنت/الإنتاج. التقرير الكامل في `docs/performance_1000_local.json`، ومتطلبات اعتماد وتشغيل عدة shards في `docs/PRODUCTION_1000_PER_SHARD_AR.md`.
