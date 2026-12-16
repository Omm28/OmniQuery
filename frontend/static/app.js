'use strict';

// ── DOM ─────────────────────────────────────────────────────────────────────
const $ = (id) => document.getElementById(id);
const app = $('app');
const cover = $('cover');
const menuBtn = $('menuBtn');
const historyList = $('historyList');
const newChatBtn = $('newChatBtn');
const pageTitle = $('pageTitle');
const machineLine = $('machineLine');
const scroller = $('scroll');
const blank = $('blank');
const thread = $('thread');
const form = $('askForm');
const input = $('queryInput');
const sendBtn = $('sendBtn');

// ── State ───────────────────────────────────────────────────────────────────
let currentConversationId = null;
let isThinking = false;
// Bumped whenever the visible conversation changes, so a late answer for a
// conversation the user has left is not drawn into the one they are reading.
let viewToken = 0;

const MONTHS = ['JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC'];
const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

// ── Helpers ─────────────────────────────────────────────────────────────────

function escapeHtml(s) {
  return String(s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

// Server timestamps are UTC "YYYY-MM-DD HH:MM:SS".
function parseTimestamp(ts) {
  if (!ts) return new Date();
  const d = new Date(ts.replace(' ', 'T') + 'Z');
  return isNaN(d) ? new Date() : d;
}
const shortDate = (d) => `${String(d.getDate()).padStart(2, '0')} ${MONTHS[d.getMonth()]}`;
const mrzDate = (d) => `${String(d.getDate()).padStart(2, '0')}${MONTHS[d.getMonth()]}${d.getFullYear()}`;
const clockTime = (d) => `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;

async function apiFetch(url, options = {}) {
  const res = await fetch(url, { credentials: 'same-origin', ...options });
  if (res.status === 401) {
    window.location.href = '/login';
    throw new Error('Not authenticated');
  }
  return res;
}

function setTitle(text) {
  pageTitle.textContent = text || 'New question';
  document.title = text ? `${text} · OmniQuery` : 'OmniQuery';
}

function scrollToEnd() {
  scroller.scrollTo({ top: scroller.scrollHeight, behavior: reduceMotion ? 'auto' : 'smooth' });
}

// ── Markdown (safe subset) ──────────────────────────────────────────────────
// Code blocks are lifted out before anything else, so nothing inside them is
// treated as formatting (a*b*2 stays a*b*2, blank lines don't split them).
// Everything is escaped first; only http(s)/mailto links become anchors.

function renderInline(text) {
  return text
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\*\*\*(.+?)\*\*\*/g, '<strong><em>$1</em></strong>')
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    .replace(/(^|[\s(])\*(?!\s)(.+?)(?<!\s)\*(?=[\s).,;:!?]|$)/g, '$1<em>$2</em>')
    .replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (match, label, url) =>
      /^(https?:|mailto:)/i.test(url)
        ? `<a href="${url}" target="_blank" rel="noopener noreferrer">${label}</a>`
        : match);
}

function renderMarkdown(md) {
  if (!md) return '';
  const blocks = [];
  let src = escapeHtml(md).replace(/```(\w*)\n?([\s\S]*?)```/g, (_, lang, code) => {
    blocks.push(`<pre><code${lang ? ` class="lang-${lang}"` : ''}>${code.replace(/\n$/, '')}</code></pre>`);
    return `\n\n\u0000${blocks.length - 1}\u0000\n\n`;
  });

  const out = [];
  for (const chunk of src.split(/\n{2,}/)) {
    const block = chunk.replace(/^\n+|\n+$/g, '');
    if (!block.trim()) continue;
    const code = block.match(/^\u0000(\d+)\u0000$/);
    if (code) { out.push(blocks[Number(code[1])]); continue; }

    const lines = block.split('\n');
    let html = '';
    let list = null; // 'ul' | 'ol'
    let para = [];
    const flushPara = () => { if (para.length) { html += `<p>${para.map(renderInline).join('<br>')}</p>`; para = []; } };
    const closeList = () => { if (list) { html += `</${list}>`; list = null; } };

    for (const line of lines) {
      let m;
      if ((m = line.match(/^(#{1,3}) (.+)$/))) {
        flushPara(); closeList();
        html += `<h${m[1].length + 1}>${renderInline(m[2])}</h${m[1].length + 1}>`;
      } else if (/^-{3,}$/.test(line.trim())) {
        flushPara(); closeList(); html += '<hr>';
      } else if ((m = line.match(/^\s*[*\-+] (.+)$/))) {
        flushPara();
        if (list !== 'ul') { closeList(); html += '<ul>'; list = 'ul'; }
        html += `<li>${renderInline(m[1])}</li>`;
      } else if ((m = line.match(/^\s*(\d+)[.)] (.+)$/))) {
        flushPara();
        if (list !== 'ol') { closeList(); html += `<ol start="${m[1]}">`; list = 'ol'; }
        html += `<li>${renderInline(m[2])}</li>`;
      } else if ((m = line.match(/^&gt; ?(.*)$/))) {
        flushPara(); closeList(); html += `<blockquote>${renderInline(m[1])}</blockquote>`;
      } else {
        closeList(); para.push(line);
      }
    }
    flushPara(); closeList();
    out.push(html);
  }
  return out.join('\n');
}

// ── Passport marks ──────────────────────────────────────────────────────────

// Escape text, then mark Presidio placeholders (<PERSON_1>) as masked tokens.
function withTokens(text) {
  return escapeHtml(text).replace(/&lt;([A-Z][A-Z_]*_\d+)&gt;/g, '<span class="tok">&lt;$1&gt;</span>');
}

// MRZ lines may only break between fields, after a "<<" separator.
function setMrz(el, line) {
  el.innerHTML = escapeHtml(line).replace(/(&lt;&lt;)(?!&lt;)/g, '$1<wbr>');
}

// Each stamp lands at its own slight angle, seeded by what it stamps.
function stampAngle(seed) {
  let h = 0;
  for (const ch of seed) h = (h * 31 + ch.charCodeAt(0)) | 0;
  return (-4.5 + (Math.abs(h) % 40) / 10).toFixed(1);
}

// A 44-character machine-readable line, like the bottom of a passport page.
function mrzLine({ source, searches, masked, date }) {
  const parts = [];
  if (source === 'web_search') {
    const n = searches.length || 1;
    parts.push('WEB', `${n}<SEARCH${n === 1 ? '' : 'ES'}`);
  } else if (source === 'moderation') {
    parts.push('BLOCKED', 'WORD<FILTER');
  } else {
    parts.push('MEMORY');
  }
  parts.push(mrzDate(date));
  if (masked) parts.push(`MASKED<${masked}`);
  if (source !== 'web_search') parts.push('NOTHING<LEFT<THIS<LAPTOP');
  // Padded to a passport line's 44 characters; longer lines are kept whole.
  return parts.join('<<').toUpperCase().padEnd(44, '<');
}

function stampEl({ source, searches, date }) {
  if (source !== 'web_search' && source !== 'moderation') return null;
  const el = document.createElement('div');
  if (source === 'moderation') {
    el.className = 'stamp blocked';
    el.innerHTML = `<b>REFUSED <small>${shortDate(date)}</small></b>Blocked by the word filter. Nothing was sent.`;
    return el;
  }
  el.className = 'stamp';
  el.setAttribute('role', 'note');
  el.style.setProperty('--rot', `${stampAngle(searches.join('|') + date.getTime())}deg`);
  const queries = searches.length
    ? searches.map((s) => `<q>${withTokens(s)}</q>`).join('')
    : '<q>Query not recorded for this older answer</q>';
  el.setAttribute('aria-label', `Left this laptop: ${searches.join('; ') || 'a web search'}`);
  el.innerHTML = `<b>EXIT <small>${shortDate(date)} ${clockTime(date)}</small></b>Left this laptop${queries}Sent to Tavily web search`;
  return el;
}

function typeInto(el, text) {
  if (reduceMotion) { setMrz(el, text); return; }
  el.dataset.typing = '';
  let i = 0;
  const step = () => {
    i = Math.min(text.length, i + 2);
    el.textContent = text.slice(0, i);
    if (i < text.length) requestAnimationFrame(step);
    else { delete el.dataset.typing; setMrz(el, text); }
  };
  requestAnimationFrame(step);
}

// ── Rendering ───────────────────────────────────────────────────────────────

function showBlank(show) {
  blank.hidden = !show;
}

function addQuestion(text) {
  const el = document.createElement('div');
  el.className = 'q';
  const said = document.createElement('p');
  said.textContent = text;
  el.appendChild(said);
  thread.appendChild(el);
  return el;
}

// Under a question: the version the model actually read, details masked.
function showModelRead(qEl, modelQuery) {
  if (!qEl || !modelQuery) return;
  const read = document.createElement('p');
  read.className = 'q-read';
  read.innerHTML = `<span>The model read</span>${withTokens(modelQuery)}`;
  qEl.appendChild(read);
}

function sourcesEl(sources) {
  const safe = (sources || []).filter((s) => s && /^https?:\/\//i.test(s.url));
  if (!safe.length) return null;
  const list = document.createElement('ol');
  list.className = 'sources';
  list.setAttribute('aria-label', 'Sources the model read');
  for (const s of safe) {
    let host = s.url;
    try { host = new URL(s.url).hostname.replace(/^www\./, ''); } catch { }
    const li = document.createElement('li');
    const a = document.createElement('a');
    a.href = s.url;
    a.target = '_blank';
    a.rel = 'noopener noreferrer';
    a.textContent = s.title || host;
    const small = document.createElement('small');
    small.textContent = host;
    li.append(a, small);
    list.appendChild(li);
  }
  return list;
}

function addAnswer({ answer, source, searches = [], sources = [], masked = 0, seconds = null, timestamp = null, fresh = false }) {
  const date = timestamp ? parseTimestamp(timestamp) : new Date();
  const el = document.createElement('article');
  el.className = 'a';

  const stamp = stampEl({ source, searches, date });
  if (stamp) {
    if (fresh) stamp.classList.add('landing');
    el.appendChild(stamp);
  }

  const body = document.createElement('div');
  body.className = 'a-body';
  body.innerHTML = renderMarkdown(answer);
  el.appendChild(body);

  const links = sourcesEl(sources);
  if (links) el.appendChild(links);

  if (seconds != null) {
    const meta = document.createElement('div');
    meta.className = 'a-meta';
    meta.innerHTML = `<span class="duration"><i style="--w:${Math.round(seconds * 6)}px" aria-hidden="true"></i>${seconds.toFixed(1)} s</span>`;
    el.appendChild(meta);
  }

  const mrz = document.createElement('code');
  mrz.className = 'mrz';
  mrz.setAttribute('aria-label', source === 'web_search' ? 'Answered with a web search' : source === 'moderation' ? 'Blocked by the word filter' : 'Answered from the model’s own knowledge');
  const line = mrzLine({ source, searches, masked, date });
  el.appendChild(mrz);
  thread.appendChild(el);
  if (fresh) typeInto(mrz, line); else setMrz(mrz, line);
}

function addPending() {
  const el = document.createElement('div');
  el.className = 'pending';
  el.id = 'pending';
  el.setAttribute('role', 'status');
  el.innerHTML = '<p>Working on it. A local model can take up to 30 seconds, longer if it searches.</p>'
    + '<code class="mrz" aria-hidden="true"><span>&lt;&lt;&lt;&lt;&lt;&lt;&lt;&lt;&lt;&lt;&lt;&lt;&lt;&lt;&lt;&lt;&lt;&lt;&lt;&lt;&lt;&lt;&lt;&lt;&lt;&lt;&lt;&lt;&lt;&lt;&lt;&lt;&lt;&lt;&lt;&lt;&lt;&lt;&lt;&lt;&lt;&lt;&lt;&lt;</span></code>';
  thread.appendChild(el);
}

function removePending() {
  const el = $('pending');
  if (el) el.remove();
}

function addError(message, retryText) {
  const el = document.createElement('div');
  el.className = 'error';
  el.setAttribute('role', 'alert');
  el.textContent = message;
  if (retryText) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'btn btn-quiet';
    btn.textContent = 'Try again';
    btn.addEventListener('click', () => { el.remove(); send(retryText); });
    el.appendChild(document.createElement('br'));
    el.appendChild(btn);
  }
  thread.appendChild(el);
}

function resetView() {
  viewToken++;
  thread.innerHTML = '';
}

// ── History ─────────────────────────────────────────────────────────────────

function markActive() {
  for (const li of historyList.children) {
    const on = li.dataset.id === currentConversationId;
    li.classList.toggle('active', on);
    const open = li.querySelector('.history-open');
    if (open) {
      if (on) open.setAttribute('aria-current', 'page');
      else open.removeAttribute('aria-current');
    }
  }
}

async function loadHistory() {
  let data;
  try {
    const res = await apiFetch('/history?limit=50');
    if (!res.ok) return;
    data = await res.json();
  } catch { return; }

  historyList.innerHTML = '';
  if (!data.length) {
    historyList.innerHTML = '<li class="history-empty">Your conversations will be listed here.</li>';
    return;
  }
  for (const conv of data) {
    const li = document.createElement('li');
    li.className = 'history-item';
    li.dataset.id = conv.conversation_id;

    const open = document.createElement('button');
    open.type = 'button';
    open.className = 'history-open';
    const title = document.createElement('span');
    title.textContent = conv.first_query || 'Untitled';
    const time = document.createElement('time');
    const d = parseTimestamp(conv.last_updated);
    time.dateTime = d.toISOString();
    time.textContent = shortDate(d);
    open.append(title, time);
    open.title = conv.first_query || '';
    open.addEventListener('click', () => openConversation(conv.conversation_id, conv.first_query));

    const del = document.createElement('button');
    del.type = 'button';
    del.className = 'history-delete';
    del.setAttribute('aria-label', `Delete conversation: ${conv.first_query || 'untitled'}`);
    del.innerHTML = '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 7h16M10 11v6M14 11v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3"/></svg>';
    let armed = null;
    del.addEventListener('click', async () => {
      if (!armed) {
        // Two clicks to delete: the first arms the button for three seconds.
        del.classList.add('confirm');
        del.textContent = 'Delete?';
        armed = setTimeout(() => { armed = null; loadHistory(); }, 3000);
        return;
      }
      clearTimeout(armed);
      await deleteConversation(conv.conversation_id);
    });

    li.append(open, del);
    historyList.appendChild(li);
  }
  markActive();
}

async function deleteConversation(id) {
  try {
    const res = await apiFetch(`/history/${encodeURIComponent(id)}`, { method: 'DELETE' });
    if (res.ok && currentConversationId === id) newConversation();
  } catch { /* the list reload below shows the real state */ }
  loadHistory();
}

async function openConversation(id, title) {
  closeDrawer();
  if (id === currentConversationId && !isThinking) return;
  currentConversationId = id;
  resetView();
  const token = viewToken;
  setTitle(title);
  showBlank(false);
  markActive();
  try {
    const res = await apiFetch(`/history/${encodeURIComponent(id)}`);
    if (token !== viewToken) return;
    if (!res.ok) { addError('This conversation could not be loaded. It may have been deleted.'); return; }
    const data = await res.json();
    if (token !== viewToken) return;
    for (const msg of data) {
      showModelRead(addQuestion(msg.query), msg.model_query);
      addAnswer(msg);
    }
    scroller.scrollTop = scroller.scrollHeight;
  } catch { /* redirected to sign-in */ }
}

function newConversation() {
  currentConversationId = null;
  resetView();
  setTitle(null);
  showBlank(true);
  markActive();
  closeDrawer();
  input.focus();
}

// ── Asking ──────────────────────────────────────────────────────────────────

function updateSendState() {
  sendBtn.disabled = isThinking || input.value.trim().length === 0;
}

function resizeInput() {
  input.style.height = 'auto';
  input.style.height = Math.min(input.scrollHeight, 160) + 'px';
  updateSendState();
}

async function send(text) {
  const query = (text ?? input.value).trim();
  if (!query || isThinking) return;

  const conversationAtSend = currentConversationId;
  const token = viewToken;
  isThinking = true;
  input.value = '';
  resizeInput();

  showBlank(false);
  if (!conversationAtSend) setTitle(query);
  const qEl = addQuestion(query);
  addPending();
  scrollToEnd();

  try {
    const res = await apiFetch('/ask', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query, conversation_id: conversationAtSend }),
    });
    if (!res.ok) {
      let detail = `The server answered ${res.status}.`;
      try { detail = (await res.json()).detail || detail; } catch { }
      if (typeof detail !== 'string') detail = 'The question could not be sent.';
      throw new Error(detail);
    }
    const data = await res.json();

    // The user switched conversations while waiting: the answer is saved,
    // so just refresh the list instead of drawing it into the wrong page.
    if (token !== viewToken) return;

    removePending();
    if (!currentConversationId) currentConversationId = data.conversation_id;
    showModelRead(qEl, data.model_query);
    addAnswer({ ...data, fresh: true });
    scrollToEnd();
  } catch (err) {
    if (err.message === 'Not authenticated') return;
    if (token !== viewToken) return;
    removePending();
    addError(`${err.message} Your question was not answered.`, query);
  } finally {
    isThinking = false;
    updateSendState();
    loadHistory();
  }
}

form.addEventListener('submit', (e) => { e.preventDefault(); send(); });
input.addEventListener('input', resizeInput);
input.addEventListener('keydown', (e) => {
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    if (!sendBtn.disabled) send();
  }
});

for (const btn of $('examples').querySelectorAll('button')) {
  btn.addEventListener('click', () => {
    if (isThinking) return;
    send(btn.textContent);
  });
}

newChatBtn.addEventListener('click', newConversation);
document.addEventListener('keydown', (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
    e.preventDefault();
    newConversation();
  }
  if (e.key === 'Escape') closeDrawer();
});

// ── Small-screen drawer ─────────────────────────────────────────────────────

function closeDrawer() {
  app.classList.remove('drawer-open');
  menuBtn.setAttribute('aria-expanded', 'false');
}
menuBtn.addEventListener('click', () => {
  const open = !app.classList.contains('drawer-open');
  app.classList.toggle('drawer-open', open);
  menuBtn.setAttribute('aria-expanded', String(open));
  if (open) newChatBtn.focus();
});

// ── Boot ────────────────────────────────────────────────────────────────────

async function boot() {
  try {
    const res = await apiFetch('/auth/me');
    const user = await res.json();
    $('userName').textContent = user.name || user.login;
    const avatar = $('userAvatar');
    avatar.textContent = (user.name || user.login || '?').trim().charAt(0).toUpperCase();
    if (user.avatar_url && /^https:\/\//.test(user.avatar_url)) {
      const img = new Image();
      img.onload = () => { avatar.textContent = ''; avatar.style.backgroundImage = `url("${encodeURI(user.avatar_url)}")`; };
      img.src = user.avatar_url;
    }
  } catch { return; }

  fetch('/health').then((r) => r.json()).then((h) => {
    if (h.model) machineLine.textContent = `${h.model} · on this laptop`;
  }).catch(() => { });

  loadHistory();
  input.focus();
}

boot();
