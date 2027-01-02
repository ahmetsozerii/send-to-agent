<p align="center">
  <img src="./assets/logo.svg" alt="send-to-agent logosu" width="128" height="128" />
</p>

<h1 align="center">send-to-agent (Ajanına Yolla) <small>v1.9</small></h1>

<p align="center">
  <strong>Telefonda gördüğün yapay zeka ve yazılım taktiklerini tek dokunuşla AI ajanlarına öğret.</strong><br/>
  <strong>Instagram Reels, YouTube Shorts/Canlı, TikTok, X, LinkedIn, Threads, Reddit videolarını, GitHub repolarını veya web makalelerini</strong> kendi ücretsiz Cloudflare gelen kutuna yolla; <strong>Antigravity, Codex, Claude Code veya Cursor</strong> bunları inceleyip aktif projenle proaktif eşleştirsin ve tek tıkla tekrar kullanılabilir skill'e dönüştürsün.
</p>

<p align="center">
  <strong>Sürüm v1.9 (1.9.0)</strong> •
  <a href="./README.md">🇬🇧 English README</a> •
  <a href="./docs/setup-guide.tr.md">📱 Mobil & Bilgisayar Kurulum Rehberi</a> •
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

Bir proje üzerinde çalışırken telefonunda Instagram, YouTube Shorts, TikTok, X, Reddit veya GitHub'da harika bir AI taktiği, yeni bir skill ya da kütüphane gördün. Bunu kaydedip unutmak veya ajanına tekrar tekrar anlatmak yerine:

1. Telefonda **Paylaş → Ajanına Yolla** de (istersen hedef ajanı, tek dokunuşluk hazır not çipini veya koleksiyonunu seç).
2. Ajanından **tüm videolarını ve önemli özetlerini tek ekranda** isteyebilir veya **projeyi geliştirirken ajanının videoları otomatik tarayıp sana proaktif sormasını** sağlayabilirsin:
   > *"Gönderdiğiniz videoda tam projemize uygun bir skill buldum (`cloudflare`, `mcp`). Bunu kurup projede kullanmamı ister misin?"*
3. Onay verdiğinde ajan videodaki tekniği doğrudan `.agents/skills/<slug>/SKILL.md` (veya `.claude/skills/` / `.cursor/rules/`) dosyasına dönüştürür; aynı zamanda videodaki GitHub repolarını, paketleri ve CLI komutlarını otomatik ayıklayıp aranabilir SQLite FTS5 bilgi bankasına kaydeder.

---

## Özellikler ve \$0 Ücret Garantisi

