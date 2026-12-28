# Brand guide for the site

How the identity is built into this code, and how to use each part. The full brand, with its reasons, is in the AI Career Helper design system.

**The idea:** every career has a gap, and the site turns it into the next step. Blue is what you have, yellow is your next step, orange is the job.

## Rules that decide most questions

1. Yellow means “your next step”. Use it for one meaning on a page. The logo and the icons are the only exceptions.
2. Finished is blue with a tick. There is no green.
3. Orange is the job, a match score, or the end of a sequence.
4. Red is for errors and deletion. A missing skill is not an error.
5. Every edge is level or leans 1 across for 3 up.
6. A colour always comes with a word or an icon.

## Where things are

| File | What it does |
|---|---|
| `tailwind.config.js` | Gives Tailwind’s colour names their brand values, and sets fonts and corners |
| `app/static/css/tailwind.input.css` | Buttons, cards, fields, alerts, navigation |
| `app/static/css/brand.css` | Colours by role, fonts, the step, the next-step card, badges, the hero |
| `scripts/build_dark_css.py` | Dark-mode values for the Tailwind classes |
| `app/templates/partials/brand.html` | Macros: `mark`, `steps`, `meter`, `gap_mark`, `badge`, `brand_icon` |
| `app/services/next_step.py` | Chooses the one next step |
| `app/templates/dashboard/_next_step.html` | The words of the next-step card |
| `app/static/img/brand/` | Logos, browser icons, tagline pictures, sharing pictures |
| `app/static/fonts/` | Readex Pro and IBM Plex Sans, with their open licences |
| `app/templates/partials/role_picker.html` | Target roles as chips, in setup and on the profile |
| `tests/test_brand.py` | Checks the rules above that a machine can check |

After changing a template or a CSS source, run `npm run build:css`, then `python -m scripts.build_dark_css`.

## Colour names

The templates keep Tailwind’s names, so that every page did not have to be rewritten. The meanings changed:

| Name in the code | Means | Light | Dark |
|---|---|---|---|
| `indigo-600` | Actions, links, what you have | `#0c3696` | `#9dbaff` as text, `#1757ea` as a fill |
| `emerald-*` | Finished or met. Blue, not green | `#0c3696` | same as indigo |
| `amber-*` | Partly met, or needs attention | `#fff6cc` with `#544911` | dark yellow with `#ffea85` |
| `sky-*` | Neutral facts | `#e9eefa` | grey-blue |
| `rose-*` | Errors and deletion | `#b3152a` | `#ff9aa5` |
| `slate-*` | Text, lines and surfaces | `#101c38` to `#f6f7fb` | `#f3f6ff` to `#0b1326` |
| `--step` | The next step | `#ffd300` | `#ffd300` |
| `--goal-strong` | The job | `#e06500` | `#ff7400` |

In new code, prefer the roles in `brand.css`, such as `var(--action)`.

## Type

Headings in English use Readex Pro. Everything else uses IBM Plex Sans. Arabic pages use IBM Plex Sans Arabic throughout, headings included: that is the project's own choice, and it is one rule in `brand.css`. Only the name in the logo keeps Readex Pro in Arabic, because it is part of the logo. The heaviest weight is 600, so `font-bold` also gives 600. Use `page-title` once on a page and `page-lead` for the line under it. Add `font-display` to large figures.

## One logo

English and Arabic pages show the same logo: the A mark and the name AI Career Helper. On Arabic pages it stands on the right. Keep `dir="ltr"` on the `.brand` link, or the page swaps the mark and the name. Only the tagline changes language, in `tagline-line-ar.svg` and `share-ar.png`.

## Header and logo

The header with the logo, the same in both languages.

**What it represents.** The “remind” level of the logo: mark and full name together on every page.

**When to use it.** On every page. The current section has a blue slanted bar under it.

**When not to.** Do not mirror the logo, recolour it, or swap the mark and the name. Do not use the tagline picture here.

### Parts

1. Mark, 28px high, and the name.
2. Menu: Dashboard, Learn, Career, Approvals.
3. Language switch and account menu.

