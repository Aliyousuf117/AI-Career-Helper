# AI-Career-Helper

ILT Final Project Code. **AI Career Helper** is an AI-powered web application that acts as a
personal career coach. It takes a student or job seeker from *"where am I now?"* to *"what should I
do next, and where can I apply?"*

> AI recommendations are guidance, not guarantees. No external action (calendar, registration,
> email) happens without the user's explicit approval.

## Build status

| Phase | Scope | Status |
|------:|-------|--------|
| 1 | Project skeleton, DB models, auth (email + LinkedIn + Google), profile page | ✅ done |
| 2 | Chatbot: status, experience extraction (CV upload), constraints, level assessment | ✅ done |
| 3 | Gap analysis + three-stage roadmap | ✅ done |
| 4 | Resource search and ranking | ✅ done |
| 5 | Google Calendar + approved auto-registration | ✅ done |
| 6 | Quizzes / coding tasks, scoring, stage progression | ✅ done |
| 7 | Job matching (legal providers + LinkedIn search links) | ✅ done |
| 8 | Career agent: profile optimizer, CV generator, approval queue | ✅ done |
| 9 | Recruiter outreach via Gmail with safety limits, application tracker | ✅ done |
| 10 | Testing, Docker, CI, README, demo script | ⏳ |

## Tech stack

Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2 (async) + Alembic, SQLite (dev) / PostgreSQL
(prod), Jinja2 + HTMX + Tailwind (mobile-first), Anthropic Claude API (`CLAUDE_MODEL`), Authlib
(LinkedIn OpenID Connect, Google OAuth 2.0), bcrypt + JWT in httpOnly cookies, Fernet-encrypted
OAuth tokens, pytest + ruff + mypy, Docker.

## Quick start (Windows / macOS / Linux)

```bash
python -m venv .venv
# Windows:  .venv\Scripts\activate      macOS/Linux:  source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # then edit values (all optional for a local demo)
python -m scripts.seed --demo   # skill taxonomy + demo@example.com / demo12345
uvicorn app.main:app --reload
```

Open http://localhost:8000. API docs are at http://localhost:8000/api/docs.

Run the tests and linters:

```bash
pytest -q
ruff check app tests scripts
```

### With Docker (PostgreSQL)

```bash
cp .env.example .env
docker compose up --build
```

The container runs `alembic upgrade head`, seeds the taxonomy, and starts Uvicorn on port 8000.

## Environment variables

See [.env.example](.env.example). The important ones:

| Variable | Purpose |
|----------|---------|
| `SECRET_KEY` | Signs JWTs and the session cookie. Use a long random value. |
| `TOKEN_ENCRYPTION_KEY` | Fernet key that encrypts OAuth tokens at rest. Required in production. |
| `DATABASE_URL` | `sqlite+aiosqlite:///./data/dev.db` or `postgresql+asyncpg://…` |
| `AUTO_CREATE_TABLES` | `true` for local dev. Set `false` and use Alembic in production. |
| `ANTHROPIC_API_KEY`, `CLAUDE_MODEL` | Claude API key and model id (default `claude-opus-5-5`). |
| `SEARCH_PROVIDER`, `TAVILY_API_KEY` | Web search for learning resources (Tavily, free tier 1,000 searches a month). Optional: without a key the built-in starter list is used. |
| `LINKEDIN_CLIENT_ID/SECRET` | "Sign in with LinkedIn" (OpenID Connect). Redirect: `{BASE_URL}/auth/linkedin/callback` |
| `CV_FONT_PATH` | Optional `.ttf` for CV PDFs (Arabic and other non-Latin names). DejaVu, Arial or Liberation are found automatically. |
| `OUTREACH_DAILY_CAP`, `OUTREACH_FOLLOW_UP_DAYS` | Gmail sends per rolling 24 hours (default 10; every attempt counts) and the days before a follow-up *draft* appears (default 7). |
| `GOOGLE_CLIENT_ID/SECRET` | Google sign-in. Calendar/Gmail scopes are requested later, only when needed. Redirect: `{BASE_URL}/auth/google/callback` |

Generate a Fernet key:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

## Architecture

