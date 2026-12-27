// HomeAtlas – Seitenpanel: Gerät, Verbindung, Formulare.
import {ACT, hook, ui} from './zustand.js';
import {$, KINDS, LK, MONDOT, NOFLOOR, NOROOM, PASSIVE, S, SPEED_W, TYPES, addrsOf, ago, allRooms, api, dev, dropRoomPos, esc, floorKey, floorOf, floorsSorted, icon, iconUrl, isNet, isNever, kidsOf, lkName, lkOf, load, onShelf, panel, ro, roomEntry, roomOf, run, shelfOf, ssidsOf, svcIcon, toast, topOf, typeOpts, vlan, vtag, wlan, stamp} from './kern.js';
import {comboize} from './auswahl.js';
import {bundleKind, focusSel, updSection} from './topologie.js';
// ------------------------------------------------------------ Panel
function closePanel() { panel.hidden = true; ui.panelMode = null; ui.sel = null; focusSel(); document.querySelectorAll('.card.sel').forEach(n => n.classList.remove('sel')); }
function openPanel(html, mode) { panel.innerHTML = html; panel.hidden = false; ui.panelMode = mode; if (mode !== 'device') panel.scrollTop = 0; }
const closeBtn = '<button class="x" data-act="close" aria-label="Schließen">×</button>';
function fact(k, v) { return v ? `<dt>${k}</dt><dd>${v}</dd>` : ''; }

// ------------------------------------------------------------ Schwellwerte (allgemein in den Einstellungen, je Gerät in meta.thresholds)
const TH0 = {disk_warn: 85, disk_bad: 92, temp_warn: 80, temp_bad: 95, dtemp_warn: 55, dtemp_bad: 65, wear_warn: 90, mem_warn: 0, load_warn: 0};
const TH_NET = [['port_err', 'Switchport: Übertragungsfehler je Abgleich ab', '100'], ['port_err_wifi', 'WLAN-Schnittstelle: Fehlerquote je Abgleich ab (%)', '2'], ['port_util', 'Switchport: Auslastung ab (%)', '90'], ['poe_util', 'Switch: PoE-Budget belegt ab (%)', '90']];
const TH_FIELDS = [['disk', 'Platte belegt', '%'], ['mem', 'Arbeitsspeicher belegt', '%'], ['load', 'Last', '%'], ['temp', 'Temperatur im Rechner', '°C'], ['dtemp', 'Temperatur einer Platte', '°C'], ['wear', 'SSD-Lebensdauer verbraucht', '%']];
const thGlobal = () => Object.fromEntries(Object.keys(TH0).map(k => [k, (S.settings || {})['th_' + k] != null && (S.settings || {})['th_' + k] !== '' ? +S.settings['th_' + k] : TH0[k]]));
function thOf(d) { const g = thGlobal(), own = ((d || {}).meta || {}).thresholds || {}; return Object.fromEntries(Object.keys(g).map(k => [k, own[k] != null ? +own[k] : g[k]])); }
const thLvl = (v, warn, bad) => bad && v >= bad ? 'bad' : warn && v >= warn ? 'warn' : '';
function thForm(d) {
  if (ro()) return;
  const g = thGlobal(), own = d ? ((d.meta || {}).thresholds || {}) : g;
  const fields = TH_FIELDS.map(([k, label, unit]) => { const one = !(k + '_bad' in TH0);
    const f = s => [k + '_' + s, `${label}: ${s === 'warn' ? 'Hinweis' : 'dringend'} ab (${unit})`, 'number', d ? 'allgemein: ' + (g[k + '_' + s] || 'aus') : '0 = aus'];
    return one ? f('warn') : [f('warn'), f('bad')]; });
  const net = d ? {} : Object.fromEntries(TH_NET.map(([k, , def]) => [k, (S.settings || {})['th_' + k] ?? def]));
  openForm(d ? 'Schwellwerte für ' + esc(d.name) : 'Schwellwerte', d ? fields : [...fields, ...TH_NET.map(([k, l]) => [k, l, 'number', '0 = aus'])], d ? own : {...own, ...net}, async v => {
    if (d) { await api('PUT', `/api/devices/${d.id}/thresholds`, v); await load(true); showDevice(d.id); }
    else { await api('POST', '/api/settings/save', Object.fromEntries(Object.entries(v).map(([k, x]) => ['th_' + k, x === '' || x == null ? (TH0[k] ?? (TH_NET.find(t => t[0] === k) || [])[2] ?? 0) : x]))); await load(true); hook.closePanel(); if (hook.renderPatch) hook.renderPatch(true); }
  }, '', !!d);
  $('form', panel).insertAdjacentHTML('afterbegin', `<p class="muted" style="margin-top:0;font-size:13px">${d ? 'Leere Felder übernehmen den allgemeinen Wert. 0 schaltet die Prüfung für dieses Gerät ab.' : 'Gilt für alle Rechner mit Melder. 0 schaltet eine Prüfung ab. Einzelne Geräte können im Gerätepanel abweichen.'}</p>`);
}

// ------------------------------------------------------------ Verlauf der Kennzahlen eines Geräts
// Je Kennzahl ein Graph mit Achse und Schwellwerten. Finger oder Maus zeigt Zeit und Wert, waagerecht ziehen zoomt,
// Doppelklick setzt zurück. Ein zweites Gerät lässt sich gestrichelt darüberlegen.
const MX = {};                                               // je Gerät und Zeitraum: {at, data}
const MXV = {};                                              // was gerade gezeichnet ist, je Kennzahl: Punkte und Maßstab
const mxName = k => k === 'load' ? ['Last', '%'] : k === 'mem' ? ['Arbeitsspeicher', '%'] : k === 'temp' ? ['Temperatur', '°C']
  : k.startsWith('disk:') ? ['Belegt ' + k.slice(5), '%'] : k.startsWith('dtemp:') ? ['Platte ' + k.slice(6), '°C']
  : k.startsWith('port:') ? ['Port ' + k.slice(5).replace(/:in$/, ' eingehend').replace(/:out$/, ' ausgehend'), 'Mbit/s'] : [k, ''];
const mxOrder = k => (k === 'load' ? 0 : k === 'mem' ? 1 : k === 'temp' ? 2 : k.startsWith('disk:') ? 3 : 4) + k;
const mxTh = (k, th) => k.startsWith('disk:') ? [th.disk_warn, th.disk_bad] : k === 'mem' ? [th.mem_warn, 0] : k === 'load' ? [th.load_warn, 0]
  : k === 'temp' ? [th.temp_warn, th.temp_bad] : k.startsWith('dtemp:') ? [th.dtemp_warn, th.dtemp_bad] : [0, 0];
const mxNum = v => String(Math.round(v * 10) / 10).replace('.', ',');
const mxTime = (t, span) => { const d = new Date(t * 1000), p = n => String(n).padStart(2, '0');
  return span <= 2 * 86400 ? `${['So', 'Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa'][d.getDay()]} ${p(d.getHours())}:${p(d.getMinutes())}` : span <= 40 * 86400 ? `${p(d.getDate())}.${p(d.getMonth() + 1)}. ${p(d.getHours())}:${p(d.getMinutes())}` : `${p(d.getDate())}.${p(d.getMonth() + 1)}.${String(d.getFullYear()).slice(2)}`; };
