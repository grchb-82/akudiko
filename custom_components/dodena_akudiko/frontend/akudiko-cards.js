/* Dashboard cards of DODENA AKUDIKO: "akudiko-status-card" and "akudiko-location-card".
 * The integration prepares all data; names are only ever inserted as text. */
const BASE = new URL('.', import.meta.url).href;
const COLOR = {
  orange: '#ff9966', purple: '#cc99cc', blue: '#9999ff', peach: '#ffcc99', red: '#cc4444', dark: '#2a2a3a',
};
const RAILS = [COLOR.blue, COLOR.purple, COLOR.peach, COLOR.orange];

if (!document.fonts.check('16px "AKUDIKO LCARS"') || ![...document.fonts].some((f) => f.family.includes('AKUDIKO LCARS'))) {
  const font = new FontFace('AKUDIKO LCARS', `url(${BASE}antonio-bold.ttf)`);
  font.load().then((loaded) => document.fonts.add(loaded)).catch(() => {});
}

const STYLE = `
  :host { display: block; }
  .card { background: #000; color: ${COLOR.peach}; padding: 12px; border-radius: var(--ha-card-border-radius, 12px);
    font-family: "AKUDIKO LCARS", "Antonio", "Arial Narrow", sans-serif; text-transform: uppercase; font-size: 16px;
    display: flex; flex-direction: column; gap: 4px; }
  .top, .bottom { display: flex; gap: 4px; }
  .top { height: 56px; } .bottom { height: 44px; align-items: flex-end; }
  .corner { width: 96px; flex: none; position: relative; }
  .top .corner { border-radius: 40px 0 0 0; } .bottom .corner { border-radius: 0 0 0 36px; height: 44px; }
  .corner::after { content: ""; position: absolute; left: 100%; width: 20px; height: 20px; }
  .top .corner::after { top: 20px; background: radial-gradient(circle at 100% 100%, transparent 19.5px, var(--c) 20px); }
  .bottom .corner::after { bottom: 16px; background: radial-gradient(circle at 100% 0, transparent 19.5px, var(--c) 20px); }
  .bar { height: 20px; } .bottom .bar { height: 16px; } .grow { flex: 1; } .joined { margin-left: -4px; }
  .end { width: 22px; border-radius: 0 10px 10px 0; } .bottom .end { border-radius: 0 8px 8px 0; }
  h2 { margin: 0; padding: 0 6px; font: inherit; font-size: 26px; line-height: 22px; white-space: nowrap; }
  .row { display: flex; gap: 12px; min-height: 92px; }
  .rail { width: 96px; flex: none; box-sizing: border-box; color: #000; padding: 6px 8px; display: flex;
    flex-direction: column; justify-content: flex-end; align-items: flex-end; line-height: 1.2; text-align: right; }
  .rail small { font-size: 13px; }
  .main { flex: 1; min-width: 0; display: flex; flex-direction: column; justify-content: center; gap: 6px;
    border-bottom: 3px solid #333355; }
  .line { display: flex; align-items: baseline; gap: 10px; justify-content: space-between; }
  .name { font-size: 24px; line-height: 1.1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .detail { font-size: 14px; color: ${COLOR.blue}; white-space: nowrap; }
  .cells { display: flex; gap: 3px; align-items: center; }
  .cells i { width: 11px; height: 16px; } .cells span { margin-left: 6px; font-size: 17px; }
  .chips { display: flex; flex-wrap: wrap; gap: 4px; min-height: 20px; }
  .chips span { color: #000; border-radius: 10px; padding: 0 12px; font-size: 14px; line-height: 20px; }
  button { font: inherit; text-transform: inherit; border: 0; color: #000; cursor: pointer; }
  button:focus-visible, .row:focus-visible { outline: 3px solid #fff; outline-offset: -3px; }
  .body { display: flex; gap: 12px; }
  .keys { width: 96px; flex: none; display: flex; flex-direction: column; gap: 4px; }
  .keys button { min-height: 48px; font-size: 17px; padding: 0 8px 6px; display: flex; align-items: flex-end;
    justify-content: flex-end; text-align: right; overflow-wrap: anywhere; }
  .keys div { flex: 1; min-height: 12px; background: ${COLOR.purple}; }
  .view { flex: 1; min-width: 0; min-height: 330px; display: flex; flex-direction: column; gap: 4px; }
  .place { font-size: 30px; line-height: 1.1; } .note { font-size: 15px; color: ${COLOR.blue}; }
  svg { width: 100%; flex: 1; min-height: 260px; max-height: 420px; } svg text { font-family: inherit; }
  .deck { display: flex; gap: 6px; min-height: 52px; background: none; padding: 0; color: inherit; text-align: left; width: 100%; }
  .deck b { width: 76px; flex: none; border-radius: 26px 0 0 26px; color: #000; display: flex; align-items: center;
    justify-content: center; font-weight: inherit; }
  .deck span { flex: 1; min-width: 0; padding: 6px 12px; font-size: 15px; display: block; box-sizing: border-box; }
  .deck em { display: block; font-style: normal; color: ${COLOR.orange}; }
  .empty { padding: 24px 0; font-size: 20px; }
`;

