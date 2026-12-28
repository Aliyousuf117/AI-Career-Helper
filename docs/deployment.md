# Setup and deployment

Three supported ways to run the app: **locally** with Python (SQLite, quickest for development and
demos), with **Docker Compose** (PostgreSQL, the isolated code checker), and **on Vercel** with a
hosted PostgreSQL database (the live site).

## 1. Local (Windows, macOS, Linux)

Needs Python 3.11+.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate      macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env                    # every key is optional for a local demo
python -m scripts.seed --demo           # taxonomy + demo@example.com / demo12345
uvicorn app.main:app --reload           # http://localhost:8000
```

With `AUTO_CREATE_TABLES=true` (the default in `.env.example`) the tables are created on start.
To use migrations instead, set it to `false` and run `alembic upgrade head`.

Optional extras:

| For | Install |
|---|---|
| Image CVs (OCR) | Tesseract: `apt install tesseract-ocr`; on Windows the UB Mannheim build |
| Workshop registration | `python -m playwright install chromium`, or `PLAYWRIGHT_CHANNEL=msedge` / `chrome` |

`.env` is read once at start-up. After editing it, restart the server (`--reload` doesn't watch it).

## 2. Docker Compose

```bash
cp .env.example .env        # fill in the keys you have
docker compose up --build   # http://localhost:8000
```

Three services start:

| Service | What it is | Notes |
|---|---|---|
| `db` | PostgreSQL 16 | Data in the `pgdata` volume |
| `sandbox` | The code checker (`app.sandbox_service`) | No network, no `.env`, read-only file system, no Linux capabilities, 768 MB, 1 CPU, 128 processes |
| `web` | The app | Runs `alembic upgrade head`, seeds the taxonomy, then Uvicorn; uploads in the `uploads` volume |

`web` reaches `sandbox` only through a Unix socket on the shared `sandbox-sock` volume
(`SANDBOX_SOCKET=/run/sandbox/sandbox.sock`). `GET /api/v1/health` shows
`"code_checker": "container"` when this is in use.

Create a demo user inside the container: `docker compose exec web python -m scripts.seed --demo`.

## 3. Configuration

All settings come from environment variables or `.env`; see [.env.example](../.env.example) for every
one with a comment. A test fails if a setting is missing from that file.

| Variable | Needed for | Notes |
|---|---|---|
| `SECRET_KEY` | Always | Signs JWTs and the session cookie. **Production refuses to start with the example value.** |
| `TOKEN_ENCRYPTION_KEY` | Production | Fernet key for OAuth tokens at rest. Generate: `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` |
| `APP_ENV` | Production | `production` turns on Secure cookies and the checks above |
| `BASE_URL` | OAuth | Public URL; OAuth redirects are built from it |
| `DATABASE_URL` | Production | SQLite (`sqlite+aiosqlite:///./data/dev.db`) or PostgreSQL. A provider's own address (`postgres://...?sslmode=require`) works as it is; the server's certificate is then checked |
| `DB_POOL` | Serverless hosts | `false` opens a connection per request, which a provider's connection pooler needs |
| `AUTO_MIGRATE` | Hosts without a release step | `true` updates the tables, skills, roles and library when a new release starts |
| `UPLOAD_STORAGE` | Hosts without a permanent disk | `database` keeps uploaded files next to the accounts instead of in `UPLOAD_DIR` |
| `ANTHROPIC_API_KEY`, `CLAUDE_MODEL` | AI features | Without a key every feature uses its deterministic path |
| `GOOGLE_CLIENT_ID/SECRET` | Google sign-in, Calendar, Gmail | Redirect `{BASE_URL}/auth/google/callback`; enable the Calendar and Gmail APIs |
| `TAVILY_API_KEY` | Live resource search | Otherwise the starter list |
| `JOB_PROVIDERS`, `ADZUNA_*`, `RAPIDAPI_KEY` | More job sources | Arbeitnow works without a key. For `RAPIDAPI_KEY`, also subscribe to JSearch on RapidAPI (the free plan has 200 requests a month) |
| `OUTREACH_DAILY_CAP`, `OUTREACH_FOLLOW_UP_DAYS` | Recruiter email limits | Defaults 10 and 7 |
| `SANDBOX_SOCKET` | Isolated code checks | Set by docker-compose |
| `CAREER_OPEN` | Open parts of the Career section, separated by commas: `jobs`, `applications`, `cv`, `outreach`, `linkedin`, `agent`, or `all` | Default `jobs,applications,cv,outreach`; `linkedin` and `agent` are hidden until opened, and any other part left out stays in the menu, flagged as in future development. An unknown name stops the start with an error |
| `COACH_ENABLED` | Coach chat on the dashboard | Off by default: the coach is hidden |
| `SCHEDULER_ENABLED` | Reminders, follow-up drafts | Keep `true` in exactly one process. Where it is `false` (Vercel), a due follow-up draft is written when its user opens **Outreach**; the other reminders don't run |

