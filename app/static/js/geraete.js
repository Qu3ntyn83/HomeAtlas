// HomeAtlas – Geräteliste: alle Geräte mit Zustand, gruppiert nach Typ, Bereich, Raum oder Tag; Tags und Sammelaktionen
import {hook, ui} from './zustand.js';
import {$, AREA_LABEL, PASSIVE, S, STATUS, TYPEDEF, TYPES, addrsOf, allRooms, api, dev, esc, icon, load, main, match, ro, run, searchBox, stamp, toast, typeOpts} from './kern.js';
import {closeBtn, openPanel} from './panel.js';

let DL = null, dlGen = 0;
ui.devGuests = false; ui.devGroup = 'type'; ui.devQ = ''; ui.devFilter = 'all'; ui.devTag = ''; ui.devSel = new Set(); ui.devClosed = new Set();
const GROUPS = [['type', 'Typ'], ['area', 'Bereich'], ['room', 'Raum'], ['tag', 'Tag'], ['none', 'ohne']];
const FILTERS = [['all', 'alle'], ['problem', 'mit Problemen'], ['updates', 'mit Updates'], ['maint', 'in Wartung']];

// Farbe eines Tags: aus dem Namen errechnet, damit derselbe Tag überall gleich aussieht und nichts eingestellt werden muss
function tagHue(t) { let h = 0; for (const c of t.toLowerCase()) h = (h * 31 + c.charCodeAt(0)) % 360; return h; }
const tagChip = (t, act) => `<${act ? 'button type="button" data-act="' + act + '" data-tag="' + esc(t) + '"' : 'span'} class="tag" style="--h:${tagHue(t)}">${esc(t)}</${act ? 'button' : 'span'}>`;
const tagsOf = d => ((d.meta || {}).tags || []);
// Bereich eines Geräts: der eigene, sonst der aus dem Typ
const areaOf = d => (d.meta || {}).area_own || AREA_LABEL[(TYPEDEF[d.type] || {}).area] || AREA_LABEL.other;
const listed = d => d.type !== 'group' && d.status !== 'pending';

function groupKeys(d) {
  if (ui.devGroup === 'type') return [TYPES[d.type] || d.type];
  if (ui.devGroup === 'area') return [areaOf(d)];
  if (ui.devGroup === 'room') return [d.room || 'ohne Raum'];
  if (ui.devGroup === 'tag') return tagsOf(d).length ? tagsOf(d) : ['ohne Tag'];
  return ['Alle Geräte'];
}

function stateHtml(d, r) {
  if (!r) return '';
  const out = [];
  if (r.maint) out.push(`<span class="st maint" title="keine Nachrichten bis ${stamp(r.maint)}">in Wartung</span>`);
  if (r.down.length) out.push(`<span class="st bad" title="${esc(r.down.join(', '))}">${r.down.length === 1 ? esc(r.down[0]) + ' ausgefallen' : r.down.length + ' Checks ausgefallen'}</span>`);
  // Updates und Neustart stehen schon im Knopf zum Patchstand: hier nicht doppelt
  const probs = r.problems.filter(p => !/^(security|updates|reboot)$/.test(p.key));
  if (r.unreachable) out.push('<span class="st warn" title="Beim letzten Scan nicht erreichbar. Es gibt weder Check noch Melder.">nicht erreichbar</span>');
  probs.slice(0, 2).forEach(p => out.push(`<span class="st ${p.level}">${esc(p.text.length > 46 ? p.text.slice(0, 44) + '…' : p.text)}</span>`));
  if (probs.length > 2) out.push(`<span class="st warn" title="${esc(probs.slice(2).map(p => p.text).join(' · '))}">+${probs.length - 2}</span>`);
  if (r.job) out.push(`<span class="st">Auftrag ${r.job === 'pending' ? 'wartet' : 'läuft'}</span>`);
  if (!out.length && !(r.patch && (r.updates || r.reboot))) out.push(r.checks || r.patch ? '<span class="st ok">in Ordnung</span>' : PASSIVE.has(d.type) || d.type === 'internet' ? '' : '<span class="st none" title="Kein Check und kein Melder: HomeAtlas weiß nichts über den Zustand dieses Geräts.">nicht überwacht</span>');
  return out.join('');
}
function patchHtml(d, r) {
  if (!r || !r.patch) return '';
  const bits = [];
  if (r.updates) bits.push(`${r.updates} ${r.updates === 1 ? 'Update' : 'Updates'}${r.security ? ` · ${r.security} Sicherheit` : ''}`);
  if (r.reboot) bits.push('Neustart steht aus');
  return `<button type="button" class="st link ${r.security ? 'bad' : bits.length ? 'warn' : 'ok'}" data-act="devPatch" data-id="${d.id}" title="Patchstand dieses Geräts öffnen">${bits.length ? bits.join(' · ') : 'aktuell'}</button>`;
}