- **9 Farklı İçerik Kaynağı:** Instagram Reels/Post/Share, YouTube Shorts/Video/Canlı, TikTok, X (`x.com` / `fxtwitter` / `vxtwitter`), LinkedIn (`lnkd.in`), Threads, Reddit, **GitHub Repoları** (GitHub API ile otomatik repo + README okuma) ve **Web Makaleleri / Blog Yazıları**.
- **Altyazı-Öncelikli Hız ve Lokal Önbellek (\$0):** Platform altyazılarını (VTT/SRT) Whisper'a gerek kalmadan ~1 saniyede \$0'a çeker; indirilmiş `.mp4` dosyalarını diskten tekrar kullanır, `720p` tavanıyla hızlı indirir ve `ffmpeg` + `faster-whisper` işlemlerini paralel çalıştırır.
- **Tek Ekranda Tüm Videolar & Proaktif Proje Eşleştirme:**
  - **`get_video_overview` + Dashboard "Tüm Özetler" Paneli:** Atılan tüm videoları, durumlarını, yıldızlı favorileri, koleksiyonları ve kritik maddeleri tek bakışta gör.
  - **`check_project_matches`:** Aktif projenin teknoloji yığınını (`package.json`, `pyproject.toml`, `Cargo.toml`, `go.mod`, skill'ler) analiz eder ve paylaştığın videolardan uygun olanları ekstra mesaj yazmana gerek kalmadan önerir.
  - **`generate_skill_from_video`:** İncelenmiş bir video veya makaleyi tek çağrıda projeye özel `SKILL.md` veya Cursor `.mdc` kuralına dönüştürür.
- **Herkese Bireysel & Tamamen Ücretsiz (\$0/ay):** Her kullanıcı kendi ücretsiz Cloudflare hesabına kurar (günde 100.000 istek + D1 günde 5M okuma; ekstra ücret çıkmaması için `traces: false` ayarlıdır). Merkezi sunucu yoktur, verin %100 sende kalır.
- **Ekstra Uygulamasız Android Kurulumu + Terminal QR Kodu:** Kişisel Worker linkini Android Chrome'da aç (veya `send-to-agent qr` komutunun ekrana bastığı QR kodu telefon kamerasıyla okut) → **"Uygulamayı Yükle"** de → **"Ajanına Yolla"** doğrudan Paylaş menüsünde hazır not çipleri, koleksiyon ve favori desteğiyle görünür.
- **Güçlendirilmiş Web Arayüzü:** İstek başına CSP nonce koruması, sıfır `innerHTML`, canlı istatistikler (`/inbox/stats`), arama (`?q=`), favoriler (`★`), koleksiyonlar, otomatik ayıklanan repo/paket rozetleri ve tek tıkla özet kopyalama.
- **Arka Plan Ön-İndirme CLI (`send-to-agent sync`):** Telefondan gelen okunmamış videoları (`--watch` ile sürekli) arka planda indirip transkript/karelerini hazırlayarak IDE'ni açtığında anında kullanıma hazır tutar.

---

## 60 Saniyede Hızlı Kurulum

### Yöntem 1: Tek Satır Çift Dilli Kurulum (Önerilen)
En başta **Türkçe / English** dilini sorar; **Git**, **`uv`** ve **Node.js `22.19+` / `24.11+`** kontrolü yapar, repoyu `~/.send-to-agent/repo` içine indirir, bağımlılıkları (isteğe bağlı \$0 lokal Whisper ile) kurar, **onay vermen halinde (`[e/H]` veya `--deploy-cloudflare` / `-DeployCloudflare`)** kendi ücretsiz Cloudflare hesabına Worker'ı yayınlar, **terminalde telefon eşleştirme QR kodunu** ve MCP ayar bloğunu verir:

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
https://github.com/ahmetsozerii/send-to-agent reposunu indir ve skills/send-to-agent/SKILL.md içindeki Workflow B adımlarını izleyerek MCP sunucusunu kur, kendi Cloudflare hesabıma Worker'ı deploy et ve telefon eşleştirme QR kodunu göster.
```

### Yöntem 3: Manuel Terminal Kurulumu & CLI Komutları
**Gereksinimler:** [Git](https://git-scm.com/), [Python 3.11+](https://www.python.org/) + [uv](https://docs.astral.sh/uv/), [Node.js 22.19+ / 24.11+](https://nodejs.org/) *(yalnızca Cloudflare Worker için)* ve keyframe için opsiyonel [ffmpeg](https://ffmpeg.org/).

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
npm ci
npx cf auth login

# 3. Kurulum sihirbazını çalıştır (Worker + D1 deploy, .env, QR kod ve MCP çıktısı)
cd ..\mcp-server
uv run send-to-agent setup --deploy --lang tr

# Faydalı CLI komutları:
uv run send-to-agent qr                  # Telefon PWA eşleştirme QR kodunu tekrar göster
uv run send-to-agent sync --watch        # Okunmamış paylaşımları arka planda ön-indir
uv run send-to-agent export-android      # Android HTTP Shortcuts .json dosyasını dışa aktar
uv run send-to-agent uninstall           # Skill ve lokal dosyaları güvenle kaldır (--keep-data ile veriyi koru)
```

---

## Her Yapay Zeka Ajanı İçin Hazır Komutlar

| Yapay Zeka Ajanı | Örnek Kullanım Komutu |
| :--- | :--- |
| **Codex** | `$send-to-agent son attığım videoyu incele ve paylaştığım videolardan bu projeye uyan var mı kontrol et` |
| **Antigravity** | `Attığım tüm videoları ve önemli özetlerini tek ekranda göster; bu projeye uygun bir skill varsa kurmayı öner` |
| **Claude Code** | `/send-to-agent okunmamış videolarımı transkript ve kareleriyle incele, en uygunundan projemiz için skill üret` |
| **Cursor / Windsurf** | `send-to-agent MCP araçlarıyla son gönderdiğim videoyu çek ve bundan .cursor/rules/ kural dosyası oluştur` |

---

## Tek Bilgisayarda Farklı Ajanlara Ayrı Gönderim

Aynı bilgisayarda hem Antigravity hem Codex hem Claude Code kullanıyorsan her birinin MCP ayarında `SEND_TO_AGENT_DEFAULT_AGENT` değerini farklı vermen yeterli:

- **Antigravity:** `"SEND_TO_AGENT_DEFAULT_AGENT": "antigravity"`
- **Codex:** `SEND_TO_AGENT_DEFAULT_AGENT = "codex"`
- **Claude Code:** `"SEND_TO_AGENT_DEFAULT_AGENT": "claude"`
- **Cursor:** `"SEND_TO_AGENT_DEFAULT_AGENT": "cursor"`

Telefonda **"Ajanına Yolla"** dediğinde açılan listeden hangisini seçersen video sadece o ajanın kanalına düşer; **"Tüm Ajanlar (Genel)"** seçersen hepsinde görünür.

---

## Güncelleme (Eski Videoların ve Ayarların Korunur)

Daha önce eski bir sürüm kurduysan yeni sürüme tek komutla geçebilirsin. Güncelleme aracı önce **`knowledge.db`** ve **`.env`** dosyalarının yedeğini alır (`~/.send-to-agent/backups/`), eski sürüm çakışmalarını temizler, yeni veritabanı şemasına geçirir ve **eski attığın tüm videoları yeni sürümün içinde korur**:

**Windows (PowerShell):**
```powershell
irm https://raw.githubusercontent.com/ahmetsozerii/send-to-agent/main/upgrade.ps1 | iex
```

**macOS / Linux:**
```bash
curl -fsSL https://raw.githubusercontent.com/ahmetsozerii/send-to-agent/main/upgrade.sh | bash
```

**Veya lokal CLI ile:**
```bash
uv run --directory ~/.send-to-agent/repo/mcp-server send-to-agent upgrade
# Kişisel Cloudflare Worker'ını da (D1 verisi korunarak) güncellemek için --deploy-cloudflare ekle
```

---

## Tüm Videoları Sil & Belleği / Diski Temizle

İndirilen tüm `.mp4` / `.jpg` video dosyalarını temizleyip disk alanını anında boşaltmak (veya tüm video arşivini sıfırlamak) için:

- **Doğrudan ajanına yaz:** *"Attığım tüm videoları temizle, önce ne kadar yer açılacağını göster"* (ajan önce `purge_all_videos(dry_run=True)` ile önizleme sunar, onaylayınca temizler).
- **Terminal / CLI ile:**
  ```bash
  # Önizleme (silmeden kaç dosya ve kaç MB boşalacağını gösterir):
  uv run --directory ~/.send-to-agent/repo/mcp-server send-to-agent clean --dry-run

  # Tüm indirilen .mp4/.jpg video dosyalarını sil (özet ve notların korunur):
  uv run --directory ~/.send-to-agent/repo/mcp-server send-to-agent clean

  # Hem videoları hem SQLite kayıtlarını sil (VACUUM) + bulut gelen kutusunu da temizle:
  uv run --directory ~/.send-to-agent/repo/mcp-server send-to-agent clean --all --cloud
  ```
- **Web Dashboard üzerinden:** Sağ üstteki **Tümünü Temizle** butonuna tıklayıp onaylayarak bulut gelen kutunu tek tıkla sıfırlayabilirsin.

---

## Tek Tıkla Tam Kaldırma (Full Uninstall)

`send-to-agent` ile ilgili her şeyi (tüm ajanlardaki `SKILL.md` klasörleri, algılanan MCP ayarlarındaki `"send-to-agent"` bloğu `.bak` yedeğiyle birlikte, `~/.send-to-agent` klasörü ve açık onay verirsen **yalnızca** `send-to-agent-inbox` Worker + `send-to-agent-db` D1) tek komutla silebilirsin:

**Windows (PowerShell):**
```powershell
irm https://raw.githubusercontent.com/ahmetsozerii/send-to-agent/main/uninstall.ps1 | iex
```

**macOS / Linux:**
```bash
curl -fsSL https://raw.githubusercontent.com/ahmetsozerii/send-to-agent/main/uninstall.sh | bash
```

**Veya lokal CLI ile:**
```bash
uv run --directory ~/.send-to-agent/repo/mcp-server send-to-agent uninstall --dry-run
uv run --directory ~/.send-to-agent/repo/mcp-server send-to-agent uninstall
# Veritabanını ve videoları saklamak için --keep-data, Cloudflare kaynaklarını da silmek için --delete-cloudflare ekle
```

> **Cloudflare Güvenlik Garantisi:** Kaldırma ve güncelleme araçları hesabındaki diğer hiçbir siteye veya Worker'a dokunmaz.

---

## Güvenlik

- Tüm bulut API istekleri sabit zamanlı SHA-256 `timingSafeEqual` Bearer token doğrulamasıyla korunur.
- Web arayüzü ve `/share` PWA sayfaları istek başına CSP nonce, `X-Frame-Options: DENY` ve sıfır `innerHTML` ile XSS'e karşı güçlendirilmiştir.
- `.env` ve üretilen `*-android.json` dosyaları `.gitignore` içindedir — kişisel token içerdiği için kesinlikle internette paylaşma.
- [MIT Lisansı](./LICENSE) ile tamamen özgür ve açık kaynaktır.
