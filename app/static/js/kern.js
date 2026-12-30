// HomeAtlas – Kern: Konstanten, Zustand der Daten, Laden, Ansichtswechsel, kleine Helfer.
import {hook, ui} from './zustand.js';

/* HomeAtlas – Oberfläche. Kein Build-Schritt, reines JS + SVG. */

const PAL = {BG: '#0b0f15', PANEL: '#111821', CHIP: '#19222e', BORDER: '#253042', TEXT: '#e6edf3', MUTED: '#8d9aab',
  FAINT: '#5d6a7c', TRUNK: '#d5dde6', TRUNKB: '#3a475a', LINK: '#79c0ff', OK: '#3fb950', BAD: '#f85149'};
const SPEED_W = {'100M': 1.4, '1G': 2.4, '2.5G': 3.8, '5G': 5.5, '10G': 8, '25G': 10, '40G': 12};
let TYPES = {internet: 'Internet', router: 'Router', firewall: 'Firewall', switch: 'Switch', ap: 'Access Point',
  hypervisor: 'Hypervisor', server: 'Server', nas: 'NAS', workstation: 'Workstation', client: 'Client', iot: 'IoT',
  printer: 'Drucker', vm: 'VM', container: 'Container', app: 'App', service: 'Dienst', other: 'Gerät',
  light: 'Lampe', plug: 'Steckdose', sensor: 'Sensor', thermostat: 'Thermostat', blind: 'Rollladen', lock: 'Türschloss', vacuum: 'Saugroboter',
  camera: 'Kamera', speaker: 'Lautsprecher', tv: 'TV / Medien', group: 'Bereich',
  patchpanel: 'Patchpanel', shelf: 'Rackboden', blank: 'Blende', cablemgmt: 'Kabelführung'};
const PASSIVE = new Set(['patchpanel', 'shelf', 'blank', 'cablemgmt']);   // Rack-Platzhalter: nur im Rack, nicht in der Topologie
const onShelf = id => S.devices.filter(d => (d.meta || {}).shelf === id);
const shelfOf = d => { const sh = dev((d.meta || {}).shelf); return sh && sh.type === 'shelf' && sh.rack_id ? sh : null; };
const API_COL = '#d2a8ff';
// Verbindungsarten. style: line = Kabel (VLAN-Farbe, Breite = Tempo), radio = Funk (gepunktet), bus = Feldbus/seriell (gestrichelt),
// arrow = Abfrage/Nachrichten mit Pfeil, logical = logisch. short erscheint als Beschriftung an der Verbindung.
const LK = {
  cable: {label: 'Kabel (Ethernet)', style: 'line'},
  wlan: {label: 'WLAN', style: 'radio', short: 'WLAN'},
  api: {label: 'API / Datenabfrage', style: 'arrow', short: 'API', col: '#d2a8ff'},
  logical: {label: 'logisch (VPN, Cloud)', style: 'logical'},
  zigbee: {label: 'Zigbee', style: 'radio', short: 'Zigbee', col: '#f0b72f', home: 1},
  zwave: {label: 'Z-Wave', style: 'radio', short: 'Z-Wave', col: '#39c5cf', home: 1},
  thread: {label: 'Thread', style: 'radio', short: 'Thread', col: '#bc8cff', home: 1},
  matter: {label: 'Matter (über WLAN/Ethernet/Thread)', style: 'logical', short: 'Matter', col: '#56d364', home: 1},
  ble: {label: 'Bluetooth / BLE', style: 'radio', short: 'BLE', col: '#4f9dff', home: 1},
  dect: {label: 'DECT ULE (FRITZ!Smart Home)', style: 'radio', short: 'DECT', col: '#ff7b72', home: 1},
  homematic: {label: 'Homematic IP / BidCoS', style: 'radio', short: 'HmIP', col: '#79c0ff', home: 1},
  enocean: {label: 'EnOcean', style: 'radio', short: 'EnOcean', col: '#7ee787', home: 1},
  rf: {label: 'Funk 433/868 MHz', style: 'radio', short: '433/868', col: '#e3b341', home: 1},
  lora: {label: 'LoRa / LoRaWAN', style: 'radio', short: 'LoRa', col: '#db61a2', home: 1},
  ir: {label: 'Infrarot', style: 'radio', short: 'IR', col: '#f778ba', home: 1},
  mqtt: {label: 'MQTT (Nachrichten über Broker)', style: 'arrow', short: 'MQTT', col: '#a5d6ff', home: 1},
  knx: {label: 'KNX (Bus)', style: 'bus', short: 'KNX', col: '#3fb950', home: 1},
  bus: {label: 'Feldbus (RS-485, Modbus, 1-Wire)', style: 'bus', short: 'Bus', col: '#a8b3bf', home: 1},
  usb: {label: 'USB / seriell (z. B. Funkstick)', style: 'bus', short: 'USB', col: '#c9d1d9', home: 1},
};
LK.wan = {label: 'Internetzugang (WAN)', style: 'wan', short: 'WAN', col: '#ffa657'};
const KINDS = ['cable', 'wan', ...Object.keys(LK).filter(k => k !== 'cable' && k !== 'wan')].map(k => [k, LK[k].label]);
// Internetzugang (ISP) eines Internet-Geräts
const ACCESS = {fiber: ['Glasfaser (FTTH)', 'Glasfaser'], vdsl: ['VDSL / Supervectoring', 'VDSL'], adsl: ['ADSL', 'ADSL'], cable: ['Kabel (DOCSIS)', 'Kabel'],
  lte: ['LTE', 'LTE'], '5g': ['5G', '5G'], sat: ['Satellit (z. B. Starlink)', 'Satellit'], wisp: ['Richtfunk', 'Richtfunk'], other: ['sonstiger', '']};