async function renderDevices(keep) {
  const gen = ++dlGen;
  if (!keep || !DL) main.innerHTML = '<div class="page"><h2>Geräte</h2><p class="muted">Lade …</p></div>';
  try { DL = await api('GET', '/api/devlist'); } catch (e) { if (ui.view === 'devices') main.innerHTML = `<div class="page"><h2>Geräte</h2><p class="muted">${esc(e.message)}</p></div>`; return; }
  if (ui.devGuests) { try { GUESTS = (await api('GET', '/api/guests')).guests; } catch (e) { GUESTS = []; } }
  if (ui.view !== 'devices' || gen !== dlGen) return;
  draw();
}

// ------------------------------------------------------------ Gäste: Geräte, die nicht zum Haushalt gehören
let GUESTS = [];
function drawGuests() {
  const edit = !ro(), ago = t => { if (!t) return 'nie gesehen'; const s = Date.now() / 1000 - t; return s < 5400 ? 'vor ' + Math.max(1, Math.round(s / 60)) + ' min' : s < 172800 ? 'vor ' + Math.round(s / 3600) + ' h' : 'vor ' + Math.round(s / 86400) + ' Tagen'; };
  const top = main.scrollTop;
  main.innerHTML = `<div class="page devpage"><div class="bar"><h2>Gäste</h2><button class="btn" data-act="devGuests">Zurück zu den Geräten</button></div>` +
    `<p class="muted" style="max-width:70ch;margin-top:0">Geräte, die nicht zum Haushalt gehören: Besuch, Nachbarn im Gäste-WLAN, das Handy des Handwerkers. HomeAtlas kennt sie weiter und erkennt sie über die MAC-Adresse wieder, zeigt sie aber nirgends an, überwacht sie nicht und meldet nichts zu ihnen. Handys mit wechselnder MAC-Adresse tauchen bei jedem neuen WLAN als neuer Fund auf; das lässt sich nur am Handy abstellen.</p>` +
    (GUESTS.length ? `<section class="dvgroup"><div class="dvlist">${GUESTS.map(g => `<div class="dvr guest" data-id="${g.id}"><span class="dot ${g.status === 'online' ? 'online' : ''}"></span>` +
      `<span class="dvn"><span><b>${esc(g.name)}</b><small>${esc([TYPES[g.type] || g.type, g.vendor].filter(Boolean).join(' · '))}</small></span></span>` +
      `<span class="dvi mono">${esc(g.ip || '')}</span><span class="dvi mono">${esc(g.mac || '')}</span><span class="dvt">${esc(g.ssid ? 'WLAN ' + g.ssid : g.hostname || '')}</span>` +
      `<span class="dvt">zuletzt ${ago(g.last_seen)}${g.since ? ' · Gast seit ' + new Date(g.since * 1000).toLocaleDateString('de-DE') : ''}</span>` +
      (edit ? `<span class="dvs" style="justify-content:flex-end"><button class="btn sm" data-act="guestBack" data-id="${g.id}">Zurückholen</button><button class="btn sm bad" data-act="guestDel" data-id="${g.id}" data-name="${esc(g.name)}">Löschen</button></span>` : '') + '</div>').join('')}</div></section>`
      : '<div class="empty">Keine Gäste. In der Geräteliste Geräte ankreuzen und „Als Gast“ wählen, oder unter Funde „Gast“.</div>') + '</div>';
  main.scrollTop = top;
}

