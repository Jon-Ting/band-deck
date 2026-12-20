<p align="center">
  <img src="src/static/brand/band-deck-logo.svg" alt="Band-Deck" width="420">
</p>

# 🎶 Band-Deck

<p align="center"><strong>Turn a song name into a ready-to-project lyric and chord deck.</strong><br>
Search public chord and lyric sources, transpose to your key, edit the slides, and project them — without the slide layout work.</p>

<p align="center">
  <a href="#-request-access"><strong>🔐 Request hosted access</strong></a> ·
  <a href="#-see-it-in-action">Watch the 20-second demo</a> ·
  <a href="#-quick-start">Run it locally</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/status-active-success.svg" alt="Status">
  <img src="https://img.shields.io/badge/python-3.11%2B-blue.svg" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/hosted%20access-by%20request-4f46e5.svg" alt="Hosted access by request">
  <img src="https://img.shields.io/badge/license-MIT-green.svg" alt="MIT license">
</p>

Band-Deck is a Flask web app for musicians, bands, teachers, and anyone who works with lyrics and chords. Give it a song name, and it finds chords and lyrics from public sources, transposes to the key you need, and lays them out on clean slides. Use the live preview and editors to get every slide right, then download HTML, Marp Markdown, YAML, PDF, or PowerPoint. Save songs to the shared library and compile a setlist into one clickable deck.

---

## 👀 See it in action

[![Animated tour of Band-Deck](docs/assets/band-deck-demo.gif)](docs/assets/band-deck-demo.mp4)

*20-second tour (no sound): search for a song, preview the chords, switch to the audience view, and open a saved slide. Click the animation or [watch the MP4](docs/assets/band-deck-demo.mp4).*

[![Band-Deck live chord preview with checks and export options](docs/assets/band-deck-preview.png)](docs/assets/band-deck-preview.png)

*Live chord preview, checks, and export options.*

| Edit song details and arrangement | Switch to a clean audience lyric view |
| :--: | :--: |
| [![Band-Deck song and arrangement editors](docs/assets/band-deck-editor.png)](docs/assets/band-deck-editor.png) | [![Band-Deck audience lyric view](docs/assets/band-deck-audience.png)](docs/assets/band-deck-audience.png) |

---

## 🔐 Request access

The Band-Deck public instance is **password-protected and invitation-only**. There is no public sign-up.

**Interested in using it?** [Email me at jonting97@gmail.com](https://mail.google.com/mail/?view=cm&fs=1&to=jonting97@gmail.com&su=Band-Deck%20access%20request&body=Hi%20Jonathan%2C%0A%0AI%27d%20like%20access%20to%20the%20hosted%20Band-Deck%20app.%0A%0AHow%20I%20plan%20to%20use%20it%3A%20) with a short note about how you plan to use Band-Deck — your band, group, rehearsals, or lessons. I will reply with the link and login details. When you open the link, your browser will ask for that username and password.

- **One shared library.** Everyone who logs in sees the same saved slides. Please do not save private or sensitive material.
- **Small on purpose.** Access is limited so hosting stays affordable and the song sources are not overused. I may not be able to accept every request.
- **Free to try.** You do not need to pay. Donations are optional and help keep the hosted app online.
- **Want your own copy?** Band-Deck is MIT-licensed. [Run it locally](#-quick-start) or deploy your own password-protected instance with the [deployment guide](docs/DEPLOYMENT.md).

---

## ✨ Features

- 🔍 **Multi-source song search** — Finds songs by title, optional artist, and optional key across public chord and lyric sources, including publisher pages, community chord sites, and traditional song archives. See [Data Sources](docs/USER_GUIDE.md#data-sources) for the full list.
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

See the [User Guide](docs/USER_GUIDE.md) for all features, keyboard shortcuts, and step-by-step instructions.

---

## 🚀 Quick start

### Prerequisites

- **[uv](https://docs.astral.sh/uv/)** (manages Python, virtual environments, and dependencies)
  > Install uv once: `curl -LsSf https://astral.sh/uv/install.sh | sh` (or `pip install uv`, or `brew install uv`).
- **Node.js 18+** (Node 20 recommended) for the [Marp CLI](https://github.com/marp-team/marp-cli), which renders HTML, PDF, and PPTX
- A modern web browser

### Install and run

```bash
git clone https://github.com/Jon-Ting/band-deck.git Band-Deck
cd Band-Deck
uv sync                                   # install Python dependencies
npm install -g @marp-team/marp-cli        # install HTML renderer
uv run python src/main.py                 # start on http://localhost:5000
```

Open **http://localhost:5000** in your browser. Password protection is off locally by default. To try the password gate, set a password before starting:

```bash
BAND_DECK_PASSWORD='choose-a-strong-password' uv run python src/main.py
```

Log in with username `band` (or your `BAND_DECK_USERNAME`) and that password.

> **Tech stack:** Flask (Python 3.11+), Marp CLI (Node.js), BeautifulSoup4, requests, jsonschema, and vanilla HTML/CSS/JS with no build step. For tests, linting, and development setup, see [CONTRIBUTING.md](CONTRIBUTING.md). To deploy with Docker or Railway, see [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

---

## 📚 Documentation

| Document | What it covers |
| :------- | :------------- |
| [User Guide](docs/USER_GUIDE.md) | How to use the app, shortcuts, data sources, legal notes |
| [API Reference](docs/API.md) | Endpoints and request/response details |
| [Deployment Guide](docs/DEPLOYMENT.md) | Local setup, environment variables, Docker, Railway, auth, donation appeal |
| [Architecture](docs/ARCHITECTURE.md) | Modules and data flow |
| [Data Model](docs/DATA_MODEL.md) | SongYAML structure and metadata fields |
| [Testing Guide](docs/TESTING.md) | Test strategy and fixtures |
| [Contributing](CONTRIBUTING.md) | Setup, code style, tests, adding sources |
| [Decisions](docs/DECISIONS.md) | Design rationale for non-obvious choices |

---

## 💛 Support Band-Deck

If you run Band-Deck for others, it can cost money each month for hosting, a domain, and optional AI calls. The app shows an optional donation appeal that points to [https://ko-fi.com/jonting](https://ko-fi.com/jonting) by default. No payment data goes through Band-Deck. You can change or hide the appeal with environment variables; see [Donation Appeal](docs/DEPLOYMENT.md#donation-appeal-optional) for the settings and options.

---

## 📄 License & credits

Band-Deck is released under the [MIT license](LICENSE). For intended use and licensing responsibilities, see [Legal Considerations](docs/USER_GUIDE.md#legal-considerations).

- Lyrics and chords come from public chord and lyric sites on the internet. Search routing lives in `src/utils/search.py`.
- HTML rendering powered by [Marp CLI](https://github.com/marp-team/marp-cli).
- Built with [Flask](https://flask.palletsprojects.com/).
