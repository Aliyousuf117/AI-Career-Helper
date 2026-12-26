# Requirements and traceability

What the system must do, where each requirement is implemented, how it is tested, and its honest
status. "Mocked in tests" means the automated tests replace the outside service with a fake; the
manual checklist in [evaluation.md](evaluation.md#7-end-to-end-test-plan-for-the-real-integrations)
covers the real service.

Status key: **Works** (runs end to end without keys) · **Needs key** (implemented and tested with
mocks; needs the named key to run for real) · **Not live-verified** (never run against the real
service yet).

## Functional requirements

| # | Requirement | Implementation | Tests | Status |
|---|---|---|---|---|
| F1 | Register and log in with email; sign in with Google (official OIDC) | `api/auth.py`, `services/auth_service.py`, `integrations/oauth.py` | `test_auth.py`, `test_oauth.py` | Email: Works. Google: Needs key, Not live-verified |
| F2 | Profile: status, target role, hours, goal date, budget; certificates, experience, projects | `api/me.py`, `api/pages.py`, `services/profile_service.py` | `test_profile.py` | Works |
| F3 | Learning chatbot that collects goals and constraints | `agents/chatbot.py` (tool use, SSE) | `test_chatbot.py` (scripted model) | Needs key (`ANTHROPIC_API_KEY`), Not live-verified. Hidden for now (`COACH_ENABLED`) |
| F4 | CV/certificate upload and extraction, reviewed before saving | `services/documents.py` | `test_documents.py`; evaluation (CV extraction) | Keyword path: Works. AI extraction: Needs key |
| F5 | Adaptive level assessment | `services/assessment.py`, `data/assessment_bank.json` | `test_assessment.py`; evaluation (consistency) | Works (bank); AI questions: Needs key |
| F6 | Gap analysis against a target role | `services/gap_analysis.py`, `data/taxonomy.json` | `test_gap_analysis.py`; evaluation (roadmap) | Works |
| F7 | Three-stage roadmap with hours, weeks and projects | `services/roadmap.py` | `test_roadmap.py`; evaluation (roadmap) | Works; AI wording: Needs key |
| F8 | Find, rank and validate learning resources; no invented links | `services/resources.py`, `integrations/search.py`, `integrations/link_check.py` | `test_resources.py`; evaluation (resources) | Starter list: Works. Live search: Needs key (`TAVILY_API_KEY`) |
| F9 | Study schedule; calendar events after approval; `.ics` export | `services/scheduling.py`, `integrations/google_calendar.py`, `integrations/ics.py` | `test_scheduling.py` | `.ics`: Works. Google Calendar: Needs key, Not live-verified |
| F10 | Workshop registration only after the user confirms the exact form | `services/registration.py`, `integrations/registration.py` | `test_registration.py` (+ opt-in real-browser test) | Works with a browser installed |
| F11 | Stage checks (MCQ, short answer, code) and progression | `services/stage_check.py`, `services/sandbox.py`, `sandbox_service.py` | `test_stage_check.py` | Works; AI questions/marking: Needs key |
| F12 | Job matching from legal sources with explanations | `services/job_matching.py`, `integrations/jobs.py` | `test_jobs.py`; evaluation (job matching) | Arbeitnow: Works (live-verified, needs internet). Adzuna/JSearch: Needs key, Not live-verified. Switched off for now (`CAREER_ENABLED`) |
| F13 | LinkedIn profile drafts grounded in records, applied after approval, with undo | `services/career_profile.py` | `test_career.py` | Template: Works; AI wording: Needs key. Switched off for now (`CAREER_ENABLED`) |
| F14 | CV generator (PDF, Word) and job-tailored versions | `services/cv.py` | `test_career.py` | Works. Switched off for now (`CAREER_ENABLED`) |
| F15 | Career agent with a tool registry and permission levels | `agents/career_agent.py`, `agents/tools.py` | `test_career.py`, `test_outreach.py` (scripted model) | Needs key, Not live-verified. Switched off for now (`CAREER_ENABLED`) |
| F16 | Recruiter email: verified-only content, approval of the exact message, sent once | `services/outreach.py`, `integrations/gmail.py` | `test_outreach.py`; evaluation (messages, duplicates) | Draft and copy-and-send: Works. Gmail: Needs key, Not live-verified. Switched off for now (`CAREER_ENABLED`) |
| F17 | Application tracker with statuses, contacts, follow-ups | `services/applications.py` | `test_outreach.py` | Works. Switched off for now (`CAREER_ENABLED`) |
| F18 | Approval queue for every external action | `services/approvals.py` | `test_scheduling.py`, `test_career.py`, `test_outreach.py`, `test_ui.py`; evaluation (duplicates) | Works |
| F19 | Reminders and follow-up drafts in the background | `core/scheduler.py`, `services/notifications.py` | `test_scheduling.py`, `test_outreach.py` | Works |
| F20 | Complete journey from registration to tracked outcome | all of the above | `test_e2e_journey.py` | Works (outside services mocked) |
| F21 | Four-step setup after sign-up (skills, formats, schedule, about you), each step skippable | `services/setup.py`, `api/welcome.py` | `test_setup.py` | Works |
| F22 | Customizable dashboard: reorder, resize, hide, add back, reset | `services/dashboard.py`, `static/js/dashboard.js` | `test_dashboard.py` | Works |
| F23 | Arabic interface on every page, signed in or not, with a language switch (right to left) | `core/i18n.py`, `core/ar_app.json` | `test_i18n.py` | Works |
| F24 | Open educational resources library: 272 free, openly licensed resources in 20 career fields, English and Arabic, each with a checked link and licence | `services/oer.py`, `api/oer.py`, `data/oer_catalog.json`, `scripts/verify_oer.py` | `test_oer.py`, `test_oer_scripts.py` | Works |

## Non-functional requirements

| # | Requirement | How it is met | Tests |
|---|---|---|---|
| N1 | No LinkedIn scraping, unofficial APIs or automation | Only OIDC sign-in and plain search links | `test_jobs.py` (search-link format) |
| N2 | Never invent URLs, courses, jobs, credentials, experience or skills | Structure computed in code; AI output checked against records, numbers and links; templates as fallback | `test_resources.py`, `test_career.py`, `test_outreach.py` |
| N3 | Explicit approval for every external action | Approval queue with exact payloads, one-time claim, expiry | see F18 |
| N4 | Prompt-injection defence | CVs, job posts, web results and answers fenced as data; tool permissions enforced in code | `test_documents.py`, `test_outreach.py`, `test_stage_check.py`, `test_career.py` |
| N5 | Secrets only in the environment | `pydantic-settings`; `.env` git-ignored; production refuses placeholder `SECRET_KEY`; OAuth tokens Fernet-encrypted | `test_security.py`, `test_docs.py` |
| N6 | Authentication and per-user data isolation | bcrypt, JWT in httpOnly cookies; every query scoped to the user | `test_auth.py`, plus isolation tests in 10 feature files (documents, assessment, roadmap, resources, scheduling, registration, stage checks, jobs, career, outreach) |
| N7 | Abuse limits | Per-IP rate limits (not forgeable through `X-Forwarded-For`); outreach cap, stop list, one first message per contact | `test_auth.py`, `test_security.py`, `test_outreach.py` |
| N8 | Safe handling of uploads and learner code | Type/size checks on uploads; code checks in a sandbox (isolated container in Docker) | `test_documents.py`, `test_stage_check.py`; CI docker job |
| N9 | Comply with third-party terms | Job source attribution (Adzuna label), Remotive opt-in, no CAPTCHA solving, Gmail send-only scope | `test_jobs.py` (Remotive opt-in), `test_registration.py` (CAPTCHA and payment pages stop), `test_outreach.py` |
| N10 | Accessible, mobile-friendly UI with dark mode | Semantic HTML, keyboard navigation, skip link, reduced-motion support, system/light/dark theme | `test_ui.py` |
| N11 | Works offline for a demo | Pre-built CSS and vendored htmx (no CDN); deterministic fallbacks for every AI feature | `test_ui.py` |
| N12 | Maintainable, typed code | ruff, mypy, Alembic migrations checked against the models, CI | CI workflow |

## MVP and optional features

All MVP features (F1-F20, N1-N12) are implemented. Optional items not built: posting to LinkedIn
(not allowed by its terms for this use), reading the Gmail inbox for replies (the app asks for the
send-only scope on purpose; users mark replies themselves), and multi-process scaling (rate limits and
the scheduler are in-memory; see [deployment.md](deployment.md#4-production-checklist)).