function draw() {
  if (ui.devGuests) return drawGuests();
  const by = Object.fromEntries(DL.rows.map(r => [r.id, r])), all = S.devices.filter(listed);
  for (const id of [...ui.devSel]) if (!dev(id)) ui.devSel.delete(id);
  const pass = d => { const r = by[d.id] || {};
    if (ui.devTag && !tagsOf(d).some(t => t.toLowerCase() === ui.devTag.toLowerCase())) return false;
    if (ui.devFilter === 'problem' && !(r.level === 'bad' || r.level === 'warn')) return false;
    if (ui.devFilter === 'updates' && !(r.updates || r.reboot)) return false;
    if (ui.devFilter === 'maint' && !r.maint) return false;
    return match(ui.devQ, d.name, d.ip, d.hostname, d.mac, d.model, d.os, d.room, d.note, TYPES[d.type], areaOf(d), tagsOf(d).join(' '), addrsOf(d).map(a => a.ip).join(' '),
      (r.problems || []).map(p => p.text).join(' '), (r.down || []).join(' '), STATUS[d.status]); };
  const shown = all.filter(pass), groups = {};
  for (const d of shown) for (const k of groupKeys(d)) (groups[k] = groups[k] || []).push(d);
  const rank = d => ({bad: 0, warn: 1}[(by[d.id] || {}).level] ?? 2);
  const names = Object.keys(groups).sort((a, b) => (/^ohne /.test(a) - /^ohne /.test(b)) || a.localeCompare(b, 'de', {numeric: true}));
  const bad = all.filter(d => (by[d.id] || {}).level === 'bad').length, warn = all.filter(d => (by[d.id] || {}).level === 'warn').length;
  const edit = !ro(), sel = ui.devSel;
  const row = d => { const r = by[d.id], par = d.parent_id && dev(d.parent_id), lvl = (r || {}).level;
    return `<div class="dvr${sel.has(d.id) ? ' sel' : ''}" data-id="${d.id}">` +
      (edit ? `<label class="dvc"><input type="checkbox" data-dvsel="${d.id}"${sel.has(d.id) ? ' checked' : ''} aria-label="${esc(d.name)} auswählen"></label>` : '') +
      `<span class="dot ${lvl === 'bad' ? 'offline' : lvl === 'warn' ? 'warn' : d.status === 'online' || (r && (r.checks || r.patch)) ? 'online' : ''}" title="${lvl === 'bad' ? 'dringend' : lvl === 'warn' ? 'Hinweis' : 'in Ordnung'}"></span>` +
      `<a href="#" class="dvn" data-act="show" data-id="${d.id}"><img src="${icon(d)}" alt="" width="18" height="18"><span><b>${esc(d.name)}</b>${par && par.type !== 'group' ? `<small>auf ${esc(par.name)}</small>` : ''}</span></a>` +
      `<span class="dvt">${ui.devGroup === 'type' ? esc(areaOf(d)) : esc(TYPES[d.type] || d.type)}</span>` +
      `<span class="dvi mono">${esc(d.ip || '')}</span><span class="dvo">${ui.devGroup === 'room' ? '' : esc(d.room || '')}</span>` +
      `<span class="dvg">${tagsOf(d).map(t => tagChip(t, 'devTag')).join('')}${edit ? `<button type="button" class="tagadd" data-act="devTags" data-id="${d.id}" title="Tags bearbeiten" aria-label="Tags von ${esc(d.name)} bearbeiten">+</button>` : ''}</span>` +
      `<span class="dvs">${stateHtml(d, r)}${patchHtml(d, r)}</span>` +
      (edit ? `<button type="button" class="btn sm dve" data-act="editDevice" data-id="${d.id}" title="Bearbeiten" aria-label="${esc(d.name)} bearbeiten">✎</button>` : '') + '</div>'; };
  let h = `<div class="page devpage${edit ? '' : ' ro'}"><div class="bar"><h2>Geräte</h2>${edit ? '<button class="btn pri" data-act="addDevice">+ Gerät</button>' : ''}` +
    searchBox('devq', ui.devQ, 'Suchen: Name, IP, Tag, Problem …') + '</div>' +
    `<div class="dvbar"><span class="muted">Gruppieren nach</span><span class="seg">${GROUPS.map(([k, l]) => `<button class="btn sm${ui.devGroup === k ? ' on' : ''}" data-act="devGroup" data-g="${k}" aria-pressed="${ui.devGroup === k}">${l}</button>`).join('')}</span>` +
    `<span class="muted" style="margin-left:10px">Zeigen</span><span class="seg">${FILTERS.map(([k, l]) => `<button class="btn sm${ui.devFilter === k ? ' on' : ''}" data-act="devFilter" data-f="${k}" aria-pressed="${ui.devFilter === k}">${l}</button>`).join('')}</span></div>` +
    (DL.tags.length ? `<div class="dvtags"><span class="muted">Tags</span>${DL.tags.map(t => `<button type="button" class="tag${ui.devTag.toLowerCase() === t.name.toLowerCase() ? ' on' : ''}" style="--h:${tagHue(t.name)}" data-act="devTag" data-tag="${esc(t.name)}" aria-pressed="${ui.devTag.toLowerCase() === t.name.toLowerCase()}">${esc(t.name)} <small>${t.count}</small></button>`).join('')}` +
      `${ui.devTag ? '<button type="button" class="btn sm" data-act="devTag" data-tag="">Filter aufheben</button>' : ''}</div>` : '') +
    `<p class="muted dvsum">${shown.length === all.length ? all.length + ' Geräte' : shown.length + ' von ' + all.length + ' Geräten'}${bad ? ` · <b class="lv bad">${bad} dringend</b>` : ''}${warn ? ` · <span class="lv warn">${warn} mit Hinweis</span>` : ''}${S.guests ? ` · <a href="#" data-act="devGuests">${S.guests} ${S.guests === 1 ? 'Gast' : 'Gäste'} ausgeblendet</a>` : ''}</p>`;
  if (edit && sel.size) h += `<div class="dvbulk" role="region" aria-label="Sammelaktionen"><b>${sel.size} gewählt</b>` +
    `<button class="btn sm" data-act="devBulk" data-what="tags">Tags</button><button class="btn sm" data-act="devBulk" data-what="type">Typ</button>` +
    `<button class="btn sm" data-act="devBulk" data-what="area">Bereich</button><button class="btn sm" data-act="devBulk" data-what="room">Raum</button>` +
    `<button class="btn sm" data-act="devBulk" data-what="maint">Wartung</button><button class="btn sm" data-act="devBulk" data-what="guest">Als Gast</button><button class="btn sm bad" data-act="devBulk" data-what="delete">Löschen</button>` +
    `<button class="btn sm" data-act="devSelNone" style="margin-left:auto">Auswahl aufheben</button></div>`;
  if (!shown.length) h += `<div class="empty">${all.length ? 'Kein Gerät passt zu Suche und Filter.' : 'Noch keine Geräte. Lege eines an oder starte unter Funde einen Netzwerk-Scan.'}</div>`;
  for (const g of names) {
    const ds = groups[g].slice().sort((a, b) => rank(a) - rank(b) || a.name.localeCompare(b.name, 'de', {numeric: true})), closed = ui.devClosed.has(ui.devGroup + '|' + g);
    const gb = ds.filter(d => (by[d.id] || {}).level === 'bad').length, gw = ds.filter(d => (by[d.id] || {}).level === 'warn').length, allSel = ds.every(d => sel.has(d.id));
    h += `<section class="dvgroup"><div class="dvgh">` + (edit ? `<input type="checkbox" data-dvgrp="${esc(g)}"${allSel ? ' checked' : ''} aria-label="Alle in ${esc(g)} auswählen">` : '') +
      `<button type="button" class="dvgt" data-act="devFold" data-g="${esc(g)}" aria-expanded="${!closed}"><span class="car">${closed ? '▸' : '▾'}</span>${ui.devGroup === 'tag' && !/^ohne /.test(g) ? tagChip(g) : `<b>${esc(g)}</b>`}<span class="muted">${ds.length}</span>` +
      `${gb ? `<span class="st bad">${gb} dringend</span>` : ''}${gw ? `<span class="st warn">${gw} Hinweis</span>` : ''}</button></div>` +
      (closed ? '' : `<div class="dvlist">${ds.map(row).join('')}</div>`) + '</section>';
  }
  const top = main.scrollTop, focus = document.activeElement && document.activeElement.id === 'devq', pos = focus ? document.activeElement.selectionStart : 0;
  main.innerHTML = h + '</div>'; main.scrollTop = top;
  const q = $('#devq'); q.addEventListener('input', () => { ui.devQ = q.value; draw(); });
  if (focus) { q.focus(); q.setSelectionRange(pos, pos); }
  main.querySelectorAll('[data-dvsel]').forEach(c => c.addEventListener('change', () => { c.checked ? sel.add(+c.dataset.dvsel) : sel.delete(+c.dataset.dvsel); draw(); }));
  main.querySelectorAll('[data-dvgrp]').forEach(c => c.addEventListener('change', () => { for (const d of groups[c.dataset.dvgrp] || []) c.checked ? sel.add(d.id) : sel.delete(d.id); draw(); }));
}

