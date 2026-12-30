// HomeAtlas – Verbindungen ins Internet: Weltkarte, Liste je Server und Dienst, live und im Rückblick.
import {ACT, hook, ui} from './zustand.js';
import {$, S, api, esc, icon, load, main, panel, ro, run, stamp, toast} from './kern.js';
import {openForm} from './panel.js';

let WORLD = null, gen = 0;
const F = ui.flow = {range: 'live', cc: '', device: 0, frm: 0, to: 0, open: {}, data: null};
const RANGES = [['live', 'Live'], ['24h', '24 Stunden'], ['7d', '7 Tage'], ['30d', '30 Tage']];
const PORTS = {22: 'SSH', 25: 'SMTP', 53: 'DNS', 80: 'HTTP', 123: 'NTP', 143: 'IMAP', 443: 'HTTPS', 465: 'SMTP', 587: 'SMTP', 853: 'DNS über TLS', 993: 'IMAP', 1194: 'OpenVPN',
  1883: 'MQTT', 3478: 'STUN', 5222: 'XMPP', 5228: 'Push', 8080: 'HTTP', 8443: 'HTTPS', 8883: 'MQTT', 51820: 'WireGuard'};
const num = (v, d = 1) => v.toFixed(v >= 100 ? 0 : d).replace('.', ',');
const bytes = b => !b ? '–' : b >= 1e12 ? num(b / 1e12) + ' TB' : b >= 1e9 ? num(b / 1e9) + ' GB' : b >= 1e6 ? num(b / 1e6) + ' MB' : b >= 1e3 ? num(b / 1e3, 0) + ' kB' : b + ' B';
const rate = r => { const v = r * 8; return !v ? '–' : v >= 1e9 ? num(v / 1e9) + ' Gbit/s' : v >= 1e6 ? num(v / 1e6) + ' Mbit/s' : v >= 1e3 ? num(v / 1e3, 0) + ' kbit/s' : Math.round(v) + ' bit/s'; };
const land = cc => (WORLD && WORLD.by[cc] && WORLD.by[cc].n) || (cc === '??' || !cc ? 'unbekannt' : cc);
const when = t => { const s = (S.now || Date.now() / 1000) - t; return s < 90 ? 'gerade eben' : s < 5400 ? 'vor ' + Math.round(s / 60) + ' min' : s < 129600 ? 'vor ' + Math.round(s / 3600) + ' h' : 'vor ' + Math.round(s / 86400) + ' Tagen'; };

async function world() {
  if (!WORLD) {
    const w = await (await fetch('/static/world.json')).json();
    w.by = Object.fromEntries(w.c.map(c => [c.id, c]));
    w.land = w.rest + w.c.map(c => c.d || '').join('');
    WORLD = w;
  }
  return WORLD;
}

