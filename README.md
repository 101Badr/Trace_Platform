# مفقود | TRACE

**Lost & Found Intelligence Platform** — منصة SaaS متعددة المؤسسات مبنية بـ Django.

> «الأشياء تُفقد. لكن أثرها لا يختفي.»

## وصف المشروع

**تساعد «مفقود» المؤسسات التي تستقبل أعداداً كبيرة من الناس، مثل المطارات والجامعات والفنادق، على ربط بلاغ الفقد ببلاغ العثور تلقائياً، والتحقق من المالك الحقيقي، وتوثيق التسليم بدلاً من الدفاتر الورقية ومجموعات WhatsApp.**

المشكلة: موظف المفقودات يقلّب دفتراً أو مجموعة محادثة ليطابق وصف «حقيبة سوداء» بعشرات الحقائب، وقد يسلّم الغرض لشخص يدّعي ملكيته. «مفقود» يقترح التطابقات بدرجة قابلة للتفسير، ويُخفي التفاصيل السرية لإثبات الملكية، ويمنع التسليم المزدوج.

## الميزات

- **عزل كامل بين المؤسسات**: كل مؤسسة ترى بياناتها فقط، والمؤسسة النشطة تُحدد على الخادم وليس من المتصفح.
- **6 أدوار** مبنية على Django Groups وPermissions:
  - مدير المنصة
  - مدير المؤسسة
  - موظف
  - مراجع
  - عضو
  - زائر
- **بلاغات فقد وعثور** عبر معالج من 5 خطوات، مع:
  - صور محمية
  - تفاصيل سرية
  - رقم مرجعي
  - ملصق QR
- **محرك مطابقة بلغة Python**: مطابقة خوارزمية قابلة للتفسير، وليست تعلماً آلياً.
  - الأوزان:

    | العامل | الوزن |
    |---|---|
    | الفئة | 25 |
    | اللون | 15 |
    | الموقع (Haversine) | 20 |
    | التاريخ | 15 |
    | العلامة التجارية | 10 |
    | الوصف (تطبيع عربي + SequenceMatcher + Jaccard) | 15 |

  - البيانات الناقصة تُعامل بشكل مختلف عن البيانات المتعارضة.
  - مؤشر لاكتمال البيانات.
  - مستويات المطابقة: 85 و65 و45.
- **صفحة مقارنة** جنباً إلى جنب تشرح كل عامل، وتتحول على الجوال إلى مبدّل.
- **مطالبات ملكية** بقائمة تحقق إلزامية، ثم **تسليم ذري** لا يتكرر.
- **أدوات المؤسسة**:
  - موجودات مرتبة بمدة التخزين
  - إدارة الفئات والمواقع على مخطط SVG
  - دعوات بأدوار
  - رمز انضمام
- **متابعة وتحليلات**:
  - إشعارات داخلية
  - سجل نشاط
  - تحليلات بـ Chart.js
  - تصدير CSV بلا بيانات سرية
- **الواجهة**: عربية RTL متجاوبة، بوضع ليلي ونهاري بلا وميض، وصفحات 403/404/500 مخصصة، وصفحة UI Showcase على `/ui/`.

## الوثائق

| المستند | الرابط |
|---|---|
| **User Stories** | [docs/USER_STORIES.md](docs/USER_STORIES.md) |
| **UML / مخطط قاعدة البيانات** | [docs/DATABASE_SCHEMA.md](docs/DATABASE_SCHEMA.md) (Mermaid ERD + State Diagram) |
| **Wireframes** | [docs/WIREFRAMES.md](docs/WIREFRAMES.md) + [docs/mockups/](docs/mockups/) |
| مواصفات المشروع وخطة التنفيذ | [docs/PROJECT_SPEC.md](docs/PROJECT_SPEC.md) |
| قواعد العمل | [docs/BUSINESS_RULES.md](docs/BUSINESS_RULES.md) |
| نظام التصميم | [docs/DESIGN_SYSTEM.md](docs/DESIGN_SYSTEM.md) |
| مصادر الصور والوسائط وتراخيصها | [docs/ASSETS_MANIFEST.md](docs/ASSETS_MANIFEST.md) |
| مطابقة متطلبات الأكاديمية | [docs/ACADEMY_CHECKLIST.md](docs/ACADEMY_CHECKLIST.md) |
| سيناريو العرض | [docs/DEMO_GUIDE.md](docs/DEMO_GUIDE.md) |

---

## الفريق

| العضو | الدور | المساهمة |
|---|---|---|
| هيل (Hail) | قائد الفريق | _يكتبها الفريق_ |
| سلطان (Sultan) | | _يكتبها الفريق_ |
| بدر (Badr) | | _يكتبها الفريق_ |