```mermaid
flowchart LR
    Browser["Browser<br/>(Jinja2 + HTMX + Tailwind)"] -->|HTML / HTMX / SSE| API
    subgraph FastAPI app
      API["app/api<br/>routers"] --> Services["app/services<br/>business logic"]
      Services --> Models["app/models<br/>SQLAlchemy"]
      Services --> Agents["app/agents<br/>chatbot + career agent<br/>(Claude tool use)"]
      Agents --> Integrations["app/integrations<br/>search, jobs, calendar,<br/>gmail, registration"]
    end
    Models --> DB[(SQLite / PostgreSQL)]
    Agents --> Claude[[Claude API]]
    Integrations --> Ext[[Search API · Job APIs ·<br/>Google Calendar · Gmail · Playwright]]
    API --> OAuth[[LinkedIn OIDC · Google OAuth]]
```

```
app/
  api/           routers: auth (pages + JSON + OAuth), me (JSON), pages (HTML), health
  core/          config, database, security (bcrypt/JWT), crypto (Fernet), rate limit, deps,
                 scheduler (APScheduler reminders)
  models/        24 tables: User, Profile, Skill, UserSkill, Certificate, Experience, Project,
                 Document, Roadmap, Stage, Resource, CalendarEvent, Registration, Quiz,
                 QuizAttempt, JobPosting, JobMatch, OutreachMessage, ApprovalRequest, AuditLog, ...
  schemas/       Pydantic request/response models
  services/      auth, profile, audit
  agents/        Claude client (prompts/ holds versioned prompt files)
  integrations/  OAuth clients, web search (search.py), safe link checker (link_check.py),
                 Google Calendar (google_calendar.py), .ics export (ics.py),
                 Playwright registration (registration.py); jobs/gmail in later phases
  templates/     Jinja2 pages + HTMX partials
  static/        CSS / JS
alembic/         migrations
data/            taxonomy.json (skills + target roles + required levels)
scripts/seed.py  idempotent taxonomy seed (+ --demo user)
tests/           pytest suite
```

## Security and privacy (Phase 1)

- Passwords are hashed with bcrypt. JWT access and refresh tokens live in httpOnly, SameSite=Lax cookies.
- OAuth tokens are encrypted at rest with Fernet.
- Login and register endpoints are rate-limited. Redirect targets are restricted to same-site paths.
- Every login, registration, profile change and account deletion is written to the audit log.
- Users can delete their account and all data from Settings (GDPR-style erasure).
- LinkedIn is used only for official "Sign in with LinkedIn". There is no scraping and no unofficial API.

## Phase 2: learning chatbot

| Feature | Where | Works without an API key? |
|---------|-------|---------------------------|
| Coach chat (streams via SSE, Claude tool use) | `/chat`, `app/agents/chatbot.py` | No. The page explains what to set. |
| Saves status, target role, hours, budget, skills, projects from the conversation | tools `save_profile`, `record_skills`, `add_background_item` | n/a |
| CV / certificate upload (PDF, DOCX, TXT, PNG/JPG with Tesseract) | `/documents`, `app/services/documents.py` | Yes: skills are detected by keyword. AI also extracts certificates, experience, projects. |
| Review before saving: tick what to import, nothing is overwritten | `/documents/{id}` | Yes |
| Adaptive level check (5-10 MCQs, harder after a right answer, easier after a wrong one) | `/assessment`, `app/services/assessment.py` | Yes: built-in bank `data/assessment_bank.json`. With a key, Claude writes questions for the target role. |
| Onboarding progress (goal, background, constraints, level) | chat sidebar + dashboard | Yes |

How it fits together:

- **Conversation history is append-only** (`chat_messages` table). Each turn adds the user message plus a
  fresh profile snapshot (a mid-conversation `system` message), so the cached prompt prefix stays valid.
  "Start over" clears the history but keeps the profile.
- **Scoring is deterministic.** A skill's level is the hardest difficulty answered correctly, lowered one
  step when under half that skill's answers were right. Answers never reach the browser before submission.
- **Evidence has a trust order.** self-reported < CV < level check < stage quiz / certificate. Lower-trust
  data never overwrites higher-trust data.
