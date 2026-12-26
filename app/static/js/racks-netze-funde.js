// HomeAtlas – Racks, Netzwerke und Funde.
import {hook, ui} from './zustand.js';
import {$, BANDS, NOROOM, PASSIVE, S, SECS, STATUS, TYPES, addrsOf, ago, api, bt, dev, esc, icon, iconUrl, inVlan, int2ip, ip2int, main, match, multi, onShelf, panel, ro, roomOf, run, searchBox, shelfOf, toast, typeIcon, vcol, vlan, vtag} from './kern.js';
import {openForm, ppMap, ppTitle, ppUsed, showDevice, vlanOpts} from './panel.js';
// ------------------------------------------------------------ Racks
const UH = 28;
function rackBlock(d, r) {
  const hh = d.rack_height || 1, pos = `top:${(r.units - (d.rack_u + hh - 1)) * UH + 1}px;height:${hh * UH - 2}px`;
  if (d.type === 'patchpanel') {
    const n = Math.min(96, Math.max(0, +(d.meta || {}).ports_n || 24)), perRow = hh > 1 && n > 24 ? Math.ceil(n / 2) : n;
    const pm = ppMap(d), used = Object.keys(pm).filter(k => ppUsed(pm[k])).length;
    return `<div class="rdev ph pp" data-id="${d.id}" style="${pos}" title="${esc(d.name)} · ${n} Ports${used ? ` · ${used} belegt` : ''}"><b>${esc(d.name)}</b>` +
      `<span class="pports" style="grid-template-columns:repeat(${perRow},1fr)">${Array.from({length: n}, (_, i) => { const e = pm[i + 1];
        return ppUsed(e) ? `<i class="u" title="${esc(ppTitle(i + 1, e))}"></i>` : '<i></i>'; }).join('')}</span></div>`;
  }
  if (d.type === 'shelf') {
    const on = onShelf(d.id);
    return `<div class="rdev ph sh" data-id="${d.id}" style="${pos}"><b>${esc(d.name)}</b><span class="ip">${on.length ? esc(on.map(x => x.name).join(' · ')) : 'leer'}</span></div>`;
  }
  if (PASSIVE.has(d.type)) return `<div class="rdev ph ${d.type === 'blank' ? 'bl' : 'cm'}" data-id="${d.id}" style="${pos}"><b>${esc(d.name)}</b></div>`;
  return `<div class="rdev" data-id="${d.id}" style="--c:${esc(vcol(d.vlan_id))};${pos}">` +
    `<img src="${icon(d)}" alt=""><span class="dot ${d.status}"></span><b>${esc(d.name)}</b><span class="ip">${esc(d.ip || d.model || '')}</span></div>`;
}
function renderRacks() {
  const free = S.devices.filter(d => !d.parent_id && !d.rack_id && !shelfOf(d) && !['internet', 'client', 'iot', 'workstation', 'group', 'light', 'plug', 'sensor', 'thermostat', 'blind', 'lock', 'vacuum', 'camera', 'speaker', 'tv', 'smartphone', 'tablet'].includes(bt(d.type)));
  let h = `<div class="page" style="max-width:none"><div class="bar"><h2>Racks</h2><button class="btn pri" data-act="newRack">+ Rack</button>` +
    `<span class="muted">Ziehen verschiebt · freie Höheneinheit antippen zum Einbauen von Geräten, Patchpanels, Rackböden und Blenden</span></div>`;
  if (!S.racks.length) h += '<div class="hint">Noch kein Rack angelegt.</div>';
  h += '<div class="racks">' + S.racks.map(r => {
    const ds = S.devices.filter(d => d.rack_id === r.id && d.rack_u);
    let rows = '';
    for (let u = 1; u <= r.units; u++) {
      const t = (r.units - u) * UH;
      rows += `<span class="un" style="top:${t}px">${u}</span><span class="un r" style="top:${t}px">${u}</span>`;
    }
    const used = ds.reduce((a, d) => a + (d.rack_height || 1), 0);
    return `<div class="rack"><div class="rh"><b>${esc(r.name)}</b><span class="muted">${esc(r.location || '')} · ${used}/${r.units} HE belegt</span>` +
      `<button class="btn sm" style="margin-left:auto" data-act="editRack" data-id="${r.id}">✎</button></div>` +
      `<div class="rbody" data-rack="${r.id}" data-units="${r.units}" style="height:${r.units * UH + 4}px">${rows}${ds.map(d => rackBlock(d, r)).join('')}</div></div>`;
  }).join('');
  if (S.racks.length) h += `<div class="unracked"><div class="rh"><b>Nicht eingebaut</b></div>` +
    (free.map(d => `<div class="rowl"><img src="${icon(d)}" width="18" height="18" alt=""><a href="#" data-act="show" data-id="${d.id}">${esc(d.name)}</a>` +
      `<span class="muted" style="margin-left:auto">${esc(TYPES[d.type] || '')}</span></div>`).join('') || '<span class="muted">alles eingebaut</span>') + '</div>';
  main.innerHTML = h + '</div></div>';
  main.querySelectorAll('.rbody').forEach(bindRack);
}
function bindRack(body) {
  const units = +body.dataset.units, rid = +body.dataset.rack;
  const occupied = (u, hh, skip) => S.devices.some(d => d.rack_id === rid && d.id !== skip && d.rack_u && u < d.rack_u + (d.rack_height || 1) && d.rack_u < u + hh);
  body.addEventListener('click', e => {
    if (ro() || e.target.closest('.rdev')) return;
    const u = units - Math.floor((e.clientY - body.getBoundingClientRect().top) / UH);
    if (u < 1 || u > units || occupied(u, 1)) return;
    const free = S.devices.filter(d => !d.parent_id && !d.rack_id && !shelfOf(d) && d.type !== 'group');
    // Erst die Art wählen (ohne Vorauswahl), dann erscheinen nur die dazu passenden Felder
    const WHAT = [['', '– bitte wählen –'], ...(free.length ? [['device', 'Vorhandenes Gerät']] : []), ['patchpanel', 'Patchpanel'], ['shelf', 'Rackboden'],
      ['blank', 'Blende'], ['cablemgmt', 'Kabelführung']];
    openForm(`Einbauen in HE ${u}`, [['what', 'Was soll hier rein?', 'select', WHAT], ['id', 'Gerät', 'select', free.map(d => [d.id, d.name])],
      ['pname', 'Bezeichnung', 'text', 'z. B. Patchpanel EG'], ['ports_n', 'Anzahl Ports', 'number'], ['rack_height', 'Höhe in HE', 'number']],
      {rack_height: 1, ports_n: 24, what: ''},
      async data => {
        if (!data.what) throw new Error('Bitte erst wählen, was eingebaut wird');
        const hh = Math.max(1, +data.rack_height || 1);
        if (u + hh - 1 > units || occupied(u, hh)) throw new Error('Dort ist nicht genug Platz');
        if (data.what === 'device') await api('PUT', '/api/devices/' + data.id, {rack_id: rid, rack_u: u, rack_height: hh});
        else await api('POST', '/api/devices', {name: data.pname || TYPES[data.what], type: data.what, rack_id: rid, rack_u: u, rack_height: hh,
          meta: data.what === 'patchpanel' ? {ports_n: Math.min(96, Math.max(1, +data.ports_n || 24))} : {}});
      });
    const f = n => $(`[name=${n}]`, panel), show = (n, on) => { f(n).closest('label').hidden = !on; };
    const sync = () => { const w = f('what').value; show('id', w === 'device'); show('pname', w && w !== 'device'); show('ports_n', w === 'patchpanel'); show('rack_height', !!w); };
    f('what').addEventListener('change', sync); sync();
  });
  body.querySelectorAll('.rdev').forEach(el => {
    let sy = null, top0 = 0, moved = false;
    el.addEventListener('pointerdown', e => { sy = e.clientY; top0 = parseFloat(el.style.top); moved = false; el.setPointerCapture(e.pointerId); });
    el.addEventListener('pointermove', e => {
      if (sy == null) return;
      if (ro() || (!moved && Math.abs(e.clientY - sy) < 5)) return;
      moved = true; ui.busy = true; el.classList.add('drag'); el.style.top = (top0 + e.clientY - sy) + 'px';
    });
    el.addEventListener('pointerup', () => {
      if (sy == null) return;
      sy = null; ui.busy = false; el.classList.remove('drag');
      const d = dev(+el.dataset.id), hh = d.rack_height || 1;
      if (!moved) return showDevice(d.id);
      const u = Math.min(units - hh + 1, Math.max(1, units - Math.round((parseFloat(el.style.top) - 1) / UH) - hh + 1));
      if (u === d.rack_u || occupied(u, hh, d.id)) { if (u !== d.rack_u) toast('Platz ist belegt', true); return renderRacks(); }
      run(() => api('PUT', '/api/devices/' + d.id, {rack_u: u}));
    });
  });
}