### Local AI with Ollama (Llama 3.1)

Instead of Claude, the AI features can run on a local model through [Ollama](https://ollama.com),
with no API key and nothing sent to an AI service:

1. Install Ollama (Windows: `winget install Ollama.Ollama`) and download the model:
   `ollama pull llama3.1` (about 4.9 GB). Keep Ollama running (tray icon or `ollama serve`).
2. In `.env`: `LLM_PROVIDER=ollama` (optionally `OLLAMA_MODEL`, `OLLAMA_BASE_URL`,
   `OLLAMA_NUM_CTX`, `OLLAMA_TIMEOUT_SECONDS`), then restart the app. `/api/v1/health` shows
   `"llm_provider": "ollama"`.

All calls still go through `app/agents/llm.py`; `app/agents/ollama.py` translates them to
Ollama's `/api/chat` (JSON-schema output for structured answers, tool calls for the coach and the
career agent). The grounding checks, approvals and template fallbacks are unchanged, and if Ollama
is stopped the features fall back exactly as they do without a Claude key. One step is left out: the
notes on learning resources use the calculated text, because a local model needs about 10 seconds for
each result.

Limits: this is for running on your own computer. A hosted deployment such as Vercel can't reach a
model on your laptop (don't expose Ollama to the internet to make it). The 8B model is much weaker
than Claude, so more answers are rejected by the grounding checks and fall back to templates; and
Claude-only options (effort, refusal fallback) don't apply. Llama 3.1 is under the Llama 3.1
Community License.

### Google sign-in

The Google button appears once its two keys are set (in development an unconfigured one shows greyed out).
Register both redirect URLs, local and public, for example
`http://localhost:8000/auth/google/callback` and `https://<your-site>/auth/google/callback`.
On Vercel, add the keys as encrypted Production variables (`vercel env add GOOGLE_CLIENT_ID
production --sensitive`, the same for the secret) and redeploy; `BASE_URL` must be the public address.

### Vercel with a permanent database

`api/index.py` holds the settings that aren't secret: `AUTO_MIGRATE=true`, `DB_POOL=false`,
`UPLOAD_STORAGE=database`, `MAX_UPLOAD_MB=4` (Vercel refuses requests over 4.5 MB) and a few more.
They aren't in `vercel.json`, because its `env` block is lost when a deployment is repeated with
Vercel's **Redeploy**. The database itself comes from the environment:

1. Create a PostgreSQL database and connect it to the project for **Production**, for example Neon
   from the Vercel Marketplace (`vercel integration add neon`), in the region the functions run in
   (`iad1`). This adds `DATABASE_URL`. Never copy that value into the repository.
2. Deploy. The first server to start creates the tables and loads the skills, roles and library;
   the same step brings an existing database up to date on every later release
   (`app/services/db_update.py`). Servers that start together wait for each other, a failed update
   is undone as a whole, and a rolled-back release leaves a newer database alone.
3. Open `/api/v1/health`: it must show `"database": "postgresql"`.

Without `DATABASE_URL` the app refuses to start on Vercel, because a SQLite file there disappears
together with the server and every account in it.

- **Google:** Google Cloud Console → APIs & Services → OAuth consent screen (External; add yourself
  as a test user while it is in testing) → Credentials → Create OAuth client ID → *Web application*
  → add the redirect URLs → copy the client ID and secret into `GOOGLE_CLIENT_ID/SECRET`.
  For **Google Calendar** (the week view's busy times and adding approved study sessions), in the
  same project enable the *Google Calendar API* and add the scope
  `https://www.googleapis.com/auth/calendar.events` on the consent screen. While the app is in
  testing mode, only the test users you list can connect their calendar.

How accounts are matched:

- Only the name, email address and profile photo are read. A new account starts empty, exactly
  like an email sign-up (no status, skills, roadmap or history).
- An email is used only if the provider marks it verified. A verified email that already has an
  account signs into that account; an unverified one is refused, so nobody can take over an
  address through a provider.
- Signing in, signing up and logging out all start a fresh session, so the next person on a
  shared browser never sees the previous person's messages or job-search summary.

## 4. Production checklist

- [ ] `APP_ENV=production`, a long random `SECRET_KEY`, a `TOKEN_ENCRYPTION_KEY` (keep it: losing it
      makes stored OAuth tokens unreadable).
- [ ] HTTPS in front (Caddy, nginx or a platform load balancer). Cookies are `Secure` in production,
      so plain HTTP logins won't work.
- [ ] Behind a reverse proxy, set `FORWARDED_ALLOW_IPS` to the proxy's address so Uvicorn trusts its
      `X-Forwarded-For`. The app never reads that header itself, so a client can't forge its IP to
      get around rate limits.
- [ ] PostgreSQL, `AUTO_CREATE_TABLES=false`, and the migrations on each release: the Docker image
      runs `alembic upgrade head` on start, Vercel uses `AUTO_MIGRATE=true`. A permanent database is
      also what keeps people logged in: the login cookies last `REFRESH_TOKEN_DAYS` (30, renewed on
      every visit), but the account has to exist when they come back.
- [ ] Run a single web process (one Uvicorn worker): rate limits and the scheduler live in memory.
      Scaling out needs a shared store (for example Redis) first.
- [ ] Keep the `sandbox` service; don't set `SANDBOX_SOCKET` empty on a public server.
- [ ] OAuth redirect URIs registered for the public `BASE_URL`; for Google, the app's consent screen
      published or test users added.
- [ ] Back up the database and the `uploads` volume (with `UPLOAD_STORAGE=database` the files are in the
      database backup).
- [ ] Real keys only in the server's environment, never in the repository (`.env` is git-ignored).

## 5. Continuous integration

`.github/workflows/ci.yml` runs on every push to `main` and every pull request:

| Job | Steps |
|---|---|
| test | ruff lint and format check, mypy, `alembic upgrade head` + `alembic check` on a fresh database, pytest with coverage, the evaluation script (fails on any duplicate send) with its report in the run summary |
| postgres | The migrations and the whole test suite again on PostgreSQL. To do the same on your computer, set `TEST_DATABASE_URL` to an empty scratch database (its tables are dropped) |
| css | `npm ci && npm run build:css`, then fails if `app/static/css/tailwind.css` differs from the committed file |
| docker | `docker compose config`, image build, then starts the code checker with `--network none` and checks that learner code can't open a connection |

No secrets are used in CI; every outside service is mocked in the tests.

## 6. Changing the look

The page styles are Tailwind classes in the templates, built into `app/static/css/tailwind.css`
(committed, so running the app needs no Node). After adding or changing classes:

```bash
npm install                      # once
npm run build:css                # rebuild tailwind.css
python -m scripts.build_dark_css # dark-mode values for any new colour class
```

Component classes (`.btn`, `.card`, `.input`, navigation, ...) live in
`app/static/css/tailwind.input.css`.

## 7. Troubleshooting

**Windows: "DLL load failed ... An Application Control policy has blocked this file".** Windows Smart
App Control blocks unsigned compiled Python modules (seen with `jiter`, which `anthropic` needs,
SQLAlchemy's `*_cy` speedups and mypy). Run in Docker or WSL, use another machine, or turn Smart App
Control off in Windows Security > App & browser control (Windows may not let you turn it back on
without a reset).

**A key in `.env` isn't picked up.** Restart the server; check `GET /api/v1/health`, which reports
which services are configured without showing the keys.

**Google says "Couldn't sign you in. This browser or app may not be secure".** The browser window is
controlled by another program, for example Chrome started by the VS Code debugger or by an automated
test. Google refuses such windows, and the site can't change that. Open Chrome yourself and go to
http://localhost:8000 (in VS Code: Run and Debug > *Open the site in Chrome*), or log in with your
email and password.

**"Port 8000 is already in use".** Another server is running. Stop it, or start this one with
`--port 8001` (OAuth redirects then need `BASE_URL=http://localhost:8001`).
