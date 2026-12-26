<p align="center">
  <img src="./assets/logo.svg" alt="send-to-agent logosu" width="128" height="128" />
</p>

<h1 align="center">send-to-agent (Ajanına Yolla)</h1>

<p align="center">
  <strong>Telefonda gördüğün yapay zeka ve yazılım taktiklerini tek dokunuşla AI ajanlarına öğret.</strong><br/>
  <strong>Instagram Reels, YouTube Shorts, TikTok, X veya LinkedIn</strong> videolarını kendi ücretsiz Cloudflare gelen kutuna yolla; <strong>Antigravity, Codex, Claude Code veya Cursor</strong> videoyu inceleyip projen için uygulanabilir plana dönüştürsün.
</p>

<p align="center">
  <a href="./README.md">🇬🇧 English README</a> •
  <a href="./docs/setup-guide.tr.md">📱 Görsel Mobil Kurulum Rehberi</a> •
  <a href="./skills/send-to-agent/SKILL.md">🧠 Evrensel Ajan Skill'i</a> •
  <a href="./LICENSE">MIT Lisans</a>
</p>

<p align="center">
  <a href="https://deploy.workers.cloudflare.com/?url=https://github.com/ahmetsozerii/send-to-agent/tree/main/worker">
    <img src="https://deploy.workers.cloudflare.com/button" alt="Deploy to Cloudflare" />
  </a>
</p>

---

<p align="center">
  <img src="./assets/architecture.svg" alt="send-to-agent mimarisi" width="100%" />
</p>

## Neden `send-to-agent`?

Bir proje üzerinde çalışırken telefonunda Instagram, YouTube Shorts, TikTok veya X'te harika bir AI taktiği, yeni bir kütüphane ya da kodlama tekniği gördün. Bunu kaydedip unutmak veya ajanına dakikalarca anlatmak yerine:

1. Telefonda **Paylaş → Ajanına Yolla** de (istersen hedef ajanı seç: **Tüm Ajanlar, Antigravity, Codex, Claude Code, Cursor**).
2. Bilgisayarında ajanına şunu yaz:
   > *"$send-to-agent bu skill'i kullanarak son attığım videoyu incele ve videoda anlatılan işlemi kendi projemiz için nasıl kullanabileceğimizi araştır."*
3. Ajan videoyu indirir, izler (veya video açamayan ajanlar için **\$0 ücretsiz lokal Whisper ses transkripti + `ffmpeg` ekran görüntüleri** çıkarır), projenin dosyalarını inceler ve sana doğrudan uygulanabilir bir plan sunar.

---

## Özellikler ve \$0 Ücret Garantisi

- **Çoklu Platform:** Instagram Reels/Post, YouTube Shorts/Video, TikTok, X (Twitter) ve LinkedIn.
- **Herkese Bireysel & Tamamen Ücretsiz (\$0/ay):** Her kullanıcı kendi ücretsiz Cloudflare hesabına kurar (günde 100.000 istek + D1 günde 5M okuma; ekstra ücret çıkmaması için `traces: false` ayarlıdır). Merkezi sunucu yoktur, verin %100 sende kalır.
- **Video Okuyamayan Ajanlarla da Tam Uyumlu (\$0 Lokal Mod):**
  - **Antigravity / Gemini:** İndirilen `.mp4` videosunu doğrudan izleyip dinler.
  - **Codex, Claude Code, Cursor, Windsurf:** Bilgisayarında tamamen ücretsiz ve offline çalışan **`faster-whisper`** (sesi metne döker) + **`ffmpeg`** (videodan kilit ekran görüntüleri çıkarır) ile videoyu eksiksiz anlar — sıfır ekstra API ücreti!
- **Tek Bilgisayarda Çoklu Ajan Desteği:** Tek telefon ve tek Cloudflare Worker üzerinden **Antigravity**, **Codex**, **Claude Code** ve **Cursor**'a ayrı ayrı video yollayabilirsin.
- **Tek Tık Android İçe Aktarma Dosyası:** Kurulum sihirbazı sana özel URL + token + **"Ajanına Yolla"** etiketi + ikon + ajan seçici içeren **`ajanina-yolla-android.json`** dosyasını hazır üretir; telefona atıp içe aktarman yeterli!
- **Dahili Mini Web Arayüzü:** Kendi Worker adresini tarayıcıda açıp token'ınla gelen kutunu ve özetleri görebilirsin.

---

## 60 Saniyede Hızlı Kurulum

