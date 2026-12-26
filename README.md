# Chess Review Studio

> 🇹🇷 Türkçe dokümantasyon için [README.tr.md](./README.tr.md) dosyasına bakabilirsiniz.

A Chess.com-style **Game Review & Personal Coaching Studio** built with a hybrid architecture: **Stockfish 19** for exact calculation, a deterministic **Win% & tactics classifier** for move labeling, **Gemini Interactions API** for bilingual coaching commentary, and **illustrated A4 PDF coaching reports** with vector SVG chessboards.

![Chess Review Studio Screenshot](./docs/screenshot.webp)

---

## Features

- **Chess.com API & PGN Import**: Fetch recent games directly by Chess.com username (public API, no auth required), paste PGN text, or upload a `.pgn` file.
- **Native Stockfish 19 Analysis**: Evaluates every unique position once (`N + 1` evaluations instead of `2N`) with `MultiPV=2` and live Server-Sent Events (SSE) progress streaming.
- **Win%-Based Move Classification & Accuracy**:
  - `!!` Brilliant, `!` Great, `★` Best, `✓` Excellent, `●` Good, `B` Book, `?!` Inaccuracy, `?` Mistake, `✗` Miss, `??` Blunder
  - White & Black accuracy percentages, average centipawn loss, and estimated performance rating
  - Built-in **3,865-position ECO Opening Book** (from Lichess CC0 `chess-openings`)
- **Interactive Game Review UI**:
  - Vertical **Eval Bar** (including forced mate `#N`) and clickable **Evaluation Graph**
  - On-board corner **classification badges**, played mistake arrows, and green best-move arrows
  - **Watch Review** auto-playback with *Pause on key moments*, playback speed selector, Web Audio move/blunder/brilliant sound effects, and keyboard shortcuts (`←`, `→`, `Space`, `F`)
  - Animated **"Show Best Line"** and **"Show Punishment"** PV playback right on the board
- **Gemini AI Coach (with Automatic Fallback)**:
  - Uses the official `google-genai` Interactions API with strict JSON structured output grounded **only** in verified Stockfish data and detected tactics (fork, pin, hanging piece, mate, sacrifice, material loss)
  - Supports configurable `GEMINI_THINKING_LEVEL` (`low` default, `medium`, `high`, `xhigh`)
  - Fast timeout, single-attempt retry, and automatic `GEMINI_FALLBACK_MODEL` (`gemini-4-neon`) fallback on `503`/`429`
  - Gracefully falls back to deterministic rule-based coaching if `GEMINI_API_KEY` is not set
  - Interactive move-level Q&A directly inside the Coach Card
- **Illustrated Personal Coaching PDF Reports (per player)**:
  - Dedicated buttons for both White and Black players on the Summary panel
  - Generates a print-ready A4 PDF via headless Chrome containing:
    - Player KPIs (Accuracy, Game Rating, Avg CP Loss, Opening)
    - Evaluation graph with player-specific key moment markers
    - Phase-by-phase breakdown (**Opening / Middlegame / Endgame**)
    - Personalized strengths, areas to improve, and 4-step action plan
    - Up to 8 crisp vector SVG board diagrams (`python-chess`) oriented from the player's perspective with arrows, highlights, and corner badges
  - Cached in SQLite by `(game_id, side, lang)` for instant re-downloads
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
│   │   ├── engine.py         # Stockfish MultiPV=2 analysis pipeline
│   │   ├── classifier.py     # Win% curve, classification thresholds, accuracy
│   │   ├── tactics.py        # Deterministic fork, pin, hanging piece & sacrifice detection
│   │   ├── openings.py       # ECO opening book lookup
│   │   ├── coach_text.py     # Bilingual rule-based fallback commentary
│   │   ├── gemini_coach.py   # Gemini Interactions API client with fallback & JSON schema
│   │   ├── report_svg.py     # Vector SVG chessboard & evaluation chart renderers
│   │   ├── report_content.py # Phase stats & personalized Gemini coaching report builder
│   │   ├── report_pdf.py     # A4 HTML+SVG template & headless Chrome PDF export
│   │   ├── chesscom.py       # Chess.com Published Data API client
│   │   ├── cache.py          # SQLite cache for reviews and generated PDF reports
│   │   └── main.py           # FastAPI endpoints & SSE streaming
│   ├── data/openings.json    # 3,865 ECO opening positions
│   ├── requirements.txt
│   └── .env.example
├── frontend/                 # Vite + React + TypeScript + Tailwind CSS
│   └── src/
│       ├── components/       # Board, EvalBar, EvalGraph, CoachCard, SummaryPanel, Controls
│       ├── api.ts            # REST + SSE client
│       ├── i18n.ts           # Bilingual (EN/TR) strings & classification styles
│       └── utils/sound.ts    # Web Audio API sound effects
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
| `GET` | `/api/chesscom/{username}/games` | Fetches recent standard chess games from Chess.com PubAPI |
| `POST` | `/api/analyze` | Runs full Stockfish + classifier (+ optional Gemini) analysis |
| `POST` | `/api/analyze/stream` | Same analysis with live SSE progress updates |
| `POST` | `/api/coach/explain` | Generates a deeper Gemini explanation or answers a question for a specific ply |
| `POST` | `/api/report/pdf` | Generates (or serves cached) illustrated A4 coaching PDF for `white` or `black` |
| `GET` | `/api/report/html` | Serves cached HTML preview of a generated player report |
| `GET` | `/api/history` | Lists recently analyzed games from SQLite cache |
| `GET` | `/api/reviews/{game_id}` | Loads a cached full `GameReview` |

---

## License

Opening book data (`backend/data/openings.json`) is derived from [Lichess `chess-openings`](https://github.com/lichess-org/chess-openings) (CC0).
