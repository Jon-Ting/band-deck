<img src="src/static/brand/band-deck-logo.svg" alt="Band-Deck" width="420">

# 🎶 Band-Deck

## What is Band-Deck?

Band-Deck turns a song name (and an optional artist and key) into a ready-to-project HTML / Marp slide deck with lyrics and chords. It pulls chords and lyrics from public sources, transposes to the key you ask for, and lays out clean, click-throughable slides — so you can focus on the music instead of the formatting. Save slides to a personal library as YAML / Marp markdown / HTML, batch them into a single clickable deck, and keep the music moving.

A Python Flask web application that creates musician-friendly slides with lyrics and chords for songs of any genre in one click. Search a song by name and (optionally) artist, transpose to any key, preview the rendered deck in the browser, edit live, and download YAML, Marp markdown, or rendered HTML — all optimised for projection during services, concerts, rehearsals, or lessons.

![Status](https://img.shields.io/badge/status-active-success.svg)
![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)
![Scope](https://img.shields.io/badge/scope-personal%20%26%20educational-blue.svg)

---

## ✨ Features

- 🔍 **Smart search** — Looks up songs by name and (optional) artist across supported public chord/lyric sources, with plans to broaden coverage across more genres
- 🎼 **Automatic chord transposition** — Request any key; chords are rewritten on the fly
- 📊 **Adaptive slide layout** — Content is auto-distributed across 2–4 columns with font size that fits the slide
- 👁️ **Live preview** — See how the slide will look before downloading
- 🌐 **HTML/Marp workflow** — Generates standalone Marp-driven HTML decks; preview in-browser, edit live, regenerate on blur
- 🎬 **Multiple slide styles** — Choose `musician` (chords, notes, navigation) or `audience` (centered lyrics with a guessed starting font size that fits the longest lyric line) style for each song
- 📝 **Song and arrangement editors** — Edit metadata, chords, and lyrics in the song editor. Edit arrangement order, repeats, and practice notes in the arrangement editor. The preview auto-updates after a 500 ms debounce
- 🔔 **Checks panel** — Live errors, slide overflow, and licensing reminders surface in one place; errors block saving and downloading
- 💾 **Slide library** — Save slides as real YAML, Marp, and HTML files; re-download, delete with confirmation, or select cards to compile
- 📦 **Batch compilation** — Select saved slides and compile them into a single HTML deck with a clickable index
- 🧹 **Cleanup** — One-click removal of temporary files
- ⚖️ **Unrestricted (for now)** — `/api/` endpoints have no per-client throttling; add `Flask-Limiter` or a reverse-proxy limiter before any public deployment

### Keyboard shortcuts (live preview)

| Key | Action |
| :-- | :----- |
| `→`, `Space`, `PageDown` | Next slide |
| `←`, `PageUp` | Previous slide |
| `F` | Toggle fullscreen |

---

## 🧰 Tech Stack

- **Backend:** [Flask](https://flask.palletsprojects.com/) (Python 3.10+)
- **HTML rendering:** [Marp CLI](https://github.com/marp-team/marp-cli) (Node.js)
- **HTML parsing:** [BeautifulSoup4](https://www.crummy.com/software/BeautifulSoup/)
- **HTTP:** [requests](https://requests.readthedocs.io/)
- **Data validation:** [jsonschema](https://python-jsonschema.readthedocs.io/) + custom completeness checks
- **Frontend:** Vanilla HTML / CSS / JavaScript (no build step)

> The Marp CLI handles the final HTML render step. Install it once with `npm install -g @marp-team/marp-cli`. The `/api/health` endpoint reports whether the CLI is available.

---

## 📋 Prerequisites

- **[uv](https://docs.astral.sh/uv/)** (manages Python, virtual environments, and dependencies — replaces `pip` + `venv` + `pyenv`)
  > Install uv once: `curl -LsSf https://astral.sh/uv/install.sh | sh` (or `pip install uv`, or `brew install uv`).
- **Node.js 18+** (Node 20 recommended) for the Marp CLI (used by the HTML rendering pipeline)
- A modern web browser

> The repository ships with sample song files in `data/saved_slides/` — these are templates you can use or replace. The `.python-version` file pins Python 3.10 so `uv` picks the right interpreter automatically.

---

## 🚀 Installation

### 1. Clone the repository

```bash
git clone <your-repo-url> Band-Deck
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

### Deploy to Railway (free plan)

The repository includes a `Dockerfile` (Python 3.10, Node 20, Marp CLI, gunicorn), `railway.json`, and `docker-entrypoint.sh`. Short version:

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
4. **Download** — Pick a format (HTML deck, Marp markdown, YAML source, PDF, or PPTX) and download the current version.
5. **Save slide** — Persist the slide locally for later use or batch compilation.
6. **Saved slides** — Browse cards (newest first), preview, re-download, or delete saved slides.
7. **Compile selected deck** — Tick saved slides and combine them into a single HTML deck with a clickable index page, in the order shown.
8. **Clean up temporary files** — Remove temp artifacts.

---

## 🔌 API Reference

All endpoints live under `/api/`. **No rate limiting is enforced** at the application layer; see Development Notes for production guidance.

| Method | Endpoint                              | Description                                                      |
| :----- | :------------------------------------ | :--------------------------------------------------------------- |
| GET    | `/api/search`                         | Search a song. Params: `song`, optional `artist`, optional `key` |
| GET    | `/api/health`                         | Reports Marp CLI availability + storage usage                    |
| GET    | `/api/support`                        | Donation appeal settings for the web UI                          |
| POST   | `/api/generate_yaml`                  | Build a typed SongYAML from raw search/scrape output             |
| POST   | `/api/preview`                        | Render an HTML preview deck from a SongYAML payload             |
| POST   | `/api/regenerate`                     | Re-render after edits to the SongYAML                            |
| POST   | `/api/validate`                       | Return validation errors, warnings, overflow, licensing notices  |
| POST   | `/api/save_slide`                     | Save one or more formats (yaml / marp / html / pdf)             |
| GET    | `/api/saved_slides`                   | List metadata for every saved slide                              |
| POST   | `/api/saved_slide/<id>` (PUT)         | Update a saved slide with new edited SongYAML data               |
| DELETE | `/api/saved_slide/<id>`               | Delete a saved slide                                             |
| GET    | `/api/saved_slide/<id>/preview`       | Return rendered HTML preview data for a saved slide              |
| GET    | `/api/saved_slide/<id>/download/<fmt>`| Download an already-saved slide in the requested format         |
| POST   | `/api/compile`                        | Combine multiple saved slides into a single HTML deck           |
| POST   | `/api/clear_temp_files`               | Remove non-format temporary files in `data/saved_slides/`         |

### Example: Search for a song

```bash
curl "http://localhost:5000/api/search?song=Goodness%20of%20God&artist=Bethel&key=G"
```

The response is a JSON object containing `title`, `artist`, `content` (raw sectioned lyrics/chords), `original_key`, and (if a target key was requested) `key`.

---

## 🗂️ Project Structure

```
Band-Deck/
├── pyproject.toml             # Packaging metadata & runtime dependencies (hatchling + uv)
├── uv.lock                    # Resolved dependency lockfile (committed for reproducibility)
├── .python-version            # Pins Python 3.10 for `uv`
├── README.md                  # ← you are here
├── docs/
│   ├── USER_GUIDE.md           # End-user guide for the deployed app
│   ├── DATA_MODEL.md           # SongYAML structure, on-disk format, metadata fields
│   ├── ARCHITECTURE.md         # Module responsibilities + data flow
│   ├── API.md                  # Request/response reference per endpoint
│   ├── TESTING.md              # Test strategy and fixtures
│   ├── DEPLOYMENT.md           # Operational notes (Marp CLI, health checks, ...)
│   ├── DECISIONS.md            # Design rationale for non-obvious choices
├── .gitignore
├── src/
│   ├── main.py                # Flask app entry point
│   ├── run_tests.py           # Test runner
│   ├── __init__.py
│   ├── routes/
│   │   └── api.py             # API blueprint (search, preview, save_slide, etc.)
│   ├── utils/
│   │   ├── search.py          # Song-source scraper + chord transposition
│   │   ├── marp_generator.py  # Marp markdown generation (musician/audience)
│   │   ├── html_renderer.py   # Marp CLI subprocess + safety checks
│   │   ├── yaml_models.py     # SongYAML dataclasses and JSON schema
│   │   ├── yaml_converter.py  # Search → SongYAML conversion
│   │   ├── compiler.py        # Multi-slide HTML deck assembler
│   │   ├── migration.py       # Backfill legacy slides with YAML/Marp/HTML
│   │   └── slide_storage.py   # Saves, lists, deletes slides (multi-format)
│   ├── static/                # Frontend (HTML, CSS, JS)
│   │   ├── index.html
│   │   ├── brand/             # Logo suite: mark, lockup, slide stamp, favicons
│   │   ├── css/style.css
│   │   └── js/{app,slide_preview,song_editor,arrangement_editor}.js
│   └── saved_slides/          # Per-slide .yaml + .marp.md + .html + .json metadata
└── tests/
    └── test_*.py              # Unit + integration tests (add new files here)
```

---

## ⚖️ Legal & Copyright Notice

For full legal terms (intended use, licensing responsibilities, redistribution, template-data caveats), see [`docs/USER_GUIDE.md` → Legal Considerations](docs/USER_GUIDE.md#legal-considerations).

---

## 🛠️ Development Notes

- **Rate limiting** is currently disabled. Add a proper external limiter (for example, `Flask-Limiter` backed by Redis) before any public deployment that needs request throttling.
- **Logging** defaults to `INFO`. Adjust `logging.basicConfig(level=...)` in the modules to suit your environment.
- **Slide storage** is local-disk based. For multi-user or production deployments, swap `src/utils/slide_storage.py` for a database-backed implementation.
- **Marp CLI** must be installed for HTML rendering; if missing the renderer falls back to a static HTML placeholder so the slide stays loadable.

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

- Band-Deck pulls lyrics and chords from any number of public chord/lyric sites on the internet; today a default scraper ships in `src/utils/search.py`.
- HTML rendering powered by [Marp CLI](https://github.com/marp-team/marp-cli).
- Built with [Flask](https://flask.palletsprojects.com/).

---

> 💡 **Tip:** Debug mode is off by default. Set `FLASK_DEBUG=1` for auto-reload during development. For production, use gunicorn as shown in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).