// ------------------------------------------------------------ Netzwerke
ui.netMode = 'grid'; let netQ = ''; let netVlan = ''; ui.netSort = {k: 'ip', dir: 1}; let findQ = '';

function netRows() {
  const rows = [];
  for (const d of S.devices) {
    const base = {id: d.id, name: d.name, type: TYPES[d.type] || d.type, hostname: d.hostname || '', room: roomOf(d) === NOROOM ? '' : roomOf(d)};
    const multi = addrsOf(d).length && d.meta.up0 !== undefined;
    if (d.ip) rows.push({...base, ip: d.ip, mac: d.mac || '', vendor: d.vendor || '', vlan_id: d.vlan_id,
      status: multi ? (d.meta.up0 ? 'online' : 'offline') : d.status || 'unknown', seen: d.last_seen});
    for (const a of addrsOf(d)) if (a.ip) rows.push({...base, name: d.name + (a.label ? ' · ' + a.label : ''), ip: a.ip, mac: a.mac || '', vendor: a.vendor || '',
      vlan_id: a.vlan_id, hostname: a.hostname || '', status: a.up === true ? 'online' : a.up === false ? 'offline' : 'unknown', seen: a.last_seen});
  }
  for (const f of S.discoveries.filter(x => x.state === 'pending')) rows.push({find: f.id, name: '', type: TYPES[(f.guess || {}).type] || '', hostname: f.hostname || '',
    ip: f.ip, mac: f.mac || '', vendor: f.vendor || '', vlan_id: f.vlan_id, status: 'pending', seen: f.last_seen});
  return rows;
}

