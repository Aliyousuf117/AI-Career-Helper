"""English/Arabic interface text. Templates call ``_("English text")``; English is the key and the
fallback, so a string without an Arabic entry still renders. Only pages that set
``{% set translated = true %}`` switch language; every other page stays English and left-to-right.
"""

from __future__ import annotations

from typing import Any

from fastapi import Request
from jinja2 import pass_context
from jinja2.runtime import Context

LANG_COOKIE = "lang"
LANGUAGES = ("en", "ar")
DEFAULT_LANG = "en"


def request_lang(request: Request | None) -> str:
    value = request.cookies.get(LANG_COOKIE, "") if request is not None else ""
    return value if value in LANGUAGES else DEFAULT_LANG


def translate(text: str, lang: str, **values: Any) -> str:
    out = AR.get(text, text) if lang == "ar" else text
    return out.format(**values) if values else out


@pass_context
def gettext(ctx: Context, text: str, **values: Any) -> str:
    return translate(text, ctx.get("ui_lang", DEFAULT_LANG), **values)


AR: dict[str, str] = {
    # ---- base layout
    "Skip to content": "انتقل إلى المحتوى",
    "Back to top": "العودة إلى الأعلى",
    "Disclaimer": "إخلاء مسؤولية",
    "AI recommendations in {app} are guidance, not guarantees. Always review suggestions, course "
    "links, and job matches yourself before acting on them. Nothing is sent or registered on your "
    "behalf without your explicit approval.": "توصيات الذكاء الاصطناعي في {app} إرشادات وليست "
    "ضمانات. راجع دائمًا الاقتراحات وروابط الدورات والوظائف المقترحة بنفسك قبل التصرف بناءً عليها. "
    "لا يُرسَل أي شيء ولا يُسجَّل نيابةً عنك دون موافقتك الصريحة.",
    "Graduation project": "مشروع تخرج",
    # ---- language switch
    "Switch to Arabic": "التبديل إلى العربية",
    "Switch to English": "التبديل إلى الإنجليزية",
    # ---- navigation
    "Main": "القائمة الرئيسية",
    "On this page": "في هذه الصفحة",
    "How it works": "كيف يعمل",
    "Features": "المزايا",
    "Privacy": "الخصوصية",
    "FAQ": "الأسئلة الشائعة",
    "Log in": "تسجيل الدخول",
    "Create account": "إنشاء حساب",
    "Dashboard": "لوحة التحكم",
    "Learn": "تعلّم",
    "Career": "المسار المهني",
    "Coach": "المدرّب",
    "Ask questions and plan your path": "اطرح أسئلتك وخطّط لمسارك",
    "Level check": "اختبار المستوى",
    "Find out where you stand": "اعرف مستواك الحالي",
    "Roadmap": "خارطة الطريق",
    "Your three stages and stage checks": "مراحلك الثلاث واختباراتها",
    "Resources": "المصادر",
    "Courses and workshops picked for you": "دورات وورش عمل مختارة لك",
    "Open library": "المكتبة المفتوحة",
    "Openly licensed courses and books by skill": "دورات وكتب بتراخيص مفتوحة حسب المهارة",
    "Schedule": "الجدول",
    "Study sessions and your calendar": "الجلسات الدراسية وتقويمك",
    "Jobs": "الوظائف",
    "Openings that match your target role": "فرص تطابق وظيفتك المستهدفة",
    "Applications": "الطلبات",
    "Track status, contacts and follow-ups": "تابِع الحالة وجهات الاتصال والمتابعات",
    "Outreach": "التواصل",
    "Messages to recruiters, limits and stop list": "رسائل مسؤولي التوظيف والحدود وقائمة الإيقاف",
    "CV": "السيرة الذاتية",
    "Download, tailor and edit your CV": "نزّل سيرتك الذاتية وخصّصها وعدّلها",
    "LinkedIn profile": "ملف LinkedIn",
    "Draft a stronger headline and About": "صُغ عنوانًا ونبذة أقوى",
    "Career agent": "الوكيل المهني",
    "Let the AI prepare drafts for you": "دع الذكاء الاصطناعي يُعِدّ لك المسودات",
    "Profile": "الملف الشخصي",
    "My documents": "مستنداتي",
    "Settings": "الإعدادات",
    "Approvals": "الموافقات",
    "Account menu": "قائمة الحساب",
    "Signed in as": "مسجّل الدخول باسم",
    "Theme": "المظهر",
    "Auto": "تلقائي",
    "Light": "فاتح",
    "Dark": "داكن",
    "Log out": "تسجيل الخروج",
    "Open menu": "فتح القائمة",
    "Account": "الحساب",
    # ---- landing: hero
    "Personal AI career coach": "مدرّبك المهني الشخصي بالذكاء الاصطناعي",
    "From": "من",
    "to": "إلى",
    '"where am I now?"': "«أين أنا الآن؟»",
    '"where can I apply?"': "«أين أتقدّم للعمل؟»",
    "{app} finds the gaps between your skills and your target role, then guides you through a "
    "three-stage plan with real courses, practice checks and matched jobs.": "يحدّد {app} الفجوات "
    "بين مهاراتك والوظيفة التي تستهدفها، ثم يرشدك عبر خطة من ثلاث مراحل تضم دورات حقيقية "
    "واختبارات تدريبية ووظائف مطابقة لك.",
    "For students, graduates and career changers. Nothing is sent or booked without your "
    "approval.": "للطلاب والخريجين ومن يرغبون في تغيير مسارهم المهني. لا يُرسَل أو يُحجَز أي شيء "
    "دون موافقتك.",
    "Your account and all associated data have been deleted.": "تم حذف حسابك وجميع البيانات "
    "المرتبطة به.",
    # ---- landing: how it works
    "Four steps, one plan that fits your week": "أربع خطوات وخطة واحدة تناسب أسبوعك",
    "You always know what to do next, and why.": "تعرف دائمًا ما خطوتك التالية، ولماذا.",
    "Step {n}": "الخطوة {n}",
    "Tell us where you are": "أخبرنا أين أنت الآن",
    "Chat with the coach or upload your CV. Add your target role and the hours you have each "
    "week.": "تحدّث مع المدرّب أو ارفع سيرتك الذاتية. أضف الوظيفة المستهدفة وعدد الساعات المتاحة "
    "لك أسبوعيًا.",
    "See your gaps": "اكتشف فجواتك",
    "A short level check and a gap analysis show which skills the role needs and where you "
    "stand.": "يوضّح اختبار مستوى قصير وتحليلٌ للفجوات المهاراتِ التي تتطلبها الوظيفة وموقعك منها.",
    "Follow your three stages": "اتبع مراحلك الثلاث",
    "Foundations, Building skills, Professional: each with checked course and workshop links, "
    "scheduled around your time.": "الأساسيات، ثم بناء المهارات، ثم الاحتراف: لكل مرحلة روابط "
    "دورات وورش عمل موثّقة، مجدولة حسب وقتك.",
    "Prove it, then apply": "أثبت جدارتك، ثم تقدّم",
    "Pass each stage check to unlock the next. Then get matched jobs, a CV and a LinkedIn-ready "
    "profile.": "اجتز اختبار كل مرحلة لتفتح التي تليها، ثم احصل على وظائف مطابقة وسيرة ذاتية "
    "وملف جاهز لـ LinkedIn.",
    # ---- landing: features
    "What you get": "ما الذي ستحصل عليه",
    "Everything from first lesson to first application": "كل ما تحتاجه من أول درس حتى أول طلب "
    "توظيف",
    "Know where you stand and what to study.": "اعرف مستواك وما الذي عليك دراسته.",
    "Career coach": "المدرّب المهني",
    "Ask anything about your path; it remembers your goals and limits.": "اسأل عن أي شيء يخص "
    "مسارك؛ فهو يتذكر أهدافك وظروفك.",
    "A five-minute adaptive check of the skills your role needs.": "اختبار تكيّفي مدته خمس دقائق "
    "للمهارات التي تتطلبها وظيفتك.",
    "Three stages with projects and timelines sized to your hours.": "ثلاث مراحل بمشاريع وجداول "
    "زمنية تناسب ساعاتك.",
    "Courses and workshops ranked for each gap. Every link is checked.": "دورات وورش عمل مرتّبة "
    "لكل فجوة، مع التحقق من كل رابط.",
    "Practise": "تدرّب",
    "Make time for it and prove your progress.": "خصّص له وقتًا وأثبت تقدّمك.",
    "Study sessions placed in your free time, added to Google Calendar or exported as a "
    "file.": "جلسات دراسية في أوقات فراغك، تُضاف إلى تقويم Google أو تُصدَّر كملف.",
    "Workshop sign-up": "التسجيل في ورش العمل",
    "Registration forms are filled in only after you check and confirm them.": "لا تُعبّأ نماذج "
    "التسجيل إلا بعد مراجعتك وتأكيدك.",
    "Stage checks": "اختبارات المراحل",
    "Quizzes, short answers and small coding tasks that unlock the next stage.": "اختبارات قصيرة "
    "وأسئلة بإجابات موجزة ومهام برمجية صغيرة تفتح المرحلة التالية.",
    "Get hired": "احصل على وظيفة",
    "Turn your progress into applications.": "حوّل تقدّمك إلى طلبات توظيف.",
    "Job matches": "الوظائف المطابقة",
    "Openings from public job boards, scored and explained against your skills.": "فرص من منصات "
    "توظيف عامة، مع تقييم وشرح لمدى توافقها مع مهاراتك.",
    "Always up to date, tailored per job, as PDF or Word. It never adds skills you don't "
    "have.": "محدّثة دائمًا ومخصّصة لكل وظيفة بصيغة PDF أو Word، ولا تضيف أبدًا مهارات لا تملكها.",
    "A stronger headline and About section, ready to copy into LinkedIn.": "عنوان أقوى وقسم "
    "«نبذة» جاهزان للنسخ إلى LinkedIn.",
    "Recruiter emails": "رسائل لمسؤولي التوظيف",
    "A short, honest note per job, sent from your own Gmail only after you approve it.": "رسالة "
    "قصيرة وصادقة لكل وظيفة، تُرسَل من حسابك في Gmail فقط بعد موافقتك.",
    "Describe a task; it prepares drafts for you to review.": "صِف مهمة، وسيُعِدّ لك مسودات لتراجعها.",
    # ---- landing: control
    "You stay in control": "القرار بيدك",
    "AI that prepares, you who decide": "الذكاء الاصطناعي يُعِدّ، وأنت تقرّر",
    "Nothing happens without your approval": "لا شيء يحدث دون موافقتك",
    "Calendar events, workshop sign-ups, profile changes and recruiter emails wait for your "
    "approval of the exact details.": "مواعيد التقويم والتسجيل في ورش العمل وتعديلات الملف "
    "الشخصي ورسائل مسؤولي التوظيف كلها تنتظر موافقتك على تفاصيلها بدقة.",
    "No LinkedIn scraping": "لا جمع لبيانات LinkedIn",
    "The app never logs in to or reads LinkedIn. It only gives you search links and text to "
    "copy.": "لا يسجّل التطبيق الدخول إلى LinkedIn ولا يقرأ محتواه أبدًا؛ بل يمنحك روابط بحث "
    "ونصوصًا للنسخ فقط.",
    "No made-up facts": "لا معلومات مختلَقة",
    "Your CV and profile use only your own records. AI wording is checked against them, and links "
    "are checked before you see them.": "تعتمد سيرتك الذاتية وملفك على سجلاتك أنت فقط، وتُطابَق "
    "صياغة الذكاء الاصطناعي معها، ويُتحقَّق من الروابط قبل أن تراها.",
    "Your data, your call": "بياناتك، قرارك",
    "Delete your account and every record linked to it from Settings, at any time.": "احذف حسابك "
    "وكل سجل مرتبط به من الإعدادات في أي وقت.",
    "Approval queue": "قائمة الموافقات",
    "{n} waiting": "{n} بانتظار الموافقة",
    "Calendar": "التقويم",
    "Add 4 study sessions": "إضافة 4 جلسات دراسية",
    "Mon and Wed evenings, 18:00 to 19:30": "مساء الاثنين والأربعاء، من 18:00 إلى 19:30",
    "Profile update": "تحديث الملف الشخصي",
    "New headline and About section": "عنوان جديد وقسم «نبذة»",
    "Review the wording side by side before it changes": "راجع الصياغة جنبًا إلى جنب قبل تغييرها",
    "Registration": "تسجيل",
    "Python workshop sign-up": "التسجيل في ورشة Python",
    "Confirmed on 3 Nov · sent once": "تم التأكيد في 3 نوفمبر · أُرسل مرة واحدة",
    "Done": "تم",
    "Approve": "موافقة",
    "Decline": "رفض",
    "Example of the queue in your account.": "مثال على قائمة الموافقات في حسابك.",
    # ---- landing: FAQ
    "Questions": "أسئلة",
    "Good to know": "معلومات تهمّك",
    "Still unsure? Create an account and ask the coach.": "ما زلت مترددًا؟ أنشئ حسابًا واسأل المدرّب.",
    "Do I need experience to start?": "هل أحتاج إلى خبرة سابقة للبدء؟",
    "No. Students and career changers start with the coach and a short level check, and the "
    "roadmap begins from where you are.": "لا. يبدأ الطلاب ومن يغيّرون مسارهم بالتحدث مع المدرّب "
    "واختبار مستوى قصير، وتبدأ خارطة الطريق من حيث أنت.",
    "Will it apply to jobs or contact people for me?": "هل سيتقدّم للوظائف أو يتواصل مع الأشخاص "
    "نيابةً عني؟",
    "Never on its own. It can draft a short email to a hiring contact from the job post; it goes "
    "out from your own Gmail only after you approve that exact message, at most {cap} a day and "
    "once per contact. Applications you submit yourself.": "ليس من تلقاء نفسه أبدًا. يمكنه صياغة "
    "رسالة قصيرة إلى جهة التوظيف المذكورة في إعلان الوظيفة، ولا تُرسَل من حسابك في Gmail إلا بعد "
    "موافقتك على نص الرسالة نفسه، وبحدٍّ أقصى {cap} يوميًا ومرة واحدة لكل جهة. أما طلبات التوظيف "
    "فتقدّمها بنفسك.",
    "Does it use my LinkedIn account?": "هل يستخدم حسابي في LinkedIn؟",
    "Only if you choose to sign in with LinkedIn, which shares your name and email. The app never "
    "reads or changes anything else on LinkedIn.": "فقط إذا اخترت تسجيل الدخول عبر LinkedIn، "
    "وعندها يُشارَك اسمك وبريدك الإلكتروني فقط. لا يقرأ التطبيق أو يغيّر أي شيء آخر في LinkedIn.",
    "Where do the jobs come from?": "من أين تأتي الوظائف؟",
    "From job boards with public interfaces, such as Arbeitnow and Adzuna. Every match links to "
    "the original post and names its source.": "من منصات توظيف ذات واجهات برمجية عامة مثل "
    "Arbeitnow وAdzuna. وكل وظيفة مطابقة ترتبط بالإعلان الأصلي وتذكر مصدره.",
    "Are the course links real?": "هل روابط الدورات حقيقية؟",
    "Yes. Links come from web search or a checked starter list and are tested before you see "
    "them. The AI never writes links.": "نعم. تأتي الروابط من البحث على الويب أو من قائمة أولية "
    "موثّقة، ويُختبر كل منها قبل أن تراه. ولا يكتب الذكاء الاصطناعي الروابط أبدًا.",
    "Can I delete my data?": "هل يمكنني حذف بياناتي؟",
    "Yes. Settings → Delete account removes your profile, documents, plans, results, job matches "
    "and linked accounts.": "نعم. من الإعدادات ← حذف الحساب يمكنك إزالة ملفك الشخصي ومستنداتك "
    "وخططك ونتائجك ووظائفك المطابقة وحساباتك المرتبطة.",
    # ---- landing: closing CTA
    "Start with where you are today.": "ابدأ من حيث أنت اليوم.",
    "Set your target role, take the level check and get your first stage in minutes.": "حدّد "
    "وظيفتك المستهدفة، وأجرِ اختبار المستوى، واحصل على مرحلتك الأولى خلال دقائق.",
    "Go to dashboard": "الانتقال إلى لوحة التحكم",
    "Create a free account": "أنشئ حسابًا مجانيًا",
}
