import { ICON_192_BASE64, ICON_512_BASE64 } from "./pwa_icons.ts";

function decodeBase64ToBytes(b64: string): Uint8Array {
	const binary = atob(b64);
	const bytes = new Uint8Array(binary.length);
	for (let i = 0; i < binary.length; i++) {
		bytes[i] = binary.charCodeAt(i);
	}
	return bytes;
}

let cachedIcon192: Uint8Array | null = null;
let cachedIcon512: Uint8Array | null = null;

function generateNonce(): string {
	const bytes = new Uint8Array(16);
	crypto.getRandomValues(bytes);
	let binary = "";
	for (const b of bytes) {
		binary += String.fromCharCode(b);
	}
	return btoa(binary);
}

function htmlSecurityHeaders(nonce: string): Record<string, string> {
	return {
		"Content-Type": "text/html; charset=utf-8",
		"Cache-Control": "no-store",
		"Content-Security-Policy": [
			"default-src 'self'",
			`script-src 'nonce-${nonce}' 'strict-dynamic'`,
			`style-src 'nonce-${nonce}'`,
			"img-src 'self' data:",
			"connect-src 'self'",
			"object-src 'none'",
			"base-uri 'none'",
			"frame-ancestors 'none'",
			"form-action 'self'",
		].join("; "),
		"X-Frame-Options": "DENY",
		"X-Content-Type-Options": "nosniff",
		"Referrer-Policy": "no-referrer",
		"Cross-Origin-Opener-Policy": "same-origin-allow-popups",
		"Cross-Origin-Resource-Policy": "same-origin",
	};
}

export function renderIconPng(size: 192 | 512): Response {
	const bytes =
		size === 192
			? (cachedIcon192 ??= decodeBase64ToBytes(ICON_192_BASE64))
			: (cachedIcon512 ??= decodeBase64ToBytes(ICON_512_BASE64));
	return new Response(bytes, {
		status: 200,
		headers: {
			"Content-Type": "image/png",
			"Cache-Control": "public, max-age=86400",
			"X-Content-Type-Options": "nosniff",
		},
	});
}

export function renderManifest(): Response {
	const manifest = {
		id: "/",
		name: "Ajanına Yolla — send-to-agent",
		short_name: "Ajanına Yolla",
		description:
			"Send Instagram Reels, YouTube Shorts, TikTok, X, LinkedIn, Threads, and Reddit videos straight to your AI coding agents.",
		start_url: "/",
		scope: "/",
		display: "standalone",
		orientation: "portrait",
		background_color: "#0d1117",
		theme_color: "#0d1117",
		icons: [
			{
				src: "/icon-192.png",
				sizes: "192x192",
				type: "image/png",
				purpose: "any",
			},
			{
				src: "/icon-192.png",
				sizes: "192x192",
				type: "image/png",
				purpose: "maskable",
			},
			{
				src: "/icon-512.png",
				sizes: "512x512",
				type: "image/png",
				purpose: "any",
			},
			{
				src: "/icon-512.png",
				sizes: "512x512",
				type: "image/png",
				purpose: "maskable",
			},
		],
		share_target: {
			action: "/share",
			method: "GET",
			params: {
				title: "title",
				text: "text",
				url: "url",
			},
		},
	};

	return new Response(JSON.stringify(manifest, null, 2), {
		status: 200,
		headers: {
			"Content-Type": "application/manifest+json; charset=utf-8",
			"Cache-Control": "public, max-age=3600",
			"X-Content-Type-Options": "nosniff",
		},
	});
}

export function renderServiceWorker(): Response {
	const sw = `self.addEventListener("install", () => {
	self.skipWaiting();
});

self.addEventListener("activate", (event) => {
	event.waitUntil(self.clients.claim());
});

self.addEventListener("fetch", (event) => {
	event.respondWith(fetch(event.request));
});
`;
	return new Response(sw, {
		status: 200,
		headers: {
			"Content-Type": "application/javascript; charset=utf-8",
			"Cache-Control": "no-cache",
			"Service-Worker-Allowed": "/",
			"X-Content-Type-Options": "nosniff",
		},
	});
}

