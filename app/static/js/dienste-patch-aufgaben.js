// HomeAtlas – Dienste, Patchstand, Backups, Aufgaben und Anbindungen.
import {hook, ui} from './zustand.js';
import {$, PASSIVE, S, TYPES, ago, api, dev, esc, load, main, panel, ro, stamp, svcIcon, toast} from './kern.js';
import {comboize} from './auswahl.js';
import {closeBtn, devOpts, openForm, openPanel, thLvl, thOf} from './panel.js';
// ------------------------------------------------------------ Anbindungen
// ------------------------------------------------------------ Dienste und Namen
let SVC = null; let svcGen = 0; ui.svcMode = (() => { try { return localStorage.getItem('homeatlas.svcmode') || 'tiles'; } catch (e) { return 'tiles'; } })();
const SRCNAME = {pihole: 'Pi-hole', opnsense: 'OPNsense', caddy: 'Caddy', cloudflare: 'Cloudflare'};
const certTxt = s => s.cert_days == null ? '' : s.cert_days < 0 ? 'abgelaufen' : s.cert_days + ' Tage';
const certCls = s => s.cert_days == null ? '' : s.cert_days < 14 ? 'bad' : s.cert_days < 30 ? 'warn' : 'ok';

async function renderServices(keep) {
  const gen = ++svcGen;
  if (!keep || !SVC) main.innerHTML = '<div class="page"><h2>Dienste</h2><p class="muted">Lade Dienste …</p></div>';
  try { SVC = await api('GET', '/api/services'); } catch (e) { if (ui.view === 'services') main.innerHTML = `<div class="page"><h2>Dienste</h2><p class="muted">${esc(e.message)}</p></div>`; return; }
  if (ui.view !== 'services' || gen !== svcGen) return;
  const o = SVC, src = o.sources, any = Object.values(src).some(Boolean);
  const names = s => [...s.internal.map(n => `<span class="pill nm in" title="intern über ${SRCNAME[n.source]} → ${esc(n.value)}">intern</span>`),
    ...s.external.map(n => `<span class="pill nm ex" title="öffentlich bei Cloudflare → ${esc(n.value)}${n.proxied ? ' (über Cloudflare geleitet)' : ''}">öffentlich</span>`),
    s.route ? `<span class="pill nm px" title="Caddy leitet weiter an ${esc(s.upstreams.join(', ') || '–')}">Proxy</span>` : ''].join('');
  const dot = s => `<span class="dot ${s.notes.length ? 'warn' : s.status === 'offline' ? 'offline' : s.status === 'online' ? 'online' : ''}" title="${esc(s.notes.join(' ') || (s.status === 'offline' ? 'Das Gerät ist nicht erreichbar' : ''))}"></span>`;
  const tile = s => `<div class="svc"><a class="svcgo" href="${esc(s.url || '#')}"${s.url ? ' target="_blank" rel="noopener"' : ''}><img src="${svcIcon(s)}" width="34" height="34" alt="">` +
    `<span><b>${esc(s.name)}</b><small class="muted">${esc(s.host || (s.url || '').replace(/^https?:\/\//, ''))}</small></span></a>` +
    `<div class="svcft">${dot(s)}<span class="muted">${s.device ? esc(s.device) : 'kein Gerät'}</span><span style="margin-left:auto">${names(s)}</span>${ro() ? '' : `<button class="btn sm" data-act="svcEdit" data-id="${s.id}" aria-label="${esc(s.name)} bearbeiten">✎</button>`}</div></div>`;
  const row = s => `<tr><td>${dot(s)}</td><td><img src="${svcIcon(s)}" width="18" height="18" alt="" style="vertical-align:-4px;margin-right:6px">${s.url ? `<a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.name)}</a>` : esc(s.name)}<div class="muted mono" style="font-size:11.5px">${esc(s.host || '')}</div></td>` +
    `<td>${s.device_id ? `<a href="#" data-act="show" data-id="${s.device_id}">${esc(s.device || '')}</a>` : '<span class="muted">–</span>'}<div class="muted mono" style="font-size:11.5px">${esc(s.upstreams.join(', '))}</div></td>` +
    `<td>${names(s) || '<span class="muted">–</span>'}</td><td>${s.cert_days == null ? '<span class="muted">–</span>' : `<span class="cert ${certCls(s)}" title="${esc(s.cert_issuer || '')}">${certTxt(s)}</span>`}</td>` +
    `<td>${s.notes.map(n => `<div class="svcnote">${esc(n)}</div>`).join('')}</td><td>${ro() ? '' : `<button class="btn sm" data-act="svcEdit" data-id="${s.id}" aria-label="${esc(s.name)} bearbeiten">✎</button>`}</td></tr>`;
  const shown = ui.svcMode === 'tiles' ? o.services.filter(s => s.pinned) : o.services;
  let h = `<div class="page"><div class="bar"><h2>Dienste</h2><div class="seg"><button class="btn sm${ui.svcMode === 'tiles' ? ' on' : ''}" data-act="svcMode" data-m="tiles" aria-pressed="${ui.svcMode === 'tiles'}">Kacheln</button>` +
    `<button class="btn sm${ui.svcMode === 'table' ? ' on' : ''}" data-act="svcMode" data-m="table" aria-pressed="${ui.svcMode === 'table'}">Tabelle</button></div>` +
    (ro() ? '' : '<button class="btn pri" data-act="svcPublish">Dienst veröffentlichen</button><button class="btn" data-act="svcNew">+ Dienst</button>' + (o.pihole_write ? '<button class="btn" data-act="nameNew">+ DNS-Eintrag</button>' : '') + (o.cloudflare_write ? '<button class="btn" data-act="nameNewCf">+ Öffentlicher Eintrag</button>' : '')) + '</div>';
  if (!any) h += `<div class="hint"><b>Noch keine Quelle angebunden.</b><br>Unter <b>Anbindungen</b> Pi-hole, Caddy oder Cloudflare eintragen. HomeAtlas liest dann, unter welchen Namen deine Dienste erreichbar sind, und prüft, ob die Kette vom Namen bis zum Dienst stimmt. Dienste lassen sich auch von Hand anlegen.</div>`;
  if (o.findings.length) h += `<div class="box svcfind"><h3 style="margin:0 0 6px">Auffällig (${o.findings.length})</h3>${o.findings.map(f => `<div class="rowl"><span class="dot warn"></span><span>${esc(f)}</span></div>`).join('')}</div>`;
  const cand = ro() ? [] : (o.candidates || []);
  if (cand.length) h += `<div class="box svccand"><div class="bar" style="margin:0 0 6px"><h3 style="margin:0">In Docker gefunden, noch kein Dienst (${cand.length})</h3>${cand.length > 1 ? '<button class="btn sm" data-act="svcCandAll">Alle anlegen</button>' : ''}</div>` +
    cand.map(c => `<div class="rowl"><img src="${svcIcon(c)}" width="18" height="18" alt=""><b>${esc(c.name)}</b><span class="muted">${esc(c.device)}${c.on ? ' auf ' + esc(c.on) : ''}</span>` +
      `<span class="mono muted" style="margin-left:auto;font-size:12px">${esc(c.url.replace(/^https?:\/\//, ''))}</span><button class="btn sm pri" data-act="svcCand" data-id="${c.device_id}" aria-label="${esc(c.name)} als Dienst anlegen">Anlegen</button></div>`).join('') +
    `<p class="muted" style="font-size:12.5px;margin:8px 0 0">Bekannte Anwendungen wie Immich oder n8n legt HomeAtlas beim Docker-Abgleich von selbst an. Hier stehen Container, die HomeAtlas nicht kennt oder die du als Dienst gelöscht hast.</p></div>`;
  if (shown.length) h += ui.svcMode === 'tiles' ? `<div class="svcgrid">${shown.map(tile).join('')}</div>`
    : `<div class="box" style="overflow-x:auto"><table class="t svct"><thead><tr><th></th><th>Dienst</th><th>Läuft auf</th><th>Erreichbar</th><th>Zertifikat</th><th>Hinweis</th><th></th></tr></thead><tbody>${shown.map(row).join('')}</tbody></table></div>`;
  else if (any || o.services.length) h += `<p class="muted">${o.services.length ? 'Kein Dienst ist als Kachel markiert. In der Tabelle stehen alle.' : 'Noch keine Dienste. Sie entstehen aus erkannten Docker-Containern, aus den Caddy-Routen oder von Hand über „+ Dienst“.'}</p>`;
  if (ui.svcMode === 'table' && o.names.length) h += `<h3 class="faint" style="margin-top:24px">Weitere Namen (${o.names.length})</h3><div class="box" style="overflow-x:auto"><table class="t"><thead><tr><th>Name</th><th>Quelle</th><th>zeigt auf</th><th>Gerät</th><th>Hinweis</th><th></th></tr></thead><tbody>` +
    o.names.map(n => `<tr><td class="mono">${esc(n.name)}</td><td>${SRCNAME[n.source] || esc(n.source)}</td><td class="mono">${esc(n.rtype === 'CNAME' ? n.value + (n.target !== n.value ? ' → ' + n.target : '') : n.value)}</td>` +
      `<td>${n.device_id ? `<a href="#" data-act="show" data-id="${n.device_id}">${esc(n.device)}</a>` : '<span class="muted">–</span>'}</td><td>${n.note ? `<div class="svcnote">${esc(n.note)}</div>` : ''}</td><td>${n.source === 'pihole' && o.pihole_write && !ro() ? `<button class="btn sm bad" data-act="nameDel" data-n="${esc(n.name)}" data-t="${n.rtype === 'CNAME' ? 'CNAME' : 'A'}" data-v="${esc(n.value)}" aria-label="${esc(n.name)} in Pi-hole löschen">Löschen</button>` : n.source === 'cloudflare' && o.cloudflare_write && !ro() ? `<button class="btn sm bad" data-act="nameDelCf" data-n="${esc(n.name)}" data-t="${esc(n.rtype)}" data-v="${esc(n.value)}" aria-label="${esc(n.name)} bei Cloudflare löschen">Löschen</button>` : ''}</td></tr>`).join('') + '</tbody></table></div>';
  if (any) h += `<p class="muted" style="font-size:12.5px;margin-top:14px">Quellen: ${Object.entries(src).filter(([, v]) => v).map(([k]) => SRCNAME[k]).join(', ')}. „intern“ heißt: der Name ist im eigenen DNS eingetragen. „öffentlich“: er steht bei Cloudflare. „Proxy“: Caddy nimmt ihn an und leitet weiter.</p>`;
  main.innerHTML = h + '</div>';
}
function publishForm() {
  const o = SVC || {}, devs = S.devices.filter(d => d.type !== 'group' && !PASSIVE.has(d.type)).sort((a, b) => a.name.localeCompare(b.name, 'de'));
  if (ro()) return;
  ui.sel = null;
  openPanel(`<div class="phead"><h2>Dienst veröffentlichen</h2>${closeBtn}</div><p class="muted" style="margin-top:0">Aus Gerät und Port wird ein Dienst mit eigenem Namen. HomeAtlas legt den Dienst an, setzt auf Wunsch den DNS-Eintrag in Pi-hole und gibt dir den Block für das Caddyfile. An Caddy selbst ändert HomeAtlas nichts.</p>` +
    `<form class="f" id="pubf"><label>Name im Netz<input name="host" placeholder="immich.home.lan" autocomplete="off" required></label>` +
    `<label>Läuft auf<select name="device_id" required>${devs.map(d => `<option value="${d.id}">${esc(d.name)}${d.ip ? ' · ' + esc(d.ip) : ''}</option>`).join('')}</select></label>` +
    `<div class="two"><label>Port des Dienstes<input name="port" type="number" min="1" max="65535" placeholder="2283" required></label><label>Anzeigename (optional)<input name="name" autocomplete="off"></label></div>` +
    `<label class="chk"><input type="checkbox" name="upstream_tls">Der Dienst selbst spricht HTTPS</label>` +
    (o.pihole_write ? `<label class="chk"><input type="checkbox" name="dns" checked>DNS-Eintrag in Pi-hole anlegen${o.proxy ? ` (zeigt auf den Proxy ${esc(o.proxy)})` : ''}</label>`
      : `<p class="muted" style="font-size:12.5px">${o.sources && o.sources.pihole ? 'Schreiben ist in der Pi-hole-Anbindung nicht erlaubt, den DNS-Eintrag setzt du selbst.' : 'Kein Pi-hole angebunden, den DNS-Eintrag setzt du selbst.'}</p>`) +
    `<div class="acts"><button class="btn pri" type="submit">Veröffentlichen</button><button class="btn" type="button" data-act="cancel">Abbrechen</button></div></form><div id="pubout"></div>`, 'form');
  comboize($('#pubf select'));
  $('#pubf').addEventListener('submit', async e => {
    e.preventDefault();
    const f = e.target, d = {host: f.elements.host.value.trim(), device_id: +f.elements.device_id.value, port: +f.elements.port.value, name: f.elements.name.value.trim(),
      upstream_tls: f.elements.upstream_tls.checked ? '1' : '', dns: f.elements.dns && f.elements.dns.checked ? '1' : ''};
    if (d.dns && !confirm(`In Pi-hole einen DNS-Eintrag für ${d.host} anlegen?`)) return;
    try {
      const r = await api('POST', '/api/services/publish', d);
      $('#pubout').innerHTML = `<h3>Ergebnis</h3>${r.steps.map(x => `<div class="rowl" style="align-items:baseline"><span class="dot ${x.ok === true ? 'online' : x.ok === false ? 'offline' : 'warn'}"></span><span>${esc(x.text)}</span></div>`).join('')}` +
        (r.caddy_block ? `<pre class="cmd" style="margin-top:10px">${esc(r.caddy_block)}</pre><div class="acts"><button class="btn sm" type="button" data-act="ipamCopy" data-v="${esc(r.caddy_block)}">Block kopieren</button></div>` : '');
      f.querySelector('button[type=submit]').disabled = true;
      await load(true); ui.panelMode = 'publish'; renderServices(true);
    } catch (x) { toast(x.message, true); }
  });
}
function svcForm(s) {
  const isNew = !s.id;
  openForm(isNew ? 'Neuer Dienst' : esc(s.name), [['name', 'Name'], ['host', 'Name im Netz (FQDN)', 'text', 'immich.home.lan'], ['url', 'Adresse zum Öffnen', 'text', 'https://…'],
    ['device_id', 'Läuft auf', 'select', [['', '– unbekannt –'], ...S.devices.filter(d => d.type !== 'group' && !PASSIVE.has(d.type)).sort((a, b) => a.name.localeCompare(b.name, 'de')).map(d => [d.id, d.name])]],
    ['icon', 'Icon (Name aus dashboard-icons)', 'text', 'immich'], ['note', 'Notiz', 'area'], ['pinned', 'Als Kachel auf der Dienste-Seite zeigen', 'check']],
    isNew ? {pinned: 1, ...s} : s, async d => { await api(isNew ? 'POST' : 'PUT', '/api/services' + (isNew ? '' : '/' + s.id), d); await load(true);
      if (ui.view === 'services') renderServices(true); else if (d.device_id && dev(+d.device_id)) hook.showDevice(+d.device_id); },
    isNew ? '' : `<button class="btn bad" type="button" data-act="svcDel" data-id="${s.id}" data-name="${esc(s.name)}">Löschen</button>`, isNew && !!s.device_id && ui.view !== 'services');
}

