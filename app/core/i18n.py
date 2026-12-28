"""English/Arabic interface text. Templates call ``_("English text")``; English is the key and the
fallback, so a string without an Arabic entry still renders. Every page follows the ``lang``
cookie (the switch in the header); Arabic pages are right-to-left.

- ``_("...")`` for text written in a template (a test checks each has an Arabic entry), and
  ``_n("{n} event", "{n} events", count)`` when the English changes with a number;
- ``value | t`` for text that comes from Python (widget titles, skill names, messages): it is
  translated when the catalogue has it, otherwise shown as it is;
- ``date | short_date`` for "05 Jan" style dates with Arabic month names, and
  ``local_when(dt, tz)`` for a weekday, date and time in the user's time zone.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import date, datetime
from typing import Any

from fastapi import Request
from jinja2 import pass_context
from jinja2.runtime import Context
from markupsafe import Markup

LANG_COOKIE = "lang"
LANGUAGES = ("en", "ar")
DEFAULT_LANG = "en"


def request_lang(request: Request | None) -> str:
    value = request.cookies.get(LANG_COOKIE, "") if request is not None else ""
    return value if value in LANGUAGES else DEFAULT_LANG


def translate(text: str, lang: str, **values: Any) -> str:
    out = AR.get(text, AR_APP.get(text, text)) if lang == "ar" else text
    return out.format(**values) if values else out


def context_lang(ctx: Context) -> str:
    """The page's language; partials rendered on their own (HTMX) read the cookie."""
    lang = ctx.get("ui_lang")
    return lang if lang in LANGUAGES else request_lang(ctx.get("request"))


def _markup(text: str, lang: str, **values: Any) -> Markup:
    """Template text is written by us, so it renders as written (like literal template text);
    values filled into it are escaped."""
    out = Markup(AR.get(text, AR_APP.get(text, text)) if lang == "ar" else text)
    return out.format(**values) if values else out


@pass_context
def gettext(ctx: Context, text: str, **values: Any) -> Markup:
    return _markup(text, context_lang(ctx), **values)


@pass_context
def ngettext(ctx: Context, singular: str, plural: str, n: int, **values: Any) -> Markup:
    """``_n("{n} event", "{n} events", count)``: English picks the form by count; each form has
    its own Arabic entry, written so it reads correctly with any number."""
    lang = context_lang(ctx)
    if lang == "ar" and plural in _COUNTED:  # 2, 3-10 and 11+ take different forms
        return Markup(_count(str(n), _COUNTED[plural]))
    if lang == "ar" and plural in _NOUNS:  # the template prints the number itself
        return Markup(_form(n, _NOUNS[plural]))
    return _markup(singular if n == 1 else plural, lang, n=n, **values)


@pass_context
def translate_known(ctx: Context, value: Any) -> Any:
    """`| t`: translate text from Python when the catalogue has it (or it is one of the sentences
    the roadmap builder writes, below); anything else, such as AI-written text, unchanged."""
    if isinstance(value, str) and context_lang(ctx) == "ar":
        known = AR.get(value, AR_APP.get(value))
        return known if known is not None else _generated(value)
    return value


def _known(text: str) -> str:
    return AR.get(text, AR_APP.get(text, text))


_LEVEL = {"beginner": "المبتدئ", "intermediate": "المتوسط", "advanced": "المتقدّم"}
_WEEKS = ("أسبوع واحد", "أسبوعين", "أسابيع", "أسبوعًا", "أسبوع")
_HOURS = ("ساعة واحدة", "ساعتين", "ساعات", "ساعة", "ساعة")
_COUNTED = {"{n} weeks": _WEEKS}
_NOUNS = {"resources": ("مورد", "موردان", "موارد", "موردًا", "مورد")}


def _form(n: int, forms: tuple[str, str, str, str, str]) -> str:
    """The noun for 1, 2, 3-10, 11-99, and the round hundreds (and 0)."""
    if n in (1, 2):
        return forms[n - 1]
    if 3 <= n % 100 <= 10:
        return forms[2]
    return forms[3] if n % 100 > 10 else forms[4]


