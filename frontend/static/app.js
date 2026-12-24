'use strict';

// ── DOM ─────────────────────────────────────────────────────────────────────
const $ = (id) => document.getElementById(id);
const app = $('app');
const menuBtn = $('menuBtn');
const historyList = $('historyList');
const newChatBtn = $('newChatBtn');
const pageTitle = $('pageTitle');
const machineLine = $('machineLine');
const scroller = $('scroll');
const blank = $('blank');
const thread = $('thread');
const compose = $('compose');
const dossierBtn = $('dossierBtn');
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
// Code blocks and inline code are lifted out before anything else, so nothing
// inside them is treated as formatting (`**kwargs` stays `**kwargs`, and blank
// lines don't split a block). Everything is escaped first. Only links to pages
// the model really read become clickable: a hostile web page could otherwise
// talk it into writing a link with private details in the address.

let readable = new Set();

function formatInline(text) {
  return text
    .replace(/\*\*\*(.+?)\*\*\*/g, '<strong><em>$1</em></strong>')
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    .replace(/(^|[\s(])\*(?!\s)(.+?)(?<!\s)\*(?=[\s).,;:!?]|$)/g, '$1<em>$2</em>')
    .replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (_, label, url) =>
      readable.has(url)
        ? `<a href="${url}" target="_blank" rel="noopener noreferrer">${label}</a>`
        : label === url ? url : `${label} (${url})`)
    .replace(/(^|\s)(https?:\/\/[^\s<]*[^\s<.,;:!?)])/g, (match, before, url) =>
      readable.has(url) ? `${before}<a href="${url}" target="_blank" rel="noopener noreferrer">${url}</a>` : match);
}

