// HomeAtlas – IPAM und DNS.
import {hook, ui} from './zustand.js';
import {$, S, ago, api, dev, esc, int2ip, ip2int, main, ro, toast} from './kern.js';
import {closeBtn, openPanel} from './panel.js';
// ------------------------------------------------------------ IPAM & DNS (Daten aus der OPNsense, Abgleich mit der Dokumentation)
let IPAM = null; let ipamAt = 0; let ipamLoading = false; let ipamErr = ''; ui.ipamTab = 'addr'; ui.ipamNet = null; ui.ipamDnsFilter = 'all'; ui.ipamCellIp = null;
const ipamPick = new Set(), ipamNames = {};
const ipamCan = () => !ro() && IPAM && IPAM.write;
async function loadIpam(refresh) {
  if (ipamLoading) return;
  ipamLoading = true;
  try {
    IPAM = await api(refresh ? 'POST' : 'GET', refresh ? '/api/ipam/refresh' : '/api/ipam'); ipamAt = Date.now(); ipamErr = '';
    if (refresh && IPAM.sync_status) toast(IPAM.sync_status, IPAM.sync_status.startsWith('Fehler'));
  } catch (e) { ipamErr = e.message; if (refresh) toast(e.message, true); }
  ipamLoading = false;
  if (ui.view === 'ipam') { renderIpam(true); if (ui.panelMode === 'ipam' && ui.ipamCellIp) ipamCellPanel(ui.ipamCellIp); }
}
async function ipamWrite(url, body, msg) {
  try { IPAM = await api('POST', url, body); ipamAt = Date.now(); toast(msg); }
  catch (e) { toast(e.message, true); return false; }
  renderIpam(true);
  if (ui.panelMode === 'ipam' && ui.ipamCellIp) ipamCellPanel(ui.ipamCellIp);
  return true;
}
const ipamCell = ip => { for (const s of IPAM.subnets) { const c = s.cells.find(x => x.ip === ip); if (c) return [s, c]; } return [IPAM.subnets.find(s => ip2int(ip) - ip2int(s.first) >= 0 && ip2int(ip) - ip2int(s.first) < s.size), null]; };
const SRC = {unbound: 'Unbound', dnsmasq: 'Dnsmasq', kea: 'Kea', isc: 'ISC DHCP'};
function ipamClass(c, off, s) {
  if (!c) return off === 0 || off === s.size - 1 ? 'x' : '';
  const k = [];
  if (c.issues.some(i => i[0] !== 'moved')) k.push('bad'); else if (c.moved) k.push('mv');
  if (c.gw) k.push('gw'); else if (c.devs.length) k.push('doc'); else if (c.undoc) k.push('unk'); else if (c.dns.length) k.push('dnsonly');
  if (c.res) k.push('r');
  if (c.dns.length && (c.devs.length || c.gw)) k.push('d');
  return k.join(' ');
}
function renderIpam(force) {
  const a = document.activeElement;
  if (!force && main.querySelector('.ipam') && a && main.contains(a) && a.matches('input,select')) return;   // nicht beim Tippen neu zeichnen
  if ((!IPAM && !ipamErr) || (Date.now() - ipamAt > 60000 && !ipamLoading && IPAM)) loadIpam(false);
  if (!IPAM) { main.innerHTML = `<div class="page ipam"><h2>IPAM &amp; DNS</h2><div class="hint">${ipamErr ? esc(ipamErr) : 'Lade Daten …'}</div></div>`; return; }
  const I = IPAM;
  if (!I.source) {
    main.innerHTML = `<div class="page ipam"><h2>IPAM &amp; DNS</h2><div class="hint">Adressen, DNS-Einträge und DHCP kommen direkt aus der OPNsense. ` +
      `Richte dafür zuerst die Anbindung ein.${ro() ? '' : ' <button class="btn pri" data-act="newInteg" data-kind="opnsense" style="margin-left:8px">OPNsense anbinden</button>'}</div></div>`;
    return;
  }
  if (ui.ipamNet !== 'all' && !I.subnets.some(s => s.vlan_id === ui.ipamNet)) ui.ipamNet = 'all';
  renderIpamNav();
  const svc = (k, label, extra) => I.services[k] ? `<span class="pill ${I.services[k] === 'running' ? 'on' : ''}" title="${esc(label)}: ${esc(I.services[k])}"><i></i>${label}${extra ? ' · ' + extra : ''}</span>` : '';
  const hints = I.records.filter(r => ['moved', 'orphan', 'dup'].includes(r.status)).length;
  let h = `<div class="page ipam"><div class="ihead"><div><h2>IPAM &amp; DNS</h2><div class="muted isrc">OPNsense „${esc(I.source.name)}“ · Stand ${I.fetched ? ago(I.fetched) : 'noch nie gelesen'}` +
    `${I.write ? ' · <span class="wr">Schreiben erlaubt</span>' : ' · nur lesen'}</div></div><div class="iact"><div class="seg">` +
    `<button class="btn${ui.ipamTab === 'addr' ? ' on' : ''}" data-act="ipamTab" data-t="addr">Adressen</button>` +
    `<button class="btn${ui.ipamTab === 'dns' ? ' on' : ''}" data-act="ipamTab" data-t="dns">DNS${hints + I.missing.length ? ` <span class="cnt">${hints + I.missing.length}</span>` : ''}</button></div>` +
    `<button class="btn" data-act="ipamRefresh"${ipamLoading ? ' disabled' : ''}>${ipamLoading ? 'Lese …' : 'Neu einlesen'}</button></div></div>`;
  h += '<div class="isvc">' + svc('unbound', 'Unbound', I.dns_target === 'unbound' ? I.counts.dns + ' Einträge' : '') + svc('dnsmasq', 'Dnsmasq', '') + svc('kea', 'Kea DHCP', '') +
    `<span class="pill">${I.counts.reservations} Reservierungen</span><span class="pill">${I.counts.leases} Leases</span><span class="pill">ARP ${I.counts.arp}</span>` +
    Object.entries(I.errors).map(([k, v]) => `<span class="pill err" title="${esc(v)}">⚠ ${esc(k)}</span>`).join('') + '</div>';
  if (!I.write && !ro()) h += `<div class="hint ro">Nur lesen. Zum Anlegen und Ändern von DNS-Einträgen und Reservierungen in der <a href="#" data-act="editInteg" data-id="${I.source.id}">OPNsense-Anbindung</a> den Haken „Änderungen … erlauben“ setzen.</div>`;
  h += ipamNetBar(I) + (ui.ipamTab === 'dns' ? ipamDnsHtml(I) : ui.ipamNet === 'all' ? ipamOverviewHtml(I) : ipamAddrHtml(I));
  main.innerHTML = h + '</div>';
}
function ipamAddrHtml(I) {
  if (!I.subnets.length) return '<div class="hint">Keine Netze mit Subnetz dokumentiert. Unter <b>Netzwerke</b> beim VLAN das Subnetz eintragen (z. B. 192.168.10.0/24).</div>';
  let h = '';
  const s = I.subnets.find(x => x.vlan_id === ui.ipamNet);
  const first = ip2int(s.first), byOff = new Map(s.cells.map(c => [c.off, c]));
  const poolTxt = s.pools.map(p => `${p.start.split('.').slice(-1)}–${p.end.split('.').slice(-1)}`).join(', ');
  const tile = (k, v, sub, cls) => `<div class="itile${cls ? ' ' + cls : ''}"><span>${k}</span><b>${v}</b>${sub ? `<small>${sub}</small>` : ''}</div>`;
  h += `<div class="itiles" style="--c:${esc(s.color || '#8d9aab')}">` + tile('Belegt', `${s.used}<i>/${s.hosts}</i>`, Math.round(s.used / Math.max(1, s.hosts) * 100) + ' %') +
    tile('Dokumentiert', s.documented, s.gateway ? 'Gateway ' + esc(s.gateway) : '') + tile('Nicht dokumentiert', s.undoc, 'im Netz gesehen', s.undoc ? 'warn' : '') +
    tile('DHCP-Bereich', s.pool_size || '–', poolTxt ? '.' + esc(poolTxt) : 'keiner gefunden') + tile('Konflikte', s.conflicts.length, s.conflicts.length ? 'siehe unten' : 'keine', s.conflicts.length ? 'bad' : 'ok') +
    `<div class="itile next"><span>Nächste freie Adresse</span><b>${s.next_free ? esc(s.next_free) : '–'}</b><small>außerhalb des DHCP-Bereichs</small>` +
    (s.next_free ? `<button class="btn sm" data-act="ipamCopy" data-v="${esc(s.next_free)}">Kopieren</button>` : '') + '</div></div>';
  if (s.size <= 1024) {
    const pools = s.pools.map(p => [ip2int(p.start) - first, ip2int(p.end) - first]);
    let g = '';
    for (let off = 0; off < s.size; off++) {
      const c = byOff.get(off), ip = int2ip(first + off), pool = pools.some(([a, b]) => off >= a && off <= b);
      const tip = c ? [ip, ...c.devs.map(d => d.name), c.gw ? 'Gateway' : '', c.res ? 'Reservierung ' + (c.res.hostname || c.res.mac) : '', c.lease && !c.devs.length ? 'Lease ' + (c.lease.hostname || c.lease.mac) : '',
        c.arp && !c.devs.length ? 'ARP ' + c.arp.mac : '', ...c.dns, ...c.issues.map(i => '⚠ ' + i[1])].filter(Boolean).join('\n') : ip + (off === 0 ? '\nNetzadresse' : off === s.size - 1 ? '\nBroadcast' : pool ? '\nfrei · DHCP-Bereich' : '\nfrei');
      g += `<button class="ic ${ipamClass(c, off, s)}${pool ? ' p' : ''}${ui.ipamCellIp === ip ? ' sel' : ''}" data-act="ipamCellOpen" data-ip="${ip}" title="${esc(tip)}">${s.size > 256 ? ip.split('.').slice(-2).join('.') : ip.split('.')[3]}</button>`;
    }
    h += `<div class="igrid${s.size > 256 ? ' wide' : ''}" style="--c:${esc(s.color || '#58a6ff')}">${g}</div>`;
  } else {
    h += '<table class="t"><tr><th>Adresse</th><th>Gerät</th><th>DHCP</th><th>DNS</th><th>Hinweis</th></tr>' + s.cells.map(c =>
      `<tr><td><a href="#" data-act="ipamCellOpen" data-ip="${c.ip}">${c.ip}</a></td><td>${c.devs.map(d => esc(d.name)).join(', ') || (c.gw ? 'Gateway' : '–')}</td>` +
      `<td>${c.res ? 'Reservierung' : c.lease ? 'Lease' : ''}</td><td>${c.dns.map(esc).join(', ')}</td><td>${c.issues.map(i => esc(i[1])).join('; ') || (c.undoc ? 'nicht dokumentiert' : '')}</td></tr>`).join('') + '</table>';
  }
  h += '<div class="ilegend"><span><i class="ic doc"></i>dokumentiert</span><span><i class="ic unk"></i>nicht dokumentiert</span><span><i class="ic gw"></i>Gateway</span>' +
    '<span><i class="ic r"></i>DHCP-Reservierung</span><span><i class="ic dnsonly"></i>nur DNS</span><span><i class="ic p"></i>DHCP-Bereich</span><span><i class="ic mv"></i>Gerät umgezogen</span><span><i class="ic bad"></i>Konflikt</span></div>';
  const undoc = s.cells.filter(c => c.undoc);
  if (s.conflicts.length || undoc.length) {
    h += '<div class="iissues">';
    for (const k of s.conflicts) {
      const c = s.cells.find(x => x.ip === k.ip);
      h += `<div class="iss${k.kind === 'moved' ? '' : ' bad'}"><a href="#" data-act="ipamCellOpen" data-ip="${k.ip}">${k.ip}</a><span>${esc(k.text)}</span>` +
        (k.kind === 'moved' && !ro() && c && c.moved ? `<button class="btn sm" data-act="ipamMove" data-id="${c.moved.id}" data-ip="${k.ip}">Adresse übernehmen</button>` : '') + '</div>';
    }
    for (const c of undoc) {
      const who = (c.lease && c.lease.hostname) || (c.arp && c.arp.hostname) || (c.res && c.res.hostname) || '';
      h += `<div class="iss"><a href="#" data-act="ipamCellOpen" data-ip="${c.ip}">${c.ip}</a><span>Nicht dokumentiert${who ? ': ' + esc(who) : ''} · ${esc((c.arp || c.lease || c.res).mac || '')}` +
        `${c.lease && !c.res ? ' · per DHCP' : ''}</span>${ro() ? '' : `<button class="btn sm" data-act="ipamNewDev" data-ip="${c.ip}">Als Gerät anlegen</button>`}</div>`;
    }
    h += '</div>';
  }
  return h;
}
// Netz-Leiste (alle Tabs) und Seitenmenü-Unterpunkte: Übersicht + je Netz
function ipamNetBar(I) {
  if (!I.subnets.length) return '';
  const chip = s => {
    const pct = Math.round(s.used / Math.max(1, s.hosts) * 100), bad = s.conflicts.filter(k => k.kind !== 'moved').length;
    return `<button class="inet${s.vlan_id === ui.ipamNet ? ' on' : ''}" data-act="ipamNet" data-v="${s.vlan_id}" style="--c:${esc(s.color || '#8d9aab')}"><b>${esc(s.name)}</b>` +
      `<span>${esc(s.subnet)}</span><i class="u"><i style="width:${pct}%"></i></i><em>${s.used}/${s.hosts}${bad ? ` · <span class="bad">⚠ ${bad}</span>` : ''}${s.undoc ? ` · <span class="unk">${s.undoc} unbekannt</span>` : ''}</em></button>`;
  };
  const tot = I.subnets.reduce((a, s) => a + s.used, 0), bad = I.subnets.reduce((a, s) => a + s.conflicts.filter(k => k.kind !== 'moved').length, 0);
  return `<div class="inets"><button class="inet all${ui.ipamNet === 'all' ? ' on' : ''}" data-act="ipamNet" data-v="all"><b>Alle Netze</b><span>${I.subnets.length}</span>` +
    `<i class="u"></i><em>${tot} belegt${bad ? ` · <span class="bad">⚠ ${bad}</span>` : ''}</em></button>${I.subnets.map(chip).join('')}</div>`;
}
function renderIpamNav() {
  const host = $('#ipamsub');
  if (!host) return;
  if (ui.view !== 'ipam' || !IPAM || !IPAM.subnets.length) { if (host.innerHTML) host.innerHTML = ''; return; }
  const item = (v, label, sub, color, badge) => `<button class="${ui.ipamNet === v ? 'on' : ''}" data-act="ipamNet" data-v="${v}" title="${esc(label)} ${esc(sub)}">` +
    `<i style="background:${esc(color)}"></i><span class="nl">${esc(label)}</span>${badge ? `<em class="nl">${badge}</em>` : ''}</button>`;
  const h = item('all', 'Übersicht', '', 'var(--faint)', '') + IPAM.subnets.map(s => {
    const bad = s.conflicts.filter(k => k.kind !== 'moved').length;
    return item(s.vlan_id, s.name, s.subnet, s.color || '#8d9aab', bad ? `<b>⚠ ${bad}</b>` : `${Math.round(s.used / Math.max(1, s.hosts) * 100)} %`);
  }).join('');
  if (host.innerHTML !== h) host.innerHTML = h;
}
function ipamOverviewHtml(I) {
  if (!I.subnets.length) return ipamAddrHtml(I);
  const mini = s => {
    if (s.size > 256) return '';
    const first = ip2int(s.first), byOff = new Map(s.cells.map(c => [c.off, c])), pools = s.pools.map(p => [ip2int(p.start) - first, ip2int(p.end) - first]);
    let g = '';
    for (let off = 0; off < s.size; off++) g += `<i class="${ipamClass(byOff.get(off), off, s)}${pools.some(([a, b]) => off >= a && off <= b) ? ' p' : ''}"></i>`;
    return `<div class="mini">${g}</div>`;
  };
  let h = '<div class="iover">' + I.subnets.map(s => {
    const bad = s.conflicts.filter(k => k.kind !== 'moved').length, mv = s.conflicts.length - bad, pct = Math.round(s.used / Math.max(1, s.hosts) * 100);
    return `<button class="icard" data-act="ipamNet" data-v="${s.vlan_id}" style="--c:${esc(s.color || '#8d9aab')}">` +
      `<div class="ict"><b>${esc(s.name)}</b>${s.vid != null ? `<span class="vid">VLAN ${s.vid}</span>` : ''}<span class="mono">${esc(s.subnet)}</span></div>` +
      `${mini(s)}<div class="icbar"><i style="width:${pct}%"></i></div>` +
      `<div class="icstats"><span><b>${s.used}</b>/${s.hosts} belegt</span><span><b>${s.documented}</b> dokumentiert</span>` +
      `${s.undoc ? `<span class="unk"><b>${s.undoc}</b> unbekannt</span>` : ''}${bad ? `<span class="bad"><b>${bad}</b> Konflikte</span>` : ''}${mv ? `<span class="unk"><b>${mv}</b> umgezogen</span>` : ''}</div>` +
      `<div class="icfoot"><span>DHCP ${s.pool_size ? s.pool_size + ' Adressen' : '–'}</span><span>frei: <b class="mono">${s.next_free ? esc(s.next_free) : '–'}</b></span></div></button>`;
  }).join('') + '</div>';
  if (I.outside.length) {
    h += `<h3 class="imh">Adressen außerhalb der dokumentierten Netze</h3><p class="muted" style="margin:-4px 0 10px;font-size:12.5px">Die Firewall kennt Geräte in diesen Bereichen, ` +
      'in HomeAtlas gibt es dafür aber kein Netz mit Subnetz. Meist ein vergessenes VLAN.</p><div class="iissues">' + I.outside.map(o =>
        `<div class="iss"><a class="mono">${esc(o.subnet)}</a><span>${o.count} ${o.count === 1 ? 'Adresse' : 'Adressen'}${o.intf ? ' · Schnittstelle ' + esc(o.intf) : ''} · z. B. ${o.examples.map(esc).join(', ')}</span>` +
        (ro() ? '' : `<button class="btn sm" data-act="ipamNewNet" data-net="${esc(o.subnet)}" data-intf="${esc(o.intf || '')}">Netz anlegen</button>`) + '</div>').join('') + '</div>';
  }
  return h;
}
const DNS_ST = {ok: ['passt', 'ok'], moved: ['Adresse veraltet', 'warn'], orphan: ['kein Gerät', ''], dup: ['doppelt', 'bad'], off: ['deaktiviert', ''], other: ['', '']};
function ipamDnsHtml(I) {
  const hints = I.records.filter(r => ['moved', 'orphan', 'dup'].includes(r.status));
  const rows = ui.ipamDnsFilter === 'hints' ? hints : I.records;
  const can = ipamCan();
  let h = `<div class="dnsbar"><div class="seg"><button class="btn${ui.ipamDnsFilter === 'all' ? ' on' : ''}" data-act="ipamDnsFilter" data-f="all">Alle Einträge (${I.records.length})</button>` +
    `<button class="btn${ui.ipamDnsFilter === 'hints' ? ' on' : ''}" data-act="ipamDnsFilter" data-f="hints">Hinweise (${hints.length})</button></div>` +
    `<label class="dom">Domain für neue Einträge <input id="ipamDom" value="${esc(ipamNames._dom ?? I.domain)}" placeholder="z. B. home.lan" spellcheck="false"></label>` +
    `${S.role === 'admin' ? '<button class="btn sm" data-act="ipamDomSave">als Standard</button>' : ''}<span class="muted">Ziel: ${I.dns_target ? SRC[I.dns_target] : 'kein DNS-Dienst erkannt'}</span></div>`;
  const netOf = ip => { if (!ip || !/^\d+\.\d+\.\d+\.\d+$/.test(ip)) return null; const n = ip2int(ip); return I.subnets.find(x => n - ip2int(x.first) >= 0 && n - ip2int(x.first) < x.size) || null; };
  const groups = [...I.subnets.filter(x => ui.ipamNet === 'all' || x.vlan_id === ui.ipamNet).map(x => [x, rows.filter(r => netOf(r.value) === x)]),
    ...(ui.ipamNet === 'all' ? [[null, rows.filter(r => !netOf(r.value))]] : [])].filter(([, rs]) => rs.length);
  if (!I.records.length) h += '<div class="hint">Die OPNsense liefert keine DNS-Einträge (Unbound: Host-Overrides, Dnsmasq: Hosts).</div>';
  else if (!groups.length) h += '<div class="hint">In diesem Netz gibt es keine DNS-Einträge' + (ui.ipamDnsFilter === 'hints' ? ' mit Hinweis' : '') + '.</div>';
  else h += '<div class="tw"><table class="t idns"><tr><th>Status</th><th>Name</th><th>Typ</th><th>Ziel</th><th>Gerät</th><th>Quelle</th><th></th></tr>' + groups.map(([net, rs]) =>
    `<tr class="grp"><td colspan="7" style="--c:${esc(net ? net.color || '#8d9aab' : 'var(--faint)')}"><i></i>${net ? `${esc(net.name)} <span class="mono">${esc(net.subnet)}</span>` : 'Ohne dokumentiertes Netz'}<span class="muted"> · ${rs.length}</span></td></tr>` + rs.map(r => {
    const [t, cls] = DNS_ST[r.status] || ['', ''];
    const act = !can || !r.uuid ? '' : (r.status === 'moved' ? `<button class="btn sm pri" data-act="ipamDnsSet" data-u="${esc(r.uuid)}" data-ip="${esc(r.suggest.ip)}">auf ${esc(r.suggest.ip)} ändern</button>` : '') +
      `<button class="btn sm bad" data-act="ipamDnsDel" data-u="${esc(r.uuid)}" data-n="${esc(r.fqdn)}" aria-label="${esc(r.fqdn)} löschen">Löschen</button>`;
    const dev = r.devs.length ? r.devs.map(d => `<a href="#" data-act="show" data-id="${d.id}">${esc(d.name)}</a>`).join(', ') : r.suggest ? `<span class="muted">${esc(r.suggest.name)} hat ${esc(r.suggest.ip)}</span>` : '<span class="muted">–</span>';
    return `<tr class="${r.status}"><td>${t ? `<span class="st ${cls}">${t}</span>` : ''}</td><td class="mono">${esc(r.fqdn)}</td><td>${esc(r.rr)}</td>` +
      `<td class="mono">${r.rr === 'A' && r.value ? `<a href="#" data-act="ipamCellOpen" data-ip="${esc(r.value)}">${esc(r.value)}</a>` : esc(r.value)}</td><td>${dev}</td><td>${SRC[r.src] || r.src}</td><td class="ra">${act}</td></tr>`;
  }).join('')).join('') + '</table></div>';
  const missing = I.missing.filter(m => ui.ipamNet === 'all' || (netOf(m.ip) || {}).vlan_id === ui.ipamNet);
  h += `<h3 class="imh">Geräte ohne DNS-Eintrag <span class="muted">(${missing.length})</span></h3>`;
  if (!missing.length) return h + '<div class="hint">Jedes dokumentierte Gerät mit IP-Adresse' + (ui.ipamNet === 'all' ? '' : ' in diesem Netz') + ' hat einen DNS-Eintrag.</div>';
  for (const id of [...ipamPick]) if (!missing.some(m => m.id === id)) ipamPick.delete(id);
  h += '<div class="tw"><table class="t imiss"><tr>' + (can ? `<th><input type="checkbox" data-act="ipamPickAll"${ipamPick.size === missing.length ? ' checked' : ''} aria-label="alle auswählen"></th>` : '') +
    '<th>Gerät</th><th>Adresse</th><th>Name im DNS</th><th>Hinweis</th></tr>' + missing.map(m =>
      `<tr>${can ? `<td><input type="checkbox" data-act="ipamPick" data-id="${m.id}"${ipamPick.has(m.id) ? ' checked' : ''} aria-label="${esc(m.name)} auswählen"></td>` : ''}` +
      `<td><a href="#" data-act="show" data-id="${m.id}">${esc(m.name)}</a></td><td class="mono">${esc(m.ip)}</td>` +
      `<td>${can ? `<input class="iname" data-id="${m.id}" value="${esc(ipamNames[m.id] ?? m.suggest)}" spellcheck="false">` : esc(m.suggest)}<span class="muted">.${esc(ipamNames._dom ?? I.domain)}</span></td>` +
      `<td class="muted">${m.dhcp_name ? `meldet sich per DHCP als „${esc(m.dhcp_name)}“` : ''}</td></tr>`).join('') + '</table></div>';
  if (can) h += `<div class="ibulk"><button class="btn pri" data-act="ipamDnsAdd"${ipamPick.size ? '' : ' disabled'}>${ipamPick.size ? `${ipamPick.size} DNS-Einträge anlegen` : 'Geräte auswählen'}</button>` +
    `<span class="muted">Legt A-Einträge in ${I.dns_target ? SRC[I.dns_target] : '–'} an und lädt den Dienst neu.</span></div>`;
  return h;
}
function ipamCellPanel(ip) {
  ui.ipamCellIp = ip;
  const [s, c] = ipamCell(ip), can = ipamCan();
  const row = (k, v) => v ? `<div class="kv"><span>${k}</span><div>${v}</div></div>` : '';
  const mac = c && ((c.devs.length && (dev(c.devs[0].id) || {}).mac) || (c.arp && c.arp.mac) || (c.lease && c.lease.mac) || (c.res && c.res.mac)) || '';
  let h = `<div class="phead"><h2 class="mono">${esc(ip)}</h2>${closeBtn}</div>`;
  h += `<p class="muted" style="margin:0 0 12px">${s ? `${esc(s.name)} · ${esc(s.subnet)}` : 'außerhalb der dokumentierten Netze'}${c && c.pool ? ' · im DHCP-Bereich' : ''}</p>`;
  if (!c) h += '<div class="hint">Frei – kein Gerät, keine Reservierung, kein DNS-Eintrag und nicht im Netz gesehen.</div>';
  else {
    h += row('Gerät', c.devs.map(d => `<a href="#" data-act="show" data-id="${d.id}">${esc(d.name)}</a>${d.primary ? '' : ` <span class="muted">(weitere Adresse${d.label ? ': ' + esc(d.label) : ''})</span>`}`).join('<br>') || (c.gw ? 'Gateway des Netzes' : '<span class="muted">nicht dokumentiert</span>'));
    h += row('DNS', c.dns.map(esc).join('<br>') || '<span class="muted">kein Eintrag</span>');
    h += row('Reservierung', c.res ? `${esc(c.res.mac)}${c.res.hostname ? ' · ' + esc(c.res.hostname) : ''} <span class="muted">(${SRC[c.res.src]})</span>` +
      (can && c.res.uuid ? ` <button class="btn sm bad" data-act="ipamResDel" data-u="${esc(c.res.uuid)}" data-ip="${esc(ip)}">Löschen</button>` : '') : '');
    h += row('Lease', c.lease ? `${esc(c.lease.mac)}${c.lease.hostname ? ' · ' + esc(c.lease.hostname) : ''} · ${c.lease.static ? 'fest' : 'dynamisch'}${c.lease.active ? '' : ' · abgelaufen'}` : '');
    h += row('ARP', c.arp ? `${esc(c.arp.mac)}${c.arp.vendor ? ' · ' + esc(c.arp.vendor) : ''}${c.arp.hostname ? ' · ' + esc(c.arp.hostname) : ''}${c.arp.intf ? ' · ' + esc(c.arp.intf) : ''}` : '');
    h += c.issues.map(i => `<div class="iss bad" style="margin-top:8px"><span>${esc(i[1])}</span></div>`).join('');
  }
  const acts = [];
  if (!ro() && c && c.moved) acts.push(`<button class="btn pri" data-act="ipamMove" data-id="${c.moved.id}" data-ip="${esc(ip)}">${esc(c.moved.name)} auf diese Adresse setzen</button>`);
  if (!ro() && (!c || !c.devs.length) && !(c && c.gw) && !(c && c.moved)) acts.push(`<button class="btn" data-act="ipamNewDev" data-ip="${esc(ip)}">Als Gerät anlegen</button>`);
  if (can && IPAM.dns_target && (!c || !c.dns.length)) acts.push(`<button class="btn" data-act="ipamDnsOne" data-ip="${esc(ip)}">DNS-Eintrag anlegen</button>`);
  if (can && IPAM.dhcp_target && c && !c.res && mac && !c.gw) acts.push(`<button class="btn" data-act="ipamResAdd" data-ip="${esc(ip)}" data-mac="${esc(mac)}">DHCP-Reservierung anlegen</button>`);
  if (acts.length) h += `<div class="acts" style="margin-top:16px;display:flex;gap:8px;flex-wrap:wrap">${acts.join('')}</div>`;
  if (!can && !ro() && c && !IPAM.write) h += '<p class="muted" style="font-size:12.5px;margin-top:14px">DNS-Einträge und Reservierungen lassen sich anlegen, sobald in der OPNsense-Anbindung Änderungen erlaubt sind.</p>';
  openPanel(h, 'ipam');
  main.querySelectorAll('.ic.sel').forEach(n => n.classList.remove('sel'));
  const n = main.querySelector(`.ic[data-ip="${ip}"]`); if (n) n.classList.add('sel');
}
const ipamDevName = (ip, c) => { const x = c && c.devs[0] && dev(c.devs[0].id); return x ? (x.hostname || x.name) : (c && ((c.lease && c.lease.hostname) || (c.arp && c.arp.hostname) || (c.res && c.res.hostname))) || ''; };
const ipamSlug = s => (s || '').toLowerCase().replace(/ä/g, 'ae').replace(/ö/g, 'oe').replace(/ü/g, 'ue').replace(/ß/g, 'ss').split('.')[0].replace(/[^a-z0-9-]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 63);
main.addEventListener('input', e => {
  if (e.target.id === 'ipamDom') { ipamNames._dom = e.target.value.trim(); main.querySelectorAll('.imiss .muted').forEach(n => { if (n.textContent.startsWith('.')) n.textContent = '.' + ipamNames._dom; }); }
  else if (e.target.classList.contains('iname')) ipamNames[+e.target.dataset.id] = e.target.value.trim();
});

Object.assign(hook, {renderIpam, renderIpamNav});

export {IPAM, SRC, ipamCell, ipamCellPanel, ipamDevName, ipamNames, ipamPick, ipamSlug, ipamWrite, loadIpam, renderIpam};