/** Creates an element; strings become text, never markup. */
function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === 'style') node.style.cssText = value;
    else if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
    else if (value !== undefined && value !== false) node.setAttribute(key, value);
  }
  node.append(...children.filter((child) => child !== null && child !== undefined));
  return node;
}
const FADED = 'rgba(255,153,102,.75)';
const RECENT = 900;   // seconds; afterwards the last place is only outlined
/** Where a beacon is, or where it was received last; "room" and "deck" are missing if nothing is known. */
function seen(beacon) {
  if (beacon.received) return { room: beacon.room, deck: beacon.deck, now: true, recent: true };
  const last = beacon.last || { room: '', deck: null, age: 0 };
  return { ...last, now: false, recent: !!beacon.last && last.age < RECENT };
}
/** Time since the last reception, for example "vor 12 min". */
function ago(seconds) {
  if (seconds < 120) return `vor ${seconds} s`;
  return seconds < 7200 ? `vor ${Math.round(seconds / 60)} min` : `vor ${Math.round(seconds / 3600)} h`;
}

/** Paths for the areas and the outer lines of a room; "on" places a point on the picture. */
const line = (points) => `M${points.map((point) => point.map((value) => value.toFixed(1)).join(' ')).join('L')}`;
const areas = (room, on) => room.shapes.map(([left, lower, right, upper]) =>
  `${line([on(left, lower), on(right, lower), on(right, upper), on(left, upper)])}Z`).join('');
const edges = (room, on) => room.edges.map(([x1, y1, x2, y2]) => line([on(x1, y1), on(x2, y2)])).join('');

function svg(tag, props = {}, ...children) {
  const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [key, value] of Object.entries(props)) node.setAttribute(key, value);
  node.append(...children);
  return node;
}
const block = (kind, color) => el('div', { class: kind, style: `background:${color};--c:${color}` });
const top = (title, main, second) => el('div', { class: 'top' }, block('corner', main), block('bar joined grow', main),
  block('bar grow', second), el('h2', { style: `color:${main}` }, title), block('bar end', COLOR.blue));
const bottom = (main, second) => el('div', { class: 'bottom' }, block('corner', main), block('bar joined grow', main),
  el('div', { class: 'bar', style: `background:${COLOR.peach};width:48px` }), block('bar end grow', second));

/** Common part: asks the integration regularly while the card is visible. */
class AkudikoCard extends HTMLElement {
  setConfig(config) {
    this.config = config || {};
    if (!this.shadowRoot) this.attachShadow({ mode: 'open' });
    this.render();
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) this.load();
  }

  connectedCallback() {
    this.timer = setInterval(() => this.load(), this.constructor.interval);
    this.load();
  }

  disconnectedCallback() { clearInterval(this.timer); }

  async load() {
    if (!this._hass || !this.isConnected || document.hidden || this.loading) return;
    this.loading = true;
    try {
      this.data = await this._hass.callWS({ type: this.constructor.request });
      this.problem = undefined;
    } catch (error) {
      this.data = undefined;
      this.problem = error && error.code === 'unauthorized' ? 'Nicht freigegeben' : 'AKUDIKO nicht erreichbar';
    }
    this.loading = false;
    this.render();
  }

  show(...content) {
    if (!this.shadowRoot) return;
    // Rebuilding must not take the keyboard focus away.
    const focused = this.shadowRoot.activeElement && this.shadowRoot.activeElement.getAttribute('data-key');
    this.shadowRoot.replaceChildren(el('style', {}, STYLE), el('ha-card', {}, el('div', { class: 'card' }, ...content)));
    if (focused) [...this.shadowRoot.querySelectorAll('[data-key]')].find((n) => n.getAttribute('data-key') === focused)?.focus();
  }

  getGridOptions() { return { columns: 12, min_columns: 6 }; }
  static getStubConfig() { return {}; }
}