### Yöntem 1: Tek Satır Otomatik Kurulum (Önerilen)
Repoyu indirir, bağımlılıkları (isteğe bağlı \$0 lokal Whisper transkriptiyle) kurar, bilgisayarındaki AI ajanlarına `SKILL.md` dosyasını otomatik yerleştirir, **kendi ücretsiz Cloudflare hesabına** Worker'ı yayınlar ve telefonuna atacağın `ajanina-yolla-android.json` dosyasını doğrudan Masaüstüne çıkarır:

**Windows (PowerShell):**
```powershell
irm https://raw.githubusercontent.com/ahmetsozerii/send-to-agent/main/install.ps1 | iex
```

**macOS / Linux:**
```bash
curl -fsSL https://raw.githubusercontent.com/ahmetsozerii/send-to-agent/main/install.sh | bash
```

### Yöntem 2: Yapay Zeka Ajanına Kurdur
Antigravity, Codex, Claude Code veya Cursor'a şunu yaz:
```text
https://github.com/ahmetsozerii/send-to-agent reposunu indir ve skills/send-to-agent/SKILL.md içindeki Workflow B adımlarını izleyerek MCP sunucusunu kur, kendi Cloudflare hesabıma Worker'ı deploy et ve telefonum için ajanina-yolla-android.json dosyasını üret.
```

### Yöntem 3: Manuel Terminal Kurulumu (3 Komut)
**Gereksinimler:** [Node.js 22+](https://nodejs.org/), [uv](https://docs.astral.sh/uv/) ve keyframe için opsiyonel [ffmpeg](https://ffmpeg.org/).

```powershell
# 1. Repoyu indir ve lokal Python MCP sunucusunu kur
git clone https://github.com/ahmetsozerii/send-to-agent.git
cd send-to-agent\mcp-server

# Antigravity gibi doğrudan video izleyebilen ajanlar için:
uv sync
# Codex / Claude Code / Cursor için ücretsiz lokal ses transkriptiyle birlikte:
uv sync --extra transcribe

# 2. KENDİ Cloudflare hesabına giriş yap (mevcut sitelerine dokunmaz, ayrı Worker açar)
cd ..\worker
npm install
npx cf auth login

# 3. Kurulum sihirbazını çalıştır (Worker + D1 deploy, .env, ajanina-yolla-android.json üretimi)
cd ..\mcp-server
uv run send-to-agent setup --deploy --lang tr
```

> **Son Adım:** Üretilen `ajanina-yolla-android.json` dosyasını telefonuna gönder ve **[Görsel Mobil Kurulum Rehberi](./docs/setup-guide.tr.md)** içindeki adımları izle (uygulama mağaza linkleri ve görsellerle).

---

## Her Yapay Zeka Ajanı İçin Hazır Komutlar

| Yapay Zeka Ajanı | Örnek Kullanım Komutu |
| :--- | :--- |
| **Codex** | `$send-to-agent bu skill'i kullanarak son attığım videoyu incele ve videoda anlatılan işlemi kendi projemiz için nasıl kullanabileceğimizi araştır` |
| **Antigravity** | `Gelen kutumdaki son videoyu izle ve videoda anlatılan tekniği bu projeye nasıl uygulayabileceğimizi araştır` |
| **Claude Code** | `/send-to-agent son attığım videoyu (transkript + kilit karelerle) incele ve bu projeye nasıl uyarlayacağımızı planla` |
| **Cursor / Windsurf** | `send-to-agent MCP araçlarıyla son gönderdiğim videoyu çek, transkript ve karelerini inceleyip projemize uyarlama önerisi çıkar` |

---

## Tek Bilgisayarda Farklı Ajanlara Ayrı Gönderim

Aynı bilgisayarda hem Antigravity hem Codex hem Claude Code kullanıyorsan her birinin MCP ayarında `SEND_TO_AGENT_DEFAULT_AGENT` değerini farklı vermen yeterli:

- **Antigravity:** `"SEND_TO_AGENT_DEFAULT_AGENT": "antigravity"`
- **Codex:** `SEND_TO_AGENT_DEFAULT_AGENT = "codex"`
- **Claude Code:** `"SEND_TO_AGENT_DEFAULT_AGENT": "claude"`
- **Cursor:** `"SEND_TO_AGENT_DEFAULT_AGENT": "cursor"`

Telefonda **"Ajanına Yolla"** dediğinde açılan listeden hangisini seçersen video sadece o ajanın kanalına düşer; **"Tüm Ajanlar (Genel)"** seçersen hepsinde görünür.

---

## Güvenlik

- Tüm bulut API istekleri sabit zamanlı SHA-256 `timingSafeEqual` Bearer token doğrulamasıyla korunur.
- `.env` ve üretilen `*-android.json` dosyaları `.gitignore` içindedir — kişisel token içerdiği için kesinlikle internette paylaşma.
- [MIT Lisansı](./LICENSE) ile tamamen özgür ve açık kaynaktır.