function renderInline(text) {
  const code = [];
  const held = text.replace(/`([^`]+)`/g, (_, body) => {
    code.push(`<code>${body}</code>`);
    return `\u0001${code.length - 1}\u0001`;
  });
  return formatInline(held).replace(/\u0001(\d+)\u0001/g, (_, i) => code[Number(i)]);
}

const cells = (row) => row.trim().replace(/^\||\|$/g, '').split('|').map((c) => renderInline(c.trim()));

function renderTable(lines) {
  const row = (line, tag) => `<tr>${cells(line).map((c) => `<${tag}>${c}</${tag}>`).join('')}</tr>`;
  return `<div class="table"><table><thead>${row(lines[0], 'th')}</thead><tbody>${lines.slice(2).map((l) => row(l, 'td')).join('')}</tbody></table></div>`;
}

function renderMarkdown(md, sources = []) {
  if (!md) return '';
  readable = new Set(sources.filter((s) => /^https?:\/\//i.test(s.url)).map((s) => escapeHtml(s.url)));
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
    if (lines[0].includes('|') && /^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)+\|?\s*$/.test(lines[1] || '')) {
      out.push(renderTable(lines.filter((l) => l.includes('|'))));
      continue;
    }
    let html = '';
    let list = null; // 'ul' | 'ol'
    let para = [];
    const flushPara = () => { if (para.length) { html += `<p>${para.map(renderInline).join('<br>')}</p>`; para = []; } };
    const closeList = () => { if (list) { html += `</${list}>`; list = null; } };

    for (const line of lines) {
      let m;
      if ((m = line.match(/^(#{1,6}) (.+)$/))) {
        flushPara(); closeList();
        const h = `h${Math.min(m[1].length + 1, 4)}`;
        html += `<${h}>${renderInline(m[2])}</${h}>`;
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
function mrzLine({ source, searches, held, date }) {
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
  if (held.length) parts.push(`KEPT<${held.length}`);
  if (source !== 'web_search') parts.push('NOTHING<LEFT<THIS<LAPTOP');
  // Padded to a passport line's 44 characters; longer lines are kept whole.
  return parts.join('<<').toUpperCase().padEnd(44, '<');
}

function stampEl({ source, searches, held, date }) {
  // The model tried to search, but the border let nothing out.
  const stopped = source === 'llm' && held.length > 0;
  if (source === 'llm' && !stopped) return null;
  const el = document.createElement('div');
  if (source === 'moderation' || stopped) {
    el.className = 'stamp blocked';
    const why = stopped ? 'Search stopped to protect private details.' : 'Blocked by the word filter.';
    el.innerHTML = `<b>REFUSED <small>${shortDate(date)}</small></b>${why} Nothing was sent.`;
    return el;
  }
  el.className = 'stamp';
  el.setAttribute('role', 'note');
  el.style.setProperty('--rot', `${stampAngle(searches.join('|') + date.getTime())}deg`);
  const queries = searches.length
    ? searches.map((s) => `<q>${escapeHtml(s)}</q>`).join('')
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

// Under a question: the kinds of private detail that stayed on this laptop.
function showKept(qEl, held) {
  if (!held || !held.length) return;
  const kept = document.createElement('p');
  kept.className = 'q-kept';
  kept.append('Kept on this laptop ');
  for (const kind of held) {
    const tok = document.createElement('span');
    tok.className = 'tok';
    tok.textContent = kind;
    kept.append(tok, ' ');
  }
  qEl.appendChild(kept);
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

function addAnswer({ answer, source, searches = [], sources = [], held = [], seconds = null, timestamp = null, fresh = false }) {
  const date = timestamp ? parseTimestamp(timestamp) : new Date();
  const el = document.createElement('article');
  el.className = 'a';

  const stamp = stampEl({ source, searches, held, date });
  if (stamp) {
    if (fresh) stamp.classList.add('landing');
    el.appendChild(stamp);
  }

  const body = document.createElement('div');
  body.className = 'a-body';
  body.innerHTML = renderMarkdown(answer, sources);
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
  const line = mrzLine({ source, searches, held, date });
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
  compose.hidden = false;
  dossierBtn.removeAttribute('aria-current');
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
      showKept(addQuestion(msg.query), msg.held);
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

// ── Dossier ─────────────────────────────────────────────────────────────────
// What a search company could work out from the searches alone. The page shows
// the evidence first; the model only reads it when asked.

const SURENESS = { strong: 'Strong evidence', likely: 'Likely', weak: 'A hunch' };

function make(tag, className, text) {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (text != null) el.textContent = text;
  return el;
}

const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;

function guessEl(g, searches) {
  const li = make('li', 'guess');
  li.append(make('h3', '', g.guess), make('p', 'guess-why', `${SURENESS[g.sureness]}, from ${plural(g.searches.length, 'search', 'searches')}`));
  const why = make('ul', 'evidence');
  for (const i of g.searches) why.append(make('li', '', searches[i].query));
  li.append(why);
  return li;
}

function sentListEl(searches) {
  const box = make('details', 'sent-list');
  box.append(make('summary', '', `All ${plural(searches.length, 'search', 'searches')} that left`));
  const list = make('ol');
  for (const s of [...searches].reverse()) {
    const li = make('li', '', s.query);
    const d = parseTimestamp(s.timestamp);
    const time = make('time', '', shortDate(d));
    time.dateTime = d.toISOString();
    li.append(time);
    list.append(li);
  }
  box.append(list);
  return box;
}

function heldEl(held) {
  const kinds = Object.entries(held);
  if (!kinds.length) return null;
  const p = make('p', 'never-left', 'Held back at the border: ');
  for (const [kind, n] of kinds) p.append(make('span', 'tok', kind), n > 1 ? ` ${n} times ` : ' ');
  return p;
}

async function showDossier() {
  closeDrawer();
  currentConversationId = null;
  resetView();
  const token = viewToken;
  setTitle('What your searches reveal');
  showBlank(false);
  markActive();
  compose.hidden = true;
  dossierBtn.setAttribute('aria-current', 'page');

  let data;
  try {
    const res = await apiFetch('/dossier');
    if (!res.ok) throw new Error();
    data = await res.json();
  } catch {
    if (token === viewToken) addError('Your searches could not be loaded. Reload the page to try again.');
    return;
  }
  if (token !== viewToken) return;

  const page = make('article', 'dossier');
  thread.append(page);
  const n = data.searches.length;
  if (!n) {
    page.append(make('h2', '', 'Nothing has left this laptop, so there is nothing to read.'),
      make('p', '', 'Once a question needs a web search, come back to see what that search says about you.'));
    return;
  }

  const intro = make('p', '', `Your name may be hidden, but your searches still add up. The model on this laptop will play the snoop: it gets the ${plural(n, 'search', 'searches')} that left, and nothing else.`);
  const start = make('button', 'btn btn-primary', 'Profile me');
  start.type = 'button';
  const result = make('div', 'dossier-result');
  result.setAttribute('aria-live', 'polite');
  page.append(make('h2', '', 'What could a search company work out about you?'), intro, start, result);
  const held = heldEl(data.held);
  if (held) page.append(held);
  page.append(sentListEl(data.searches),
    make('p', 'fine-print', 'Guesses can be wrong. They are made on this laptop and never saved. Deleting a conversation removes its searches from this page, but the search company has already received them.'));

  start.addEventListener('click', async () => {
    start.disabled = true;
    start.textContent = 'Reading your searches…';
    result.replaceChildren();
    try {
      const res = await apiFetch('/dossier', { method: 'POST' });
      if (token !== viewToken) return;
      const found = await res.json();
      if (!res.ok) throw new Error(found.detail);
      start.remove();
      if (!found.guesses.length) {
        result.append(make('p', '', 'The snoop came up empty. These searches say very little about you.'));
        return;
      }
      const list = make('ol', 'guesses');
      for (const g of found.guesses) list.append(guessEl(g, found.searches));
      const mrz = make('code', 'mrz');
      mrz.setAttribute('aria-hidden', 'true');
      result.append(list, mrz);
      typeInto(mrz, ['DOSSIER', plural(n, 'SEARCH', 'SEARCHES').replace(' ', '<'), plural(found.guesses.length, 'GUESS', 'GUESSES').replace(' ', '<'), mrzDate(new Date())].join('<<').padEnd(44, '<'));
    } catch (err) {
      if (token !== viewToken) return;
      start.disabled = false;
      start.textContent = 'Try again';
      result.append(make('p', 'error', err.message || 'The model could not read the searches.'));
    }
  });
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
    showKept(qEl, data.held);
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
dossierBtn.addEventListener('click', showDossier);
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
    // An initial, not the GitHub picture: loading that would tell GitHub on every visit.
    $('userAvatar').textContent = (user.name || user.login || '?').trim().charAt(0).toUpperCase();
    $('signOut').hidden = user.local;
  } catch { return; }

  fetch('/health').then((r) => r.json()).then((h) => {
    if (h.model) machineLine.textContent = `${h.model} · on this laptop`;
  }).catch(() => { });

  loadHistory();
  input.focus();
}

boot();