const IP4MODE = {dynamic: 'dynamisch', static: 'statisch', cgnat: 'CGNAT (geteilte IPv4)', dslite: 'DS-Lite (IPv4 über IPv6)', none: 'keine IPv4'};
const isNet = d => d && bt(d.type) === 'internet';
const ispOf = d => (d && d.meta && d.meta.isp) || {};
const liveOf = d => (d && d.meta && d.meta.isp_live) || null;
const bwTxt = i => i.down || i.up ? `${i.down || '?'}/${i.up || '?'} Mbit/s` : '';
const mbit = n => n >= 1000 && n % 1000 === 0 ? n / 1000 + ' Gbit/s' : n + ' Mbit/s';
const liveTxt = L => !L ? '' : L.status === 'down' || L.status === 'force_down' ? 'offline' : [L.delay != null ? Math.round(L.delay) + ' ms' : '', L.loss ? L.loss + ' % Verlust' : ''].filter(Boolean).join(' · ') || 'online';
const lkOf = l => LK[l.kind] || LK.cable;
// Farbe einer Verbindung: Kabel nach VLAN, WLAN nach SSID-Netz, sonst feste Farbe der Art
const lkCol = (l, vlanCol) => l.kind === 'wlan' ? wcol(l) : l.kind === 'logical' ? PAL.MUTED : (LK[l.kind] && LK[l.kind].col) || vlanCol;
const lkName = (l, me) => { const k = lkOf(l); if (l.kind === 'cable' || !LK[l.kind]) return null; if (k.style === 'arrow') return me == null ? k.short : (l.a_id === me ? k.short + ' →' : '← ' + k.short); return k.short || k.label; };
const BANDS = ['2,4 GHz', '5 GHz', '6 GHz', '2,4 + 5 GHz', '2,4 + 5 + 6 GHz'], SECS = ['WPA2', 'WPA2/WPA3', 'WPA3', 'WPA-Enterprise', 'offen'];
const TAB = 30, PAD = 16, GAP = 10;

let S = null; ui.view = 'topo'; ui.sel = null; ui.panelMode = null; ui.vfilter = null; ui.busy = false;
let multi = new Set(); ui.selMode = false;
ui.cards = new Map(); let cam = {x: 40, y: 60, k: 0.6}; ui.camSet = false;

