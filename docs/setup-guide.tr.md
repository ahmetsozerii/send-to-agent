# Görsel Mobil ve Bilgisayar Kurulum Rehberi

<p align="center">
  <img src="../assets/android-setup-steps.jpg" alt="Android 60 Saniyede Kurulum Rehberi" width="100%" />
</p>

## 1. Ücretsiz Mobil Uygulamayı İndir

### Android
**HTTP Shortcuts** uygulamasını kur (%100 ücretsiz, açık kaynak ve reklamsız):
- **Google Play Store:** https://play.google.com/store/apps/details?id=ch.rmy.android.http_shortcuts
- **F-Droid (Açık Kaynak):** https://f-droid.org/packages/ch.rmy.android.http_shortcuts/

### iOS (iPhone / iPad)
**Apple Kestirmeler (Shortcuts)** uygulamasını kullan (iOS ile ücretsiz gelir):
- **App Store:** https://apps.apple.com/app/shortcuts/id915249334

---

## 2. Sana Özel Telefon Dosyasını Üret (Bilgisayarda)

Bilgisayarında kurulum sihirbazını çalıştır (veya yapay zeka ajanına *"send-to-agent kurulumunu benim yerime yap"* de):

```powershell
cd mcp-server
uv run send-to-agent setup --deploy --lang tr
```

Bu komut **senin kendi ücretsiz Cloudflare hesabına** izole Worker (`send-to-agent-inbox`) + D1 veritabanını kurar, `.env` dosyanı yazar ve sana özel şu dosyayı üretir:
- `ajanina-yolla-android.json` *(içinde senin kişisel Worker URL'n, gizli token'ın, roket ikonlu **"Ajanına Yolla"** kısayolun ve çoklu ajan seçme menün hazır bulunur)*

> **Her ajan için ayrı tek tık kısayol ister misin?** (Popup seçici olmadan doğrudan dokunup göndermek için):
> ```powershell
> uv run send-to-agent export-android --lang tr --mode separate
> ```
> Bu komut **Antigravity — Ajanına Yolla**, **Codex — Ajanına Yolla**, **Claude Code — Ajanına Yolla**, **Cursor — Ajanına Yolla** şeklinde ayrı kısayollar üretir.

> **Güvenlik Uyarısı:** `ajanina-yolla-android.json` dosyası kişisel gizli anahtarını içerir — GitHub'a yükleme ve başkalarıyla paylaşma.

---

## 3. Android'e Tek Tıkla İçe Aktar (15 Saniye)

1. Bilgisayarda oluşan `ajanina-yolla-android.json` dosyasını telefonuna at (WhatsApp *Kendine Mesaj*, Telegram *Kayıtlı Mesajlar*, Google Drive veya USB).
2. Telefonunda **HTTP Shortcuts** uygulamasını aç.
3. Sol üst menü (**`☰`**) → **İçe / Dışa Aktar** (*Import / Export*) → **Dosyadan İçe Aktar** (*Import from File*) yolunu seç.
4. `ajanina-yolla-android.json` dosyasını seç.
5. Bitti! Ana ekranda roket ikonlu **Ajanına Yolla** kısayolun hazır.

### Instagram / YouTube / TikTok / X'ten Nasıl Gönderilir?
1. Herhangi bir videoda **Paylaş (✈) → Paylaşım / Diğer → HTTP Shortcuts → Ajanına Yolla**'ya dokun.
2. Açılan listeden hedef ajanı seç (**Tüm Ajanlar / Antigravity / Codex / Claude Code / Cursor**).
3. Ekranda **"Ajanına yollandı!"** bildirimi çıkar.

---

## 4. iOS (iPhone / iPad) Kestirmeler Kurulumu (1 Dakika)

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

## 5. Video İzleyemeyen Ajanlar İçin Ücretsiz Lokal Transkript & Keyframe (Codex, Claude Code, Cursor)

Antigravity doğrudan `.mp4` videosunu izleyip dinleyebilir. Video okuyamayan ajanlar (Codex, Claude Code, Cursor vb.) için **\$0 ücretsiz lokal çözüm** hazırdır:

1. Ücretsiz açık kaynak `faster-whisper` eklentisini kur:
   ```powershell
   cd mcp-server
   uv sync --extra transcribe
   ```
2. Bilgisayarında [ffmpeg](https://ffmpeg.org/download.html) yüklü olsun (Windows: `winget install Gyan.FFmpeg`, macOS: `brew install ffmpeg`).
3. Ajan videoyu indirirken konuşmayı bilgisayarda offline yazıya döker + `ffmpeg` ile videodan 6 adet önemli ekran görüntüsü (`.jpg`) çıkarır → **hiçbir API anahtarı veya ücret gerekmez (\$0)**.
