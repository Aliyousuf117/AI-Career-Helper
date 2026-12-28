# Arabic glossary

The Arabic words the site uses for its main terms, checked against
[Reverso Context](https://context.reverso.net/translation/english-arabic/) on 25, 26 and 28 December 2026. Use
the same word every time; `tests/test_i18n.py` checks the ones that used to vary.

The app does not call Reverso. It has no public API for this, its pages refuse automated requests,
and the unofficial packages are unmaintained, so the terms were looked up by hand through a search
engine and the translations live in `app/core/ar_app.json` and `app/core/i18n.py`. Reverso's examples
are collected automatically and some are wrong, so a term was taken only when its sense matched.

| English | Arabic on the site | Reverso page | Change |
|---|---|---|---|
| roadmap | خارطة الطريق | [roadmap](https://context.reverso.net/translation/english-arabic/roadmap) | kept |
| dashboard | لوحة التحكم | [dashboard](https://context.reverso.net/translation/english-arabic/dashboard) | kept (لوحة القيادة is a car's dashboard) |
| gap analysis | تحليل الفجوات | [gap analysis](https://context.reverso.net/translation/english-arabic/gap+analysis) | kept |
| recruiter | مسؤول التوظيف | [recruiter](https://context.reverso.net/translation/english-arabic/recruiter) | kept |
| job seeker | باحث عن عمل | [job seeker](https://context.reverso.net/translation/english-arabic/job-seeker) | kept |
| career (path) | المسار المهني | [career](https://context.reverso.net/translation/english-arabic/career+path) | kept |
| readiness | الجاهزية | [readiness](https://context.reverso.net/translation/english-arabic/readiness) | kept |
| hands-on | عملي / تطبيقي | [hands-on](https://context.reverso.net/translation/english-arabic/hands-on) | kept |
| outreach (contacting people) | التواصل | [outreach](https://context.reverso.net/translation/english-arabic/outreach+efforts) | kept |
| object-oriented programming | البرمجة كائنية التوجه | [object-oriented programming](https://context.reverso.net/translation/english-arabic/object-oriented+programming) | kept |
| spreadsheets | جداول البيانات | [spreadsheets](https://context.reverso.net/translation/english-arabic/spreadsheet) | kept |
| widget | عنصر | [widget](https://context.reverso.net/translation/english-arabic/widget) | kept (Reverso also has أداة) |
| level check (a placement test) | اختبار تحديد المستوى | [level check](https://context.reverso.net/translation/english-arabic/placement+test) | was اختبار المستوى |
| learning resources | الموارد | [learning resources](https://context.reverso.net/translation/english-arabic/resources) | was المصادر in some places and الموارد in others |
| milestones | المعالم الرئيسية | [milestones](https://context.reverso.net/translation/english-arabic/key+milestones) | was المحطات |
| code | الكود | [code](https://context.reverso.net/translation/english-arabic/source+code) | was الشيفرة |
| portfolio | ملف الأعمال | [portfolio](https://context.reverso.net/translation/english-arabic/portfolio) | was معرض الأعمال |
| verified / unverified | تم التحقق منها / لم يتم التحقق منها | [verified](https://context.reverso.net/translation/english-arabic/unverified) | was موثّقة / غير موثّقة |
| front-end developer | مطوّر الواجهة الأمامية | [front-end developer](https://context.reverso.net/translation/english-arabic/front+end+developer) | was مطوّر واجهات أمامية |
| back-end developer | مطوّر الواجهة الخلفية | [back-end developer](https://context.reverso.net/translation/english-arabic/backend) | was مطوّر واجهات خلفية |
| full-stack developer | مطوّر برمجيات متكامل | [full-stack developer](https://context.reverso.net/translation/english-arabic/full-stack) | was متكاملة |
| data visualization | التمثيل البصري للبيانات | [data visualization](https://context.reverso.net/translation/english-arabic/data+visualization) | was التمثيل المرئي للبيانات |
| stop list | قائمة الحظر | [stop list](https://context.reverso.net/translation/english-arabic/blacklist) | was قائمة الإيقاف; القائمة السوداء sounds like an accusation |
| in future development | ضمن التطوير المستقبلي | [in future development](https://context.reverso.net/translation/english-arabic/future+development) | new, 26 December |
| under development | قيد التطوير | [under development](https://context.reverso.net/translation/english-arabic/under+development) | new, 28 December |
| bookkeeping | مسك الدفاتر | [bookkeeping](https://context.reverso.net/translation/english-arabic/bookkeeping) | new, 26 December |
| accounting | المحاسبة | [accounting](https://context.reverso.net/translation/english-arabic/accounting) | new, 26 December |
| supply chain | سلسلة التوريد | [supply chain](https://context.reverso.net/translation/english-arabic/supply+chain) | new, 26 December |
| logistics | الخدمات اللوجستية | [logistics](https://context.reverso.net/translation/english-arabic/logistics) | new, 26 December |
| entrepreneurship | ريادة الأعمال | [entrepreneurship](https://context.reverso.net/translation/english-arabic/entrepreneurship) | new, 26 December |
| freelancing | العمل الحر | [freelancing](https://context.reverso.net/translation/english-arabic/freelancing) | new, 26 December |
| nursing care | الرعاية التمريضية | [nursing care](https://context.reverso.net/translation/english-arabic/nursing+care) | new, 26 December |
| public health | الصحة العامة | [public health](https://context.reverso.net/translation/english-arabic/public+health) | new, 26 December |
| health informatics | المعلوماتية الصحية | [health informatics](https://context.reverso.net/translation/english-arabic/health+informatics) | new, 26 December |
| cybersecurity | الأمن السيبراني | [cybersecurity](https://context.reverso.net/translation/english-arabic/cybersecurity) | new, 26 December |
| generative AI | الذكاء الاصطناعي التوليدي | [generative AI](https://context.reverso.net/translation/english-arabic/generative+AI) | new, 26 December |
| food safety | سلامة الأغذية | [food safety](https://context.reverso.net/translation/english-arabic/food+safety) | new, 26 December |
| tourism and hospitality | السياحة والضيافة | [tourism and hospitality](https://context.reverso.net/translation/english-arabic/tourism+and+hospitality) | new, 26 December |
| instructional (learning) design | التصميم التعليمي | [instructional](https://context.reverso.net/translation/english-arabic/instructional+design) | new, 26 December |
| personal finance | المالية الشخصية | [personal finance](https://context.reverso.net/translation/english-arabic/personal+finance) | new, 26 December |
| voluntary sector | القطاع التطوعي | [voluntary sector](https://context.reverso.net/translation/english-arabic/voluntary+sector) | new, 26 December |
| career planning | التخطيط المهني | [career planning](https://context.reverso.net/translation/english-arabic/planning) | new, 26 December |
| compliance (with the law) | الامتثال | [compliance](https://context.reverso.net/translation/english-arabic/compliance) | new, 26 December |
| computer-aided design (CAD) | التصميم بمساعدة الحاسوب | [computer-aided design](https://context.reverso.net/translation/english-arabic/computer-aided+design) | new, 26 December |
| health, safety and environment | الصحة والسلامة والبيئة | [health, safety and environment](https://context.reverso.net/translation/english-arabic/health,+safety+and+environment) | new, 26 December |
| process engineering | هندسة العمليات | [process engineering](https://context.reverso.net/translation/english-arabic/process+engineering) | new, 26 December |
| user interface | واجهة المستخدم | [user interface](https://context.reverso.net/translation/english-arabic/user+interface) | new, 26 December |
| job application | طلب توظيف | [job application](https://context.reverso.net/translation/english-arabic/job+application) | kept, checked 28 December |
| follow-up (date) | المتابعة (موعد المتابعة) | [follow-up](https://context.reverso.net/translation/english-arabic/follow-up) | kept, checked 28 December |
| job title | المسمّى الوظيفي | [job title](https://context.reverso.net/translation/english-arabic/job+title) | new, 28 December |
| entry-level job | وظيفة للمبتدئين | [entry-level](https://context.reverso.net/translation/english-arabic/entry-level) | new, 28 December |
| draft (of a message) | مسودة | [draft](https://context.reverso.net/translation/english-arabic/draft) | kept, checked 28 December |
| sensitive (action) | حساس | [sensitive](https://context.reverso.net/translation/english-arabic/Sensitive) | kept, checked 28 December |
| privacy statement | بيان الخصوصية | [privacy statement](https://context.reverso.net/translation/english-arabic/privacy+statement) | new, 28 December |
| mobile app development | تطوير تطبيقات الهاتف المحمول | [development](https://context.reverso.net/translation/english-arabic/development) | new, 29 December |
| algorithms | الخوارزميات | [algorithms](https://context.reverso.net/translation/english-arabic/algorithms) | new, 29 December |
| system design | تصميم الأنظمة | [system design](https://context.reverso.net/translation/english-arabic/system+design) | new, 29 December |
| game development | تطوير الألعاب | [love games](https://context.reverso.net/translation/english-arabic/love+games) | new, 29 December |
| graphic design | التصميم الجرافيكي | [Graphic Design](https://context.reverso.net/translation/english-arabic/Graphic+Design) | new, 29 December |
| typography | فن الطباعة | [typography](https://context.reverso.net/translation/english-arabic/typography) | new, 29 December |
| animation | الرسوم المتحركة | [3D animation](https://context.reverso.net/translation/english-arabic/3D+animation) | new, 29 December |
| multimedia production | إنتاج الوسائط المتعددة | [on-site training](https://context.reverso.net/translation/english-arabic/on-site+training) | new, 29 December |
| e-learning | التعلّم الإلكتروني | [e-learning](https://context.reverso.net/translation/english-arabic/e-learning) | new, 29 December |
| data engineering | هندسة البيانات | [pattern recognition system](https://context.reverso.net/translation/english-arabic/pattern+recognition+system) | new, 29 December |
| (code) repository | مستودع الكود | [repository](https://context.reverso.net/translation/english-arabic/repository) | new, 29 December |
| open source project | مشروع مفتوح المصدر | [open source](https://context.reverso.net/translation/english-arabic/open+source) | new, 29 December |

The name **AI Career Helper** is not translated. English and Arabic pages show the same logo and
name (see [brand.md](brand.md)); only the tagline has an Arabic version, اعرف خطوتك التالية.

## Adding a term

1. Open the Reverso page for the English word in a browser and read the examples, not only the list.
2. Pick the translation whose examples have the same sense (software, study or hiring).
3. Add it here, then use it in `app/core/ar_app.json`.

"Source" (where a job post or a price comes from) stays المصدر; only learning resources are الموارد.