const $ = (s, r = document) => r.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const main = $('#main'), panel = $('#panel');

async function api(method, url, body, raw) {
  const r = await fetch(url, {method, headers: body && !raw ? {'Content-Type': 'application/json'} : {},
    body: body ? (raw ? body : JSON.stringify(body)) : undefined});
  if (r.status === 401) { location.href = '/login'; throw new Error('Nicht angemeldet'); }
  if (!r.ok) {
    let msg = r.statusText;
    try { msg = (await r.json()).detail || msg; } catch (e) { /* kein JSON */ }
    throw new Error(msg);
  }
  return r.json();
}
function toast(msg, err) {
  const t = $('#toast');
  t.textContent = msg; t.className = err ? 'err' : ''; t.hidden = false;
  clearTimeout(toast.t); toast.t = setTimeout(() => { t.hidden = true; }, err ? 6000 : 2600);
}
async function run(fn, okMsg) {
  try { await fn(); if (okMsg) toast(okMsg); await load(); } catch (e) { toast(e.message, true); }
}

// ------------------------------------------------------------ Daten-Helfer
const dev = id => S.devices.find(d => d.id === id);
const kidsOf = id => S.devices.filter(d => d.parent_id === id);
const vlan = id => S.vlans.find(v => v.id === id);
const vcol = id => (vlan(id) || {}).color || PAL.TRUNKB;
let TYPEDEF = {};
// Icon eines Typs: eigenes Icon aus der Typ-Verwaltung, sonst das eingebaute Symbol (bei eigenen Typen das der Vorlage)
const typeIcon = t => { const x = TYPEDEF[t]; return (x && x.icon) || 'type-' + (x && x.custom ? x.base : (t || 'other')); };
const bt = t => (TYPEDEF[t] || {}).base || t;
const typeOpts = cur => (S && S.types ? S.types.filter(t => !t.hidden || t.key === cur).sort((a, b) => a.label.localeCompare(b.label, 'de')).map(t => [t.key, t.label]) : Object.entries(TYPES));
// eigene Icons tragen ihre Dateigröße/Zeit als Version, damit ein ersetztes Icon sofort überall erscheint
const iconUrl = n => '/api/icon/' + encodeURIComponent(n) + (n && n.startsWith('up-') ? '?v=' + (((S && S.icons) || []).find(i => i.name === n) || {}).v : '');
const icon = d => iconUrl(d.icon || typeIcon(d.type || 'other'));
const addrsOf = d => (d.meta && d.meta.addrs) || [];
const inVlan = (d, vid) => d.vlan_id === vid || addrsOf(d).some(a => a.vlan_id === vid);
const wlan = id => S.wlans.find(w => w.id === id);
const ssidsOf = id => S.wlans.filter(w => (w.aps || []).includes(id));
const vtag = v => v ? (v.vid != null ? 'VLAN ' + v.vid : v.name) : '';
function topDev(id) { let d = dev(id), n = 0; while (d && d.parent_id && n++ < 8) d = dev(d.parent_id) || d; return d || null; }
// Raum eines Geräts: eigener Eintrag, sonst der nächste übergeordnete (Host, Bridge, Bereich), sonst der Standort des Racks
const NOROOM = 'Ohne Raum';
function roomOf(d) {
  for (let x = d, n = 0; x && n < 10; x = x.parent_id ? dev(x.parent_id) : null, n++) if ((x.room || '').trim()) return x.room.trim();
  const t = roomUnit(d.id) || d, sh = (t.meta || {}).shelf ? dev(t.meta.shelf) : null;
  const rack = S.racks.find(r => r.id === (t.rack_id || (sh && sh.rack_id)));
  return ((rack && rack.location) || '').trim() || NOROOM;
}
// In der Raum-Ansicht zählen Bereiche (Gruppen) nicht: ihre Geräte stehen einzeln in ihrem Raum
function roomUnit(id) {
  let d = dev(id), n = 0;
  while (d && d.parent_id && n++ < 8) { const p = dev(d.parent_id); if (!p || p.type === 'group') break; d = p; }
  return d || null;
}
const allRooms = () => [...new Set(S.devices.map(d => (d.room || '').trim()).concat(S.racks.map(r => (r.location || '').trim())).filter(Boolean))].sort((a, b) => a.localeCompare(b));
ui.viewMode = 'normal'; ui.roomIds = new Map(); ui.floorFilter = null; ui.floorBoxes = [];
// Etagen: Räume sind Namen an Geräten und Racks, die Zuordnung zur Etage steht in der Tabelle rooms
const NOFLOOR = 'Ohne Etage';
const floorsSorted = () => [...(S.floors || [])].sort((a, b) => (a.sort || 0) - (b.sort || 0) || a.id - b.id);
const roomRow = name => (S.rooms || []).find(r => r.name === name);
const floorOf = name => { const r = roomRow(name); return r && r.floor_id ? (S.floors || []).find(f => f.id === r.floor_id) || null : null; };
const floorKey = name => { const f = floorOf(name); return f ? f.id : 0; };
// Raum-Ansicht: Ein Gerät steht als eigener Eintrag in seinem Raum, wenn es oben liegt, direkt in einem Bereich steckt
// oder einen anderen Raum hat als das Gerät darüber (z. B. Lampe im Schlafzimmer an der Bridge im Keller).
// Bereiche selbst erscheinen nicht, auch verschachtelte nicht. Alles andere bleibt Zeile im Eintrag darüber.
function roomEntry(d) {
  if (!d || d.type === 'group' || PASSIVE.has(d.type)) return false;
  const p = d.parent_id ? dev(d.parent_id) : null;
  return !p || p.type === 'group' || roomOf(d) !== roomOf(p);
}
const chipKids = c => ui.viewMode === 'rooms' ? kidsOf(c.id).filter(k => !roomEntry(k)) : kidsOf(c.id);
// Karte, zu der ein Gerät gehört: in der Raum-Ansicht die Raumkarte, sonst die Karte des obersten Geräts
function topOf(id) {
  const t = topDev(id); if (!t) return null;
  if (ui.viewMode !== 'rooms') return t.id;
  let e = dev(id), n = 0;
  while (e && !roomEntry(e) && e.parent_id && n++ < 10) e = dev(e.parent_id);
  return ui.roomIds.get(roomOf(e && roomEntry(e) ? e : (roomUnit(id) || t))) ?? t.id;
}
// frühere Einstellungen aus LabVis übernehmen (einmalig)
try { for (const k of ['nav', 'navgrp', 'roompos']) if (localStorage.getItem('labvis.' + k) !== null && localStorage.getItem('homeatlas.' + k) === null) { localStorage.setItem('homeatlas.' + k, localStorage.getItem('labvis.' + k)); localStorage.removeItem('labvis.' + k); } } catch (e) { /* ohne Speicher nichts zu übernehmen */ }
const roomPos = () => { try { return JSON.parse(localStorage.getItem('homeatlas.roompos') || '{}'); } catch (e) { return {}; } };
// Gemerkte Raum-Positionen verwerfen, damit Räume nach einem Etagenwechsel im richtigen Band landen (null = alle)
const dropRoomPos = names => { try { const p = names ? roomPos() : {}; for (const n of names || []) delete p[n]; localStorage.setItem('homeatlas.roompos', JSON.stringify(p)); } catch (e) { /* ohne Speicher nichts zu verwerfen */ } };
const saveRoomPos = (name, x, y) => { try { const p = roomPos(); p[name] = {x, y}; localStorage.setItem('homeatlas.roompos', JSON.stringify(p)); } catch (e) { /* Position gilt dann nur bis zum Neuladen */ } };
function ago(t) {
  if (!t) return 'nie';
  const s = S.now - t;
  if (s < 90) return 'gerade eben';
  if (s < 5400) return Math.round(s / 60) + ' min';
  if (s < 129600) return Math.round(s / 3600) + ' h';
  return Math.round(s / 86400) + ' Tage';
}
const ip2int = ip => ip.split('.').reduce((a, o) => a * 256 + (+o), 0);
const int2ip = n => [n >>> 24, (n >>> 16) & 255, (n >>> 8) & 255, n & 255].join('.');