def _count(number: str, forms: tuple[str, str, str, str, str]) -> str:
    """An Arabic number and its noun after a preposition: 'أسبوعين', '5 أسابيع', '12 أسبوعًا',
    '100 أسبوع', '4.5 ساعة'."""
    value = float(number)
    if not value.is_integer():
        return f"{number} {forms[4]}"
    n = int(value)
    return _form(n, forms) if n in (1, 2) else f"{n} {_form(n, forms)}"


_LEVELS = "none|beginner|intermediate|advanced"
# Sentences app/services/roadmap.py, gap_analysis.py and (_JOB, below) job_matching.py store in
# English, rebuilt in Arabic with
# the skill, level and project names translated.
_GENERATED: tuple[tuple[re.Pattern[str], Callable[[re.Match[str]], str]], ...] = (
    (
        re.compile(rf"^(?P<skill>.+): (?P<a>{_LEVELS}) → (?P<b>{_LEVELS})(?P<opt> \(optional\))?$"),
        lambda m: (
            f"{_known(m['skill'])}: {_known(m['a'])} ← {_known(m['b'])}"
            + (" (اختيارية)" if m["opt"] else "")
        ),
    ),
    (
        re.compile(r"^Reach (?P<level>beginner|intermediate|advanced) level in (?P<skill>.+)$"),
        lambda m: f"الوصول إلى المستوى {_LEVEL[m['level']]} في {_known(m['skill'])}",
    ),
    (
        re.compile(r"^Optional: get started with (?P<skill>.+)$"),
        lambda m: f"اختياري: ابدأ بتعلّم {_known(m['skill'])}",
    ),
    (
        re.compile(r"^Complete the learning topics \((?P<n>\d+) h\)$"),
        lambda m: f"أكمل موضوعات التعلّم ({m['n']} س)",
    ),
    (
        re.compile(r"^Build and publish the project: (?P<title>.+)$"),
        lambda m: f"ابنِ المشروع وانشره: {_known(m['title'])}",
    ),
    (
        re.compile(r"^Pass the stage check to finish your roadmap$"),
        lambda m: "اجتز اختبار المرحلة لتُنهي خارطة طريقك",
    ),
    (
        re.compile(r"^Pass the stage check to unlock the next stage$"),
        lambda m: "اجتز اختبار المرحلة لتفتح المرحلة التالية",
    ),
    (
        re.compile(
            r"^About (?P<w>\d+) weeks at (?P<h>[\d.]+) hours a week to go from where you are now "
            r"to (?P<role>.+) readiness, in three stages\.$"
        ),
        lambda m: (
            f"نحو {_count(m['w'], _WEEKS)} بمعدل {_count(m['h'], _HOURS)} أسبوعيًا للانتقال "
            f"من مستواك الحالي إلى الجاهزية لوظيفة {_known(m['role'])}، على ثلاث مراحل."
        ),
    ),
    (
        re.compile(
            r"^About (?P<w>\d+) weeks at (?P<h>[\d.]+) hours a week to take the skills you chose "
            r"from where you are now to intermediate level\.$"
        ),
        lambda m: (
            f"نحو {_count(m['w'], _WEEKS)} بمعدل {_count(m['h'], _HOURS)} أسبوعيًا للارتقاء "
            "بالمهارات التي اخترتها من مستواك الحالي إلى المستوى المتوسط."
        ),
    ),
    (
        re.compile(
            r"^(?P<n>\d+) of your skill levels are self-reported or from your CV\. "
            r"Take the level check to verify them\.$"
        ),
        lambda m: (
            f"مستويات مهاراتك المقيّمة ذاتيًا أو المأخوذة من سيرتك الذاتية: {m['n']}. "
            "خُض اختبار تحديد المستوى للتحقق منها."
        ),
    ),
    # Outreach: messages that name an address.
    (
        re.compile(r"^(\S+) is on your stop list\. Nothing will be sent to it\.$"),
        lambda m: f"أُضيف {m[1]} إلى قائمة الحظر. لن يُرسَل إليه أي شيء.",
    ),
    (
        re.compile(r"^(\S+) is on your stop list(?:, so nothing can be sent to it)?\.$"),
        lambda m: f"العنوان {m[1]} في قائمة الحظر، فلا يمكن إرسال شيء إليه.",
    ),
    (
        re.compile(
            r"^You already wrote to (\S+) on (\d\d \w{3} \d{4})\. (?:Use its follow-up instead\."
            r"|To avoid repeated messages, only the follow-up draft of that message can be sent to "
            r"this contact\.)$"
        ),
        lambda m: (
            f"سبق أن راسلت {m[1]} بتاريخ {_arabic_date(m[2])}. لتجنّب تكرار الرسائل، لا يمكن أن "
            "تُرسَل إلى جهة الاتصال هذه إلا مسودة المتابعة لتلك الرسالة."
        ),
    ),
    (
        re.compile(r"^Sent from your Gmail to (\S+)\.$"),
        lambda m: f"أُرسلت من Gmail الخاص بك إلى {m[1]}.",
    ),
    (
        re.compile(
            r"^You reached today's limit of (\d+) emails\. It resets 24 hours after your earlier "
            r"sends\.$"
        ),
        lambda m: f"بلغت الحد اليومي لعدد الرسائل ({m[1]}). ويتجدّد بعد 24 ساعة من رسائلك السابقة.",
    ),
    (
        re.compile(r"^Follow-up draft ready for (\S+)$"),
        lambda m: f"مسودة المتابعة جاهزة لإرسالها إلى {m[1]}",
    ),
)


