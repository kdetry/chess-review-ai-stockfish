# Chess Review Studio

> 🇹🇷 Türkçe dokümantasyon için [README.tr.md](./README.tr.md) dosyasına bakabilirsiniz.

A Chess.com-style **Game Review & Multi-Game Coaching Studio** built with a hybrid architecture: **Stockfish 19** for exact calculation, a deterministic **Win% & tactics classifier** for move labeling and missed forced mates, **Gemini Interactions API** for bilingual coaching commentary, and **illustrated A4 PDF coaching reports** with vector SVG chessboards.

---

## Screenshots

### 1. Chess.com Import & Multi-Game Selection (`hikaru`)
![Chess Review Studio Home & Game Selection](./docs/home.webp)

### 2. Single-Game Interactive Review (`hikaru`)
![Chess Review Studio Single-Game Review](./docs/review.webp)

### 3. Multi-Game Progress & Performance Dashboard (`hikaru`)
![Chess Review Studio Multi-Game Progress Report](./docs/batch-report.webp)

---

## Features

- **Chess.com API & PGN Import**: Fetch up to 50 recent games directly by Chess.com username (public API, no auth required), filter by time control (`All / Rapid / Blitz / Bullet`), paste PGN text, or upload a `.pgn` file.
- **Native Stockfish 19 Analysis (Time-Capped & Fast)**:
  - Evaluates every unique position once (`N + 1` evaluations instead of `2N`) with `MultiPV=2` and live Server-Sent Events (SSE) progress streaming
  - Default **Fast (`depth=12`, `0.28s` per-move cap)** plus **Balanced (`15`)**, **Deep (`18`)**, and **Batch Fast (`depth=10`, `0.14s` cap)** for rapid multi-game scans
  - Light opening evaluation for positions already in the ECO book
- **Win%-Based Move Classification, Accuracy & Missed Mate Tracking**:
  - `!!` Brilliant, `!` Great, `★` Best, `✓` Excellent, `●` Good, `B` Book, `?!` Inaccuracy, `?` Mistake, `✗` Miss, `??` Blunder
  - White & Black accuracy percentages, average centipawn loss, and estimated performance rating
  - **Missed Forced Mate Analysis**: Tracks every missed forced checkmate (`M#1`, `M#2`, `M#3`, ...) per player with clickable jump chips in the Summary panel, `Missed M#X` badges in the Coach Card, and dedicated banners in PDF reports
  - Built-in **3,865-position ECO Opening Book** (from Lichess CC0 `chess-openings`)
- **Interactive Game Review UI**:
  - Vertical **Eval Bar** (including forced mate `#N`) and clickable **Evaluation Graph**
  - On-board corner **classification badges**, played mistake arrows, and green best-move arrows
  - **Watch Review** auto-playback with *Pause on key moments*, playback speed selector, Web Audio move/blunder/brilliant sound effects, and keyboard shortcuts (`←`, `→`, `Space`, `F`)
  - Animated **"Show Best Line"** and **"Show Punishment"** PV playback right on the board
- **Multi-Game & Last-30 Progress Analysis**:
  - Checkbox-select **2–30 specific games** or run **Last 30 games** filtered by time control
  - Cached queue: already-analyzed games load instantly from SQLite (`0s`) while new games stream live progress with cancel support and cache-hit counter
  - Deterministic Python aggregation: chronological **accuracy trend & delta**, **White vs Black**, **time control**, **Opening / Middlegame / Endgame** phase stats, **opening scorecard**, **recurring tactical weakness profile**, **missed mate breakdown**, and the **8 most instructive moments** across the batch
  - Interactive **Batch Report Dashboard** where clicking any trend dot or key moment jumps straight into that game's interactive review
- **Gemini AI Coach (with Automatic Fallback)**:
  - Uses the official `google-genai` Interactions API with strict JSON structured output grounded **only** in verified Stockfish data and detected tactics
  - Configurable `GEMINI_MODEL` (`gemini-4-helium` default), `GEMINI_FALLBACK_MODEL` (`gemini-4-neon`), and `GEMINI_THINKING_LEVEL` (`low` default, `medium`, `high`, `xhigh`)
  - Fast timeout (`20s`), single-attempt retry, and graceful fallback to deterministic rule-based coaching if `GEMINI_API_KEY` is unset or unavailable
  - Interactive move-level Q&A directly inside the Coach Card
- **Illustrated A4 PDF Reports (Single-Game & Multi-Game)**:
  - Per-player coaching PDF buttons for **White** and **Black** on the single-game Summary panel
  - **Progress PDF Report** button on the Multi-Game dashboard (with accuracy trend SVG, opening/phase tables, 4-week study plan, and vector SVG board diagrams)
  - Cached in SQLite for instant re-downloads
- **Bilingual (EN / TR)**:
  - Default language is controlled by the backend via `DEFAULT_LANG` (`tr` or `en`) and exposed through `/api/config`
  - Instant runtime language switching from the top bar

---

## Architecture