// ------------------------------------------------------------ Patchstand
let PATCH = null, patchGen = 0, patchPk = null;
async function renderPatch(keep) {
  const gen = ++patchGen;
  if (!keep || !PATCH) main.innerHTML = '<div class="page"><h2>Patchstand</h2><p class="muted">Lade …</p></div>';
  try { PATCH = await api('GET', '/api/patchstate'); } catch (e) { if (ui.view === 'patch') main.innerHTML = `<div class="page"><h2>Patchstand</h2><p class="muted">${esc(e.message)}</p></div>`; return; }
  if (ui.view !== 'patch' || gen !== patchGen) return;
  if (ui.patchDev && !PATCH.rows.some(r => r.id === ui.patchDev)) ui.patchDev = null;
  const only = ui.patchDev ? PATCH.rows.find(r => r.id === ui.patchDev) : null;
  const p = only ? {...PATCH, rows: [only], unknown: []} : PATCH, since = t => { const s = p.now - t; return s < 5400 ? Math.max(1, Math.round(s / 60)) + ' min' : s < 172800 ? Math.round(s / 3600) + ' h' : Math.round(s / 86400) + ' Tagen'; };
  const upd = r => { const x = r.report; if (!x) return r.firmware ? `<b class="lv warn">${r.firmware} ${r.firmware === 1 ? 'Update' : 'Updates'}</b>` : '<span class="lv ok">aktuell</span>';
    if (x.updates == null) return '<span class="muted">unbekannt</span>';
    return x.updates ? `<b class="lv ${x.security ? 'bad' : 'warn'}">${x.updates}</b>${x.security ? ` <span class="lv bad">davon ${x.security} Sicherheit</span>` : ''}` : '<span class="lv ok">aktuell</span>'; };
  const disk = r => { const ds = ((r.report || {}).disks || []).slice().sort((a, b) => b.used_pct - a.used_pct); if (!ds.length) return '<span class="muted">–</span>';
    return `<span class="lv ${thLvl(ds[0].used_pct, thOf(dev(r.id)).disk_warn, thOf(dev(r.id)).disk_bad)}" title="${esc(ds.map(d => d.mount + ' ' + d.used_pct + ' %').join(' · '))}">${ds[0].used_pct} %</span> <span class="muted mono" style="font-size:11.5px">${esc(ds[0].mount)}</span>`; };
  const adm = S.role === 'admin', busy = r => r.job && (r.job.status === 'pending' || r.job.status === 'sent');
  const JOBNAME = {update: 'Updates einspielen', reboot: 'Neu starten'};
  const jobLine = r => { const j = r.job; if (!j) return '';
    if (j.status === 'pending') return `<div class="svcnote">${JOBNAME[j.action]}: wartet auf die nächste Meldung des Rechners${adm ? ` <button class="btn sm" data-act="jobCancel" data-id="${j.id}">Zurückziehen</button>` : ''}</div>`;
    if (j.status === 'sent') return `<div class="svcnote">${JOBNAME[j.action]}: läuft seit ${since(j.sent)}</div>`;
    if (p.now - (j.finished || 0) > 7 * 86400) return '';
    return `<div class="svcnote${j.status === 'failed' ? ' bad' : ''}">${JOBNAME[j.action]}: ${j.status === 'done' ? 'erledigt' : 'fehlgeschlagen'} vor ${since(j.finished)}${j.snapshot ? ` · Snapshot ${esc(j.snapshot)}` : ''}${adm ? ` <button class="btn sm" data-act="jobOut" data-id="${j.id}" data-dev="${r.id}">Ausgabe</button>` : ''}</div>`; };
  const row = r => `<tr><td><span class="dot ${r.level === 'bad' ? 'offline' : r.level === 'warn' ? 'warn' : 'online'}"></span></td>` +
    `<td><a href="#" data-act="show" data-id="${r.id}">${esc(r.name)}</a><div class="muted" style="font-size:11.5px">${esc(r.os || TYPES[r.type] || '')}</div></td>` +
    `<td>${upd(r)}${r.report && r.report.updates ? ` <button class="btn sm" data-act="patchPk" data-id="${r.id}">Liste</button>` : ''}` +
      `${adm && !busy(r) && r.report && r.report.updates && (r.report.can || {}).update ? ` <button class="btn sm pri" data-act="jobAsk" data-id="${r.id}" data-a="update">Einspielen</button>` : ''}</td>` +
    `<td>${r.report ? (r.report.reboot ? '<span class="lv warn">steht aus</span>' : '<span class="muted">nein</span>') : '<span class="muted">–</span>'}` +
      `${adm && !busy(r) && r.report && r.report.reboot && (r.report.can || {}).reboot ? ` <button class="btn sm" data-act="jobAsk" data-id="${r.id}" data-a="reboot">Neu starten</button>` : ''}</td><td>${disk(r)}</td>` +
    `<td>${r.maint ? `<div class="svcnote">in Wartung bis ${stamp(r.maint)}</div>` : ''}${jobLine(r)}${r.problems.filter(x => x.ack || !/^(security|updates|reboot|disk:)/.test(x.key)).map(x => `<div class="svcnote${x.level === 'bad' && !x.ack ? ' bad' : ''}${x.ack ? ' acked' : ''}">${esc(x.text)}${x.ack ? ' <span class="muted">· quittiert</span>' : ''}</div>`).join('')}` +
      (ro() || !r.problems.length ? '' : `<div class="ackrow">${r.problems.filter(x => !/^(fw:|eol)/.test(x.key)).map(x => `<button class="btn sm" data-act="patchAck" data-id="${r.id}" data-key="${esc(x.key)}" data-on="${x.ack ? 0 : 1}" title="${esc(x.text)}">${x.ack ? 'Quittung zurücknehmen' : 'Quittieren'}: ${esc(x.key.split(':')[0] === 'disk' ? x.key.slice(5) : x.text.length > 26 ? x.text.slice(0, 24) + '…' : x.text)}</button>`).join('')}</div>`) + `</td>` +
    `<td class="muted" style="white-space:nowrap">${r.report ? 'vor ' + since(r.report.received) : 'Anbindung'}</td></tr>`;
  const base = location.origin;
  let h = `<div class="page"><div class="bar"><h2>Patchstand</h2>${only ? `<span class="pill">nur ${esc(only.name)}</span><button class="btn" data-act="patchAll">Alle Geräte zeigen</button><button class="btn" data-act="show" data-id="${only.id}">Gerät öffnen</button>` : ''}<button class="btn" data-act="patchRefresh">Aktualisieren</button>${ro() ? '' : '<button class="btn" data-act="thEdit">Schwellwerte</button>'}</div>` +
    `<div class="ins-grid">${[['Handlungsbedarf', p.counts.bad, 'bad'], ['Hinweise', p.counts.warn, 'warn'], ['In Ordnung', p.counts.ok, 'ok'], ['Ohne Stand', p.unknown.length, '']].map(([l, v, c]) => `<div class="ins-card"><span class="muted">${l}</span><strong class="lv ${v ? c : ''}">${v}</strong></div>`).join('')}</div>`;
  if (p.rows.length) h += `<div class="box" style="overflow-x:auto"><table class="t svct"><thead><tr><th></th><th>Gerät</th><th>Updates</th><th>Neustart</th><th>Platte</th><th>Sonstiges</th><th>Stand</th></tr></thead><tbody>${p.rows.map(row).join('')}</tbody></table></div>`;
  if (p.orphans.length) h += `<h3 class="faint" style="margin-top:24px">Melder ohne Gerät (${p.orphans.length})</h3><div class="box">${p.orphans.map(o => `<div class="rowl" style="flex-wrap:wrap"><b>${esc(o.host)}</b><span class="mono muted">${esc((o.ips || []).join(', '))}</span><span class="muted">vor ${since(o.received)}</span>` +
    (ro() ? '' : `<span style="margin-left:auto;display:flex;gap:6px"><button class="btn sm pri" data-act="patchAssign" data-id="${o.id}" data-host="${esc(o.host)}">Gerät zuordnen</button><button class="btn sm" data-act="patchDrop" data-id="${o.id}" data-host="${esc(o.host)}">Verwerfen</button></span>`) + '</div>').join('')}` +
    `<p class="muted" style="font-size:12.5px;margin:10px 0 0">Diese Rechner melden sich, HomeAtlas kennt aber kein Gerät mit ihrer Adresse oder ihrem Namen.</p></div>`;
  if (p.unknown.length) h += `<h3 class="faint" style="margin-top:24px">Ohne Stand (${p.unknown.length})</h3><div class="box"><div class="ins-devs">${p.unknown.map(u => `<a href="#" class="ins-dev" data-act="show" data-id="${u.id}">${esc(u.name)}<span class="muted">${esc(TYPES[u.type] || '')}</span></a>`).join('')}</div>` +
    `<p class="muted" style="font-size:12.5px;margin:10px 0 0">Server, virtuelle Maschinen, NAS und Rechner, von denen HomeAtlas keinen Patchstand kennt. Dort den Melder einrichten.</p></div>`;
  h += `<h3 class="faint" style="margin-top:24px">Melder einrichten</h3><div class="box"><p style="margin:0 0 8px">Ein kleines Skript auf dem Rechner schickt seinen Stand an HomeAtlas: unter Linux alle fünf Minuten (Platten, Last, Dienste; die Paketliste prüft es einmal am Tag), unter Windows einmal am Tag. HomeAtlas greift dafür nicht selbst auf den Rechner zu.</p>` +
    `<ol class="steps"><li>Unter <b>System → API-Schlüssel</b> einen Schlüssel mit dem Recht <b>Melden</b> erzeugen.</li>` +
    `<li><b>Linux</b> (Debian, Ubuntu, Proxmox, RHEL, openSUSE, Alpine), als root:<pre class="cmd">curl -fsSO ${esc(base)}/static/report/homeatlas-report.sh\nsh homeatlas-report.sh --install ${esc(base)} ha_DEIN_SCHLUESSEL</pre></li>` +
    `<li><b>Windows</b>, PowerShell als Administrator:<pre class="cmd">Invoke-WebRequest ${esc(base)}/static/report/HomeAtlas.SendReport.v1.ps1 -OutFile C:\\ProgramData\\HomeAtlas.SendReport.v1.ps1\ncd C:\\ProgramData\n.\\HomeAtlas.SendReport.v1.ps1 -SaveToken\n.\\HomeAtlas.SendReport.v1.ps1 -Install -Url ${esc(base)}</pre></li></ol>` +
    `<p style="margin:10px 0 0"><b>Updates per Klick:</b> Trägst du auf einem Linux-Rechner in <span class="mono">/etc/homeatlas-report.conf</span> <span class="mono">ALLOW_UPDATE=1</span> ein (für den Neustart <span class="mono">ALLOW_REBOOT=1</span>), erscheint hier als Admin der Knopf „Einspielen“. Der Melder holt den Auftrag mit seiner nächsten Meldung ab. Ohne den Eintrag führt der Rechner nichts aus, egal was HomeAtlas schickt.</p>` +
    `<p class="muted" style="font-size:12.5px;margin:8px 0 0">Der Schlüssel darf nur Meldungen abliefern. Bleiben zwei Meldungen hintereinander aus, gilt das selbst als Problem. Ein schon eingerichteter Linux-Melder meldet weiter täglich, bis du die beiden Zeilen oben noch einmal ausführst. Firmware von UniFi, OPNsense, Proxmox, Synology und Home Assistant kommt weiter über die Anbindungen.</p></div>`;
  main.innerHTML = h + '</div>';
}
function jobAsk(id, action) {
  const d = dev(id), r = PATCH && PATCH.rows.find(x => x.id === id); if (!d || !r || ro()) return;
  const can = (r.report || {}).can || {}, host = /^(hypervisor)$/.test(d.type), upd = action === 'update';
  ui.sel = null;
  openPanel(`<div class="phead"><h2>${upd ? 'Updates einspielen' : 'Neu starten'}: ${esc(d.name)}</h2>${closeBtn}</div>` +
    `<p style="margin-top:0">${upd ? `${r.report.updates} ${r.report.updates === 1 ? 'Paket' : 'Pakete'}${r.report.security ? `, davon ${r.report.security} Sicherheit` : ''}. Der Rechner holt den Auftrag mit seiner nächsten Meldung ab und spielt alle offenen Updates ein.` : 'Der Rechner holt den Auftrag mit seiner nächsten Meldung ab und startet eine Minute später neu.'}</p>` +
    (host ? '<p class="svcnote bad">Das ist ein Virtualisierungs-Host. Ein Update kann alle Gäste darauf beeinträchtigen, ein Neustart hält sie an.</p>' : '') +
    `<form class="f" id="jobf">` +
    (upd && r.guest ? '<label class="chk"><input type="checkbox" name="snapshot" checked>Vorher einen Snapshot in Proxmox anlegen</label>' : '') +
    (upd && can.reboot ? `<label class="chk"><input type="checkbox" name="reboot"${(d.meta || {}).update_reboot ? ' checked' : ''}>Danach neu starten, falls das Update es verlangt</label><label class="chk"><input type="checkbox" name="remember">Diese Wahl für das Gerät merken</label>`
      : upd ? '<p class="muted" style="font-size:12.5px">Ein Neustart ist auf dem Rechner nicht freigegeben (ALLOW_REBOOT=1). Verlangt das Update einen, steht er danach als „Neustart steht aus“ hier.</p>' : '') +
    `<div class="acts"><button class="btn pri" type="submit">${upd ? 'Einspielen' : 'Neu starten'}</button><button class="btn" type="button" data-act="cancel">Abbrechen</button></div></form>`, 'form');
  $('#jobf').addEventListener('submit', async e => {
    e.preventDefault(); const f = e.target.elements;
    try {
      await api('POST', '/api/jobs', {device_id: id, action, snapshot: !!(f.snapshot && f.snapshot.checked), reboot: f.reboot ? f.reboot.checked : undefined, remember: !!(f.remember && f.remember.checked)});
      toast('Auftrag abgelegt'); hook.closePanel(); await load(true); renderPatch(true);
    } catch (x) { toast(x.message, true); }
  });
}
async function jobOutput(jid, devId) {
  try {
    const j = (await api('GET', '/api/jobs?device_id=' + devId)).jobs.find(x => x.id === jid), d = dev(devId); if (!j) return;
    ui.sel = null;
    openPanel(`${closeBtn}<h2>${esc(d ? d.name : '')}: ${j.action === 'update' ? 'Updates einspielen' : 'Neu starten'}</h2>` +
      `<p class="muted">${j.status === 'done' ? 'Erledigt' : 'Fehlgeschlagen'} am ${stamp(j.finished)}${j.rc ? ` · Code ${j.rc}` : ''}${j.by ? ` · ausgelöst von ${esc(j.by)}` : ''}${j.snapshot ? ` · Snapshot ${esc(j.snapshot)}` : ''}</p><pre class="cmd" style="white-space:pre-wrap;max-height:60vh;overflow:auto">${esc(j.output || '(keine Ausgabe)')}</pre>`, 'form');
  } catch (e) { toast(e.message, true); }
}
async function patchPackages(id) {
  const d = dev(id); if (!d) return;
  try {
    const r = (await api('GET', '/api/reports')).reports.find(x => x.device_id === id), pk = ((r && r.data && r.data.updates) || {}).packages || [];
    ui.sel = null;
    openPanel(`${closeBtn}<h2>${esc(d.name)}: offene Updates</h2><p class="muted">${pk.length} Pakete${pk.length >= 200 ? ' (nur die ersten 200)' : ''}, Sicherheitsupdates zuerst.</p>` +
      pk.slice().sort((a, b) => (b.security - a.security) || a.name.localeCompare(b.name)).map(x => `<div class="rowl" style="flex-wrap:wrap"><span class="dot ${x.security ? 'offline' : ''}"></span><b style="overflow-wrap:anywhere">${esc(x.name)}</b><span class="mono muted" style="margin-left:auto;font-size:12px">${esc([x.from, x.to].filter(Boolean).join(' → '))}</span></div>`).join(''), 'patch');
  } catch (e) { toast(e.message, true); }
}