- **Prompt-injection defence.** CV text is fenced in `<cv_document>` tags and the prompt treats it as data.
  Profile values in the snapshot are labelled as user-entered data.
- **Refusal fallback.** On Claude Opus 5 / 5.5, Fable 5.1 and Sonnet 5.5, requests opt into
  server-side `fallbacks: "default"`, so a safety decline is retried on Anthropic's recommended model.
- Prompts are versioned files in `app/agents/prompts/` (`chatbot.v1`, `cv_extract.v1`, `assessment.v1`).

Image OCR needs the Tesseract program (`apt install tesseract-ocr`, already in the Docker image; on
Windows install it from the UB Mannheim build). Without it, image uploads show a clear message.

## Phase 3: gap analysis and roadmap

Open **Roadmap** (`/roadmap`), pick the target role and weekly hours, and build the plan. JSON API:
`GET /api/v1/roadmap/gaps?role_key=…` (analysis only), `POST /api/v1/roadmap`, `GET /api/v1/roadmap`.

**Gap analysis** (`app/services/gap_analysis.py`, no AI): each required skill of the role is compared
with the user's level and marked *met*, *partial* or *missing*. Priority = level steps missing × weight,
×1.5 for core skills. Readiness % is the weighted share of required levels already reached (nice-to-have
skills count half). Evidence that is only self-reported or from a CV is flagged as unverified. It also
reports experience gaps (no portfolio projects, no internship or work experience).

**Roadmap** (`app/services/roadmap.py`): structure and timing are calculated, never guessed by the model.

| Rule | Value |
|------|-------|
| Stage 1 Foundations / 2 Building skills / 3 Professional | every climb to beginner / intermediate / advanced |
| Hours per level step | 10 h to beginner, +20 h to intermediate, +35 h to advanced (soft skills half) |
| Per stage | one portfolio project (8 / 15 / 25 h) and a 2 h stage check |
| Nice-to-have skills | optional items in stage 3 |
| Weeks | hours filled into weeks of the user's weekly hours, in order, so each week has a concrete list |
| Goal date | shows the estimated finish and, when it's too late, the weekly hours needed instead |

A stage with nothing left to learn is marked done; the first open stage is active and the rest are
locked (stage quizzes unlock them in Phase 6). With an API key, Claude writes the stage titles,
objectives, project and milestones (`roadmap.v1` prompt) without changing the plan; without one, or if
the call fails, a template and `data/project_ideas.json` are used. Rebuilding keeps the old roadmap
inactive for history. The page says when your skills changed after the roadmap was built.

**Database:** this phase adds a migration (`stages.description`, `stages.skill_targets`). After pulling,
run `alembic upgrade head`. A dev database created earlier by `AUTO_CREATE_TABLES` needs a one-time
`alembic stamp 74a0f1be470c` first.

## Phase 4: learning resources

Open **Resources** (`/resources`, or *Find resources* on a roadmap stage) and press **Find resources**.
For every skill in the stage the app finds courses and tutorials, plus upcoming workshops for the stage,
then ranks them, checks the links and keeps the best three per skill (the top one is marked *Recommended*).
You can add a resource to your plan, mark it finished, or hide it ("Not for me").

| Step | What happens | Where |
|------|--------------|-------|
| Search | One search per skill, limited to trusted learning sites (official docs, Coursera, edX, freeCodeCamp, Khan Academy, MIT OCW, Microsoft Learn, ...), widened to the open web only if that finds too little. Queries hold only the skill, level and language, never personal data. | `app/integrations/search.py` (`SearchProvider` interface, `TavilyProvider`, retries with backoff) |
| Read facts | Cost, duration, level, rating and event dates are taken only from what the result states. "Was $49, now free" stays unknown rather than guessed. Past events are dropped. | `app/services/resources.py` |
| Rank | Score 0-100 = relevance 35 % + credibility/rating 25 % + level fit 15 % + cost vs budget 15 % + duration fit 5 % + date 5 %. Unknown facts score neutrally. Free-only learners never see results known to be paid. At most 2 results per site per skill. | `score_candidate`, `select_top` |
| Check links | Every link is requested before it is shown. Only http(s) on standard ports to public addresses (no localhost or internal network), each redirect re-checked, no page body downloaded. Dead links and deep links that fall back to a homepage are dropped. Sites that block automated checks (e.g. 403) are kept with a "please confirm" note and ranked a little lower. | `app/integrations/link_check.py` |
| AI notes (optional) | With an API key, Claude removes irrelevant results and writes the "why" sentence. It sees results as fenced, untrusted data, refers to them by number and has no field for a URL, so it cannot add a link. It may only fill blanks, and a price or duration must use numbers that appear in the snippet. | `resources.v1` prompt, `apply_annotations` |
| Save | Searching again replaces only unchosen suggestions; chosen, finished and hidden ones are kept, and hidden ones never come back. If a search finds nothing, the old list stays. Choices follow you when the roadmap is rebuilt. | `find_for_stage` |

