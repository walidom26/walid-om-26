# WISE CITY RP — سجل الحزمة الشاملة للأصول V55

هذه الدفعة تجمع احتياجات العالم كاملة في خطة اقتناء موحدة. لا تعني إضافة رابط إلى هذا السجل أن الملف نُزّل أو أصبح داخل اللعبة. لا يُحسب الأصل ضمن الموجود إلا بعد حفظ الملف الثنائي في المستودع، إثبات الترخيص، فحصه، استيراده في Godot، ربطه بنظام فعلي، واجتياز اختبار Android.

## مبادئ الجودة
- لا نسخ لخرائط أو شعارات أو أصول OneState أو أي لعبة تجارية.
- لا أصول low-poly أو مكعبات كبديل للمباني القريبة أو المركبات الأساسية.
- لكل أصل تصميم فريد؛ منع تكرار نفس المبنى/السيارة لتضخيم العدد.
- CC0 أو CC BY موثق فقط؛ حفظ إشعار النسبة عند CC BY.
- أولوية GLB/glTF وPBR، مع LOD وتصادم وقياسات مناسبة للهاتف.
- الأعداد أدناه أهداف اقتناء وليست جرداً لما هو موجود الآن.

## دفعة الحركة المتاحة للتنزيل
**KinemIQ — 35 Free CC0 Game Animations**
- إصدار: https://github.com/Kinemiq/free-game-animations/releases/tag/v1.0
- ملف GLB: https://github.com/Kinemiq/free-game-animations/releases/download/v1.0/KinemIQ_Free_Animations_CC0_GLB.zip
- الترخيص: CC0 بحسب وصف الإصدار.
- الحالة: رابط الملف وحجم الحزمة المنشوران تم التحقق منهما؛ الملف الثنائي لم يُرفع إلى مستودع WISE CITY بعد.
- الدمج المطلوب: فحص أسماء الحركات والهيكل، إعادة توجيهها إلى هيكل لاعب WISE CITY، اختبار الحركة على اللاعب وNPC، ثم اختبار Android.

## مكتبات نماذج CC0 — انتقاء وليس تنزيل عشوائي
### الشخصيات
- Mint realistic game characters (144 نموذجاً واقعياً ضمن مكتبة الشخصيات): https://mint.gg/free-3d-models/collection/game-characters/realistic
- EvonX rigged characters: https://evonx.ai/free-game-assets/rigged-3d-characters
- المطلوب: شخصيات مدنية متنوعة، عمال، موظفون، سائقون، أطباء، شرطة، جيش، حرس جمهوري، حراس أمن. تجنب الشخصيات الخيالية أو غير المناسبة للمدينة.
- شرط حاسم: نموذج الشخصية لا يُعد ملابس Modular. يلزم فصل الملابس ووزنها على Skeleton اللاعب.

### الملابس
- Mint realistic apparel and clothing (101 نموذجاً واقعياً): https://mint.gg/free-3d-models/collection/blank-apparel-and-clothing/realistic
- المطلوب: 40+ قطعة قابلة للتبديل: قمصان، سترات، بناطيل، أحذية، قبعات، خوذ، زي مدني، زي شرطة، زي إسعاف، زي جيش، زي حرس جمهوري، زي عصابات أصلي.
- شرط حاسم: لا اعتماد قطعة قبل اختبار skin weights ومواضع العظام والمقاسات على شخصية اللاعب.

### المركبات
- Mint realistic cars: https://mint.gg/free-3d-models/style/realistic/cars
- Mint realistic vehicles: https://mint.gg/free-3d-models/collection/vehicles/realistic
- المطلوب إضافة 25+ مركبة متميزة فوق الموجود للوصول إلى 50+ إجمالاً: سيدان، SUV، رياضية، فاخرة، كلاسيكية، تاكسي، شرطة، إسعاف، جيش، حرس جمهوري، شاحنات، حافلات، دراجات، قوارب.
- شرط حاسم: لا يكفي GLB ثابت. يلزم عجلات منفصلة، مقاعد ونقاط ركوب، أبواب/غطاء/صندوق عند الحاجة، تصادم، مركز ثقل، LOD، خامات، أصوات، واختبار قيادة.

### المباني والبيئة الحضرية
- Mint realistic props/environment: https://mint.gg/free-3d-models/collection/game-props-and-environment-assets/realistic
- مكتبة CC0 الأوسع: https://mint.gg/free-3d-game-assets
- المطلوب 100+ مبنى خارجي متنوع إجمالاً و30+ مجموعة داخلية/غرف وظيفية: أبراج زجاجية، شقق، فلل، فنادق، بنوك، مراكز تجارية، محطات، مدارس، مسرح، مطاعم، ورش، مستشفى، شرطة، جيش، حرس جمهوري، مقرات عصابات.
- المطلوب للداخلية: استقبال، مكاتب، ممرات، سلالم/مصاعد، غرف اجتماعات، زنزانات، غرف علاج، صيدلية، مخازن، شقق مفروشة، محلات، مطاعم، كراجات.
- شرط حاسم: أبواب وتفاعلات وتصادم وإضاءة داخلية ومسارات واضحة؛ لا تُحسب واجهة خارجية مبنى قابلاً للدخول.