### States

| State | What it looks like or does |
|---|---|
| Signed out, under 540px | Only the mark shows. The name stays available to screen readers |
| Dark mode | The first leg turns white |
| Waiting approvals | A blue count beside Approvals |

### Details

- **Link:** The logo opens the landing page, signed in or not. The dashboard has its own menu entry.
- **Words:** Use the site’s own menu names.
- **Accessibility:** The current page has `aria-current="page"`. The mark is hidden from screen readers because the name is beside it.
- **Arabic:** The same logo, on the right side of the page. `dir="ltr"` keeps the mark on the left of the name.
- **In the site:** `templates/partials/nav.html`, macro `mark()`.

```html
<a href="/" class="brand" dir="ltr">{{ mark() }}<span>{{ settings.app_name }}</span></a>
```

## Landing page

The first thing a visitor sees: headline, tagline and logo on one grid.

**What it represents.** The “teach” level of the logo. The headline says what the site does, the tagline gives the phrase to remember, and the logo shows it as a picture.

**When to use it.** At the top of the landing page only. The four steps, features and questions follow below it.

**When not to.** Do not move the tagline away from the line of the logo’s step. Do not centre the text. Do not add text, buttons or a second yellow item: the headline is the only text here, by the project's choice. Do not put it on white, where yellow is hard to see.

### Parts

1. Headline, on the side where reading starts.
2. Tagline on one line, starting at the same edge as the headline.
3. Logo on the opposite side, standing on the bottom edge.

### States

| State | What it looks like or does |
|---|---|
| Computer and tablet | Two columns. The tagline’s yellow step has the same height as the step in the logo and stands on the same line |
| Phone, under 768px | One column: headline, tagline, then logo |
| Reduced motion | The yellow step is already in place |

### Details

- **Words:** The headline is the site’s own. “Create account” stays in the header, so nothing else here is yellow.
- **Accessibility:** The tagline picture’s text alternative is the tagline. White on blue reads at 10.6 to 1.
- **Arabic:** The text stands on the right and the logo on the left. The logo itself is not mirrored. The headline is slightly smaller, so that it stays on two lines.
- **In the site:** `templates/index.html`, classes `brand-hero` and `hero-grid`. One value, `--m`, is the height of the logo. The step’s height is `--m / 6` and its distance from the ground is `--m / 4`, so everything stays in line at every width.

```html
<section class="brand-hero on-blue">
  <div class="hero-grid">
    <div class="hero-words">
      <h1>{{ _("Your step-by-step path from learning to your first job.") }}</h1>
      <img class="hero-tagline" src="/static/img/brand/tagline-line-{{ page_lang }}.svg" alt="{{ _("Know your next step") }}">
    </div>
    {{ mark(cls="hero-mark brand-mark") }}
  </div>
</section>
```

## Dashboard layout

How the components work together on the page people see most.

**What it represents.** The three questions, in order: what now, how far, and what then.

**When to use it.** The next-step card comes first. The widgets follow, and people can still reorder them.

**When not to.** Do not put anything above the next-step card except the greeting. Do not add a second yellow area.

### Parts

1. Greeting and target role.
2. Next-step card.
3. Coach, roadmap, this week, skills, schedule and the other widgets.

### States

| State | What it looks like or does |
|---|---|
| New person | The card asks them to finish setup |
| Customise | The card is hidden while widgets are being moved |
| Phone | One column, same order |

### Details

- **Words:** Widget titles are short nouns: Roadmap, This week, Skill levels.
- **Accessibility:** One page title, then a heading for every widget.
- **Arabic:** The whole grid is mirrored.
- **In the site:** `templates/dashboard.html` and `templates/dashboard/widgets/`.

```html
{% if not edit %}{% include "dashboard/_next_step.html" %}{% endif %}
{% include "dashboard/_widgets.html" %}
```

## Next-step card

The card that answers “What should I do next?”. It is the most important component on the site.