**Without `TAVILY_API_KEY`** (or if the search fails), a built-in starter list of free official guides is
used (`data/resource_catalog.json`, 55 links for all 30 taxonomy skills). Its links are checked the same way
and each card says where it came from. The coach (prompt `chatbot.v3`) now sees the recommended resource per
skill and may only cite those links.

JSON API: `POST /api/v1/roadmap/stages/{stage_id}/resources` (search), `GET` the same path (list, `?free=true`),
`PATCH /api/v1/resources/{id}` with `{"status": "selected" | "completed" | "dismissed" | "suggested"}`.

## Phase 5: schedule and register

Open **Schedule** (`/schedule`). Every step that changes something outside the app goes through the
**Approval queue** (`/approvals`): you see the exact events or form values first, and nothing happens
until you approve. Success is shown only after the outside service confirms it.

| Step | What happens | Where |
|------|--------------|-------|
| Free time | Time zone (filled from your browser), study days, a daily window and session length. | `/schedule`, `profile.timezone`, `profile.availability` |
| Study sessions | The next 1-4 weeks of your current stage's week-by-week plan are placed into your free windows, around busy times in your Google Calendar and events already planned here. Each session names its topic and the resource you picked for that skill. If a week doesn't fit, the preview says how many hours are missing. | `services/scheduling.py` (`plan_sessions` is pure and tested, including daylight-saving changes) |
| Workshops | Search results only give a date, so you confirm the start time, length and the event's time zone. Workshops get reminders 1 day (email) and 1 hour (popup) before. | `/schedule/workshops/{id}` |
| Approve | Events are created in your primary Google Calendar. Each event id comes from our record, so a retry or double click can never create duplicates. If some fail, the page says which, and "Try again" adds only the missing ones. Requests expire after 3 days. | `approvals.py` (atomic pending -> approved), `google_calendar.py` (token refresh, retries) |
| No Google? | Download the same events as an `.ics` file (with alarms) and import them into any calendar. | `/approvals/{id}/calendar.ics` |
| Register | Playwright opens the workshop page in a headless browser and reads the registration form. The preview lists every field, the value we'd fill in (only name and email from your profile, plus anything required that you type) and the site that receives it. You tick a final confirmation; then the form is submitted once. If the form changed since the preview, nothing is sent. We never solve CAPTCHAs, create accounts, enter payment details, upload files or tick newsletter boxes; those cases fall back to "register on the page yourself". The browser can only reach public internet addresses, and page text is never sent to the AI. | `integrations/registration.py`, `services/registration.py` |
| Reminders | Every 30 minutes a background job writes in-app reminders: sessions in the next 24 hours, registration deadlines within 3 days, and chosen workshops in the next week that aren't in your calendar. Each reminder appears once. | `core/scheduler.py`, `services/notifications.py` |

**Setup.** For Google Calendar, enable the *Google Calendar API* in the same Google Cloud project as your
OAuth client, then press **Connect Google Calendar** on the Schedule page (it asks only for the
`calendar.events` permission). For registration, install a browser once: `python -m playwright install chromium`,
or set `PLAYWRIGHT_CHANNEL=msedge` (or `chrome`) to use one that's already installed. Run
`alembic upgrade head` to add the Phase 5 columns and the `notifications` table.

