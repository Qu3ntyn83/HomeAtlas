// HomeAtlas – Dashboard: Kennzahlen, Ausfallprüfung, letzte Änderungen.
import {hook, ui} from './zustand.js';
import {$, LK, S, STATUS, TYPES, api, dev, esc, icon, main, vlan, ro, stamp} from './kern.js';
import {comboize} from './auswahl.js';
import {lageHtml} from './dienste-patch-aufgaben.js';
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
// ------------------------------------------------------------ Lagebild: was gerade Handlung braucht
function lbHtml(lb) {
  if (!lb) return '';
  const edit = !ro(), ago = t => { const s = Math.max(0, lb.now - t); return s < 5400 ? Math.max(1, Math.round(s / 60)) + ' min' : s < 172800 ? Math.round(s / 3600) + ' h' : Math.round(s / 86400) + ' Tagen'; };
  const btns = x => {
    const b = [];
    if (x.kind === 'group') b.push(`<button class="btn sm${x.group === 'security' ? ' pri' : ''}" data-act="lbGo" data-view="patch">${x.group === 'reboot' ? 'Zum Patchstand' : 'Einspielen …'}</button>`);
    else if (x.kind === 'finds' || x.kind === 'task') b.push(`<button class="btn sm" data-act="lbGo" data-view="${x.view}">Ansehen</button>`);
    else {
      if (x.device_id) b.push(`<button class="btn sm" data-act="show" data-id="${x.device_id}">Gerät öffnen</button>`);
      else if (x.view) b.push(`<button class="btn sm" data-act="lbGo" data-view="${x.view}">Ansehen</button>`);
      if (edit && x.kind === 'check') b.push(`<button class="btn sm" data-act="ackCheck" data-id="${x.check_id}">Quittieren …</button>`);
      if (edit && x.kind === 'problem' && x.ack_key && x.device_id) b.push(`<button class="btn sm" data-act="lbAck" data-id="${x.device_id}" data-key="${esc(x.ack_key)}">Quittieren</button>`);
    }
    return b.join('');
  };
  const row = (x, lvl) => `<div class="lbrow"><span class="dot ${lvl === 'bad' ? 'offline' : 'warn'}"></span><span class="lbt"><b>${esc(x.title)}</b>` +
    `${x.detail || x.since ? `<small>${[x.since ? 'seit ' + ago(x.since) : '', esc(x.detail || '')].filter(Boolean).join(' · ')}</small>` : ''}</span><span class="lba">${btns(x)}</span></div>`;
  const calm = !lb.urgent.length && !lb.soon.length;
  let h = `<section class="lb"><div class="lbhead"><h2>${calm ? 'Alles in Ordnung' : 'Was braucht mich gerade?'}</h2><span class="muted">${lb.devices} Geräte${lb.affected ? `, ${lb.devices - lb.affected} ohne dringendes Problem` : calm ? ', nichts braucht dich' : ''}</span></div>`;
  if (lb.urgent.length) h += `<div class="lbbox bad"><div class="lbk">Dringend · ${lb.urgent.length}</div>${lb.urgent.map(x => row(x, 'bad')).join('')}</div>`;
  if (lb.soon.length) h += `<div class="lbbox"><div class="lbk warn">Bei Gelegenheit · ${lb.soon.length}</div>${lb.soon.map(x => row(x, 'warn')).join('')}</div>`;
  if (lb.more) h += `<p class="muted" style="font-size:12.5px;margin:0">${lb.more} weitere stehen unter Aufgaben.</p>`;
  const tiles = [];
  if (lb.running.length) tiles.push(['Läuft gerade', lb.running.map(j => `${j.action === 'update' ? 'Update' : 'Neustart'} auf ${esc(j.device)}, ${j.status === 'pending' ? 'wartet' : 'seit ' + ago(j.since)}`).join('<br>'), '']);
  if (lb.maint.length) tiles.push(['In Wartung', lb.maint.slice(0, 3).map(m => `${esc(m.device)} bis ${stamp(m.until).replace(/^.*?, ?/, '')}`).join('<br>') + (lb.maint.length > 3 ? `<br>und ${lb.maint.length - 3} weitere` : ''), '']);
  if (lb.backup) tiles.push(['Sicherungen', lb.backup.bad || lb.backup.warn ? `${lb.backup.bad + lb.backup.warn} mit Problem, ${lb.backup.ok} in Ordnung` : `alle ${lb.backup.ok} in Ordnung${lb.backup.last_ok ? ', zuletzt vor ' + ago(lb.backup.last_ok) : ''}`, lb.backup.bad ? 'bad' : lb.backup.warn ? 'warn' : 'ok']);
  if (tiles.length) h += `<div class="lbtiles">${tiles.map(([k, v, c]) => `<div class="lbtile"><span class="muted">${k}</span><div class="${c ? 'lv ' + c : ''}">${v}</div></div>`).join('')}</div>`;
  return h + '</section>';
}