// ------------------------------------------------------------ Backup-Status
let BK = null, bkGen = 0;
async function renderBackups(keep) {
  const gen = ++bkGen;
  if (!keep || !BK) main.innerHTML = '<div class="page"><h2>Backups</h2><p class="muted">Lade …</p></div>';
  try { BK = await api('GET', '/api/backupstate'); } catch (e) { if (ui.view === 'backups') main.innerHTML = `<div class="page"><h2>Backups</h2><p class="muted">${esc(e.message)}</p></div>`; return; }
  if (ui.view !== 'backups' || gen !== bkGen) return;
  const o = BK, SRC = {pbs: 'Proxmox Backup Server', backrest: 'Backrest'};
  const since = t => { if (!t) return 'nie'; const s = o.now - t; return s < 5400 ? 'vor ' + Math.max(1, Math.round(s / 60)) + ' min' : s < 172800 ? 'vor ' + Math.round(s / 3600) + ' h' : 'vor ' + Math.round(s / 86400) + ' Tagen'; };
  const dot = r => `<span class="dot ${r.level === 'bad' ? 'offline' : r.level === 'warn' ? 'warn' : 'online'}"></span>`;
  const jobs = o.rows.filter(r => r.kind !== 'store'), stores = o.rows.filter(r => r.kind === 'store');
  let h = `<div class="page"><div class="bar"><h2>Backups</h2><button class="btn" data-act="bkRefresh">Aktualisieren</button></div>`;
  if (!o.sources.length) h += `<div class="hint"><b>Noch keine Backup-Quelle angebunden.</b><br>Unter <b>Anbindungen</b> Proxmox Backup Server oder Backrest eintragen. HomeAtlas zeigt dann, wann jedes System zuletzt gesichert wurde, und welche Systeme gar nicht gesichert werden.</div>`;
  else h += `<div class="ins-grid">${[['Probleme', o.counts.bad, 'bad'], ['Hinweise', o.counts.warn, 'warn'], ['In Ordnung', o.counts.ok, 'ok'], ['Ohne Sicherung', o.missing.length, 'bad']].map(([l, v, c]) => `<div class="ins-card"><span class="muted">${l}</span><strong class="lv ${v ? c : ''}">${v}</strong></div>`).join('')}</div>`;
  if (stores.length) h += `<div class="box" style="margin-bottom:12px">${stores.map(r => `<div class="rowl">${dot(r)}<b>${esc(r.label)}</b><span class="muted">${esc(r.integration)}</span><span style="margin-left:auto" class="lv ${r.level === 'ok' ? '' : r.level}">${r.pct} % belegt</span></div>`).join('')}</div>`;
  if (jobs.length) h += `<div class="box" style="overflow-x:auto"><table class="t svct"><thead><tr><th></th><th>Gesichert wird</th><th>Gerät</th><th>Letzte Sicherung</th><th>Anzahl</th><th>Hinweis</th><th></th></tr></thead><tbody>` +
    jobs.map(r => `<tr><td>${dot(r)}</td><td>${esc(r.label)}<div class="muted" style="font-size:11.5px">${esc(SRC[r.source] || r.source)}</div></td>` +
      `<td>${r.device_id ? `<a href="#" data-act="show" data-id="${r.device_id}">${esc(r.device)}</a>` : '<span class="muted">nicht zugeordnet</span>'}</td>` +
      `<td style="white-space:nowrap">${since(r.last_ok)}</td><td>${r.count ?? ''}</td><td>${r.problem ? `<div class="svcnote${r.level === 'bad' ? ' bad' : ''}">${esc(r.problem)}</div>` : ''}</td>` +
      `<td>${ro() ? '' : `<button class="btn sm" data-act="bkAssign" data-id="${r.id}" data-l="${esc(r.label)}" data-d="${r.device_id || ''}">Gerät</button>`}</td></tr>`).join('') + '</tbody></table></div>';
  if (o.missing.length) h += `<h3 class="faint" style="margin-top:24px">Ohne Sicherung (${o.missing.length})</h3><div class="box"><div class="ins-devs">${o.missing.map(u => `<a href="#" class="ins-dev" data-act="show" data-id="${u.id}">${esc(u.name)}<span class="muted">${esc(TYPES[u.type] || '')}</span></a>`).join('')}</div>` +
    `<p class="muted" style="font-size:12.5px;margin:10px 0 0">Server, virtuelle Maschinen, Container (LXC), NAS und Rechner, zu denen HomeAtlas keine Sicherung kennt. Wird ein System anders gesichert, ordne den passenden Eintrag oben über „Gerät“ zu.</p></div>`;
  main.innerHTML = h + '</div>';
}