> تُترك خانة المساهمات ليعبّئها الفريق بدقة، ولا نكتب مساهمات غير حقيقية.

## التقنيات

- **الخادم**: Python 3 مع Django 6.1، وبنية Function-based Views وDjango Templates. لا يُستخدم DRF ولا أي إطار واجهات أمامية.
- **قاعدة البيانات**: SQLite للتطوير.
- **المكتبات**:
  - Pillow للتحقق من الصور
  - python-dotenv لإدارة الإعدادات والأسرار
  - segno لتوليد رموز QR بصيغة SVG، دون خدمة خارجية
- **الواجهة عبر CDN**:
  - Bootstrap 5.3 RTL (الشبكة والأدوات المساعدة فقط)
  - Lucide Icons
  - Chart.js 4
  - الخطوط من Google Fonts: IBM Plex Sans Arabic وInter

لا يستخدم المشروع أي API مدفوعة ولا أي ذكاء اصطناعي خارجي.

## التشغيل من نسخة جديدة (Windows / PowerShell)

```powershell
git clone <repo-url>
cd TracePlatform
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env        # ثم ضع DJANGO_SECRET_KEY جديداً و DEMO_PASSWORD
python manage.py migrate           # ينشئ مجموعات الأدوار وأذوناتها تلقائياً
python manage.py runserver
```

على macOS / Linux: `python3 -m venv venv && source venv/bin/activate` ثم الخطوات نفسها، مع `cp .env.example .env` بدلاً من `Copy-Item`.

للنشر: `DJANGO_SETTINGS_MODULE=traceplatform.settings`، وخادم WSGI يشير إلى `traceplatform.wsgi:application` (أو `traceplatform.asgi:application` لـ ASGI)، ثم `python manage.py collectstatic` إلى `STATIC_ROOT` (`staticfiles/`، غير مرفوع إلى Git).

## التخزين السحابي (django-storages + Cloudflare R2)

