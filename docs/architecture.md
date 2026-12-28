# Architecture

AI Career Helper is a single FastAPI application with server-rendered pages. A browser talks to it
over HTML and HTMX; it stores everything in one relational database, calls Claude for language
tasks, and reaches outside services only through small, replaceable adapters. In Docker, learners'
code runs in a second, isolated container.

## Components

```mermaid
flowchart LR
    Browser["Browser<br/>Jinja2 pages + HTMX<br/>Tailwind (pre-built CSS)"]
    subgraph web["web container (FastAPI, Uvicorn)"]
      API["app/api<br/>routers: HTML pages + /api/v1 JSON"]
      Services["app/services<br/>business logic (deterministic)"]
      Agents["app/agents<br/>coach chatbot, career agent,<br/>tool registry, versioned prompts"]
      Integrations["app/integrations<br/>adapters: search, jobs, calendar,<br/>Gmail, .ics, link check, Playwright"]
      Scheduler["core/scheduler<br/>APScheduler (reminders,<br/>follow-up drafts)"]
      Approvals["services/approvals<br/>Approval Queue"]
    end
    Sandbox["sandbox container<br/>code checks<br/>no network, no secrets"]
    DB[("SQLite (dev)<br/>PostgreSQL (live site, Docker)")]
    Claude[["Claude API"]]
    Ext[["Tavily search · Arbeitnow / Adzuna / JSearch<br/>Google Calendar · Gmail · workshop sites"]]
    OAuth[["LinkedIn OpenID Connect<br/>Google OAuth 2.0"]]

    Browser -->|HTML, HTMX, SSE| API
    API --> Services
    Services --> Agents
    Services --> Approvals
    Approvals -->|only after the user approves| Integrations
    Services --> Integrations
    Scheduler --> Services
    Services --> DB
    Agents --> Claude
    Integrations --> Ext
    API --> OAuth
    Services -->|Unix socket| Sandbox
```

| Layer | Responsibility | Rule it follows |
|---|---|---|
| `app/api` | Routing, form/JSON parsing, auth dependency, flash messages, templates | No business logic; every query is scoped to the logged-in user |
| `app/services` | Gap analysis, roadmap, resources, scheduling, stage checks, job matching, CV, outreach, tracker | Structure, scores and limits are computed here, never by the model |
| `app/agents` | Claude client (`llm.py`), coach chatbot, career agent loop, tool registry, prompt files | The model writes wording and calls tools; tool permissions are enforced in code |
| `app/integrations` | One adapter per outside service, each behind a small interface | Retries with backoff, clear errors, keys never logged |
| `app/models` | SQLAlchemy 2 models (30 tables) and enums | Migrations in `alembic/versions` |
| `app/core` | Settings, database, JWT/bcrypt, Fernet encryption, rate limits, scheduler | Secrets come only from the environment / `.env` |
| `app/sandbox_service.py` | Runs learner code for stage checks | In Docker: separate container, no network, read-only file system |

### Where AI is used, and what happens without it

| Feature | Claude's job | Guard | Without an API key |
|---|---|---|---|
| Coach chat | Conversation, saving profile facts through tools | Tools validate every value | Page explains what to set |
| CV extraction | Read certificates, experience, projects | CV fenced as data; user ticks what to import | Skills detected by keyword |
| Level check | Personalised questions | Answers stored server-side; scoring is deterministic | Built-in question bank |
| Roadmap | Stage titles, objectives, project ideas | Structure and hours fixed by `roadmap.build_plan` | Template + `data/project_ideas.json` |
| Resources | Drop irrelevant results, write "why" | Refers to results by number; can't add a URL; numbers must be in the snippet | Ranking without notes; starter list |
| Stage checks | Questions; marks short answers against a rubric | Answers fenced; code is marked by tests, not by AI | Bank questions, keyword marking |
| LinkedIn profile, recruiter email | Reword drafts | Rejected if it names an unverified skill, a number or link not in the records | Template wording |
| Career agent | Plan a task and call tools | Only *read* and *internal* tools; *sensitive/external* refused in code | Not available |

Prompts are versioned files (`app/agents/prompts/*.vN.md`). A changed prompt is a new file, so
results stay traceable through the `prompt_version` stored on each record.

## Approval Queue

Every action with an effect outside the app goes through one flow
(`app/services/approvals.py`): calendar events, workshop registration, applying a profile draft,
sending a recruiter email.

```mermaid
sequenceDiagram
    actor U as User
    participant App as FastAPI
    participant Q as Approval Queue
    participant X as Outside service
    U->>App: Prepare (e.g. "Review and send")
    App->>Q: create(action_type, exact payload, content hash)
    Q-->>U: Shows exactly what will happen (recipient, text, attachment / events / form values)
    U->>App: Approve
    App->>App: Re-check (content unchanged, limits, stop list, not expired)
    App->>Q: claim(): UPDATE ... WHERE status = 'pending'
    alt another request already claimed it
      Q-->>App: 0 rows: "already handled", nothing sent
    else claimed
      App->>X: Perform once
      X-->>App: Confirmed / failed / uncertain
      App->>Q: finish(executed | failed), audit log
    end
    App-->>U: Result shown only after the service confirms
```

