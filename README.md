<p align="center">
  <img src="src/static/brand/band-deck-logo.svg" alt="Band-Deck" width="420">
</p>

# 🎶 Band-Deck

<p align="center"><strong>Turn a song name into a ready-to-project lyric and chord deck.</strong><br>
Search public chord and lyric sources, transpose to your key, edit the slides, and project them — without the slide layout work.</p>

<p align="center">
  <a href="#-request-access"><strong>🔐 Request hosted access</strong></a> ·
  <a href="#-see-it-in-action">Watch the 20-second demo</a> ·
  <a href="#-installation">Run it locally</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/status-active-success.svg" alt="Status">
  <img src="https://img.shields.io/badge/python-3.10%2B-blue.svg" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/hosted%20access-by%20request-4f46e5.svg" alt="Hosted access by request">
  <img src="https://img.shields.io/badge/license-MIT-green.svg" alt="MIT license">
</p>

Band-Deck is a Flask web app for musicians, worship teams, and teachers. Give it a song name, and it finds chords and lyrics from public sources, transposes to the key you need, and lays them out on clean slides. Use the live preview and editors to get every slide right, then download HTML, Marp Markdown, YAML, PDF, or PowerPoint. Save songs to the shared library and compile a setlist into one clickable deck.

---

## 👀 See it in action

[![Animated tour of Band-Deck](docs/assets/band-deck-demo.gif)](docs/assets/band-deck-demo.mp4)

*20-second tour (no sound): search for "Amazing Grace", preview the chords, switch to the audience view, and open a saved slide. Click the animation or [watch the MP4](docs/assets/band-deck-demo.mp4).*

[![Band-Deck live chord preview with checks and export options](docs/assets/band-deck-preview.png)](docs/assets/band-deck-preview.png)

*Live chord preview, checks, and export options.*

| Edit song details and arrangement | Switch to a clean audience lyric view |
| :--: | :--: |
| [![Band-Deck song and arrangement editors](docs/assets/band-deck-editor.png)](docs/assets/band-deck-editor.png) | [![Band-Deck audience lyric view](docs/assets/band-deck-audience.png)](docs/assets/band-deck-audience.png) |

---

## 🔐 Request access

The Band-Deck public instance is **password-protected and invitation-only**. There is no public sign-up.

**Truly interested in using it?** [Email me at jonting97@gmail.com](mailto:jonting97@gmail.com?subject=Band-Deck%20access%20request&body=Hi%20Jonathan%2C%0A%0AI%27d%20like%20access%20to%20the%20hosted%20Band-Deck%20app.%0A%0AHow%20I%20plan%20to%20use%20it%3A%20) with a short note about how you plan to use Band-Deck — your band, church, worship team, rehearsals, or lessons. I will reply with the link and login details. When you open the link, your browser will ask for that username and password.

- **One shared library.** Everyone who logs in sees the same saved slides. Please do not save private or sensitive material.
- **Small on purpose.** Access is limited so hosting stays affordable and the song sources are not overused. I may not be able to accept every request.
- **Free to try.** You do not need to pay. Donations are optional and help keep the hosted app online.
- **Want your own copy?** Band-Deck is MIT-licensed. [Run it locally](#-installation) or deploy your own password-protected instance with the [deployment guide](docs/DEPLOYMENT.md).

---

## ✨ Features

- 🔍 **Multi-source song search** — Finds songs by title, optional artist, and optional key across public chord and lyric sources, including Worship Together, WorshipCommons, Ultimate Guitar, hymn sources, and official CityAlight, Emu Music, and Sovereign Grace Music pages.
- 🎼 **Automatic chord transposition** — Request any key and Band-Deck rewrites the chords, including slash chords and flat/sharp spelling.
- 🎬 **Two slide styles** — Choose `musician` for chords above lyrics, metadata, navigation, and practice notes, or `audience` for large centered lyrics with copyright and license details.
- 👁️ **Live preview and editing** — Edit title, key, capo, tempo, sections, lyrics, and chords. Reorder sections, repeat them, and add practice notes. The preview refreshes shortly after you stop typing.
- 🔔 **Checks panel** — Errors, slide overflow warnings, licensing reminders, and plain-language fix notes appear in one place. Errors block saving and downloading.
- 💾 **Library and exports** — Save slides as YAML, Marp Markdown, and rendered HTML. Download the current deck as HTML, Marp Markdown, YAML, PDF, or PowerPoint (PPTX).
- 📦 **Setlist compilation** — Select saved slides and compile them into one HTML deck with a clickable index.
- 🎯 **Optional goal assistant** — Describe a deck in words, fix or improve the open deck, build a set from saved slides, or check sources and rights. Built-in deterministic steps work without AI; optional AI help uses an OpenAI-compatible provider.
- 🧹 **Cleanup** — Remove temporary files with one click.
- 🔐 **Password-gated hosting** — HTTP Basic authentication, failed-login lockout, a Docker image, Railway configuration, and a persistent data volume. See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).
- ⚖️ **Rights reminders** — Band-Deck records sources and licensing details, but you remain responsible for the licenses needed for public use.

