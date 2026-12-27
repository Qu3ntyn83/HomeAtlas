// HomeAtlas – Überwachung.
import {hook, ui} from './zustand.js';
import {$, MONDOT, S, ago, api, dev, esc, isDown, isNever, isProblem, load, main, match, panel, ro, searchBox, stamp, toast} from './kern.js';
import {updatesHtml} from './topologie.js';
import {closeBtn, devOpts, openForm, openPanel} from './panel.js';

const KINDS_CHECK = {ping: 'Ping', tcp: 'TCP-Port', http: 'HTTP'};
ui.MON = null; let monQ = ''; let monOpen = new Set();
function monBars(c) {
  const pad = Array(Math.max(0, 30 - c.last30.length)).fill(null), n = c.last30.length, bad = c.last30.filter(x => !x).length;
  return `<span class="bars" role="img" aria-label="${n ? `${n - bad} von ${n} letzten Prüfungen erfolgreich` : 'noch keine Prüfung'}">` +
    [...pad, ...c.last30].map(x => `<i class="${x == null ? '' : x ? 'ok' : 'bad'}"></i>`).join('') + '</span>';
}
function monRow(c) {
  const pct = c.up24 == null ? '' : (c.up24 === 100 ? '100' : c.up24.toFixed(1)) + ' %';
  return `<div class="mrow${c.enabled ? '' : ' paused'}" data-act="editCheck" data-id="${c.id}"><span class="dot ${c.enabled && !isNever(c) ? MONDOT[c.status] : ''}"></span>` +
    `<span class="mname"><b>${esc(c.device || c.name)}</b>${c.device ? ` <span class="muted">${esc(c.name)}</span>` : ''}</span>${monBars(c)}` +
    `<span class="mms mono">${!c.enabled ? 'Pause' : c.status === 'up' && c.last_ms != null ? Math.round(c.last_ms) + ' ms' : isNever(c) ? 'nie' : c.status === 'down' ? 'aus' : '–'}</span><span class="mpct mono" title="Verfügbarkeit in den letzten 24 Stunden">${pct}</span></div>`;
}
function monBody() {
  if (!ui.MON) return '<div class="hint">lädt …</div>';
  const all = ui.MON.checks, on = all.filter(c => c.enabled), down = on.filter(isProblem), acked = on.filter(c => isDown(c) && c.ack), never = on.filter(isNever), wait = on.filter(c => c.status === 'unknown');
  if (!all.length) return `<div class="hint"><b>Noch keine Überwachung.</b><br>HomeAtlas kann aus der Dokumentation Checks ableiten: einen Ping je Gerät mit IP, ` +
    `einen Port-Check je bekanntem Dienst (SSH, Proxmox, SMB …) und einen HTTP-Check je Weboberfläche.` +
    `<div class="acts"><button class="btn pri" data-act="genChecks">Aus Dokumentation erzeugen</button><button class="btn" data-act="newCheck">+ Check von Hand</button></div></div>` + updatesHtml();
  const f = c => match(monQ, c.device, c.name, c.target, c.port, KINDS_CHECK[c.kind], ui.MON.areas[c.area], c.status === 'down' ? 'ausgefallen problem' : '');
  let h = `<div class="mbanner ${down.length ? 'bad' : 'ok'}"><span class="dot ${down.length ? 'offline' : 'online'}"></span><b>${down.length ? `${down.length} ${down.length === 1 ? 'Problem' : 'Probleme'}` : acked.length ? 'Nichts Offenes' : 'Alles in Ordnung'}</b>` +
    `<span class="muted">${on.length - down.length - acked.length - never.length - wait.length} von ${on.length} Checks in Ordnung${acked.length ? ` · ${acked.length} quittiert` : ''}${wait.length ? ` · ${wait.length} noch ohne Ergebnis` : ''}${all.length - on.length ? ` · ${all.length - on.length} pausiert` : ''}` +
    ` · ${ui.MON.notify ? `${ui.MON.notify} ${ui.MON.notify === 1 ? 'Benachrichtigungsziel' : 'Benachrichtigungsziele'}` : 'keine Benachrichtigung'}</span></div>` +
    (never.length ? `<div class="hint" style="margin:8px 0 0;display:flex;gap:10px;align-items:center;flex-wrap:wrap"><span><b>${never.length} ${never.length === 1 ? 'Check war' : 'Checks waren'} noch nie erreichbar.</b> Das ist meist ein falsches Ziel oder ein Dienst, den es dort nicht gibt – kein Ausfall, deshalb auch keine Meldung.</span>` +
      `<button class="btn sm" data-act="delNever">Diese ${never.length} entfernen</button></div>` : '');
  if (down.filter(f).length) h += `<h3 class="faint">Was ist los</h3><div class="box mprob">` + down.filter(f).sort((a, b) => (a.since || 0) - (b.since || 0)).map(c =>
    `<div class="mrow" data-act="${c.device_id ? 'show' : 'editCheck'}" data-id="${c.device_id || c.id}"><span class="dot offline"></span><span class="mname"><b>${esc(c.device || c.name)}</b>` +
    `${c.device ? ` <span class="muted">${esc(c.name)}</span>` : ''}<br><span class="faint" style="font-size:12px">${esc(c.last_error || 'ausgefallen')}</span></span>` +
    `<span class="mms" style="width:auto;color:#ffb4ae">seit ${ago(c.since)}</span>${ro() ? '' : `<button class="btn sm" data-act="ackCheck" data-id="${c.id}">Quittieren …</button>`}</div>`).join('') + '</div>';
  if (acked.filter(f).length) h += `<h3 class="faint">Quittiert <span class="muted" style="font-weight:400;text-transform:none;letter-spacing:0">· ausgefallen, aber zur Kenntnis genommen</span></h3><div class="box mprob macked">` + acked.filter(f).sort((a, b) => (a.since || 0) - (b.since || 0)).map(c =>
    `<div class="mrow" data-act="${c.device_id ? 'show' : 'editCheck'}" data-id="${c.device_id || c.id}"><span class="dot ackd"></span><span class="mname"><b>${esc(c.device || c.name)}</b>` +
    `${c.device ? ` <span class="muted">${esc(c.name)}</span>` : ''}<br><span class="faint" style="font-size:12px">${c.ack_note ? '„' + esc(c.ack_note) + '“ · ' : ''}quittiert${c.ack_by ? ' von ' + esc(c.ack_by) : ''} ${ago(c.ack_at)}${c.ack_until ? ', gilt bis ' + stamp(c.ack_until) : ', bis der Check wieder läuft'}</span></span>` +
    `<span class="mms" style="width:auto">aus seit ${ago(c.since)}</span>${ro() ? '' : `<button class="btn sm" data-act="unackCheck" data-id="${c.id}">Zurücknehmen</button>`}</div>`).join('') + '</div>';
  h += '<h3 class="faint">Bereiche</h3><div class="cards">';
  for (const [key, name] of Object.entries(ui.MON.areas)) {
    const cs = all.filter(c => c.area === key), act = cs.filter(c => c.enabled && !isNever(c)), bad = act.filter(isProblem).length, known = act.filter(c => c.status !== 'unknown').length;
    if (!cs.length) continue;
    const shown = cs.filter(f).sort((a, b) => isProblem(b) - isProblem(a) || isNever(a) - isNever(b) || String(a.device).localeCompare(String(b.device)) || a.id - b.id);
    if (monQ.trim() && !shown.length) continue;
    const st = !known ? ['', 'noch keine Ergebnisse'] : !bad ? ['online', 'in Ordnung'] : bad === act.length ? ['offline', 'ausgefallen'] : ['warn', 'beeinträchtigt'];
    const open = monOpen.has(key) || monQ.trim() || shown.length <= 8, list = open ? shown : shown.slice(0, Math.max(6, bad));
    h += `<div class="box marea"><div class="mhead"><span class="dot ${st[0]}"></span><b>${esc(name)}</b><span class="muted">${st[1]}</span><span class="mono muted" style="margin-left:auto">${act.length - bad}/${act.length}</span></div>` +
      list.map(monRow).join('') + (shown.length > list.length ? `<button class="btn sm" style="margin-top:8px" data-act="monArea" data-k="${key}">alle ${shown.length} anzeigen</button>` : '') + '</div>';
  }
  // „Diese Woche“ ist ab Werk eingeklappt: die Liste kann lang werden und schiebt sonst alles darunter weg
  const ev = ui.MON.events, downs = ev.filter(e => e.kind !== 'up').length;
  h += `</div><button type="button" class="monweek" data-act="monWeek" aria-expanded="${!!ui.monWeek}"><span class="car">${ui.monWeek ? '▾' : '▸'}</span><b>Diese Woche</b>` +
    `<span class="muted">${ev.length ? `${downs} ${downs === 1 ? 'Ausfall' : 'Ausfälle'}, ${ev.length - downs} wieder erreichbar` : 'keine Ausfälle in den letzten sieben Tagen'}</span></button>`;
  if (ui.monWeek && !ev.length) h += '<div class="hint">Keine Ausfälle in den letzten sieben Tagen.</div>';
  else if (ui.monWeek) {
    const day = t => new Date(t * 1000).toLocaleDateString('de-DE', {weekday: 'long', day: 'numeric', month: 'long'});
    let last = '';
    h += '<div class="box">' + ui.MON.events.map(e => { const d = day(e.ts), head = d !== last ? `<div class="mday">${d}</div>` : ''; last = d;
      return head + `<div class="rowl"><span class="dot ${e.kind === 'up' ? 'online' : 'offline'}"></span><span class="mono muted" style="font-size:12px">${new Date(e.ts * 1000).toLocaleTimeString('de-DE', {hour: '2-digit', minute: '2-digit'})}</span>` +
        `${e.device_id && dev(e.device_id) ? `<a href="#" data-act="show" data-id="${e.device_id}">${esc(e.text)}</a>` : esc(e.text)}</div>`; }).join('') + '</div>';
  }
  h += updatesHtml();
  return h;
}
async function renderMonitor() {
  if (!$('#monbody')) {
    main.innerHTML = `<div class="page"><div class="bar"><h2>Überwachung</h2><button class="btn pri" data-act="genChecks">Aus Dokumentation erzeugen</button>${(S.settings || {}).syslog_enabled === '1' ? '<button class="btn" data-act="syslogOpen">Syslog</button>' : ''}` +
      `<button class="btn" data-act="newCheck">+ Check</button><a class="btn" href="/api/monitor/gatus.yaml" download title="Die Checks als Konfiguration für Gatus">Gatus-Export</a></div>` +
      `<div class="bar">${searchBox('monq', monQ, 'Suchen: Gerät, Check, Bereich …')}</div><div id="monbody">${monBody()}</div></div>`;
    $('#monq').addEventListener('input', e => { monQ = e.target.value; $('#monbody').innerHTML = monBody(); });
  }
  try { ui.MON = await api('GET', '/api/monitor/overview'); } catch (e) { return; }
  if (ui.view === 'monitor' && $('#monbody')) $('#monbody').innerHTML = monBody();
}
function checkForm(c) {
  const isNew = !c.id;
  openForm(isNew ? 'Neuer Check' : esc((c.device ? c.device + ' · ' : '') + c.name), [
    ['device_id', 'Gehört zu Gerät', 'select', devOpts()], ['kind', 'Prüfart', 'select', Object.entries(KINDS_CHECK)],
    ['target', 'Ziel (IP, Hostname oder bei HTTP die ganze Adresse)'], ['port', 'Port', 'number'], ['name', 'Bezeichnung (leer = automatisch)'],
    ['interval_s', 'Intervall in Sekunden (mindestens 15)', 'number'], ['enabled', 'Aktiv (abgewählt = pausiert)', 'check'],
  ], c, async data => { if (isNew) await api('POST', '/api/monitor/checks', data); else await api('PUT', '/api/monitor/checks/' + c.id, data); ui.MON = null; },
  isNew ? '' : `<button class="btn" type="button" data-act="runCheck" data-id="${c.id}">Jetzt prüfen</button><button class="btn bad" type="button" data-act="delCheck" data-id="${c.id}">Löschen</button>` +
    (c.status === 'down' && c.last_error ? `<p class="muted" style="flex-basis:100%;font-size:12.5px;margin:6px 0 0">Letzter Fehler: ${esc(c.last_error)}</p>` : ''), !!ui.sel);
  const f = n => $(`[name=${n}]`, panel), sync = () => { f('port').closest('label').hidden = f('kind').value !== 'tcp'; };
  f('kind').addEventListener('change', sync); sync();
  f('device_id').addEventListener('change', () => { const d = dev(+f('device_id').value); if (d && !f('target').value) f('target').value = f('kind').value === 'http' ? (d.url || '') : (d.ip || d.hostname || ''); });
}