class AkudikoStatusCard extends AkudikoCard {
  static interval = 10000;
  static request = 'dodena_akudiko/status';

  getCardSize() { return 3 + 2 * ((this.data && this.data.devices.length) || 1); }

  render() {
    const devices = this.data ? this.data.devices : [];
    const online = devices.filter((device) => device.online).length;
    const rows = devices.length ? devices.map((device, index) => this.row(device, index))
      : [el('div', { class: 'empty' }, this.problem || (this.data ? 'Kein AKUDIKO eingetragen' : 'Warte auf Daten'))];
    this.show(top(this.config.title || (devices.length ? `AKUDIKO ${online}/${devices.length}` : 'AKUDIKO'), COLOR.orange, COLOR.purple),
      ...rows, bottom(COLOR.purple, COLOR.orange));
  }

  row(device, index) {
    const color = device.online ? RAILS[index % RAILS.length] : COLOR.red;
    const details = [device.version && `V ${device.version}`,
      device.online ? device.wifi !== null && `${device.wifi} dBm` : device.since && this.since(device.since)];
    const admin = this._hass && this._hass.user && this._hass.user.is_admin;
    const open = () => this.open(device.id);
    return el('div', {
      class: 'row', 'data-key': device.id, role: admin ? 'button' : undefined, tabindex: admin ? 0 : undefined,
      style: admin ? 'cursor:pointer' : '', 'aria-label': `${device.name}, ${device.online ? 'online' : 'offline'}`,
      ...(admin && { onclick: open, onkeydown: (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); open(); } } }),
    },
    el('div', { class: 'rail', style: `background:${color}` }, device.online ? 'online' : 'offline',
      el('small', {}, device.akudiko ? 'AKUDIKO' : 'Anker')),
    el('div', { class: 'main' },
      el('div', { class: 'line' }, el('span', { class: 'name' }, device.name),
        el('span', { class: 'detail', style: 'text-transform:none' }, details.filter(Boolean).join(' · '))),
      this.battery(device), el('div', { class: 'chips' }, ...this.chips(device))));
  }

  battery({ battery, low, online }) {
    const known = online && battery !== null;
    const cells = Array.from({ length: 10 }, (_, i) => el('i', {
      style: `background:${known && i < Math.max(1, Math.round(battery / 10)) ? (low ? COLOR.orange : COLOR.peach) : COLOR.dark}` }));
    return el('div', { class: 'cells', role: 'img', 'aria-label': known ? `Akku ${battery} Prozent` : 'Akku unbekannt' },
      ...cells, el('span', {}, known ? `${battery} %` : '–'));
  }

  chips(device) {
    const chip = (text, color) => el('span', { style: `background:${color}` }, text);
    return [
      device.online && ['Rot', 'Gelb'].includes(device.alert) && chip(`Alarm ${device.alert}`, device.alert === 'Rot' ? COLOR.red : '#ffcc33'),
      device.online && device.private && chip('Privat', COLOR.purple),
      device.online && device.night && chip('Nacht', COLOR.red),
      device.online && device.alarm && chip(`Wecker ${device.alarm}`, COLOR.peach),
      device.online && device.low && chip('Akku niedrig', COLOR.orange),
      device.update && chip('Update offen', COLOR.orange),
    ].filter(Boolean);
  }

  since(time) {
    const at = new Date(time), today = new Date().toDateString() === at.toDateString();
    return `seit ${at.toLocaleString('de-DE', today ? { hour: '2-digit', minute: '2-digit' }
      : { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' })}`;
  }

  open(id) {
    history.pushState(null, '', `/config/devices/device/${encodeURIComponent(id)}`);
    window.dispatchEvent(new CustomEvent('location-changed', { detail: { replace: false } }));
  }
}

/** Dotted line from a beacon to an anchor that its position comes from; paler if the anchor is on another deck. */
const ray = (from, to, near, scale = 1, color = COLOR.purple) => svg('path', { d: line([from, to]), fill: 'none', stroke: color, 'stroke-width': 2.5 / scale,
  'stroke-linecap': 'round', 'stroke-dasharray': `0.1 ${6 / scale}`, 'stroke-opacity': near ? 1 : 0.55 });