### Keyboard shortcuts (live preview)

| Key | Action |
| :-- | :----- |
| `→`, `Space`, `PageDown` | Next slide |
| `←`, `PageUp` | Previous slide |
| `F` | Toggle fullscreen |
| `Esc` | Leave fullscreen |

---

## 🧰 Tech Stack

- **Backend:** [Flask](https://flask.palletsprojects.com/) (Python 3.10+)
- **HTML rendering:** [Marp CLI](https://github.com/marp-team/marp-cli) (Node.js)
- **HTML parsing:** [BeautifulSoup4](https://www.crummy.com/software/BeautifulSoup/)
- **HTTP:** [requests](https://requests.readthedocs.io/)
- **Data validation:** [jsonschema](https://python-jsonschema.readthedocs.io/) + custom completeness checks
- **Auth:** HTTP Basic authentication, constant-time password checks, and failed-login lockout
- **Optional AI:** OpenAI-compatible JSON completion adapter, off by default
- **Hosting:** gunicorn, Docker, and Railway configuration
- **Frontend:** Vanilla HTML / CSS / JavaScript (no build step)

> The Marp CLI handles the final HTML render step. Install it once with `npm install -g @marp-team/marp-cli`. The `/api/health` endpoint reports whether the CLI is available.

---

## 📋 Prerequisites

- **[uv](https://docs.astral.sh/uv/)** (manages Python, virtual environments, and dependencies — replaces `pip` + `venv` + `pyenv`)
  > Install uv once: `curl -LsSf https://astral.sh/uv/install.sh | sh` (or `pip install uv`, or `brew install uv`).
- **Node.js 18+** (Node 20 recommended) for the Marp CLI (used by the HTML rendering pipeline)
- A modern web browser

> Runtime data is not committed to Git. A fresh checkout starts with an empty saved-slide library under `data/`. The `.python-version` file pins Python 3.10 so `uv` picks the right interpreter automatically.

---

## 🚀 Installation

### 1. Clone the repository

```bash
git clone https://github.com/Jon-Ting/band-deck.git Band-Deck
cd Band-Deck
```

### 2. Install dependencies with uv

From the project root, `uv sync` creates a `.venv` virtual environment, installs every runtime dependency, and (by default) the PEP 735 `dev` group (pytest, ruff, etc.). The resolved versions are pinned in `uv.lock`, which is committed for reproducibility.

```bash
uv sync
```

For a production-like install without dev tooling, use:

```bash
uv sync --no-dev
```

**Contributors**: when you change dependencies in `pyproject.toml`, regenerate the lockfile first, then apply:

```bash
uv lock
uv sync
```

### 3. Install the Marp CLI (required for HTML rendering)

```bash
npm install -g @marp-team/marp-cli
```

`/api/health` will report `degraded` if the CLI is not on the PATH; users can still save YAML / Marp markdown even when HTML rendering is unavailable.

---

## ▶️ Running the App

> All commands below assume you ran `uv sync` first. If you'd rather activate the venv manually, use `source .venv/bin/activate` (macOS/Linux) or `.venv\Scripts\activate` (Windows) and drop the `uv run` prefix.

### Start the Flask server

From the project root:

```bash
uv run python src/main.py
```

The server starts on **http://localhost:5000**. Open that URL in your browser to access the web UI.

Debug mode is off by default. For auto-reload during development, run:

```bash
FLASK_DEBUG=1 uv run python src/main.py
```

Password protection is off locally by default. To try the password gate on your machine, set a password before starting:

```bash
BAND_DECK_PASSWORD='choose-a-strong-password' uv run python src/main.py
```

Log in with username `band` (or your `BAND_DECK_USERNAME`) and that password.

### Deploy to Railway (free plan)

The hosted app is protected by HTTP Basic auth with a password gate. The repository includes a `Dockerfile` (Python 3.10, Node 20, Marp CLI, gunicorn), `railway.json`, and `docker-entrypoint.sh`. Short version:

1. Push the repo to GitHub and create a Railway service from it.
2. Add a volume mounted at `/app/data` so saved slides, runs, and exports survive restarts.
3. Set `BAND_DECK_PASSWORD` (required in the container). Optional: `BAND_DECK_USERNAME` (default `band`).
4. Open the Railway URL and log in with the browser's username/password prompt.

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md#railway-free-plan) for the full steps and free-plan limits.

### Run the tests

```bash
uv run pytest
```

This discovers and executes all `test_*.py` files under the `tests/` directory.

### Lint with ruff

```bash
uv run ruff check .
```

---

## 🖥️ Using the Web UI

1. **Search** — Enter the song name (and optionally the artist and a target key like `C`, `G`, `F#`).
2. **Preview** — A live preview shows the slide layout and content.
3. **Edit** — Tweak metadata, lyrics, and chords in the song editor. Tweak arrangement and practice notes in the arrangement editor. The preview auto-regenerates after 500 ms.
4. **Check** — Review errors, warnings, overflow, and licensing notes in the Checks panel.
5. **Download** — Pick a format (HTML deck, Marp markdown, YAML source, PDF, or PPTX) and download the current version.
6. **Save slide** — Persist the slide locally for later use or batch compilation.
7. **Saved slides** — Browse cards (newest first), preview, re-download, or delete saved slides.
8. **Compile selected deck** — Tick saved slides and combine them into a single HTML deck with a clickable index page, in the order shown.
9. **Plan with a goal** — Optionally describe a deck in words, build a set, or check sources and rights from the bottom panel.
10. **Clean up temporary files** — Remove temp artifacts.

---

## 🔌 API Reference

All endpoints live under `/api/`, except the public `/healthz` probe. When `BAND_DECK_PASSWORD` is set, every page and API route requires HTTP Basic authentication (username `BAND_DECK_USERNAME`, default `band`). Unauthenticated API requests get `401` JSON, and repeated failed logins from one IP are locked out. General request rate limiting is still disabled; see [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md#production-notes) for production guidance.

| Method | Endpoint | Description |
| :----- | :------- | :---------- |
| GET | `/api/search` | Search a song. Params: `song`, optional `artist`, optional `key` |
| GET | `/api/health` | Reports Marp CLI availability + storage usage |
| GET | `/healthz` | Public liveness probe (no login required) |
| POST | `/api/preview` | Render an HTML preview deck from a SongYAML payload |
| POST | `/api/regenerate` | Re-render after edits to the SongYAML |
| POST | `/api/download/<format>` | Render the open editor deck as HTML, Marp, PDF, or PPTX |
| POST | `/api/validate` | Return validation errors, warnings, overflow, licensing notices |
| POST | `/api/save_slide` | Save a slide as YAML, Marp Markdown, HTML, and JSON metadata |
| GET | `/api/saved_slides` | List metadata for every saved slide |
| PUT, DELETE | `/api/saved_slide/<id>` | Update or delete a saved slide |
| GET | `/api/saved_slide/<id>/preview` | Return rendered HTML preview data for a saved slide |
| GET | `/api/saved_slide/<id>/download/<format>` | Download an already-saved slide in the requested format |
| POST | `/api/compile` | Combine selected saved slides into one HTML deck |
| POST | `/api/clear_temp_files` | Remove non-format temporary files in `data/saved_slides/` |

Other routes cover AI and support status (`GET /api/ai/status`, `GET /api/support`), raw chart conversion (`POST /api/generate_yaml`), and the goal assistant (`/api/agent/plan`, `/api/agent/runs`, `/api/agent/runs/<id>`, `/api/agent/runs/<id>/approve`, `/api/agent/runs/<id>/compiled`, `/api/agent/runs/<id>/export`). See [docs/API.md](docs/API.md) for full request and response details.

### Example: Search for a song

```bash
curl "http://localhost:5000/api/search?song=Amazing%20Grace&artist=John%20Newton&key=G"
# On a password-protected instance, add: -u "band:YOUR_PASSWORD"
```

The response is a JSON object containing `title`, `artist`, `content` (raw sectioned lyrics/chords), `original_key`, and (if a target key was requested) `key`.

---

## 🗂️ Project Structure

```
Band-Deck/
├── pyproject.toml             # Packaging metadata & runtime dependencies (hatchling + uv)
├── uv.lock                    # Resolved dependency lockfile (committed for reproducibility)
├── .python-version            # Pins Python 3.10 for `uv`
├── Dockerfile                 # Python, Node, Marp CLI, Chromium, gunicorn
├── docker-entrypoint.sh       # Requires a password and prepares /app/data
├── railway.json               # Railway build and health check configuration
├── README.md                  # ← you are here
├── docs/
│   ├── assets/                # README screenshots, demo GIF, and demo MP4
│   ├── USER_GUIDE.md          # End-user guide for the deployed app
│   ├── DATA_MODEL.md          # SongYAML structure, on-disk format, metadata fields
│   ├── ARCHITECTURE.md        # Module responsibilities + data flow
│   ├── API.md                 # Request/response reference per endpoint
│   ├── TESTING.md             # Test strategy and fixtures
│   ├── DEPLOYMENT.md          # Hosting, auth, Railway, Docker, backups
│   └── DECISIONS.md           # Design rationale for non-obvious choices
├── src/
│   ├── main.py                # Flask app entry point
│   ├── auth.py                # HTTP Basic auth + failed-login lockout
│   ├── routes/
│   │   └── api.py             # API blueprint (thin route handlers)
│   ├── agents/                # Goal planner, skills, optional AI help, rights review
│   ├── utils/
│   │   ├── search.py          # Song-source routing + chord transposition
│   │   ├── marp_generator.py  # Marp markdown generation (musician/audience)
│   │   ├── html_renderer.py   # Marp CLI subprocess + safety checks
│   │   ├── yaml_models.py     # SongYAML dataclasses and JSON schema
│   │   ├── compiler.py        # Multi-slide HTML deck assembler
│   │   ├── slide_storage.py   # Saves, lists, updates, deletes slides
│   │   └── ...
│   └── static/                # Frontend (HTML, CSS, JS)
│       ├── index.html
│       ├── brand/             # Logo suite: mark, lockup, slide stamp, favicons
│       ├── css/style.css
│       └── js/{app,slide_preview,song_editor,arrangement_editor,agent_panel}.js
├── data/                      # Local runtime data (ignored by Git)
│   ├── saved_slides/          # Per-slide YAML, Marp, HTML, JSON metadata
│   ├── runs/                  # Agent run records
│   └── exports/               # Rights review exports
└── tests/
    └── test_*.py              # Unit + integration tests
```

---

## ⚖️ Legal & Copyright Notice

For full legal terms (intended use, licensing responsibilities, redistribution, template-data caveats), see [`docs/USER_GUIDE.md` → Legal Considerations](docs/USER_GUIDE.md#legal-considerations).

---

## 🛠️ Development Notes

- **Password gate:** Set `BAND_DECK_PASSWORD` to enable HTTP Basic auth. The Docker entrypoint sets `BAND_DECK_REQUIRE_AUTH=1`, so the container stops at startup when the password is missing. Failed logins are limited in memory per IP (5 attempts in 5 minutes, then a 5-minute lockout).
- **General rate limiting:** Request rate limiting is disabled at the application layer. Add a shared limiter (for example, `Flask-Limiter` backed by Redis) before wider public traffic. Plan for one gunicorn worker because the login lockout lives in memory.
- **Signed-in users share one library:** Saved slides are local-disk based and shared by everyone who has the password. For separate user libraries, add accounts, per-user scoping, and database or object storage.
- **AI is optional and off by default:** Built-in steps work without AI. Set the AI environment variables in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md#ai-environment-variables) to enable assist mode.
- **Logging** defaults to `INFO`. Adjust `logging.basicConfig(level=...)` in the modules to suit your environment.
- **Marp CLI** must be installed for HTML rendering; if missing, the renderer falls back to a static HTML placeholder so the slide stays loadable.
- **README media:** Screenshots and the demo video/GIF live in `docs/assets/`. The demo uses a local copy of the app and sample saved slides.

---

## 💛 Support Band-Deck

If you run Band-Deck for others, it can cost money each month for hosting, a domain, and optional AI calls. The app shows a donation appeal that points to [https://ko-fi.com/jonting](https://ko-fi.com/jonting). No payment data goes through Band-Deck.

You can change or hide the appeal with environment variables:

| Variable | Required | Description |
| :------- | :------- | :---------- |
| `BAND_DECK_DONATE_URL` | No | `http(s)` link to your donation page. Default: `https://ko-fi.com/jonting`. Set an empty value or an invalid URL to hide the appeal. |
| `BAND_DECK_DONATE_LABEL` | No | Donation button text. Default: `Support Band-Deck`. |
| `BAND_DECK_COST_NOTE` | No | Short running-cost line shown under the appeal, for example `about $5 per month for hosting`. |

```bash
BAND_DECK_DONATE_URL="https://ko-fi.com/jonting" \
BAND_DECK_COST_NOTE='about $5 per month for hosting' \
uv run python src/main.py
```

When enabled, the appeal appears as a **Help keep Band-Deck online** card before the copyright notice and as a small **Support** link in the header. After a successful download or save, a small reminder toast shows the link without blocking the page. Set `BAND_DECK_DONATE_URL` to an empty value to hide the card, header link, and reminder. See [Donation Appeal](docs/DEPLOYMENT.md#donation-appeal-optional) for platform options and tips.

---

## 🙏 Acknowledgements

- Band-Deck pulls lyrics and chords from public chord and lyric sites on the internet. The main routing lives in `src/utils/search.py`, with per-source modules alongside it.
- HTML rendering powered by [Marp CLI](https://github.com/marp-team/marp-cli).
- Built with [Flask](https://flask.palletsprojects.com/).

---

> 💡 **Tip:** Debug mode is off by default. Set `FLASK_DEBUG=1` for auto-reload during development. For production, use gunicorn as shown in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).
