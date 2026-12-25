# Arabic glossary

The Arabic words the site uses for its main terms, checked against
[Reverso Context](https://context.reverso.net/translation/english-arabic/) on 25 December 2026. Use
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

The name **AI Career Helper** is not translated. English and Arabic pages show the same logo and
name (see [brand.md](brand.md)); only the tagline has an Arabic version, اعرف خطوتك التالية.

## Adding a term

1. Open the Reverso page for the English word in a browser and read the examples, not only the list.
2. Pick the translation whose examples have the same sense (software, study or hiring).
3. Add it here, then use it in `app/core/ar_app.json`.

"Source" (where a job post or a price comes from) stays المصدر; only learning resources are الموارد.