class AkudikoLocationCard extends AkudikoCard {
  static interval = 5000;
  static request = 'dodena_akudiko/location';

  view = 'cube';
  chosen = null;   // name of the beacon
  deck = null;     // chosen in the list, otherwise the deck of the beacon
  zoomed = false;

  getCardSize() { return 9; }

  select(changes) {
    Object.assign(this, changes);
    this.render();
  }

  render() {
    const beacons = this.data ? this.data.beacons : [];
    const beacon = beacons.find((b) => b.name === this.chosen) || beacons[0];
    const content = beacon ? this.content(beacon)
      : [el('div', { class: 'empty' }, this.problem || (this.data ? 'Kein Beacon freigegeben' : 'Warte auf Daten'))];
    const key = (name, active, action) => el('button', {
      'data-key': name, 'aria-pressed': String(active), style: `background:${active ? COLOR.orange : COLOR.blue}`, onclick: action }, name);
    this.show(top(this.config.title || 'Ortung', COLOR.purple, COLOR.orange),
      el('div', { class: 'body' },
        el('div', { class: 'keys' },
          ...beacons.map((b) => key(b.name, b === beacon, () => this.select({ chosen: b.name, deck: null }))),
          el('div'),
          key('3D', this.view === 'cube', () => this.select({ view: 'cube', deck: null })),
          key('Liste', this.view === 'list', () => this.select({ view: 'list', deck: null })),
          key('Karte', this.view === 'map', () => this.select({ view: 'map', deck: null, zoomed: false }))),
        el('div', { class: 'view' }, ...content)),
      bottom(COLOR.purple, COLOR.blue));
  }

  content(beacon) {
    const at = seen(beacon), named = [at.room, at.deck !== null && `Deck ${at.deck}`].filter(Boolean).join(' · ');
    const place = at.now ? [beacon.room || 'Unbekannt', beacon.deck !== null && `Deck ${beacon.deck}`].filter(Boolean).join(' · ')
      : !named ? (beacon.away ? 'Unterwegs' : 'Kein Empfang') : at.recent ? named : `Zuletzt ${named}`;
    const note = !at.now ? (named ? `Kein Empfang · ${ago(at.age)}` : '') : [beacon.unsure ? 'unsicher' : 'sicher', `vor ${beacon.age} s`,
      beacon.range !== null && `${beacon.range.toLocaleString('de-DE')} m entfernt`].filter(Boolean).join(' · ');
    const picture = this.view === 'list' ? this.list(beacon)
      : !this.data.width ? el('div', { class: 'empty' }, 'Keine Räume eingetragen') : this.view === 'map' ? this.map(beacon) : this.cube(beacon);
    return [el('div', { class: 'place', style: at.now ? '' : `color:${FADED}` }, place), el('div', { class: 'note' }, note), ...[picture].flat()];
  }

