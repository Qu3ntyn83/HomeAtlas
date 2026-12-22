var insightsGeneration = 0, insMore = false, insPick = '';
const insStore = v => { try { if (v) localStorage.setItem('homeatlas.insfilter', v); return localStorage.getItem('homeatlas.insfilter') || 'all'; } catch (e) { return v || 'all'; } };
// Ein Eintrag der Änderungshistorie als lesbarer Satz. kind: 'status' = nur Erreichbarkeit, sonst 'doc'
function insEvent(e) {
  const b = e.before_value || {}, a = e.after_value || {}, cur = a.name !== undefined || e.action !== 'delete' ? a : b;
  const q = t => '„' + esc(t) + '“';
  const devName = id => { const d = dev(id); return d ? `<a href="#" data-act="show" data-id="${d.id}">${esc(d.name)}</a>` : 'ein gelöschtes Gerät'; };
  if (e.entity === 'devices') {
    const d = dev(e.entity_id), nm = d ? `<a href="#" data-act="show" data-id="${d.id}">${esc(d.name)}</a>` : `<b>${esc(cur.name || b.name || 'Gerät')}</b>`;
    if (e.action === 'insert') return {kind: 'doc', tone: 'new', html: `${nm} wurde neu angelegt${a.ip ? ` (IP-Adresse ${esc(a.ip)})` : ''}.`};
    if (e.action === 'delete') return {kind: 'doc', tone: 'del', html: `<b>${esc(b.name || 'Ein Gerät')}</b> wurde gelöscht.`};
    const parts = [];
    let tone = 'chg';
    if (b.status !== a.status) {
      if (a.status === 'online') { parts.push('ist wieder erreichbar'); tone = 'new'; }
      else if (a.status === 'offline') { parts.push('ist nicht mehr erreichbar'); tone = 'del'; }
      else parts.push(`hat jetzt den Status ${q(STATUS[a.status] || a.status || 'unbekannt')}`);
    }
    const only = parts.length && b.name === a.name && b.ip === a.ip && b.parent_id === a.parent_id && b.vlan_id === a.vlan_id;
    const renamed = b.name !== a.name;
    if (renamed) parts.unshift(`heißt jetzt ${q(a.name || '')}`);
    if (b.ip !== a.ip) parts.push(a.ip ? `hat jetzt die IP-Adresse ${esc(a.ip)}${b.ip ? ` (vorher ${esc(b.ip)})` : ''}` : `hat keine IP-Adresse mehr (vorher ${esc(b.ip)})`);
    if (b.parent_id !== a.parent_id) parts.push(a.parent_id ? `gehört jetzt zu ${devName(a.parent_id)}` : 'ist keinem anderen Gerät mehr zugeordnet');
    if (b.vlan_id !== a.vlan_id) { const v = vlan(a.vlan_id); parts.push(a.vlan_id ? `liegt jetzt im Netz ${q(v ? v.name : 'gelöscht')}` : 'ist keinem Netz mehr zugeordnet'); }
    if (!parts.length) return null;
    if (!only) tone = 'chg';
    return {kind: only ? 'status' : 'doc', tone, html: `${renamed ? (d ? `<a href="#" data-act="show" data-id="${d.id}">${esc(b.name || '')}</a>` : `<b>${esc(b.name || '')}</b>`) : nm} ${parts.join(', ')}.`};
  }
  if (e.entity === 'links') {
    const kindName = k => k === 'cable' || !LK[k] ? 'Kabel' : LK[k].short || LK[k].label;
    const pair = `${devName(cur.a_id)} und ${devName(cur.b_id)}`;
    if (e.action === 'insert') return {kind: 'doc', tone: 'new', html: `Verbindung zwischen ${pair} eingetragen (${esc(kindName(a.kind))}).`};
    if (e.action === 'delete') return {kind: 'doc', tone: 'del', html: `Verbindung zwischen ${pair} entfernt (${esc(kindName(b.kind))}).`};
    const parts = [];
    if (b.a_id !== a.a_id || b.b_id !== a.b_id) parts.push(`führt jetzt von ${devName(a.a_id)} zu ${devName(a.b_id)}`);
    if (b.kind !== a.kind) parts.push(`ist jetzt ${q(kindName(a.kind))} statt ${q(kindName(b.kind))}`);
    if (b.vlan_id !== a.vlan_id) { const v = vlan(a.vlan_id); parts.push(a.vlan_id ? `gehört jetzt zum Netz ${q(v ? v.name : 'gelöscht')}` : 'ist keinem Netz mehr zugeordnet'); }
    return parts.length ? {kind: 'doc', tone: 'chg', html: `Die Verbindung zwischen ${pair} ${parts.join(', ')}.`} : null;
  }
  return null;
}
function insHistory(events) {
  const f = insStore(), all = events.map(e => ({e, t: insEvent(e)})).filter(x => x.t);
  const rows = all.filter(x => f === 'all' || x.t.kind === f), shown = insMore ? rows : rows.slice(0, 15);
  const day = ts => { const d = new Date(ts * 1000), n = new Date(), y = new Date(n.getFullYear(), n.getMonth(), n.getDate() - 1);
    return d.toDateString() === n.toDateString() ? 'Heute' : d.toDateString() === y.toDateString() ? 'Gestern' : d.toLocaleDateString('de-DE', {weekday: 'long', day: 'numeric', month: 'long'}); };
  let last = '', h = '<div class="seg ins-seg" role="group" aria-label="Änderungen filtern">' +
    [['all', 'Alles'], ['doc', 'Änderungen an der Doku'], ['status', 'Ausfälle und Rückkehr']].map(([k, l]) => `<button class="btn sm${f === k ? ' on' : ''}" data-insf="${k}" aria-pressed="${f === k}">${l}</button>`).join('') + '</div>';
  if (!rows.length) return h + `<p class="muted">${all.length ? 'In dieser Auswahl gibt es keine Einträge.' : 'Noch keine Änderungen erfasst.'}</p>`;
  for (const {e, t} of shown) {
    const d = day(e.occurred);
    if (d !== last) { h += `<h4 class="ins-day">${d}</h4>`; last = d; }
    h += `<div class="ins-event"><span class="dot ${t.tone === 'new' ? 'online' : t.tone === 'del' ? 'offline' : 'chg'}"></span><time class="muted mono">${new Date(e.occurred * 1000).toLocaleTimeString('de-DE', {hour: '2-digit', minute: '2-digit'})}</time><div>${t.html}</div></div>`;
  }
  if (rows.length > shown.length) h += `<button class="btn sm" id="ins-more">Ältere anzeigen (${rows.length - shown.length})</button>`;
  return h;
}
function insImpact(id, r) {
  const d = dev(id), n = x => x === 1 ? 'ein Gerät' : x + ' Geräte';
  const list = ids => '<div class="ins-devs">' + ids.map(dev).filter(Boolean).sort((a, b) => a.name.localeCompare(b.name, 'de')).map(x =>
    `<a href="#" class="ins-dev" data-act="show" data-id="${x.id}"><img src="${icon(x)}" width="16" height="16" alt="">${esc(x.name)}<span class="muted">${esc(TYPES[x.type] || '')}</span></a>`).join('') + '</div>';
  const sec = (title, sub, ids) => ids.length ? `<h4>${title} <span class="pill">${ids.length}</span></h4><p class="muted">${sub}</p>${list(ids)}` : '';
  const down = r.contained_device_ids, cut = r.possible_network_impact_ids, paths = r.mode === 'paths';
  let h = `<p class="ins-sum">Fällt <b>${esc(d ? d.name : 'das Gerät')}</b> aus, ` + (down.length || cut.length
    ? [down.length ? `${down.length === 1 ? 'fällt' : 'fallen'} <b>${n(down.length)}</b> mit aus` : '', cut.length ? (paths ? `${cut.length === 1 ? 'ist' : 'sind'} <b>${n(cut.length)}</b> vom Internetzugang abgeschnitten` : `${cut.length === 1 ? 'ist' : 'sind'} <b>${n(cut.length)}</b> direkt betroffen`) : ''].filter(Boolean).join(' und ') + '.'
    : 'ist nach der Dokumentation kein anderes Gerät betroffen.') + '</p>';
  h += sec('Fällt mit aus', 'Läuft auf diesem Gerät, zum Beispiel als virtuelle Maschine oder Container.', down);
  h += paths ? sec('Vom Internetzugang abgeschnitten', (r.roots_down ? 'Dieses Gerät ist selbst der Übergang ins Internet. ' : 'Diese Geräte haben keinen anderen eingetragenen Weg zum Internetzugang. ') + 'Untereinander können sie weiter verbunden sein.', cut)
    : sec('Direkt angeschlossen', 'Diese Geräte hängen unmittelbar an dem Gerät.', cut);
  h += sec('Direkt angeschlossen, aber nicht betroffen', 'Diese Geräte erreichen den Internetzugang auch ohne dieses Gerät.', r.still_connected_ids || []);
  h += '<p class="muted ins-note">' + (paths ? 'So wird gerechnet: HomeAtlas nimmt die eingetragenen Verbindungen und prüft, wer ohne dieses Gerät noch zum Internetzugang kommt. Abhängigkeiten zwischen Diensten (zum Beispiel eine Datenbank auf einem anderen Server) sind nicht erfasst.'
    : 'Es ist kein Internetzugang, Router oder keine Firewall eingetragen. Deshalb zeigt HomeAtlas nur, was direkt angeschlossen ist.') +
    (r.unassessed ? ` ${r.unassessed === 1 ? 'Ein Gerät hat' : r.unassessed + ' Geräte haben'} keine eingetragene Verbindung und ${r.unassessed === 1 ? 'lässt' : 'lassen'} sich nicht bewerten.` : '') + '</p>';
  return h;
}
async function renderInsights() {
  const generation = ++insightsGeneration;
  main.innerHTML = '<div class="page"><h2>Dashboard</h2><p class="muted">Lade Infrastruktur…</p></div>';
  try {
    const [d,h,lg] = await Promise.all([api('GET','/api/insights/dashboard'),api('GET','/api/insights/history?limit=200'),api('GET','/api/lage').catch(() => null)]);
    if (view !== 'insights' || generation !== insightsGeneration) return;
    const name = id => S.devices.find(x => x.id === id)?.name || 'Gerät #' + id;
    const cards = [['Geräte',d.devices],['Online',d.statuses.online || 0],['Offline',d.statuses.offline || 0],['Weitere Status',d.devices-(d.statuses.online||0)-(d.statuses.offline||0)],['Neue Funde',d.pending_discoveries],['Doppelte IPs',d.duplicate_ips.length]];
    const pickable = S.devices.filter(x => x.type !== 'group').sort((a, b) => a.name.localeCompare(b.name, 'de'));
    const off = pickable.filter(x => x.status === 'offline').slice(0, 6);
    if (insPick && !dev(+insPick)) insPick = '';
    main.innerHTML = '<div class="page"><div class="bar"><h2>Dashboard</h2><button class="btn" id="ins-refresh">Aktualisieren</button></div><div class="ins-grid">'+cards.map(([label,value])=>'<div class="ins-card"><span class="muted">'+esc(label)+'</span><strong>'+esc(String(value))+'</strong></div>').join('')+'</div>' + (lg && lg.areas.length ? '<h3 class="faint" style="margin:6px 0 8px">Lage nach Bereich</h3>' + lageHtml(lg) : '') + '<section class="ins-card"><h3>Potenzielle IP-Konflikte</h3>'+ (d.duplicate_ips.map(x=>'<p>'+esc(x.ip)+' · '+esc(x.device_ids.map(name).join(', '))+'</p>').join('') || '<p class="muted">Keine doppelten IPs gefunden.</p>')+'</section>' +
      '<section class="ins-card"><h3>Was passiert, wenn ein Gerät ausfällt?</h3><p class="muted">Wähle ein Gerät aus. HomeAtlas zeigt, was mit ausfällt und was die Verbindung verliert.</p>' +
      '<label class="ins-pick"><span>Gerät</span><select id="ins-device" class="inp"><option value="">Gerät auswählen …</option>' + pickable.map(x => `<option value="${Number(x.id)}"${String(x.id) === insPick ? ' selected' : ''}>${esc([x.name, TYPES[x.type], x.ip].filter(Boolean).join(' · '))}</option>`).join('') + '</select></label>' +
      (off.length ? '<p class="ins-off"><span class="muted">Gerade nicht erreichbar:</span> ' + off.map(x => `<button class="btn sm" data-inspick="${x.id}"><span class="dot offline"></span> ${esc(x.name)}</button>`).join(' ') + '</p>' : '') +
      '<div id="ins-impact" aria-live="polite"></div></section>' +
      '<section class="ins-card"><h3>Letzte Änderungen</h3><div id="ins-hist">' + insHistory(h.events) + '</div></section></div>';
    $('#ins-refresh').onclick = renderInsights;
    $('#ins-hist').onclick = e => {
      const f = e.target.closest('[data-insf]');
      if (f) { insStore(f.dataset.insf); insMore = false; } else if (e.target.id === 'ins-more') insMore = true; else return;
      $('#ins-hist').innerHTML = insHistory(h.events);
    };
    const select = $('#ins-device'), out = $('#ins-impact');
    const run = async () => {
      const id = insPick = select.value;
      out.textContent = id ? 'Lade…' : '';
      if (!id) return;
      try {
        const result = await api('GET','/api/insights/impact/'+encodeURIComponent(id));
        if (!out.isConnected || select.value !== id) return;
        out.innerHTML = insImpact(+id, result);
      } catch(err) { if(out.isConnected && select.value===id) out.textContent=err.message; }
    };
    select.onchange = run;
    comboize(select);
    const cb = $('.ins-pick .cbin'); if (cb) cb.classList.add('inp');
    main.querySelectorAll('[data-inspick]').forEach(b => b.onclick = () => { select.value = b.dataset.inspick; select.dispatchEvent(new Event('change', {bubbles: true})); });
    if (insPick) run();
  } catch(err) { if(view==='insights' && generation===insightsGeneration) main.textContent='Dashboard: '+err.message; }
}
/* HomeAtlas – Oberfläche. Kein Build-Schritt, reines JS + SVG. */
'use strict';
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