// ------------------------------------------------------------ Aufgaben und Lage
let TASKS = null; let taskGen = 0; ui.taskDone = false;
const TASK_PRESETS = [['Wiederherstellung einer Sicherung testen', 90], ['Zugangsdaten-Schlüssel und Export sicher ablegen', 180], ['USV: Batterie und Laufzeit prüfen', 180],
  ['Firewall-Regeln und Portfreigaben durchsehen', 180], ['Staubfilter und Lüfter im Rack reinigen', 90], ['Nicht mehr genutzte Konten und API-Schlüssel entfernen', 180], ['Dokumentation mit der Wirklichkeit abgleichen', 90]];
const dueTxt = (t, now) => { if (!t.due) return 'ohne Termin'; const d = Math.round((t.due - now) / 86400); return d < -1 ? `seit ${-d} Tagen fällig` : d < 0 ? 'seit gestern fällig' : d === 0 ? 'heute fällig' : d === 1 ? 'morgen fällig' : `in ${d} Tagen`; };
function lageHtml(l) {
  if (!l || !l.areas.length) return '';
  const item = (cls, html) => `<div class="lgi"><span class="dot ${cls}"></span><span>${html}</span></div>`;
  return `<div class="lage">${l.areas.map(a => {
    const lines = [...a.offline.slice(0, 4).map(d => item('offline', `<a href="#" data-act="show" data-id="${d.id}">${esc(d.name)}</a> ist nicht erreichbar`)),
      a.offline.length > 4 ? item('offline', `${a.offline.length - 4} weitere nicht erreichbar`) : '',
      a.checks.length ? item('offline', `<a href="#" data-act="goView" data-v="monitor">${a.checks.length} ${a.checks.length === 1 ? 'Check schlägt' : 'Checks schlagen'} fehl</a>`) : '',
      ...a.todo.slice(0, 3).map(t => item(t.level === 'bad' ? 'offline' : 'warn', `<a href="#" data-act="goView" data-v="${t.view}">${esc(t.title)}</a>`)),
      a.todo.length > 3 ? item('warn', `<a href="#" data-act="goView" data-v="tasks">${a.todo.length - 3} weitere Punkte</a>`) : '',
      ...a.tasks.slice(0, 2).map(t => item(t.state === 'overdue' ? 'offline' : 'warn', `<a href="#" data-act="goView" data-v="tasks">${esc(t.title)}</a>`))].filter(Boolean);
    return `<section class="lg ${a.level}"><h3><span class="dot ${a.level === 'bad' ? 'offline' : a.level === 'warn' ? 'warn' : 'online'}"></span>${esc(a.label)}<span class="muted">${a.devices} ${a.devices === 1 ? 'Gerät' : 'Geräte'}</span></h3>` +
      (lines.join('') || '<div class="lgi muted">Alles in Ordnung.</div>') + '</section>'; }).join('')}</div>`;
}
async function renderTasks(keep) {
  const gen = ++taskGen;
  if (!keep || !TASKS) main.innerHTML = '<div class="page"><h2>Aufgaben</h2><p class="muted">Lade …</p></div>';
  let lage;
  try { [TASKS, lage] = await Promise.all([api('GET', '/api/tasks'), api('GET', '/api/lage')]); } catch (e) { if (ui.view === 'tasks') main.innerHTML = `<div class="page"><h2>Aufgaben</h2><p class="muted">${esc(e.message)}</p></div>`; return; }
  if (ui.view !== 'tasks' || gen !== taskGen) return;
  const T = TASKS, w = !ro();
  const row = t => `<div class="rowl task ${t.state}"><button class="tick" data-act="taskDone" data-id="${t.id}" aria-label="${esc(t.title)} erledigen" title="Erledigt"${w ? '' : ' disabled'}></button>` +
    `<div style="flex:1;min-width:0"><b>${esc(t.title)}</b><div class="muted" style="font-size:12.5px">${[`<span class="lv ${t.state === 'overdue' ? 'bad' : t.state === 'soon' ? 'warn' : ''}">${dueTxt(t, T.now)}</span>`,
      t.every_days ? `alle ${t.every_days} Tage` : '', t.device ? `<a href="#" data-act="show" data-id="${t.device_id}">${esc(t.device)}</a>` : '', t.last_done ? `zuletzt ${stamp(t.last_done)}${t.last_by ? ' von ' + esc(t.last_by) : ''}` : ''].filter(Boolean).join(' · ')}</div>` +
    (t.note ? `<div style="font-size:12.5px;white-space:pre-wrap">${esc(t.note)}</div>` : '') + `</div>${w ? `<button class="btn sm" data-act="taskEdit" data-id="${t.id}" aria-label="${esc(t.title)} bearbeiten">✎</button>` : ''}</div>`;
  const have = new Set(T.tasks.map(t => t.title)), presets = TASK_PRESETS.filter(([n]) => !have.has(n));
  let h = `<div class="page" style="max-width:1100px"><div class="bar"><h2>Aufgaben</h2>${w ? '<button class="btn pri" data-act="taskNew">+ Aufgabe</button>' : ''}</div>` +
    `<h3 class="faint" style="margin-top:0">Lage nach Bereich</h3>${lageHtml(lage) || '<p class="muted">Noch keine Geräte.</p>'}` +
    `<h3 class="faint" style="margin-top:24px">Eigene Aufgaben (${T.tasks.length})</h3><div class="box">${T.tasks.map(row).join('') || '<p class="muted" style="margin:0">Keine offenen Aufgaben.</p>'}</div>`;
  if (w && presets.length) h += `<p class="muted" style="font-size:12.5px;margin:10px 0 0">Vorschläge für wiederkehrende Aufgaben: ${presets.map(([n, d]) => `<button class="btn sm" data-act="taskPreset" data-n="${esc(n)}" data-d="${d}" style="margin:2px">+ ${esc(n)} (alle ${d} Tage)</button>`).join('')}</p>`;
  h += `<h3 class="faint" style="margin-top:24px">Aus dem Zustand (${T.derived.length})</h3><div class="box">${T.derived.map(t => `<div class="rowl" style="flex-wrap:wrap"><span class="dot ${t.level === 'bad' ? 'offline' : 'warn'}"></span>` +
    `<a href="#" data-act="goView" data-v="${t.view}"><b>${esc(t.title)}</b></a><span class="muted">${esc(t.detail || '')}</span>${t.device_id ? `<a href="#" style="margin-left:auto" data-act="show" data-id="${t.device_id}">Gerät</a>` : ''}</div>`).join('') || '<p class="muted" style="margin:0">Nichts zu tun.</p>'}` +
    `<p class="muted" style="font-size:12.5px;margin:10px 0 0">Diese Punkte liest HomeAtlas aus Patchstand, Firmware und Zertifikaten. Sie verschwinden von selbst, sobald die Ursache behoben ist.</p></div>`;
  if (T.done.length) h += `<p style="margin-top:14px"><button class="btn sm" data-act="taskDoneShow">${ui.taskDone ? 'Erledigte ausblenden' : `Erledigte zeigen (${T.done.length})`}</button></p>` +
    (ui.taskDone ? `<div class="box">${T.done.map(t => `<div class="rowl"><span class="muted" style="text-decoration:line-through">${esc(t.title)}</span><span class="muted" style="margin-left:auto;font-size:12px">${stamp(t.done_at)}${t.last_by ? ' · ' + esc(t.last_by) : ''}</span>${w ? `<button class="btn sm" data-act="taskUndo" data-id="${t.id}">Wieder öffnen</button>` : ''}</div>`).join('')}</div>` : '');
  main.innerHTML = h + '</div>';
}
function taskForm(t) {
  const isNew = !t.id, iso = t.due ? new Date(t.due * 1000 - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10) : '';
  openForm(isNew ? 'Neue Aufgabe' : 'Aufgabe', [['title', 'Was ist zu tun?'], [['due', 'Fällig am', 'date'], ['every_days', 'Wiederholen alle … Tage (leer = einmalig)', 'number']],
    ['device_id', 'Gehört zu Gerät', 'select', [['', '– keinem –'], ...S.devices.filter(d => d.type !== 'group' && !PASSIVE.has(d.type)).sort((a, b) => a.name.localeCompare(b.name, 'de')).map(d => [d.id, d.name])]],
    ['area', 'Bereich (leer = wie das Gerät)', 'select', [['', '– automatisch –'], ...Object.entries(TASKS ? TASKS.areas : {})]], ['note', 'Notiz', 'area']],
    {...t, due: iso, every_days: t.every_days || ''}, async d => { await api(isNew ? 'POST' : 'PUT', '/api/tasks' + (isNew ? '' : '/' + t.id), d); renderTasks(true); },
    isNew ? '' : `<button class="btn bad" type="button" data-act="taskDel" data-id="${t.id}">Löschen</button>`);
}