async function renderInsights(keep) {
  const generation = ++insightsGeneration;
  if (keep !== true || !$('.lb', main)) main.innerHTML = '<div class="page"><h2>Dashboard</h2><p class="muted">Lade Infrastruktur…</p></div>';
  try {
    const [d,h,lg,lb] = await Promise.all([api('GET','/api/insights/dashboard'),api('GET','/api/insights/history?limit=200'),api('GET','/api/lage').catch(() => null),api('GET','/api/lagebild').catch(() => null)]);
    if (ui.view !== 'insights' || generation !== insightsGeneration) return;
    const name = id => S.devices.find(x => x.id === id)?.name || 'Gerät #' + id;
    const cards = [['Geräte',d.devices],['Online',d.statuses.online || 0],['Offline',d.statuses.offline || 0],['Weitere Status',d.devices-(d.statuses.online||0)-(d.statuses.offline||0)],['Neue Funde',d.pending_discoveries],['Doppelte IPs',d.duplicate_ips.length]];
    const pickable = S.devices.filter(x => x.type !== 'group').sort((a, b) => a.name.localeCompare(b.name, 'de'));
    const off = pickable.filter(x => x.status === 'offline').slice(0, 6);
    if (insPick && !dev(+insPick)) insPick = '';
    const top = main.scrollTop;
    main.innerHTML = '<div class="page">' + lbHtml(lb) + '<div class="bar" style="margin-top:26px"><h2>Dashboard</h2><button class="btn" id="ins-refresh">Aktualisieren</button></div><div class="ins-grid">'+cards.map(([label,value])=>'<div class="ins-card"><span class="muted">'+esc(label)+'</span><strong>'+esc(String(value))+'</strong></div>').join('')+'</div>' + (lg && lg.areas.length ? '<h3 class="faint" style="margin:6px 0 8px">Lage nach Bereich</h3>' + lageHtml(lg) : '') + '<section class="ins-card"><h3>Potenzielle IP-Konflikte</h3>'+ (d.duplicate_ips.map(x=>'<p>'+esc(x.ip)+' · '+esc(x.device_ids.map(name).join(', '))+'</p>').join('') || '<p class="muted">Keine doppelten IPs gefunden.</p>')+'</section>' +
      '<section class="ins-card"><h3>Was passiert, wenn ein Gerät ausfällt?</h3><p class="muted">Wähle ein Gerät aus. HomeAtlas zeigt, was mit ausfällt und was die Verbindung verliert.</p>' +
      '<label class="ins-pick"><span>Gerät</span><select id="ins-device" class="inp"><option value="">Gerät auswählen …</option>' + pickable.map(x => `<option value="${Number(x.id)}"${String(x.id) === insPick ? ' selected' : ''}>${esc([x.name, TYPES[x.type], x.ip].filter(Boolean).join(' · '))}</option>`).join('') + '</select></label>' +
      (off.length ? '<p class="ins-off"><span class="muted">Gerade nicht erreichbar:</span> ' + off.map(x => `<button class="btn sm" data-inspick="${x.id}"><span class="dot offline"></span> ${esc(x.name)}</button>`).join(' ') + '</p>' : '') +
      '<div id="ins-impact" aria-live="polite"></div></section>' +
      '<section class="ins-card"><h3>Letzte Änderungen</h3><div id="ins-hist">' + insHistory(h.events) + '</div></section></div>';
    if (keep === true) main.scrollTop = top;
    $('#ins-refresh').onclick = () => renderInsights();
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
  } catch(err) { if(ui.view==='insights' && generation===insightsGeneration) main.textContent='Dashboard: '+err.message; }
}

Object.assign(hook, {renderInsights});