const MXG = {l: 36, r: 314, t: 8, b: 86, w: 320, h: 106};
function mxChart(key, pts, cmp, from, to, th, cmpName) {
  const [name, unit] = mxName(key), G = MXG, all = pts.concat(cmp || []);
  let lo = Math.min(...all.map(p => p[1])), hi = Math.max(...all.map(p => p[2]));
  const [warn, bad] = mxTh(key, th);
  for (const v of [warn, bad]) if (v && v <= hi + (hi - lo + 5) * 1.5) hi = Math.max(hi, v);          // Schwelle in Sichtweite: mit ins Bild
  const pad = Math.max((hi - lo) * 0.12, unit === 'Mbit/s' ? 0.05 : 1); lo = Math.max(0, lo - pad); hi = hi + pad;
  if (unit === '%' && key !== 'load') hi = Math.min(100, hi);
  if (hi - lo >= 4) { lo = Math.floor(lo); hi = Math.ceil(hi); if ((hi - lo) % 2) hi += 1; }   // glatte Zahlen an der Achse
  if (hi - lo < 1e-6) hi = lo + 1;
  const X = t => G.l + (t - from) / Math.max(1, to - from) * (G.r - G.l), Y = v => G.b - (Math.min(Math.max(v, lo), hi) - lo) / (hi - lo) * (G.b - G.t);
  const path = (ps, i) => ps.map((p, n) => (n ? 'L' : 'M') + X(p[0]).toFixed(1) + ' ' + Y(p[i]).toFixed(1)).join('');
  const ticks = [lo, (lo + hi) / 2, hi], last = pts[pts.length - 1][1];
  MXV[key] = {pts, cmp, from, to, lo, hi, unit, name, cmpName};
  const thLine = (v, cls, label) => v && v > lo && v <= hi ? `<path class="mxth ${cls}" d="M${G.l} ${Y(v).toFixed(1)}H${G.r}"/><text class="mxthl ${cls}" x="${G.l + 3}" y="${(Y(v) - 2.5).toFixed(1)}">${label} ${v} ${unit}</text>` : '';
  return `<div class="mxc"><div class="mxt"><span>${esc(name)}</span><b>${mxNum(last)} ${unit}</b><span class="muted mxr" data-rest="min ${mxNum(Math.min(...pts.map(p => p[1])))} · max ${mxNum(Math.max(...pts.map(p => p[2])))}">min ${mxNum(Math.min(...pts.map(p => p[1])))} · max ${mxNum(Math.max(...pts.map(p => p[2])))}</span></div>` +
    `<svg class="mxsvg" data-key="${esc(key)}" viewBox="0 0 ${G.w} ${G.h}" role="img" aria-label="${esc(name)}: zuletzt ${mxNum(last)} ${unit}, zwischen ${mxNum(lo)} und ${mxNum(hi)} ${unit}${warn ? ', Hinweis ab ' + warn + ' ' + unit : ''}">` +
    ticks.map(v => `<path class="mxg" d="M${G.l} ${Y(v).toFixed(1)}H${G.r}"/><text class="mxa" x="${G.l - 4}" y="${(Y(v) + 3).toFixed(1)}" text-anchor="end">${mxNum(v)}</text>`).join('') +
    `<text class="mxa" x="${G.l}" y="${G.h - 5}">${mxTime(from, to - from)}</text><text class="mxa" x="${G.r}" y="${G.h - 5}" text-anchor="end">${mxTime(to, to - from)}</text>` +
    thLine(warn, 'warn', 'Hinweis ab') + thLine(bad, 'bad', 'dringend ab') +
    `<path class="mxarea" d="${path(pts, 1)}L${X(pts[pts.length - 1][0]).toFixed(1)} ${G.b}L${X(pts[0][0]).toFixed(1)} ${G.b}Z"/>` +
    (pts.some(p => p[2] > p[1] + 0.5) ? `<path class="mxpk" d="${path(pts, 2)}"/>` : '') +
    (cmp && cmp.length > 1 ? `<path class="mxcmp" d="${path(cmp, 1)}"/>` : '') + `<path class="mxl" d="${path(pts, 1)}"/>` +
    `<rect class="mxsel" x="0" y="${G.t}" width="0" height="${G.b - G.t}"/><path class="mxcur" d="" /><circle class="mxdot" r="3" cx="-9" cy="-9"/><circle class="mxdot c2" r="3" cx="-9" cy="-9"/></svg></div>`;
}
function mxHtml(id) {
  const r = ui.mxRange || '24h', c = MX[id + '|' + r], d = dev(id);
  if (!c) return '<p class="muted" style="font-size:13px;margin:0">Lade …</p>';
  const z = ui.mxZoom && ui.mxZoom.id === id && ui.mxZoom.r === r ? ui.mxZoom : null, from = z ? z.from : c.data.from, to = z ? z.to : c.data.to;
  const cut = ps => (ps || []).filter(p => p[0] >= from && p[0] <= to);
  const other = ui.mxCmp && ui.mxCmp !== id && dev(ui.mxCmp) ? MX[ui.mxCmp + '|' + r] : null;
  const keys = Object.keys(c.data.series).filter(k => cut(c.data.series[k]).length > 1).sort((a, b) => mxOrder(a).localeCompare(mxOrder(b), 'de', {numeric: true}));
  const cands = S.devices.filter(x => x.id !== id && ((x.meta || {}).report || (x.meta || {}).ifstat)).sort((a, b) => a.name.localeCompare(b.name, 'de'));
  const tools = `<div class="mxtools">${cands.length ? `<label class="mxcmpl"><span class="mxkey"></span>Vergleichen mit <select data-mxcmp="${id}"><option value="">–</option>${cands.map(x => `<option value="${x.id}"${ui.mxCmp === x.id ? ' selected' : ''}>${esc(x.name)}</option>`).join('')}</select></label>` : ''}` +
    (z ? `<button class="btn sm" data-act="mxZoomOut">Ganzen Zeitraum zeigen</button>` : '<span class="muted">Ziehen zoomt · Doppelklick setzt zurück</span>') + '</div>';
  if (!keys.length) return (z ? tools : '') + '<p class="muted" style="font-size:13px;margin:0">Noch zu wenige Werte. Der Verlauf beginnt mit der zweiten Meldung.</p>';
  for (const k of Object.keys(MXV)) delete MXV[k];
  return tools + keys.map(k => mxChart(k, cut(c.data.series[k]), other ? cut(other.data.series[k]) : null, from, to, thOf(d), other ? dev(ui.mxCmp).name : '')).join('');
}
async function mxLoad(id, force) {
  const r = ui.mxRange || '24h', want = [id].concat(ui.mxCmp && ui.mxCmp !== id && dev(ui.mxCmp) ? [ui.mxCmp] : []);
  let fresh = false;
  for (const x of want) {
    const key = x + '|' + r, c = MX[key];
    if (c && !force && Date.now() - c.at < 60000) continue;
    try { MX[key] = {at: Date.now(), data: await api('GET', `/api/metrics/${x}?range=${r}`)}; fresh = true; } catch (e) { return; }
  }
  const box = $('#mx', panel);
  if (fresh && box && ui.sel === id && (ui.mxRange || '24h') === r && !mxDrag) box.innerHTML = mxHtml(id);
}
// Zeiger über einem Graphen: Wert ablesen und Bereich aufziehen
let mxDrag = null;
function mxAt(svg, e) {
  const v = MXV[svg.dataset.key]; if (!v) return null;
  const b = svg.getBoundingClientRect(), x = (e.clientX - b.left) / b.width * MXG.w, t = v.from + (Math.min(Math.max(x, MXG.l), MXG.r) - MXG.l) / (MXG.r - MXG.l) * (v.to - v.from);
  const near = ps => ps && ps.length ? ps.reduce((a, p) => Math.abs(p[0] - t) < Math.abs(a[0] - t) ? p : a) : null;
  return {v, x: Math.min(Math.max(x, MXG.l), MXG.r), t, p: near(v.pts), q: near(v.cmp)};
}
function mxShow(svg, hit) {
  const {v, p, q} = hit, X = t => MXG.l + (t - v.from) / Math.max(1, v.to - v.from) * (MXG.r - MXG.l), Y = y => MXG.b - (Math.min(Math.max(y, v.lo), v.hi) - v.lo) / (v.hi - v.lo) * (MXG.b - MXG.t);
  const cur = $('.mxcur', svg), dots = svg.querySelectorAll('.mxdot'), out = $('.mxr', svg.parentNode);
  if (!p) return;
  cur.setAttribute('d', `M${X(p[0]).toFixed(1)} ${MXG.t}V${MXG.b}`);
  dots[0].setAttribute('cx', X(p[0])); dots[0].setAttribute('cy', Y(p[1]));
  if (q) { dots[1].setAttribute('cx', X(q[0])); dots[1].setAttribute('cy', Y(q[1])); } else dots[1].setAttribute('cx', -9);
  out.textContent = `${mxTime(p[0], v.to - v.from)} · ${mxNum(p[1])} ${v.unit}${p[2] > p[1] + 0.5 ? ' (Spitze ' + mxNum(p[2]) + ')' : ''}${q ? ` · ${v.cmpName} ${mxNum(q[1])} ${v.unit}` : ''}`;
  out.classList.add('live');
}
function mxHide(svg) {
  const out = $('.mxr', svg.parentNode); if (!out) return;
  $('.mxcur', svg).setAttribute('d', ''); svg.querySelectorAll('.mxdot').forEach(c => c.setAttribute('cx', -9));
  out.textContent = out.dataset.rest; out.classList.remove('live');
}
panel.addEventListener('pointermove', e => {
  const svg = e.target.closest && e.target.closest('.mxsvg'); if (!svg) return;
  const hit = mxAt(svg, e); if (!hit) return;
  mxShow(svg, hit);
  if (mxDrag && mxDrag.svg === svg) { const a = Math.min(mxDrag.x, hit.x), w = Math.abs(hit.x - mxDrag.x), sel = $('.mxsel', svg); sel.setAttribute('x', a); sel.setAttribute('width', w); mxDrag.t2 = hit.t; mxDrag.w = w; }
});
panel.addEventListener('pointerdown', e => {
  const svg = e.target.closest && e.target.closest('.mxsvg'); if (!svg || e.button > 0) return;
  const hit = mxAt(svg, e); if (!hit) return;
  mxDrag = {svg, x: hit.x, t: hit.t, t2: hit.t, w: 0};
  try { svg.setPointerCapture(e.pointerId); } catch (x) { /* ohne Zeigerbindung endet das Ziehen am Rand */ }
});
const mxEnd = () => {
  const dr = mxDrag; mxDrag = null; if (!dr) return;
  $('.mxsel', dr.svg).setAttribute('width', 0);
  if (dr.w < 10 || !ui.sel) return;                           // nur ein Tipp: nichts zoomen
  const a = Math.min(dr.t, dr.t2), b = Math.max(dr.t, dr.t2); if (b - a < 120) return;
  ui.mxZoom = {id: ui.sel, r: ui.mxRange || '24h', from: Math.floor(a), to: Math.ceil(b)};
  const box = $('#mx', panel); if (box) box.innerHTML = mxHtml(ui.sel);
};
panel.addEventListener('pointerup', mxEnd); panel.addEventListener('pointercancel', mxEnd);
panel.addEventListener('pointerleave', e => { const svg = e.target.closest && e.target.closest('.mxsvg'); if (svg && !mxDrag) mxHide(svg); }, true);
panel.addEventListener('dblclick', e => { if (e.target.closest && e.target.closest('.mxsvg') && ui.mxZoom) { ui.mxZoom = null; const box = $('#mx', panel); if (box && ui.sel) box.innerHTML = mxHtml(ui.sel); } });
panel.addEventListener('change', e => { const s = e.target.closest && e.target.closest('[data-mxcmp]'); if (!s) return;
  ui.mxCmp = +s.value || null; const id = +s.dataset.mxcmp, box = $('#mx', panel); if (box) box.innerHTML = mxHtml(id); mxLoad(id).then(() => { const b = $('#mx', panel); if (b && ui.sel === id) b.innerHTML = mxHtml(id); }); });