// ------------------------------------------------------------ Laden / Ansichten
async function load(silent) {
  try {
    // Hintergrund-Abfrage mit Fingerabdruck: hat sich nichts geändert, wird nicht neu gezeichnet (schont Akku und Hover-Zustand)
    const r = await api('GET', '/api/state' + (silent && S && S.hash ? '?since=' + S.hash : ''));
    if (r.unchanged) {
      S.now = r.now;
      if (!ui.busy && ui.sel && ui.panelMode === 'device' && dev(ui.sel)) hook.showDevice(ui.sel, true);   // „vor x min“ aktuell halten
      return;
    }
    S = r;
  } catch (e) { if (!silent) toast(e.message, true); return; }
  if (S.types) { TYPEDEF = Object.fromEntries(S.types.map(t => [t.key, t])); TYPES = Object.fromEntries(S.types.map(t => [t.key, t.label])); }
  if (load.build && S.build !== load.build && ui.panelMode !== 'form') { location.reload(); return; }
  load.build = S.build;
  $('#title').textContent = S.settings.title || 'HomeAtlas';
  hook.renderNavLinks();
  $('#who').textContent = S.user; $('#whorole').textContent = {read: 'Lesen', write: 'Ändern', admin: 'Admin'}[S.role] || '';
  if (!$('#crumb').textContent) $('#crumb').textContent = 'Topologie';
  document.body.classList.toggle('ro', S.role === 'read');
  document.title = S.settings.title && S.settings.title !== 'HomeAtlas' ? S.settings.title + ' · HomeAtlas' : 'HomeAtlas';
  $('#badge').textContent = S.discoveries.filter(d => d.state === 'pending').length || '';
  $('#dbadge').textContent = $('#badge').textContent;        // Funde sind ein Reiter unter Geräte: der Zähler steht am Menüpunkt
  subtabs();
  $('#mbadge').textContent = S.checks.filter(isProblem).length || '';
  $('#scanstate').textContent = S.scanner.running ? `Scan ${S.scanner.running} · ${S.scanner.phase}` : '';
  for (const id of [...multi]) if (!dev(id)) multi.delete(id);
  hook.bulkBar();
  if (ui.busy) return;
  render();
  if (ui.sel && ui.panelMode === 'device' && dev(ui.sel)) hook.showDevice(ui.sel, true);
}
function render() {
  main.className = ui.view === 'topo' ? 'canvas' : '';
  // Seiten, die ihre Daten erst holen: beim Auffrischen (alle 15 Sekunden) nicht leeren und die Stelle halten, an der man gerade liest
  const same = ui.shown === ui.view, top = main.scrollTop; ui.shown = ui.view;
  const done = ({insights: () => hook.renderInsights(same), devices: () => hook.renderDevices(same), topo: hook.renderTopo, monitor: hook.renderMonitor, flows: () => hook.renderFlows(same), racks: hook.renderRacks, nets: hook.renderNets, ipam: hook.renderIpam, types: hook.renderTypes, finds: hook.renderFinds, integ: hook.renderInteg, system: hook.renderSystem, services: () => hook.renderServices(same), patch: () => hook.renderPatch(same), tasks: () => hook.renderTasks(same), backups: () => hook.renderBackups(same)})[ui.view]();
  if (same && done && done.then) done.then(() => { if (ui.view === ui.shown && main.scrollTop === 0 && top > 0) main.scrollTop = top; });
}
// Seitenmenü: am Desktop ein-/ausklappbar (gemerkt), am Handy als Schublade
const navStore = v => { try { if (v === undefined) return localStorage.getItem('homeatlas.nav'); localStorage.setItem('homeatlas.nav', v); } catch (e) { /* ohne Speicher gilt die Wahl bis zum Neuladen */ } return null; };
const navDrawer = open => { document.body.classList.toggle('nav-open', open); $('#shade').hidden = !open; };
function navMin(min) {
  document.body.classList.toggle('nav-min', min);
  $('#collapse').setAttribute('aria-expanded', String(!min)); $('#collapse .nl').textContent = min ? 'Ausklappen' : 'Einklappen';
}
navMin(navStore() === 'min');
$('#collapse').addEventListener('click', () => { const min = !document.body.classList.contains('nav-min'); navMin(min); navStore(min ? 'min' : 'max'); if (ui.view === 'topo' && S) setTimeout(hook.fitView, 190); });
$('#burger').addEventListener('click', () => navDrawer(true));
$('#shade').addEventListener('click', () => navDrawer(false));
$('#side').addEventListener('click', e => {
  const b = e.target.closest('button[data-view]'); if (!b) return;
  ui.view = b.dataset.view;
  if (ui.view !== 'devices') ui.devGuests = false;
  navDrawer(false);
  subtabs();
  hook.closePanel(); render(); hook.renderIpamNav();
});

