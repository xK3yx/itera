<div align="center">

# Itera

**Say what you want to learn. Get a step-by-step pathway, then prove to yourself that it stuck.**

[![CI](https://github.com/xK3yx/itera/actions/workflows/ci.yml/badge.svg)](https://github.com/xK3yx/itera/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-1d3a8a)](LICENSE)
![React 19](https://img.shields.io/badge/React-19-1d3a8a?logo=react&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Python_3.12-1d3a8a?logo=fastapi&logoColor=white)
![PostgreSQL 15](https://img.shields.io/badge/PostgreSQL-15-1d3a8a?logo=postgresql&logoColor=white)

### [Try it live](https://itera-gold-kappa.vercel.app)

Free, and no account needed to build a pathway.<br>The first visit can take about a minute, while the free server wakes up.

<img src="docs/demo.gif" width="860" alt="A visit to Itera. Someone types Neuroscience and the step cards arrive one by one. They look at the first step's material and the books, open step 2, write what they remember, and turn the card over. The AI feedback points out that sodium enters the cell, not leaves it. The card goes into the review box.">

<sub>A real session on the live site, replayed with the waits shortened.</sub>

</div>

## What it does

**It builds a plan out of real material.** Each step gives you something to read and something to practise, and a video when a good match turns up. If one of the 13 free Harvard, MIT and Yale courses in the catalogue covers your skill, the pathway follows that course and uses its own problem sets. Otherwise AI writes the steps. Links are checked before you see them, and books come from the Open Library catalogue.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/pathway-dark.png">
  <img src="docs/screenshots/pathway-light.png" alt="A neuroscience pathway open at step 3, Synaptic transmission, with a video, two articles and a ticked practice task. Beside it, the review box shows two cards due today.">
</picture>

<table>
<tr>
<td width="50%" valign="top">

**It asks you to recall, not tick a box.** Write what you remember, turn the card over and mark yourself *Got it*, *Partly* or *Missed*. AI feedback is optional: it compares your words with the key points and flags what looks wrong.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/feedback-dark.png">
  <img src="docs/screenshots/feedback-light.png" alt="A turned-over recall card. On the left, what the learner wrote. On the right, a line marked Check this corrects the direction sodium flows, followed by what was covered and missed.">
</picture>

</td>
<td width="50%" valign="top">

**It brings each step back.** Cards return after 1 day, 3 days, 1 week and 1 month, and go back when you miss them. Everything you write becomes a dated journal of what you learned and built.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/journal-dark.png">
  <img src="docs/screenshots/journal-light.png" alt="The journal, listing dated entries in the learner's own words with what they built and how they marked themselves.">
</picture>

</td>
</tr>
</table>

There is also a guide you can ask about your pathway, a printable version, light and dark, and it works on a phone:

<p align="center">
  <img src="docs/screenshots/phone-pathway.png" width="31%" alt="The pathway on a phone.">
  <img src="docs/screenshots/phone-review.png" width="31%" alt="A review card on a phone, in dark mode.">
  <img src="docs/screenshots/phone-journal.png" width="31%" alt="The journal on a phone.">
</p>

<p align="center"><sub>The journal and review box above are filled with sample entries.</sub></p>

The AI can be wrong, so check anything important against the reading and the books.

## How it works

```mermaid
flowchart LR
    A[You name a skill] --> B{Free course<br>in the catalogue?}
    B -- Yes --> C[Follow the course and<br>its problem sets]
    B -- No --> D[AI writes the steps]
    D --> E[Find videos,<br>reading and books]
    C --> F[Check the links]
    E --> F
    F --> G[Cards appear<br>one by one]
    G --> H[Recall and<br>mark yourself]
    H --> I[Review box:<br>1 day to 1 month]
    I --> H
```

A pathway is built in the background, and each step is streamed to the page as soon as it is saved, so you can start reading before the rest is ready. When the main AI model reaches its daily limit, Itera moves to a second one. Course pathways, recall and review don't need AI at all.

| Part | Built with |
|---|---|
| Web app | React 19, Vite, Tailwind CSS 4, TanStack Query, Zustand |
| API | Python 3.12, FastAPI, SQLAlchemy, Alembic |
| Database | PostgreSQL 15 |
| AI | Groq, or Ollama on your own computer |
| Running | Docker Compose at home; Vercel, Render and Neon online |

<details>
<summary><b>Where things are in the code</b></summary>

```
itera-backend/
  app/routers/      auth, pathways, progress (recall, review, journal), guide
  app/pathways/     course matching, building, link and book checks
  app/progress/     the review box and AI feedback
  app/guide/        what the guide is told, and checking what it suggests
  data/catalogue/   courses, practice sites and formal routes, as YAML
itera-frontend/
  src/features/     one folder per screen
  src/hooks/, lib/  data loading, streaming, storage, theme
  src/ui/           shared parts
```

</details>

## Run your own copy

You need [Docker Desktop](https://www.docker.com/products/docker-desktop), open and running. In PowerShell:

```powershell
git clone https://github.com/xK3yx/itera.git
cd itera
copy .env.example .env
docker compose up --build -d
```

Then open <http://localhost:8080>. The first start can take several minutes. On macOS or Linux, use `cp` instead of `copy`.

Course pathways, recall and review work straight away. For AI-written pathways and videos, add two free keys to `.env`: [how to get them](docs/SETUP.md#keys).

- **New to this?** [docs/SETUP.md](docs/SETUP.md) goes through it step by step on Windows, without Git, and covers updates, problems, settings and tests.
- **Want it online?** [DEPLOY.md](DEPLOY.md) puts a copy on the web for free.

## Your data

On your own copy, your account, pathways and journal are stored in a database on your computer. On the live site they are in its online database.

With a Groq key (the live site has one), the skill and background you type, your recall text when you ask for feedback, and your guide questions (with your self-check marks) are sent to Groq. Your journal entries go with a guide question only if you tick **Include my notes**. Search words go to YouTube, Open Library and Wikipedia.

Itera sends no email. Signing up shows you a recovery code once, and that code is how you set a new password if you forget yours.

## About

Itera began as an internship project and has since been rebuilt. Released under the [MIT License](LICENSE).
