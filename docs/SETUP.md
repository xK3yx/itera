# Setting up Itera on your own computer

You don't need this page to try Itera: it is online at <https://itera-gold-kappa.vercel.app>. This is for running your own copy.

- [Run it on Windows](#run-it-on-windows)
- [Keys](#keys)
- [Hosting it for others](#hosting-it-for-others)
- [Other settings](#other-settings)
- [Passwords and recovery codes](#passwords-and-recovery-codes)
- [For developers](#for-developers)

## Run it on Windows

You need Windows 10 or 11, a few gigabytes of free disk space and an internet connection. You don't need to know how to program.

### 1. Install Docker Desktop

Download it from <https://www.docker.com/products/docker-desktop>, run the installer and accept the defaults. If it asks to install or update WSL, say yes. Restart if asked. Then open **Docker Desktop** and wait until it says it is running. It must be running whenever you use Itera.

### 2. Get Itera

On <https://github.com/xK3yx/itera> choose **Code → Download ZIP**, then right-click the file and choose **Extract All**. (If you use Git, `git clone https://github.com/xK3yx/itera.git` does the same.)

Open the extracted folder, the one that contains `docker-compose.yml`. Right-click an empty space in it and choose **Open in Terminal**.

### 3. Make your settings file

In the terminal, type these one at a time and press Enter after each:

```powershell
copy .env.example .env
```

```powershell
notepad .env
```

Notepad opens your settings. Paste your keys after the `=` signs (see [Keys](#keys)), save and close. You can also leave them empty and add them later.

### 4. Start it

```powershell
docker compose up --build -d
```

The first start downloads what it needs and can take several minutes. When the command finishes, open **<http://localhost:8080>** in your browser. If the page isn't there yet, wait a minute and reload.

### Stop, start again, update

```powershell
docker compose down
```

Your account and pathways are kept. Start again with `docker compose up -d`. After downloading a newer version, copy your `.env` file into the new folder, keep the folder name the same, and run `docker compose up --build -d`.

`docker compose down -v` also **deletes everything you saved**.

### If something goes wrong

This checks Docker, the ports, your settings and the app, and says how to fix what it finds:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\doctor.ps1
```

If another program already uses port 8080 or 8000, change `WEB_PORT` or `API_PORT` in `.env` and start again.

On macOS or Linux the steps are the same, with `cp .env.example .env` and `sh scripts/doctor.sh`.

## Keys

Both keys are free and neither is required. Each has usage limits; when a limit is reached, that part stops working until it resets.

| Key | What it adds | Where to get it |
|---|---|---|
| `GROQ_API_KEY` | AI: pathways for skills without a course, AI feedback on a recall, the guide | Sign in at <https://console.groq.com>, open **API Keys**, choose **Create API Key** and copy it |
| `YOUTUBE_API_KEY` | Videos in AI-written pathways | In <https://console.cloud.google.com> create a project, enable **YouTube Data API v3**, then under **APIs & Services → Credentials** choose **Create credentials → API key** |

Keep your keys private. `.env` is never committed to Git. After changing it, run `docker compose up -d` again.

**Two Groq models:** Itera asks `GROQ_MODEL` first. When that model reports its daily limit, it moves straight to `GROQ_FALLBACK_MODEL` (default `openai/gpt-oss-20b`) and tries the first again after 15 minutes. A per-minute limit is only waited out. When both have used up their day, the building page, the guide and the feedback say so; course pathways, recall and review still work.

**Without a Groq key** (and without Ollama, below):

- Pathways built on a catalogue course still work, with their problem sets and books.
- Recall, self-check, the review box, the journal and printing all work.
- Skills with no course can't be built (the page says so and asks for a key), and there is no AI feedback and no guide.

**Without a YouTube key:** AI-written pathways have no videos. They still have reading, books and something to practise. Course pathways keep their lectures.

**Ollama instead of Groq:** if you run [Ollama](https://ollama.com) on the same computer, Itera can use it. Run `ollama pull qwen2.5:7b`, and set `LLM_PRIMARY=ollama` in `.env`. Itera uses Ollama only once that model has been downloaded. It is slower, and needs a fairly powerful computer.

## Hosting it for others

To put a copy on the web for free, on Neon, Render and Vercel, follow [DEPLOY.md](../DEPLOY.md). The rest of this section is for sharing a copy you run yourself with docker compose.

At home there are no daily limits: you use your own keys. If other people will use your copy, set these in `.env` and run `docker compose up -d` again:

```
USAGE_LIMITS=true
PROXY_HOPS=2
```

- `USAGE_LIMITS` gives each person, per day (UTC): 5 AI-written pathways signed in and 2 signed out, 20 questions to the guide and 20 AI feedbacks. Each number is a setting in [`.env.example`](../.env.example). A pathway built on a course without the AI is not counted, and one address can make 10 accounts a day.
- A person is the account when signed in, otherwise the network address. Only a keyed hash of the address is stored, for two days.
- `PROXY_HOPS` is the number of proxies you trust in front of the API. It is 1 as shipped, for the web container. With one proxy of your own in front (for HTTPS, say) it is 2. Set it wrongly and either everyone shares one limit (too low) or a visitor can make up an address (too high).
- The API's port is published on this computer only, so visitors must come through the web port.

Sign-in protection is always on: after 10 failed sign-ins for one email from one address in 15 minutes, or 50 from one address in an hour, sign-in waits until that time has passed. Wrong recovery codes and wrong current passwords count towards the same limits.

## Other settings

All settings are in `.env`; [`.env.example`](../.env.example) explains each one. Passwords and signing secrets left as `change-me` are generated on first start.

## Passwords and recovery codes

Itera sends no email, so a forgotten password is reset with the account's recovery code, on **Forgot your password?** on the sign-in page. The code is shown once, when you sign up, and replaced by a new one after each reset. Only a hash of it is kept. Without the code the password can't be reset.

Signed in, click your username and choose **Account** to change your password or make a new recovery code (accounts made before there were codes have none until you do). Both ask for your current password. Changing or resetting a password signs the account out everywhere else.

## For developers

The API's own documentation is at <http://localhost:8000/docs> while Itera is running.

For live reload while editing:

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build
```

Tests:

```bash
# API: in-memory SQLite, no Postgres or AI needed
cd itera-backend
uv sync
uv run pytest

# Web app
cd itera-frontend
npm install
npm test
npm run lint
npm run build
node scripts/check-size.js   # the first load stays under 200 KB of JavaScript, gzipped
npm run e2e   # a learner's whole visit in Edge, against the running stack; asks the guide one real question, not run in CI
```