**What it represents.** The yellow bar of the logo. It is the brand promise, “Know your next step”, turned into something you can press.

**When to use it.** At the top of the dashboard, before everything else. Use one per page. On the roadmap it appears around the stage check, but only once the check is due.

**When not to.** Do not use it for news, tips, advertising or approvals. Do not show two. If there is nothing to do, leave it out.

### Parts

1. A small line: “Your next step”.
2. The action, as a heading. Name the skill or task.
3. One reason, with a time or a count.
4. One dark button.

### States

| State | When | Button |
|---|---|---|
| target | No target role | Choose a role |
| level_check | Level not known yet | Start the check |
| build_roadmap | Level known, no plan | Build my roadmap |
| this_week | Inside a stage | Open the resources |
| stage_check | The stage’s weeks are over | Go to the check |
| jobs | Every stage is done | See the jobs |

### Details

- **Words:** Start with the action. Give a number: “8 hours this week. Week 2 of 18.” Never write “Keep going!”.
- **Accessibility:** The heading labels the section. Dark ink on yellow reads at 11.7 to 1. The focus ring turns dark on yellow.
- **Arabic:** The text aligns right and the button moves to the left. The arrow between levels points left by itself.
- **In the site:** `templates/dashboard/_next_step.html` holds the words. `services/next_step.py` chooses which one to show. To add a case, add a key in the service and a branch in the template.

```html
{% if next %}{% include "dashboard/_next_step.html" %}{% endif %}
```

## Step bar and meter

The one shape used for all progress. Separate bars show that progress is made of steps.

**What it represents.** The step in the logo, repeated. Blue bars are behind you, the yellow one is under your feet and the orange slash is the goal.

**When to use it.** For anything counted: levels, stages, setup steps, questions. For a percentage, use `meter`, which draws ten steps.

**When not to.** No smooth bars, rings or pills. A test in `tests/test_brand.py` fails if a smooth bar comes back.

### Parts

1. Bars: filled, next or empty.
2. An optional orange slash that closes the row.
3. The same fact in text beside it.

### States

| State | What it looks like or does |
|---|---|
| step-done | Reached |
| step-next | The next one. Only where a next step is meant |
| step | Not reached yet |
| step-goal | The role’s requirement, or the end of a sequence |

### Details

- **Words:** Always print the fact: “Beginner”, “50%”, “Question 3 of 12”.
- **Accessibility:** The bars are hidden from screen readers. `meter` announces the percentage.
- **Arabic:** The slope and the direction flip by themselves through `--slope`.
- **In the site:** Macros `steps(...)` and `meter(...)` in `templates/partials/brand.html`.

```html
{% from "partials/brand.html" import steps, meter with context %}
{{ steps(1, 3, goal=true, small=true, fixed=true) }}  {# a skill at level 1 of 3 #}
{{ steps(done, total, next=true) }}                {# setup, questions #}
{{ meter(profile.completeness, "w-profile") }}      {# a percentage #}
```

## Roadmap stages

The three stages of the plan and where the person stands.

**What it represents.** The three parts of the logo and the three questions: what you have, what is next, where you are going.

**When to use it.** On the dashboard and at the top of the roadmap. On the roadmap, each stage links to its card below.

**When not to.** Do not mark more than one stage as current. Do not use a percentage inside a stage.

### Parts

1. One wide step per stage.
2. Number and stage name.
3. A badge.
4. The number of weeks, on the roadmap only.

### States

| State | What it looks like or does |
|---|---|
| completed | Blue bar, “Done” badge |
| active | Yellow bar, “Current stage” badge. Its card gets a yellow top edge |
| locked | Empty bar, “Locked” badge |

### Details

- **Words:** Keep the three names: Foundations, Building skills, Professional.
- **Accessibility:** An ordered list with a label. Each status is written in words.
- **Arabic:** The first stage is on the right: «الأساسيات»، «بناء المهارات»، «الاحتراف».
- **In the site:** `templates/dashboard/widgets/roadmap.html` and `templates/roadmap/index.html`. The state comes from `stage.status.value`.

