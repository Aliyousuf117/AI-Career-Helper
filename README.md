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
| 4 | Resource search and ranking | ⏳ |
| 5 | Google Calendar + approved auto-registration | ⏳ |
| 6 | Quizzes / coding tasks, scoring, stage progression | ⏳ |
| 7 | Job matching (legal providers + LinkedIn search links) | ⏳ |
| 8 | Career agent: profile optimizer, CV generator, approval queue | ⏳ |
| 9 | Recruiter outreach via Gmail with safety limits, application tracker | ⏳ |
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
| `LINKEDIN_CLIENT_ID/SECRET` | "Sign in with LinkedIn" (OpenID Connect). Redirect: `{BASE_URL}/auth/linkedin/callback` |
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
  core/          config, database, security (bcrypt/JWT), crypto (Fernet), rate limit, deps
  models/        24 tables: User, Profile, Skill, UserSkill, Certificate, Experience, Project,
                 Document, Roadmap, Stage, Resource, CalendarEvent, Registration, Quiz,
                 QuizAttempt, JobPosting, JobMatch, OutreachMessage, ApprovalRequest, AuditLog, ...
  schemas/       Pydantic request/response models
  services/      auth, profile, audit
  agents/        Claude client (prompts/ holds versioned prompt files)
  integrations/  OAuth clients (search/jobs/calendar/gmail/registration in later phases)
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