// Anbindungen: nach Art gruppiert, Fehler zuerst, große Gruppen eingeklappt
const integOpen = new Map();          // was der Nutzer auf- oder zugeklappt hat, bleibt über das Neuzeichnen erhalten
let integQ = '';
const KIND_GROUPS = [['Infrastruktur', ['proxmox', 'docker', 'dockhand', 'opnsense', 'unifi', 'snmp', 'ipmi']], ['Speicher', ['qnap', 'synology']], ['Smarthome', ['homeassistant']],
  ['Dienste und Namen', ['pihole', 'caddy', 'cloudflare']], ['Backups', ['pbs', 'backrest']]];
const integHost = i => { const raw = String((i.config || {}).host || (i.config || {}).url || '').trim(); if (!raw || /^(local|lokal|unix:)/i.test(raw)) return ''; try { return new URL(raw.includes('://') ? raw : 'http://' + raw).hostname.toLowerCase(); } catch (e) { return raw.toLowerCase(); } };
const devAddrs = d => d ? [d.ip, ...(((d.meta || {}).addrs || []).map(a => a && a.ip))].filter(Boolean) : [];
// Ein Vorschlag ist erledigt, wenn es die Anbindung für dieses Gerät oder für eine seiner Adressen schon gibt
const integCovers = (kind, d) => S.integrations.some(i => i.kind === kind && (i.device_id === d.id || (integHost(i) && (integHost(i) === d.ip || integHost(i) === (d.hostname || '').toLowerCase())) ||
  (d.ip && devAddrs(dev(i.device_id)).includes(d.ip))));
