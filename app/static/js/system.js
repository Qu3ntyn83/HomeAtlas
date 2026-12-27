// HomeAtlas – System: Konten, Schlüssel, Sicherungen, Einstellungen.
import {hook} from './zustand.js';
import {$, AREA_LABEL, PASSIVE, S, ago, api, esc, iconUrl, main, run, stamp, toast, typeIcon} from './kern.js';
import {openForm} from './panel.js';
// ------------------------------------------------------------ System
const ROLE = {read: 'Lesen', write: 'Ändern', admin: 'Admin'};
const roleOpts = cur => Object.entries(ROLE).map(([k, v]) => `<option value="${k}"${k === cur ? ' selected' : ''}>${v}</option>`).join('');
const fsize = b => b < 1024 ? b + ' B' : b < 1048576 ? (b / 1024).toFixed(0) + ' KB' : (b / 1048576).toFixed(1) + ' MB';
const BKR = {auto: 'täglich', manuell: 'von Hand', update: 'vor Update', restore: 'vor Wiederherstellen'};
function loadBackups() {
  api('GET', '/api/backups').then(r => {
    const box = $('#backups'); if (!box) return;
    box.className = '';
    box.innerHTML = r.backups.length ? `<div class="muted" style="font-size:12.5px;margin-bottom:4px">${r.backups.length} von höchstens ${r.keep} · zusammen ${fsize(r.total)}</div>` +
      r.backups.map(b => `<div class="rowl"><span class="mono" style="font-size:12.5px">${new Date(b.time * 1000).toLocaleString('de-DE', {dateStyle: 'short', timeStyle: 'short'})}</span>` +
        `<span class="pill">${esc(BKR[b.reason] || b.reason)}</span><span class="muted" style="font-size:12px">${fsize(b.size)}</span>` +
        `<span style="margin-left:auto;display:flex;gap:6px"><a class="btn sm" href="/api/backups/${encodeURIComponent(b.name)}" download>Herunterladen</a>` +
        `<button class="btn sm bad" data-act="backupDel" data-name="${esc(b.name)}">Löschen</button></span></div>`).join('')
      : '<span class="muted">Noch keine Sicherung vorhanden.</span>';
  }).catch(e => { const box = $('#backups'); if (box) box.textContent = e.message; });
}
let NOTI = null;
const NEV = {both: 'Ausfall und Wiederkehr', down: 'nur Ausfälle', up: 'nur Wiederkehr'};
function loadNotifiers() {
  api('GET', '/api/notifiers').then(r => {
    NOTI = r; const box = $('#notifiers'); if (!box) return;
    box.className = '';
    box.innerHTML = r.notifiers.length ? r.notifiers.map(n => {
      const scope = (n.areas.length ? n.areas.map(a => AREA_LABEL[a] || a).join(', ') : 'alle Bereiche') + ' · ' + NEV[n.events || 'both'];
      const quiet = n.quiet_from && n.quiet_to ? `Ruhe ${esc(n.quiet_from)}–${esc(n.quiet_to)}${n.quiet_areas.length ? ' für ' + n.quiet_areas.map(a => AREA_LABEL[a] || a).join(', ') : ''}${n.quiet ? ' · gerade Ruhezeit' : ''}${n.held ? ` · ${n.held} zurückgehalten` : ''}` : '';
      return `<div class="rowl"><span class="dot ${!n.enabled ? 'unknown' : (n.last_status || '').startsWith('Fehler') ? 'offline' : n.last_status ? 'online' : 'unknown'}"></span>` +
        `<div style="flex:1;min-width:0"><b>${esc(n.name)}</b> <span class="muted">${esc(r.kinds[n.kind].label)}${n.enabled ? '' : ' · aus'}</span>` +
        `<div class="muted" style="font-size:12px">${esc(scope)}${quiet ? ' · ' + quiet : ''}</div>` +
        ((n.last_status || '').startsWith('Fehler') ? `<div style="font-size:12px;color:var(--bad)">${esc(n.last_status)}</div>` : '') + '</div>' +
        `<button class="btn sm" data-act="notiTest" data-id="${n.id}">Test</button><button class="btn sm" data-act="notiEdit" data-id="${n.id}">Bearbeiten</button></div>`;
    }).join('') : '<span class="muted">Noch kein Ziel. Ohne Ziel zeigt die Überwachung Ausfälle nur hier an.</span>';
    $('#nadd').innerHTML = Object.entries(r.kinds).map(([k, v]) => `<button class="btn sm" data-act="notiNew" data-kind="${k}">+ ${esc(v.label)}</button>`).join('');
  }).catch(e => { const box = $('#notifiers'); if (box) box.textContent = e.message; });
}
function notiForm(n) {
  const k = NOTI.kinds[n.kind], isNew = !n.id;
  const areaOpts = Object.entries(AREA_LABEL).map(([a, l]) => [a, l]);
  const cf = k.fields.map(([key, label, def, kind]) => Array.isArray(kind) ? ['cfg_' + key, label, 'select', kind] : ['cfg_' + key, label, kind === 'password' ? 'password' : 'text', def || '']);
  const val = {name: n.name || k.label, enabled: n.enabled ?? 1, events: n.events || 'both', areas: n.areas || [], quiet_from: n.quiet_from || '', quiet_to: n.quiet_to || '',
    quiet_areas: n.quiet_areas || [], digest: n.digest ?? 1, updates: n.updates ?? 1};
  for (const [key, , def] of k.fields) val['cfg_' + key] = (n.config || {})[key] ?? (isNew ? def || '' : '');
  openForm(isNew ? 'Neues Ziel: ' + esc(k.label) : esc(n.name), [
    ['name', 'Name'], ...cf,
    ['areas', 'Bereiche (keiner gewählt = alle)', 'multi', areaOpts], ['events', 'Melden', 'select', Object.entries(NEV)],
    [['quiet_from', 'Ruhezeit von', 'time'], ['quiet_to', 'bis', 'time']],
    ['quiet_areas', 'Ruhezeit gilt für (keiner gewählt = alle Bereiche)', 'multi', areaOpts],
    ['updates', 'Auch verfügbare Updates melden (Firmware, Pakete)', 'check'],
    ['digest', 'Meldungen aus der Ruhezeit danach gesammelt schicken', 'check'], ['enabled', 'Aktiv', 'check'],
  ], val, async data => {
    const body = {kind: n.kind, config: {}};
    for (const [key, v] of Object.entries(data)) if (key.startsWith('cfg_')) body.config[key.slice(4)] = v; else body[key] = v;
    if (isNew) await api('POST', '/api/notifiers', body); else await api('PUT', '/api/notifiers/' + n.id, body);
    renderSystem();
  }, isNew ? '' : `<button class="btn bad" type="button" data-act="notiDel" data-id="${n.id}">Löschen</button>`);
}
function renderSystem() {
  const s = S.settings, admin = S.role === 'admin';
  const vals = f => { const d = {}; for (const el of f.elements) if (el.name) d[el.name] = el.value; return d; };
  let h = `<div class="page" style="max-width:760px"><div class="bar"><h2>System</h2></div>` +
    `<h3 class="faint" style="margin-top:0">Konto</h3><div class="box"><div class="rowl" style="border:0;padding:0 0 10px">Angemeldet als <b>${esc(S.user)}</b>` +
    `<span class="pill">${ROLE[S.role]}</span><button class="btn sm" style="margin-left:auto" data-act="logout">Abmelden</button></div><form class="f" id="pwf"><div class="two">` +
    `<label>Aktuelles Passwort<input name="current" type="password" autocomplete="current-password" required></label>` +
    `<label>Neues Passwort<input name="new" type="password" autocomplete="new-password" minlength="10" required></label></div>` +
    `<div class="acts" style="margin:0"><button class="btn">Passwort ändern</button></div></form></div>` +
    `<h3 class="faint" style="margin-top:24px">Startseite</h3><div class="box"><label class="ins-pick" style="margin:0"><span>Diese Seite öffnet sich nach dem Anmelden (gilt für diesen Browser)</span><select class="inp" id="startsel">${[['insights', 'Übersicht'], ['topo', 'Topologie'], ['services', 'Dienste'], ['tasks', 'Aufgaben'], ['patch', 'Patchstand'], ['monitor', 'Überwachung']].map(([k, l]) => `<option value="${k}"${(localStorage.getItem('homeatlas.start') || 'insights') === k ? ' selected' : ''}>${l}</option>`).join('')}</select></label></div>` +
    `<h3 class="faint" style="margin-top:24px">Gerätetypen &amp; Icons</h3><div class="box tsys"><div class="tprev">${S.types.filter(t => !t.hidden && !PASSIVE.has(t.key)).slice(0, 14).map(t => `<img src="${iconUrl(typeIcon(t.key))}" alt="" width="22" height="22" title="${esc(t.label)}">`).join('')}</div>` +
    `<p class="muted" style="margin:8px 0 12px;font-size:12.5px">${S.types.length} Typen, davon ${S.types.filter(t => t.custom).length} eigene · ${(S.icons || []).length} eigene Icons. Bezeichnung, Icon, Bereich und Erkennung anpassen, eigene Typen anlegen, Icons hochladen.</p>` +
    `<button class="btn" data-act="goTypes">Typen &amp; Icons verwalten</button></div>`;
  if (admin) h += `<h3 class="faint" style="margin-top:24px">Benutzerverwaltung</h3><div class="box"><div id="users" class="muted">lädt …</div>` +
    `<p class="muted" style="font-size:12.5px;margin:10px 0"><b>Lesen</b>: alles ansehen · <b>Ändern</b>: dokumentieren, scannen, Anbindungen pflegen · ` +
    `<b>Admin</b>: zusätzlich Benutzer, Einstellungen, Export</p><form class="f" id="uf"><div class="two">` +
    `<label>Neuer Benutzername<input name="username" autocomplete="off" autocapitalize="none" required></label>` +
    `<label>Recht<select name="role">${roleOpts('read')}</select></label></div>` +
    `<label>Passwort (mind. 10 Zeichen)<input name="password" type="password" autocomplete="new-password" minlength="10" required></label>` +
    `<div class="acts" style="margin:0"><button class="btn pri">Benutzer anlegen</button></div></form></div>` +
    `<h3 class="faint" style="margin-top:24px">Einstellungen</h3><div class="box"><form class="f" id="setf">` +
    `<label>Titel<input name="title" value="${esc(s.title)}"></label><div class="two"><label>Scan-Intervall (Minuten)<input name="scan_interval_min" type="number" min="5" value="${esc(s.scan_interval_min)}"></label>` +
    `<label>Sync-Intervall der Anbindungen (Minuten)<input name="sync_interval_min" type="number" min="1" value="${esc(s.sync_interval_min)}"></label></div>` +
    `<label>SNMP-Community für den Scan<input name="snmp_community" value="${esc(s.snmp_community)}"></label>` +
    `<div class="acts" style="margin:0"><button class="btn pri">Speichern</button></div></form></div>` +
    `<h3 class="faint" style="margin-top:24px">Benachrichtigungen</h3><div class="box"><div id="notifiers" class="muted">lädt …</div>` +
    `<div class="acts" id="nadd" style="margin:10px 0 0"></div>` +
    `<p class="muted" style="margin:10px 0 0;font-size:12.5px">Je Ziel lässt sich festlegen, aus welchen Bereichen es Meldungen bekommt und wann Ruhe ist. ` +
    `Meldungen aus der Ruhezeit kommen danach gesammelt, oder gar nicht.</p></div>` +
    `<h3 class="faint" style="margin-top:24px">Daten</h3><div class="box"><div class="acts" style="margin:0"><a class="btn" href="/api/export" download>Export (JSON)</a>` +
    `<button class="btn" data-act="pick" data-kind="restore">Export wiederherstellen</button><button class="btn" data-act="pick" data-kind="inventory">inventory.yaml importieren</button></div>` +
    `<p class="muted" style="margin:10px 0 0;font-size:12.5px">Der Export enthält die Zugangsdaten der Anbindungen im Klartext, also sicher aufbewahren. Der YAML-Import liest das Format von Goblinmine/homelab-diagram und legt die Einträge zusätzlich an. Wiederherstellen ersetzt alle Daten, vorher legt HomeAtlas automatisch eine Sicherung an.</p></div>`;
  if (admin) h += `<h3 class="faint" style="margin-top:24px">API-Schlüssel</h3><div class="box"><div id="apikeys" class="muted">lädt …</div>` +
    `<form class="f" id="keyf" style="margin-top:10px"><div class="two"><label>Name (wofür?)<input name="name" maxlength="60" placeholder="z. B. Melder Proxmox" required></label>` +
    `<label>Recht<select name="role"><option value="report">Melden: nur Meldungen abliefern</option><option value="read" selected>Lesen: alles ansehen</option><option value="write">Ändern: zusätzlich dokumentieren</option></select></label></div>` +
    `<label>Gültig für (Tage, leer = unbegrenzt)<input name="days" type="number" min="0" max="3650"></label>` +
    `<div class="acts" style="margin:0"><button class="btn pri">Schlüssel erzeugen</button></div></form><div id="newkey"></div>` +
    `<p class="muted" style="margin:10px 0 0;font-size:12.5px">Für Skripte und Werkzeuge, die ohne Anmeldung auf HomeAtlas zugreifen: <code>Authorization: Bearer &lt;Schlüssel&gt;</code>. Ein Schlüssel hat nie Admin-Rechte. Er wird nur einmal angezeigt.</p></div>` +
    `<h3 class="faint" style="margin-top:24px">Syslog-Empfang</h3><div class="box"><form class="f" id="syslogcf">` +
    `<label class="chk"><input type="checkbox" name="syslog_enabled"${S.settings.syslog_enabled === '1' ? ' checked' : ''}>Syslog von Netzwerkgeräten annehmen</label>` +
    `<div class="two"><label>UDP-Port<input name="syslog_port" type="number" min="1" max="65535" value="${esc(S.settings.syslog_port || '514')}"></label>` +
    `<label>Aufheben für (Tage)<input name="syslog_days" type="number" min="1" max="90" value="${esc(S.settings.syslog_days || '7')}"></label></div>` +
    `<div class="two"><label>Aufheben ab Stufe<select name="syslog_min_sev">${[[2, 'Kritisch'], [3, 'Fehler'], [4, 'Warnung'], [5, 'Hinweis'], [6, 'Info']].map(([v, l]) => `<option value="${v}"${String(S.settings.syslog_min_sev || '4') === String(v) ? ' selected' : ''}>${l}</option>`).join('')}</select></label>` +
    `<label>Nachricht schicken ab Stufe<select name="syslog_alert_sev">${[[-1, 'nie'], [1, 'Alarm'], [2, 'Kritisch'], [3, 'Fehler'], [4, 'Warnung']].map(([v, l]) => `<option value="${v}"${String(S.settings.syslog_alert_sev || '2') === String(v) ? ' selected' : ''}>${l}</option>`).join('')}</select></label></div>` +
    `<label>Muster, die immer aufgehoben und gemeldet werden (je Zeile: Name|Regex)<textarea name="syslog_patterns" rows="3" placeholder="Anmeldung fehlgeschlagen|login failed|authentication failure">${esc(S.settings.syslog_patterns || '')}</textarea></label>` +
    `<div class="acts" style="margin:0"><button class="btn pri">Speichern</button></div></form>` +
    `<p class="muted" style="margin:10px 0 0;font-size:12.5px" id="syslogst">Ab Werk aus. Gedacht für Geräte ohne Melder: Switches, Access Points, Firewall, NAS, USV. Dort als Syslog-Ziel die Adresse von HomeAtlas eintragen. HomeAtlas hebt nur auf, was mindestens die gewählte Stufe hat, höchstens 50.000 Zeilen, und ist kein Log-Archiv: Firewall-Logs gehören nicht hierher. Anzusehen unter Überwachung → Syslog und im Gerätepanel. Eine Änderung greift nach etwa 20 Sekunden.</p></div>` +
    `<h3 class="faint" style="margin-top:24px">Abfragen ins Internet</h3><div class="box"><div id="srcbox" class="muted">lädt …</div>` +
    `<p class="muted" style="margin:10px 0 0;font-size:12.5px">Ab Werk aus. Übertragen werden nur Produktnamen wie „debian“ und die Namen und Tags der Container-Images, keine Gerätedaten. Eingeschaltete Quellen fragt HomeAtlas einmal am Tag ab. Cloudflare schaltest du über die Anbindung.</p></div>` +
    `<h3 class="faint" style="margin-top:24px">Zugangsdaten</h3><div class="box"><div id="vaultbox" class="muted">lädt …</div></div>` +
    `<h3 class="faint" style="margin-top:24px">Protokoll</h3><div class="box"><div id="auditbox" class="muted">lädt …</div>` +
    `<p class="muted" style="margin:10px 0 0;font-size:12.5px">Hier steht, was HomeAtlas an anderen Systemen geändert hat (zum Beispiel DNS-Einträge) und wer es ausgelöst hat.</p></div>`;
  if (admin) h += `<h3 class="faint" style="margin-top:24px">Sicherungen</h3><div class="box"><form class="f" id="bkf"><div class="two">` +
    `<label>Tägliche Sicherung<select name="backup_enabled"><option value="1"${s.backup_enabled !== '0' ? ' selected' : ''}>an</option><option value="0"${s.backup_enabled === '0' ? ' selected' : ''}>aus</option></select></label>` +
    `<label>Uhrzeit (Stunde)<input name="backup_hour" type="number" min="0" max="23" value="${esc(s.backup_hour || '3')}"></label></div>` +
    `<label>Aufheben (Anzahl Sicherungen)<input name="backup_keep" type="number" min="1" max="365" value="${esc(s.backup_keep || '14')}"></label>` +
    `<div class="acts" style="margin:0"><button class="btn">Speichern</button><button class="btn pri" type="button" data-act="backupNow">Jetzt sichern</button></div></form>` +
    `<div id="backups" class="muted" style="margin-top:12px">lädt …</div>` +
    `<p class="muted" style="margin:10px 0 0;font-size:12.5px">Sicherungen enthalten Datenbank und eigene Icons. Die Zugangsdaten der Anbindungen sind darin verschlüsselt, der Schlüssel dazu ist nicht enthalten (siehe Zugangsdaten). Sie liegen in <code>data/backups</code>; dazu kommt je eine vor jedem Update und vor jedem Wiederherstellen. ` +
    `Zurückspielen: Container stoppen, <code>rm -f data/homeatlas.db-wal data/homeatlas.db-shm</code>, <code>tar -xzf data/backups/&lt;Datei&gt; -C data</code>, Container starten.</p></div>`;
  else if (S.role === 'write') h += `<h3 class="faint" style="margin-top:24px">Daten</h3><div class="box"><button class="btn" data-act="pick" data-kind="inventory">inventory.yaml importieren</button></div>`;
  main.innerHTML = h + `<p class="faint" style="font-size:12px;margin-top:18px">${S.devices.length} Geräte · ${S.links.length} Verbindungen · ${S.vlans.length} Netzwerke · ${S.racks.length} Racks<br><span class="mono">HomeAtlas ${esc(S.version)} · Build ${esc(S.build)}</span></p></div>`;
  $('#startsel').addEventListener('change', e => { try { localStorage.setItem('homeatlas.start', e.target.value); toast('Startseite gespeichert'); } catch (x) { toast('Der Browser erlaubt das Speichern nicht', true); } });
  $('#pwf').addEventListener('submit', async e => {
    e.preventDefault();
    try { await api('POST', '/api/auth/password', vals(e.target)); e.target.reset(); toast('Passwort geändert – andere Sitzungen wurden abgemeldet'); }
    catch (x) { toast(x.message, true); }
  });
  if (!admin) return;
  $('#uf').addEventListener('submit', async e => {
    e.preventDefault();
    try { await api('POST', '/api/auth/users', vals(e.target)); toast('Benutzer angelegt'); renderSystem(); } catch (x) { toast(x.message, true); }
  });
  $('#setf').addEventListener('submit', e => { e.preventDefault(); run(() => api('POST', '/api/settings/save', vals(e.target)), 'Gespeichert'); });
  $('#syslogcf').addEventListener('submit', e => { e.preventDefault(); const v = vals(e.target); v.syslog_enabled = e.target.elements.syslog_enabled.checked ? '1' : '0'; run(async () => { await api('POST', '/api/settings/save', v); await load(true); }, 'Gespeichert'); });
  api('GET', '/api/syslog?limit=1').then(r => { const p = $('#syslogst'); if (p && (r.status.running || r.status.error)) p.insertAdjacentHTML('afterbegin', r.status.running ? `<b class="lv ok">Empfang läuft auf UDP ${r.status.port}.</b> ` : `<b class="lv bad">${esc(r.status.error)}</b> `); }, () => {});
  $('#bkf').addEventListener('submit', e => { e.preventDefault(); run(() => api('POST', '/api/settings/save', vals(e.target)), 'Gespeichert'); });
  loadBackups(); loadNotifiers(); loadKeys(); loadVault(); loadAudit(); loadSources();
  $('#keyf').addEventListener('submit', async e => {
    e.preventDefault();
    try {
      const r = await api('POST', '/api/auth/keys', vals(e.target)); e.target.reset(); loadKeys(); loadAudit();
      $('#newkey').innerHTML = `<div class="memo" style="margin-top:10px"><b>Neuer Schlüssel, jetzt kopieren:</b><br><code id="newkeyval" style="user-select:all">${esc(r.token)}</code><div class="acts" style="margin:8px 0 0"><button class="btn sm" type="button" data-act="ipamCopy" data-v="${esc(r.token)}">Kopieren</button></div>Er wird nicht noch einmal angezeigt.</div>`;
    } catch (x) { toast(x.message, true); }
  });
  api('GET', '/api/auth/users').then(r => {
    const box = $('#users'); if (!box) return;
    box.className = '';
    box.innerHTML = r.users.map(u => `<div class="rowl" style="flex-wrap:wrap"><b>${esc(u.username)}</b><span class="muted" style="font-size:12px">zuletzt: ${ago(u.last_login)}</span>` +
      `<span style="margin-left:auto;display:flex;gap:6px;align-items:center">` + (u.id === r.me ? `<span class="pill">${ROLE[u.role]} · du</span>` : u.sso ?
        `<span class="pill" title="Konto und Recht kommen aus dem Login-Portal (Gruppen)">${ROLE[u.role]} · Login-Portal</span>` +
        `<button class="btn sm bad" data-act="delUser" data-id="${u.id}" data-name="${esc(u.username)}">Löschen</button>` :
        `<select class="inp usel" data-id="${u.id}" style="width:auto;padding:3px 6px;font-size:12.5px" aria-label="Recht von ${esc(u.username)}">${roleOpts(u.role)}</select>` +
        `<button class="btn sm" data-act="pwUser" data-id="${u.id}" data-name="${esc(u.username)}">Passwort</button>` +
        `<button class="btn sm bad" data-act="delUser" data-id="${u.id}" data-name="${esc(u.username)}">Löschen</button>`) + '</span></div>').join('');
    box.querySelectorAll('.usel').forEach(sel2 => sel2.addEventListener('change', async () => {
      try { await api('PUT', '/api/auth/users/' + sel2.dataset.id, {role: sel2.value}); toast('Recht geändert'); } catch (x) { toast(x.message, true); renderSystem(); }
    }));
  }).catch(() => {});
}

