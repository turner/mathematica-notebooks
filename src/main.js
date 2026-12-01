import data from './data.json';
import { arrange } from './js/order.js';

const base = import.meta.env.BASE_URL;
const grid = document.getElementById('grid');
const card = document.getElementById('card');
const sheet = document.getElementById('sheet');
const close = document.getElementById('close');
const queryEl = document.getElementById('query');
const settings = { cell: 112, gap: 16, bulge: 8, card: 340 };

const figs = arrange(data.figs);
const shown = new Set(figs.map((f) => f.book));
const rest = Object.keys(data.books).filter((b) => !shown.has(b))
  .map((b) => ({ id: `${b}-rest`, book: b, text: data.books[b].first, rest: true }));
const items = [...figs, ...rest];

const el = (tag, cls) => Object.assign(document.createElement(tag), { className: cls || '' });
function content(f, large) {
  if (f.text !== undefined) { const d = el('div', 'code'); d.textContent = f.text; return d; }
  const i = el('img'); i.alt = f.code || data.books[f.book].title; i.draggable = false;
  i.src = large ? `${base}figures/${f.src}` : `${base}thumbs/${f.id}.png`;
  return i;
}
const cells = items.map((f) => {
  const a = el('a', f.rest ? 'cell rest' : 'cell');
  a.href = `${base}pages/${f.book}.html${f.src ? '#f' + f.id.slice(-2) : ''}`;
  a.setAttribute('aria-label', f.code || f.text || data.books[f.book].title);
  a.append(content(f));
  a.f = f;
  return a;
});
grid.append(...cells);

function apply() {
  const s = document.documentElement.style;
  // columns come in sixes (threes on a phone) so that runs of six line up beneath one another
  const n = innerWidth / (settings.cell + settings.gap);
  s.setProperty('--cols', n < 5 ? 3 : 6 * Math.max(1, Math.round(n / 6)));
  s.setProperty('--gap', `${settings.gap}px`); s.setProperty('--bulge', 1 + settings.bulge / 100);
}

// --- card: opened by a click, stays until dismissed ---------------------
let open = null;
function show(cell, animate = true) {
  open = cell;
  history.replaceState({ card: cell.f.id }, '');           // so Back from a page returns to the open card
  const f = cell.f, vw = document.documentElement.clientWidth, size = Math.min(settings.card, vw - 62);
  sheet.replaceChildren(); sheet.style.width = `${size}px`; sheet.href = cell.href;
  sheet.setAttribute('aria-label', `Open ${data.books[f.book].title}`);
  const big = content(f, true), pic = el('div', 'pic');
  if (f.src) {
    const k = Math.min(size / f.w, size / f.h);
    big.style.width = `${f.w * k}px`; big.style.height = `${f.h * k}px`;
  }
  pic.append(big); sheet.append(pic);
  if (f.code) { const c = el('div', 'line'); c.textContent = f.code; sheet.append(c); }
  card.hidden = false;
  const r = cell.getBoundingClientRect(), W = card.offsetWidth, H = card.offsetHeight;
  const above = Math.min(pic.offsetHeight + parseFloat(getComputedStyle(sheet).paddingTop) * 2, H);
  const clamp = (v, hi) => Math.max(8, Math.min(v, hi - 8));
  const x = clamp(r.left + r.width / 2 - W / 2, vw - W);
  const y = clamp(r.top + r.height / 2 - above / 2, innerHeight - H);
  card.style.left = `${x + scrollX}px`; card.style.top = `${y + scrollY}px`;     // scrolls with the grid
  card.style.transformOrigin = `${r.left + r.width / 2 - x}px ${r.top + r.height / 2 - y}px`;
  const still = !animate || matchMedia('(prefers-reduced-motion: reduce)').matches;
  card.animate([{ scale: r.width / size, opacity: 0.4 }, { scale: 1, opacity: 1 }], { duration: still ? 0 : 120, easing: 'ease-out' });
}
// --- the card can be picked up and moved; a press without movement is a click
let held = null, dragged = false;
function place(x, y) {
  const top = scrollY + 8, bottom = scrollY + innerHeight - card.offsetHeight - 8;
  const right = document.documentElement.clientWidth - card.offsetWidth - 8;
  card.style.left = `${Math.max(8, Math.min(x, right))}px`;
  card.style.top = `${Math.max(top, Math.min(y, bottom))}px`;
}
card.addEventListener('dragstart', (e) => e.preventDefault());        // not the browser's own link dragging
addEventListener('pointerdown', () => { dragged = false; }, true);     // a drag released outside the window sends no click to clear this
card.addEventListener('pointerdown', (e) => {
  if (e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.target.closest('#close')) return;
  held = { id: e.pointerId, x: e.clientX, y: e.clientY, left: card.offsetLeft, top: card.offsetTop, slop: e.pointerType === 'touch' ? 8 : 4 };
});
addEventListener('pointermove', (e) => {
  if (!held || e.pointerId !== held.id) return;
  const dx = e.clientX - held.x, dy = e.clientY - held.y;
  if (!dragged) {
    if (Math.hypot(dx, dy) < held.slop) return;
    dragged = true; card.setPointerCapture(held.id); card.classList.add('held');
  }
  place(held.left + dx, held.top + dy);
});
function drop(e) {
  if (!held || e.pointerId !== held.id) return;
  held = null; card.classList.remove('held');
  if (dragged) history.replaceState({ card: open.f.id, x: card.offsetLeft, y: card.offsetTop }, '');
}
addEventListener('pointerup', drop);
addEventListener('pointercancel', drop);

function hide() {
  if (!open) return;
  open = null; card.hidden = true; history.replaceState(null, '');
}
addEventListener('click', (e) => {
  if (dragged) { dragged = false; e.preventDefault(); return; }   // letting go after a drag is not a click
  if (e.metaKey || e.ctrlKey || e.shiftKey || e.button) return;   // these open the page in a new tab, as links do
  if (e.target.closest('#close')) return hide();
  if (e.target.closest('#card')) return;                   // a click on the card follows its link
  const c = e.target.closest('.cell');
  if (c) { e.preventDefault(); show(c); } else hide();
});

// --- search: type anywhere ---------------------------------------------
let q = '';
function search() {
  const words = q.toLowerCase().split(/\s+/).filter(Boolean);
  let n = 0;
  for (const c of cells) {
    const t = data.books[c.f.book].text, ok = words.every((w) => t.includes(w));
    c.classList.toggle('miss', words.length > 0 && !ok);
    c.classList.toggle('found', words.length > 0 && ok);
    n += ok;
  }
  queryEl.textContent = q ? `${q}${n ? '' : '  (nothing)'}` : '';
  if (words.length && n) {
    const hits = cells.filter((c) => c.classList.contains('found'));
    if (!hits.some((c) => { const r = c.getBoundingClientRect(); return r.bottom > 0 && r.top < innerHeight; })) hits[0].scrollIntoView({ block: 'center' });
  }
}
addEventListener('keydown', (e) => {
  if (e.metaKey || e.ctrlKey || e.altKey) return;
  if (e.key === 'Escape') { if (open) return hide(); q = ''; }
  else if (e.key === 'Backspace' && q) q = q.slice(0, -1);
  else if (e.key.length === 1 && (e.key !== ' ' || q)) q += e.key;
  else return;
  e.preventDefault(); hide(); search();
});

apply();
addEventListener('resize', () => { hide(); apply(); });
const was = cells.find((c) => c.f.id === history.state?.card);
const at = history.state;
if (was) requestAnimationFrame(() => { show(was, false); if (at.x !== undefined) { place(at.x, at.y); history.replaceState(at, ''); } });