// Karte: Land als Fläche, je Zielland ein Bogen vom eigenen Standort. Die Breite folgt der Datenmenge (ohne Mengen: der Zahl der Verbindungen).
function mapHtml(v) {
  const w = WORLD, home = w.by[v.status.home] || w.by.DE, live = v.range === 'live';
  const cs = v.countries.filter(c => w.by[c.cc]);
  const useBytes = cs.some(c => c.bytes > 0), val = c => useBytes ? c.bytes : c.conns, max = Math.max(1, ...cs.map(val));
  const wd = c => 0.7 + 3.3 * Math.sqrt(val(c) / max);
  const fills = cs.filter(c => w.by[c.cc].d).map(c => `<path d="${w.by[c.cc].d}" class="fwc${c.new ? ' new' : ''}${F.cc === c.cc ? ' on' : ''}" data-act="flowCc" data-cc="${c.cc}"><title>${esc(tip(c))}</title></path>`).join('');
  // Bewegung: die Phase hängt an der Uhr, nicht am Aufbau der Seite – so läuft sie beim Auffrischen alle 15 Sekunden ohne Ruck weiter
  const clock = Date.now() / 1000, phase = (dur, shift = 0) => `animation-duration:${dur.toFixed(2)}s;animation-delay:-${((clock + shift * dur) % dur).toFixed(2)}s`;
  const draw = F.draw; F.draw = false;
  const arcs = cs.filter(c => c.cc !== home.id).map((c, i) => {
    const t = w.by[c.cc], dx = t.x - home.x, dy = t.y - home.y, dist = Math.hypot(dx, dy), lift = Math.min(90, dist * 0.28);
    const d = `M${home.x},${home.y}Q${(home.x + t.x) / 2},${(home.y + t.y) / 2 - lift} ${t.x},${t.y}`;
    const cls = `${c.new ? ' new' : ''}${F.cc && F.cc !== c.cc ? ' dim' : ''}`, sw = wd(c);
    let h = `<path d="${d}" class="fwa glow${cls}" stroke-width="${(sw + 3).toFixed(2)}"/>` +
      `<path d="${d}" pathLength="100" class="fwa${cls}${live ? ' live' : ''}${draw ? ' draw' : ''}" stroke-width="${sw.toFixed(2)}" style="${live ? phase(1.4) : `animation-delay:${(i * 0.06).toFixed(2)}s`}"/>`;
    if (live) {                                           // Datenpunkte vom Standort zum Ziel: mehr Verkehr, mehr Punkte; lange Wege dauern länger
      const n = 1 + Math.round(2 * Math.sqrt(val(c) / max)), dur = Math.max(2.4, Math.min(7, dist / 55));
      for (let k = 0; k < n; k++) h += `<circle r="${(1.3 + sw * 0.28).toFixed(2)}" class="fwp${cls}" style="offset-path:path('${d}');${phase(dur, k / n + i * 0.137)}"/>`;
    }
    return h;
  }).join('');
  const dots = cs.map(c => { const t = w.by[c.cc], r = c.cc === home.id ? 0 : 2 + 2.5 * Math.sqrt(val(c) / max);
    return r ? `<g class="fwd${c.new ? ' new' : ''}${F.cc === c.cc ? ' on' : ''}" data-act="flowCc" data-cc="${c.cc}"><circle cx="${t.x}" cy="${t.y}" r="9" class="hit"/>` +
      `${live || c.new ? `<circle cx="${t.x}" cy="${t.y}" r="${r.toFixed(1)}" class="ring" style="${phase(c.new ? 1.8 : 3.2, t.x / 97)}"/>` : ''}<circle cx="${t.x}" cy="${t.y}" r="${r.toFixed(1)}"/><title>${esc(tip(c))}</title></g>` : ''; }).join('');
  const top = cs.filter(c => c.cc !== home.id && Math.hypot(w.by[c.cc].x - home.x, w.by[c.cc].y - home.y) > 28).slice(0, 7).map(c => { const t = w.by[c.cc]; return `<text x="${t.x + 6}" y="${t.y - 5}" class="fwl">${c.cc}</text>`; }).join('');
  const hc = cs.find(c => c.cc === home.id);
  return `<svg class="fwmap" viewBox="0 0 ${w.w} ${w.h}" role="img" aria-label="Weltkarte: Verbindungen in ${cs.length} Länder">` +
    `<path d="${w.land}" class="fwland"/>${fills}${arcs}${dots}${top}` +
    `<g class="fwhome${hc && F.cc === home.id ? ' on' : ''}"${hc ? ` data-act="flowCc" data-cc="${home.id}"` : ''}><circle cx="${home.x}" cy="${home.y}" r="9" class="hit"/>${live && cs.length ? `<circle cx="${home.x}" cy="${home.y}" r="4" class="pulse" style="${phase(2.2)}"/>` : ''}<circle cx="${home.x}" cy="${home.y}" r="3.4"/><title>${esc('Dein Standort: ' + land(home.id) + (hc ? ' · ' + tip(hc) : ''))}</title></g></svg>`;
}
const tip = c => `${land(c.cc)}: ${c.conns} ${F.range === 'live' ? 'offene Verbindungen' : 'Verbindungen'}${c.bytes ? ', ' + bytes(c.bytes) : ''}, ${c.devices} ${c.devices === 1 ? 'Gerät' : 'Geräte'}${c.new ? ' – neu' : ''}`;