// ------------------------------------------------------------ Menü: neun Einträge, zusammengehörige Seiten als Reiter
// Die Seiten selbst (ui.view) sind geblieben. Im Menü steht je Gruppe nur der erste Eintrag, die übrigen sind Reiter über der Seite.
const NAVGROUPS = [['insights', 'tasks'], ['devices', 'finds'], ['monitor', 'flows'], ['patch', 'backups'], ['nets', 'ipam'], ['system', 'integ']];
const SUBLABEL = {insights: 'Lage', tasks: 'Aufgaben', devices: 'Liste', finds: 'Funde', monitor: 'Checks', flows: 'Verbindungen', patch: 'Patchstand', backups: 'Backups', nets: 'Netzwerke', ipam: 'IPAM & DNS', system: 'Einstellungen', integ: 'Anbindungen'};
function subtabs() {
  const g = NAVGROUPS.find(x => x.includes(ui.view)), lead = g ? g[0] : ui.view, el = $('#subtabs');
  let name = '';
  document.querySelectorAll('#side button[data-view]').forEach(x => { const on = x.dataset.view === lead; x.classList.toggle('on', on); x.toggleAttribute('aria-current', on); if (on) name = $('.nl', x).textContent; });
  const guests = ui.view === 'devices' && ui.devGuests;
  $('#crumb').textContent = name + (g ? ' · ' + (guests ? 'Gäste' : SUBLABEL[ui.view]) : '');
  if (!g) { el.hidden = true; el.innerHTML = ''; return; }
  const pend = S ? S.discoveries.filter(d => d.state === 'pending').length : 0;
  const tab = (v, label, on, extra) => `<button type="button" data-subview="${v}"${on ? ' class="on" aria-current="page"' : ''}>${label}${extra || ''}</button>`;
  el.hidden = false;
  el.innerHTML = g.map(v => tab(v, SUBLABEL[v], v === ui.view && !guests, v === 'finds' && pend ? `<span class="sbadge">${pend}</span>` : '')).join('') +
    (lead === 'devices' && S && S.guests ? tab('guests', 'Gäste', guests, `<span class="scount">${S.guests}</span>`) : '');
}
$('#subtabs').addEventListener('click', e => {
  const b = e.target.closest('button[data-subview]'); if (!b) return;
  const v = b.dataset.subview;
  if (v === 'guests') { ui.devGuests = true; if (ui.view === 'devices') { subtabs(); hook.renderDevices(true); } else { $('#side button[data-view="devices"]').click(); ui.devGuests = true; subtabs(); hook.renderDevices(true); } return; }
  if (v === 'devices' && ui.view === 'devices') { ui.devGuests = false; subtabs(); hook.renderDevices(true); return; }
  $(`#side button[data-view="${v}"]`).click();
});