Object.assign(hook, {renderMonitor});

export {checkForm, monBody, monOpen};

// ------------------------------------------------------------ Syslog: was Geräte ohne Melder von sich aus schicken
let sysQ = {q: '', sev: 7, id: 0};
async function syslogPanel(id) {
  if (id !== undefined) sysQ = {q: '', sev: 7, id: id || 0};
  let r;
  try { r = await api('GET', `/api/syslog?device_id=${sysQ.id}&sev=${sysQ.sev}&q=${encodeURIComponent(sysQ.q)}&limit=300`); } catch (e) { toast(e.message, true); return; }
  const d = sysQ.id && dev(sysQ.id), st = r.status, keep = ui.sel;
  if (!d) ui.sel = null;
  openPanel(`<div class="phead"><h2>Syslog${d ? ': ' + esc(d.name) : ''}</h2>${closeBtn}</div>` +
    `<p class="muted" style="margin-top:0;font-size:12.5px">${st.running ? `Empfang läuft auf UDP ${st.port}` : st.error ? `<span class="lv bad">${esc(st.error)}</span>` : 'Empfang ist aus (System → Syslog-Empfang)'} · ${r.total} Zeilen aufgehoben${st.received ? ` · seit dem Start ${st.received} empfangen, ${st.dropped} verworfen` : ''}</p>` +
    `<form class="f" id="syslogf" style="display:flex;gap:8px;flex-wrap:wrap;align-items:end"><label style="flex:1 1 160px">Suchen<input name="q" value="${esc(sysQ.q)}" autocomplete="off"></label>` +
    `<label>Stufe<select name="sev">${[[7, 'alle'], [4, 'ab Warnung'], [3, 'ab Fehler'], [2, 'ab Kritisch']].map(([v, l]) => `<option value="${v}"${sysQ.sev === v ? ' selected' : ''}>${l}</option>`).join('')}</select></label>` +
    `<button class="btn" type="submit">Anzeigen</button>${d ? `<button class="btn" type="button" data-act="show" data-id="${d.id}">Zurück zum Gerät</button>` : ''}</form>` +
    (r.rows.length ? `<div class="syslog">${r.rows.map(x => `<div class="sl s${x.sev}"><span class="mono muted">${stamp(x.ts)}</span>` +
      (d ? '' : `<span>${x.device_id ? `<a href="#" data-act="show" data-id="${x.device_id}">${esc(x.device || '')}</a>` : `<span class="mono muted">${esc(x.ip || '')}</span>`}</span>`) +
      `<span class="pill">${esc(r.levels[x.sev] || '')}</span><span class="slm"><b>${esc(x.app || '')}</b> ${esc(x.msg)}</span></div>`).join('')}</div>`
      : `<p class="muted">Keine Zeilen. ${st.running ? 'Am Gerät als Syslog-Ziel die Adresse von HomeAtlas und UDP ' + st.port + ' eintragen. Aufgehoben wird nur, was mindestens die eingestellte Stufe hat.' : ''}</p>`), 'form');
  if (d) ui.sel = keep;
  $('#syslogf').addEventListener('submit', e => { e.preventDefault(); sysQ.q = e.target.elements.q.value; sysQ.sev = +e.target.elements.sev.value; syslogPanel(); });
}
try { ui.monWeek = localStorage.getItem('homeatlas.monweek') === '1'; } catch (e) { ui.monWeek = false; }
function ackForm(id) {
  const c = (ui.MON ? ui.MON.checks : S.checks).find(x => x.id === id); if (!c || ro()) return;
  openForm('Ausfall quittieren', [['note', 'Notiz (freiwillig)', 'text', 'z. B. bekannt, Ersatzteil bestellt'],
    ['hours', 'Gilt', 'select', [['0', 'bis der Check wieder läuft'], ['24', 'für 24 Stunden'], ['168', 'für 7 Tage']]]], {hours: '0'},
  async v => { await api('POST', `/api/monitor/checks/${id}/ack`, {note: v.note, hours: +v.hours}); await load(true); hook.closePanel(); if (ui.view === 'monitor') hook.renderMonitor(); else if (ui.view === 'insights') hook.renderInsights(true); else if (c.device_id && dev(c.device_id)) hook.showDevice(c.device_id); });
  $('form', panel).insertAdjacentHTML('afterbegin', `<p style="margin-top:0"><b>${esc(c.device || (dev(c.device_id) || {}).name || c.name)}</b> <span class="muted">${esc(c.name)}</span></p><p class="muted" style="font-size:12.5px">Der Ausfall bleibt sichtbar, zählt aber nicht mehr als offen: nicht im Zähler am Menü, nicht in der Geräteliste, nicht im Lagebild. Läuft der Check wieder und fällt später erneut aus, gilt das als neuer Ausfall.</p>`);
}
export {ackForm, syslogPanel};