let S = null, view = 'topo', sel = null, panelMode = null, vfilter = null, busy = false;
let multi = new Set(), selMode = false;
let cards = new Map(), cam = {x: 40, y: 60, k: 0.6}, camSet = false;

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
let viewMode = 'normal', roomIds = new Map(), floorFilter = null, floorBoxes = [];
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
const chipKids = c => viewMode === 'rooms' ? kidsOf(c.id).filter(k => !roomEntry(k)) : kidsOf(c.id);
// Karte, zu der ein Gerät gehört: in der Raum-Ansicht die Raumkarte, sonst die Karte des obersten Geräts
function topOf(id) {
  const t = topDev(id); if (!t) return null;
  if (viewMode !== 'rooms') return t.id;
  let e = dev(id), n = 0;
  while (e && !roomEntry(e) && e.parent_id && n++ < 10) e = dev(e.parent_id);
  return roomIds.get(roomOf(e && roomEntry(e) ? e : (roomUnit(id) || t))) ?? t.id;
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
      if (!busy && sel && panelMode === 'device' && dev(sel)) showDevice(sel, true);   // „vor x min“ aktuell halten
      return;
    }
    S = r;
  } catch (e) { if (!silent) toast(e.message, true); return; }
  if (S.types) { TYPEDEF = Object.fromEntries(S.types.map(t => [t.key, t])); TYPES = Object.fromEntries(S.types.map(t => [t.key, t.label])); }
  if (load.build && S.build !== load.build && panelMode !== 'form') { location.reload(); return; }
  load.build = S.build;
  $('#title').textContent = S.settings.title || 'HomeAtlas';
  renderNavLinks();
  $('#who').textContent = S.user; $('#whorole').textContent = {read: 'Lesen', write: 'Ändern', admin: 'Admin'}[S.role] || '';
  if (!$('#crumb').textContent) $('#crumb').textContent = 'Topologie';
  document.body.classList.toggle('ro', S.role === 'read');
  document.title = S.settings.title && S.settings.title !== 'HomeAtlas' ? S.settings.title + ' · HomeAtlas' : 'HomeAtlas';
  $('#badge').textContent = S.discoveries.filter(d => d.state === 'pending').length || '';
  $('#mbadge').textContent = S.checks.filter(isProblem).length || '';
  $('#scanstate').textContent = S.scanner.running ? `Scan ${S.scanner.running} · ${S.scanner.phase}` : '';
  for (const id of [...multi]) if (!dev(id)) multi.delete(id);
  bulkBar();
  if (busy) return;
  render();
  if (sel && panelMode === 'device' && dev(sel)) showDevice(sel, true);
}
function render() {
  main.className = view === 'topo' ? 'canvas' : '';
  ({insights: renderInsights, topo: renderTopo, monitor: renderMonitor, racks: renderRacks, nets: renderNets, ipam: renderIpam, types: renderTypes, finds: renderFinds, integ: renderInteg, system: renderSystem, services: renderServices, patch: renderPatch, tasks: renderTasks, backups: renderBackups})[view]();
}
// Seitenmenü: am Desktop ein-/ausklappbar (gemerkt), am Handy als Schublade
const navStore = v => { try { if (v === undefined) return localStorage.getItem('homeatlas.nav'); localStorage.setItem('homeatlas.nav', v); } catch (e) { /* ohne Speicher gilt die Wahl bis zum Neuladen */ } return null; };
const navDrawer = open => { document.body.classList.toggle('nav-open', open); $('#shade').hidden = !open; };
function navMin(min) {
  document.body.classList.toggle('nav-min', min);
  $('#collapse').setAttribute('aria-expanded', String(!min)); $('#collapse .nl').textContent = min ? 'Ausklappen' : 'Einklappen';
}
navMin(navStore() === 'min');
$('#collapse').addEventListener('click', () => { const min = !document.body.classList.contains('nav-min'); navMin(min); navStore(min ? 'min' : 'max'); if (view === 'topo' && S) setTimeout(fitView, 190); });
$('#burger').addEventListener('click', () => navDrawer(true));
$('#shade').addEventListener('click', () => navDrawer(false));
$('#side').addEventListener('click', e => {
  const b = e.target.closest('button[data-view]'); if (!b) return;
  view = b.dataset.view;
  navDrawer(false);
  $('#crumb').textContent = $('.nl', b).textContent;
  document.querySelectorAll('#side button[data-view]').forEach(x => { x.classList.toggle('on', x === b); x.toggleAttribute('aria-current', x === b); });
  closePanel(); render(); renderIpamNav();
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
const isProblem = c => c.enabled && c.status === 'down' && !!c.ever_up;
const isNever = c => c.enabled && c.status === 'down' && !c.ever_up;
const degraded = d => d.status === 'online' && S.checks.some(c => c.device_id === d.id && isProblem(c));
const statusDot = (d, x, y, r = 4.5) => `<circle cx="${x}" cy="${y}" r="${r}" fill="${degraded(d) ? '#e3b341' : d.status === 'online' ? PAL.OK : d.status === 'offline' ? PAL.BAD : PAL.FAINT}"/>`;