// ------------------------------------------------------------ Text messen
const _c = document.createElement('canvas').getContext('2d');
function tw(s, size, weight = 400, mono = false) {
  _c.font = `${weight} ${size}px ${mono ? '"Fira Code"' : '"Fira Sans"'}`;
  return _c.measureText(s || '').width;
}
function fit(s, max, size, weight, mono) {
  s = String(s || '');
  if (tw(s, size, weight, mono) <= max) return s;
  while (s.length > 1 && tw(s + '…', size, weight, mono) > max) s = s.slice(0, -1);
  return s + '…';
}
function T(x, y, s, o = {}) {
  return `<text x="${x.toFixed(1)}" y="${y.toFixed(1)}" font-size="${o.size || 13}" fill="${o.fill || PAL.TEXT}" ` +
    `font-weight="${o.weight || 400}" text-anchor="${o.anchor || 'start'}"${o.mono ? ' class="m"' : ''}>${esc(s)}</text>`;
}
const IMG = (name, x, y, s) => `<image href="${iconUrl(name)}" x="${x}" y="${y}" width="${s}" height="${s}"/>`;
// Problem = war schon einmal erreichbar und fällt jetzt aus; „nie erreichbar“ ist ein falsches Ziel, kein Ausfall
const isDown = c => c.enabled && c.status === 'down' && !!c.ever_up;
const isProblem = c => isDown(c) && !c.ack;                  // quittierte Ausfälle zählen nicht als offen
const isNever = c => c.enabled && c.status === 'down' && !c.ever_up;
const degraded = d => d.status === 'online' && S.checks.some(c => c.device_id === d.id && isProblem(c));
const statusDot = (d, x, y, r = 4.5) => `<circle cx="${x}" cy="${y}" r="${r}" fill="${degraded(d) ? '#e3b341' : d.status === 'online' ? PAL.OK : d.status === 'offline' ? PAL.BAD : PAL.FAINT}"/>`;