const SHARED_STYLES = `
  :root { color-scheme: dark; }
  * { box-sizing: border-box; }
  body { margin: 0; font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif; background: #0d1117; color: #e6edf3; }
  .wrap { max-width: 860px; margin: 0 auto; padding: 20px 16px 64px; }
  .header { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 14px; }
  .header-left { display: flex; align-items: center; gap: 12px; }
  .logo { width: 44px; height: 44px; border-radius: 12px; }
  h1 { margin: 0; font-size: 21px; }
  .sub { color: #8b949e; margin: 2px 0 0; font-size: 13px; }
  .card { background: #161b22; border: 1px solid #30363d; border-radius: 14px; padding: 16px; margin-bottom: 14px; }
  .card.accent { border-color: #10b981; background: linear-gradient(180deg, #0d241f 0%, #161b22 100%); }
  .row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
  .row-between { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; justify-content: space-between; }
  .mb-8 { margin-bottom: 8px; }
  .mb-10 { margin-bottom: 10px; }
  .mb-12 { margin-bottom: 12px; }
  .mt-6 { margin-top: 6px; }
  .mt-10 { margin-top: 10px; }
  .mt-12 { margin-top: 12px; }
  .mt-14 { margin-top: 14px; }
  .hidden { display: none; }
  input, select, button, textarea { font: inherit; border-radius: 10px; border: 1px solid #30363d; padding: 9px 12px; background: #0d1117; color: #e6edf3; }
  input, textarea { flex: 1; min-width: 180px; }
  button { background: #10b981; border-color: #10b981; color: #052e16; font-weight: 700; cursor: pointer; min-inline-size: 32px; min-block-size: 32px; }
  button:disabled { opacity: 0.5; cursor: not-allowed; }
  button.sec { background: #21262d; border-color: #30363d; color: #e6edf3; font-weight: 600; }
  button.sm { padding: 5px 10px; font-size: 12px; }
  button.del { background: transparent; border-color: #f85149; color: #f85149; padding: 5px 10px; font-size: 12px; }
  .stats-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; margin-bottom: 14px; }
  .stat-btn { background: #161b22; border: 1px solid #30363d; border-radius: 12px; padding: 10px 12px; text-align: left; color: #e6edf3; font-weight: 600; display: flex; flex-direction: column; gap: 2px; }
  .stat-btn.active { border-color: #10b981; background: #0d241f; }
  .stat-num { font-size: 20px; font-weight: 800; color: #34d399; }
  .stat-lbl { font-size: 12px; color: #8b949e; }
  .agent-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(120px, 1fr)); gap: 8px; margin: 10px 0; }
  .agent-btn { background: #21262d; border: 1px solid #30363d; color: #e6edf3; padding: 12px 10px; border-radius: 10px; text-align: center; font-weight: 600; cursor: pointer; }
  .agent-btn.active { background: #064e3b; border-color: #10b981; color: #a7f3d0; }
  .item { border-top: 1px solid #21262d; padding: 14px 0; }
  .item:first-child { border-top: none; padding-top: 4px; }
  .pill { display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 12px; margin-right: 6px; background: #21262d; color: #79c0ff; }
  .pill.agent { color: #34d399; }
  .pill.status { color: #fbbf24; }
  .pill.col { color: #d2a8ff; }
  .pill.res { color: #a5d6ff; border: 1px solid #30363d; margin-top: 4px; }
  button.star-btn { background: transparent; border: 1px solid #30363d; color: #8b949e; padding: 4px 8px; font-size: 14px; }
  button.star-btn.starred { border-color: #eab308; color: #facc15; background: #2b230a; }
  button.chip-btn { background: #21262d; border: 1px solid #30363d; color: #c9d1d9; padding: 5px 10px; font-size: 12px; font-weight: 500; border-radius: 999px; }
  button.chip-btn:hover { border-color: #10b981; color: #e6edf3; }
  .status-select { padding: 4px 8px; font-size: 12px; border-radius: 8px; }
  a { color: #58a6ff; text-decoration: none; word-break: break-all; }
  a.btn-link { padding: 11px 14px; background: #21262d; border: 1px solid #30363d; border-radius: 10px; color: #e6edf3; font-size: 13px; font-weight: 600; }
  .meta { font-size: 13px; color: #8b949e; margin-top: 6px; }
  .summary-box { margin-top: 8px; padding: 10px 12px; border-radius: 10px; background: #0d1117; border: 1px solid #21262d; }
  .summary { margin: 0; font-size: 14px; line-height: 1.5; color: #c9d1d9; white-space: pre-wrap; }
  .copy { position: relative; display: inline-flex; align-items: center; gap: 6px; }
  .copy-button { background: #21262d; border-color: #30363d; color: #e6edf3; padding: 4px 10px; font-size: 12px; font-weight: 600; }
  .copy-button[data-copied] { border-color: #10b981; color: #34d399; }
  .copy-button[data-failed] { border-color: #f85149; color: #f85149; }
  .tip { font-size: 12px; color: #34d399; opacity: 0; transition: opacity 0.15s ease; }
  .copy-button[data-copied] + .tip, .copy-button[data-failed] + .tip { opacity: 1; }
  .copy-button[data-failed] + .tip { color: #f85149; }
  @media (prefers-reduced-motion: reduce) { .tip { transition: none; } }
  @media (max-width: 600px) { .stats-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
  .ok-banner { background: #064e3b; border: 1px solid #10b981; color: #d1fae5; border-radius: 12px; padding: 14px; font-weight: 600; text-align: center; margin-bottom: 12px; }
  .err-banner { background: #3b1219; border: 1px solid #f85149; color: #ffdcd7; border-radius: 12px; padding: 12px; font-size: 14px; margin-bottom: 12px; }
  label.toggle { display: flex; align-items: center; gap: 8px; font-size: 13px; color: #c9d1d9; cursor: pointer; }
  label.toggle input { flex: 0; min-width: auto; width: 16px; height: 16px; }
  .col-input { max-width: 210px; }
  .flex-1 { flex: 1; }
`;