### الطرق والجسور والبيئة الطبيعية
- ambientCG: https://ambientcg.com/
- Poly Haven: https://polyhaven.com/
- Free Game 3D Assets: https://3d.freegameui.net/en
- المطلوب: مجموعات طرق أسفلت متنوعة، دهانات خطوط وأسهم وممرات، أرصفة وحواف، بلاط، خرسانة، حفر/ترميمات، جسور خرسانية ومعدنية، أنفاق، حواجز، أعمدة إنارة، إشارات، لوحات، مواقف، مداخل طرق، شاطئ وصخور ساحلية ورمال وتربة وعشب وأشجار.
- تخطيط العالم: مدينة متصلة لا تبدو كقطاعات منفصلة؛ مطار منفصل متصل بطريق طويل وجسر عبر البحر، وميناء في الجهة المقابلة، مع ممرات بحرية وساحل متصل.

### خامات PBR والسماء والماء
- ambientCG وPoly Haven (CC0 وفق صفحات الترخيص الرسمية): https://ambientcg.com/license وhttps://polyhaven.com/license
- الهدف: 40+ مجموعة خامات، كل مجموعة تتضمن الخرائط المتاحة فعلياً: Base Color/Albedo, Normal, Roughness, AO, Height/Displacement.
- المواد: asphalt، road paint، concrete، sidewalk، stone، sand، soil، grass، foliage، glass، steel، aluminium، wood، roof، plaster، interior flooring، wet surfaces.
- السماء: HDRI نهار/غروب/ليل/غائم، سحب وطبقات جوية.
- البحر: shader ماء مع انعكاس وتموج وشاطئ/رغوة/عمق، مع ميزانية أداء Android.

### الصوت والمؤثرات
- الهدف 50+ ملف صوتي مرخص: محركات حسب الفئة، تشغيل/إطفاء، تسارع، فرامل، احتكاك إطارات، أبواق، أبواب، خطوات على أسطح متعددة، مدينة/مرور، بحر/ميناء، مطار، راديو، تنبيهات UI، أصوات داخلية وخارجية.
- مصدر كل ملف وترخيصه وsample rate ومدة الملف موثقة قبل الإدراج. لا تستخدم ملفات مجهولة الترخيص.

## قائمة الحركات المطلوبة
1. الحركة الأساسية: idle variants, walk, jog, run, sprint, stop, turn, jump, fall, land, crouch, prone.
2. التفاعل الاجتماعي: wave, point, nod, sit, stand, lean, phone, typing, handshake, give/take item.
3. المركبات: enter/exit driver/passenger, seat idle, steering, gear shift, refuel, hood/trunk interaction.
4. RP: handcuff/uncuff, frisk, escort, arrest, surrender, carry, revive, CPR, stretcher push, medical exam, repair, mechanic work, shopping.
5. الراديو: shoulder radio pose وpush-to-talk pose؛ إظهار اسم المتحدث فوق الرأس للميكروفون القريب فقط، وعدم إظهار اسم متحدث اللاسلكي.
6. تفاعلات الوظائف: تنظيف، توصيل، إصلاح، بيع/شراء، فتح أبواب، استعمال أجهزة الخدمة.

## الأعداد المستهدفة للحزمة
| الفئة | الهدف النهائي |
|---|---:|
| سيارات ومركبات متنوعة | 50+ |
| مبانٍ خارجية | 100+ |
| مجموعات داخلية/مباني قابلة للدخول | 30+ |
| شخصيات NPC | 30+ |
| قطع ملابس Modular | 40+ |
| حركات وتفاعلات | 60+ |
| مجموعات خامات PBR | 40+ |
| أصوات ومؤثرات | 50+ |
| عناصر طرق ومدينة | 100+ |

## بوابة الاعتماد
لكل أصل: source URL + license + creator + file hash + file size + dimensions + triangle count + materials/textures + skeleton/animations عند اللزوم + collision + LOD + Godot import result + runtime scene + Android test. أي أصل يفشل في بند يبقى quarantined ولا يدخل كتالوج اللعبة.

## الحالة الفعلية لهذه الدفعة
- أُنشئ فرع `assets/full-world-acquisition-v55` من `main`.
- هذا الملف سجل شامل للأصول المطلوبة ومصادر CC0 المرشحة.
- لم تُنزّل أو تُرفع في هذا التغيير ملفات GLB/FBX/PNG/WAV ثنائية جديدة.
- لم يُجر اختبار Godot أو Android لهذا التغيير.