function netFiltered() {
  const k = ui.netSort.k, key = r => k === 'ip' ? (/^\d+\.\d+\.\d+\.\d+$/.test(r.ip) ? ip2int(r.ip) : 0) : k === 'seen' ? (r.seen || 0) :
    k === 'vlan' ? ((vlan(r.vlan_id) || {}).vid ?? 99999) : String(r[k] || '').toLowerCase();
  return netRows().filter(r => (!netVlan || String(r.vlan_id) === netVlan) &&
    match(netQ, r.ip, r.name, r.hostname, r.type, r.room, r.mac, r.vendor, STATUS[r.status], (vlan(r.vlan_id) || {}).name, vtag(vlan(r.vlan_id))))
    .sort((a, b) => { const x = key(a), y = key(b); return (x < y ? -1 : x > y ? 1 : 0) * ui.netSort.dir; });
}
function netTable() {
  const rows = netFiltered(), cols = [['status', 'Status'], ['ip', 'IP-Adresse'], ['name', 'Gerät'], ['hostname', 'Hostname'], ['type', 'Typ'], ['room', 'Raum'], ['mac', 'MAC'],
    ['vendor', 'Hersteller'], ['vlan', 'Netzwerk'], ['seen', 'Zuletzt gesehen']];
  return `<div class="muted" style="font-size:12.5px;margin-bottom:8px">${rows.length} ${rows.length === 1 ? 'Adresse' : 'Adressen'}</div><div class="tscroll"><table class="t sortable"><tr><th style="width:28px"><input type="checkbox" data-act="rowAll" aria-label="Alle auswählen"></th>` +
    cols.map(([k, l]) => `<th data-act="netSort" data-k="${k}" aria-sort="${ui.netSort.k === k ? (ui.netSort.dir > 0 ? 'ascending' : 'descending') : 'none'}">${l}${ui.netSort.k === k ? (ui.netSort.dir > 0 ? ' ▲' : ' ▼') : ''}</th>`).join('') + '</tr>' +
    (rows.map(r => { const v = vlan(r.vlan_id);
      return `<tr class="clk" ${r.find ? 'data-act="goFinds"' : `data-act="show" data-id="${r.id}"`}><td>${r.find ? '' : `<input type="checkbox" data-act="rowSel" data-id="${r.id}"${multi.has(r.id) ? ' checked' : ''} aria-label="${esc(r.name)} auswählen">`}</td><td><span class="dot ${r.status === 'pending' ? 'pending' : r.status}"></span> ${STATUS[r.status]}</td>` +
        `<td class="mono">${esc(r.ip)}</td><td>${r.find ? '<span class="muted">– noch nicht dokumentiert –</span>' : `<b>${esc(r.name)}</b>`}</td><td class="mono">${esc(r.hostname)}</td><td>${esc(r.type)}</td><td>${esc(r.room || '')}</td>` +
        `<td class="mono">${esc(r.mac)}</td><td>${esc(r.vendor)}</td><td>${v ? `<span style="color:${esc(v.color)}">${esc(v.vid != null ? vtag(v) + ' · ' + v.name : v.name)}</span>` : ''}</td><td>${r.seen ? 'vor ' + ago(r.seen) : ''}</td></tr>`; }).join('') ||
      `<tr><td colspan="${cols.length + 1}" class="muted">Keine Treffer.</td></tr>`) + '</table></div>';
}
function netGrid() {
  const byIp = new Map();
  for (const d of S.devices) {
    for (const a of addrsOf(d)) if (a.ip) byIp.set(a.ip, {id: d.id, name: d.name + (a.label ? ' · ' + a.label : ''), status: a.up === true ? 'online' : a.up === false ? 'offline' : 'unknown'});
  }
  for (const d of S.devices) if (d.ip) byIp.set(d.ip, addrsOf(d).length && d.meta.up0 !== undefined ? {id: d.id, name: d.name, status: d.meta.up0 ? 'online' : 'offline'} : d);
  const pend = new Map(S.discoveries.filter(d => d.state === 'pending').map(d => [d.ip, d]));
  let h = '<div class="cards">';
  for (const v of S.vlans.filter(v => match(netQ, vtag(v), v.name, v.subnet, v.note, v.gateway))) {
    const devs = S.devices.filter(d => inVlan(d, v.id));
    let grid = '';
    const m = /^(\d+\.\d+\.\d+\.\d+)\/(\d+)$/.exec(v.subnet || '');
    if (m && +m[2] >= 22 && +m[2] <= 30) {
      const size = 2 ** (32 - +m[2]), base = (ip2int(m[1]) >>> 0) & ~(size - 1);
      for (let i = 0; i < size; i++) {
        const ip = int2ip((base + i) >>> 0), d = byIp.get(ip), p = pend.get(ip);
        const cls = d ? 'd ' + (d.status || 'unknown') : p ? 'd pending' : '';
        grid += `<i class="${cls}${ip === v.gateway ? ' gw' : ''}" title="${ip}${d ? ' · ' + esc(d.name) : p ? ' · neu gefunden' : ''}"` +
          (d ? ` data-act="show" data-id="${d.id}"` : p ? ' data-act="goFinds"' : '') + '></i>';
      }
      grid = `<div class="ipgrid">${grid}</div>`;
    }
    h += `<div class="box net" style="--c:${esc(v.color)}"><div class="hd"><span class="tag">${esc(vtag(v))}</span><b>${esc(v.name)}</b><span class="sub">${esc(v.subnet || '')}</span></div>` +
      `<div class="muted" style="font-size:12.5px">${esc(v.note || '')}${v.gateway ? ' · Gateway ' + esc(v.gateway) : ''}</div>${grid}` +
      `<div class="keyrow"><span>${devs.length} Geräte · ${devs.filter(d => d.status === 'online').length} online</span>` +
      `<span>${v.scan ? 'Auto-Scan an' : 'Auto-Scan aus'} · letzter Scan: ${ago(v.last_scan)}</span></div>` +
      `<div class="acts" style="margin-bottom:0"><button class="btn sm" data-act="scan" data-id="${v.id}"${v.subnet && !S.scanner.running ? '' : ' disabled'}>Jetzt scannen</button>` +
      `<button class="btn sm" data-act="editVlan" data-id="${v.id}">Bearbeiten</button></div></div>`;
  }
  h += '</div>' + (S.vlans.length ? `<div class="keyrow"><span><i style="background:var(--ok)"></i>online</span><span><i style="background:var(--bad)"></i>offline</span>` +
    `<span><i style="background:var(--faint)"></i>dokumentiert, Status unbekannt</span><span><i style="background:var(--warn)"></i>neu gefunden</span><span><i style="background:#161f2b"></i>frei</span></div>` :
    '<div class="hint">Lege dein erstes Netz an (z. B. 192.168.178.0/24) und aktiviere den Auto-Scan.</div>');
  return h;
}
function wlanSection() {
  const ws = S.wlans.filter(w => match(netQ, w.ssid, w.band, w.security, w.note, (vlan(w.vlan_id) || {}).name, (w.aps || []).map(a => (dev(a) || {}).name).join(' ')));
  return `<div class="bar" style="margin-top:28px"><h2>WLAN</h2><button class="btn pri" data-act="newWlan">+ WLAN</button><span class="muted">${S.wlans.length} SSIDs</span></div>` +
    (ws.length ? '<div class="cards">' + ws.map(w => { const v = vlan(w.vlan_id), aps = (w.aps || []).map(dev).filter(Boolean);
      const clients = S.links.filter(l => l.kind === 'wlan' && l.wlan_id === w.id).length;
      return `<div class="box net" style="--c:${esc(v ? v.color : '#5d6a7c')}"><div class="hd"><span class="tag">SSID</span><b class="mono">${esc(w.ssid)}</b><span class="sub">${esc(w.band || '')}</span></div>` +
        `<div class="muted" style="font-size:12.5px;margin:3px 0 8px">${v ? `<span style="color:${esc(v.color)}">${esc(v.vid != null ? vtag(v) + ' · ' + v.name : v.name)}</span>` : 'kein Netzwerk zugeordnet'}` +
        `${w.security ? ' · ' + esc(w.security) : ''}${w.note ? ' · ' + esc(w.note) : ''}</div>` +
        `<div style="display:flex;flex-wrap:wrap;gap:5px">${aps.map(a => `<a class="pill" href="#" data-act="show" data-id="${a.id}"><span class="dot ${a.status}" style="width:7px;height:7px;margin-right:5px"></span>${esc(a.name)}</a>`).join('') || '<span class="muted" style="font-size:12.5px">noch keinem Access Point zugeordnet</span>'}</div>` +
        `<div class="keyrow"><span>${aps.length} Access Points · ${clients} dokumentierte WLAN-Verbindungen</span></div>` +
        `<div class="acts" style="margin-bottom:0"><button class="btn sm" data-act="editWlan" data-id="${w.id}">Bearbeiten</button></div></div>`; }).join('') + '</div>' :
      `<div class="hint">${S.wlans.length ? 'Keine Treffer.' : 'Lege deine SSIDs an und ordne sie einem Netzwerk und den Access Points zu. Die SSIDs erscheinen dann auf den AP-Karten in der Topologie.'}</div>`);
}
function wlanForm(w) {
  const isNew = !w.id, aps = S.devices.filter(d => !['app', 'service', 'internet', 'container', 'vm', 'client', 'smartphone', 'tablet'].includes(bt(d.type)))
    .sort((a, b) => (b.type === 'ap') - (a.type === 'ap') || a.name.localeCompare(b.name)).map(d => [d.id, d.name + (d.type === 'ap' ? '' : ' (' + (TYPES[d.type] || d.type) + ')')]);
  openForm(isNew ? 'Neues WLAN' : esc(w.ssid), [['ssid', 'SSID (Name des WLANs)'], ['vlan_id', 'Netzwerk / VLAN', 'select', vlanOpts()],
    [['band', 'Band', 'select', [['', '–'], ...BANDS.map(b => [b, b])]], ['security', 'Verschlüsselung', 'select', [['', '–'], ...SECS.map(b => [b, b])]]],
    ['aps', 'Ausgestrahlt von (Mehrfachauswahl)', 'multi', aps], ['note', 'Notiz (z. B. Gäste, nur IoT)']], isNew ? {aps: []} : w, async data => {
    if (!data.ssid) throw new Error('SSID fehlt');
    if (isNew) await api('POST', '/api/wlans', data); else await api('PUT', '/api/wlans/' + w.id, data);
  }, isNew ? '' : `<button class="btn bad" type="button" data-act="delWlan" data-id="${w.id}">Löschen</button>`, !!ui.sel);
}
function fillNets() {
  const b = $('#netbody'); if (b) b.innerHTML = ui.netMode === 'table' ? netTable() : netGrid();
  const w = $('#wlanbody'); if (w) w.innerHTML = wlanSection();
}
function renderNets() {
  main.innerHTML = `<div class="page"><div class="bar"><h2>Netzwerke &amp; VLANs</h2><button class="btn pri" data-act="newVlan">+ Netzwerk</button>` +
    `<span class="seg"><button class="btn sm${ui.netMode === 'grid' ? ' on' : ''}" data-act="netMode" data-m="grid">Raster</button><button class="btn sm${ui.netMode === 'table' ? ' on' : ''}" data-act="netMode" data-m="table">Tabelle</button></span>` +
    `<span class="grow"></span><span class="muted">Auto-Scan alle ${esc(S.settings.scan_interval_min)} min</span></div>` +
    `<div class="bar">${searchBox('netq', netQ, ui.netMode === 'table' ? 'Suchen: IP, Name, MAC, Hersteller …' : 'Netzwerk suchen …')}` +
    (ui.netMode === 'table' ? `<select class="inp" id="netv" style="width:auto" aria-label="Netzwerk filtern"><option value="">Alle Netzwerke</option>${S.vlans.map(v => `<option value="${v.id}"${String(v.id) === netVlan ? ' selected' : ''}>${esc(v.vid != null ? vtag(v) + ' · ' + v.name : v.name)}</option>`).join('')}</select>` +
      `<button class="btn" data-act="netCsv">CSV</button>` : '') + '</div>' +
    (S.scanner.privileged ? '' : '<div class="hint" style="margin-bottom:14px">Der Container läuft ohne Root-Rechte – MAC-Adressen und Hersteller werden so nicht erkannt.</div>') +
    '<div id="netbody"></div><div id="wlanbody"></div></div>';
  fillNets();
  $('#netq').addEventListener('input', e => { netQ = e.target.value; fillNets(); });
  if ($('#netv')) $('#netv').addEventListener('change', e => { netVlan = e.target.value; fillNets(); });
}
function vlanForm(v, after) {
  const isNew = !v.id;
  openForm(isNew ? 'Neues Netzwerk' : esc(v.name), [
    [['name', 'Name'], ['vid', 'VLAN-ID (leer = untagged)', 'number']], [['subnet', 'Subnetz (CIDR)', 'text', '192.168.178.0/24'], ['gateway', 'Gateway']],
    [['color', 'Farbe', 'color'], ['scan', 'Automatisch scannen', 'check']], ['note', 'Regel / Notiz'],
  ], isNew ? {color: '#58a6ff', scan: 1, ...v} : v, async data => {
    if (!data.name) throw new Error('Name fehlt');
    if (isNew) await api('POST', '/api/vlans', data); else await api('PUT', '/api/vlans/' + v.id, data);
    if (after) setTimeout(after, 0);
  }, isNew ? '' : `<button class="btn bad" type="button" data-act="delVlan" data-id="${v.id}">Löschen</button>`);
}