const KEYROLE = {report: 'Melden', read: 'Lesen', write: 'Ändern'};

const SRCHELP = {src_endoflife: 'Bis wann bekommt ein Betriebssystem noch Updates? Abgelaufene Systeme erscheinen im Patchstand.', src_registry: 'Gibt es zum Tag eines Container-Images ein neueres Abbild? Vergleicht die Prüfsumme mit der Registry (Docker Hub, ghcr.io und andere).'};
function loadSources() {
  api('GET', '/api/sources').then(r => {
    const box = $('#srcbox'); if (!box) return;
    box.className = '';
    box.innerHTML = Object.entries(r).map(([k, v]) => `<div class="rowl" style="flex-wrap:wrap;align-items:flex-start"><label class="chk" style="margin:0;flex:1;min-width:220px"><input type="checkbox" data-src="${k}"${v.enabled ? ' checked' : ''}><span><b>${esc(v.label)}</b><br><span class="muted" style="font-size:12.5px">${SRCHELP[k] || ''}</span>` +
      `${v.last ? `<br><span class="muted" style="font-size:12px">Zuletzt ${stamp(v.last)}: ${esc(v.result || '')}</span>` : ''}</span></label>` +
      `${v.enabled ? `<button class="btn sm" data-act="srcRun" data-k="${k}">Jetzt abfragen</button>` : ''}</div>`).join('');
    box.querySelectorAll('[data-src]').forEach(c => c.addEventListener('change', () => run(async () => { await api('POST', '/api/settings/save', {[c.dataset.src]: c.checked ? '1' : '0'}); loadSources(); }, c.checked ? 'Eingeschaltet' : 'Ausgeschaltet')));
  }).catch(() => {});
}
function loadKeys() {
  api('GET', '/api/auth/keys').then(r => {
    const box = $('#apikeys'); if (!box) return;
    box.className = r.length ? '' : 'muted';
    box.innerHTML = r.map(k => `<div class="rowl" style="flex-wrap:wrap"><b>${esc(k.name)}</b><span class="pill">${KEYROLE[k.role] || esc(k.role)}</span><span class="mono muted" style="font-size:12px">${esc(k.prefix || '')}…</span>` +
      `<span class="muted" style="font-size:12px">zuletzt benutzt: ${ago(k.last_used)}${k.expires ? ` · ${k.expires < S.now ? '<b style="color:var(--bad)">abgelaufen</b>' : 'gültig bis ' + stamp(k.expires)}` : ''}</span>` +
      `<button class="btn sm bad" style="margin-left:auto" data-act="delKey" data-id="${k.id}" data-name="${esc(k.name)}">Löschen</button></div>`).join('') || 'Noch keine Schlüssel.';
  }).catch(() => {});
}
function loadVault() {
  api('GET', '/api/auth/vault').then(r => {
    const box = $('#vaultbox'); if (!box) return;
    box.className = '';
    box.innerHTML = `<p style="margin:0 0 8px">Passwörter und Tokens der Anbindungen und Benachrichtigungen liegen verschlüsselt in der Datenbank. ` +
      (r.source === 'env' ? 'Der Schlüssel kommt aus der Umgebungsvariable <code>HOMEATLAS_SECRET_KEY</code>.' : 'Der Schlüssel liegt in <code>data/secret.key</code> und ist in Sicherungen nicht enthalten.') + '</p>' +
      (r.locked ? `<div class="memo" style="margin-bottom:8px"><b>${r.locked} ${r.locked === 1 ? 'Eintrag ist' : 'Einträge sind'} nicht lesbar.</b> Der Schlüssel passt nicht zu dieser Datenbank. Den alten Schlüssel zurückspielen oder die Zugangsdaten in den Anbindungen neu eintragen.</div>` : '') +
      (r.source === 'env' ? '' : `<p class="muted" style="font-size:12.5px;margin:0 0 8px">Ohne diesen Schlüssel sind die Zugangsdaten nach einer Wiederherstellung auf einem neuen Host verloren. Bewahre ihn getrennt von den Sicherungen auf, zum Beispiel im Passwortmanager.</p>` +
        `<form class="f" id="vaultf"><label>Zum Anzeigen dein Passwort<input name="password" type="password" autocomplete="current-password" required></label><div class="acts" style="margin:0"><button class="btn">Schlüssel anzeigen</button></div></form><div id="vaultkey"></div>`);
    const f = $('#vaultf'); if (!f) return;
    f.addEventListener('submit', async e => {
      e.preventDefault();
      try {
        const k = await api('POST', '/api/auth/vault/reveal', {password: f.elements.password.value}); f.reset(); loadAudit();
        $('#vaultkey').innerHTML = `<div class="memo" style="margin-top:10px"><code style="user-select:all;overflow-wrap:anywhere">${esc(k.key)}</code><div class="acts" style="margin:8px 0 0"><button class="btn sm" type="button" data-act="ipamCopy" data-v="${esc(k.key)}">Kopieren</button></div></div>`;
      } catch (x) { toast(x.message, true); }
    });
  }).catch(() => {});
}
function loadAudit() {
  api('GET', '/api/audit?limit=30').then(r => {
    const box = $('#auditbox'); if (!box) return;
    box.className = r.events.length ? '' : 'muted';
    box.innerHTML = r.events.map(e => `<div class="rowl" style="flex-wrap:wrap;align-items:baseline"><span class="dot ${e.ok ? 'online' : 'offline'}"></span><span class="mono muted" style="font-size:12px">${stamp(e.ts)}</span>` +
      `<span><b>${esc(e.action)}</b>${e.target ? ' · ' + esc(e.target) : ''}</span><span class="muted" style="font-size:12.5px">${esc(Object.entries(e.detail || {}).filter(([, v]) => v !== '' && v != null).map(([k, v]) => k + ': ' + v).join(', '))}</span>` +
      `<span class="muted" style="margin-left:auto;font-size:12px">${esc(e.actor || '')}</span>${e.ok ? '' : `<div style="flex-basis:100%;color:var(--bad);font-size:12.5px">${esc(e.error || 'fehlgeschlagen')}</div>`}</div>`).join('') || 'Noch keine Einträge.';
  }).catch(() => {});
}

Object.assign(hook, {renderSystem});

export {NOTI, loadAudit, loadBackups, loadKeys, loadNotifiers, loadSources, notiForm, renderSystem};
