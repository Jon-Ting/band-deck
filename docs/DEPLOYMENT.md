# 🚀 Deployment Guide

## Local Development (Default)

```bash
# Install dependencies
uv sync

# Start the development server
uv run python src/main.py
```

The server starts at **http://localhost:5000**. Debug mode is **off** by default.
For auto-reload while editing, set `FLASK_DEBUG=1`:

```bash
FLASK_DEBUG=1 uv run python src/main.py
```

`PORT` sets the port for both the local server and gunicorn. If the system
`node` is older than 18 but Marp is installed in an `nvm` version directory,
the app adds that Node.js 18+ directory to `PATH` for Marp calls.

---

## Requirements: Node.js & Marp CLI

The HTML/Marp pipeline (preview, save, regenerate, compile) shells out to
the [`marp` CLI](https://github.com/marp-team/marp-cli). The CLI is a
Node.js application, so Node.js must be available on the host.

| Component | Minimum version | Notes |
| :-------- | :------------- | :---- |
| Node.js   | 18.0.0         | Node.js 20 is used in the Docker image. |
| Marp CLI  | 4.0.0          | The Docker image pins `@marp-team/marp-cli@4.5.1`. |
| Chromium  | current        | Needed by Marp CLI for PDF and PPTX export. Installed in the Docker image. |

### Install on Linux / macOS

```bash
# 1. Install Node.js 20
curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
sudo apt-get install -y nodejs

# 2. Install Marp CLI globally
npm install -g @marp-team/marp-cli

# 3. Verify
marp --version
```

### Install on Windows (PowerShell)

```powershell
choco install nodejs-lts
npm install -g @marp-team/marp-cli
marp --version
```

### Verifying from the API

Once the server is running, call the health endpoint. When a password is set,
include the login details:

```bash
curl -u "band:YOUR_PASSWORD" http://localhost:5000/api/health
# {
#   "status": "ok",
#   "marp_cli": {"available": true, "note": "Marp CLI is available."},
#   "storage": {"path": "...", "files": N, "bytes": N}
# }
```

`status` is `ok` only when Marp is installed; otherwise it is `degraded`
and `note` explains what is missing. `GET /healthz` is the lightweight,
unauthenticated health probe used by Railway.

---

## Configuration

| Setting | Environment variable | Default | Notes |
|---------|----------------------|---------|-------|
| Port | `PORT` | `5000` | Both gunicorn and `src/main.py` read it. Railway sets it for you. |
| Debug mode | `FLASK_DEBUG` | off | Set to `1` only for local auto-reload. Never enable in production. |
| App password | `BAND_DECK_PASSWORD` | unset | Turns on HTTP Basic password protection. Required in the Docker image. |
| App username | `BAND_DECK_USERNAME` | `band` | Used with `BAND_DECK_PASSWORD`. |
| Require a password | `BAND_DECK_REQUIRE_AUTH` | off locally, `1` in Docker | When on, the app stops at startup if `BAND_DECK_PASSWORD` is missing. |
| Runtime data directory | `BAND_DECK_DATA_DIR` | `<project>/data` locally, `/app/data` in Docker | Saved slides, agent runs, and exports go here. Point it at a mounted volume. |

Debug mode is now off by default, and `PORT` sets the port. The local bind
address stays `0.0.0.0` (all interfaces), both in `src/main.py` and in gunicorn.

### AI environment variables

AI is off by default.

| Variable | Default | Notes |
|----------|---------|-------|
| `BAND_DECK_AI_MODE` | `off` | `off`, `assist`, or `agent`. Unknown values fall back to `off`. |
| `BAND_DECK_AI_BASE_URL` | unset | Base URL of an OpenAI-compatible API, for example `https://api.example.com/v1`. |
| `BAND_DECK_AI_API_KEY` | unset | API key for the provider. Never commit this value. |
| `BAND_DECK_AI_MODEL` | unset | Model name accepted by the provider. |
| `BAND_DECK_AI_TIMEOUT` | `20` | Request timeout in seconds. |
| `BAND_DECK_AI_RETRIES` | `1` | Retries after a failed or invalid AI response. Set `0` for no retry. |
| `BAND_DECK_AGENT_MAX_STEPS` | `12` | Maximum plan steps for one run. |
| `BAND_DECK_AGENT_MAX_SECONDS` | `60` | Time limit for one run in seconds. |
| `BAND_DECK_AI_MAX_CALLS` | `8` | Maximum AI calls for one run. |
| `BAND_DECK_AI_MAX_COST_AUD` | `0.50` | Estimated AI cost limit for one run, in AUD. |
| `BAND_DECK_AI_MAX_PROMPT_TOKENS` | `20000` | Maximum prompt tokens for one run. |
| `BAND_DECK_AI_MAX_COMPLETION_TOKENS` | `4000` | Maximum completion tokens for one run. |
| `BAND_DECK_AI_PRICE_INPUT_PER_1K` | `0.0005` | Estimated price per 1,000 prompt tokens, in AUD. |
| `BAND_DECK_AI_PRICE_OUTPUT_PER_1K` | `0.0015` | Estimated price per 1,000 completion tokens, in AUD. |

AI assist runs only when the mode is `assist` or `agent` and all three provider
values are set. Step, time, AI call, AI token, and AI cost limits are stored in
each run record with the run metrics.

### Donation appeal environment variables

The donation appeal uses the Ko-fi link by default. Set `BAND_DECK_DONATE_URL` to use another page, or to an empty value to hide the appeal.

| Variable | Default | Notes |
|----------|---------|-------|
| `BAND_DECK_DONATE_URL` | `https://ko-fi.com/jonting` | `http(s)` link to your donation page. Set an empty value or an invalid URL to hide the appeal. |
| `BAND_DECK_COST_NOTE` | unset | Optional short running-cost line shown with the appeal, for example `about $5 per month for hosting`. |

---

## Password Protection (Public Use)

Band-Deck uses simple **HTTP Basic authentication**. When
`BAND_DECK_PASSWORD` is set:

- The browser shows a username/password prompt on first visit.
- The username is `band` by default, or the value of `BAND_DECK_USERNAME`.
- Every page and API route requires the password, including downloads and
  static files.
- `GET /healthz` stays public so Railway can check the service.
- Unauthenticated API requests get `401` with a JSON error; other requests get
  the browser login prompt.

Always use HTTPS in public. Railway provides HTTPS on its generated domain.
The password is compared in constant time, and no password is stored in the
repository. After 5 failed attempts in 5 minutes from one client IP address,
that client is locked out for 5 minutes. A locked-out request gets HTTP `429`,
a `Retry-After` header, and a clear message (JSON for `/api/` routes, plain
text for pages). The counter lives in memory for the single worker and resets
when the service restarts. Use a long, random password as well.

The Docker entrypoint sets `BAND_DECK_REQUIRE_AUTH=1` unless you set it
yourself. If `BAND_DECK_PASSWORD` is missing, the container stops at startup
with a clear error instead of running without protection. In local development,
password protection is off when `BAND_DECK_PASSWORD` is unset, and the app logs
a warning.

---

## Donation Appeal (Optional)

When you deploy Band-Deck for others, the site can cost money each month for hosting, a domain, and optional AI calls. The app can show a donation appeal that points to [https://ko-fi.com/jonting](https://ko-fi.com/jonting) by default, without running any payment code itself.

### Change or hide the appeal

The Ko-fi link is set by default. Set `BAND_DECK_DONATE_URL` to use another valid `http(s)` page on a donation platform, or to an empty value to hide the appeal. `BAND_DECK_COST_NOTE` is optional but recommended: it shows users what the site costs, in plain words.

```bash
BAND_DECK_DONATE_URL="https://ko-fi.com/jonting" \
BAND_DECK_COST_NOTE='about $5 per month for hosting' \
uv run python src/main.py
```

When enabled, the app shows a **Help keep Band-Deck online** card before the copyright notice, a small **Support** link in the header, and a small reminder toast after a successful download or save. The reminder does not block the page and can be dismissed. The card says that Band-Deck is free, that features are not locked, and what the money pays for. Users see it after login when password protection is on. If `BAND_DECK_DONATE_URL` is empty or not a valid `http(s)` URL, the appeal stays hidden. `GET /api/support` reports the current settings.

On Railway, add the same variables under **Variables** on the service. The free plan includes $5 of usage each month; a donation appeal helps if traffic grows past that or if you add a custom domain. The default Ko-fi link works without any extra variable.

### Pick a platform

Start with one simple destination. You can add more later.

| Platform | Best for | Fees |
| :------- | :------- | :--- |
| **Ko-fi** | General, non-technical supporters such as musicians and bands. One-time tips and monthly support. | 0% on one-time tips on the free plan; payment processor fees apply. |
| **GitHub Sponsors** | A public GitHub repo with developer supporters. One-time or monthly tiers. | 0% for personal accounts; up to 6% for organization sponsorships. |
| **Liberapay** | Low-overhead recurring donations with no perks. | 0% platform fee; payment processor fees apply. |
| **Open Collective** | A team budget, public ledger, or donors who need a tax receipt through a fiscal host. | Host fee commonly 5-10% plus payment processing. |

For a solo maintainer covering less than a few hundred dollars a month, direct-to-you tools such as Ko-fi or GitHub Sponsors are usually enough. You do not need a company or nonprofit to accept small gifts, but check the tax rules in your country.

### What works

- **Ask after the user gets value.** A footer card is visible after the user makes a deck. Do not block the tool or ask before the first search.
- **Be specific and transparent.** State what the money pays for, and keep `BAND_DECK_COST_NOTE` close to the real cost. A real cost line builds more trust than a vague "please support us".
- **Offer one-time and monthly gifts.** Monthly gifts help with steady bills, but most small donors give once. Do not force either choice.
- **Keep it simple.** One clear button that opens the donation page beats several links. The platform can show suggested amounts.
- **Do not lock features behind donations.** Treat gifts as support, not as a purchase. Keep all features free.
- **Put the link where users are.** Besides the in-app appeal, add the same link to the README and docs, and enable GitHub Sponsors if the repo is public.
- **Thank donors and report back.** A short note on what donations paid for keeps trust and recurring support.

### Evidence and sources

- **Ask after value:** Moving the Eclipse donation ask from the project site to the page shown while the download runs raised donations 5-6 times ([Eclipse Foundation](https://blogs.eclipse.org/post/anonymous/how-increase-donations-open-source-project)). A small reminder after a download or save follows the same rule without blocking the next task.
- **Facts over vague appeals:** Wikipedia's 2012 "facts" banner, with key facts in the banner itself, brought in about three times as many donations as a personal appeal ([Wikimedia Diff](https://diff.wikimedia.org/2013/06/04/wikimedia-foundation-releases-detailed-report-on-2012-fundraiser/)). In 2024, a minimal banner with only a donate button had a 95% drop in donation rates compared with detailed banners ([Wikipedia](https://en.wikipedia.org/wiki/Wikipedia:Fundraising/2024_banners)).
- **Clear costs and simple tools:** A public cost breakdown and a simple tip page such as Ko-fi work well for small community sites. Do not gate features behind donations ([Big Iron](http://www.bigiron.cc/guides/funding-a-community-instance-without-forming-a-company)).
- **Put links where users are:** Blender and other projects place donation links in the product, README, and docs, with tier prices and regular updates on how funds are used ([Open {re}Source](https://openresource.dev/guide/financing/effective-fundraising-strategies)).

---

## Railway (Free Plan)

The repository includes:

- `Dockerfile`: Python 3.11, Node.js 20, Marp CLI 4.5.1, Chromium, gunicorn,
  non-root app user.
- `railway.json`: builds with the Dockerfile and checks `GET /healthz`.
- `docker-entrypoint.sh`: requires a password (`BAND_DECK_REQUIRE_AUTH=1`),
  creates `/app/data` subfolders, fixes volume ownership, then starts the app as
  the non-root user.

### Deploy steps

1. Push the repository to GitHub, then in Railway choose **New Project → Deploy
   from GitHub repo** and pick the repo. Railway detects `Dockerfile` and
   `railway.json`. Do not add a custom start command.
2. Add a volume to the service: **Settings → Volumes → Add Volume**. Set the
   mount path to **`/app/data`**. The Free plan includes one volume of 0.5 GB.
3. Add service variables: **Variables → New Variable**:
   - `BAND_DECK_PASSWORD` = a strong password (required by the image).
   - `BAND_DECK_USERNAME` = optional login name (default `band`).
   - `BAND_DECK_DONATE_URL` = optional donation page link. Defaults to `https://ko-fi.com/jonting`; set an empty value to hide the appeal. Add `BAND_DECK_COST_NOTE` as needed.
4. Deploy. Railway sets `PORT`; gunicorn binds to `0.0.0.0:$PORT` automatically.
   `BAND_DECK_DATA_DIR=/app/data` is set in the image, and the entrypoint sets
   `BAND_DECK_REQUIRE_AUTH=1` so the service stops if the password is missing.
5. Open the generated `*.up.railway.app` domain under **Settings → Networking**
   and enter the username and password when the browser asks.

### What "free" means on Railway

- The Free plan gives **$5 of usage each month** (no credit card). Usage covers
  CPU, RAM, outbound data, and volume storage. On its own, $5 covers about
  500 MB of RAM around the clock, 0.25 vCPU around the clock, or 100 GB of
  outbound data for a month. Real use draws from all of these at once.
- The service **sleeps after 5–10 minutes without outbound traffic** and wakes
  on the next request. Sleeping costs no compute. The first request after sleep
  can be slow and may show a temporary 502 error; reload it.
- When the $5 is used up, the service stops until the next billing cycle or an
  upgrade. **The volume and its files are kept.**
- New accounts first get a 30-day Trial: a one-time $5 grant, no idle sleep, and
  up to 1 GB RAM. When it ends, switch to the Free plan and redeploy. Railway
  deletes volumes created by Trial accounts 30 days after trial credits expire,
  so back up saved files or upgrade if you need them longer.
- Free container services get a `*.up.railway.app` domain. Custom domains for
  container services need a paid plan.
- Free services have up to 1 vCPU and 0.5 GB RAM. The image includes Chromium,
  so HTML, Marp, YAML, PDF, and PPTX exports all work. A small test deck
  exported to PDF in about 2 seconds within a 512 MB limit. Very large decks or
  several exports at the same time could still hit the memory limit.
- Song scraping needs outbound internet access. Some chord sites may block
  cloud-host IPs.

The repository already includes `gunicorn` in `pyproject.toml` and `uv.lock`.
It runs with one worker, four threads, a 120-second timeout, and no Flask debug
mode:

```bash
gunicorn --bind 0.0.0.0:${PORT:-5000} --workers ${WEB_CONCURRENCY:-1} \
  --threads ${GUNICORN_THREADS:-4} --timeout ${GUNICORN_TIMEOUT:-120} \
  --access-logfile - --error-logfile - src.main:app
```

---

## Docker

Build the image:

```bash
docker build -t band-deck .
```

Run it with a password and a persistent volume:

```bash
docker run --rm -p 5000:5000 \
  -e BAND_DECK_PASSWORD='choose-a-strong-password' \
  -v band-deck-data:/app/data \
  band-deck
```

Open **http://localhost:5000** and log in with username `band` and the password
you passed. The container starts as root only long enough for the entrypoint to
prepare `/app/data` and fix its ownership, then drops to the non-root
`banddeck` user (UID 10001).

Notes:

- The image installs Node.js 20, `@marp-team/marp-cli@4.5.1`, and Chromium
  with Liberation fonts. HTML, Marp markdown, YAML, PDF, and PPTX exports work.
- `CHROME_NO_SANDBOX=1` and `CHROME_DISABLE_GPU=1` are set for headless Chromium
  inside the container.
- `.dockerignore` keeps `.env`, local data, tests, docs, and virtual
  environments out of the image.

---

## Data Storage & Mounted Volume

All runtime files live under one data directory:

```text
$BAND_DECK_DATA_DIR (default: <project>/data; Docker: /app/data)
├── saved_slides/   # saved slide files and metadata
├── runs/           # agent run records
└── exports/        # rights review exports
```

Locally, `data/` stays in the project folder. In Docker, the image sets
`BAND_DECK_DATA_DIR=/app/data`. Mount a Railway volume or Docker volume at
`/app/data` to keep saved slides, runs, and exports across restarts, redeploys,
and monthly stops. Without a volume, files disappear when the container is
replaced.

The entrypoint creates the subfolders and runs `chown -R banddeck:banddeck`
on `/app/data` at startup. Railway mounts volumes as root, so this step is what
lets the non-root app user write to the volume.

To use a different mount path, set `BAND_DECK_DATA_DIR` to that path and mount
the volume there too.

### Storage permissions outside Docker

```bash
mkdir -p data/saved_slides data/runs data/exports
chmod 0750 data/saved_slides
chown -R band-deck:band-deck data
```

---

## Production Notes

> ⚠️ **Band-Deck is designed for personal/small-team use.**

- **WSGI server:** gunicorn is installed. Do not use `python src/main.py`
  (Flask's development server) for public traffic.
- **Reverse proxy:** Railway handles HTTPS and proxying. For a VM, put nginx or
  Caddy in front of gunicorn for TLS and request buffering.
- **Rate limiting:** rate limiting is still disabled. Add a shared limiter such
  as `Flask-Limiter` backed by Redis before opening the app to wider traffic.
- **Single-user storage:** saved slides are shared by everyone who logs in.
  For multi-user deployments, move slide storage to a database or object
  storage and add per-user scoping.
- **Subprocess limits:** `src/utils/html_renderer.py` limits Marp renders to
  30 seconds, health checks to 5 seconds, and markdown input to 2 MiB. Gunicorn
  uses a 120-second timeout so a render can finish or fail cleanly. For many
  concurrent renders, raise the open-file limit and add workers only after
  checking memory use.

---

## Verifying the Deployment

```bash
# Public health probe (no password): expect 200 and {"status": "ok"}
curl -i http://localhost:5000/healthz

# Protected home page without login: expect 401
curl -i http://localhost:5000/

# Protected pages with login: expect 200
curl -u "band:YOUR_PASSWORD" -I http://localhost:5000/

# Operational probe with login: expect Marp CLI available
curl -u "band:YOUR_PASSWORD" http://localhost:5000/api/health

# Saved slides with login: expect []
curl -u "band:YOUR_PASSWORD" http://localhost:5000/api/saved_slides
```

### Smoke test

```bash
# Render one slide end-to-end (uses Marp CLI)
curl -sS -u "band:YOUR_PASSWORD" -X POST http://localhost:5000/api/preview \
  -H 'Content-Type: application/json' \
  -d '{"song": {"title":"Smoke Test","authors":["Test"],"target_key":"C","sections":{"V1":{"name":"V1","type":"verse","lines":[{"text":"Hello world","chords":[]}]}},"arrangement":["V1"]}}' \
  | jq '.html_content | length'
# Expected: > 1000 (real HTML output)
```

---

## Production Deployment Checklist

- [ ] `uv sync --no-dev` succeeds; `gunicorn` is in `pyproject.toml` and `uv.lock`
- [ ] `BAND_DECK_PASSWORD` is set to a strong value
- [ ] Optional: change `BAND_DECK_USERNAME` from `band`
- [ ] A volume is mounted at `/app/data` (or `BAND_DECK_DATA_DIR` matches)
- [ ] `/healthz` returns 200 without a password
- [ ] `/` and `/api/*` return 401 without a password, and 200 with it
- [ ] `/api/health` reports `status: ok` and `marp_cli.available: true`
- [ ] TLS is enabled (Railway provides it)
- [ ] Debug mode is off (the container and gunicorn do not enable it)
- [ ] Optional: PDF and PPTX downloads work in the container
- [ ] You plan to add rate limiting before wider public traffic
- [ ] The end-to-end smoke test passes