// Räume, die irgendwo vorkommen: an Geräten, Racks oder schon mit Etage gespeichert
const knownRooms = () => [...new Set([...allRooms(), ...(S.rooms || []).map(r => r.name)])].sort((a, b) => a.localeCompare(b));
const floorSelect = name => `<select data-room="${esc(name)}" class="floorsel inp"${ro() ? ' disabled' : ''}><option value="">${NOFLOOR}</option>` +
  floorsSorted().map(f => `<option value="${f.id}"${floorKey(name) === f.id ? ' selected' : ''}>${esc(f.name)}</option>`).join('') + '</select>';
function bindFloorSelects() {
  panel.querySelectorAll('select.floorsel').forEach(el => el.addEventListener('change', () =>
    run(async () => { await api('POST', '/api/rooms', {name: el.dataset.room, floor_id: el.value === '' ? null : +el.value}); dropRoomPos([el.dataset.room]); await load(); ui.panelMode === 'room' ? showRoom(el.dataset.room) : showFloors(); }, 'Etage gespeichert')));
}
// Patchpanel-Ports: meta.pp = {"7": {label, dev, sw, sw_port, note}} – hinten die Dose/das Ziel, vorne der Switch-Port
const ppMap = d => ((d && d.meta) || {}).pp || {};
const ppN = d => Math.min(96, Math.max(1, +((d.meta || {}).ports_n) || 24));
const ppUsed = e => !!(e && (e.label || e.dev || e.sw || e.note));
const ppTitle = (n, e) => [`Port ${n}`, e.label, e.dev && dev(e.dev) ? '→ ' + dev(e.dev).name : '', e.sw && dev(e.sw) ? `Switch: ${dev(e.sw).name}${e.sw_port ? ' ' + e.sw_port : ''}` : '', e.note].filter(Boolean).join(' · ');
function ppRefs(id) {
  const out = [];
  for (const p of S.devices) if (p.type === 'patchpanel') for (const [port, e] of Object.entries(ppMap(p)))
    if (e && (e.dev === id || e.sw === id)) out.push({pp: p, port: +port, e, via: e.dev === id ? 'dev' : 'sw'});
  return out.sort((a, b) => a.pp.name.localeCompare(b.pp.name) || a.port - b.port);
}
function ppSection(d) {
  const pm = ppMap(d), n = ppN(d), used = Array.from({length: n}, (_, i) => i + 1).filter(k => ppUsed(pm[k]));
  let h = `<h3>Ports (${used.length}/${n} belegt)</h3><div class="ports pp">` + Array.from({length: n}, (_, i) => {
    const e = pm[i + 1];
    return `<div class="${ppUsed(e) ? 'up' : ''}" ${ro() ? '' : `data-act="ppPort" data-id="${d.id}" data-port="${i + 1}" role="button" tabindex="0"`} title="${esc(ppUsed(e) ? ppTitle(i + 1, e) : `Port ${i + 1} · frei`)}">${i + 1}</div>`;
  }).join('') + '</div>';
  if (used.length) h += '<div style="margin-top:8px">' + used.map(k => { const e = pm[k], t = e.dev && dev(e.dev), sw = e.sw && dev(e.sw);
    return `<div class="rowl"><b class="mono" style="min-width:2.2em">${k}</b><span style="flex:1;min-width:0">${esc(e.label || '')}` +
      (t ? `${e.label ? ' · ' : ''}<a href="#" data-act="show" data-id="${t.id}">${esc(t.name)}</a>` : '') +
      (sw ? `<br><span class="muted" style="font-size:12px">Switch <a href="#" data-act="show" data-id="${sw.id}">${esc(sw.name)}</a>${e.sw_port ? ' · ' + esc(e.sw_port) : ''}</span>` : '') +
      (e.note ? `<br><span class="muted" style="font-size:12px">${esc(e.note)}</span>` : '') + '</span>' +
      (ro() ? '' : `<button class="btn sm" data-act="ppPort" data-id="${d.id}" data-port="${k}" aria-label="Port ${k} bearbeiten">✎</button>`) + '</div>'; }).join('') + '</div>';
  if (!ro()) h += `<div class="acts"><button class="btn sm" data-act="ppBulk" data-id="${d.id}">Beschriftungen als Liste</button><button class="btn sm" data-act="ppPorts" data-id="${d.id}">Portanzahl ändern</button></div>`;
  return h;
}
function ppSave(d, pm) { return api('PUT', '/api/devices/' + d.id, {meta: {pp: pm}}); }
function showRoom(name) {
  if (!name) return closePanel();
  ui.sel = null; focusSel();
  const members = S.devices.filter(d => roomEntry(d) && roomOf(d) === name), f = floorOf(name);
  let h = `<div class="phead"><div><h2>${esc(name)}</h2><span class="muted">Raum${f ? ' · ' + esc(f.name) : ''}</span></div>${closeBtn}</div>`;
  if (name === NOROOM) h += '<p class="muted">Geräte ohne Raum. Trag bei den Geräten einen Raum ein, damit sie hier verschwinden.</p>';
  else if ((S.floors || []).length) h += `<h3>Etage</h3><div class="rowl" style="border:0">${floorSelect(name)}<button class="btn sm" data-act="floors">Etagen verwalten</button></div>`;
  else h += `<p class="muted">Noch keine Etagen angelegt.</p>${ro() ? '' : '<div class="acts"><button class="btn" data-act="floors">Etagen anlegen</button></div>'}`;
  h += `<h3>Geräte (${members.length})</h3>` + members.map(d => `<div class="rowl"><img src="${icon(d)}" width="18" height="18" alt=""><a href="#" data-act="show" data-id="${d.id}">${esc(d.name)}</a>` +
    `<span class="muted" style="margin-left:auto">${esc(TYPES[d.type] || d.type)}</span></div>`).join('');
  openPanel(h, 'room'); bindFloorSelects();
}
function showFloors() {
  const fl = floorsSorted(), rooms = knownRooms();
  let h = `<div class="phead"><div><h2>Etagen</h2><span class="muted">oberste zuerst · Räume den Etagen zuordnen</span></div>${closeBtn}</div>`;
  h += fl.map((f, i) => `<div class="rowl"><input class="inp" data-floor="${f.id}" value="${esc(f.name)}" style="flex:1"${ro() ? ' disabled' : ''}>` +
    `<span class="muted" style="font-size:12px">${(S.rooms || []).filter(r => r.floor_id === f.id).length} Räume</span>` +
    (ro() ? '' : `<button class="btn sm" data-act="floorRename" data-id="${f.id}" title="Namen übernehmen">✓</button>` +
      `<button class="btn sm" data-act="floorMove" data-id="${f.id}" data-dir="-1"${i ? '' : ' disabled'} title="nach oben">↑</button>` +
      `<button class="btn sm" data-act="floorMove" data-id="${f.id}" data-dir="1"${i < fl.length - 1 ? '' : ' disabled'} title="nach unten">↓</button>` +
      `<button class="btn sm bad" data-act="floorDel" data-id="${f.id}" title="Etage löschen">×</button>`) + '</div>').join('') ||
    '<p class="muted">Noch keine Etagen. Typisch sind z. B. Dachgeschoss, Obergeschoss, Erdgeschoss, Keller, Garten.</p>';
  if (!ro()) h += `<div class="rowl" style="border:0"><input class="inp" id="floornew" placeholder="Neue Etage, z. B. Erdgeschoss" style="flex:1"><button class="btn sm pri" data-act="floorAdd">+ Etage</button></div>`;
  if (fl.length) h += `<h3>Räume (${rooms.length})</h3>` + (rooms.map(r => `<div class="rowl"><a href="#" data-act="showRoom" data-name="${esc(r)}" style="flex:1">${esc(r)}</a>${floorSelect(r)}</div>`).join('') ||
    '<p class="muted">Noch keine Räume. Räume trägst du bei Geräten oder als Standort eines Racks ein.</p>');
  openPanel(h, 'floors'); bindFloorSelects();
  const ni = $('#floornew'); if (ni) ni.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); ACT.floorAdd(); } });
  panel.querySelectorAll('input[data-floor]').forEach(i => i.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); ACT.floorRename({id: i.dataset.floor}); } }));
}
function showDevice(id, keep) {
  const d = dev(id); if (!d) return closePanel();
  ui.sel = id;
  const v = vlan(d.vlan_id), m = d.meta || {}, kids = kidsOf(id), par = d.parent_id && dev(d.parent_id);
  const links = S.links.filter(l => l.a_id === id || l.b_id === id);
  const rack = S.racks.find(r => r.id === d.rack_id);
  const integ = S.integrations.filter(i => i.device_id === id);
  let h = `<div class="phead"><img src="${icon(d)}" alt=""><div><h2>${esc(d.name)}</h2><span class="muted">${esc(TYPES[d.type] || d.type)}` +
    `${par ? ' · in <a href="#" data-act="show" data-id="' + par.id + '">' + esc(par.name) + '</a>' : ''}</span></div>${closeBtn}</div>` +
    `<div class="ptags">${((d.meta || {}).tags || []).map(t => `<button type="button" class="tag" style="--h:${[...t.toLowerCase()].reduce((h, c) => (h * 31 + c.charCodeAt(0)) % 360, 0)}" data-act="devTag" data-tag="${esc(t)}" title="Geräte mit diesem Tag zeigen">${esc(t)}</button>`).join('')}` +
      `${ro() || d.type === 'group' ? '' : `<button type="button" class="tagadd" data-act="devTags" data-id="${id}" title="Tags bearbeiten" aria-label="Tags bearbeiten">${((d.meta || {}).tags || []).length ? '✎' : '+ Tag'}</button>`}${(d.meta || {}).area_own ? `<span class="pill" title="eigener Bereich">${esc(d.meta.area_own)}</span>` : ''}</div>` +
    `<div class="rowl" style="border:0"><span class="dot ${d.status}"></span>${d.status === 'online' ? 'online' : d.status === 'offline' ? 'offline' : 'Status unbekannt'}` +
    `<span class="muted">· zuletzt gesehen: ${ago(d.last_seen)}</span></div>` +
    `<div class="acts">${d.url ? `<a class="btn pri" href="${esc(d.url)}" target="_blank" rel="noopener">Öffnen ↗</a>` : ''}` +
    `<button class="btn" data-act="editDevice" data-id="${id}">Bearbeiten</button>${d.type === 'group' || PASSIVE.has(d.type) || S.devices.some(x => x.parent_id === id) ? '' : `<button class="btn" data-act="devGuest" data-id="${id}" title="Gehört nicht zum Haushalt: überall ausblenden">Als Gast</button>`}${d.ip ? `<button class="btn" data-act="ipamShow" data-ip="${esc(d.ip)}">IPAM</button>` : ''}<button class="btn" data-act="newLink" data-id="${id}">Verbinden</button><button class="btn" data-act="newLink" data-id="${id}" data-kind="wlan">WLAN-Verbindung</button><button class="btn" data-act="newLink" data-id="${id}" data-kind="api">API-Verbindung</button>` +
    `<button class="btn" data-act="addAddr" data-id="${id}">+ Adresse</button><button class="btn" data-act="merge" data-id="${id}">Zusammenführen</button>` +
    `<button class="btn" data-act="newDevice" data-parent="${id}">+ Kind</button>${d.type === 'group' ? `<button class="btn" data-act="groupAdd" data-id="${id}">Geräte hinzufügen</button>` : ''}` +
    `<button class="btn bad" data-act="delDevice" data-id="${id}">${d.type === 'group' ? 'Bereich auflösen' : 'Löschen'}</button></div>` +
    `<dl class="facts">${fact('IP', d.ip && `<span class="mono">${esc(d.ip)}</span>`)}${fact('Hostname', d.hostname && `<span class="mono">${esc(d.hostname)}</span>`)}` +
    fact('MAC', d.mac && `<span class="mono">${esc(d.mac)}</span>${d.vendor ? ' · ' + esc(d.vendor) : ''}`) +
    fact('Netzwerk', v && `<span style="color:${esc(v.color)}">${esc(v.vid != null ? vtag(v) + ' · ' + v.name : v.name)}</span>`) +
    fact('Patchpanel', ppRefs(id).map(r => `<a href="#" data-act="show" data-id="${r.pp.id}">${esc(r.pp.name)}</a> Port ${r.port}${r.e.label ? ' · ' + esc(r.e.label) : ''}${r.via === 'sw' && r.e.dev && dev(r.e.dev) ? ' → ' + esc(dev(r.e.dev).name) : ''}`).join('<br>')) +
    fact('Raum', roomOf(d) !== NOROOM && esc(roomOf(d)) + (d.room ? '' : ' <span class="faint">(übernommen)</span>') + (floorOf(roomOf(d)) ? ' · ' + esc(floorOf(roomOf(d)).name) : '')) +
    fact('Modell', esc(d.model)) + fact('System', esc(d.os)) + fact('Beschreibung', esc(d.note)) +
    fact('Vernetzung', (d.meta || {}).proto && LK[d.meta.proto] && `<span style="color:${LK[d.meta.proto].col}">${esc(LK[d.meta.proto].label)}</span>${d.parent_id && dev(d.parent_id) ? ' über ' + esc(dev(d.parent_id).name) : ''}`) +
    fact('Rack', rack && `${esc(rack.name)} · HE ${d.rack_u}${d.rack_height > 1 ? '–' + (d.rack_u + d.rack_height - 1) : ''}`) +
    fact('Rack', !rack && shelfOf(d) && `${esc((S.racks.find(r => r.id === shelfOf(d).rack_id) || {}).name)} · auf ${esc(shelfOf(d).name)} (HE ${shelfOf(d).rack_u})`) +
    fact('Offene Ports', (d.ports || []).length ? d.ports.map(p => `<span class="pill">${p}</span>`).join(' ') : '') +
    fact('Quelle', esc({manual: 'manuell', scan: 'Scan', import: 'Import'}[d.source] || d.source)) + '</dl>' + (isNet(d) ? hook.ispSection(d) : '');
  h += updSection(d);
  if (S.role === 'admin' && (d.meta || {}).dockhand && ((d.meta.updates || []).some(u => u.source === 'dockhand' && u.available)))
    h += `<div class="acts" style="margin-top:6px"><button class="btn sm pri" data-act="dhUpdate" data-id="${id}">Über Dockhand aktualisieren</button></div>`;
  const ci = d.integration_id && (S.integrations || []).find(x => x.id === d.integration_id);
  if (!ro() && ci && ci.enabled && /^(1|true|on|yes)$/i.test(String((ci.config || {}).control || '')) && ((ci.kind === 'docker' && /^ctr\//.test(d.ext_id || '')) || (ci.kind === 'proxmox' && /^guest\//.test(d.ext_id || ''))))
    h += `<h3>Steuern</h3><div class="acts" style="margin-top:0">${d.status === 'online' ? `<button class="btn" data-act="ctl" data-id="${d.id}" data-a="restart">Neu starten</button><button class="btn" data-act="ctl" data-id="${d.id}" data-a="stop">${ci.kind === 'proxmox' ? 'Herunterfahren' : 'Stoppen'}</button>` : `<button class="btn" data-act="ctl" data-id="${d.id}" data-a="start">Starten</button>`}</div>`;
  const mu = (d.meta || {}).maint_until > Date.now() / 1000 ? d.meta.maint_until : 0, mpar = !mu && par && (par.meta || {}).maint_until > Date.now() / 1000 ? par : null;
  if (!PASSIVE.has(d.type) && d.type !== 'group' && (!ro() || mu || mpar)) h += `<h3>Wartung</h3><div class="rowl" style="flex-wrap:wrap;gap:6px">` +
    (mu ? `<b class="lv warn">in Wartung bis ${stamp(mu)}</b><span class="muted" style="font-size:12.5px">keine Nachrichten für dieses Gerät und was darauf läuft</span>`
      : mpar ? `<span class="lv warn">in Wartung über ${esc(mpar.name)} bis ${stamp(mpar.meta.maint_until)}</span>` : '<span class="muted" style="font-size:12.5px">Während der Wartung gehen keine Nachrichten raus.</span>') +
    (ro() ? '' : `<span style="margin-left:auto;display:flex;gap:6px">${mu ? `<button class="btn sm" data-act="maint" data-id="${id}" data-h="0">Beenden</button>` : [1, 4, 24].map(n => `<button class="btn sm" data-act="maint" data-id="${id}" data-h="${n}">${n} Std.</button>`).join('')}</span>`) + '</div>';
  const rp = (d.meta || {}).report, th = thOf(d);
  if (rp) h += `<h3 class="mxh">Zustand <span class="muted" style="font-weight:400;text-transform:none;letter-spacing:0">laut Melder, ${ago(rp.received)}</span>${ro() ? '' : `<span class="seg"><button class="btn sm" data-act="thEdit" data-id="${id}">Schwellwerte${(d.meta || {}).thresholds ? ' ●' : ''}</button></span>`}</h3>` +
    `<div class="rowl"><span>Updates</span><b style="margin-left:auto" class="lv ${rp.security ? 'bad' : rp.updates ? 'warn' : 'ok'}">${rp.updates == null ? 'unbekannt' : rp.updates ? rp.updates + (rp.security ? ` (${rp.security} Sicherheit)` : '') : 'aktuell'}</b></div>` +
    (rp.reboot ? '<div class="rowl"><span>Neustart</span><b style="margin-left:auto" class="lv warn">steht aus</b></div>' : '') +
    (rp.disks || []).map(k => `<div class="rowl"><span class="mono">${esc(k.mount)}</span><span style="margin-left:auto" class="lv ${thLvl(k.used_pct, th.disk_warn, th.disk_bad)}">${k.used_pct} % von ${k.size_gb} GB</span></div>`).join('') +
    (rp.procs || []).map(x => `<div class="rowl"><span>${x.kind === 'unit' ? 'Dienst' : 'Prozess'} <span class="mono">${esc(x.name)}</span></span><b style="margin-left:auto" class="lv ${x.ok === false ? 'bad' : x.ok ? 'ok' : ''}">${x.ok === false ? 'läuft nicht' : x.ok ? 'läuft' : 'unbekannt'}</b></div>`).join('') +
    (rp.logs || []).filter(x => Date.now() / 1000 - (x.at || 0) < 86400).map(x => `<div class="rowl" style="flex-wrap:wrap"><span>Log „${esc(x.name)}“</span><span style="margin-left:auto" class="lv warn">${x.count} Treffer, zuletzt ${ago(x.at)}</span>${x.last ? `<span class="faint mono" style="flex-basis:100%;font-size:11.5px;overflow-wrap:anywhere">${esc(x.last)}</span>` : ''}</div>`).join('') +
    ((rp.failed_units || []).length ? `<div class="rowl"><span>Fehlgeschlagene Dienste</span><span style="margin-left:auto" class="lv bad">${esc(rp.failed_units.join(', '))}</span></div>` : '') +
    (((rp.health || {}).pools || []).map(p => `<div class="rowl"><span>${p.kind === 'zfs' ? 'ZFS-Pool' : 'RAID'} <span class="mono">${esc(p.name)}</span></span><b style="margin-left:auto" class="lv ${p.state === 'ONLINE' ? 'ok' : 'bad'}">${p.state === 'ONLINE' ? 'in Ordnung' : esc(p.state.toLowerCase())}</b></div>`).join('')) +
    (((rp.health || {}).smart || []).map(x => { const bad = x.ok === false, warn = (x.realloc || 0) + (x.pending || 0) + (x.media || 0) > 0 || !!thLvl(x.wear || 0, th.wear_warn) || !!thLvl(x.temp || 0, th.dtemp_warn, th.dtemp_bad);
      return `<div class="rowl" style="flex-wrap:wrap"><span>Platte <span class="mono">${esc(x.dev)}</span></span><span class="muted" style="font-size:12px">${esc(x.model || '')}</span>` +
        `<span style="margin-left:auto" class="lv ${bad ? 'bad' : warn ? 'warn' : 'ok'}">${[x.temp != null ? x.temp + ' °C' : '', x.wear != null ? x.wear + ' % verbraucht' : '', (x.realloc || 0) + (x.pending || 0) + (x.media || 0) > 0 ? ((x.realloc || 0) + (x.pending || 0) + (x.media || 0)) + ' defekte Sektoren' : '', bad ? 'SMART-Fehler' : x.ok === true ? 'SMART in Ordnung' : ''].filter(Boolean).join(' · ')}</span></div>`; }).join('')) +
    ((rp.health || {}).temp != null ? `<div class="rowl"><span>Temperatur</span><span style="margin-left:auto" class="lv ${thLvl(rp.health.temp, th.temp_warn, th.temp_bad)}">${rp.health.temp} °C</span></div>` : '') +
    `<div class="rowl"><span class="muted">${esc([rp.os, rp.kernel].filter(Boolean).join(' · '))}</span></div>`;
  const hw = (d.meta || {}).inventory;
  if (hw) h += '<h3>Inventar <span class="muted" style="font-weight:400;text-transform:none;letter-spacing:0">laut Melder</span></h3><dl class="facts">' +
    fact('Gerät', esc([hw.vendor, hw.model].filter(Boolean).join(' ')) + (hw.virt ? ` <span class="pill">virtuell: ${esc(hw.virt)}</span>` : '')) +
    fact('Seriennummer', hw.serial && !/^(0|none|not specified|to be filled|default string|system serial)/i.test(hw.serial) ? `<span class="mono">${esc(hw.serial)}</span>` : '') +
    fact('Mainboard', esc(hw.board || '')) + fact('BIOS', esc(hw.bios || '')) +
    fact('Prozessor', esc(hw.cpu || '') + (hw.cores ? ` <span class="muted">· ${hw.cores} Kerne</span>` : '')) +
    fact('Arbeitsspeicher', hw.ram_mb ? (hw.ram_mb >= 1024 ? (hw.ram_mb / 1024).toFixed(hw.ram_mb % 1024 > 100 ? 1 : 0).replace('.', ',') + ' GB' : hw.ram_mb + ' MB') : '') + '</dl>' +
    (hw.disks || []).map(k => `<div class="rowl" style="flex-wrap:wrap"><span class="mono">${esc(k.name)}</span><span>${esc(k.model || (k.rota ? 'Festplatte' : 'SSD'))}</span><span class="muted" style="margin-left:auto;font-size:12px">${k.size_gb ? k.size_gb + ' GB · ' : ''}${k.rota ? 'HDD' : 'SSD'}${k.serial ? ' · <span class="mono">' + esc(k.serial) + '</span>' : ''}</span></div>`).join('') +
    (hw.nics || []).map(k => `<div class="rowl"><span class="mono">${esc(k.name)}</span><span class="mono muted" style="font-size:12px">${esc(k.mac || '')}</span><span class="muted" style="margin-left:auto;font-size:12px">${k.speed ? (k.speed >= 1000 ? k.speed / 1000 + ' Gbit/s' : k.speed + ' Mbit/s') : ''}</span></div>`).join('');
  if (rp || (d.meta || {}).ifstat) h += `<h3 class="mxh">Verlauf<span class="seg">${[['24h', '24 Std.'], ['7d', '7 Tage'], ['30d', '30 Tage'], ['1y', '1 Jahr']].map(([k, l]) => `<button class="btn sm${(ui.mxRange || '24h') === k ? ' on' : ''}" data-act="mxRange" data-r="${k}" aria-pressed="${(ui.mxRange || '24h') === k}">${l}</button>`).join('')}</span></h3><div id="mx">${mxHtml(id)}</div>`;
  if ((S.settings || {}).syslog_enabled === '1' && !PASSIVE.has(d.type) && d.type !== 'group' && (d.ip || addrsOf(d).length))
    h += `<h3>Syslog</h3><div class="acts" style="margin-top:0"><button class="btn sm" data-act="syslogOpen" data-id="${id}">Meldungen dieses Geräts</button></div>`;
  h += `<h3>Notizen</h3>` + ((d.memo || '').trim() ? `<div class="memo">${esc(d.memo.trim())}</div>` : '<span class="muted" style="font-size:13px">keine</span>') +
    `<div class="acts"><button class="btn sm" data-act="editMemo" data-id="${id}">${(d.memo || '').trim() ? 'Bearbeiten' : 'Notiz schreiben'}</button>` +
    ((d.memo || '').trim() ? `<button class="btn sm" data-act="memoToggle" data-id="${id}" aria-pressed="${d.memo_show ? 'true' : 'false'}">${d.memo_show ? 'Auf der Karte ausblenden' : 'Auf der Karte einblenden'}</button>` : '') + '</div>';
  if (addrsOf(d).length) {
    const sub = t => `<span class="faint" style="flex-basis:100%;font-size:12px;padding-left:17px">${t}</span>`;
    h += `<h3>Adressen (${addrsOf(d).length + 1})</h3><div class="rowl" style="flex-wrap:wrap"><span class="dot ${m.up0 === true ? 'online' : m.up0 === false ? 'offline' : d.status}"></span>` +
      `<span class="mono">${esc(d.ip || '–')}</span>${m.primary_label ? `<b>${esc(m.primary_label)}</b>` : ''}<span style="margin-left:auto;display:flex;gap:4px;align-items:center"><span class="pill" style="color:var(--text)">Hauptadresse</span>` +
      `<button class="btn sm" data-act="editPrimary" data-id="${id}" aria-label="Bezeichnung und Notiz der Hauptadresse bearbeiten">✎</button></span>` +
      (d.mac ? sub(`<span class="mono">${esc(d.mac)}</span>${d.vendor ? ' · ' + esc(d.vendor) : ''}`) : '') + (m.primary_note ? sub(esc(m.primary_note)) : '') + '</div>' +
      addrsOf(d).map((a, n) => { const av = vlan(a.vlan_id);
        return `<div class="rowl" style="flex-wrap:wrap"><span class="dot ${a.up === true ? 'online' : a.up === false ? 'offline' : ''}"></span><span class="mono">${esc(a.ip || '–')}</span>` +
          `${a.label ? `<b>${esc(a.label)}</b>` : ''}${av ? `<span style="color:${esc(av.color)};font-size:12px">${esc(av.vid != null ? vtag(av) : av.name)}</span>` : ''}` +
          `<span style="margin-left:auto;display:flex;gap:4px"><button class="btn sm" data-act="addrPrimary" data-id="${id}" data-idx="${n}" title="Zur Hauptadresse machen">Als Hauptadresse</button>` +
          `<button class="btn sm" data-act="editAddr" data-id="${id}" data-idx="${n}" aria-label="Adresse bearbeiten">✎</button>` +
          `<button class="btn sm" data-act="delAddr" data-id="${id}" data-idx="${n}" aria-label="Adresse entfernen">✕</button></span>` +
          (a.mac ? sub(`<span class="mono">${esc(a.mac)}</span>${a.vendor ? ' · ' + esc(a.vendor) : ''}`) : '') + (a.note ? sub(esc(a.note)) : '') + '</div>'; }).join('');
  }
  if (d.type === 'shelf') h += `<h3>Auf diesem Boden (${onShelf(id).length})</h3>` + (onShelf(id).map(x => `<div class="rowl"><img src="${icon(x)}" width="18" height="18" alt=""><a href="#" data-act="show" data-id="${x.id}">${esc(x.name)}</a>` +
    `<button class="btn sm" style="margin-left:auto" data-act="shelfRemove" data-id="${x.id}" aria-label="Vom Boden nehmen">✕</button></div>`).join('') || '<span class="muted">leer</span>') +
    `<div class="acts"><button class="btn sm pri" data-act="shelfAdd" data-id="${id}">Gerät daraufstellen</button></div>`;
  if (d.type === 'patchpanel') h += ppSection(d);
  if (ssidsOf(id).length) h += `<h3>WLANs (${ssidsOf(id).length})</h3>` + ssidsOf(id).map(w => { const wv = vlan(w.vlan_id);
    return `<div class="rowl"><b class="mono">${esc(w.ssid)}</b>${wv ? `<span style="color:${esc(wv.color)};font-size:12px">${esc(wv.vid != null ? vtag(wv) + ' · ' + wv.name : wv.name)}</span>` : ''}` +
      `<span class="muted" style="margin-left:auto;font-size:12px">${esc([w.band, w.security].filter(Boolean).join(' · '))}</span><button class="btn sm" data-act="editWlan" data-id="${w.id}">✎</button></div>`; }).join('');
  if ((m.hw || []).length + (m.hw_bmc || []).length) h += '<h3>Hardware</h3>' + [...(m.hw || []), ...(m.hw_bmc || [])].map(t => `<div class="tile"><img src="${iconUrl(t.icon || 'glyph-cpu')}" alt=""><div>` +
    `<span class="lab">${esc(t.label)}</span><br><b>${esc(t.value)}</b><small>${esc(t.sub)}</small></div></div>`).join('');
  if ((m.pools || []).length) h += '<h3>Storage</h3>' + m.pools.map(p => `<div class="box" style="margin-bottom:6px"><b>${esc(p.name)}</b> <span class="muted">${esc(p.layout)}</span>` +
    `<div class="bar2"><i style="width:${+p.pct || 0}%"></i></div><small class="muted">${esc(p.used)}</small></div>`).join('');
  if ((m.ifaces || []).length) {
    const vbyvid = x => S.vlans.find(vv => String(vv.vid) === String(x));
    h += `<h3>Ports (${m.ifaces.filter(i => i.up).length}/${m.ifaces.length} aktiv)</h3><div class="ports">` +
      m.ifaces.map((i, n) => { const pv = vbyvid(i.pvid); return `<div class="${i.up ? 'up' : ''}${i.neighbor ? ' nb' : ''}" style="${pv ? 'border-color:' + esc(pv.color) : ''}" ` +
        `title="${esc(i.name)}${i.alias ? ' · ' + esc(i.alias) : ''}${i.pvid ? ' · PVID ' + esc(i.pvid) : ''}${i.up ? ' · ' + esc(i.speed) : ''}${i.neighbor ? ' → ' + esc(i.neighbor) : ''}${i.util != null ? ' · ' + String(i.util).replace('.', ',') + ' % ausgelastet' : ''}${i.err ? ' · ' + i.err + ' Fehler' + (i.err_pct != null ? ' (' + String(i.err_pct).replace('.', ',') + ' %)' : '') : ''}${i.poe ? ' · PoE' : ''}${i.admin === false ? ' · abgeschaltet' : ''}">${n + 1}</div>`; }).join('') + '</div>';
    const bps = v => v == null ? '–' : v >= 1e9 ? (v / 1e9).toFixed(2).replace('.', ',') + ' Gbit/s' : v >= 1e6 ? (v / 1e6).toFixed(1).replace('.', ',') + ' Mbit/s' : Math.round(v / 1e3) + ' kbit/s';
    const pp = m.port_problems || [], busy = m.ifaces.filter(i => i.up && (i.in_bps != null || i.out_bps != null)).sort((a, b) => Math.max(b.in_bps || 0, b.out_bps || 0) - Math.max(a.in_bps || 0, a.out_bps || 0));
    if (pp.length) h += pp.map(p => `<div class="rowl"><span class="dot ${p[1] === 'bad' ? 'offline' : 'warn'}"></span><span>${esc(p[2])}</span></div>`).join('');
    if (m.poe) h += `<div class="rowl"><span>PoE</span><span style="margin-left:auto" class="lv ${m.poe.pct >= 90 ? 'warn' : ''}">${m.poe.used_w} von ${m.poe.budget_w} W (${m.poe.pct} %)</span></div>`;
    if (busy.length) h += `<details class="portstat"${busy.length <= 8 ? ' open' : ''}><summary>Durchsatz seit dem letzten Abgleich (${busy.length} Ports)</summary><table class="t"><thead><tr><th>Port</th><th>ein</th><th>aus</th><th>Last</th><th>Fehler</th></tr></thead><tbody>` +
      busy.map(i => `<tr><td class="mono">${esc(i.name)}${i.alias ? `<div class="muted" style="font-size:11.5px">${esc(i.alias)}</div>` : ''}</td><td>${bps(i.in_bps)}</td><td>${bps(i.out_bps)}</td><td class="${(i.util || 0) >= 90 ? 'lv warn' : ''}">${i.util != null ? String(i.util).replace('.', ',') + ' %' : '–'}</td><td class="${(i.wifi ? pp.some(p => p[0] === 'port:err:' + i.name) : i.err) ? 'lv warn' : 'muted'}">${i.err || 0}${i.err_pct != null ? ' (' + String(i.err_pct).replace('.', ',') + ' %)' : ''}</td></tr>`).join('') + '</tbody></table></details>';
    const nb = m.ifaces.filter(i => i.neighbor && i.neighbor !== 'free');
    if (nb.length) h += '<div style="margin-top:8px">' + nb.map(i => `<div class="rowl"><span class="mono">${esc(i.name)}</span><span class="muted">→</span>${esc(i.neighbor)}` +
      `<span class="pill" style="margin-left:auto">${esc(i.speed)}</span></div>`).join('') + '</div>';
  }
  const sug = (m.suggestions || []);
  if (sug.length) h += '<h3>Schnittstellen-Vorschläge</h3>' + sug.map((s, n) => {
    const have = integ.some(i => i.kind === s.connector);
    return `<div class="sug"><b>${esc(s.title)}</b><small>${esc(s.reason)} · liest: ${esc(s.reads)}</small>` +
      (s.connector ? (have ? '<span class="pill" style="color:var(--ok)">eingerichtet</span>' :
        `<button class="btn sm pri" data-act="newInteg" data-kind="${esc(s.connector)}" data-dev="${id}" data-sug="${n}">Einrichten</button>`) :
        '<span class="pill">Hinweis · noch kein Connector</span>') + '</div>';
  }).join('');
  { const cs = S.checks.filter(c => c.device_id === id);
    if (cs.length || (d.ip || d.url)) h += `<h3>Überwachung${cs.length ? ` (${cs.filter(c => c.status === 'up').length}/${cs.length} in Ordnung)` : ''}</h3>` +
      cs.map(c => `<div class="rowl" style="flex-wrap:wrap"><span class="dot ${c.enabled && !isNever(c) ? MONDOT[c.status] : ''}"></span><b>${esc(c.name)}</b>` +
        `<span class="muted" style="font-size:12px">${!c.enabled ? 'pausiert' : isNever(c) ? 'noch nie erreichbar' : c.status === 'down' ? (c.ack ? 'quittiert · aus seit ' : 'ausgefallen seit ') + ago(c.since) : c.status === 'up' ? (c.last_ms != null ? Math.round(c.last_ms) + ' ms' : 'ok') : 'noch kein Ergebnis'}</span>` +
        `<button class="btn sm" style="margin-left:auto" data-act="editCheck" data-id="${c.id}" aria-label="Check bearbeiten">✎</button>` +
        (c.status === 'down' && c.last_error ? `<span class="faint" style="flex-basis:100%;font-size:12px;padding-left:17px">${esc(c.last_error)}${c.ack && c.ack_note ? ' · Notiz: „' + esc(c.ack_note) + '“' : ''}</span>` : '') +
        (c.status === 'down' && c.enabled && c.ever_up && !ro() ? `<span style="flex-basis:100%;padding-left:17px"><button class="btn sm" data-act="${c.ack ? 'unackCheck' : 'ackCheck'}" data-id="${c.id}">${c.ack ? 'Quittung zurücknehmen' : 'Quittieren …'}</button></span>` : '') + '</div>').join('') +
      `<div class="acts"><button class="btn sm" data-act="newCheck" data-dev="${id}">+ Check</button></div>`; }
  if (integ.length) h += '<h3>Anbindungen</h3>' + integ.map(i => `<div class="rowl"><b>${esc(S.kinds[i.kind].label)}</b><span class="muted">${esc(i.last_status || 'noch nicht synchronisiert')}</span>` +
    `<button class="btn sm" style="margin-left:auto" data-act="sync" data-id="${i.id}">Sync</button></div>`).join('');
  const svcs = (S.services || []).filter(x => x.device_id === id);
  const svcOk = !ro() && d.type !== 'group' && !PASSIVE.has(d.type) && (d.url || ['container', 'vm', 'lxc', 'server', 'nas'].includes(d.type));
  if (svcs.length || svcOk) h += '<h3>Dienste</h3>' + svcs.map(x => `<div class="rowl"><img src="${svcIcon(x)}" width="18" height="18" alt="">${x.url ? `<a href="${esc(x.url)}" target="_blank" rel="noopener">${esc(x.name)}</a>` : esc(x.name)}<span class="mono muted" style="margin-left:auto;font-size:12px">${esc(x.host || '')}</span></div>`).join('') +
    (svcOk ? `<div class="acts"><button class="btn sm" data-act="svcFromDev" data-id="${id}">+ Als Dienst anlegen</button></div>` : '');
  if (links.length) h += '<h3>Verbindungen</h3>' + links.map(l => {
    const o = dev(l.a_id === id ? l.b_id : l.a_id), mp = l.a_id === id ? l.a_port : l.b_port, op = l.a_id === id ? l.b_port : l.a_port;
    return `<div class="rowl">${mp ? `<span class="mono">${esc(mp)}</span><span class="muted">→</span>` : ''}<a href="#" data-act="show" data-id="${o ? o.id : 0}">${esc(o ? o.name : '?')}</a>` +
      `${op ? `<span class="mono muted">${esc(op)}</span>` : ''}<span class="pill" style="margin-left:auto${LK[l.kind] && LK[l.kind].col ? ';color:' + LK[l.kind].col : ''}">${lkOf(l).style === 'arrow' ? lkName(l, id) + (l.note ? ' · ' + esc(l.note) : '') : l.kind === 'wlan' ? 'WLAN' + (wlan(l.wlan_id) ? ' · ' + esc(wlan(l.wlan_id).ssid) : '') : l.kind === 'logical' ? 'logisch' : LK[l.kind] && l.kind !== 'cable' ? esc(lkName(l, id)) + (l.note ? ' · ' + esc(l.note) : '') : esc(l.speed) + (l.trunk ? ' · Trunk' : '')}</span>` +
      `<button class="btn sm" data-act="editLink" data-id="${l.id}">✎</button></div>`;
  }).join('');
  if (kids.length) h += `<h3>Enthält (${kids.length})</h3>` + kids.map(k => `<div class="rowl"><span class="dot ${k.status}"></span><a href="#" data-act="show" data-id="${k.id}">${esc(k.name)}</a>` +
    `<span class="muted mono" style="margin-left:auto">${esc(k.ip || '')}</span></div>`).join('');
  const st = keep ? panel.scrollTop : 0;
  openPanel(h, 'device'); panel.scrollTop = st;
  if (rp || (d.meta || {}).ifstat) mxLoad(id);
  document.querySelectorAll('.card').forEach(n => n.classList.toggle('sel', +n.dataset.id === id));
  focusSel();
}

// generisches Formular: fields = [[key,label,type,options]]
function formHtml(title, fields, val, extra = '') {
  const inp = ([k, label, type, opts]) => {
    const v = val[k] ?? '';
    if (type === 'select') return `<label>${label}<select name="${k}">${opts.map(([ov, ol]) => `<option value="${esc(ov)}"${String(ov) === String(v) ? ' selected' : ''}>${esc(ol)}</option>`).join('')}</select></label>`;
    if (type === 'multi') return `<label>${label}<select name="${k}" multiple size="${Math.min(6, Math.max(3, opts.length))}">${opts.map(([ov, ol]) => `<option value="${esc(ov)}"${(v || []).map(String).includes(String(ov)) ? ' selected' : ''}>${esc(ol)}</option>`).join('')}</select></label>`;
    if (type === 'check') return `<label class="chk"><input type="checkbox" name="${k}"${+v ? ' checked' : ''}>${label}</label>`;
    if (type === 'area') return `<label>${label}<textarea name="${k}" rows="2">${esc(v)}</textarea></label>`;
    return `<label>${label}<input name="${k}" type="${type || 'text'}" value="${esc(v)}"${opts ? ` placeholder="${esc(opts)}"` : ''} autocomplete="off"></label>`;
  };
  return `<div class="phead"><h2>${title}</h2>${closeBtn}</div><form class="f">${fields.map(f => Array.isArray(f[0]) ? `<div class="two">${f.map(inp).join('')}</div>` : inp(f)).join('')}` +
    `<div class="acts"><button class="btn pri" type="submit">Speichern</button><button class="btn" type="button" data-act="cancel">Abbrechen</button>${extra}</div></form>`;
}
const BUILTIN_ICONS = ['type-server', 'type-hypervisor', 'type-switch', 'type-router', 'type-firewall', 'type-nas', 'type-ap', 'type-workstation', 'type-client',
  'type-iot', 'type-light', 'type-plug', 'type-sensor', 'type-thermostat', 'type-blind', 'type-lock', 'type-vacuum', 'type-camera', 'type-speaker', 'type-tv', 'type-group', 'type-printer', 'type-vm', 'type-container', 'type-app', 'type-service', 'type-internet', 'type-patchpanel', 'type-shelf', 'type-other',
  'glyph-cpu', 'glyph-ram', 'glyph-ssd', 'glyph-hdd', 'glyph-nic', 'glyph-gpu', 'glyph-shield', 'glyph-antenna'];
function iconHelp(inp) {
  // Hilfe unter dem Icon-Feld: Vorschau, Link zur Icon-Übersicht, eingebaute Symbole zum Antippen
  const box = document.createElement('div');
  box.className = 'iconhelp';
  box.innerHTML = `<div class="ihrow"><img alt="" width="30" height="30"><span>Name aus der <a href="https://dashboardicons.com" target="_blank" rel="noopener">Icon-Übersicht (dashboardicons.com) ↗</a> eintragen (klein, mit Bindestrichen), ` +
    `z. B. <span class="mono">proxmox</span>, <span class="mono">home-assistant</span>, <span class="mono">synology</span>. Leer = Symbol nach Gerätetyp.</span></div>` +
    ((S.icons || []).length ? `<details open><summary>Eigene Icons</summary><div class="ihgrid">${S.icons.map(i => `<button type="button" data-icon="${esc(i.name)}" title="${esc(i.name)}" aria-label="${esc(i.label)}"><img src="${iconUrl(i.name)}" alt="" width="22" height="22"></button>`).join('')}</div></details>` : '') +
    `<div class="ihup"><button type="button" class="btn sm" data-up>Eigenes Icon hochladen</button><input type="file" accept=".svg,.png,.webp,.jpg,.jpeg,image/svg+xml,image/png,image/webp,image/jpeg" hidden></div>` +
    `<details><summary>Eingebaute Symbole</summary><div class="ihgrid">${BUILTIN_ICONS.map(n => `<button type="button" data-icon="${n}" title="${n}" aria-label="${n}"><img src="/api/icon/${n}" alt="" width="22" height="22"></button>`).join('')}</div></details>`;
  inp.closest('label').after(box);
  const img = $('img', box);
  const prev = () => { const v = inp.value.trim().toLowerCase(); img.style.visibility = v ? 'visible' : 'hidden'; if (v) img.src = iconUrl(v); };
  let t; inp.addEventListener('input', () => { clearTimeout(t); t = setTimeout(prev, 400); });
  box.addEventListener('click', e => {
    const b = e.target.closest('[data-icon]'); if (b) { inp.value = b.dataset.icon; prev(); return; }
    if (e.target.closest('[data-up]')) $('input[type=file]', box).click();
  });
  $('input[type=file]', box).addEventListener('change', async e => {
    const f = e.target.files[0]; if (!f) return;
    try { const r = await hook.uploadIcon(f); await load(true); inp.value = r.name; prev(); toast(`Icon „${r.name}“ hochgeladen und gesetzt`); }
    catch (er) { toast(er.message, true); }
    e.target.value = '';
  });
  inp.setAttribute('autocapitalize', 'none'); inp.setAttribute('spellcheck', 'false');
  prev();
}
function openForm(title, fields, val, onSave, extra, keepSel) {
  if (ro()) return;
  ui.navBack = false; ui.ipamBack = null;
  if (!keepSel) ui.sel = null;
  openPanel(formHtml(title, fields, val, extra), 'form');
  if ($('[name=memo]', panel)) $('[name=memo]', panel).rows = 6;
  panel.querySelectorAll('form select').forEach(comboize);
  if ($('[name=icon]', panel)) iconHelp($('[name=icon]', panel));
  if ($('[name=room]', panel)) {   // vorhandene Räume als Vorschlagsliste
    $('[name=room]', panel).setAttribute('list', 'roomlist');
    $('form', panel).insertAdjacentHTML('beforeend', `<datalist id="roomlist">${allRooms().map(r => `<option value="${esc(r)}">`).join('')}</datalist>`);
  }
  $('form', panel).addEventListener('submit', e => {
    e.preventDefault();
    const data = {};
    for (const el of e.target.elements) if (el.name) data[el.name] = el.multiple ? [...el.selectedOptions].map(o => (o.value !== '' && !isNaN(+o.value) ? +o.value : o.value)) : el.type === 'checkbox' ? (el.checked ? 1 : 0) : el.value.trim();
    run(async () => { await onSave(data); if (ui.sel) ui.panelMode = 'device'; else closePanel(); }, 'Gespeichert');
  });
}
const vlanOpts = () => [['', '– keins –'], ...S.vlans.map(v => [v.id, v.vid != null ? `${vtag(v)} · ${v.name}` : v.name])];
const devOpts = (skip) => [['', '– keins –'], ...S.devices.filter(d => d.id !== skip && !['app', 'service'].includes(d.type) && !PASSIVE.has(d.type)).map(d => [d.id, d.name])];
function deviceForm(d) {
  const isNew = !d.id;
  openForm(isNew ? 'Neues Gerät' : esc(d.name), [
    ['name', 'Name'], [['type', 'Typ', 'select', typeOpts(d.type)], ['vlan_id', 'Netzwerk', 'select', vlanOpts()]],
    [['ip', 'IP-Adresse'], ['mac', 'MAC-Adresse']], [['hostname', 'Hostname'], ['url', 'Web-URL']],
    [['model', 'Modell'], ['os', 'System']], ['room', 'Raum', 'text', 'z. B. Wohnzimmer, Keller'], ['icon', 'Icon'],
    [['parent_id', 'Läuft auf / gehört zu', 'select', devOpts(d.id)], ['proto', 'Vernetzung (Smarthome)', 'select', [['', '– keine Angabe –'], ...Object.entries(LK).filter(([, v]) => v.home).map(([k, v]) => [k, v.label])]]],
    ['note', 'Kurzbeschreibung (eine Zeile auf der Karte)'],
    ['memo', 'Notizen', 'area'], ['memo_show', 'Notizen auf der Karte anzeigen', 'check'],
    [['rack_id', 'Rack', 'select', [['', '– keins –'], ...S.racks.map(r => [r.id, r.name])]], ['rack_u', 'unterste HE', 'number']],
    ['rack_height', 'Höhe in HE', 'number'],
  ], {...d, proto: (d.meta || {}).proto || ''}, async data => {
    if (!data.name) throw new Error('Name fehlt');
    if (data.rack_id && !data.rack_u) data.rack_u = 1;
    data.meta = {proto: data.proto || null}; delete data.proto;
    if (isNew) { const r = await api('POST', '/api/devices', data); ui.sel = r.id; } else { await api('PUT', '/api/devices/' + d.id, data); ui.sel = d.id; }
  }, '', true);
}
function linkForm(l) {
  const isNew = !l.id;
  openForm(isNew ? 'Neue Verbindung' : 'Verbindung', [
    [['a_id', 'Von (bei API: fragt ab)', 'select', devOpts().slice(1)], ['a_port', 'Port']], [['b_id', 'Nach (bei API: wird abgefragt)', 'select', devOpts().slice(1)], ['b_port', 'Port']],
    [['speed', 'Geschwindigkeit', 'select', Object.keys(SPEED_W).map(s => [s, s])], ['kind', 'Art', 'select', KINDS]],
    ['wlan_id', 'WLAN / SSID (nur bei Art „WLAN“)', 'select', [['', '– keins –'], ...S.wlans.map(w => [w.id, w.ssid])]],
    ['vlan_id', 'Access-VLAN', 'select', vlanOpts()], ['trunk', 'Trunk (mehrere getaggte VLANs)', 'check'], ['note', 'Notiz'],
  ], {kind: 'cable', ...l}, async data => {
    const k = lkOf(data);
    if (k.style !== 'line') { data.trunk = 0; if (data.kind !== 'logical') data.vlan_id = null; }
    if (data.kind !== 'wlan') data.wlan_id = null;
    if (isNew) await api('POST', '/api/links', data); else await api('PUT', '/api/links/' + l.id, data);
  }, isNew ? '' : `<button class="btn bad" type="button" data-act="delLink" data-id="${l.id}">Löschen</button>`, true);
  const f = $('form', panel), lab = n => { const x = $(`[name=${n}]`, f); return x && x.closest('label'); };
  const NOTE = {api: 'Protokoll, z. B. REST :8006, SNMP', mqtt: 'Topic oder Broker, z. B. zigbee2mqtt/#', zigbee: 'z. B. Kanal 15, Router/Endgerät', zwave: 'z. B. Node-ID',
    thread: 'z. B. Border Router, Netzwerkname', wan: 'z. B. Modem/ONT, Leitungs-ID, PPPoE', matter: 'z. B. Fabric, über Thread/WLAN', ble: 'z. B. Proxy, Reichweite', ir: 'z. B. Fernbedienungscode', usb: 'z. B. /dev/ttyUSB0', bus: 'z. B. Adresse, Baudrate'};
  const sync = () => {
    const kind = $('[name=kind]', f).value, k = LK[kind] || LK.cable, wire = k.style === 'line';
    for (const n of ['speed', 'trunk']) { const x = lab(n); if (x) x.hidden = !wire; }
    if (lab('vlan_id')) lab('vlan_id').hidden = !wire && kind !== 'logical';
    if (lab('wlan_id')) lab('wlan_id').hidden = kind !== 'wlan';
    for (const n of ['a_port', 'b_port']) { const x = lab(n); if (x) x.hidden = !(wire || k.style === 'bus' || kind === 'api'); }
    const a = lab('a_id'), b = lab('b_id');
    if (a) a.firstChild.textContent = k.style === 'arrow' ? (kind === 'mqtt' ? 'Von (sendet/abonniert)' : 'Von (fragt ab)') : k.home && k.style === 'radio' ? 'Von (Gerät)' : 'Von';
    if (b) b.firstChild.textContent = k.style === 'arrow' ? (kind === 'mqtt' ? 'Nach (Broker)' : 'Nach (wird abgefragt)') : k.home && k.style === 'radio' ? 'Nach (Bridge, Hub, Koordinator)' : 'Nach';
    const nt = $('[name=note]', f); if (nt) nt.placeholder = NOTE[kind] || '';
  };
  $('[name=kind]', f).addEventListener('change', sync); sync();
}
function showLink(id) { const l = S.links.find(x => x.id === id); if (l) linkForm(l); }
function showBundle(ids) {
  const ls = ids.map(i => S.links.find(x => x.id === i)).filter(Boolean); if (!ls.length) return;
  const nm = id => { const c = ui.cards.get(id); return c ? c.room || (c.d && c.d.name) || '' : ''; }, A = topOf(ls[0].a_id), B = topOf(ls[0].b_id);
  const side = (l, top) => topOf(l.a_id) === top ? [l.a_id, l.a_port] : [l.b_id, l.b_port], ta = topOf(ls[0].a_id), tb = topOf(ls[0].b_id);
  const rows = ls.map(l => { const [x, xp] = side(l, ta), [y, yp] = topOf(l.a_id) === ta ? [l.b_id, l.b_port] : [l.a_id, l.a_port]; return {l, x: dev(x), xp, y: dev(y), yp}; })
    .sort((p, q) => (p.x ? p.x.name : '').localeCompare(q.x ? q.x.name : '', 'de'));
  const cell = (d, port) => `<a href="#" data-act="show" data-id="${d ? d.id : 0}">${esc(d ? d.name : '?')}</a>${port ? ` <span class="mono muted">${esc(port)}</span>` : ''}`;
  ui.sel = null;
  openPanel(`${closeBtn}<h2>${ls.length} Verbindungen</h2><p class="muted">${esc(bundleKind(ls[0]))} zwischen ${esc(nm(A))} und ${esc(nm(B))}. In der Karte sind sie zu einer Linie zusammengefasst.</p>` +
    rows.map(r => `<div class="rowl"><span class="dot ${r.x ? r.x.status : ''}"></span>${cell(r.x, r.xp)}<span class="muted">↔</span>${cell(r.y, r.yp)}` +
      (ro() ? '' : `<button class="btn sm" style="margin-left:auto" data-act="editLink" data-id="${r.l.id}" aria-label="Verbindung bearbeiten">✎</button>`) + '</div>').join('') +
    '<div class="acts"><button class="btn" data-act="bundle">Alle einzeln zeichnen</button></div>', 'bundle');
  focusSel();
}

Object.assign(hook, {closePanel, ppRefs, showBundle, showDevice, showLink, showRoom});

export {thForm, thLvl, thOf, closeBtn, closePanel, devOpts, deviceForm, linkForm, openForm, openPanel, ppMap, ppN, ppSave, ppTitle, ppUsed, showDevice, showFloors, showLink, showRoom, vlanOpts};