// ------------------------------------------------------------ Funde
// „Nicht mehr gesehen“: Geräte mit letzter Sichtung vor mehr als N Tagen. Nie gesehene (nur dokumentierte) zählen nicht.
const staleDays = () => { try { return +localStorage.getItem('homeatlas.staledays') || 30; } catch (e) { return 30; } };
function staleList() {
  const lim = S.now - staleDays() * 86400;
  const devs = S.devices.filter(d => d.last_seen && d.last_seen < lim && d.status !== 'online' && d.type !== 'group' && !PASSIVE.has(d.type))
    .sort((a, b) => a.last_seen - b.last_seen);
  const kept = devs.filter(d => (d.meta || {}).stale_keep), open = devs.filter(d => !(d.meta || {}).stale_keep);
  const finds = S.discoveries.filter(d => d.last_seen && d.last_seen < lim).sort((a, b) => a.last_seen - b.last_seen);
  return {open, kept, finds};
}
function staleHtml() {
  const {open, kept, finds} = staleList(), days = staleDays(), w = !ro();
  const kids = d => S.devices.filter(x => x.parent_id === d.id).length;
  const row = (d, keep) => `<div class="rowl"><img src="${icon(d)}" width="18" height="18" alt=""><a href="#" data-act="show" data-id="${d.id}">${esc(d.name)}</a>` +
    `<span class="mono muted" style="font-size:12px">${esc(d.ip || d.mac || '')}</span><span class="muted" style="font-size:12px">zuletzt gesehen: ${ago(d.last_seen)}` +
    `${d.source && d.source !== 'manual' ? ' · ' + esc((S.kinds[d.source] || {}).label || d.source) : ''}${kids(d) ? ` · ${kids(d)} darunter` : ''}</span>` +
    (w ? `<span style="margin-left:auto;display:flex;gap:6px">${keep ? `<button class="btn sm" data-act="staleDo" data-op="unkeep" data-id="${d.id}">Wieder prüfen</button>` :
      `<button class="btn sm" data-act="staleDo" data-op="keep" data-id="${d.id}" title="Nicht mehr als veraltet zeigen, z. B. bei Saisongeräten">Behalten</button>`}` +
      `<button class="btn sm bad" data-act="staleDo" data-op="delete" data-id="${d.id}">Löschen</button></span>` : '') + '</div>';
  let h = `<h3 class="faint" style="margin-top:26px;display:flex;gap:10px;align-items:center;flex-wrap:wrap">Nicht mehr gesehen (${open.length})` +
    `<select id="staledays" class="inp" style="font-size:12.5px;padding:3px 6px;width:auto;flex:0 0 auto">${[7, 14, 30, 60, 90, 180].map(n => `<option value="${n}"${n === days ? ' selected' : ''}>seit über ${n} Tagen</option>`).join('')}</select>` +
    (w && open.length > 1 ? `<button class="btn sm bad" data-act="staleDo" data-op="delete" data-id="all">Alle ${open.length} löschen</button>` : '') + '</h3>';
  h += open.length ? `<div class="box">${open.map(d => row(d, false)).join('')}</div>` :
    `<div class="hint">Alle Geräte, die schon einmal gesehen wurden, waren in den letzten ${days} Tagen erreichbar. Nur dokumentierte Geräte ohne Sichtung zählen nicht.</div>`;
  if (kept.length) h += `<details style="margin-top:8px"><summary class="muted">Behalten trotz langer Abwesenheit (${kept.length})</summary><div class="box">${kept.map(d => row(d, true)).join('')}</div></details>`;
  if (finds.length) h += `<div class="hint" style="margin-top:10px;display:flex;gap:10px;align-items:center;flex-wrap:wrap"><span>${finds.length} ${finds.length === 1 ? 'Fund wurde' : 'Funde wurden'} seit über ${days} Tagen nicht mehr gesehen.</span>` +
    (w ? `<button class="btn sm" data-act="staleDo" data-op="discard" data-id="all">Verwerfen</button>` : '') + '</div>';
  return h;
}
function bindStale() {
  const el = $('#staledays'); if (!el) return;
  el.onchange = () => { try { localStorage.setItem('homeatlas.staledays', el.value); } catch (x) { /* gilt dann nur bis zum Neuladen */ } $('#stalebox').innerHTML = staleHtml(); bindStale(); };
}
function renderFinds() {
  const pend = S.discoveries.filter(d => d.state === 'pending'), ign = S.discoveries.filter(d => d.state === 'ignored');
  const card = d => {
    const g = d.guess || {}, v = vlan(d.vlan_id), titles = Object.entries(d.http || {}).filter(([, x]) => x.title).map(([p, x]) => `${p}: ${x.title}`);
    return `<div class="box find"><div class="hd"><img src="${iconUrl(g.icon || typeIcon(g.type || 'other'))}" width="26" height="26" alt="">` +
      `<b>${esc(d.ip)}</b><span>${esc(d.hostname || '')}</span><span class="pill" style="margin-left:auto">${esc(TYPES[g.type] || 'Gerät')}</span></div>` +
      `<div class="muted" style="font-size:12.5px;margin-top:4px">${d.mac ? `<span class="mono">${esc(d.mac)}</span> · ${esc(d.vendor || 'Hersteller unbekannt')}` : 'keine MAC (anderes Subnetz oder ohne Host-Netz)'}` +
      `${v ? ` · <span style="color:${esc(v.color)}">${esc(v.name)}</span>` : ''}${g.os ? ' · ' + esc(g.os) : ''}</div>` +
      (titles.length ? `<div class="faint" style="font-size:12px">${esc(titles.join(' | '))}</div>` : '') +
      `<div class="pl">${(d.ports || []).map(p => `<span class="pill">${p}</span>`).join('')}</div>` +
      (g.suggestions || []).map(s => `<div class="sug"><b>${esc(s.title)}</b><small>${esc(s.reason)} · liest: ${esc(s.reads)}</small></div>`).join('') +
      `<div class="acts" style="margin-bottom:0">` + (d.state === 'pending' ?
        `<button class="btn sm pri" data-act="approve" data-id="${d.id}">Übernehmen</button><button class="btn sm" data-act="attach" data-id="${d.id}">Zu Gerät hinzufügen</button><button class="btn sm" data-act="discGuest" data-id="${d.id}" title="Gehört nicht zum Haushalt: merken und überall ausblenden">Gast</button><button class="btn sm" data-act="ignore" data-id="${d.id}">Ignorieren</button>` :
        `<button class="btn sm" data-act="restore" data-id="${d.id}">Wiederherstellen</button>`) + '</div></div>';
  };
  const fq = d => match(findQ, d.ip, d.hostname, d.mac, d.vendor, TYPES[(d.guess || {}).type], (d.guess || {}).os, (vlan(d.vlan_id) || {}).name,
    (d.ports || []).join(' '), Object.values(d.http || {}).map(x => x.title).join(' '), ((d.guess || {}).suggestions || []).map(x => x.title).join(' '));
  const body = () => { const p = pend.filter(fq), g = ign.filter(fq);
    return (p.length ? `<div class="cards">${p.map(card).join('')}</div>` : `<div class="hint">${pend.length ? 'Keine Treffer.' : 'Keine neuen Geräte. Scans startest du unter <b>Netzwerke</b>.'}</div>`) +
      (g.length ? `<h3 class="faint" style="margin-top:26px">Ignoriert (${g.length})</h3><div class="cards">${g.map(card).join('')}</div>` : ''); };
  main.innerHTML = `<div class="page"><div class="bar"><h2>Funde</h2>${pend.length ? `<button class="btn pri" data-act="approve" data-id="all">Alle ${pend.length} übernehmen</button>` : ''}` +
    `<span class="muted">Geräte aus dem Scan, die noch nicht dokumentiert sind</span></div>` +
    `<div class="bar">${searchBox('findq', findQ, 'Suchen: IP, Name, MAC, Hersteller, Port …')}</div><div id="findbody">${body()}</div>` +
    `<div id="stalebox">${staleHtml()}</div>` +
    `<h3 class="faint" style="margin-top:26px">Scan-Verlauf</h3><div class="tscroll"><table class="t"><tr><th>Netz</th><th>Start</th><th>Dauer</th><th>Hosts</th><th>Neu</th><th>Status</th></tr>` +
    S.scans.map(s => `<tr><td class="mono">${esc(s.network)}</td><td>vor ${ago(s.started)}</td><td>${s.finished ? Math.round(s.finished - s.started) + ' s' : '…'}</td>` +
      `<td>${s.hosts}</td><td>${s.new}</td><td>${esc(s.status)}${s.log ? ' · ' + esc(s.log) : ''}</td></tr>`).join('') + '</table></div></div>';
  $('#findq').addEventListener('input', e => { findQ = e.target.value; $('#findbody').innerHTML = body(); });
  bindStale();
}

Object.assign(hook, {renderFinds, renderNets, renderRacks});

export {fillNets, netFiltered, renderNets, staleList, vlanForm, wlanForm};