بدون إعداد، الرفوعات تُحفظ محلياً في `<app>/media/`. عند تعبئة متغيرات `R2_*` في `.env` تنتقل تلقائياً إلى Cloudflare R2 عبر [django-storages](https://django-storages.readthedocs.io/en/latest/) (واجهة S3)، بدون أي تغيير في الـ Views أو الموديلات (`main/storage.py` → `app_storage()`).

| الحاوية | المتغير | الوصول | المحتوى |
|---|---|---|---|
| خاصة | `R2_MEDIA_BUCKET` | **مغلقة** (بدون رابط r2.dev) | صور البلاغات، إثباتات الملكية، الشعارات، الصور الشخصية |
| عامة | `R2_PUBLIC_BUCKET` + `R2_PUBLIC_URL` | رابط r2.dev مفعّل | فيديوهات الصفحة الرئيسية فقط |

- الملفات الخاصة لا تُعرض برابط مباشر أبداً: نفس الـ Views المحمية تقرأها من R2 وتبثها بعد فحص المؤسسة والدور.
- المفاتيح في `.env` فقط، ولا تُطبع في السجلات.
- الاختبارات تعمل محلياً دائماً (R2 مطفأ داخل `manage.py test`).

```powershell
python manage.py upload_to_cloud --media    # يرفع الرفوعات الموجودة محلياً إلى الحاوية الخاصة (آمن للتكرار)
python manage.py upload_to_cloud --videos   # يرفع الفيديوهات للحاوية العامة ويطبع أسطر *_VIDEO_URL لملف .env
```

## الحسابات التجريبية والصلاحيات

```powershell
python manage.py seed_demo          # 3 مؤسسات تجريبية + 5 حسابات + قصة مطابقة كاملة
python manage.py seed_demo --reset  # يحذف المؤسسات التجريبية فقط (is_demo) ويعيد إنشاءها
python manage.py createsuperuser    # مدير المنصة → /admin/
```

**الحسابات التجريبية**:

| الحساب | الدور |
|---|---|
| `demo_admin` | مدير المؤسسة |
| `demo_staff` | موظف |
| `demo_reviewer` | مراجع |
| `demo_member` | عضو |
| `demo_member2` | عضو |

- كلمة المرور هي قيمة `DEMO_PASSWORD` في ملف `.env`.
- سيناريو العرض الكامل في [DEMO_GUIDE](docs/DEMO_GUIDE.md).

**تعيين الصلاحيات**:

- كل دور يرتبط بمجموعة Django، وتُدار في `accounts/roles.py`.
- `python manage.py setup_roles` يعيد مزامنة المجموعات وأعضائها.
- يستطيع مدير المنصة تعديل أذونات أي مجموعة أو أي مستخدم من Django Admin.
- مدير المؤسسة يغيّر أدوار موظفيه من صفحة «الموظفون».

**أوامر أخرى**:

- `python manage.py rematch`: يعيد تشغيل محرك المطابقة على البلاغات المفتوحة دون أن يغيّر القرارات البشرية.

## الاختبارات

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
```

النتيجة الحالية: **105 اختبارات ناجحة**. تغطي:

- المحرك
- العزل بين المؤسسات
- الصلاحيات (ومنها: العضو يسجل بلاغات الفقد فقط، والعثور للموظفين والمديرين)
- التحقق من النماذج
- سير المطالبة والتسليم الذري
- الصور المحمية
- التحليلات وCSV
- الصفحة الرئيسية: الفيديوهات والـ Hero التفاعلي
- الهيكل القائم على التطبيقات: مصدر القوالب والملفات الثابتة وتخزين الرفوعات لكل تطبيق

## هيكل المشروع

مستودع **TracePlatform**: حزمة إعدادات Django باسم `traceplatform` (ليست تطبيقاً ولا تُسجل في `INSTALLED_APPS`) وأربعة تطبيقات: `main`, `accounts`, `reports`, `matching`. الهيكل قائم على التطبيقات (App-Based): كل تطبيق يحمل قوالبه وملفاته الثابتة ورفوعاته الخاصة داخل مجلده، ولا يوجد مجلد `templates/` أو `static/` على مستوى المشروع.

```
traceplatform/               حزمة الإعدادات: settings.py، urls.py (يربط التطبيقات الأربعة)، wsgi.py، asgi.py
main/                        الواجهة العامة + كل ما تشترك فيه المنصة
  views.py · urls.py         الصفحة الرئيسية، الخصوصية، الشروط، معرض نظام التصميم، صفحات الأخطاء 403/404/500
  context_processors.py      STATIC_V، روابط الفيديوهات والـ CDN
  storage.py                 AppMediaStorage — تخزين خاص لكل تطبيق
  templatetags/trace_tags.py فلاتر وعلامات القوالب المشتركة (asset، status_badge، ring_offset…)
  templates/main/
    base.html، public_base.html   القالبان الأساسيان لكل صفحات المنصة
    landing.html، _storyboard.html الصفحة الرئيسية والهيرو التفاعلي
    privacy.html، terms.html، ui_showcase.html
    includes/                navbar، sidebar، topbar، footer، head، scripts، الشعار، مبدّل الوضع، الرسائل، نافذة التأكيد
    components/              field، check، form_errors، empty_state، pagination، breadcrumbs، timeline، score_ring، meter، confirm_delete
    errors/                  403 / 404 / 500
  static/main/
    css/                     نظام التصميم: tokens، themes (الليلي/النهاري)، reset، typography، layout، components، pages، animations، responsive، hero-scanner
    js/                      theme، navigation، modals، forms (معالج الخطوات)، media، charts، main، hero-scanner
    images/                  branding (الشعار)، hero، posters، scenes، sectors، items (صور الأغراض التجريبية)
    videos/                  فيديوهات MP4 (محلية فقط، مستثناة من Git)
accounts/                    الدخول والخروج، التسجيل، الملف الشخصي، المؤسسات، الأعضاء والدعوات، الأدوار والصلاحيات، لوحات التحكم
  roles.py · permissions.py  الأدوار ← مجموعات Django ← الأذونات، و has_org_perm / org_permission_required
  middleware.py              المؤسسة النشطة (request.organization)
  templates/accounts/        صفحات الحسابات والمؤسسة ولوحتا التحكم + _auth_base.html + includes/welcome_art.html
  static/accounts/css/       accounts.css (لوحات التحكم والإعداد الأولي)
  media/                     شعارات المؤسسات والصور الشخصية (مستثناة من Git)
reports/                     بلاغات الفقد والعثور، معالج البلاغ، الموجودات، الفئات والمواقع، التصفية والبحث، الصور المحمية، QR
  templates/reports/         صفحات البلاغات + components/report_card.html
  static/reports/css/        reports.css (شاشة النجاح)
  media/                     صور البلاغات الخاصة (مستثناة من Git)
matching/                    engine/ (المحرك)، services.py (المطابقة، المطالبة، التحقق، التسليم)، الإشعارات، السجل، التحليلات
  templates/matching/        صفحات المطابقة والمطالبات + components/match_card.html
  static/matching/css/       matching.css (صفحة المقارنة)
  media/                     صور إثبات الملكية الخاصة (مستثناة من Git)
docs/                        الوثائق
```

- الملفات الخاصة لا تُخدم عبر رابط مباشر: `MEDIA_URL` غير موجّه، وكل ملف يمر عبر View يتحقق من المؤسسة والدور.
- على الخادم يمكن وضع الرفوعات خارج مجلد الكود بضبط `MEDIA_DIR` (تصبح `MEDIA_DIR/<app>/`).
- الاعتماديات: `accounts` و`reports` و`matching` تبني صفحاتها على قوالب `main` ومكوناته ونظام تصميمه. `main` يستخدم محرك `matching` في عرض الصفحة الرئيسية التوضيحي وحالات `reports` في معرض التصميم. لوحات `accounts` تعرض بطاقتي `reports` و`matching`.

### توزيع العمل على الفريق

| العضو | المجلدات |
|---|---|
| هايل (قائد الفريق) | `traceplatform/`, `main/`, `accounts/` والملفات العامة (`manage.py`, `requirements.txt`, `README.md`, `.gitignore`, `.env.example`, `docs/`) |
| سلطان | `reports/` |
| بدر | `matching/` |

لتشغيل أي جزء يحتاج العضو المستودع كاملاً: كل التطبيقات مسجلة في الإعدادات وبينها علاقات موديلات (`Report` ← `Match` ← `Claim`)، وكلها تعتمد على `main` و`accounts`.

## القيود المعروفة

- **الفيديو**:
  - ثلاثة فيديوهات مُنتجة بأداة EffectCraft من سكربتات داخل المشروع (`media_src/motion/`)، كلها بدون صوت:
    - فيديو تعريفي (36 ث)
    - فيديو «كيف تعمل المنصة» (56 ث)
    - فيديو «رحلة المستخدم» (76 ث): سيناريو توضيحي لشخص فقد غرضاً، من لحظة الفقد حتى الاستلام.
  - ملفات MP4 لا تُرفع إلى GitHub: تُرفع إلى Cloudflare R2 بأمر `upload_to_cloud --videos`، ثم تُضبط `INTRO_VIDEO_URL` و`EXPLAINER_VIDEO_URL` و`JOURNEY_VIDEO_URL`. بدونها يظهر «Storyboard» بـ HTML.
  - الـ Hero صورة ثابتة مع طبقة تفاعلية خفيفة («Intelligent Object Scanner» في `main/static/main/js/hero-scanner.js`)؛ البيانات والدرجات فيها **توضيحية** ومكتوب ذلك على البطاقة. لا يوجد فيديو خلفية (`HERO_VIDEO_URL` لم يعد مستخدماً في الـ Hero). انظر [ASSETS_MANIFEST](docs/ASSETS_MANIFEST.md).
- **الصور**:
  - الصور مجلوبة من Openverse بتراخيص مفتوحة، ومعظمها CC0، وبعضها CC BY أو CC BY-SA ويتطلب الإسناد الموجود في الـ Manifest.
  - صورة مشهد الـ Hero (1774px) قدّمها الفريق مع طلب التصميم، ومصدرها وحق استخدامها يحتاجان تأكيداً قبل النشر العام؛ صورتا السماعات والساعة المقرّبتان تحتاجان دقة أعلى.
- **التخزين السحابي**: الربط مع Cloudflare R2 جاهز ومختبر بدون اتصال، ويحتاج حساب R2 ومفاتيحه في `.env` لتفعيله.
- **محرك المطابقة**:
  - لا يحلل الصور، بل يقارن البيانات المدخلة فقط.
  - تطبيع النص العربي قاعدي (Rule-based) وليس فهماً دلالياً.
- **الإشعارات**: داخل التطبيق فقط، دون بريد إلكتروني أو SMS.
- **قاعدة البيانات**: SQLite. للإنتاج يُنصح بـ PostgreSQL، لأن `select_for_update` يعمل فيها كقفل حقيقي.
- **الأمان**: إعداد HSTS للنطاقات الفرعية (`W005`) ولقائمة الـ preload (`W021`) غير مفعّل، لأنه قرار يخص النطاق الفعلي عند النشر.
- **الفحص البصري**: أُجري يدوياً على عرضي 390 و1440 في الوضعين. عرضا 768 و1024 مغطّيان بقواعد CSS فقط، ولم يُفحصا بلقطات.

## التراخيص والإسناد

- الكود: للاستخدام الأكاديمي من قبل الفريق.
- الأيقونات: Lucide، برخصة ISC.
- الخطوط: برخصة SIL OFL.
- الصور: كل صورة ومصدرها ورخصتها مذكورة في [docs/ASSETS_MANIFEST.md](docs/ASSETS_MANIFEST.md).
