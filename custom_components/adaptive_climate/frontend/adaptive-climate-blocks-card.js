(() => {
const TAG = 'adaptive-climate-blocks-card';
const DASH = '–';
const PERIODS = 3;
const DEFAULT_PERIOD = 900;
const BINS = 72;
const REDRAW_MS = 60000;

const num = (v) => (typeof v === 'number' && Number.isFinite(v) ? v : null);
const isObj = (v) => !!v && typeof v === 'object' && !Array.isArray(v);
const ts = (v) => {
  const t = typeof v === 'string' ? Date.parse(v) : NaN;
  return Number.isFinite(t) ? t : null;
};
const share = (output) => Math.min(100, Math.abs(output || 0)) / 100;
let LOCALE = {};
const clock = (ms) => {
  const d = new Date(ms);
  try {
    return d.toLocaleTimeString(LOCALE.language, { hour: '2-digit', minute: '2-digit', timeZone: LOCALE.timeZone });
  } catch (e) {
    return d.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' });
  }
};

function zoneOf(id, s) {
  const a = (s && s.attributes) || {};
  const hb = isObj(a.heating_blocks) && num(a.heating_blocks.period) >= 1 ? a.heating_blocks : null;
  return {
    id,
    ok: !!s && s.state !== 'unavailable',
    name: String(a.friendly_name || id),
    off: !!s && s.state === 'off',
    cool: !!s && (s.state === 'cool' || a.hvac_action === 'cooling'),
    output: num(a.control_output),
    hb,
  };
}

function axis(zones, nowMs) {
  const longest = Math.max(0, ...zones.map((z) => (z.hb ? z.hb.period : 0)));
  const period = (longest || DEFAULT_PERIOD) * 1000;
  return { start: nowMs - PERIODS * period, end: nowMs + PERIODS * period, period };
}

function realBlocks(hb, nowMs, output) {
  const out = [];
  let openStart = null;
  (Array.isArray(hb.recent) ? hb.recent : []).forEach((r) => {
    const start = Array.isArray(r) ? ts(r[0]) : null;
    if (start === null) return;
    if (r[1] === null) {
      openStart = start;
      return;
    }
    const end = ts(r[1]);
    if (end !== null && end > start) out.push({ start, end });
  });
  const until = ts(hb.open_until);
  if (until !== null) out.push({ start: openStart ?? nowMs, end: Math.max(until, nowMs) });
  else if (openStart !== null) out.push({ start: openStart, end: nowMs });
  const next = ts(hb.next_open_at);
  const len = share(output) * hb.period * 1000;
  if (next !== null && len > 0) {
    const start = Math.max(next, nowMs);
    out.push({ start, end: start + len });
  }
  return out;
}

function projected(hb, output, real, nowMs, endMs) {
  const period = hb.period * 1000;
  const len = share(output) * period;
  const last = real[real.length - 1];
  if (!last || len <= 0 || last.end <= nowMs) return [];
  const out = [];
  const first = Math.max(1, Math.ceil((last.end - last.start) / period));
  for (let s = last.start + first * period; s < endMs; s += period) out.push({ start: s, end: s + len });
  return out;
}

function openCount(rows, binStartMs, binEndMs) {
  return rows.filter((blocks) => blocks.some((b) => b.start < binEndMs && b.end > binStartMs)).length;
}

function rowOf(z, ax, nowMs) {
  const pct = z.output === null ? DASH : `${Math.round(share(z.output) * 100)}%`;
  const demand = share(z.output) > 0;
  const row = { z, pct, real: [], proj: [], level: null, nodata: 0, say: '' };
  if (!z.ok) {
    row.say = 'Unavailable';
    row.label = `${z.name}: unavailable`;
    return row;
  }
  const until = z.hb ? ts(z.hb.open_until) : null;
  const recent = z.hb && Array.isArray(z.hb.recent) ? z.hb.recent : [];
  const last = recent[recent.length - 1];
  // A minimum pulse from the duty accumulator opens the valve without an open_until.
  const open = until !== null || (Array.isArray(last) && last[1] === null);
  if (z.off) row.say = 'Off';
  else if (z.output !== null && !demand && !open) row.say = 'No demand';
  if (!z.hb) {
    if (!row.say) row.level = share(z.output);
    if (row.level > 0) row.proj = [{ start: nowMs, end: ax.end }];
    row.label = `${z.name}: ${z.off ? 'off' : row.say ? 'no demand' : z.output === null ? 'modulating valve' : `valve at ${pct}`}`;
    return row;
  }
  row.real = realBlocks(z.hb, nowMs, z.output);
  if (!z.off) row.proj = projected(z.hb, z.output, row.real, nowMs, ax.end);
  row.nodata = Math.max(0, (nowMs - PERIODS * z.hb.period * 1000 - ax.start) / (ax.end - ax.start));
  const next = ts(z.hb.next_open_at);
  const state = until !== null ? `open until ${clock(Math.max(until, nowMs))}` : open ? 'open' : demand ? 'closed' : 'no demand';
  const parts = [z.off ? 'off' : state];
  if (next !== null && demand) parts.push(`next block ${next <= nowMs ? 'now' : clock(next)}`);
  if (z.output !== null) parts.push(`output ${pct}`);
  row.label = `${z.name}: ${parts.join(', ')}`;
  return row;
}

function summary(rows, ax) {
  const width = (ax.end - ax.start) / BINS;
  const real = rows.map((r) => r.real);
  const all = rows.map((r) => r.real.concat(r.proj));
  const bins = [];
  for (let i = 0; i < BINS; i++) {
    const a = ax.start + i * width;
    bins.push({ real: openCount(real, a, a + width), all: openCount(all, a, a + width) });
  }
  return { bins, max: Math.max(0, ...bins.map((b) => b.all)) };
}

const STYLE = `
:host { display: block; }
.wrap { container-type: inline-size; padding: 16px 16px 12px; color: var(--primary-text-color); font-size: 13px; line-height: 1.35; font-variant-numeric: tabular-nums;
  --hc: var(--state-climate-heat-color, var(--warning-color, #ff8100)); }
.cool { --hc: var(--state-climate-cool-color, #2b9af9); }
.top { margin-bottom: 8px; }
.top b { font-size: 16px; font-weight: 500; }
.empty { padding: 10px 0; color: var(--secondary-text-color); font-size: 14px; }
.row { display: grid; grid-template-columns: minmax(0, 1fr) 44px; grid-template-areas: "n n" "t p"; gap: 1px 8px; align-items: center; padding: 4px 0; }
.n { grid-area: n; font-weight: 500; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.t { grid-area: t; position: relative; height: 16px; border-radius: 3px; background: var(--secondary-background-color, rgba(127, 127, 127, .1)); }
.p { grid-area: p; text-align: right; color: var(--secondary-text-color); }
.sum { border-bottom: 1px solid var(--divider-color); padding-bottom: 8px; margin-bottom: 4px; }
.sum .t { height: 30px; background: none; border-bottom: 1px solid var(--divider-color); border-radius: 0; }
.sum .n, .sum .p { color: var(--secondary-text-color); font-weight: 400; }
.t > *, .sw > * { position: absolute; top: 0; bottom: 0; }
.sw > * { left: 0; right: 0; }
.g { width: 1px; background: var(--divider-color); }
.nd { left: 0; background: var(--secondary-text-color); opacity: .2; border-radius: 3px 0 0 3px; }
.b { background: var(--hc); border-radius: 2px; min-width: 2px; }
.f { border: 1px dashed var(--hc); box-sizing: border-box; border-radius: 2px; min-width: 2px;
  background: repeating-linear-gradient(-45deg, var(--hc) 0 1.5px, transparent 1.5px 5px); opacity: .55; }
.sum .b, .sum .f { top: auto; border-radius: 0; min-width: 0; }
.sum .f { border: 0; }
.t.lvl { height: 6px; margin: 5px 0; }
.lv { left: 0; background: var(--hc); border-radius: 3px; }
.now { left: calc(50% - 1px); top: -3px; bottom: -3px; width: 2px; background: var(--primary-text-color); border-radius: 1px; }
.say { left: 50%; right: 0; display: flex; align-items: center; justify-content: center; font-size: 11.5px; color: var(--secondary-text-color); }
.ax { position: relative; height: 16px; font-size: 11px; color: var(--secondary-text-color); }
.ax span { position: absolute; top: 2px; transform: translateX(-50%); white-space: nowrap; }
.ax .nl { color: var(--primary-text-color); font-weight: 500; }
.lg { display: flex; flex-wrap: wrap; gap: 4px 14px; margin-top: 8px; padding-top: 8px; border-top: 1px solid var(--divider-color); font-size: 11.5px; color: var(--secondary-text-color); }
.lg span { display: inline-flex; align-items: center; gap: 6px; }
.sw { position: relative; display: inline-block; width: 16px; height: 10px; }
@container (max-width: 379px) { .ax .odd { display: none; } }
@container (min-width: 480px) {
  .row { grid-template-columns: 110px minmax(0, 1fr) 44px; grid-template-areas: "n t p"; }
}`;

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

function at(cls, ms, ax) {
  const e = el('i', cls);
  e.style.left = `${((ms - ax.start) / (ax.end - ax.start)) * 100}%`;
  return e;
}

function span(cls, from, to, ax) {
  const a = Math.max(from, ax.start);
  const b = Math.min(to, ax.end);
  if (b <= a) return null;
  const e = el('i', cls);
  const w = ax.end - ax.start;
  e.style.left = `${((a - ax.start) / w) * 100}%`;
  e.style.width = `${((b - a) / w) * 100}%`;
  return e;
}

function ticks(ax) {
  const out = [];
  for (let t = Math.ceil(ax.start / ax.period) * ax.period; t <= ax.end; t += ax.period) out.push(t);
  return out;
}

class AdaptiveClimateBlocksCard extends HTMLElement {
  constructor() {
    super();
    this._config = {};
    this._seen = null;
    this._known = new Set();
    this.attachShadow({ mode: 'open' });
  }

  static getStubConfig() {
    return {};
  }

  setConfig(config) {
    const cfg = { ...(config || {}) };
    if (cfg.entities !== undefined && !Array.isArray(cfg.entities)) throw new Error('entities must be a list of climate entity ids');
    if (cfg.entities) cfg.entities = cfg.entities.map((e) => (e && e.entity) ?? e);
    this._config = cfg;
    this._seen = null;
    if (this._hass) this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  getCardSize() {
    return 2 + (this._count || 0);
  }

  connectedCallback() {
    clearInterval(this._timer);
    this._timer = setInterval(() => {
      this._seen = null;
      this._render();
    }, REDRAW_MS);
  }

  disconnectedCallback() {
    clearInterval(this._timer);
    this._timer = null;
  }

  _ids() {
    const st = this._hass.states;
    if (Array.isArray(this._config.entities)) return this._config.entities;
    // Unavailable entities lose their extra attributes, so remember zones once seen.
    Object.keys(st).forEach((id) => {
      if (id.startsWith('climate.') && st[id].attributes && st[id].attributes.integration === 'adaptive_climate') this._known.add(id);
    });
    return [...this._known].filter((id) => st[id]);
  }

  _render() {
    if (!this._hass || !this._hass.states) return;
    const ids = this._ids();
    const objs = ids.map((id) => this._hass.states[id]);
    const seen = this._seen;
    if (seen && seen.ids.length === ids.length && ids.every((id, i) => id === seen.ids[i] && objs[i] === seen.objs[i])) return;
    this._seen = { ids, objs };

    LOCALE = { language: this._hass.locale && this._hass.locale.language, timeZone: this._hass.config && this._hass.config.time_zone };
    const now = Date.now();
    const zones = ids.map((id, i) => zoneOf(id, objs[i]));
    const ax = axis(zones, now);
    const rows = zones.map((z) => rowOf(z, ax, now));
    this._count = rows.length;

    const card = el('ha-card');
    const wrap = el('div', 'wrap');
    const live = zones.filter((z) => z.ok);
    if (live.length && live.every((z) => z.cool)) wrap.classList.add('cool');
    const top = el('div', 'top');
    top.append(el('b', '', this._config.title || 'Heating blocks'));
    wrap.append(top);

    if (!rows.length) {
      wrap.append(el('div', 'empty', 'No Adaptive Climate zones found.'));
    } else {
      const grid = ticks(ax);
      wrap.append(this._summary(rows, ax, grid, now));
      rows.forEach((r) => wrap.append(this._row(r, ax, grid)));
      wrap.append(this._axis(ax, grid), this._legend(rows));
    }
    card.append(wrap);
    this.shadowRoot.replaceChildren(el('style', '', STYLE), card);
  }

  _track(ax, grid) {
    const t = el('div', 't');
    t.append(...grid.map((g) => at('g', g, ax)));
    return t;
  }

  _summary(rows, ax, grid, now) {
    const { bins, max } = summary(rows, ax);
    const row = el('div', 'row sum');
    const t = this._track(ax, grid);
    const width = (ax.end - ax.start) / BINS;
    bins.forEach((b, i) => {
      if (!max || !b.all) return;
      const prev = bins[i - 1];
      if (prev && prev.real === b.real && prev.all === b.all) return;
      let n = 1;
      while (i + n < BINS && bins[i + n].real === b.real && bins[i + n].all === b.all) n++;
      const a = ax.start + i * width;
      const solid = b.real ? span('b', a, a + n * width, ax) : null;
      const faded = b.all > b.real ? span('f', a, a + n * width, ax) : null;
      if (solid) {
        solid.style.height = `${(b.real / max) * 100}%`;
        t.append(solid);
      }
      if (faded) {
        faded.style.bottom = `${(b.real / max) * 100}%`;
        faded.style.height = `${((b.all - b.real) / max) * 100}%`;
        t.append(faded);
      }
    });
    t.append(el('i', 'now'));
    const open = openCount(rows.map((r) => r.real.concat(r.proj)), now, now + 1);
    row.setAttribute('role', 'img');
    row.setAttribute('aria-label', `Rooms open at once: ${open} now, at most ${max} in view`);
    row.append(el('span', 'n', 'Rooms open'), t, el('span', 'p', `max ${max}`));
    return row;
  }

  _row(r, ax, grid) {
    const row = el('div', r.z.cool ? 'row cool' : 'row');
    row.setAttribute('role', 'img');
    row.setAttribute('aria-label', r.label);
    const name = el('span', 'n', r.z.name);
    name.title = r.z.name;
    // A modulating valve has no blocks; its level is drawn as a meter, off the time axis.
    if (r.level !== null) {
      const t = el('div', 't lvl');
      const lv = el('i', 'lv');
      lv.style.width = `${r.level * 100}%`;
      t.append(lv);
      row.append(name, t, el('span', 'p', r.pct));
      return row;
    }
    const t = this._track(ax, grid);
    if (r.nodata > 0) {
      const nd = el('i', 'nd');
      nd.style.width = `${r.nodata * 100}%`;
      t.append(nd);
    }
    const blocks = [...r.real.map((b) => span('b', b.start, b.end, ax)), ...r.proj.map((b) => span('f', b.start, b.end, ax))];
    t.append(...blocks.filter(Boolean));
    if (r.say) t.append(el('span', 'say', r.say));
    t.append(el('i', 'now'));
    row.append(name, t, el('span', 'p', r.pct));
    return row;
  }

  _axis(ax, grid) {
    const row = el('div', 'row');
    row.setAttribute('aria-hidden', 'true');
    const labels = el('div', 'ax');
    labels.style.gridArea = 't';
    const w = ax.end - ax.start;
    grid.forEach((g) => {
      const x = (g - ax.start) / w;
      if (Math.abs(x - 0.5) < 0.08) return;
      const s = el('span', Math.round(g / ax.period) % 2 ? 'odd' : '', clock(g));
      s.style.left = `${x * 100}%`;
      labels.append(s);
    });
    const now = el('span', 'nl', 'now');
    now.style.left = '50%';
    labels.append(now);
    row.append(labels);
    return row;
  }

  _legend(rows) {
    const lg = el('div', 'lg');
    const key = (cls, text) => {
      const item = el('span');
      const sw = el('i', 'sw');
      sw.setAttribute('aria-hidden', 'true');
      sw.append(el('i', cls));
      item.append(sw, text);
      lg.append(item);
    };
    key('b', 'Open');
    key('f', 'If demand holds');
    if (rows.some((r) => r.nodata > 0)) key('nd', 'No data');
    return lg;
  }
}

window.AdaptiveClimateBlocksCard = { zoneOf, axis, realBlocks, projected, openCount, rowOf, summary };
if (!customElements.get(TAG)) customElements.define(TAG, AdaptiveClimateBlocksCard);
window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === TAG)) {
  window.customCards.push({
    type: TAG,
    name: 'Adaptive Climate heating blocks',
    description: 'When each zone’s valve was open, is open and is expected to open next, on one time axis.',
  });
}
})();