- **One-time.** The claim is a conditional update; only one request can move a request from pending.
  The evaluation submits five sends at once per approval and checks that exactly one email goes out.
- **Exact content.** An email approval stores a hash of recipient, subject, body and attachment. Any
  edit cancels the approval.
- **Uncertain results are never retried blindly.** If Gmail times out, the message is marked
  "may or may not have been sent" and the user checks the Sent folder.
- **Expiry.** Registration requests expire after 24 hours, the others after 3 days.

## Data model

```mermaid
erDiagram
    USERS ||--o| PROFILES : has
    USERS ||--o{ OAUTH_ACCOUNTS : "signs in with"
    USERS ||--o{ USER_SKILLS : holds
    SKILLS ||--o{ USER_SKILLS : ""
    ROLES ||--o{ ROLE_SKILL_REQUIREMENTS : requires
    SKILLS ||--o{ ROLE_SKILL_REQUIREMENTS : ""
    USERS ||--o{ CERTIFICATES : earned
    USERS ||--o{ EXPERIENCES : has
    USERS ||--o{ PROJECTS : built
    USERS ||--o{ DOCUMENTS : uploads
    DOCUMENTS ||--o{ CERTIFICATES : "evidence for"
    USERS ||--o{ ROADMAPS : follows
    ROADMAPS ||--|{ STAGES : "has 3"
    STAGES ||--o{ RESOURCES : recommends
    STAGES ||--o{ QUIZZES : "checked by"
    QUIZZES ||--o{ QUIZ_ATTEMPTS : ""
    STAGES ||--o{ CALENDAR_EVENTS : schedules
    RESOURCES ||--o{ REGISTRATIONS : ""
    JOB_POSTINGS ||--o{ JOB_MATCHES : ""
    USERS ||--o{ JOB_MATCHES : tracks
    JOB_MATCHES ||--o{ CV_VERSIONS : "tailored for"
    JOB_MATCHES ||--o{ OUTREACH_MESSAGES : about
    OUTREACH_MESSAGES ||--o| OUTREACH_MESSAGES : "follow-up of"
    USERS ||--o{ OPT_OUT_CONTACTS : "stop list"
    USERS ||--o{ APPROVAL_REQUESTS : decides
    APPROVAL_REQUESTS ||--o{ CALENDAR_EVENTS : creates
    APPROVAL_REQUESTS ||--o| REGISTRATIONS : submits
    APPROVAL_REQUESTS ||--o| OUTREACH_MESSAGES : sends
    APPROVAL_REQUESTS ||--o| PROFILE_VERSIONS : applies
    USERS ||--o{ AGENT_TASKS : asks
    AGENT_TASKS ||--o{ AGENT_TOOL_CALLS : records
    USERS ||--o{ CHAT_MESSAGES : ""
    USERS ||--o{ NOTIFICATIONS : ""
    USERS ||--o{ AUDIT_LOGS : ""
```

How the important things are represented:

- **Skills and evidence.** `user_skills` stores one level per skill with its `source`: self-reported <
  CV < level check (`assessment`) < stage quiz (`quiz`) = certificate. Lower-trust evidence never
  replaces higher-trust evidence (`taxonomy_service.upsert_user_skill`). Only level-check, quiz and
  certificate evidence counts as *verified* in matching and recruiter emails.
- **Taxonomy.** `skills`, `roles` and `role_skill_requirements` (minimum level and weight per role
  skill) are seeded from `data/taxonomy.json` (30 skills, 10 roles).
- **Open library.** `oer_resources` and `oer_resource_skills` are loaded from `data/oer_catalog.json`
  (740 resources). The library knows the 30 taxonomy skills and 52 of its own, which the same file
  lists and groups into 20 career fields; the 52 stay out of setup, the level check, roadmaps and job
  matching. Each entry records how it was checked (`link_method`: direct, archive or remote). An
  entry's first skill is its main one: roadmap and dashboard suggestions rank it above entries that
  only touch on the skill, then follow the file's order.
- **Open and closed sections.** The Career section has six parts (`core/config.py: CAREER_PARTS`), each
  with its own router. `CAREER_OPEN` lists the open ones, now `jobs,applications,cv,outreach`. An
  open part in `CAREER_IN_PROGRESS` (`cv`, `outreach`, and `agent` when it is opened) only carries the
  label "Under Development": all of it works. A closed part goes through one guard (`core/deps.py: career_part`): its
  pages lead to `/career/{part}`, which shows only the "in future development" message, and its API
  answers 404. LinkedIn profile and Career agent (`CAREER_HIDDEN`) aren't mentioned at all and their pages
  answer 404 until they are opened. Requests waiting for approval and reminders that belong to a closed part are hidden, the open
  pages don't offer its actions, and the agent isn't given its tools (`agents/tools.py: TOOL_PARTS`). The
  coach is off
  (`COACH_ENABLED`): its widget is hidden and its endpoints are closed. Data already saved stays untouched.