export function renderDashboardHtml(): Response {
	const nonce = generateNonce();
	const html = `<!doctype html>
<html lang="tr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#0d1117">
<link rel="manifest" href="/manifest.webmanifest">
<link rel="icon" type="image/png" href="/icon-192.png">
<link rel="apple-touch-icon" href="/icon-192.png">
<title>Ajanına Yolla — send-to-agent</title>
<style nonce="${nonce}">${SHARED_STYLES}</style>
</head>
<body>
<div class="wrap">
  <div class="header">
    <div class="header-left">
      <img class="logo" src="/icon-192.png" alt="send-to-agent icon">
      <div>
        <h1>Ajanına Yolla (send-to-agent)</h1>
        <p class="sub" id="subTitle">Personal multi-platform, multi-agent inbox • Android PWA Share Target ready</p>
      </div>
    </div>
    <button type="button" id="langBtn" class="sec sm">EN</button>
  </div>

  <div id="pwaCard" class="card accent hidden">
    <div class="row-between">
      <div>
        <strong id="pwaTitle">Install on Android (No App Store Needed)</strong>
        <div class="meta" id="pwaDesc">Add to Home Screen so "Ajanına Yolla" appears directly inside Instagram, YouTube, TikTok, X &amp; Threads Share menus.</div>
      </div>
      <button type="button" id="installBtn">Install App</button>
    </div>
  </div>

  <div id="authCard" class="card">
    <div class="row">
      <input id="token" type="password" autocomplete="off" placeholder="Paste your INGEST_TOKEN (saved locally on this device)">
      <button type="button" id="connectBtn">Connect</button>
    </div>
    <div class="meta" id="authTip">Tip: On Android Chrome, connect once and tap Install App (or Chrome menu → Add to Home screen).</div>
  </div>

  <div id="app" class="hidden">
    <div class="stats-grid" id="statsGrid">
      <button type="button" class="stat-btn active" data-stat-filter="all">
        <span class="stat-num" id="statTotal">0</span>
        <span class="stat-lbl" id="lblStatTotal">Total</span>
      </button>
      <button type="button" class="stat-btn" data-stat-filter="unread">
        <span class="stat-num" id="statUnread">0</span>
        <span class="stat-lbl" id="lblStatUnread">Unread</span>
      </button>
      <button type="button" class="stat-btn" data-stat-filter="downloaded">
        <span class="stat-num" id="statDownloaded">0</span>
        <span class="stat-lbl" id="lblStatDownloaded">Downloaded</span>
      </button>
      <button type="button" class="stat-btn" data-stat-filter="processed">
        <span class="stat-num" id="statProcessed">0</span>
        <span class="stat-lbl" id="lblStatProcessed">Processed</span>
      </button>
    </div>

    <div class="card">
      <div class="row-between mb-10">
        <div class="row">
          <label class="toggle">
            <input id="autoSendToggle" type="checkbox">
            <span id="lblAutoSend">1-Tap Auto-Send when sharing from Android</span>
          </label>
          <select id="defaultAgentPref" class="status-select">
            <option value="all">Default: All Agents</option>
            <option value="antigravity">Default: Antigravity</option>
            <option value="codex">Default: Codex</option>
            <option value="claude">Default: Claude Code</option>
            <option value="cursor">Default: Cursor</option>
          </select>
        </div>
        <button type="button" class="sec sm" id="disconnectBtn">Disconnect</button>
      </div>

      <div class="row mb-8">
        <input id="newUrl" type="url" placeholder="Paste Instagram / YouTube / TikTok / X / LinkedIn / Threads / Reddit / GitHub / Article URL...">
        <select id="newAgent">
          <option value="all">Agent: All</option>
          <option value="antigravity">Antigravity</option>
          <option value="codex">Codex</option>
          <option value="claude">Claude Code</option>
          <option value="cursor">Cursor</option>
        </select>
        <select id="newIntent">
          <option value="apply">Apply to Project</option>
          <option value="learn">Learn &amp; Archive</option>
          <option value="skill">Turn into Skill</option>
          <option value="idea">Idea</option>
        </select>
      </div>
      <div class="row">
        <input id="newNote" type="text" placeholder="Optional note (e.g. 'Try this workflow in our backend')">
        <input id="newCollection" class="col-input" type="text" placeholder="Collection (e.g. backend, ai-skills)">
        <button type="button" id="addBtn">Send to Agent</button>
      </div>
    </div>

    <div class="card">
      <div class="row mb-12">
        <input id="searchInput" type="search" placeholder="Search URL, note, summary, tags...">
        <select id="filterPlatform">
          <option value="all">Platform: All</option>
          <option value="instagram">Instagram</option>
          <option value="youtube">YouTube</option>
          <option value="tiktok">TikTok</option>
          <option value="x">X (Twitter)</option>
          <option value="linkedin">LinkedIn</option>
          <option value="threads">Threads</option>
          <option value="reddit">Reddit</option>
          <option value="github">GitHub</option>
          <option value="article">Article</option>
        </select>
        <select id="filterStatus">
          <option value="all">Status: All</option>
          <option value="unread">Unread</option>
          <option value="downloaded">Downloaded</option>
          <option value="processed">Processed</option>
          <option value="archived">Archived</option>
        </select>
        <select id="filterAgent">
          <option value="all">Agent: All</option>
          <option value="antigravity">Antigravity</option>
          <option value="codex">Codex</option>
          <option value="claude">Claude Code</option>
          <option value="cursor">Cursor</option>
        </select>
        <select id="filterCollection">
          <option value="all">Collection: All</option>
        </select>
        <button type="button" class="star-btn" id="filterStarredBtn" aria-pressed="false" title="Starred only">☆</button>
        <button type="button" class="sec" id="digestBtn">All Summaries</button>
        <button type="button" class="sec" id="refreshBtn">Refresh</button>
        <button type="button" class="del" id="clearAllBtn">Clear Inbox</button>
      </div>
      <div id="digestCard" class="summary-box mb-12 hidden">
        <div class="row-between mb-8">
          <strong id="digestTitle">All Videos — Key Highlights Digest</strong>
          <span class="copy">
            <button type="button" class="copy-button" id="copyDigestBtn" command="--copy" commandfor="digestOutput">Copy All</button>
            <span class="tip" role="status"></span>
          </span>
        </div>
        <pre id="digestOutput" class="summary"></pre>
      </div>
      <div id="list" class="meta">Loading...</div>
    </div>
  </div>
</div>
<script nonce="${nonce}">
if ('serviceWorker' in navigator) {
  navigator.serviceWorker.register('/sw.js').catch(() => {});
}

const I18N = {
  tr: {
    sub: 'Kişisel çoklu platform, çoklu ajan gelen kutusu • Android PWA Share Target hazır',
    pwaTitle: 'Android\\'e Kur (Uygulama Mağazası Gerekmez)',
    pwaDesc: 'Ana Ekrana Ekle diyerek "Ajanına Yolla" seçeneğini Instagram, YouTube, TikTok, X ve Threads Paylaş menüsüne ekle.',
    installBtn: 'Uygulamayı Kur',
    tokenPh: 'INGEST_TOKEN yapıştır (yalnızca bu cihazda saklanır)',
    connectBtn: 'Bağlan',
    authTip: 'İpucu: Android Chrome\\'da bir kez bağlanıp "Uygulamayı Kur" (veya Ana Ekrana Ekle) demen yeterli.',
    autoSend: 'Android paylaşımında tek tık otomatik gönder',
    disconnect: 'Bağlantıyı Kes',
    urlPh: 'Instagram / YouTube / TikTok / X / LinkedIn / Threads / Reddit linki yapıştır...',
    notePh: 'İsteğe bağlı not (ör. "Bunu backend projesine uyarla")',
    addBtn: 'Ajanına Yolla',
    searchPh: 'Link, not, özet veya etiket ara...',
    refresh: 'Yenile',
    clearAll: 'Tümünü Temizle',
    confirmClearAll: 'Bulut gelen kutusundaki TÜM kayıtlar kalıcı olarak silinsin mi?',
    empty: 'Henüz kayıt yok. Telefonundan bir video paylaş veya yukarıdan link ekle!',
    loading: 'Yükleniyor...',
    statTotal: 'Toplam',
    statUnread: 'Okunmamış',
    statDownloaded: 'İndirilen',
    statProcessed: 'İşlenen',
    copySummary: 'Özeti Kopyala',
    copied: 'Kopyalandı',
    copyFailed: 'Kopyalanamadı',
    deleteBtn: 'Sil',
    notePrefix: 'Not: ',
    tagsPrefix: ' • etiketler: ',
    intentPrefix: ' • amaç: ',
    keyPointsLabel: 'Önemli Kısımlar:',
    projectFitLabel: 'Projeye Uyarlama: ',
    digestBtn: 'Tüm Özetler',
    digestTitle: 'Tüm Videolar — Önemli Kısımlar Özeti',
    copyAll: 'Hepsini Kopyala',
    unauth: 'Yetkisiz erişim: INGEST_TOKEN değerini kontrol edin.'
  },
  en: {
    sub: 'Personal multi-platform, multi-agent inbox • Android PWA Share Target ready',
    pwaTitle: 'Install on Android (No App Store Needed)',
    pwaDesc: 'Add to Home Screen so "Ajanına Yolla" appears directly inside Instagram, YouTube, TikTok, X & Threads Share menus.',
    installBtn: 'Install App',
    tokenPh: 'Paste your INGEST_TOKEN (saved locally on this device)',
    connectBtn: 'Connect',
    authTip: 'Tip: On Android Chrome, connect once and tap Install App (or Chrome menu → Add to Home screen).',
    autoSend: '1-Tap Auto-Send when sharing from Android',
    disconnect: 'Disconnect',
    urlPh: 'Paste Instagram / YouTube / TikTok / X / LinkedIn / Threads / Reddit URL...',
    notePh: 'Optional note (e.g. "Try this workflow in our backend")',
    addBtn: 'Send to Agent',
    searchPh: 'Search URL, note, summary, tags...',
    refresh: 'Refresh',
    clearAll: 'Clear Inbox',
    confirmClearAll: 'Permanently delete ALL items from your cloud inbox?',
    empty: 'No items yet. Share a video from your phone or paste a link above!',
    loading: 'Loading...',
    statTotal: 'Total',
    statUnread: 'Unread',
    statDownloaded: 'Downloaded',
    statProcessed: 'Processed',
    copySummary: 'Copy Summary',
    copied: 'Copied',
    copyFailed: 'Copy failed',
    deleteBtn: 'Delete',
    notePrefix: 'Note: ',
    tagsPrefix: ' • tags: ',
    intentPrefix: ' • intent: ',
    keyPointsLabel: 'Key Highlights:',
    projectFitLabel: 'Project Fit: ',
    digestBtn: 'All Summaries',
    digestTitle: 'All Videos — Key Highlights Digest',
    copyAll: 'Copy All',
    unauth: 'Unauthorized: check your INGEST_TOKEN.'
  }
};

function detectLang() {
  const saved = localStorage.getItem('s2a_lang');
  if (saved === 'tr' || saved === 'en') return saved;
  return (navigator.language || '').toLowerCase().startsWith('tr') ? 'tr' : 'en';
}
let lang = detectLang();
function t(key) { return (I18N[lang] && I18N[lang][key]) || I18N.en[key] || key; }

function applyLang() {
  document.documentElement.lang = lang;
  document.getElementById('langBtn').textContent = lang === 'tr' ? 'EN' : 'TR';
  document.getElementById('subTitle').textContent = t('sub');
  document.getElementById('pwaTitle').textContent = t('pwaTitle');
  document.getElementById('pwaDesc').textContent = t('pwaDesc');
  document.getElementById('installBtn').textContent = t('installBtn');
  document.getElementById('token').placeholder = t('tokenPh');
  document.getElementById('connectBtn').textContent = t('connectBtn');
  document.getElementById('authTip').textContent = t('authTip');
  document.getElementById('lblAutoSend').textContent = t('autoSend');
  document.getElementById('disconnectBtn').textContent = t('disconnect');
  document.getElementById('newUrl').placeholder = t('urlPh');
  document.getElementById('newNote').placeholder = t('notePh');
  document.getElementById('addBtn').textContent = t('addBtn');
  document.getElementById('searchInput').placeholder = t('searchPh');
  document.getElementById('refreshBtn').textContent = t('refresh');
  document.getElementById('clearAllBtn').textContent = t('clearAll');
  document.getElementById('digestBtn').textContent = t('digestBtn');
  document.getElementById('digestTitle').textContent = t('digestTitle');
  document.getElementById('copyDigestBtn').textContent = t('copyAll');
  document.getElementById('lblStatTotal').textContent = t('statTotal');
  document.getElementById('lblStatUnread').textContent = t('statUnread');
  document.getElementById('lblStatDownloaded').textContent = t('statDownloaded');
  document.getElementById('lblStatProcessed').textContent = t('statProcessed');
}

let deferredPrompt = null;
window.addEventListener('beforeinstallprompt', (e) => {
  e.preventDefault();
  deferredPrompt = e;
  document.getElementById('pwaCard').classList.remove('hidden');
});
document.getElementById('installBtn').addEventListener('click', async () => {
  if (!deferredPrompt) return;
  deferredPrompt.prompt();
  await deferredPrompt.userChoice;
  deferredPrompt = null;
  document.getElementById('pwaCard').classList.add('hidden');
});

// One-tap phone onboarding via #token=... fragment (never sent to server; scrubbed immediately)
if (location.hash && location.hash.includes('token=')) {
  const params = new URLSearchParams(location.hash.slice(1));
  const hashToken = (params.get('token') || '').trim();
  if (hashToken) {
    localStorage.setItem('s2a_token', hashToken);
    history.replaceState(null, '', location.pathname + location.search);
  }
}

const tokenInput = document.getElementById('token');
const authCard = document.getElementById('authCard');
const appEl = document.getElementById('app');
const listEl = document.getElementById('list');
const filterStatusEl = document.getElementById('filterStatus');
const filterPlatformEl = document.getElementById('filterPlatform');
const filterAgentEl = document.getElementById('filterAgent');
const searchInputEl = document.getElementById('searchInput');

function getToken() { return localStorage.getItem('s2a_token') || ''; }
function safeHttpUrl(raw) {
  try {
    const parsed = new URL(raw);
    if (parsed.protocol === 'http:' || parsed.protocol === 'https:') return parsed.href;
  } catch {}
  return '';
}

function loadPrefs() {
  document.getElementById('autoSendToggle').checked = localStorage.getItem('s2a_auto_send') === '1';
  document.getElementById('defaultAgentPref').value = localStorage.getItem('s2a_default_agent') || 'all';
}
function savePrefs() {
  localStorage.setItem('s2a_auto_send', document.getElementById('autoSendToggle').checked ? '1' : '0');
  localStorage.setItem('s2a_default_agent', document.getElementById('defaultAgentPref').value);
}
function disconnect() {
  localStorage.removeItem('s2a_token');
  appEl.classList.add('hidden');
  authCard.classList.remove('hidden');
  tokenInput.value = '';
}
function showConnected() {
  authCard.classList.add('hidden');
  appEl.classList.remove('hidden');
  loadPrefs();
  refreshAll();
}

let authAlertShown = false;
async function api(path, opts = {}) {
  const res = await fetch(path, {
    ...opts,
    headers: {
      'Authorization': 'Bearer ' + getToken(),
      'Content-Type': 'application/json',
      ...(opts.headers || {})
    }
  });
  if (res.status === 401) {
    if (!authAlertShown) {
      authAlertShown = true;
      alert(t('unauth'));
      setTimeout(() => { authAlertShown = false; }, 1000);
    }
    disconnect();
    throw new Error('401');
  }
  const data = await res.json();
  if (!res.ok) {
    throw new Error((data && data.error) || ('HTTP ' + res.status));
  }
  return data;
}

// Accessible copy-button logic (Invoker Commands + progressive fallback + live region feedback)
const copyTimers = new WeakMap();
let lastCopyAnnouncement = '';
function reportCopy(button, ok) {
  const tip = button.nextElementSibling;
  clearTimeout(copyTimers.get(button));
  button.removeAttribute('data-copied');
  button.removeAttribute('data-failed');
  let msg = ok ? t('copied') : t('copyFailed');
  if (msg === lastCopyAnnouncement) msg += '\\u00A0';
  lastCopyAnnouncement = msg;
  if (tip) tip.textContent = '';
  void button.offsetWidth;
  button.setAttribute(ok ? 'data-copied' : 'data-failed', '');
  requestAnimationFrame(() => { if (tip) tip.textContent = msg; });
  copyTimers.set(button, setTimeout(() => {
    button.removeAttribute('data-copied');
    button.removeAttribute('data-failed');
    if (tip) tip.textContent = '';
  }, 2000));
}
async function copyFromTarget(button, target) {
  const text = target.innerText ? target.innerText.trim() : (target.textContent || '').trim();
  if (!text) return;
  try {
    await navigator.clipboard.writeText(text);
    reportCopy(button, true);
  } catch {
    reportCopy(button, false);
  }
}
if ('CommandEvent' in window) {
  document.addEventListener('command', (event) => {
    if (event.command === '--copy') copyFromTarget(event.source, event.target);
  }, true);
} else {
  document.addEventListener('click', (event) => {
    if (event.defaultPrevented) return;
    const button = event.target.closest('button[command="--copy"]');
    if (!button) return;
    const target = document.getElementById(button.getAttribute('commandfor') || '');
    if (target) copyFromTarget(button, target);
  });
}

function updateStatHighlight() {
  const active = filterStatusEl.value;
  document.querySelectorAll('.stat-btn').forEach((btn) => {
    btn.classList.toggle('active', btn.dataset.statFilter === active);
  });
}

const filterCollectionEl = document.getElementById('filterCollection');
const filterStarredBtn = document.getElementById('filterStarredBtn');
let starredOnly = false;

async function loadStats() {
  try {
    const st = await api('/inbox/stats');
    document.getElementById('statTotal').textContent = String(st.total || 0);
    document.getElementById('statUnread').textContent = String((st.by_status && st.by_status.unread) || 0);
    document.getElementById('statDownloaded').textContent = String((st.by_status && st.by_status.downloaded) || 0);
    document.getElementById('statProcessed').textContent = String((st.by_status && st.by_status.processed) || 0);

    const prevCol = filterCollectionEl.value;
    filterCollectionEl.replaceChildren();
    const allOpt = document.createElement('option');
    allOpt.value = 'all';
    allOpt.textContent = lang === 'tr' ? 'Koleksiyon: Tümü' : 'Collection: All';
    filterCollectionEl.append(allOpt);
    const cols = st.by_collection || {};
    for (const [colName, cnt] of Object.entries(cols)) {
      const opt = document.createElement('option');
      opt.value = colName;
      opt.textContent = colName + ' (' + cnt + ')';
      filterCollectionEl.append(opt);
    }
    if ([...filterCollectionEl.options].some((o) => o.value === prevCol)) {
      filterCollectionEl.value = prevCol;
    }
  } catch {}
}

function renderItemCard(it) {
  const card = document.createElement('div');
  card.className = 'item';

  const topRow = document.createElement('div');
  topRow.className = 'row-between';

  const pills = document.createElement('div');
  const pPlat = document.createElement('span');
  pPlat.className = 'pill';
  pPlat.textContent = it.platform || 'other';
  const pAgent = document.createElement('span');
  pAgent.className = 'pill agent';
  pAgent.textContent = '@' + (it.target_agent || 'all');
  const pStatus = document.createElement('span');
  pStatus.className = 'pill status';
  pStatus.textContent = it.status || 'unread';
  pills.append(pPlat, pAgent, pStatus);

  if (it.collection) {
    const pCol = document.createElement('span');
    pCol.className = 'pill col';
    pCol.textContent = '#' + it.collection;
    pills.append(pCol);
  }

  const actions = document.createElement('div');
  actions.className = 'row';

  const isStarred = Boolean(it.starred);
  const starBtn = document.createElement('button');
  starBtn.type = 'button';
  starBtn.className = 'star-btn' + (isStarred ? ' starred' : '');
  starBtn.setAttribute('aria-pressed', String(isStarred));
  starBtn.setAttribute('aria-label', isStarred ? 'Unstar' : 'Star');
  starBtn.textContent = isStarred ? '★' : '☆';
  starBtn.addEventListener('click', async () => {
    await api('/inbox/' + encodeURIComponent(it.id), {
      method: 'PATCH',
      body: JSON.stringify({ starred: !isStarred })
    });
    refreshAll();
  });

  const statusSel = document.createElement('select');
  statusSel.className = 'status-select';
  statusSel.setAttribute('aria-label', 'Status');
  for (const s of ['unread', 'downloaded', 'processed', 'archived']) {
    const opt = document.createElement('option');
    opt.value = s;
    opt.textContent = s;
    if (s === it.status) opt.selected = true;
    statusSel.append(opt);
  }
  statusSel.addEventListener('change', async () => {
    await api('/inbox/' + encodeURIComponent(it.id), {
      method: 'PATCH',
      body: JSON.stringify({ status: statusSel.value })
    });
    refreshAll();
  });

  const delBtn = document.createElement('button');
  delBtn.type = 'button';
  delBtn.className = 'del';
  delBtn.textContent = t('deleteBtn');
  delBtn.addEventListener('click', async () => {
    await api('/inbox/' + encodeURIComponent(it.id), { method: 'DELETE' });
    refreshAll();
  });
  actions.append(starBtn, statusSel, delBtn);
  topRow.append(pills, actions);
  card.append(topRow);

  const urlWrap = document.createElement('div');
  urlWrap.className = 'mt-6';
  const safeHref = safeHttpUrl(it.url || '');
  if (safeHref) {
    const link = document.createElement('a');
    link.href = safeHref;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    link.textContent = it.url;
    urlWrap.append(link);
  } else {
    urlWrap.textContent = it.url || '';
  }
  card.append(urlWrap);

  if (it.note) {
    const noteEl = document.createElement('div');
    noteEl.className = 'meta';
    noteEl.textContent = t('notePrefix') + it.note;
    card.append(noteEl);
  }

  if (it.summary || it.key_points || it.project_applicability) {
    const sumBox = document.createElement('div');
    sumBox.className = 'summary-box';
    const sumId = 'sum-' + String(it.id).replace(/[^a-zA-Z0-9_-]/g, '');
    const sumContent = document.createElement('div');
    sumContent.id = sumId;

    if (it.summary) {
      const sumText = document.createElement('div');
      sumText.className = 'summary';
      sumText.textContent = it.summary;
      sumContent.append(sumText);
    }

    if (it.key_points) {
      const kpHead = document.createElement('div');
      kpHead.className = 'meta';
      kpHead.textContent = t('keyPointsLabel');
      const kpText = document.createElement('div');
      kpText.className = 'summary';
      kpText.textContent = it.key_points;
      sumContent.append(kpHead, kpText);
    }

    if (it.project_applicability) {
      const appEl = document.createElement('div');
      appEl.className = 'meta';
      appEl.textContent = t('projectFitLabel') + it.project_applicability;
      sumContent.append(appEl);
    }

    const copyWrap = document.createElement('div');
    copyWrap.className = 'copy mt-6';
    const copyBtn = document.createElement('button');
    copyBtn.type = 'button';
    copyBtn.className = 'copy-button';
    copyBtn.setAttribute('command', '--copy');
    copyBtn.setAttribute('commandfor', sumId);
    copyBtn.textContent = t('copySummary');
    const tip = document.createElement('span');
    tip.className = 'tip';
    tip.setAttribute('role', 'status');
    copyWrap.append(copyBtn, tip);

    sumBox.append(sumContent, copyWrap);
    card.append(sumBox);
  }

  if (it.extracted_resources && it.extracted_resources !== '{}') {
    try {
      const parsedRes = typeof it.extracted_resources === 'string'
        ? JSON.parse(it.extracted_resources)
        : it.extracted_resources;
      const repos = (parsedRes && parsedRes.repos) || [];
      const pkgs = (parsedRes && parsedRes.packages) || [];
      if (repos.length > 0 || pkgs.length > 0) {
        const resRow = document.createElement('div');
        resRow.className = 'row mt-6';
        for (const repoUrl of repos.slice(0, 4)) {
          const safeRepo = safeHttpUrl(repoUrl);
          if (!safeRepo) continue;
          const a = document.createElement('a');
          a.className = 'pill res';
          a.href = safeRepo;
          a.target = '_blank';
          a.rel = 'noopener noreferrer';
          try {
            const u = new URL(safeRepo);
            a.textContent = 'gh:' + u.pathname.replace(/^\\//, '');
          } catch {
            a.textContent = safeRepo;
          }
          resRow.append(a);
        }
        for (const pkg of pkgs.slice(0, 5)) {
          const span = document.createElement('span');
          span.className = 'pill res';
          span.textContent = 'pkg:' + pkg;
          resRow.append(span);
        }
        if (resRow.childNodes.length > 0) card.append(resRow);
      }
    } catch {}
  }

  const meta = document.createElement('div');
  meta.className = 'meta';
  meta.textContent = (it.created_at || '') + t('intentPrefix') + (it.intent || 'apply') + (it.tags ? t('tagsPrefix') + it.tags : '');
  card.append(meta);

  return card;
}

function buildDigestText(items) {
  if (!items || items.length === 0) return t('empty');
  return items.map((it, idx) => {
    const starPrefix = it.starred ? '★ ' : '';
    const colSuffix = it.collection ? ' [#' + it.collection + ']' : '';
    const lines = [
      (idx + 1) + '. ' + starPrefix + '[' + (it.platform || 'video') + '] @' + (it.target_agent || 'all') + ' (' + (it.status || 'unread') + ')' + colSuffix + ' — ' + (it.url || '')
    ];
    if (it.note) lines.push('   ' + t('notePrefix') + it.note);
    if (it.summary) lines.push('   ' + it.summary);
    if (it.key_points) lines.push('   ' + t('keyPointsLabel') + '\\n   ' + it.key_points.replace(/\\n/g, '\\n   '));
    if (it.project_applicability) lines.push('   ' + t('projectFitLabel') + it.project_applicability);
    if (it.tags) lines.push('   Tags: ' + it.tags);
    return lines.join('\\n');
  }).join('\\n\\n');
}

let lastLoadedItems = [];

async function loadItems() {
  updateStatHighlight();
  const params = new URLSearchParams({
    status: filterStatusEl.value,
    platform: filterPlatformEl.value,
    agent: filterAgentEl.value,
    collection: filterCollectionEl.value,
    limit: '50'
  });
  if (starredOnly) params.set('starred', 'true');
  const q = searchInputEl.value.trim();
  if (q) params.set('q', q);

  const data = await api('/inbox?' + params.toString());
  lastLoadedItems = data.items || [];
  document.getElementById('digestOutput').textContent = buildDigestText(lastLoadedItems);
  listEl.replaceChildren();
  if (lastLoadedItems.length === 0) {
    const empty = document.createElement('p');
    empty.className = 'meta';
    empty.textContent = t('empty');
    listEl.append(empty);
    return;
  }
  const frag = document.createDocumentFragment();
  for (const it of lastLoadedItems) {
    frag.append(renderItemCard(it));
  }
  listEl.append(frag);
}

async function refreshAll() {
  await Promise.all([loadStats(), loadItems()]);
}

document.getElementById('digestBtn').addEventListener('click', () => {
  const card = document.getElementById('digestCard');
  card.classList.toggle('hidden');
  document.getElementById('digestOutput').textContent = buildDigestText(lastLoadedItems);
});

filterStarredBtn.addEventListener('click', () => {
  starredOnly = !starredOnly;
  filterStarredBtn.classList.toggle('starred', starredOnly);
  filterStarredBtn.setAttribute('aria-pressed', String(starredOnly));
  filterStarredBtn.textContent = starredOnly ? '★' : '☆';
  loadItems();
});

document.getElementById('langBtn').addEventListener('click', () => {
  lang = lang === 'tr' ? 'en' : 'tr';
  localStorage.setItem('s2a_lang', lang);
  applyLang();
  if (getToken()) refreshAll();
});
document.getElementById('connectBtn').addEventListener('click', () => {
  const v = tokenInput.value.trim();
  if (!v) return;
  localStorage.setItem('s2a_token', v);
  showConnected();
});
document.getElementById('disconnectBtn').addEventListener('click', disconnect);
document.getElementById('autoSendToggle').addEventListener('change', savePrefs);
document.getElementById('defaultAgentPref').addEventListener('change', savePrefs);
document.getElementById('refreshBtn').addEventListener('click', refreshAll);
document.getElementById('clearAllBtn').addEventListener('click', async () => {
  if (!confirm(t('confirmClearAll'))) return;
  await api('/inbox?confirm=true', { method: 'DELETE' });
  refreshAll();
});
filterStatusEl.addEventListener('change', loadItems);
filterPlatformEl.addEventListener('change', loadItems);
filterAgentEl.addEventListener('change', loadItems);
filterCollectionEl.addEventListener('change', loadItems);

let searchTimer = null;
searchInputEl.addEventListener('input', () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(loadItems, 250);
});

document.querySelectorAll('.stat-btn').forEach((btn) => {
  btn.addEventListener('click', () => {
    filterStatusEl.value = btn.dataset.statFilter || 'all';
    loadItems();
  });
});

document.getElementById('addBtn').addEventListener('click', async () => {
  const url = document.getElementById('newUrl').value.trim();
  if (!url) return;
  await api('/inbox', {
    method: 'POST',
    body: JSON.stringify({
      url,
      target_agent: document.getElementById('newAgent').value,
      intent: document.getElementById('newIntent').value,
      note: document.getElementById('newNote').value.trim(),
      collection: document.getElementById('newCollection').value.trim(),
      source: 'web-dashboard'
    })
  });
  document.getElementById('newUrl').value = '';
  document.getElementById('newNote').value = '';
  refreshAll();
});

applyLang();
if (getToken()) { showConnected(); }
</script>
</body>
</html>`;
	return new Response(html, {
		status: 200,
		headers: htmlSecurityHeaders(nonce),
	});
}

