import { ICON_192_BASE64, ICON_512_BASE64 } from "./pwa_icons.ts";

function decodeBase64ToBytes(b64: string): Uint8Array {
	const binary = atob(b64);
	const bytes = new Uint8Array(binary.length);
	for (let i = 0; i < binary.length; i++) {
		bytes[i] = binary.charCodeAt(i);
	}
	return bytes;
}

export function renderIconPng(size: 192 | 512): Response {
	const bytes = decodeBase64ToBytes(size === 192 ? ICON_192_BASE64 : ICON_512_BASE64);
	return new Response(bytes, {
		status: 200,
		headers: {
			"Content-Type": "image/png",
			"Cache-Control": "public, max-age=86400",
		},
	});
}

export function renderManifest(): Response {
	const manifest = {
		id: "/",
		name: "Ajanına Yolla — send-to-agent",
		short_name: "Ajanına Yolla",
		description:
			"Send Instagram Reels, YouTube Shorts, TikTok, X, and LinkedIn videos straight to your AI coding agents.",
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
		},
	});
}

const SHARED_STYLES = `
  :root { color-scheme: dark; }
  * { box-sizing: border-box; }
  body { margin: 0; font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif; background: #0d1117; color: #e6edf3; }
  .wrap { max-width: 820px; margin: 0 auto; padding: 20px 16px 64px; }
  .header { display: flex; align-items: center; gap: 12px; margin-bottom: 14px; }
  .logo { width: 44px; height: 44px; border-radius: 12px; }
  h1 { margin: 0; font-size: 22px; }
  .sub { color: #8b949e; margin: 2px 0 0; font-size: 13px; }
  .card { background: #161b22; border: 1px solid #30363d; border-radius: 14px; padding: 16px; margin-bottom: 14px; }
  .card.accent { border-color: #10b981; background: linear-gradient(180deg, #0d241f 0%, #161b22 100%); }
  .row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
  input, select, button, textarea { font: inherit; border-radius: 10px; border: 1px solid #30363d; padding: 10px 12px; background: #0d1117; color: #e6edf3; }
  input, textarea { flex: 1; min-width: 180px; }
  button { background: #10b981; border-color: #10b981; color: #052e16; font-weight: 700; cursor: pointer; }
  button:disabled { opacity: 0.5; cursor: not-allowed; }
  button.sec { background: #21262d; border-color: #30363d; color: #e6edf3; font-weight: 600; }
  button.del { background: transparent; border-color: #f85149; color: #f85149; padding: 5px 10px; font-size: 12px; }
  .agent-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(120px, 1fr)); gap: 8px; margin: 10px 0; }
  .agent-btn { background: #21262d; border: 1px solid #30363d; color: #e6edf3; padding: 12px 10px; border-radius: 10px; text-align: center; font-weight: 600; cursor: pointer; }
  .agent-btn.active { background: #064e3b; border-color: #10b981; color: #a7f3d0; }
  .item { border-top: 1px solid #21262d; padding: 12px 0; }
  .item:first-child { border-top: none; }
  .pill { display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 12px; margin-right: 6px; background: #21262d; color: #79c0ff; }
  .pill.agent { color: #34d399; }
  .pill.status { color: #fbbf24; }
  a { color: #58a6ff; text-decoration: none; word-break: break-all; }
  .meta { font-size: 13px; color: #8b949e; margin-top: 6px; }
  .summary { margin-top: 8px; font-size: 14px; line-height: 1.5; color: #c9d1d9; white-space: pre-wrap; }
  .ok-banner { background: #064e3b; border: 1px solid #10b981; color: #d1fae5; border-radius: 12px; padding: 14px; font-weight: 600; text-align: center; margin-bottom: 12px; }
  .err-banner { background: #3b1219; border: 1px solid #f85149; color: #ffdcd7; border-radius: 12px; padding: 12px; font-size: 14px; margin-bottom: 12px; }
  label.toggle { display: flex; align-items: center; gap: 8px; font-size: 13px; color: #c9d1d9; cursor: pointer; }
  label.toggle input { flex: 0; min-width: auto; width: 16px; height: 16px; }
`;