function timelineHtml(v) {
  const tl = v.timeline || [];
  if (!tl.length) return '';
  const useBytes = tl.some(b => b.bytes > 0), val = b => useBytes ? b.bytes : b.conns, max = Math.max(1, ...tl.map(val));
  const day = tl[0].to - tl[0].t >= 86400;
  const lab = b => { const d = new Date(b.t * 1000); return day ? d.toLocaleDateString('de-DE', {day: '2-digit', month: '2-digit'}) : d.toLocaleString('de-DE', {weekday: 'short', hour: '2-digit', minute: '2-digit'}); };
  return `<div class="fwtl" role="group" aria-label="Verlauf">${tl.map(b => `<button type="button" class="${F.frm === b.t ? 'on' : ''}${val(b) ? '' : ' nil'}" data-act="flowBucket" data-frm="${b.t}" data-to="${b.to}" ` +
    `title="${esc(lab(b) + ': ' + (b.bytes ? bytes(b.bytes) + ', ' : '') + b.conns + ' Verbindungen')}" aria-label="${esc(lab(b))}"><i style="height:${Math.max(val(b) ? 6 : 0, Math.round(100 * val(b) / max))}%"></i></button>`).join('')}</div>` +
    `<div class="fwtlx muted"><span>${esc(lab(tl[0]))}</span>${F.frm ? `<button class="btn sm" data-act="flowBucket" data-frm="0">Ausschnitt ${esc(lab({t: F.frm}))} aufheben</button>` : `<span>${useBytes ? 'Datenmenge' : 'Verbindungen'} je ${day ? 'Tag' : tl[0].to - tl[0].t > 3600 ? '6 Stunden' : 'Stunde'} – antippen zum Zurückblättern</span>`}<span>jetzt</span></div>`;
}

function groupHtml(g, live, hasRate) {
  const amount = live && hasRate, val = e => amount ? rate(e.rate) : bytes(e.bytes);
  const key = g.device_id + '|' + g.owner, open = F.open[key], rows = open ? g.dests : g.dests.slice(0, 6);
  const port = e => `${e.dport || '–'}<span class="muted">/${esc(e.proto || '?')}${PORTS[e.dport] ? ' · ' + PORTS[e.dport] : ''}</span>`;
  return `<section class="box fwg${g.new ? ' new' : ''}"><header><img src="${icon(g)}" alt="" width="22" height="22">` +
    `<div class="fwgn"><a href="#" data-act="show" data-id="${g.device_id}">${esc(g.name)}</a>${g.owner ? ` <span class="pill" title="Container laut Melder, nicht als Gerät dokumentiert">${esc(g.owner)}</span>` : ''}` +
    `<div class="muted">${g.host ? 'auf ' + esc(g.host) + ' · ' : ''}${g.dests.length + g.more} ${g.dests.length + g.more === 1 ? 'Ziel' : 'Ziele'} in ${g.countries.length} ${g.countries.length === 1 ? 'Land' : 'Ländern'}${g.new ? ' · <b class="lv warn">neues Land</b>' : ''}</div></div>` +
    `<div class="fwgt"><b>${val(g)}</b><div class="muted">${g.conns} ${live ? 'offen' : 'Verbindungen'}</div></div></header>` +
    `<div class="fwtw"><table class="fwt"><thead><tr><th>Land</th><th>Betreiber</th><th>Port</th><th class="r">${amount ? 'Durchsatz' : 'Datenmenge'}</th><th class="r">${live ? 'Offen' : 'Verbindungen'}</th>${live ? '' : '<th>Zuletzt</th>'}</tr></thead><tbody>` +
    rows.map(e => `<tr${e.new ? ' class="new"' : ''}><td><span class="fwcc">${esc(e.cc || '??')}</span> ${esc(land(e.cc))}${e.new ? ' <b class="lv warn">neu</b>' : ''}</td>` +
      `<td>${esc(e.org || 'unbekannt')}<div class="mono muted">${esc(e.ip)}${e.ip_count > 1 ? ` +${e.ip_count - 1}` : ''}</div></td><td class="mono">${port(e)}</td>` +
      `<td class="r mono">${val(e)}</td><td class="r mono">${e.conns}</td>${live ? '' : `<td class="muted" title="${e.first ? 'zuerst ' + esc(stamp(e.first)) : ''}">${e.last ? esc(when(e.last)) : '–'}</td>`}</tr>`).join('') +
    `</tbody></table></div>${g.dests.length > 6 || g.more ? `<button class="btn sm fwmore" data-act="flowOpen" data-key="${esc(key)}">${open ? 'Weniger zeigen' : `Alle ${g.dests.length} Ziele zeigen`}</button>${open && g.more ? `<span class="muted" style="margin-left:8px;font-size:12.5px">${g.more} weitere mit wenig Verkehr sind nicht aufgeführt</span>` : ''}` : ''}</section>`;
}

