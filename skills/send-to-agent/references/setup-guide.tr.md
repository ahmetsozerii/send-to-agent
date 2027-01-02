# Mobil ve Bilgisayar Kurulum Rehberi (v1.9)

## 0. Sistem Gereksinimleri

Tüm kaynak kodlar, sabitlenmiş bağımlılık kilit dosyaları, yapılandırma şablonları ve kurulum betikleri bu paketin içinde yerel olarak yer alır (`./mcp-server` ve `./worker`) — **uzaktan klonlama veya uzaktan kod indirme yapılmaz**.

- **Lokal MCP kurulumu için zorunlu (Sadece sohbete link yapıştırmada Cloudflare gerekmez):**
  - **Python `>= 3.11`** ve **`uv`**
  - Paket içindeki yerel `./mcp-server` klasörü (uzaktan depo indirme gerekmez)
- **Yalnızca telefondan 7/24 gönderim için gerekli (isteğe bağlı, açık onaylı):**
  - **Cloudflare hesabı (ücretsiz katman)** — kendi hesabına izole Worker (`send-to-agent-inbox`) + D1 veritabanı (`send-to-agent-db`) kurulur
  - **Node.js `^22.19.0 || ^24.11.0 || >=26.0.0`** ve `npm` / `npx` (yerel `./worker` klasörüyle Cloudflare `cf` CLI için gereklidir)
- **İsteğe bağlı — `.mp4` videosunu doğrudan izleyemeyen ajanlar için (Codex, Claude Code, Cursor):**
  - **`ffmpeg` ve `ffprobe`** (`PATH` üzerinde) — `.jpg` kilit kare çıkarımı (`extract_keyframes=True`, varsayılan `False`) ve `yt-dlp` video/ses birleştirme için
  - **`faster-whisper`** (`uv sync --frozen --no-dev --extra transcribe`) — lokal `$0` ses→metin transkripsiyonu için opsiyonel ek paket (`transcribe_audio=True`, varsayılan `False`; ilk çalıştırmada yerel model indirir)

---

## 1. Paket İçindeki Yerel Kurulum Betiğini Çalıştır (Bilgisayarda)

Çıkardığın paket kök klasöründen yerel kurulum betiğini doğrudan çalıştır:

**Windows (PowerShell):**
```powershell
.\scripts\install.ps1
# Opsiyonel 7/24 telefon gelen kutusu için -DeployCloudflare ekle:
.\scripts\install.ps1 -DeployCloudflare
```

**macOS / Linux:**
```bash
bash ./scripts/install.sh
# Opsiyonel 7/24 telefon gelen kutusu için --deploy-cloudflare ekle:
bash ./scripts/install.sh --deploy-cloudflare
```

Kurulum sihirbazı otomatik olarak:
1. En başta **Türkçe / English** dilini seçtirir,
2. **`uv`** sürümünü (Cloudflare seçersen ayrıca **Node.js `22.19+` / `24.11+`**) kontrol eder,
3. Paket içindeki yerel `./mcp-server` ve `./worker` klasörlerini doğrudan kullanır (uzaktan klonlama veya uzaktan kod indirme yapmaz),
4. Sabitlenmiş Python bağımlılıklarını hızlıca kurar (`uv sync --frozen --no-dev`, seçtiğin ajana göre isteğe bağlı `$0` lokal Whisper ile),
5. Açık onay verirsen (`[e/H]` veya `-DeployCloudflare` / `--deploy-cloudflare`) kişisel Cloudflare Worker + D1 veritabanını deploy edip **Worker URL'sini otomatik algılar**,
6. Sana özel **terminal QR kodunu**, **Tek Tık Android PWA Kurulum Linkini** ve seçtiğin ajana ait MCP yapılandırma bloğunu ekrana yazar.

Sihirbazı daha sonra tekrar çalıştırmak istersen paket kökünden:
```powershell
cd .\mcp-server
uv run send-to-agent setup --deploy --lang tr
```
*(macOS / Linux: `cd ./mcp-server` ardından `uv run send-to-agent setup --deploy --lang tr`.)*

---

## 2. Android Kurulumu — Yöntem A: Dahili PWA (Önerilen — Ekstra Uygulama Yok!)

Play Store'dan uygulama indirmen, APK kurman veya JSON dosyası aktarman **gerekmez**! Kişisel Cloudflare Worker'ın içinde tam bir **PWA + Android Web Share Target** hazırdır:

1. `uv run send-to-agent qr` komutunun ekrana bastığı terminal QR kodunu telefonunla okut (veya kurulum sihirbazının yazdığı sana özel kurulum linkini aç):
   `https://send-to-agent-inbox.<senin-subdomain>.workers.dev/#token=<SENIN_TOKENIN>`
   *(Linkteki `#token=...` kısmı hiçbir sunucuya gitmez; sayfa açıldığı anda telefonun kendi tarayıcısına kaydedilir ve adres çubuğundan anında silinir.)*
2. Bu linki **Android Chrome** ile aç.
3. Üstteki yeşil **"Install App"** butonuna (veya Chrome menü **`⋮` → Ana Ekrana Ekle / Uygulamayı Yükle**) dokun.
4. Bitti! Artık kendi logonla **"Ajanına Yolla"** doğrudan Android'in **Paylaş** menüsünde uygulama gibi görünecek!

### Instagram, YouTube, TikTok, X, LinkedIn, Threads, Reddit, GitHub veya Makalelerden Nasıl Gönderilir?
1. İçerikte **Paylaş (✈) → Paylaşım / Diğer → Ajanına Yolla**'ya dokun.
2. Hedef ajanı seç (**Tüm Ajanlar / Antigravity / Codex / Claude Code / Cursor**), istersen kısa not veya koleksiyon ekle ve **Ajanına Yolla**'ya bas.
3. *(Hızlı mod ipucu)* Ana panelden **"1-Tap Auto-Send"** seçeneğini açarsan, Paylaş → **Ajanına Yolla** dediğin saniye ekstra dokunuş olmadan otomatik gönderir!

> **Güvenlik Uyarısı:** `#token=...` içeren kurulum linkini ve `.env` dosyanı kesinlikle başkalarıyla paylaşma veya herkese açık ortamlara yükleme.

---

## 3. Android Kurulumu — Yöntem B: HTTP Shortcuts (Alternatif)

Paylaşım ekranı açılmadan arka planda kısa bildirimle göndermeyi tercih edersen açık kaynak **HTTP Shortcuts** uygulamasını da kullanabilirsin:
- **Google Play Store:** https://play.google.com/store/apps/details?id=ch.rmy.android.http_shortcuts
- **F-Droid (Açık Kaynak):** https://f-droid.org/packages/ch.rmy.android.http_shortcuts/

1. Kurulumda oluşan `ajanina-yolla-android.json` dosyasını telefonuna at.
2. **HTTP Shortcuts** → **`☰` Menü → İçe / Dışa Aktar → Dosyadan İçe Aktar** → `ajanina-yolla-android.json` dosyasını seç.
   *(Her ajan için ayrı kısayol üretmek istersen `./mcp-server` veya `.\mcp-server` içinden `uv run send-to-agent export-android --lang tr --mode separate` çalıştır.)*

---

## 4. iOS (iPhone / iPad) — Manuel Apple Kestirmeler Kurulumu

iOS Safari henüz Android'deki PWA `share_target` özelliğini desteklemediği için iPhone/iPad'de Apple'ın yerleşik **Kestirmeler (Shortcuts)** uygulaması manuel olarak kurulur:
- **App Store:** https://apps.apple.com/app/shortcuts/id915249334