  /** Decks one above the other in oblique view. */
  cube(beacon) {
    const at = seen(beacon);
    const { decks, rooms, anchors } = this.data, space = 58, width = 210, depth = 0.42 * 130, slant = 95;
    const height = decks.length * space, top = depth + 12;
    const point = (x, y, level) => [60 + x * width + y * slant, top + height - level * space - y * depth];
    const face = (level) => `${line([[0, 0], [1, 0], [1, 1], [0, 1]].map(([x, y]) => point(x, y, level)))}Z`;
    const root = svg('svg', { viewBox: `0 0 380 ${height + top + 8}`, role: 'img', 'aria-label': 'Haus mit allen Decks' });
    const lines = svg('g', { fill: 'none', stroke: COLOR.blue, 'stroke-width': 1.5 });
    for (let level = 0; level <= decks.length; level += 1) {
      lines.append(svg('path', { d: face(level), stroke: level % decks.length ? COLOR.purple : COLOR.blue, 'stroke-opacity': level % decks.length ? 0.55 : 1 }));
    }
    for (const [x, y] of [[0, 0], [1, 0], [1, 1], [0, 1]]) lines.append(svg('path', { d: line([point(x, y, 0), point(x, y, decks.length)]) }));
    root.append(lines);
    decks.forEach((deck, level) => {
      const [x, y] = point(0, 0, level);
      root.append(svg('text', { x: x - 12, y: y - 12, fill: deck !== at.deck ? COLOR.peach : at.now ? COLOR.orange : FADED, 'text-anchor': 'end', 'font-size': 16 }, String(deck)));
    });
    const level = decks.indexOf(at.deck), here = level >= 0 && at.now && beacon.x !== undefined;
    // Anchors are as high above the floor as the beacon.
    const used = here && beacon.anchors ? beacon.anchors : [], high = 0.45;
    anchors.forEach((anchor, number) => {
      if (!decks.includes(anchor.deck)) return;
      const [x, y] = point(anchor.x, anchor.y, decks.indexOf(anchor.deck) + high), counts = used.includes(number);
      if (counts) root.append(ray(point(beacon.x, beacon.y, level + high), [x, y], anchor.deck === at.deck));
      root.append(svg('rect', { x: x - 3, y: y - 3, width: 6, height: 6, fill: COLOR.purple, 'fill-opacity': counts ? 1 : 0.35 }));
    });
    // Badges of other persons that helped as moving anchors
    for (const badge of here ? beacon.badges ?? [] : []) {
      root.append(ray(point(beacon.x, beacon.y, level + high), point(badge.x, badge.y, decks.indexOf(badge.deck) + high), badge.deck === at.deck, 1, COLOR.peach));
    }
    if (level >= 0) {
      for (const room of rooms.filter((r) => r.deck === at.deck)) {
        const last = !at.now && room.name === at.room, on = (x, y) => point(x, y, level);
        if (last && at.recent) root.append(svg('path', { d: areas(room, on), fill: 'rgba(255,153,102,.2)' }));
        root.append(svg('path', { d: edges(room, on), fill: 'none',
          stroke: last ? COLOR.orange : COLOR.peach, 'stroke-opacity': 0.7, ...(last && { 'stroke-dasharray': '4 4' }) }));
      }
      if (here) {
        const [x, y] = point(beacon.x, beacon.y, level), [, above] = point(beacon.x, beacon.y, level + high);
        root.append(svg('path', { d: `M${x} ${y}V${above}`, stroke: COLOR.orange, 'stroke-width': 2 }),
          svg('circle', { cx: x, cy: above, r: 8, fill: COLOR.orange, 'fill-opacity': beacon.measured ? 1 : 0.6 }));
      }
    }
    return root;
  }

  list(beacon) {
    const { decks, rooms, beacons } = this.data;
    return [...decks].reverse().map((deck, index) => {
      const color = [COLOR.purple, COLOR.blue, COLOR.peach][index % 3];
      const names = rooms.filter((room) => room.deck === deck)
        .map((room) => (room.part && room.part !== room.name ? `${room.name} (${room.part})` : room.name)).join(' · ');
      const here = beacons.map((b) => [b, seen(b)]).filter(([, at]) => at.deck === deck)
        .map(([b, at]) => el('em', at.now ? {} : { style: `color:${FADED}` },
          [`${b === beacon ? '● ' : ''}${b.name}`, at.room, !at.now && ago(at.age)].filter(Boolean).join(' · ')));
      return el('button', { class: 'deck', 'data-key': `deck${deck}`, onclick: () => this.select({ view: 'map', deck, zoomed: false }) },
        el('b', { style: `background:${color}` }, `Deck ${deck}`),
        el('span', { style: `border:2px solid ${color}` }, names || '–', ...here));
    });
  }