function offHtml(v) {
  const admin = S.role === 'admin';
  return `<div class="box fwoff"><h3>Verbindungen sind ausgeschaltet</h3><p>Eingeschaltet zeigt diese Seite, mit welchen Zielen im Internet deine Server und Dienste sprechen: als Weltkarte, als Liste je Gerät und im Rückblick.</p>` +
    `<ul><li>Die Daten kommen aus der Zustandstabelle der OPNsense${v.status.opnsense ? '' : ' (<b>noch nicht angebunden</b>)'} und, für die Zuordnung zu einzelnen Containern, vom Linux-Melder auf den Docker-Hosts.</li>` +
    `<li>Erfasst werden nur Geräte aus den Bereichen Server, Speicher und Dienste. Handys, PCs, Smarthome und Gäste bleiben draußen.</li>` +
    `<li>Für Land und Betreiber lädt HomeAtlas einmal im Monat eine Datenbank herunter. Einzelne Adressen werden nie irgendwo angefragt.</li></ul>` +
    (admin ? `<button class="btn pri" data-act="flowConfig">Einrichten …</button>` : `<p class="muted">Einschalten kann ein Admin.</p>`) + `</div>`;
}

function statusHtml(v) {
  const s = v.status, out = [];
  if (s.error) out.push(`<b class="lv bad">${esc(s.error)}</b>`);
  else if (s.source === 'opnsense' && s.at) out.push(`Stand ${esc(when(s.at))} · ${s.states.toLocaleString('de-DE')} Zustände der OPNsense, Abfrage alle ${s.interval} s`);
  else if (s.source === 'melder') out.push('Quelle: nur die Melder auf den Docker-Hosts (keine OPNsense angebunden) – Stand der letzten Meldung, kein Durchsatz');
  else if (!s.opnsense) out.push('<b class="lv warn">Keine OPNsense angebunden</b> – es kommen nur Verbindungen der Container, die ein Melder liefert');
  else out.push('Warte auf die erste Abfrage der OPNsense …');
  if (s.geo.error) out.push(`<b class="lv bad">Geo-Daten: ${esc(s.geo.error)}</b>`);
  else if (!s.geo.ready) out.push(s.geo.running ? 'Geo-Daten werden geladen …' : '<b class="lv warn">Geo-Daten fehlen noch</b> – Länder und Betreiber erscheinen nach dem ersten Abruf');
  return out.join(' · ');
}

