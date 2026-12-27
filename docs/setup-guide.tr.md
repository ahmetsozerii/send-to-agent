# Görsel Mobil ve Bilgisayar Kurulum Rehberi

<p align="center">
  <img src="../assets/android-setup-steps.jpg" alt="Mobil Kurulum Özeti" width="100%" />
</p>

## 0. Sistem Gereksinimleri

- **Lokal MCP kurulumu için zorunlu (Sadece sohbete link yapıştırmada Cloudflare gerekmez):**
  - **Git** (`install.ps1` / `install.sh` repoyu `~/.send-to-agent/repo` içine indirmek için kullanır)
  - **Python `>= 3.11`** ve **`uv`**
- **Yalnızca telefondan 7/24 gönderim için gerekli:**
  - **Cloudflare hesabı (ücretsiz katman)** — kendi hesabına izole Worker + D1 veritabanı kurulur
  - **Node.js `^22.19.0 || ^24.11.0 || >=26.0.0`** ve `npm` / `npx` (Cloudflare `cf` CLI için gereklidir)
- **İsteğe bağlı — `.mp4` videosunu doğrudan izleyemeyen ajanlar için (Codex, Claude Code, Cursor):**
  - **`ffmpeg` ve `ffprobe`** (`PATH` üzerinde) — `.jpg` kilit kare çıkarımı (`extract_keyframes=True`, varsayılan `False`) ve `yt-dlp` video/ses birleştirme için
  - **`faster-whisper`** (`uv sync --extra transcribe`) — lokal `$0` ses→metin transkripsiyonu için opsiyonel ek paket (`transcribe_audio=True`, varsayılan `False`; ilk çalıştırmada yerel model indirir)

---

## 1. Tek Satır Kurulumu Çalıştır (Bilgisayarda)

**Windows (PowerShell):**
```powershell
irm https://raw.githubusercontent.com/ahmetsozerii/send-to-agent/main/install.ps1 | iex
```

**macOS / Linux:**
```bash
curl -fsSL https://raw.githubusercontent.com/ahmetsozerii/send-to-agent/main/install.sh | bash
```

Kurulum sihirbazı otomatik olarak:
1. En başta **Türkçe / English** dilini seçtirir,
2. **Git**, **`uv`** ve **Node.js `22.19+` / `24.11+`** sürümlerini kontrol eder,
3. Repoyu `~/.send-to-agent/repo` içine indirir,
4. Seçtiğin AI ajanına göre Python bağımlılıklarını (gerekiyorsa `$0` lokal Whisper ile) kurar,
5. Kişisel Cloudflare Worker + D1 veritabanını deploy edip **Worker URL'sini otomatik algılar**,
6. Sana özel **Tek Tık Android PWA Kurulum Linkini** ve yalnızca seçtiğin ajana ait MCP yapılandırma bloğunu ekrana yazar.

Sihirbazı daha sonra tekrar çalıştırmak istersen:
```powershell
cd "$env:USERPROFILE\.send-to-agent\repo\mcp-server"
uv run send-to-agent setup --deploy --lang tr
```

---

## 2. Android Kurulumu — Yöntem A: Dahili PWA (Önerilen — Ekstra Uygulama Yok!)

Play Store'dan uygulama indirmen, APK kurman veya JSON dosyası aktarman **gerekmez**! Kişisel Cloudflare Worker'ın içinde tam bir **PWA + Android Web Share Target** hazırdır:

1. Kurulum sihirbazının ekrana yazdığı sana özel kurulum linkini telefonuna gönder:
   `https://send-to-agent-inbox.<senin-subdomain>.workers.dev/#token=<SENIN_TOKENIN>`
   *(Linkteki `#token=...` kısmı hiçbir sunucuya gitmez; sayfa açıldığı anda telefonun kendi tarayıcısına kaydedilir ve adres çubuğundan anında silinir.)*
2. Bu linki **Android Chrome** ile aç.
3. Üstteki yeşil **"Install App"** butonuna (veya Chrome menü **`⋮` → Ana Ekrana Ekle / Uygulamayı Yükle**) dokun.
4. Bitti! Artık kendi logonla **"Ajanına Yolla"** doğrudan Android'in **Paylaş** menüsünde uygulama gibi görünecek!

### Instagram, YouTube, TikTok, X veya LinkedIn'den Nasıl Gönderilir?
1. Videoda **Paylaş (✈) → Paylaşım / Diğer → Ajanına Yolla**'ya dokun.
2. Hedef ajanı seç (**Tüm Ajanlar / Antigravity / Codex / Claude Code / Cursor**), istersen kısa not ekle ve **Ajanına Yolla**'ya bas.
3. *(Hızlı mod ipucu)* Ana panelden **"1-Tap Auto-Send"** seçeneğini açarsan, Paylaş → **Ajanına Yolla** dediğin saniye ekstra dokunuş olmadan otomatik gönderir!

> **Güvenlik Uyarısı:** `#token=...` içeren kurulum linkini ve `.env` dosyanı kesinlikle başkalarıyla paylaşma veya GitHub'a yükleme.

---

## 3. Android Kurulumu — Yöntem B: HTTP Shortcuts (Alternatif)

Paylaşım ekranı açılmadan arka planda kısa bildirimle göndermeyi tercih edersen açık kaynak **HTTP Shortcuts** uygulamasını da kullanabilirsin:
- **Google Play Store:** https://play.google.com/store/apps/details?id=ch.rmy.android.http_shortcuts
- **F-Droid (Açık Kaynak):** https://f-droid.org/packages/ch.rmy.android.http_shortcuts/

1. Kurulumda oluşan `ajanina-yolla-android.json` dosyasını telefonuna at.
2. **HTTP Shortcuts** → **`☰` Menü → İçe / Dışa Aktar → Dosyadan İçe Aktar** → `ajanina-yolla-android.json` dosyasını seç.
   *(Her ajan için ayrı kısayol üretmek istersen `~/.send-to-agent/repo/mcp-server` içinden `uv run send-to-agent export-android --lang tr --mode separate` çalıştır.)*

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
   cd "$env:USERPROFILE\.send-to-agent\repo\mcp-server"
   uv sync --extra transcribe
   ```
   - Bilgisayarında CPU üzerinde `$0` maliyetle çalışır; ilk çalıştırmada seçili Whisper modeli (`small`) yerel önbelleğe indirilir.