1. **Kestirmeler** uygulamasını aç → **`+`** → adını **`Ajanına Yolla`** yap.
2. Bilgi `(i)` butonundan **"Paylaşım Sayfasında Göster"** seçeneğini aç (**URL'ler** ve **Metin** açık olsun).
3. Şu adımları sırayla ekle:
   - **URL İçeriğini Al (Get Contents of URL):**
     - **URL:** `https://send-to-agent-inbox.<senin-subdomain>.workers.dev/inbox?source=ios&agent=all&intent=apply`
     - **Yöntem:** `POST`
     - **Başlıklar:**
       - `Authorization`: `Bearer <SENIN_SEND_TO_AGENT_INBOX_TOKEN>`
       - `Content-Type`: `text/plain`
     - **İstek Gövdesi:** `Dosya` / düz metin → **Kestirme Girişi** (*Shortcut Input*)
   - **Bildirim Göster:** `Ajanına yollandı!`

---

## 5. İsteğe Bağlı Lokal Transkript & Keyframe (Codex, Claude Code, Cursor)

1. **Kilit Kareler (`ffmpeg` + `ffprobe`):**
   - Windows: `winget install Gyan.FFmpeg` • macOS: `brew install ffmpeg` • Linux: `sudo apt install ffmpeg`
2. **Ses Transkripti (`faster-whisper`):**
   ```powershell
   cd .\mcp-server
   uv sync --frozen --no-dev --extra transcribe
   ```
   *(macOS / Linux: `cd ./mcp-server` ardından `uv sync --frozen --no-dev --extra transcribe`.)*
   - Bilgisayarında CPU üzerinde `$0` maliyetle çalışır; ilk çalıştırmada seçili Whisper modeli (`small`) yerel önbelleğe indirilir.

---

## 6. v1.9 Yaşam Döngüsü Komutları (Yerel Betikler & CLI)

Tüm güncelleme, temizleme, kaldırma ve günlük yardımcı komutlar yalnızca paket içindeki yerel betiklerle ve `./mcp-server` CLI üzerinden çalışır (uzaktan indirme yapmaz):

### Veri Korumalı Güncelleme (Upgrade)
`knowledge.db` (+ WAL dosyaları) ve `.env` için `~/.send-to-agent/backups/` altında otomatik yedek alır, eski tüm videoları ve notları korur, SQLite şemasını günceller ve algılanan ajanlardaki `SKILL.md` dosyalarını yeniler:
- **macOS / Linux:** `bash ./scripts/upgrade.sh` *(kişisel Worker'ı da D1 verisini koruyarak güncellemek için `--deploy-cloudflare` ekle)*
- **Windows (PowerShell):** `.\scripts\upgrade.ps1` *(kişisel Worker'ı da D1 verisini koruyarak güncellemek için `-DeployCloudflare` ekle)*
- **Lokal CLI:**
  ```bash
  cd ./mcp-server
  uv run send-to-agent upgrade
  # Opsiyonel: uv run send-to-agent upgrade --source-dir <PAKET_KLASORU> --deploy-cloudflare
  ```

### Tüm Videoları Sil & Belleği / Diski Temizle
- **Lokal CLI (önce önizleme):**
  ```bash
  cd ./mcp-server
  uv run send-to-agent clean --dry-run                 # Silinecek dosya sayısını ve MB'ı önizle
  uv run send-to-agent clean --yes                     # Tüm .mp4/.jpg medya dosyalarını sil (notlar korunur)
  uv run send-to-agent clean --all --cloud --yes       # SQLite DB'yi sıfırla (VACUUM) + bulut kutusunu temizle
  ```
- **MCP aracı ile:** Önce `purge_all_videos(delete_records=False, include_cloud=False, dry_run=True)` ile önizle; kullanıcı onayından sonra `purge_all_videos(delete_records=False, include_cloud=False, dry_run=False)` ile uygula (gerekirse `delete_records=True` ve/veya `include_cloud=True` ekle).
- **Web Dashboard:** Kişisel bulut gelen kutusunu sıfırlamak için **Clear Inbox / Tümünü Temizle** butonuna tıklayıp onayla.

### Tek Tıkla Tam Kaldırma (Full Uninstall)
Tüm ajan `SKILL.md` klasörlerini kaldırır, algılanan MCP yapılandırmalarından **yalnızca** `"send-to-agent"` girdisini temizler (`.bak` yedeği alarak), `~/.send-to-agent` klasörünü siler ve açık onay verirsen **yalnızca** `send-to-agent-inbox` + `send-to-agent-db` kaynaklarını kaldırır (hesabındaki diğer sitelere/Worker'lara asla dokunmaz):
- **macOS / Linux:** `bash ./scripts/uninstall.sh` *(`--dry-run`, `--keep-data`, `--delete-cloudflare`, `--yes` destekler)*
- **Windows (PowerShell):** `.\scripts\uninstall.ps1` *(`-DryRun`, `-KeepData`, `-DeleteCloudflare`, `-Yes` destekler)*
- **Lokal CLI:**
  ```bash
  cd ./mcp-server
  uv run send-to-agent uninstall --dry-run
  uv run send-to-agent uninstall --yes
  # SQLite DB ve videoları koru:  uv run send-to-agent uninstall --keep-data --yes
  # Opsiyonel Cloudflare temizliği: uv run send-to-agent uninstall --delete-cloudflare --yes
  ```

### Günlük Yardımcı Araçlar
- **Terminal QR eşleştirme:** `cd ./mcp-server && uv run send-to-agent qr` — Android PWA kurulum QR kodunu terminalde tekrar gösterir.
- **Arka plan ön-indirme:** `cd ./mcp-server && uv run send-to-agent sync --watch` — okunmamış telefon paylaşımlarını arka planda yerel olarak ön-indirir.
- **Tüm videolar tek ekranda (MCP):** Tüm paylaşılan video, GitHub reposu ve makaleleri öne çıkan maddeleriyle tek görünümde görmek için `get_video_overview(include_cloud=True, output_format="markdown")` çağır.