export function renderDashboardHtml(): Response {
	const html = `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#0d1117">
<link rel="manifest" href="/manifest.webmanifest">
<link rel="icon" type="image/png" href="/icon-192.png">
<link rel="apple-touch-icon" href="/icon-192.png">
<title>Ajanına Yolla — send-to-agent</title>
<style>${SHARED_STYLES}</style>
</head>
<body>
<div class="wrap">
  <div class="header">
    <img class="logo" src="/icon-192.png" alt="send-to-agent icon">
    <div>
      <h1>Ajanına Yolla (send-to-agent)</h1>
      <p class="sub">Personal multi-platform, multi-agent inbox • Android PWA Share Target ready</p>
    </div>
  </div>

  <div id="pwaCard" class="card accent" style="display:none">
    <div class="row" style="justify-content:space-between">
      <div>
        <strong>Install on Android (No App Store Needed)</strong>
        <div class="meta" style="margin-top:2px">Add to Home Screen so "Ajanına Yolla" appears directly inside Instagram, YouTube, TikTok &amp; X Share menus.</div>
      </div>
      <button id="installBtn" onclick="installPwa()">Install App</button>
    </div>
  </div>

  <div id="authCard" class="card">
    <div class="row">
      <input id="token" type="password" placeholder="Paste your INGEST_TOKEN (saved locally on this device)">
      <button onclick="saveToken()">Connect</button>
    </div>
    <div class="meta">Tip: On Android Chrome, connect once and tap <strong>Install App</strong> (or Chrome menu → <em>Add to Home screen</em>). No extra mobile app required!</div>
  </div>

  <div id="app" style="display:none">
    <div class="card">
      <div class="row" style="justify-content:space-between;margin-bottom:10px">
        <div class="row">
          <label class="toggle">
            <input id="autoSendToggle" type="checkbox" onchange="savePrefs()">
            1-Tap Auto-Send when sharing from Android
          </label>
          <select id="defaultAgentPref" onchange="savePrefs()" style="padding:6px 10px;font-size:13px">
            <option value="all">Default: All Agents</option>
            <option value="antigravity">Default: Antigravity</option>
            <option value="codex">Default: Codex</option>
            <option value="claude">Default: Claude Code</option>
            <option value="cursor">Default: Cursor</option>
          </select>
        </div>
        <button class="sec" onclick="disconnect()" style="padding:6px 10px;font-size:12px">Disconnect</button>
      </div>

      <div class="row" style="margin-bottom:8px">
        <input id="newUrl" placeholder="Paste Instagram / YouTube / TikTok / X / LinkedIn URL...">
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
        <input id="newNote" placeholder="Optional note (e.g. 'Try this workflow in our backend')">
        <button onclick="addItem()">Send to Agent</button>
      </div>
    </div>

    <div class="card">
      <div class="row" style="margin-bottom:12px">
        <select id="filterStatus" onchange="loadItems()">
          <option value="all">Status: All</option>
          <option value="unread">Unread</option>
          <option value="downloaded">Downloaded</option>
          <option value="processed">Processed</option>
          <option value="archived">Archived</option>
        </select>
        <select id="filterAgent" onchange="loadItems()">
          <option value="all">Agent: All</option>
          <option value="antigravity">Antigravity</option>
          <option value="codex">Codex</option>
          <option value="claude">Claude Code</option>
          <option value="cursor">Cursor</option>
        </select>
        <button class="sec" onclick="loadItems()">Refresh</button>
      </div>
      <div id="list">Loading...</div>
    </div>
  </div>
</div>
<script>
if ('serviceWorker' in navigator) {
  navigator.serviceWorker.register('/sw.js').catch(() => {});
}
let deferredPrompt = null;
window.addEventListener('beforeinstallprompt', (e) => {
  e.preventDefault();
  deferredPrompt = e;
  document.getElementById('pwaCard').style.display = 'block';
});
async function installPwa() {
  if (!deferredPrompt) return;
  deferredPrompt.prompt();
  await deferredPrompt.userChoice;
  deferredPrompt = null;
  document.getElementById('pwaCard').style.display = 'none';
}

// Allow one-tap phone onboarding via #token=... fragment (never sent to server; scrubbed immediately)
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

function getToken() { return localStorage.getItem('s2a_token') || ''; }
function loadPrefs() {
  document.getElementById('autoSendToggle').checked = localStorage.getItem('s2a_auto_send') === '1';
  document.getElementById('defaultAgentPref').value = localStorage.getItem('s2a_default_agent') || 'all';
}
function savePrefs() {
  localStorage.setItem('s2a_auto_send', document.getElementById('autoSendToggle').checked ? '1' : '0');
  localStorage.setItem('s2a_default_agent', document.getElementById('defaultAgentPref').value);
}
function saveToken() {
  const v = tokenInput.value.trim();
  if (!v) return;
  localStorage.setItem('s2a_token', v);
  showConnected();
}
function disconnect() {
  localStorage.removeItem('s2a_token');
  appEl.style.display = 'none';
  authCard.style.display = 'block';
  tokenInput.value = '';
}
function showConnected() {
  authCard.style.display = 'none';
  appEl.style.display = 'block';
  loadPrefs();
  loadItems();
}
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
    alert('Unauthorized: check your INGEST_TOKEN');
    disconnect();
    throw new Error('401');
  }
  return res.json();
}
function esc(s) { const d = document.createElement('div'); d.textContent = s || ''; return d.innerHTML; }
async function loadItems() {
  const st = document.getElementById('filterStatus').value;
  const ag = document.getElementById('filterAgent').value;
  const data = await api('/inbox?status=' + encodeURIComponent(st) + '&agent=' + encodeURIComponent(ag) + '&limit=50');
  if (!data.items || data.items.length === 0) {
    listEl.innerHTML = '<p class="meta">No items yet. Share a video from your phone or paste a link above!</p>';
    return;
  }
  listEl.innerHTML = data.items.map(it =>
    '<div class="item">' +
      '<div class="row" style="justify-content:space-between;align-items:center">' +
        '<div><span class="pill">' + esc(it.platform) + '</span><span class="pill agent">@' + esc(it.target_agent) + '</span><span class="pill status">' + esc(it.status) + '</span></div>' +
        '<button class="del" onclick="delItem(\\'' + esc(it.id) + '\\')">Delete</button>' +
      '</div>' +
      '<div style="margin-top:6px"><a href="' + esc(it.url) + '" target="_blank" rel="noopener">' + esc(it.url) + '</a></div>' +
      (it.note ? '<div class="meta">Note: ' + esc(it.note) + '</div>' : '') +
      (it.summary ? '<div class="summary">' + esc(it.summary) + '</div>' : '') +
      '<div class="meta">' + esc(it.created_at) + ' • intent: ' + esc(it.intent) + (it.tags ? ' • tags: ' + esc(it.tags) : '') + '</div>' +
    '</div>'
  ).join('');
}
async function addItem() {
  const url = document.getElementById('newUrl').value.trim();
  if (!url) return;
  await api('/inbox', {
    method: 'POST',
    body: JSON.stringify({
      url,
      target_agent: document.getElementById('newAgent').value,
      intent: document.getElementById('newIntent').value,
      note: document.getElementById('newNote').value.trim(),
      source: 'web-dashboard'
    })
  });
  document.getElementById('newUrl').value = '';
  document.getElementById('newNote').value = '';
  loadItems();
}
async function delItem(id) {
  await api('/inbox/' + encodeURIComponent(id), { method: 'DELETE' });
  loadItems();
}
if (getToken()) { showConnected(); }
</script>
</body>
</html>`;
	return new Response(html, {
		status: 200,
		headers: {
			"Content-Type": "text/html; charset=utf-8",
			"Cache-Control": "no-store",
		},
	});
}

