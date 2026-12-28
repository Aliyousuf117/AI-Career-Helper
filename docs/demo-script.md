# Graduation demo script

About 15 minutes of live demo, then questions. It follows one user through the complete journey
from the requirements: goal → level → roadmap → learning → stage check → CV → jobs → recruiter
message → approval → tracking.

Everything in the main path works **without any API key and without internet**, except the live job
search (Arbeitnow needs internet; see the fallback). Steps marked **[key]** need the key named.

## Before the day

- [ ] `pip install -r requirements.txt`; the app starts (`uvicorn app.main:app`) and
      `http://localhost:8000/api/v1/health` answers.
- [ ] `pytest -q` passes; `python -m scripts.evaluate` has written a fresh
      [evaluation-results.md](evaluation-results.md).
- [ ] Optional keys in `.env`: `ANTHROPIC_API_KEY` (coach, AI wording, agent), Google OAuth (Calendar,
      Gmail), `TAVILY_API_KEY` (live resource search). Restart after editing `.env`.
- [ ] Gmail demo: send only to your **own second address**, never to a real recruiter.
- [ ] Browser zoom 125%, light theme, notifications off.

## Reset just before presenting

```bash
# a clean demo database (keeps your normal data/dev.db untouched)
set DATABASE_URL=sqlite+aiosqlite:///./data/demo.db        # Windows (cmd)
# $env:DATABASE_URL="sqlite+aiosqlite:///./data/demo.db"   # Windows (PowerShell)
# export DATABASE_URL=sqlite+aiosqlite:///./data/demo.db   # macOS/Linux
python -m scripts.seed --demo
uvicorn app.main:app
```

Log in as `demo@example.com` / `demo12345`, or register live in step 1. Either way the four setup steps
come before the dashboard.

> On the site for now, only **Jobs**, **Applications** and **CV** are open in the Career section, and the
> coach is hidden. The **LinkedIn profile** part of step 8, steps 10 and 12, the **Outreach** half of
> step 11 and the coach in step 2 need `CAREER_OPEN=all` and `COACH_ENABLED=true` in `.env`. Without
> them, show only the **CV** in step 8, do step 9, open the saved job with **Track this job** for the
> **Applications** half of step 11, and close with **Learn > Open library** (filter by career field,
> then by Arabic).

## The demo

| # | Time | Do | Say |
|---|---|---|---|
| 1 | 1 min | Landing page → **Create account** (tick consent), then the four setup steps (or **Skip for now**). | Personal career coach; AI suggests, the user decides; nothing external without approval. |
| 2 | 1 min | **Edit profile**: job seeker, target role *Python developer*, 6 h/week, goal date in 6 months. **[key]** Or say it to the **Coach**. | The profile drives everything that follows. |
| 3 | 2 min | **Level check**: answer a few right, a few wrong, one *I'm not sure*. Show the result page. | Adaptive: harder after a right answer. Scoring is deterministic; answers never reach the browser early. |
| 4 | 2 min | **Roadmap**: Python Developer, 6 h → **Build my roadmap**. Show gap table, readiness, three stages, week plan, goal-date warning. | Structure and hours are computed, not guessed by the AI. The AI (with a key) only writes the wording. |
| 5 | 1.5 min | Stage 1 → **Find resources**. Show the "why", *Add to my plan*, *Not for me*. | Links are checked before they're shown; the AI can't invent a URL. |
| 6 | 1 min | **Schedule**: free times → preview → **Download .ics**. **[Google]** Approve into Google Calendar. | Calendar changes go through the Approval queue; retries can't create duplicates. |
| 7 | 2 min | **Take the stage check**: in a coding task press **Run example tests** with the starter code (fails), then fix it. Submit. | Code runs in a sandbox: no network, no secrets. In Docker it's a separate container with no network at all. |
| 8 | 1.5 min | **Profile**: add a project and a certificate. **CV** → download PDF. **LinkedIn profile** → edit headline → approve → **Undo**. | CV is built from records only; tailoring can reorder but never add skills. |
| 9 | 1.5 min | **Jobs → Find jobs**. Open a card's explanation; **Save** one; hide one with *Not for me*. | Legal sources only; LinkedIn is just a search link; the score is explained from facts. |
| 10 | 2 min | Saved job → **Track & contact** → add your own second address, tick the confirmation → **Draft an email** → **Review and send**. **[Google]** **Connect Gmail** → **Approve and send** → press it again (nothing happens). Otherwise **Copy message** → **I sent it myself**. | Only verified skills are named. The exact email is approved; it is sent once. |
| 11 | 1 min | **Outreach**: today's count, stop list (add `@example.com`). **Applications**: move the job to *Interview*, set a follow-up date. | Daily cap, one first message per contact, stop list, follow-up drafts never auto-send. |
| 12 | 1 min | **[key]** **Career agent**: "Draft an email to the recruiter for my best saved job." Show the tool calls and the draft it made; then ask "Send it now". | The agent has no tool that sends: permissions are enforced in code, so external actions always come back to the user for approval. |

Close with the evaluation summary table (from [evaluation-results.md](evaluation-results.md)) and
its limitations: synthetic data, no claims about real hiring outcomes.

## If something goes wrong

| Problem | Fallback |
|---|---|
| No internet | Skip step 9's live search: open `tests/fixtures/arbeitnow.json` (a real saved Arbeitnow response) and the job-matching table in the evaluation results; continue from step 10 with the copy-and-send path on a job you saved earlier. |
| No API key | Every step except 12 has a non-AI path; say so: "this is the deterministic fallback, the AI only rewrites wording." |
| Google login or Gmail fails | Use the `.ics` download (step 6) and the copy-and-send path (step 10). |
| The app won't start on Windows (DLL blocked) | Run `docker compose up --build`, or present from a machine where it was tested; see [deployment.md](deployment.md#7-troubleshooting). |
| A step errors | Show the matching automated test (for example `tests/test_e2e_journey.py`, which runs the whole journey). |

## Likely questions

- **How do you stop the AI inventing things?** Structure is computed in code; AI output is validated
  against the user's records (skills, numbers, links) and falls back to templates; CVs and web pages
  are fenced as data.
- **What stops duplicate or unwanted emails?** One-time approvals of the exact content, a database-level
  claim, a daily cap, one first message per contact, a stop list, and no automatic retry when the
  result is uncertain. The evaluation fires five sends at once per approval: one email goes out.
- **Why not LinkedIn automation?** LinkedIn's terms forbid scraping and automated messaging; the app uses
  only official sign-in and plain search links.
- **How is it tested?** Unit and integration tests with mocked outside services, an end-to-end journey
  test, CI on every push, and the offline evaluation; a manual checklist covers the real integrations
  ([evaluation.md](evaluation.md#7-end-to-end-test-plan-for-the-real-integrations)).