- **Learning progress.** A `roadmap` has three `stages` (foundations, building skills, professional)
  with `skill_targets`, a week-by-week plan and status *locked / active / completed*. Passing the
  stage check (`quizzes`, `quiz_attempts`) completes the stage and unlocks the next.
- **Jobs.** `job_postings` are shared listings from providers; `job_matches` are per-user, with score,
  explanation, status (suggested, saved, contacted, applied, interview, offer, rejected, withdrawn,
  dismissed),
  contact and follow-up date.
- **Agent approvals and audit.** `approval_requests` hold the action type, exact payload and status;
  `agent_tool_calls` record every tool the agent ran; `audit_logs` record logins, profile changes,
  approvals and every email attempt.

The cycle `job_matches.cv_version_id` <-> `cv_versions.job_match_id` uses a named foreign key with
`use_alter`, so both SQLite and PostgreSQL can create and drop the tables.

- **Uploaded files.** On disk by default; with `UPLOAD_STORAGE=database` (Vercel, which has no
  permanent disk) the bytes are in `document_files`, one row per document, and go when the document
  or the account is deleted.
- **Releases.** `app_state` stores a fingerprint of the tables and built-in lists. With
  `AUTO_MIGRATE=true` a starting server compares it and, only when it differs, runs the migrations
  and reloads skills, roles and the library in one locked transaction (`app/services/db_update.py`).

## Code-check isolation

```mermaid
flowchart LR
    W["web container<br/>SANDBOX_SOCKET=/run/sandbox/sandbox.sock"] -- "POST /run (task, code)" --> S
    subgraph S["sandbox container: network_mode none, read-only, cap_drop ALL, 768 MB, 128 processes"]
      SVC["app.sandbox_service"] --> P["python -I -B -S harness<br/>empty env, temp dir, 6 s timeout,<br/>rlimits, audit hook"]
    end
```

The two containers share only a volume holding the Unix socket. The sandbox has no `env_file`, so it
holds no secrets, and no network interface, so learner code can't reach the internet even if it
escapes the in-process audit hook. Outside Docker (`SANDBOX_SOCKET` empty) the same subprocess
layers run locally, which is fine for a single-user demo but is not a security boundary.

## Repository layout

```
app/
  api/            routers (HTML pages and /api/v1 JSON), one module per area
  agents/         llm.py (Claude client), chatbot.py, career_agent.py, tools.py, prompts/
  core/           config, database, security, crypto, rate limit, deps, scheduler, templating
  integrations/   oauth, search, jobs, google_calendar, gmail, ics, link_check, registration
  models/         SQLAlchemy models and enums
  schemas/        Pydantic request/response and structured-output models
  services/       business logic (one module per feature)
  static/         css (tailwind.css built, app.css, dark.css), js (app.js, chat.js, htmx.min.js)
  templates/      Jinja2 pages and HTMX partials
  sandbox_service.py  the code-check service
alembic/          migrations
data/             taxonomy, question banks, stage-check bank, project ideas, resource starter list
docs/             this documentation
eval/             synthetic evaluation dataset
scripts/          seed, build_dark_css, evaluate
tests/            pytest suite (unit, integration, end-to-end journey)
.github/workflows CI
```

## Dependencies

| Package | Why |
|---|---|
| fastapi, uvicorn | Web framework and ASGI server |
| jinja2, python-multipart, itsdangerous | Templates, form parsing, signed session cookie |
| pydantic, pydantic-settings, email-validator | Validation of input, structured AI output, settings |
| SQLAlchemy[asyncio], alembic, aiosqlite, asyncpg | Async ORM, migrations, SQLite and PostgreSQL drivers |
| PyJWT, bcrypt, cryptography, authlib | Auth tokens, password hashing, Fernet token encryption, OAuth/OIDC |
| httpx | Async HTTP for every integration (retries, mock transports in tests) |
| anthropic | Claude API |
| pdfplumber, python-docx, pytesseract, Pillow | Reading CVs (PDF, Word, images) |
| fpdf2, uharfbuzz | CV PDF export with Unicode text shaping |
| apscheduler, tzdata | Background reminders; time zones on Windows |
| playwright | Reading and submitting workshop registration forms after approval |
| pytest, pytest-asyncio, pytest-cov, ruff, mypy | Tests, coverage, lint/format, type checks |
| tailwindcss (npm, build only) | Builds `app/static/css/tailwind.css`; not needed to run the app |
| htmx (vendored file) | Partial page updates without a JavaScript framework |