function renderInteg() {
  const open = [];
  for (const d of S.devices) for (const [n, s] of ((d.meta || {}).suggestions || []).entries())
    if (s.connector && !integCovers(s.connector, d)) open.push({d, s, n});
  const bad = i => (i.last_status || '').startsWith('Fehler');
  const label = i => i.name || integHost(i) || (i.kind === 'docker' ? 'lokaler Docker' : '') || S.kinds[i.kind].label;
  const dupKey = i => i.device_id ? i.kind + ':' + i.device_id : '', dupN = {};
  for (const i of S.integrations) if (dupKey(i)) dupN[dupKey(i)] = (dupN[dupKey(i)] || 0) + 1;
  const q = integQ.trim().toLowerCase();
  const hit = i => !q || [label(i), S.kinds[i.kind].label, (dev(i.device_id) || {}).name, i.last_status, integHost(i)].some(x => String(x || '').toLowerCase().includes(q));
  const list = S.integrations.filter(hit), errs = list.filter(bad);
  const row = i => { const d = dev(i.device_id), st = (i.last_status || 'noch nicht abgeglichen').replace(/^ok · /, '');
    return `<div class="igr${bad(i) ? ' bad' : ''}${i.enabled ? '' : ' off'}"><span class="dot ${bad(i) ? 'offline' : i.last_sync ? 'online' : ''}"></span>` +
      `<div class="ign"><b>${esc(label(i))}</b>${dupN[dupKey(i)] > 1 ? ' <span class="pill" style="color:var(--warn)" title="Für dieses Gerät gibt es diese Anbindung mehrfach. Eine davon kann weg.">doppelt</span>' : ''}${i.enabled ? '' : ' <span class="pill">aus</span>'}` +
      `<div class="muted">${d ? `<a href="#" data-act="show" data-id="${d.id}">${esc(d.name)}</a>` : 'kein Gerät zugeordnet'} · ${i.last_sync ? (/^\d/.test(ago(i.last_sync)) ? 'vor ' : '') + ago(i.last_sync) : 'noch nie'}</div></div>` +
      `<div class="igs" title="${esc(st)}">${esc(st)}</div>` +
      `<div class="iga"><button class="btn sm" data-act="sync" data-id="${i.id}" title="Jetzt abgleichen" aria-label="${esc(label(i))} jetzt abgleichen">↻</button><button class="btn sm" data-act="editInteg" data-id="${i.id}" aria-label="${esc(label(i))} bearbeiten">✎</button></div></div>`; };
  const group = k => { const xs = list.filter(i => i.kind === k); if (!xs.length) return '';
    const nb = xs.filter(bad).length, auto = nb > 0 || xs.length <= 4 || !!q, isOpen = integOpen.has(k) ? integOpen.get(k) : auto;
    return `<details class="igg" data-kind="${k}"${isOpen ? ' open' : ''}><summary><b>${esc(S.kinds[k].label)}</b><span class="pill">${xs.length}</span>` +
      `<span class="lv ${nb ? 'bad' : xs.every(i => i.last_sync) ? 'ok' : ''}">${nb ? nb + ' Fehler' : xs.every(i => i.last_sync) ? 'in Ordnung' : 'noch nicht abgeglichen'}</span></summary>${xs.sort((a, b) => bad(b) - bad(a) || label(a).localeCompare(label(b), 'de')).map(row).join('')}</details>`; };
  // Vorschläge: gleiche Art zusammenfassen
  const sg = new Map();
  for (const o of open) { if (!sg.has(o.s.title)) sg.set(o.s.title, []); sg.get(o.s.title).push(o); }
  const sug = [...sg.entries()].map(([title, xs]) => `<details class="igg"${xs.length <= 2 ? ' open' : ''}><summary><b>${esc(title)}</b><span class="pill">${xs.length}</span><span class="muted" style="font-weight:400">${esc(xs[0].s.reads || '')}</span></summary>` +
    xs.map(({d, s, n}) => `<div class="igr"><span class="dot"></span><div class="ign"><a href="#" data-act="show" data-id="${d.id}"><b>${esc(d.name)}</b></a><div class="muted">${esc(d.ip || '')}</div></div><div class="igs" title="${esc(s.reason)}">${esc(s.reason)}</div>` +
      `<div class="iga"><button class="btn sm pri" data-act="newInteg" data-kind="${esc(s.connector)}" data-dev="${d.id}" data-sug="${n}">Einrichten</button></div></div>`).join('') + '</details>').join('');
  main.innerHTML = `<div class="page"><div class="bar"><h2>Anbindungen</h2><button class="btn pri" data-act="integPick">+ Anbindung</button>` +
    (S.integrations.length > 8 ? `<input class="inp" id="integq" type="search" placeholder="Suchen …" aria-label="Anbindungen durchsuchen" value="${esc(integQ)}" style="max-width:220px">` : '') +
    `<span class="grow"></span><span class="muted">${S.integrations.length} Anbindungen · ${errs.length ? `<b class="lv bad">${errs.length} mit Fehler</b>` : 'keine Fehler'} · Abgleich alle ${esc(S.settings.sync_interval_min)} min</span></div>` +
    (S.integrations.length ? (errs.length ? `<div class="box igerr"><h3 style="margin:0 0 6px">Fehler (${errs.length})</h3>${errs.map(i => `<div class="rowl" style="flex-wrap:wrap;align-items:baseline"><span class="dot offline"></span><b>${esc(S.kinds[i.kind].label)} · ${esc(label(i))}</b>` +
        `<span style="flex-basis:100%;color:#ffb4ae;font-size:13px">${esc((i.last_status || '').replace(/^Fehler: /, ''))}</span><span class="acts" style="margin:4px 0 0"><button class="btn sm pri" data-act="sync" data-id="${i.id}">Erneut versuchen</button><button class="btn sm" data-act="editInteg" data-id="${i.id}">Bearbeiten</button></span></div>`).join('')}</div>` : '') +
      (list.length ? KIND_GROUPS.map(([g, ks]) => { const h = ks.filter(k => S.kinds[k]).map(group).join(''); return h ? `<h3 class="faint igh">${g}</h3>${h}` : ''; }).join('') +
        Object.keys(S.kinds).filter(k => !KIND_GROUPS.some(([, ks]) => ks.includes(k))).map(group).join('') : '<p class="muted">Keine Anbindung passt zur Suche.</p>')
      : '<div class="hint">Anbindungen lesen Systeme regelmäßig aus: Proxmox liefert VMs und Container, Docker die Container je Host, SNMP die Switch-Ports samt LLDP-Nachbarn (daraus werden Kabel), OPNsense die VLANs.</div>') +
    (sug ? `<h3 class="faint igh">Vorschläge aus dem Scan (${open.length})</h3>${sug}` : '') + '</div>';
  main.querySelectorAll('details.igg[data-kind]').forEach(el => el.addEventListener('toggle', () => integOpen.set(el.dataset.kind, el.open)));
  const qi = $('#integq');
  if (qi) qi.addEventListener('input', () => { integQ = qi.value; const pos = qi.selectionStart; renderInteg(); const n = $('#integq'); if (n) { n.focus(); n.setSelectionRange(pos, pos); } });
}
function integPick() {
  ui.sel = null;
  openPanel(`<div class="phead"><h2>Neue Anbindung</h2>${closeBtn}</div>` + [...KIND_GROUPS, ['Weitere', Object.keys(S.kinds).filter(k => !KIND_GROUPS.some(([, ks]) => ks.includes(k)))]].map(([g, ks]) => { const xs = ks.filter(k => S.kinds[k]);
    return xs.length ? `<h3>${g}</h3>` + xs.map(k => `<button class="igpick" data-act="newInteg" data-kind="${k}"><b>${esc(S.kinds[k].label)}</b><span class="muted">${S.integrations.filter(i => i.kind === k).length || ''}</span></button>`).join('') : ''; }).join(''), 'form');
}
const isLocal = ip => !!ip && ((S.local || {}).ips || []).includes(ip);
function integForm(i) {
  const isNew = !i.id, k = S.kinds[i.kind];
  // Auswahl: dokumentierte Geräte und Funde aus dem Scan; passende (laut Erkennung) zuerst
  const fits = sug => (sug || []).some(x => x.connector === i.kind);
  const hostOf = sug => ((sug || []).find(x => x.connector === i.kind) || {config: {}}).config.host;   // Adresse laut Scan, mit dem erkannten Port
  const cands = [
    ...S.devices.filter(d => d.ip && !['app', 'service'].includes(d.type)).map(d => ({v: 'd:' + d.id, ip: d.ip, name: d.name, fit: fits((d.meta || {}).suggestions), host: hostOf((d.meta || {}).suggestions), label: `${d.name} · ${d.ip}`})),
    ...S.discoveries.filter(f => f.state === 'pending').map(f => ({v: 'f:' + f.id, ip: f.ip, name: (f.hostname || '').split('.')[0] || f.ip, fit: fits((f.guess || {}).suggestions), host: hostOf((f.guess || {}).suggestions),
      label: `Fund: ${f.ip}${f.hostname ? ' · ' + f.hostname : ''}${f.vendor ? ' · ' + f.vendor : ''}`})),
  ].sort((a, b) => b.fit - a.fit || a.label.localeCompare(b.label));
  const pickOpts = [['', '– von Hand eintragen –'], ...cands.map(c => [c.v, (c.fit ? '★ ' : '') + c.label])];
  const fields = [...(isNew && cands.length ? [['pick', `Gerät oder Fund auswählen (★ = ${esc(k.label)} erkannt)`, 'select', pickOpts]] : []),
    ['name', 'Bezeichnung'], ...k.fields.map(([key, label, ph, type]) => ['c_' + key, label, type || 'text', ph]),
    ['device_id', 'Gehört zu Gerät', 'select', devOpts()], ['enabled', 'Automatisch synchronisieren', 'check']];
  const val = {name: i.name, device_id: i.device_id, enabled: i.enabled ?? 1, pick: i.device_id ? 'd:' + i.device_id : ''};
  const avail = (i.config || {})._available;   // Home Assistant: nach dem ersten Abruf die Integrationen zur Auswahl
  if (avail) {
    fields.splice(fields.length - 2, 0, ['c_integrations', 'Integrationen übernehmen (Mehrfachauswahl)', 'multi', Object.entries(avail).map(([n, cnt]) => [n, `${n} (${cnt})`])]);
    val.c_integrations = (i.config || {}).integrations || [];
  }
  for (const [key, , ph] of k.fields) val['c_' + key] = (i.config || {})[key] ?? ph ?? '';
  openForm((isNew ? 'Neu: ' : '') + esc(k.label), fields, val, async data => {
    const body = {kind: i.kind, name: data.name, device_id: data.device_id, enabled: data.enabled, config: {}};
    for (const key in data) if (key.startsWith('c_')) body.config[key.slice(2)] = data[key];
    if ((data.pick || '').startsWith('f:')) body.device_id = (await api('POST', `/api/discoveries/${data.pick.slice(2)}/approve`)).ids[0];   // Fund wird dabei übernommen
    const id = isNew ? (await api('POST', '/api/integrations', body)).id : (await api('PUT', '/api/integrations/' + i.id, body), i.id);
    const r = await api('POST', `/api/integrations/${id}/sync`);
    setTimeout(() => toast(r.status, r.status.startsWith('Fehler')), 50);
  }, (isNew ? '' : `<button class="btn bad" type="button" data-act="delInteg" data-id="${i.id}">Anbindung löschen</button>`) + (k.help ? `<div class="hint" style="margin-top:12px;font-size:12.5px">${esc(k.help)}</div>` : ''), !!i.device_id && ui.sel === i.device_id);
  const pick = $('[name=pick]', panel);
  if (pick) pick.addEventListener('change', () => {
    const c = cands.find(x => x.v === pick.value), f = n => $(`[name=${n}]`, panel);
    if (!c) return;
    if (f('c_host')) f('c_host').value = i.kind === 'homeassistant' ? c.host || `http://${c.ip}:8123` : c.ip;
    if (f('c_url')) f('c_url').value = isLocal(c.ip) ? '' : `http://${c.ip}:2375`;   // HomeAtlas-Host selbst: über den Docker-Socket
    if (!f('name').value || f('name').dataset.auto) { f('name').value = c.name; f('name').dataset.auto = '1'; }
    f('device_id').value = c.v.startsWith('d:') ? c.v.slice(2) : '';
  });
}

Object.assign(hook, {renderBackups, renderInteg, renderPatch, renderServices, renderTasks});

export {jobAsk, jobOutput, SVC, TASKS, integForm, integPick, isLocal, lageHtml, patchPackages, publishForm, renderBackups, renderPatch, renderServices, renderTasks, svcForm, taskForm};
