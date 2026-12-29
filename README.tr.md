# Chess Review Studio

> 🇬🇧 For English documentation, see [README.md](./README.md).

Chess.com Game Review benzeri, **hibrit mimarili** (Stockfish 19 + Deterministik Taktik & Kaçan Mat Sınıflandırıcı + Gemini Koç API + Çoklu Maç Gelişim Raporu + Resimli A4 PDF Motoru) çift dilli (TR/EN) satranç maçı analiz aracı.

## Ekran Görüntüleri

### 1. Chess.com İçe Aktarma & Çoklu Maç Seçimi (`hikaru`)
![Satranç Analiz Stüdyosu Ana Ekran](./docs/home.webp)

### 2. Tekil Maç İnteraktif Analiz Ekranı (`hikaru`)
![Satranç Analiz Stüdyosu Ana Rapor Ekranı](./docs/review.webp)

### 3. Çoklu Maç Gelişim & Performans Raporu (`hikaru`)
![Satranç Analiz Stüdyosu Çoklu Maç Raporu](./docs/batch-report.webp)

## Mimari

- **Backend (`/backend`)**: Python FastAPI + `python-chess` + native **Stockfish 19** (`MultiPV=2`, hamle başı süre tavanlı) + SQLite önbellek + **Gemini Interactions API** (`google-genai`, structured JSON output) + Google Chrome headless ile vektörel SVG → PDF üretimi.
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

- **Chess.com API & PGN**: Kullanıcı adıyla son 50 maçı çekme, zaman kontrolü filtresi (`Tümü / Rapid / Blitz / Bullet`), PGN yapıştırma veya `.pgn` dosyası yükleme
- **Hızlı & Takılmayan Stockfish 19 Analizi**: Varsayılan **Hızlı (`depth=12`, `0.28s` tavan)**, `Dengeli (15)`, `Derin (18)` ve çoklu tarama için **Toplu Hızlı (`depth=10`, `0.14s` tavan)**; açılış kitabındaki pozisyonlar için hafif hızlı değerlendirme
- **Win% Tabanlı Sınıflandırma & Kaçırılan Mat Analizi**:
  - `!!` Mükemmel, `!` Harika, `★` En İyi, `✓` Çok İyi, `●` İyi, `B` Kitap, `?!` Küçük Hata, `?` Basit Hata, `✗` Kaçırılan, `??` Kritik Hata
  - Her iki oyuncu için **kaçırılan zorunlu matların** (`M#1`, `M#2`, `M#3`...) özeti, tıklanabilir atlama chipleri, koç kartında `M#X Kaçırıldı` rozeti ve PDF raporunda uyarı şeridi
- **3.865 pozisyonluk ECO Açılış Kitabı** (Lichess CC0)
- **Tıklanabilir Avantaj Grafiği (Eval Graph)**, dikey **Eval Bar**, köşe rozetleri, hata/en iyi hamle okları ve `mistake`/`blunder` anlarında **mor kesikli rakip cevap oku**
- **Analizi İzle (Auto-play)** + "Kritik Anlarda Duraklat" + hız ayarı + Web Audio sesler + klavye kısayolları (`←`, `→`, `Space`, `F`)
- **"En İyi Devamı Göster"** ve **"Cezalandırmayı Göster"** animasyonlu PV oynatma
- **Çoklu Maç & Son 30 Maç Gelişim Raporu**:
  - Checkbox ile **2–30 maç seçme** veya aktif filtreye göre **Son 30 maçı** tek tıkla tarama
  - SQLite önbelleği sayesinde daha önce analiz edilmiş maçlar anında (`0 sn`) gelir; canlı ilerleme ve iptal desteği
  - **Medyan & Ortalama Doğruluk Trendi** (noktaya tıklayınca o maç açılır; hover'da rakip Elo, sonuç, doğruluk ve `??` sayısı)
  - **Dinamik Zaman Yönetimi & Dürtüsel Hata Analizi** (`[%clk]` ve `TimeControl` verisiyle oyun hızına göre uyarlanan zaman sıkışması ve dürtüsel hata eşikleri, `increment` desteği ve ortalama hamle süresi)
  - **Kazanç Dönüştürme (`+3.0`), Direnç (`-3.0`), İlk Kritik Hata Ortalaması & Sonlanma Dağılımı** (`Mat / Terk / Süre / Berabere`)
  - **Renk Bazlı & Faz Bazlı Performans** (`<50` hamle olan fazlarda **`Düşük örneklem`** uyarısı; otomatik yorumlarda hariç tutulur)
  - **Renk Ayrım Kareli Açılış Karnesi**, tekrar eden taktik hata profili, kaçırılan mat dağılımı, **Win% kaybı ağırlıklı en öğretici 8 kırılma anı** (saat & oyun fazı rozetli) ve 4 haftalık kişisel çalışma programı
  - **Detaylı Analiz Edilen Maçlar Listesi (UI & PDF 3 sütunlu grid)**: Her kartta **oynanan renk**, **toplam hamle sayısı**, **`WIN/LOSS/DRAW`**, **bitiş materyal puan farkı (`+/- puan`)**, **ECO + açılış adı**, doğruluk `%`, `??` sayısı, tarih ve zaman kontrolü *(eski önbellek raporları otomatik doldurulur)*
- **Gemini Koç** (`GEMINI_MODEL=gemini-4-helium`, `GEMINI_FALLBACK_MODEL=gemini-4-neon`, `GEMINI_THINKING_LEVEL=low` varsayılan) ile maç özeti, kritik hamle yorumları ve hamleye özel soru-cevap (API anahtarı yoksa otomatik kural tabanlı taktik motoruna düşer)
- **Kişiye Özel Resimli PDF Raporları**:
  - Tekil maçta Beyaz/Siyah için ayrı koç PDF'i (saat & oyun fazı bağlamı ve kesikli rakip cevap oklarıyla)
  - Çoklu maçta vurgulu `✦ GEMINI` genel değerlendirme rozeti, ortalama/medyan trend grafiği, zaman yönetimi, dönüştürme/direnç, renk ayrımlı açılış karnesi, 4 haftalık plan, vektörel SVG tahta diyagramları ve son sayfada **Analiz Edilen Maçlar** grid'i
  - Yeniden analizde eski PDF'leri otomatik geçersiz kılan sürümlü SQLite PDF önbelleği
- **SQLite Önbellek** ve geçmiş penceresinde **Tekil Maçlar / Gelişim Raporları** sekmeleri