def _arabic_date(text: str) -> str:
    return format_date(datetime.strptime(text, "%d %b %Y"), "ar", year=True)


_SKILLS = ("مهارة واحدة", "مهارتين", "مهارات", "مهارة", "مهارة")
_JOB = re.compile(
    r"^(?:The title matches your target role \((?P<title>.+?)\)\. "
    r"|It asks for (?P<n>\d+) skill(?:s|\(s\))? from your target role \((?P<role>.+?)\)\. )?"
    r"(?:You have (?P<have>\d+) of the (?P<of>\d+) skills it mentions(?:: (?P<names>.+?))?\."
    r"|The listing doesn't name specific skills we can compare; read it to judge\.)"
    r"(?: Below the level it likely needs: (?P<below>.+?)\.)?"
    r"(?: Still missing: (?P<missing>.+?)\.)?"
    r"(?P<entry> Entry-level role(?P<student>, a good fit for a student)?\.)?"
    r"(?P<senior> Senior role: it likely asks for more experience than your profile shows\.)?"
    r" (?:(?P<remote>Remote)|(?P<unknown>Location not stated)"
    r"|In (?P<place>.+?)(?P<move> \(would mean relocating\))?)\.$"
)


def _known_list(text: str) -> str:
    """'SQL (verified), Data structures (lists, dicts, sets)' with each name translated. A name can
    hold commas itself, so the longest run of parts the catalogue knows is taken as one name."""
    parts, out = text.split(", "), []
    while parts:
        for size in range(len(parts), 0, -1):
            name = ", ".join(parts[:size])
            plain = name.removesuffix(" (verified)")
            if size == 1 or _known(plain) != plain:
                out.append(_known(plain) + (" (تم التحقق منها)" if plain != name else ""))
                del parts[:size]
                break
    return "، ".join(out)


