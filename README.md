# Chess Review Studio

Chess.com Game Review benzeri, **hibrit mimarili** (Stockfish + Deterministik Taktik Sınıflandırıcı + Gemini Koç API) çift dilli (TR/EN) satranç maçı analiz aracı.

## Mimari

- **Backend (`/backend`)**: Python FastAPI + `python-chess` + Native **Stockfish** (`MultiPV=2`) + SQLite cache + **Gemini Interactions API** (`google-genai`, structured JSON output).
- **Frontend (`/frontend`)**: Vite + React + TypeScript + Tailwind CSS + `react-chessboard` + `chess.js`.
- **Çift Dilli (TR / EN)**: Varsayılan dil backend'deki `DEFAULT_LANG` (`tr` veya `en`) ayarından gelir ve `/api/config` üzerinden arayüze aktarılır. Kullanıcı üst bardan anlık dil değiştirebilir.

## Kurulum & Çalıştırma

### 1. Stockfish Kurulumu (macOS)
```bash
brew install stockfish
```

### 2. Backend Ayarları ve Başlatma
```bash
cd backend
cp .env.example .env
# İsteğe bağlı: .env dosyasında GEMINI_API_KEY ve DEFAULT_LANG=tr|en ayarlayın
.venv/bin/uvicorn app.main:app --reload --port 8000
```

### 3. Frontend Başlatma
```bash
cd frontend
npm run dev
```

Tarayıcıda `http://localhost:5173` adresini açın.

## Özellikler

- **Chess.com API** ile kullanıcı adı üzerinden son maçları çekme
- **PGN** yapıştırma veya `.pgn` dosyası yükleme
- **Win% tabanlı sınıflandırma**: `!!` Mükemmel (Brilliant), `!` Harika (Great), `★` En İyi (Best), `✓` Çok İyi (Excellent), `●` İyi (Good), `B` Kitap (Book), `?!` Küçük Hata (Inaccuracy), `?` Basit Hata (Mistake), `✗` Kaçırılan (Miss), `??` Kritik Hata (Blunder)
- **Tıklanabilir Avantaj Grafiği (Eval Graph)** ve dikey **Eval Bar**
- **Tahta üzeri rozetler ve oklar** (hata oku + yeşil en iyi hamle oku)
- **Analizi İzle (Auto-play)** + "Kritik Anlarda Duraklat" + hız ayarı + klavye kısayolları (`←`, `→`, `Space`, `F`)
- **"En İyi Devamı Göster"** ve **"Cezalandırmayı Göster"** animasyonlu PV oynatma
- **Gemini Koç** ile maç özeti, kritik hamle yorumları ve hamleye özel soru-cevap (API anahtarı yoksa otomatik kural tabanlı taktik motoruna düşer)
- **SQLite Önbellek** ve geçmiş analizler penceresi