async function renderFlows(keep) {
  if (keep === true && document.activeElement && document.activeElement.id === 'fwdev') return;      // Auswahl gerade offen: nicht darunter neu aufbauen
  const my = ++gen;
  if (!(keep === true && $('.fwpage', main))) main.innerHTML = '<div class="page"><p class="muted">Lade Verbindungen …</p></div>';
  let v;
  try {
    await world();
    const q = new URLSearchParams({range: F.range});
    if (F.device) q.set('device_id', F.device);
    if (F.cc) q.set('cc', F.cc);
    if (F.frm && F.range !== 'live') { q.set('frm', F.frm); q.set('to', F.to); }
    v = await api('GET', '/api/flows?' + q);
  } catch (e) { if (my === gen) main.innerHTML = `<div class="page"><div class="box"><b class="lv bad">${esc(e.message)}</b></div></div>`; return; }
  if (my !== gen || ui.view !== 'flows') return;
  F.data = v;
  const live = v.range === 'live', top = main.scrollTop, admin = S.role === 'admin';
  const head = `<div class="bar"><h2>Verbindungen</h2>${v.enabled ? `<div class="seg" role="group" aria-label="Zeitraum">${RANGES.map(([k, l]) => `<button class="btn${F.range === k ? ' on' : ''}" data-act="flowRange" data-range="${k}">${k === 'live' ? '<i class="fwlive"></i>' : ''}${l}</button>`).join('')}</div>` +
    (v.devices.length > 1 || F.device ? `<select class="inp fwsel" id="fwdev" aria-label="Gerät"><option value="0">Alle Geräte</option>${v.devices.map(d => `<option value="${d.id}"${F.device === d.id ? ' selected' : ''}>${esc(d.name)}</option>`).join('')}</select>` : '') : ''}` +
    `${admin ? '<button class="btn" data-act="flowConfig" style="margin-left:auto">Einstellungen</button>' : ''}</div>`;
  if (!v.enabled) { main.innerHTML = `<div class="page fwpage">${head}${offHtml(v)}</div>`; return; }
  const chips = v.countries.map(c => `<button class="fwchip${F.cc === c.cc ? ' on' : ''}${c.new ? ' new' : ''}" data-act="flowCc" data-cc="${esc(c.cc)}"><span class="fwcc">${esc(c.cc)}</span>${esc(land(c.cc))}<span class="muted">${c.bytes ? bytes(c.bytes) : c.conns}</span></button>`).join('');
  const none = !v.groups.length;
  main.innerHTML = `<div class="page fwpage">${head}<p class="muted fwst">${statusHtml(v)}</p>` +
    `<div class="box fwbox">${mapHtml(v)}${live ? '' : timelineHtml(v)}</div>` +
    (chips ? `<div class="fwchips" role="group" aria-label="Länder">${chips}${F.cc ? `<button class="btn sm" data-act="flowCc" data-cc="">Alle Länder</button>` : ''}</div>` : '') +
    (none ? `<div class="box muted">${F.cc || F.device || F.frm ? 'Für diese Auswahl gibt es keine Verbindungen.' : live ? 'Gerade spricht kein erfasstes Gerät mit dem Internet – oder die erste Abfrage steht noch aus.' : 'In diesem Zeitraum ist nichts aufgezeichnet.' + (v.status.since ? '' : ' Die Aufzeichnung beginnt mit dem Einschalten.')}</div>`
      : `<div class="fwlist">${v.groups.map(g => groupHtml(g, live, v.status.source === 'opnsense')).join('')}</div>`) +
    `<p class="faint fwfoot">Erfasst: Server, Speicher und Dienste, nur Ziele im Internet. HomeAtlas fragt die Firewall in Abständen ab; Verbindungen, die dazwischen kommen und gehen, fehlen. ` +
    `${v.status.since ? 'Aufgezeichnet seit ' + esc(stamp(v.status.since)) + '. ' : ''}${v.status.geo.credit ? `<a href="${esc(v.status.geo.credit.url)}" target="_blank" rel="noopener">${esc(v.status.geo.credit.text)}</a>` : ''}</p></div>`;
  const sel = $('#fwdev');
  if (sel) sel.addEventListener('change', () => { F.device = +sel.value; renderFlows(true); });
  if (keep === true) main.scrollTop = top;
}