```text
chess-review/
├── backend/                  # FastAPI + python-chess + Stockfish + Gemini + PDF engine
│   ├── app/
│   │   ├── config.py         # Environment config (DEFAULT_LANG, Stockfish, Gemini)
│   │   ├── engine.py         # Stockfish MultiPV=2 analysis pipeline with time caps
│   │   ├── classifier.py     # Win% curve, classification thresholds, accuracy
│   │   ├── tactics.py        # Fork, pin, hanging piece, sacrifice & missed mate detection
│   │   ├── openings.py       # ECO opening book lookup
│   │   ├── coach_text.py     # Bilingual rule-based fallback commentary
│   │   ├── gemini_coach.py   # Gemini Interactions API client with fallback & JSON schema
│   │   ├── report_svg.py     # Vector SVG chessboard & evaluation chart renderers
│   │   ├── report_content.py # Single-player phase stats & Gemini coaching report builder
│   │   ├── report_pdf.py     # A4 HTML+SVG template & headless Chrome PDF export
│   │   ├── batch_analyzer.py # Cached queued multi-game analysis runner (SSE)
│   │   ├── batch_aggregator.py # Deterministic multi-game stats, openings & tactics profile
│   │   ├── batch_report.py   # Gemini meta-coach, SVG trend chart & batch A4 PDF
│   │   ├── chesscom.py       # Chess.com Published Data API client
│   │   ├── cache.py          # SQLite cache for reviews, PDFs & batch progress reports
│   │   └── main.py           # FastAPI endpoints & SSE streaming
│   ├── data/openings.json    # 3,865 ECO opening positions
│   ├── requirements.txt
│   └── .env.example
├── frontend/                 # Vite + React + TypeScript + Tailwind CSS
│   └── src/
│       ├── components/       # Board, EvalBar, EvalGraph, CoachCard, SummaryPanel, BatchReportView
│       ├── api.ts            # REST + SSE client (single & batch)
│       ├── i18n.ts           # Bilingual (EN/TR) strings & classification styles
│       └── utils/sound.ts    # Web Audio API sound effects
├── docs/                     # Optimized WebP screenshots
└── start.sh                  # Starts both backend and frontend locally
```

---

## Prerequisites

- **Python 3.10+** (tested on Python 3.12)
- **Node.js 18+** & `npm`
- **Stockfish** binary
  - macOS: `brew install stockfish`
  - Ubuntu/Debian: `sudo apt install stockfish`
- **Google Chrome / Chromium** *(required only for PDF report export; auto-detected on macOS/Linux, or set `CHROME_PATH`)*
- **Gemini API Key** *(optional — required for AI coaching commentary; works fully in rule-based mode without a key)*

---

## Quick Start

### 1. Clone and set up Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `backend/.env` as needed:

```env
# Default UI & analysis language served by backend ("tr" or "en")
DEFAULT_LANG=en

# Optional: override Stockfish binary path (auto-detected if on PATH or Homebrew)
STOCKFISH_PATH=

# Default Stockfish depth (8-22). 12 = Fast (with per-move time caps to prevent stalls)
DEFAULT_DEPTH=12
STOCKFISH_THREADS=2
STOCKFISH_HASH_MB=128

# Gemini API (optional)
GEMINI_API_KEY=your_api_key_here
GEMINI_MODEL=gemini-4-helium
# Automatic fallback if primary model returns 503/429 or times out
GEMINI_FALLBACK_MODEL=gemini-4-neon
# Thinking level: low | medium | high | xhigh
GEMINI_THINKING_LEVEL=low
```

### 2. Install Frontend dependencies

```bash
cd ../frontend
npm install
```

### 3. Run both servers

From the project root:

```bash
./start.sh
```

Or run them separately:

```bash
# Terminal 1 (Backend)
cd backend && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

# Terminal 2 (Frontend)
cd frontend && npm run dev
```

Open **http://localhost:5173** in your browser (API docs available at **http://localhost:8000/docs**).

---

## Key API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/config` | Returns backend defaults (`default_lang`, Stockfish status, Gemini model & level) |
| `GET` | `/api/chesscom/{username}/games` | Fetches up to 50 recent standard chess games from Chess.com PubAPI |
| `POST` | `/api/analyze` | Runs full Stockfish + classifier (+ optional Gemini) analysis |
| `POST` | `/api/analyze/stream` | Same analysis with live SSE progress updates |
| `POST` | `/api/coach/explain` | Generates a deeper Gemini explanation or answers a question for a specific ply |
| `POST` | `/api/report/pdf` | Generates (or serves cached) illustrated A4 coaching PDF for `white` or `black` |
| `GET` | `/api/report/html` | Serves cached HTML preview of a generated player report |
| `POST` | `/api/batch/analyze/stream` | Runs cached multi-game Stockfish scan, aggregation, and Gemini meta-coach (SSE) |
| `POST` | `/api/batch/report/pdf` | Generates (or serves cached) multi-game progress PDF report |
| `GET` | `/api/batch/history` | Lists recently generated batch progress reports |
| `GET` | `/api/batch/{batch_id}` | Loads a cached `BatchReport` |
| `GET` | `/api/history` | Lists recently analyzed single games from SQLite cache |
| `GET` | `/api/reviews/{game_id}` | Loads a cached full `GameReview` |

---

## License

Opening book data (`backend/data/openings.json`) is derived from [Lichess `chess-openings`](https://github.com/lichess-org/chess-openings) (CC0).