The real-browser test is opt-in: `ACH_BROWSER_TESTS=1 PLAYWRIGHT_CHANNEL=msedge pytest tests/test_registration.py -k real_browser`.

## Phase 6: stage checks and progression

At the end of each roadmap stage, open **Roadmap** and press **Take the stage check** on the current stage.

| Part | How it works | Where |
|------|--------------|-------|
| Questions | Up to 6 core skills of the stage, each at the stage's target level: one multiple-choice question and one short written answer, plus up to 2 coding tasks (Python, or SQL against a small in-memory database). With `ANTHROPIC_API_KEY`, Claude writes the multiple-choice and short-answer questions (`stage_test.v1`); coding tasks always come from the vetted bank `data/stage_test_bank.json` (18 tasks, 20 short-answer rubrics), whose reference solutions are checked by the tests. Answers, rubrics and hidden tests never reach the browser. | `services/stage_check.py` |
| Code sandbox | Your code runs in a separate `python -I -B -S` process in an empty temporary folder with no environment variables (no secrets), a 6-second timeout, capped output and, on Linux/macOS, CPU/memory/file limits. An audit hook blocks network, subprocesses, file writes, reading files outside the standard library, `ctypes` and frame inspection. SQL runs read-only (an authorizer allows only SELECT). **Run example tests** shows the visible tests; more hidden tests run when you submit. | `services/sandbox.py` |
| Marking | Multiple choice: exact. Short answers: a rubric of 2-4 key points; Claude decides which points your answer covers (your answer is fenced as data, `stage_grade.v1`), or keywords decide without a key. Code: share of tests passed. Points: 1 / 2 / 3. | `submit`, `keyword_grade`, `ai_grade` |
| Pass rule | At least 70% overall **and** at least 50% in every skill. | `decide` |
| Progression | Passing completes the stage, unlocks the next one and saves the stage level as quiz evidence for skills scored 70%+ (levels only go up; quiz evidence doesn't mark the roadmap as out of date). Failing shows each weak skill with resources saved for it and a link to find more. Three attempts per stage per 24 hours. | `_advance`, `_record_skills` |

The sandbox is a reasonable guard for a single-server demo, not a hard security boundary. For a public
multi-user deployment, run the checks in a container with no network (planned for Phase 10).

## Phase 7: job matching

Open **Jobs** (`/jobs`). The page shows how ready you are for your target role (computed now from the gap
analysis; matching works best from 60 %, or once every roadmap stage is complete), then **Find jobs**
searches the switched-on sources and keeps the best 25 matches.

| Part | How it works | Where |
|------|--------------|-------|
| Sources | One `JobProvider` interface. **Arbeitnow** (free, no key; on by default), **Adzuna** (`ADZUNA_APP_ID/KEY`, `ADZUNA_COUNTRY`), **JSearch** via RapidAPI (`RAPIDAPI_KEY`), **Remotive** (opt-in). Choose with `JOB_PROVIDERS`. Each source can fail without breaking the search; responses are cached (Arbeitnow 1 h, Remotive 6 h, others 1 h) and retried with backoff. Only the role and location you type are sent. | `app/integrations/jobs.py` |
| Terms | Every card links to the original listing and names its source. Adzuna cards show a "Jobs by Adzuna" label linked to Adzuna (their terms). Remotive is off by default: its terms forbid showing its jobs "in order to collect signups", allow at most ~4 requests a day and require a link back. No LinkedIn scraping or unofficial API: LinkedIn appears only as normal *search links* you open yourself. | |
| Skills in a job | Taxonomy skills whose names/aliases appear in the title, tags or text (deterministic; job text is never sent to the AI). | `taxonomy_service.find_skills_in_text` |
| Score | Skill fit 50 % (your level vs. the level the post likely expects: junior = beginner, senior = advanced, capped by your role's target; verified skills count fully, few named skills are pulled towards neutral) + title fit with your target role 25 % + seniority vs. your experience 15 % + location/remote 10 %. Senior posts with under two years' experience are scaled down. | `score_job` |
| Relevance | A job is kept only if its title matches the role, or it mentions at least two of the role's skills including one of its three main skills (so "Mechanical Engineer" or customer-service posts don't appear). Copies of the same post (title + company) are shown once. | `title_fit`, `search` |
| Explanation | Built from the computed facts only: which skills you have (and which are verified by a level/stage check), which are below the level needed ("level up"), which are missing, seniority and location notes. | `Scored.explanation` |
| Tracking | Save a job, move it through applied / interview / offer / rejected, or hide it ("Not for me", never suggested again). Searching again keeps saved and hidden jobs. Saved jobs appear in the Applications tracker (Phase 9). | `/jobs/{id}/status` |

JSON API: `POST /api/v1/jobs/search` (`keywords`, `location`, `remote_only`), `GET /api/v1/jobs/matches`.

Verified: Arbeitnow and Remotive were called live (real responses saved as test fixtures). Adzuna's fields and
terms come from its documentation; JSearch's from OpenWeb Ninja's published spec. Neither has been run
with a real key yet.

## Phase 8: career agent, LinkedIn profile and CV

| Part | How it works | Where |
|------|--------------|-------|
| LinkedIn profile draft | **Profile → Improve for LinkedIn** (`/profile/optimize`) drafts a headline, About section, experience bullets and project descriptions from your records only. With `ANTHROPIC_API_KEY` Claude rewords them; each AI field is checked: numbers must appear in your records, and named tools/skills must be ones you hold (or that the experience/project itself names). A field that fails falls back to the template version and the draft says why. Without a key the template version is used. | `app/services/career_profile.py`, prompt `profile.v1` |
| Approval and undo | A draft is an Approval Queue item (`profile.apply`). You see *now* vs. *proposed* side by side, edit anything (LinkedIn's length limits are enforced), then approve. Only then are the headline, About and descriptions in this app updated; the old text is kept so **Undo** puts it back. Declining in the queue discards the draft. | `/profile/drafts/{id}` |
| Copy to LinkedIn | The app never writes to LinkedIn. Every section has a **Copy** button. LinkedIn no longer pre-fills "Add to profile" certification links, so each certificate is shown as copy-ready fields plus a link to your own profile. | `career/draft.html` |
| CV | `/cv` is built live from your profile (one column, standard headings, real text: ATS-friendly). Download PDF (fpdf2 with a Unicode font and text shaping, so Arabic names render correctly) or Word (python-docx). Save frozen versions, optionally tailored to a saved job: matching skills, projects and experience move to the top, but nothing is added. In a saved version you can reword freely and remove or reorder skills, never add them. A version older than your profile is flagged. | `app/services/cv.py`, `/cv/{id}` |
| Agent | `/agent`: you describe a task; Claude plans it and calls tools in a loop (max 6 rounds, in the background, progress polled with HTMX). Every tool has a permission: *read* (profile facts, skill gaps, job matches), *internal* (draft a profile update, save a CV version, change a saved job's status), *sensitive* / *external* (applying a profile, sending email, registering). The agent may only call read and internal tools; anything else is refused in code, not just in the prompt. Every call (input, output, time) is recorded and shown. The request and all tool results are treated as data. | `app/agents/career_agent.py`, `app/agents/tools.py`, prompt `agent.v1` |

JSON API: `GET /api/v1/agent/tasks/{id}` (status, plan, result and recorded tool calls).

Verified: tests cover grounding rejections, approve/undo through the queue, edit validation, CV versions,
PDF/DOCX output, per-user isolation, tool permission refusal and the agent loop with scripted model
replies. The agent and AI rewording were not run against the live Claude API in this phase (no key in
the dev `.env`); the template path was run live end to end.

## Phase 9: recruiter outreach and application tracker

| Part | How it works | Where |
|------|--------------|-------|
| Tracker | **Career → Applications** lists every saved job with its status (saved, recruiter contacted, applied, interview, offer, rejected, withdrawn), contact, notes, follow-up date, the CV to send and the messages written for it. A follow-up date you set becomes a reminder on that day. | `app/services/applications.py`, `/applications` |
| Contacts | Only from the job data (its apply email, or an address written in the post; no-reply addresses are skipped) or typed by you with a tick confirming you found it in the post or on the company's own site. Never guessed. | `outreach.find_contact_email`, `emails_in_post` |
| Message | From your records: name, status and target role, **verified skills only** (the ones the job asks for first), one recent achievement (certificate, completed course, passed stage check or project), the role and company, "My CV is attached." With `ANTHROPIC_API_KEY` Claude rewords it (prompt `outreach.v1`, job post fenced as data); the result is rejected for any unverified skill, number not in your records or the post, or link not in your profile, and the template is used instead. | `app/services/outreach.py` |
| Approval and sending | **Review and send** creates an Approval Queue item for that exact message (recipient, subject, body, attachment hash). Any edit cancels it. **Approve and send** sends once from your Gmail (`gmail.send` scope only: the app can't read your mailbox) with the CV PDF attached, and records Gmail's message id. Sends are retried only when Gmail certainly didn't receive them; after a timeout or server error the message is marked *may or may not have been sent* and you check your Sent folder instead of the app resending. | `app/integrations/gmail.py` |
| Safety limits | Daily cap (`OUTREACH_DAILY_CAP`, every attempt counts), one first message per contact (only its follow-up may go to the same address), a stop list of addresses or whole domains (`@company.com`), checked again right before sending. Every draft, edit, approval, attempt and result is in the audit log, and the **Outreach** page shows every message and its status (draft, sent, replied, not sent). | `/outreach` |
| Without Gmail | Copy the subject and message (or open them in your email app), send it yourself on LinkedIn or by email, then press **I sent it myself** so follow-ups work. LinkedIn appears only as a normal people-search link you open. | `/outreach/{id}` |
| Follow-ups | Seven days after a message with no reply, the scheduler creates a follow-up **draft** and a notification. It is never sent automatically, needs its own approval, and is discarded if you mark the first message as replied. | `outreach.create_due_follow_ups` |
| Agent | New tool `draft_recruiter_message` (internal): drafts an email to the contact recorded for a saved job. Sending stays outside the agent. | `app/agents/tools.py`, prompt `agent.v2` |

JSON API: `GET /api/v1/applications`, `GET /api/v1/outreach/messages`.

Verified: tests cover contact detection, MIME building (no header injection, PDF attached), the Gmail
client's retry rules with a mock transport (connection refused / 429 retried; timeout and 5xx never
resent; token refresh), verified-only wording, AI grounding and prompt-injection fencing, approval of the
exact message, edits cancelling approval, the cap, duplicate and stop-list rules, uncertain failures,
follow-up drafts, the manual path, the tracker and per-user isolation. Sending through a real Gmail
account was not run (no Google OAuth keys in the dev `.env`); the live run used the copy-and-send path.

## Navigation and dark mode

The top bar groups the pages: **Dashboard**, **Learn** (Coach, Level check, Roadmap, Resources,
Schedule), **Career** (Jobs, CV, LinkedIn profile, Career agent), **Approvals** (with a count of
pending requests) and the account menu (Profile, My documents, Settings, theme, Log out). It stays at
the top while you scroll, highlights the current section, and works with the keyboard (Tab, Enter,
Escape). Phones get the same groups in a drawer, and a back-to-top button appears on long pages.

**Settings → Appearance** offers *Match my device* (default; follows the system or browser setting
and switches when it changes), *Light* or *Dark*. The choice is saved in the browser.

Pages keep their normal light-mode Tailwind classes. `app/static/css/dark.css` gives each colour
class its dark value and is generated from the templates: after adding a new colour class, run
`python -m scripts.build_dark_css` (a test fails if the file is out of date or a colour has no
dark value).

## Demo (Phase 9)

1. On **Jobs**, save a job and choose **Track & contact** (or open **Career → Applications**).
2. If the post contains an email it is filled in; otherwise add the contact from the post and tick the
   confirmation. Press **Draft an email** and read it: only verified skills are named.
3. Press **Review and send**: the exact email appears in the Approval queue. With Google configured,
   **Connect Gmail** and **Approve and send**; otherwise use **Copy message** and **I sent it myself**.
4. Open **Outreach** to see the log, today's send count and the stop list; add `@example.com` and try to
   draft an email to that domain.

## Demo (Phase 8)

1. Log in as the demo user, add an experience, a project and a certificate on **Profile**, then press
   **Improve for LinkedIn**.
2. Edit the proposed headline, press **Approve and update my profile**, copy a section with **Copy**,
   then try **Undo: restore my previous profile**.
3. Open **CV**: download the PDF and Word files, save a version tailored to a saved job, and edit it.
4. With `ANTHROPIC_API_KEY` set, open **Agent** and ask "Make a CV tailored to my best saved job"; watch
   the tool calls appear, then check the Approval queue for anything it drafted.

## Demo (Phase 7)

1. Log in as the demo user, set a target role and take the level check (or pass a stage check) so you
   have some skills, then open **Jobs**.
2. Press **Find jobs** (Arbeitnow needs no key). Read a card's explanation, open the job, try
   **Search similar on LinkedIn**, **Save** one and move it to *Applied*, and hide another with **Not for me**.
3. Press **Find jobs** again: the saved job keeps its status and the hidden one stays hidden.

## Demo (Phase 6)

1. Build a roadmap (Phase 3 demo) and open **Roadmap** → **Take the stage check** → **Start the check**.
2. In a coding task, press **Run example tests** with the starter code (fails), then write a solution and run again.
3. Submit. Answer some questions badly to see the weak-skill feedback; pass to see stage 2 unlock on the roadmap.

## Demo (Phase 5)

1. Log in as the demo user (with a roadmap from the Phase 3 demo) and open **Schedule**.
2. Save your free times (e.g. Mon/Wed/Fri 18:00-21:00, 90 minutes), choose 2 weeks and press
   **Preview sessions**. Check the list, then **Download .ics file** (or, with Google connected,
   **Approve and add to Google Calendar** and open an event from the page).
3. On **Resources**, add a workshop to your plan and press **Schedule or register**: confirm its time to
   add it to the calendar, or press **Read the registration form** to see the registration preview.

## Demo (Phase 4)

1. Log in as the demo user and build a roadmap (Phase 3 demo).
2. On the roadmap, click **Find resources** under stage 1, then **Find resources** on the Resources page.
   Without a search key the starter list appears in about a second; with `TAVILY_API_KEY` the search takes up
   to a minute.
3. Open a card's link, press **Add to my plan** on one and **Not for me** on another, then **Search again**:
   your choice stays and the hidden one doesn't return. Tick *Show only resources known to be free*.

## Demo (Phase 3)

1. Log in as the demo user, take the level check, then open **Roadmap**.
2. Choose *Python Developer* and 6 hours a week: the gap table, readiness, three stages and the
   week-by-week plan appear. Set a goal date on your profile to see whether you're on track.
3. Retake the level check and do better: the roadmap page offers a rebuild, and the plan gets shorter.

## Demo (Phase 2)

1. `python -m scripts.seed --demo`, then `uvicorn app.main:app --reload`, and log in as `demo@example.com` / `demo12345`.
2. **Coach** (needs `ANTHROPIC_API_KEY`): say "I'm a job seeker aiming for Python developer, 6 hours a week,
   free courses only". Green chips show what was saved; the sidebar checklist updates.
3. **Upload a CV** from the chat sidebar, review the extracted items, untick anything wrong, and save.
4. **Level check**: answer 5-10 questions; see levels per skill, an answer review, and the dashboard summary.

## Demo (Phase 1)

1. Run the seed with `--demo`, start the server, and open the home page.
2. Register a new account, or log in as `demo@example.com` / `demo12345`.
3. Edit the profile: status, target role, weekly hours, goal date, budget.
4. Add a certificate, an experience and a project from the profile page. The lists update in place.
5. In Settings, change the password, view the connected accounts, and try account deletion.

## Troubleshooting

**Windows: "DLL load failed ... An Application Control policy has blocked this file".** Windows Smart App
Control is blocking unsigned compiled Python modules (seen with `jiter`, which `anthropic` needs, SQLAlchemy's
`*_cy` speedups and mypy's `ast_serialize`). The app can't start until they load. Options: run it in Docker
(`docker compose up --build`) or in WSL; use another machine; or turn Smart App Control off in Windows
Security > App & browser control. Note that Windows may not let you turn it back on without a reset.