  map(beacon) {
    const { decks, rooms, anchors, width, depth } = this.data;
    const at = seen(beacon), deck = this.deck ?? at.deck ?? decks[1], here = beacon.received && beacon.deck === deck && beacon.x !== undefined;
    const w = 360, h = Math.max(150, Math.min(420, (w * depth) / width)), zoomed = this.zoomed && here;
    // As on the device, the y axis points upwards.
    const x = (v) => v * w, y = (v) => (1 - v) * h;
    const shown = rooms.filter((room) => room.deck === deck && room.shapes.length);
    // The section stays within the house.
    const left = zoomed ? Math.max(0, Math.min(w / 2, x(beacon.x) - w / 4)) : 0;
    const upper = zoomed ? Math.max(0, Math.min(h / 2, y(beacon.y) - h / 4)) : 0;
    const scale = zoomed ? 2 : 1;
    const root = svg('svg', { viewBox: `${left - 4} ${upper - 4} ${w / scale + 8} ${h / scale + 8}`, role: 'img', 'aria-label': `Karte von Deck ${deck}` });
    root.style.cursor = here ? 'zoom-in' : '';
    root.append(svg('rect', { x: 0, y: 0, width: w, height: h, fill: 'none', stroke: COLOR.blue, 'stroke-width': 2 / scale }));
    for (const room of shown) {
      // The first area is the largest one and carries the name.
      const [start, , end, top] = room.shapes[0], on = (a, b) => [x(a), y(b)];
      const last = !at.now && at.deck === deck && room.name === at.room;
      const filled = (room.name === beacon.room && here) || (last && at.recent);
      if (filled) root.append(svg('path', { d: areas(room, on), fill: `rgba(255,153,102,${last ? 0.1 : 0.18})` }));
      root.append(svg('path', { d: edges(room, on), fill: 'none', stroke: last ? COLOR.orange : COLOR.blue,
        'stroke-width': 2 / scale, 'stroke-linecap': 'square', ...(last && { 'stroke-dasharray': '6 5' }) }));
      const size = Math.min(15, x(end - start) / Math.max(3, room.name.length) * 1.9) / (zoomed ? 1.4 : 1);
      root.append(svg('text', { x: x(start) + 5, y: y(top) + size + 3, fill: COLOR.peach, 'font-size': size }, room.name));
    }
    const used = here && beacon.anchors ? beacon.anchors : [];
    anchors.forEach((anchor, number) => {
      const own = anchor.deck === deck, counts = used.includes(number), at = [x(anchor.x), y(anchor.y)];
      if (!own && !counts) return;
      if (counts) root.append(ray([x(beacon.x), y(beacon.y)], at, own, scale));
      const size = (own ? 8 : 7) / scale;
      root.append(svg('rect', { x: at[0] - size / 2, y: at[1] - size / 2, width: size, height: size,
        ...(own ? { fill: COLOR.purple } : { fill: '#000', stroke: COLOR.purple, 'stroke-width': 1.5 / scale }) }));
      // An anchor on another deck lies above or below this place.
      const outer = at[0] > w - 24;
      if (!own) root.append(svg('text', { x: at[0] + (outer ? -7 : 7) / scale, y: at[1] + 4 / scale, fill: COLOR.purple, 'font-size': 11 / scale,
        'text-anchor': outer ? 'end' : 'start' }, `D${anchor.deck}`));
    });
    for (const badge of here ? beacon.badges ?? [] : []) {
      root.append(ray([x(beacon.x), y(beacon.y)], [x(badge.x), y(badge.y)], badge.deck === deck, scale, COLOR.peach));
    }
    if (here) {
      if (beacon.measured) root.append(svg('ellipse', { cx: x(beacon.x), cy: y(beacon.y), rx: (beacon.error / width) * w, ry: (beacon.error / depth) * h, fill: 'rgba(255,153,102,.12)', stroke: COLOR.orange, 'stroke-dasharray': '4 4', 'stroke-width': 1 / scale }));
      root.append(svg('circle', { cx: x(beacon.x), cy: y(beacon.y), r: 8 / scale, fill: COLOR.orange, 'fill-opacity': beacon.measured ? 1 : 0.6 }));
    }
    const zoom = () => here && this.select({ zoomed: !this.zoomed });
    root.addEventListener('click', zoom);
    const caption = !shown.length ? 'Keine Räume eingetragen' : here ? (zoomed ? 'Tippen: ganzes Deck' : 'Tippen: vergrößern') : !beacon.received ? '' : beacon.part ? `Beacon außerhalb der Karte: ${beacon.part}` : 'Beacon auf anderem Deck';
    return [root, here ? el('button', { class: 'note', 'data-key': 'zoom', style: 'background:none;text-align:left;padding:0', onclick: zoom }, `Deck ${deck} · ${caption}`)
      : el('div', { class: 'note' }, `Deck ${deck}${caption ? ` · ${caption}` : ''}`)];
  }
}

for (const [name, card, title, description] of [
  ['akudiko-status-card', AkudikoStatusCard, 'AKUDIKO Status', 'Zustand aller AKUDIKOs und Anker'],
  ['akudiko-location-card', AkudikoLocationCard, 'AKUDIKO Ortung', '3D-Ansicht, Deckliste und Karte der freigegebenen Beacons'],
]) {
  if (customElements.get(name)) continue;
  customElements.define(name, card);
  window.customCards = window.customCards || [];
  window.customCards.push({ type: name, name: title, description, preview: false });
}