```html
<span class="step {{ {"completed": "step-done", "active": "step-next"}.get(st) }}" aria-hidden="true"></span>
```

## Gap analysis table

Compares each skill with what the target role needs. This is where the product shows the gap.

**What it represents.** The space between the two legs of the logo, drawn once for every skill.

**When to use it.** On the roadmap page, straight after the readiness figure.

**When not to.** Do not mark missing skills in red. A gap is not an error. Do not sort by best result: what is missing comes first.

### Parts

1. Skill name, with “nice to have” if it is optional.
2. One bar for each level the role needs, filled up to the person’s level, closed by the orange slash.
3. Level now and level needed, in words.
4. Status badge and the source of the evidence.

### States

| State | What it looks like or does |
|---|---|
| missing | Outline badge with a lock |
| partial | Pale yellow badge with a dash |
| met | Blue badge with a tick |

### Details

- **Words:** Use None, Beginner, Intermediate, Advanced.
- **Accessibility:** A real table with column headings. The levels are text, so the bars can be ignored. It scrolls sideways on phones.
- **Arabic:** Columns run from the right. Skill names such as SQL stay in Latin letters.
- **In the site:** `templates/roadmap/index.html`. Data: `report.items`, from `services/gap_analysis.py`.

```html
{{ steps(rank[i.current], [rank[i.required], 1] | max, goal=true, small=true, fixed=true) }}
{{ badge(status_kind[i.status], i.status | t | capitalize) }}
```

## Readiness mark

The logo used as a gauge. Its yellow step fills as the gap closes.

**What it represents.** The whole idea of the brand in one picture: at 100% the step is complete and the mark is the logo.

**When to use it.** Once, beside the readiness figure on the roadmap.

**When not to.** Never outside the product. Never without the number beside it. Do not use it for scores or quizzes.

### Parts

1. The two legs, always complete.
2. A dashed outline of the missing step.
3. The yellow fill, from 0 to 100%.

### States

| State | What it looks like or does |
|---|---|
| 0% | Only the dashed outline |
| 60% | The site suggests looking at jobs from here |
| 100% | The normal logo |

### Details

- **Words:** Write “Readiness 19%”. Do not write “19% hired” or anything that promises a job.
- **Accessibility:** Hidden from screen readers, because the number is in the text.
- **Arabic:** The same mark as in English, so the step fills from the short leg to the tall one in both languages.
- **In the site:** Macro `gap_mark(pct)` in `templates/partials/brand.html`. Value: `report.readiness`.

```html
{{ gap_mark(report.readiness) }}
```

## Badges

A short status label with its own icon, so it never depends on colour alone.

**What it represents.** The state of a skill, a stage or a match, in the same colours as the logo.

**When to use it.** Beside the thing it describes: a skill row, a stage name, a job title.

**When not to.** Do not use it as a button or as decoration. Do not write more than three words. Do not use green.

### Parts

1. An icon chosen by the kind.
2. One to three words.

### States

| State | What it looks like or does |
|---|---|
| done | Finished or met. Blue with a tick |
| next | The current stage. Yellow. One per page |
| part | Partly met. Pale yellow with a dash |
| goal | A job match. Pale orange with a flag |
| locked | Missing or locked. Outline with a lock |
| info | Neutral facts. Grey-blue |

### Details

- **Words:** Use the site’s own words: Done, Current stage, Locked, Met, Partial, Missing, Under Development (the `info` badge on an open section that is still being improved).
- **Accessibility:** The word carries the meaning, so the icon is hidden from screen readers. All pairs pass 4.5 to 1.
- **Arabic:** Labels come from the translation files: «مكتمل», «المرحلة الحالية», «مقفلة».
- **In the site:** Macro `badge(kind, text)` in `templates/partials/brand.html`.

```html
{% from "partials/brand.html" import badge with context %}
{{ badge("done", _("Done")) }}
{{ badge("next", _("Current stage")) }}
{{ badge("goal", score ~ _("% match")) }}
```

## Buttons