export function renderShareTargetHtml(): Response {
	const html = `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#0d1117">
<link rel="manifest" href="/manifest.webmanifest">
<link rel="icon" type="image/png" href="/icon-192.png">
<title>Ajanına Yolla</title>
<style>${SHARED_STYLES}</style>
</head>
<body>
<div class="wrap">
  <div class="header">
    <img class="logo" src="/icon-192.png" alt="send-to-agent icon">
    <div>
      <h1>Ajanına Yolla</h1>
      <p class="sub">Share directly to your AI coding agent</p>
    </div>
  </div>

  <div id="okBox" class="ok-banner" style="display:none"></div>
  <div id="errBox" class="err-banner" style="display:none"></div>

  <div id="tokenBox" class="card" style="display:none">
    <div style="margin-bottom:8px"><strong>First-time setup:</strong> paste your personal <code>INGEST_TOKEN</code> once.</div>
    <div class="row">
      <input id="tokenInput" type="password" placeholder="INGEST_TOKEN">
      <button onclick="saveTokenAndContinue()">Save</button>
    </div>
  </div>

  <div id="shareCard" class="card">
    <div style="font-size:13px;color:#8b949e;margin-bottom:6px">Shared link / text</div>
    <textarea id="sharedText" rows="2" placeholder="Paste or share a video link..."></textarea>

    <div style="font-size:13px;color:#8b949e;margin-top:12px">Choose target AI agent</div>
    <div class="agent-grid" id="agentGrid">
      <button type="button" class="agent-btn" data-agent="all" onclick="pickAgent('all')">All Agents</button>
      <button type="button" class="agent-btn" data-agent="antigravity" onclick="pickAgent('antigravity')">Antigravity</button>
      <button type="button" class="agent-btn" data-agent="codex" onclick="pickAgent('codex')">Codex</button>
      <button type="button" class="agent-btn" data-agent="claude" onclick="pickAgent('claude')">Claude Code</button>
      <button type="button" class="agent-btn" data-agent="cursor" onclick="pickAgent('cursor')">Cursor</button>
    </div>

    <div class="row" style="margin-top:10px">
      <select id="intentSelect">
        <option value="apply">Apply to Project</option>
        <option value="learn">Learn &amp; Archive</option>
        <option value="skill">Turn into Skill</option>
        <option value="idea">Idea</option>
      </select>
      <input id="noteInput" placeholder="Optional note for your agent...">
    </div>

    <div class="row" style="margin-top:14px">
      <button id="sendBtn" style="flex:1;padding:13px" onclick="sendNow()">Ajanına Yolla / Send to Agent</button>
      <a href="/" style="padding:12px 14px;background:#21262d;border:1px solid #30363d;border-radius:10px;color:#e6edf3;font-size:13px;font-weight:600">Inbox</a>
    </div>
  </div>
</div>
<script>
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
pickAgent(selectedAgent);

function getToken() { return localStorage.getItem('s2a_token') || ''; }
function refreshAuthUi() {
  document.getElementById('tokenBox').style.display = getToken() ? 'none' : 'block';
}
function saveTokenAndContinue() {
  const val = document.getElementById('tokenInput').value.trim();
  if (!val) return;
  localStorage.setItem('s2a_token', val);
  refreshAuthUi();
  if (document.getElementById('sharedText').value.trim()) {
    sendNow();
  }
}
async function sendNow() {
  const okBox = document.getElementById('okBox');
  const errBox = document.getElementById('errBox');
  okBox.style.display = 'none';
  errBox.style.display = 'none';

  const token = getToken();
  if (!token) {
    refreshAuthUi();
    errBox.textContent = 'Please save your INGEST_TOKEN above first.';
    errBox.style.display = 'block';
    return;
  }
  const text = document.getElementById('sharedText').value.trim();
  if (!text) {
    errBox.textContent = 'No video URL found to send.';
    errBox.style.display = 'block';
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
    const platform = (data.item && data.item.platform) ? data.item.platform : 'video';
    okBox.textContent = 'Sent to @' + selectedAgent + ' (' + platform + ')! ✓';
    okBox.style.display = 'block';
    btn.textContent = 'Sent ✓';
  } catch (e) {
    errBox.textContent = 'Error: ' + (e && e.message ? e.message : String(e));
    errBox.style.display = 'block';
    btn.disabled = false;
    btn.textContent = 'Ajanına Yolla / Send to Agent';
  }
}

refreshAuthUi();
if (getToken() && combined && localStorage.getItem('s2a_auto_send') === '1') {
  sendNow();
}
</script>
</body>
</html>`;
	return new Response(html, {
		status: 200,
		headers: {
			"Content-Type": "text/html; charset=utf-8",
			"Cache-Control": "no-store",
		},
	});
}