async function configForm() {
  if (S.role !== 'admin') return;
  const c = await api('GET', '/api/flows/config'), g = c.geo;
  openForm('Verbindungen einrichten', [['enabled', 'Verbindungen ins Internet erfassen', 'check'],
    [['interval', 'Firewall abfragen alle (Sekunden)', 'number'], ['days', 'Aufheben für (Tage)', 'number']],
    ['source', 'Geo-Datenbank für Land und Betreiber', 'select', [['dbip', 'DB-IP Lite – ohne Konto'], ['maxmind', 'MaxMind GeoLite2 – eigenes Konto nötig']]],
    [['account', 'MaxMind Konto-Nummer', 'text'], ['key', 'MaxMind Lizenzschlüssel', 'password', g.has_key ? 'gespeichert – leer lassen zum Behalten' : '']],
    ['home', 'Eigener Standort als Ländercode (leer = aus der WAN-Adresse)', 'text', 'DE']],
  {enabled: c.enabled ? 1 : 0, interval: c.interval, days: c.days, source: g.source, account: g.account, key: '', home: c.home},
  async v => { await api('POST', '/api/flows/config', {...v, enabled: !!v.enabled}); await load(true); if (ui.view === 'flows') renderFlows(); },
  '<button class="btn" type="button" data-act="flowGeo">Geo-Daten jetzt laden</button>');
  const mm = () => { const on = $('[name=source]', panel).value === 'maxmind'; ['account', 'key'].forEach(k => { $(`[name=${k}]`, panel).closest('label').style.display = on ? '' : 'none'; }); };
  $('[name=source]', panel).addEventListener('change', mm); mm();
  $('form', panel).insertAdjacentHTML('beforeend', `<p class="muted" style="font-size:12.5px" id="fwgeo">${g.error ? `<b class="lv bad">${esc(g.error)}</b><br>` : ''}` +
    `${g.ready ? `Geo-Daten geladen am ${esc(stamp(g.fetched))} (${g.loaded_source === 'maxmind' ? 'MaxMind' : 'DB-IP'}).` : 'Noch keine Geo-Daten geladen.'} HomeAtlas holt sie nach dem Einschalten und danach alle 30 Tage neu. ` +
    `Das ist die einzige Verbindung ins Internet für diese Funktion; Adressen aus deinem Netz oder einzelne Ziele werden dabei nicht übertragen.</p>` +
    `<p class="muted" style="font-size:12.5px">Quelle der Verbindungen ist die erste eingeschaltete OPNsense-Anbindung${c.status.opnsense ? '' : ' (<b class="lv warn">keine vorhanden</b>)'}. Ihr API-Benutzer braucht das Recht „Diagnostics: Firewall statistics“ bzw. Zugriff auf <span class="mono">/api/diagnostics/firewall/*</span>. ` +
    `Welcher Container hinter einer Verbindung steckt, meldet der Linux-Melder ab Version 1.5 auf den Docker-Hosts.</p>`);
}

Object.assign(hook, {renderFlows});
Object.assign(ACT, {
  flowRange: d => { F.range = d.range; F.frm = F.to = 0; F.draw = true; renderFlows(true); },
  flowCc: d => { F.cc = F.cc === d.cc ? '' : (d.cc || ''); renderFlows(true); },
  flowBucket: d => { const t = +d.frm; if (!t || F.frm === t) { F.frm = F.to = 0; } else { F.frm = t; F.to = +d.to; } F.draw = true; renderFlows(true); },
  flowOpen: d => { F.open[d.key] = !F.open[d.key]; if (F.data) renderFlows(true); },
  flowConfig: () => { if (!ro()) run(configForm); },
  // Erst die Angaben aus dem Formular übernehmen (ohne den Schalter anzufassen), dann laden – sonst gälte noch die alte Quelle
  flowGeo: () => run(async () => {
    const f = $('form', panel), el = $('#fwgeo'), v = {no_refresh: true};
    for (const k of ['source', 'account', 'key']) v[k] = f.elements[k].value.trim();
    if (el) el.textContent = 'Lade Geo-Daten … das kann eine Minute dauern.';
    try { await api('POST', '/api/flows/config', v); const r = await api('POST', '/api/flows/geo/refresh'); toast(r.result); if (el) el.textContent = r.result; }
    catch (e) { if (el) el.innerHTML = `<b class="lv bad">${esc(e.message)}</b>`; throw e; }
  }),
});