Five buttons with fixed jobs. The colour tells people what kind of decision they are making.

**What it represents.** Yellow is the next step, blue is an ordinary action or a consent, white is another option, and red removes something.

**When to use it.** `btn-step` for the one next action on a page or email without a next-step card, such as a workshop reminder. `btn-primary` for the main action of a form. `btn-secondary` for everything else. `btn-ink` only inside the yellow card.

**When not to.** Never put two `btn-step` on one page. Never use yellow to approve, send or register: consent must feel calm, so it stays blue.

### Parts

1. A verb and an object: “Take the stage check”.
2. An icon only when it adds meaning.

### States

| State | What it looks like or does |
|---|---|
| Hover | One shade darker, or lighter in dark mode |
| Focus | 3px ring, 2px away from the edge |
| Disabled | Half strength, no pointer |

### Details

- **Words:** Sentence case. Say what happens: “Approve and add to Google Calendar”, not “Submit”.
- **Accessibility:** At least 44px high on touch screens. Use `<button>` for actions and `<a>` for pages.
- **Arabic:** Use a noun form such as «بدء الاختبار», which does not assume the reader’s gender.
- **In the site:** `static/css/tailwind.input.css` for the blue, white and red buttons. `static/css/brand.css` for `btn-step` and `btn-ink`.

```html
<a class="btn-step" href="/assessment">{{ _("Take the level check") }}</a>
<button class="btn-primary" type="submit">{{ _("Save") }}</button>
<a class="btn-secondary" href="/jobs">{{ _("Not now") }}</a>
```

## Job card

One job match, why it fits and what is left to learn.

**What it represents.** The orange leg of the logo: the place the person is going.

**When to use it.** In the list of job matches. Skills already met come first, then the ones to learn.

**When not to.** Do not turn the whole card orange. Do not call a score a chance of being hired.

### Parts

1. Job title, linked to the original post.
2. Company, place, date and source.
3. Score badge.
4. One sentence that explains the score.
5. Met skills, then skills to learn.
6. Actions: view, save, not for me.

### States

| State | What it looks like or does |
|---|---|
| suggested | New match |
| saved, applied, interview… | Outlined, with a status menu |
| dismissed | Removed from the list |

### Details

- **Words:** Say why: “You meet 2 of the skills this post asks for. SQL is the biggest gap.”
- **Accessibility:** The score badge has a flag and the word “match”. Links that open a new tab go to the original post.
- **Arabic:** Company names and job titles stay as they were published.
- **In the site:** `templates/jobs/_card.html`. Keep the “Jobs by Adzuna” label at its size, because Adzuna’s terms require it.

```html
{{ badge("goal", (m.score | round | int) ~ _("% match"), "text-sm") }}
```

## Coach chat

The conversation with the learning coach.

**What it represents.** The brand’s voice. The coach’s picture is the app icon, because it is a tool and not a person.

**When to use it.** On the dashboard, under the next-step card.

**When not to.** No face, robot, sparkle or human name. Do not hide the note that replies are AI-generated.

### Parts

1. App icon and the coach’s message, on a pale ground.
2. The person’s message, on blue.
3. Message box, Send button and the AI note.

### States

| State | What it looks like or does |
|---|---|
| Thinking | The word “Thinking…” in place of the answer |
| No AI set up | A message explains what still works |

### Details

- **Words:** Short paragraphs, two questions at most, and one next action at the end.
- **Accessibility:** New messages are announced politely. The box has a label.
- **Arabic:** The coach is on the right. The icon changes to the Arabic one through CSS.
- **In the site:** `templates/dashboard/widgets/coach.html` and `static/js/chat.js`. Both use the class `coach-avatar`.

```html
<span class="coach-avatar" aria-hidden="true"></span>
```

## Approval page

The last check before anything leaves the app.

**What it represents.** Trust. The product acts only after a clear yes.

**When to use it.** Before calendar events, workshop registrations and emails.

**When not to.** No yellow and no countdown. Never pre-select consent. Never hide Decline.

### Parts