const wcol = l => { const w = wlan(l.wlan_id); return w && w.vlan_id ? vcol(w.vlan_id) : l.vlan_id ? vcol(l.vlan_id) : PAL.LINK; };

const match = (q, ...vals) => { q = q.trim().toLowerCase(); return !q || q.split(/\s+/).every(w => vals.some(x => String(x ?? '').toLowerCase().includes(w))); };
const searchBox = (id, val, ph) => `<input class="inp search" id="${id}" type="search" value="${esc(val)}" placeholder="${ph}" aria-label="${ph}" autocomplete="off">`;

const STATUS = {online: 'online', offline: 'offline', unknown: 'unbekannt', pending: 'neu gefunden'};
// ------------------------------------------------------------ Überwachung
const MONDOT = {up: 'online', down: 'offline', unknown: ''};

const svcIcon = s => iconUrl(s.icon || (s.host || s.name || 'globe').split('.')[0].toLowerCase());

const stamp = t => t ? new Date(t * 1000).toLocaleString('de-DE', {day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit'}) : '';

const AREA_LABEL = {network: 'Netzwerk', servers: 'Server', storage: 'Speicher', apps: 'Dienste', smarthome: 'Smarthome', clients: 'Endgeräte', other: 'Sonstiges'};

const ro = () => S && S.role === 'read';

export {subtabs, isDown, $, ACCESS, AREA_LABEL, BANDS, GAP, IMG, IP4MODE, KINDS, LK, MONDOT, NOFLOOR, NOROOM, PAD, PAL, PASSIVE, S, SECS, SPEED_W, STATUS, T, TAB, TYPEDEF, TYPES, addrsOf, ago, allRooms, api, bt, bwTxt, cam, chipKids, dev, dropRoomPos, esc, fit, floorKey, floorOf, floorsSorted, icon, iconUrl, inVlan, int2ip, ip2int, isNet, isNever, isProblem, ispOf, kidsOf, liveOf, liveTxt, lkCol, lkName, lkOf, load, main, match, mbit, multi, navDrawer, onShelf, panel, render, ro, roomEntry, roomOf, roomPos, run, saveRoomPos, searchBox, shelfOf, ssidsOf, stamp, statusDot, svcIcon, toast, topOf, tw, typeIcon, typeOpts, vcol, vlan, vtag, wlan};
