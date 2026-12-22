# Chess Review Studio

> 🇬🇧 For English documentation, see [README.md](./README.md).

Chess.com Game Review benzeri, **hibrit mimarili** (Stockfish 19 + Deterministik Taktik Sınıflandırıcı + Gemini Koç API + Resimli A4 PDF Rapor Motoru) çift dilli (TR/EN) satranç maçı analiz aracı.

![Satranç Analiz Stüdyosu Ekran Görüntüsü](./docs/screenshot.webp)

## Mimari

- **Backend (`/backend`)**: Python FastAPI + `python-chess` + native **Stockfish 19** (`MultiPV=2`) + SQLite önbellek + **Gemini Interactions API** (`google-genai`, structured JSON output) + Google Chrome headless ile vektörel SVG → PDF üretimi.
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
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
# İsteğe bağlı: .env dosyasında GEMINI_API_KEY, GEMINI_THINKING_LEVEL ve DEFAULT_LANG=tr|en ayarlayın
.venv/bin/uvicorn app.main:app --reload --port 8000
```

### 3. Frontend Başlatma
```bash
cd frontend
npm install
npm run dev
```

Tarayıcıda `http://localhost:5173` adresini açın (veya kök dizinden tek komutla `./start.sh` çalıştırın).

## Özellikler

- **Chess.com API** ile kullanıcı adı üzerinden son maçları çekme
- **PGN** yapıştırma veya `.pgn` dosyası yükleme
- **Win% tabanlı sınıflandırma**: `!!` Mükemmel, `!` Harika, `★` En İyi, `✓` Çok İyi, `●` İyi, `B` Kitap, `?!` Küçük Hata, `?` Basit Hata, `✗` Kaçırılan, `??` Kritik Hata
- **3.865 pozisyonluk ECO Açılış Kitabı** (Lichess CC0)
- **Tıklanabilir Avantaj Grafiği (Eval Graph)** ve dikey **Eval Bar**
- **Tahta üzeri rozetler ve oklar** (hata oku + yeşil en iyi hamle oku)
- **Analizi İzle (Auto-play)** + "Kritik Anlarda Duraklat" + hız ayarı + Web Audio sesler + klavye kısayolları (`←`, `→`, `Space`, `F`)
- **"En İyi Devamı Göster"** ve **"Cezalandırmayı Göster"** animasyonlu PV oynatma
- **Gemini Koç** (`GEMINI_THINKING_LEVEL=low` varsayılan + `GEMINI_FALLBACK_MODEL=gemini-3.5-flash-lite` otomatik yedek) ile maç özeti, kritik hamle yorumları ve hamleye özel soru-cevap (API anahtarı yoksa otomatik kural tabanlı taktik motoruna düşer)
- **Kişiye Özel Resimli PDF Koç Raporu**: Hem Beyaz hem Siyah oyuncu için ayrı butonla vektörel SVG tahta diyagramları, faz bazlı performans tablosu, avantaj grafiği ve kişisel çalışma planı içeren A4 PDF indirme
- **SQLite Önbellek** ve geçmiş analizler penceresi