def _job_explanation(m: re.Match[str]) -> str:
    """Why a job was suggested: the sentences job_matching.score_job stores, in Arabic."""
    out = []
    if m["title"]:
        out.append(f"المسمّى الوظيفي يطابق وظيفتك المستهدفة ({_known(m['title'])}).")
    if m["n"]:
        role = _known(m["role"])
        out.append(f"يتطلب {_count(m['n'], _SKILLS)} من مهارات وظيفتك المستهدفة ({role}).")
    if m["of"]:
        names = f": {_known_list(m['names'])}" if m["names"] else ""
        out.append(f"لديك {m['have']} من أصل {m['of']} من المهارات التي يذكرها الإعلان{names}.")
    else:
        out.append("لا يذكر الإعلان مهارات محددة يمكن مقارنتها؛ اقرأه لتحكم بنفسك.")
    if m["below"]:
        out.append(f"أقل من المستوى المطلوب على الأرجح: {_known_list(m['below'])}.")
    if m["missing"]:
        out.append(f"ما زال ينقصك: {_known_list(m['missing'])}.")
    if m["entry"]:
        out.append("وظيفة للمبتدئين" + ("، وهي مناسبة للطلاب." if m["student"] else "."))
    if m["senior"]:
        out.append("وظيفة لذوي الخبرة: تتطلب على الأرجح خبرة أكثر مما يظهر في ملفك الشخصي.")
    if m["place"]:
        out.append(f"الموقع: {m['place']}" + (" (قد يتطلب الانتقال)." if m["move"] else "."))
    else:
        out.append("العمل عن بُعد." if m["remote"] else "الموقع غير مذكور.")
    return " ".join(out)


def _generated(text: str) -> str:
    for pattern, arabic in (*_GENERATED, (_JOB, _job_explanation)):
        match = pattern.match(text)
        if match:
            return arabic(match)
    return text


AR_MONTHS = (
    "يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو",
    "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر",
)  # fmt: skip
AR_DAYS = ("الإثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد")


def format_date(
    value: Any, lang: str, *, year: bool = False, time: bool = False, day: bool = False
) -> str:
    """'05 Jan', '05 Jan 2027', '05 Jan 2027, 18:00', 'Mon 05 Jan 2027, 18:00'; Arabic names on
    Arabic pages."""
    if value is None:
        return ""
    if isinstance(value, str):  # dates stored inside a roadmap's JSON
        value = date.fromisoformat(value[:10])
    if lang == "ar":
        out = f"{value.day} {AR_MONTHS[value.month - 1]}" + (f" {value.year}" if year else "")
        out = f"{AR_DAYS[value.weekday()]} {out}" if day else out
        return f"{out}، {value:%H:%M}" if time else out
    fmt = ("%a " if day else "") + ("%d %b %Y" if year else "%d %b") + (", %H:%M" if time else "")
    return value.strftime(fmt)