// ------------------------------------------------------------ Tags eines Geräts und Sammelaktionen
function tagList() { return `<datalist id="taglist">${((DL || {}).tags || []).map(t => `<option value="${esc(t.name)}">`).join('')}</datalist>`; }
async function save(body, msg) {
  await api('POST', '/api/devlist/bulk', body); toast(msg); hook.closePanel(); await load(true);
  if (ui.view === 'devices') await renderDevices(true);
}
function tagForm(id) {
  const d = dev(id); if (!d || ro()) return;
  const keep = ui.sel; ui.sel = null;
  openPanel(`<div class="phead"><h2>Tags: ${esc(d.name)}</h2>${closeBtn}</div>` +
    `<form class="f" id="tagf"><label>Tags, mit Komma getrennt<input name="tags" value="${esc(tagsOf(d).join(', '))}" list="taglist" autocomplete="off" placeholder="z. B. Produktiv, Backup, Kinderzimmer"></label>${tagList()}` +
    (((DL || {}).tags || []).length ? `<div class="dvtags" style="margin:0 0 12px">${DL.tags.map(t => `<button type="button" class="tag" style="--h:${tagHue(t.name)}" data-tagpick="${esc(t.name)}">${esc(t.name)}</button>`).join('')}</div>` : '') +
    `<p class="muted" style="font-size:12.5px;margin-top:0">Tags sind freie Wörter. Nach ihnen lässt sich in der Geräteliste filtern, gruppieren und suchen; die Suche in der Topologie findet sie auch.</p>` +
    `<div class="acts"><button class="btn pri" type="submit">Speichern</button><button class="btn" type="button" data-act="cancel">Abbrechen</button></div></form>`, 'form');
  ui.sel = ui.view === 'devices' ? null : keep;
  const inp = $('#tagf [name=tags]');
  $('#tagf').querySelectorAll('[data-tagpick]').forEach(b => b.addEventListener('click', () => { const cur = inp.value.split(',').map(x => x.trim()).filter(Boolean);
    if (!cur.some(x => x.toLowerCase() === b.dataset.tagpick.toLowerCase())) inp.value = [...cur, b.dataset.tagpick].join(', '); inp.focus(); }));
  $('#tagf').addEventListener('submit', e => { e.preventDefault(); run(async () => { await save({ids: [id], tags: inp.value}, 'Tags gespeichert'); if (ui.view !== 'devices' && dev(id)) hook.showDevice(id); }); });
}
function bulkForm(what) {
  const ids = [...ui.devSel]; if (!ids.length || ro()) return;
  const n = ids.length, names = ids.map(i => (dev(i) || {}).name).filter(Boolean);
  const head = t => `<div class="phead"><h2>${t}</h2>${closeBtn}</div><p class="muted" style="margin-top:0">${n} ${n === 1 ? 'Gerät' : 'Geräte'}: ${esc(names.slice(0, 6).join(', '))}${n > 6 ? ' …' : ''}</p>`;
  const acts = l => `<div class="acts"><button class="btn pri" type="submit">${l}</button><button class="btn" type="button" data-act="cancel">Abbrechen</button></div>`;
  ui.sel = null;
  if (what === 'tags') openPanel(head('Tags setzen') + `<form class="f" id="bulkf"><label>Hinzufügen<input name="add" list="taglist" autocomplete="off" placeholder="Produktiv, Backup"></label>` +
    `<label>Entfernen<input name="rem" list="taglist" autocomplete="off"></label>${tagList()}${acts('Anwenden')}</form>`, 'form');
  else if (what === 'type') openPanel(head('Typ setzen') + `<form class="f" id="bulkf"><label>Typ<select name="type">${typeOpts().map(([k, l]) => `<option value="${esc(k)}">${esc(l)}</option>`).join('')}</select></label>` +
    `<p class="muted" style="font-size:12.5px">Eigene Typen legst du unter System → Gerätetypen an.</p>${acts('Anwenden')}</form>`, 'form');
  else if (what === 'area') openPanel(head('Bereich setzen') + `<form class="f" id="bulkf"><label>Bereich<input name="area" list="arealist" autocomplete="off" placeholder="leer = Bereich aus dem Typ"></label>` +
    `<datalist id="arealist">${[...new Set([...Object.values(AREA_LABEL), ...((DL || {}).areas_own || [])])].map(a => `<option value="${esc(a)}">`).join('')}</datalist>` +
    `<p class="muted" style="font-size:12.5px">Ohne Angabe ergibt sich der Bereich aus dem Typ. Hier kannst du einen der vorhandenen wählen oder einen eigenen eintragen, zum Beispiel „Medien“ oder „Büro“.</p>${acts('Anwenden')}</form>`, 'form');
  else if (what === 'room') openPanel(head('Raum setzen') + `<form class="f" id="bulkf"><label>Raum<input name="room" list="roomlist2" autocomplete="off" placeholder="leer = Raum entfernen"></label>` +
    `<datalist id="roomlist2">${allRooms().map(r => `<option value="${esc(r)}">`).join('')}</datalist>${acts('Anwenden')}</form>`, 'form');
  else if (what === 'maint') openPanel(head('Wartung') + `<form class="f" id="bulkf"><label>Dauer<select name="h"><option value="1">1 Stunde</option><option value="4">4 Stunden</option><option value="24">24 Stunden</option><option value="0">Wartung beenden</option></select></label>` +
    `<p class="muted" style="font-size:12.5px">Während der Wartung gehen für diese Geräte und alles, was darauf läuft, keine Nachrichten raus.</p>${acts('Anwenden')}</form>`, 'form');
  else if (what === 'guest') openPanel(head('Als Gast ausblenden') + `<form class="f" id="bulkf"><p>Diese Geräte gehören nicht zum Haushalt. HomeAtlas blendet sie überall aus (Topologie, Listen, Dashboard), schaltet ihre Checks ab und meldet nichts mehr zu ihnen.</p>` +
    `<p class="muted" style="font-size:12.5px">Sie bleiben gespeichert, damit Scan und Anbindungen sie wiedererkennen und nicht neu als Fund melden. Unter Geräte → Gäste holst du sie zurück.</p>${acts('Ausblenden')}</form>`, 'form');
  else if (what === 'delete') openPanel(head('Geräte löschen') + `<form class="f" id="bulkf"><p class="svcnote bad">Die Geräte verschwinden samt Verbindungen, Checks, Verlauf und Meldungen aus der Doku. Das lässt sich nur über eine Sicherung zurückholen.</p>` +
    `<label>Zur Bestätigung die Zahl der Geräte eingeben (${n})<input name="confirm" inputmode="numeric" autocomplete="off"></label>${acts('Endgültig löschen')}</form>`, 'form');
  else return;
  $('#bulkf').addEventListener('submit', e => { e.preventDefault(); const f = e.target.elements;
    run(async () => {
      if (what === 'tags') { if (!f.add.value.trim() && !f.rem.value.trim()) throw new Error('Mindestens einen Tag angeben'); await save({ids, tags_add: f.add.value, tags_remove: f.rem.value}, 'Tags geändert'); }
      else if (what === 'type') await save({ids, type: f.type.value}, 'Typ gesetzt');
      else if (what === 'area') await save({ids, area_own: f.area.value}, 'Bereich gesetzt');
      else if (what === 'room') await save({ids, room: f.room.value}, 'Raum gesetzt');
      else if (what === 'guest') { ui.devSel.clear(); await save({ids, guest: true}, n === 1 ? 'Als Gast ausgeblendet' : n + ' Geräte als Gäste ausgeblendet'); }
      else if (what === 'maint') await save({ids, maint_hours: +f.h.value}, +f.h.value ? 'Wartung gesetzt' : 'Wartung beendet');
      else { if (f.confirm.value.trim() !== String(n)) throw new Error(`Zur Bestätigung ${n} eingeben`); ui.devSel.clear(); await save({ids, delete: true}, n + ' Geräte gelöscht'); }
    }); });
}

Object.assign(hook, {renderDevices});
export {areaOf, bulkForm, draw as drawDevices, renderDevices, tagChip, tagForm, tagsOf};