export function renderShareTargetHtml(): Response {
	const nonce = generateNonce();
	const html = `<!doctype html>
<html lang="tr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#0d1117">
<link rel="manifest" href="/manifest.webmanifest">
<link rel="icon" type="image/png" href="/icon-192.png">
<title>Ajanına Yolla</title>
<style nonce="${nonce}">${SHARED_STYLES}</style>
</head>
<body>
<div class="wrap">
  <div class="header">
    <div class="header-left">
      <img class="logo" src="/icon-192.png" alt="send-to-agent icon">
      <div>
        <h1>Ajanına Yolla</h1>
        <p class="sub">Share directly to your AI coding agent</p>
      </div>
    </div>
  </div>

  <div id="okBox" class="ok-banner hidden" role="status"></div>
  <div id="errBox" class="err-banner hidden" role="alert"></div>

  <div id="tokenBox" class="card hidden">
    <div class="mb-8"><strong>First-time setup:</strong> paste your personal <code>INGEST_TOKEN</code> once.</div>
    <div class="row">
      <input id="tokenInput" type="password" autocomplete="off" placeholder="INGEST_TOKEN">
      <button type="button" id="saveTokenBtn">Save</button>
    </div>
  </div>

  <div id="shareCard" class="card">
    <div class="meta mb-8">Shared link / text</div>
    <textarea id="sharedText" rows="2" placeholder="Paste or share a video link..."></textarea>

    <div class="meta mt-12">Choose target AI agent</div>
    <div class="agent-grid" id="agentGrid">
      <button type="button" class="agent-btn" data-agent="all">All Agents</button>
      <button type="button" class="agent-btn" data-agent="antigravity">Antigravity</button>
      <button type="button" class="agent-btn" data-agent="codex">Codex</button>
      <button type="button" class="agent-btn" data-agent="claude">Claude Code</button>
      <button type="button" class="agent-btn" data-agent="cursor">Cursor</button>
    </div>

    <div class="row mt-10">
      <select id="intentSelect">
        <option value="apply">Apply to Project</option>
        <option value="learn">Learn &amp; Archive</option>
        <option value="skill">Turn into Skill</option>
        <option value="idea">Idea</option>
      </select>
      <input id="collectionInput" class="col-input" type="text" placeholder="Collection (e.g. ai-skills)">
    </div>

    <div class="row mt-6">
      <input id="noteInput" type="text" placeholder="Optional note for your agent...">
    </div>

    <div class="row mt-6" id="quickChips">
      <button type="button" class="chip-btn" data-intent="skill" data-note="Bunu projeye uygun skill olarak kur">Skill yap</button>
      <button type="button" class="chip-btn" data-intent="apply" data-note="Bu özelliği aktif projeye uyarla">Projeye uyarla</button>
      <button type="button" class="chip-btn" data-intent="learn" data-note="Önemli kısımları özetle ve arşivle">Özetle &amp; arşivle</button>
      <button type="button" class="chip-btn" data-intent="idea" data-note="Sonra incele — fikir bankası">Sonra incele</button>
    </div>

    <div class="row mt-14">
      <button type="button" id="sendBtn" class="flex-1">Ajanına Yolla / Send to Agent</button>
      <a href="/" class="btn-link">Inbox</a>
    </div>
  </div>
</div>
<script nonce="${nonce}">
if ('serviceWorker' in navigator) {
  navigator.serviceWorker.register('/sw.js').catch(() => {});
}
const qs = new URLSearchParams(location.search);
const parts = [qs.get('url'), qs.get('text'), qs.get('title')].filter(Boolean);
const combined = Array.from(new Set(parts)).join(' ').trim();
document.getElementById('sharedText').value = combined;

let selectedAgent = localStorage.getItem('s2a_default_agent') || 'all';
function pickAgent(ag) {
  selectedAgent = ag;
  document.querySelectorAll('.agent-btn').forEach((btn) => {
    btn.classList.toggle('active', btn.dataset.agent === ag);
  });
}
document.querySelectorAll('.agent-btn').forEach((btn) => {
  btn.addEventListener('click', () => pickAgent(btn.dataset.agent || 'all'));
});
pickAgent(selectedAgent);

document.querySelectorAll('.chip-btn').forEach((chip) => {
  chip.addEventListener('click', () => {
    if (chip.dataset.intent) document.getElementById('intentSelect').value = chip.dataset.intent;
    if (chip.dataset.note) document.getElementById('noteInput').value = chip.dataset.note;
  });
});

function getToken() { return localStorage.getItem('s2a_token') || ''; }
function refreshAuthUi() {
  document.getElementById('tokenBox').classList.toggle('hidden', Boolean(getToken()));
}

async function sendNow() {
  const okBox = document.getElementById('okBox');
  const errBox = document.getElementById('errBox');
  okBox.classList.add('hidden');
  errBox.classList.add('hidden');

  const token = getToken();
  if (!token) {
    refreshAuthUi();
    errBox.textContent = 'Please save your INGEST_TOKEN above first.';
    errBox.classList.remove('hidden');
    return;
  }
  const text = document.getElementById('sharedText').value.trim();
  if (!text) {
    errBox.textContent = 'No URL found to send.';
    errBox.classList.remove('hidden');
    return;
  }
  const btn = document.getElementById('sendBtn');
  btn.disabled = true;
  btn.textContent = 'Sending...';
  try {
    const res = await fetch('/inbox', {
      method: 'POST',
      headers: {
        'Authorization': 'Bearer ' + token,
        'Content-Type': 'application/json'
      },
      body: JSON.stringify({
        text,
        note: document.getElementById('noteInput').value.trim(),
        collection: document.getElementById('collectionInput').value.trim(),
        target_agent: selectedAgent,
        intent: document.getElementById('intentSelect').value,
        source: 'android-pwa'
      })
    });
    const data = await res.json();
    if (!res.ok) {
      if (res.status === 401) {
        localStorage.removeItem('s2a_token');
        refreshAuthUi();
      }
      throw new Error(data.error || ('HTTP ' + res.status));
    }
    const platform = (data.item && data.item.platform) ? data.item.platform : 'item';
    okBox.textContent = 'Sent to @' + selectedAgent + ' (' + platform + ')! ✓';
    okBox.classList.remove('hidden');
    btn.textContent = 'Sent ✓';
  } catch (e) {
    errBox.textContent = 'Error: ' + (e && e.message ? e.message : String(e));
    errBox.classList.remove('hidden');
    btn.disabled = false;
    btn.textContent = 'Ajanına Yolla / Send to Agent';
  }
}

document.getElementById('saveTokenBtn').addEventListener('click', () => {
  const val = document.getElementById('tokenInput').value.trim();
  if (!val) return;
  localStorage.setItem('s2a_token', val);
  refreshAuthUi();
  if (document.getElementById('sharedText').value.trim()) {
    sendNow();
  }
});
document.getElementById('sendBtn').addEventListener('click', sendNow);

refreshAuthUi();
const isStandalonePwa = Boolean(
  (window.matchMedia && window.matchMedia('(display-mode: standalone)').matches) ||
  window.navigator.standalone === true
);
if (isStandalonePwa && getToken() && combined && localStorage.getItem('s2a_auto_send') === '1') {
  sendNow();
}
</script>
</body>
</html>`;
	return new Response(html, {
		status: 200,
		headers: htmlSecurityHeaders(nonce),
	});
}