1. Exactly what will be sent, item by item.
2. The time zone.
3. Approve in blue, Decline beside it.

### States

| State | What it looks like or does |
|---|---|
| pending | Waiting. Nothing has been sent |
| executed | Each item shows “Added” |
| failed | A red message says what was not added |

### Details

- **Words:** Start with the fact: “Nothing has been added to any calendar yet.”
- **Accessibility:** Results are announced. Approve and Decline are separate buttons.
- **Arabic:** Times keep the digits 0–9.
- **In the site:** `templates/schedule/approval.html`. The new colours apply without a change to the logic.

```html
<button type="submit" class="btn-primary">{{ _("Approve and add to Google Calendar") }}</button>
```

## Messages

Tells people what just happened and what to do about it.

**What it represents.** Honest and calm feedback, the same tone for good and bad results.

**When to use it.** Directly above the thing it is about.

**When not to.** Do not use red for a low score or a missing skill. Do not stack more than two messages.

### Parts

1. A plain fact.
2. What to do next, if anything.

### States

| State | What it looks like or does |
|---|---|
| alert-ok | It worked. Pale blue |
| alert-next | Something needs attention. Pale yellow |
| alert-error | It failed. Pale red |

### Details

- **Words:** “Some events weren’t added. You can try the rest again.” No “Oops”.
- **Accessibility:** Use `role="status"`, or `role="alert"` for errors.
- **Arabic:** The same classes work in both directions.
- **In the site:** `static/css/tailwind.input.css`. `alert-next` replaces the yellow boxes that were written by hand in nine templates.

```html
<p class="alert-ok" role="status">…</p>
<p class="alert-next">…</p>
<p class="alert-error" role="alert">…</p>
```

## Forms

Fields and choices, clear and quiet.

**What it represents.** Nothing. Forms stay neutral so that colour keeps its meaning.

**When to use it.** In sign-up, setup, profile and schedule.

**When not to.** Do not use placeholder text as a label. Do not ask for anything the plan does not need.

### Parts

1. Label above the field.
2. Field with a border that is easy to see.
3. Hint or error below.

### States

| State | What it looks like or does |
|---|---|
| Focus | 3px blue ring, yellow in dark mode |
| Chosen | A blue chip |
| Error | Red text that says how to fix it |

### Details

- **Words:** Label with a noun: “Target role”. Mark optional fields, not required ones.
- **Accessibility:** Every field has a `<label>`. Field borders reach 3 to 1. Text is 16px on phones, so iPhones do not zoom in.
- **Arabic:** The label and the hint start on the right.
- **In the site:** Classes `label`, `input`, `choice-chip` and `choice-card`.

```html
<label class="label" for="role">{{ _("Target role") }}</label>
<input class="input" id="role" name="target_role">
```

## Icons

Fifteen icons, one for each section, each with one yellow step inside.

**What it represents.** The outline is the tool. The yellow step is what the person gets from it.

**When to use it.** On the landing page and in empty areas, at 24px and beside a word.

**When not to.** Do not use one without a word. Do not mix in other icon sets at this size. The small line icons already in buttons can stay.

### Parts

1. A 2px outline with straight ends.
2. One yellow step.

### States

| State | What it looks like or does |
|---|---|
| Light or dark ground | The outline follows the text colour |
| Under 20px | Use one colour |

### Details

- **Words:** The word beside it is the section name.
- **Accessibility:** Hidden from screen readers.
- **Arabic:** Not mirrored.
- **In the site:** Macro `brand_icon(name)`. Names: coach, level-check, roadmap, resources, library, schedule, approvals, jobs, applications, outreach, cv, profile, agent, stage-check, gap.

```html
{% from "partials/brand.html" import brand_icon with context %}
{{ brand_icon("roadmap") }} {{ _("Roadmap") }}
```

## Before you add something new

1. Which of the three questions does it answer? If none, keep it white, ink and quiet.
2. Is there already a yellow thing on the page?
3. Does the colour come with a word?
4. Have you looked at it in Arabic, in dark mode and at 360px wide?