@pass_context
def short_date(ctx: Context, value: Any, year: bool = False, time: bool = False) -> str:
    """`date | short_date`, `| short_date(true)` with the year, `| short_date(true, true)` with the
    time as well."""
    return format_date(value, context_lang(ctx), year=year, time=time)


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
    "FAQ": "الأسئلة الشائعة",
    "Log in": "تسجيل الدخول",
    "Create account": "إنشاء حساب",
    "Dashboard": "لوحة التحكم",
    "Learn": "تعلّم",
    "Career": "المسار المهني",
    "In future development": "ضمن التطوير المستقبلي",
    "Under Development": "قيد التطوير",
    "The {part} section isn't open yet. It will be added in a later version of the site.": "قسم "
    "{part} غير متاح بعد، وسيُضاف في إصدار لاحق من الموقع.",
    "Coach": "المدرّب",
    "Ask questions and plan your path": "اطرح أسئلتك وخطّط لمسارك",
    "Level check": "اختبار تحديد المستوى",
    "Find out where you stand": "اعرف مستواك الحالي",
    "Roadmap": "خارطة الطريق",
    "Your three stages and stage checks": "مراحلك الثلاث واختباراتها",
    "Resources": "الموارد",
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
    "Messages to recruiters, limits and stop list": "رسائل مسؤولي التوظيف والحدود وقائمة الحظر",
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
    "Your step-by-step path from learning to your first job.": "طريقك خطوة بخطوة من التعلّم إلى "
    "وظيفتك الأولى.",
    "Your account and all associated data have been deleted.": "تم حذف حسابك وجميع البيانات "
    "المرتبطة به.",
    # ---- landing: how it works
    "Four steps, one plan that fits your week": "أربع خطوات وخطة واحدة تناسب أسبوعك",
    "You always know what to do next, and why.": "تعرف دائمًا ما خطوتك التالية، ولماذا.",
    "Step {n}": "الخطوة {n}",
    "Tell us where you are": "أخبرنا أين أنت الآن",
    "Upload your CV or fill in a short profile. Add your target role and the hours you have each "
    "week.": "ارفع سيرتك الذاتية أو املأ ملفًا شخصيًا قصيرًا. أضف الوظيفة المستهدفة وعدد الساعات "
    "المتاحة لك أسبوعيًا.",
    "See your gaps": "اكتشف فجواتك",
    "A short level check and a gap analysis show which skills the role needs and where you "
    "stand.": "يوضّح اختبار قصير لتحديد المستوى وتحليلٌ للفجوات "
    "المهاراتِ التي تتطلبها الوظيفة وموقعك منها.",
    "Follow your three stages": "اتبع مراحلك الثلاث",
    "Foundations, Building skills, Professional: each with checked course and workshop links, "
    "scheduled around your time.": "الأساسيات، ثم بناء المهارات، ثم الاحتراف: لكل مرحلة روابط "
    "دورات وورش عمل تم التحقق منها، مجدولة حسب وقتك.",
    "Prove it, then apply": "أثبت جدارتك، ثم تقدّم",
    "Pass each stage check to unlock the next. Then get matched jobs, a CV and a LinkedIn-ready "
    "profile.": "اجتز اختبار كل مرحلة لتفتح التي تليها، ثم احصل على وظائف مطابقة وسيرة ذاتية "
    "وملف جاهز لـ LinkedIn.",
    "Prove what you learned": "أثبت ما تعلّمته",
    "Pass each stage check to unlock the next. Then find matching jobs and track your "
    "applications.": "اجتز اختبار كل مرحلة لتفتح التي تليها، ثم ابحث عن وظائف مطابقة وتابِع طلباتك.",
    "Pass each stage check to unlock the next, until your roadmap is complete.": "اجتز اختبار كل "
    "مرحلة لتفتح التي تليها، حتى تكتمل خارطة طريقك.",
    # ---- landing: features
    "What you get": "ما الذي ستحصل عليه",
    "Everything from first lesson to first application": "كل ما تحتاجه من أول درس حتى أول طلب "
    "توظيف",
    "Everything from first lesson to last stage check": "كل ما تحتاجه من أول درس حتى آخر اختبار "
    "مرحلة",
    "Free courses and books under open licences, in English and Arabic.": "دورات وكتب مجانية "
    "بتراخيص مفتوحة، بالإنجليزية والعربية.",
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
    "Every job you save, with its status, your notes and a follow-up date.": "كل وظيفة تحفظها، مع "
    "حالتها وملاحظاتك وموعد المتابعة.",
    "Always up to date, tailored per job, as PDF or Word. It never adds skills you don't "
    "have.": "محدّثة دائمًا ومخصّصة لكل وظيفة بصيغة PDF أو Word، ولا تضيف أبدًا مهارات لا تملكها.",
    "A stronger headline and About section, ready to copy into LinkedIn.": "عنوان أقوى وقسم "
    "«نبذة» جاهزان للنسخ إلى LinkedIn.",
    "Recruiter emails": "رسائل لمسؤولي التوظيف",
    "A short, honest note per job, sent from your own Gmail only after you approve it.": "رسالة "
    "قصيرة وصادقة لكل وظيفة، تُرسَل من حسابك في Gmail فقط بعد موافقتك.",
    "Describe a task; it prepares drafts for you to review.": "صِف مهمة، وسيُعِدّ لك مسودات لتراجعها.",
    # ---- landing: control
    # ---- landing: FAQ
    "Questions": "أسئلة",
    "Good to know": "معلومات تهمّك",
    "Still unsure? Create an account and try it. It's free.": "ما زلت مترددًا؟ أنشئ حسابًا وجرّبه "
    "بنفسك، فهو مجاني.",
    "Do I need experience to start?": "هل أحتاج إلى خبرة سابقة للبدء؟",
    "No. Students and career changers start with a short level check, and the roadmap begins from "
    "where you are.": "لا. يبدأ الطلاب ومن يغيّرون مسارهم باختبار قصير لتحديد المستوى، وتبدأ خارطة "
    "الطريق من حيث أنت.",
    "Can I look for jobs here?": "هل يمكنني البحث عن وظائف هنا؟",
    "Not yet. The Career section is in future development. Today the site covers your level "
    "check, roadmap, resources and schedule.": "ليس بعد. قسم المسار المهني ضمن التطوير المستقبلي. "
    "أما اليوم فيغطي الموقع اختبار تحديد المستوى وخارطة الطريق والموارد والجدول.",
    "Will it apply to jobs or contact people for me?": "هل سيتقدّم للوظائف أو يتواصل مع الأشخاص "
    "نيابةً عني؟",
    "Never on its own. It can draft a short email to a hiring contact from the job post; it goes "
    "out from your own Gmail only after you approve that exact message, at most {cap} a day and "
    "once per contact. Applications you submit yourself.": "ليس من تلقاء نفسه أبدًا. يمكنه صياغة "
    "رسالة قصيرة إلى جهة التوظيف المذكورة في إعلان الوظيفة، ولا تُرسَل من حسابك في Gmail إلا بعد "
    "موافقتك على نص الرسالة نفسه، وبحدٍّ أقصى {cap} يوميًا ومرة واحدة لكل جهة. أما طلبات التوظيف "
    "فتقدّمها بنفسك.",
    "No. You apply yourself on the original job page, and the app never contacts anyone for "
    "you.": "لا. تتقدّم بنفسك من صفحة الوظيفة الأصلية، ولا يتواصل التطبيق مع أي شخص نيابةً عنك.",
    "Does it use my LinkedIn account?": "هل يستخدم حسابي في LinkedIn؟",
    "No. The app never signs in to, reads or changes anything on LinkedIn. It only gives "
    "you search links and text to copy.": "لا. لا يسجّل التطبيق الدخول إلى LinkedIn ولا يقرأ "
    "أو يغيّر أي شيء فيه أبدًا؛ بل يمنحك روابط بحث ونصوصًا للنسخ فقط.",
    "Where do the jobs come from?": "من أين تأتي الوظائف؟",
    "From job boards with public interfaces, such as Arbeitnow and Adzuna. Every match links to "
    "the original post and names its source.": "من منصات توظيف ذات واجهات برمجية عامة مثل "
    "Arbeitnow وAdzuna. وكل وظيفة مطابقة ترتبط بالإعلان الأصلي وتذكر مصدره.",
    "Are the course links real?": "هل روابط الدورات حقيقية؟",
    "Yes. Links come from web search or a checked starter list and are tested before you see "
    "them. The AI never writes links.": "نعم. تأتي الروابط من البحث على الويب أو من قائمة أولية "
    "تم التحقق منها، ويُختبر كل رابط قبل أن تراه. ولا يكتب الذكاء الاصطناعي الروابط أبدًا.",
    "Can I delete my data?": "هل يمكنني حذف بياناتي؟",
    "Yes. Settings → Delete account removes your profile, documents, plans, results, job matches "
    "and linked accounts.": "نعم. من الإعدادات ← حذف الحساب يمكنك إزالة ملفك الشخصي ومستنداتك "
    "وخططك ونتائجك ووظائفك المطابقة وحساباتك المرتبطة.",
    # ---- landing: closing CTA
}


from app.core.i18n_app import AR_APP  # noqa: E402  (after AR, keeps one source per area)
