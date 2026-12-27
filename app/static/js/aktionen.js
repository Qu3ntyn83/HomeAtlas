// HomeAtlas – Aktionen: alles, was ein Klick auf data-act auslöst.
import {ACT, hook, ui} from './zustand.js';
import {$, PAL, PASSIVE, S, STATUS, TYPEDEF, addrsOf, api, bt, cam, dev, dropRoomPos, esc, floorsSorted, kidsOf, load, main, multi, navDrawer, panel, render, run, shelfOf, toast, topOf, typeOpts, vlan, vtag, wlan, subtabs} from './kern.js';
import {applyCam, bulkBar, fitView, renderTopo, toggleMulti} from './topologie.js';
import {thForm, closePanel, devOpts, deviceForm, linkForm, openForm, ppMap, ppN, ppSave, ppUsed, showDevice, showFloors, showLink, showRoom, vlanOpts} from './panel.js';
import {fillNets, netFiltered, renderNets, staleList, vlanForm, wlanForm} from './racks-netze-funde.js';
import {checkForm, monBody, monOpen} from './ueberwachung.js';
import {bulkForm, drawDevices, tagForm} from './geraete.js';
import {ackForm, syslogPanel} from './ueberwachung.js';
import {jobAsk, jobOutput, SVC, TASKS, integForm, integPick, isLocal, patchPackages, publishForm, renderBackups, renderPatch, renderServices, renderTasks, svcForm, taskForm} from './dienste-patch-aufgaben.js';
import {NOTI, loadAudit, loadBackups, loadKeys, loadNotifiers, loadSources, notiForm, renderSystem} from './system.js';
import {ispForm, renderTypes, typeForm, uploadFiles} from './isp-typen.js';
import {IPAM, SRC, ipamCell, ipamCellPanel, ipamDevName, ipamNames, ipamPick, ipamSlug, ipamWrite, loadIpam, renderIpam} from './ipam.js';
import {navEditPanel, navForm} from './navlinks.js';
// ------------------------------------------------------------ Aktionen
Object.assign(ACT, {
  ctl: d => { const x = dev(+d.id), w = {start: 'starten', stop: 'stoppen', restart: 'neu starten'}[d.a]; if (!x || !confirm(`${x.name} jetzt ${w}?${d.a === 'start' ? '' : ' Dienste darauf sind kurz oder bis zum nächsten Start nicht erreichbar.'}`)) return;
    run(async () => { const r = await api('POST', '/api/control/' + x.id, {action: d.a}); toast(`${x.name}: ${r.result}`); setTimeout(() => load(true).then(() => { if (ui.sel === x.id) showDevice(x.id); }), 6000); }); },
  bkRefresh: () => renderBackups(true),
  bkAssign: d => openForm(`${esc(d.l)} zuordnen`, [['device_id', 'Gerät', 'select', [['', '– automatisch –'], ...S.devices.filter(x => x.type !== 'group' && !PASSIVE.has(x.type)).sort((a, b) => a.name.localeCompare(b.name, 'de')).map(x => [x.id, x.name])]]], {device_id: d.d}, async v => { await api('POST', `/api/backupstate/${d.id}/assign`, v); renderBackups(true); }),
  srcRun: d => run(async () => { toast('Frage ab …'); const r = await api('POST', `/api/sources/${d.k}/run`, {}); await load(true); loadSources(); toast(r.result); }),
  goView: d => { const b = $(`#side button[data-view="${d.v}"]`); if (b) b.click(); },
  taskNew: () => taskForm({}),
  taskEdit: d => { const t = TASKS && TASKS.tasks.find(x => x.id === +d.id); if (t) taskForm(t); },
  taskDone: d => run(async () => { await api('POST', `/api/tasks/${d.id}/done`, {}); renderTasks(true); }, 'Erledigt'),
  taskUndo: d => run(async () => { await api('POST', `/api/tasks/${d.id}/done`, {undo: true}); renderTasks(true); }, 'Wieder offen'),
  taskDel: d => { if (confirm('Aufgabe löschen?')) run(async () => { await api('DELETE', '/api/tasks/' + d.id); closePanel(); renderTasks(true); }, 'Gelöscht'); },
  taskPreset: d => run(async () => { await api('POST', '/api/tasks', {title: d.n, every_days: +d.d}); renderTasks(true); }, 'Aufgabe angelegt'),
  taskDoneShow: () => { ui.taskDone = !ui.taskDone; renderTasks(true); },
  patchRefresh: () => renderPatch(true),
  patchPk: d => patchPackages(+d.id),
  patchAssign: d => openForm(`${esc(d.host)} zuordnen`, [['device_id', 'Gerät', 'select', S.devices.filter(x => x.type !== 'group' && !PASSIVE.has(x.type)).sort((a, b) => a.name.localeCompare(b.name, 'de')).map(x => [x.id, x.name])]], {}, async v => { await api('POST', `/api/reports/${d.id}/assign`, v); await load(true); renderPatch(true); }),
  patchDrop: d => { if (confirm(`Meldungen von „${d.host}“ verwerfen? Meldet sich der Rechner wieder, erscheint er erneut.`)) run(async () => { await api('DELETE', '/api/reports/' + d.id); renderPatch(true); }, 'Verworfen'); },
  svcMode: d => { ui.svcMode = d.m; try { localStorage.setItem('homeatlas.svcmode', ui.svcMode); } catch (e) { /* gilt bis zum Neuladen */ } renderServices(true); },
  svcNew: () => svcForm({}),
  maint: d => run(async () => { await api('POST', `/api/devices/${d.id}/maintenance`, {hours: +d.h}); await load(true); if (ui.sel === +d.id) showDevice(+d.id, true); }, +d.h ? `Wartung für ${d.h} Std.` : 'Wartung beendet'),
  patchAck: d => run(async () => { await api('POST', `/api/devices/${d.id}/ack`, {key: d.key, on: d.on === '1'}); await load(true); renderPatch(true); }),
  jobAsk: d => jobAsk(+d.id, d.a),
  jobOut: d => jobOutput(+d.id, +d.dev),
  jobCancel: d => run(async () => { await api('POST', `/api/jobs/${d.id}/cancel`, {}); await load(true); renderPatch(true); }, 'Zurückgezogen'),
  dhUpdate: d => { const x = dev(+d.id); if (x && confirm(`Container „${x.name}“ über Dockhand auf das neue Abbild aktualisieren? Er startet dabei neu.`)) run(async () => { const r = await api('POST', '/api/jobs/dockhand', {device_id: x.id}); toast(`${r.device}: Update in Dockhand angestoßen`); }); },
  syslogOpen: d => syslogPanel(d.id ? +d.id : 0),
  devGroup: d => { ui.devGroup = d.g; drawDevices(); },
  devFilter: d => { ui.devFilter = d.f; drawDevices(); },
  devTag: d => { ui.devTag = ui.devTag.toLowerCase() === (d.tag || '').toLowerCase() ? '' : d.tag || ''; if (ui.view === 'devices') drawDevices(); else $('#tabs [data-view="devices"]').click(); },
  devFold: d => { const k = ui.devGroup + '|' + d.g; ui.devClosed.has(k) ? ui.devClosed.delete(k) : ui.devClosed.add(k); drawDevices(); },
  devSelNone: () => { ui.devSel.clear(); drawDevices(); },
  devTags: d => tagForm(+d.id),
  devGuests: () => { const on = !ui.devGuests; if (ui.view !== 'devices') $('#tabs [data-view="devices"]').click(); ui.devGuests = on; subtabs(); hook.renderDevices(true); },
  devGuest: d => { const x = dev(+d.id); if (x && confirm(`„${x.name}“ als Gast ausblenden? Das Gerät verschwindet aus Topologie und Listen, wird nicht mehr überwacht und meldet nichts mehr. Zurückholen unter Geräte → Gäste.`))
    run(async () => { await api('POST', '/api/devlist/bulk', {ids: [x.id], guest: true}); hook.closePanel(); await load(true); }, 'Als Gast ausgeblendet'); },
  guestBack: d => run(async () => { await api('POST', '/api/devlist/bulk', {ids: [+d.id], guest: false}); await load(true); }, 'Zurückgeholt'),
  guestDel: d => { if (confirm(`Gast „${d.name}“ endgültig löschen? Sieht ein Scan das Gerät wieder, erscheint es als neuer Fund.`)) run(async () => { await api('POST', '/api/devlist/bulk', {ids: [+d.id], delete: true}); await load(true); }, 'Gelöscht'); },
  discGuest: d => run(async () => { await api('POST', `/api/discoveries/${d.id}/guest`); await load(true); }, 'Als Gast ausgeblendet'),
  devBulk: d => bulkForm(d.what),
  devPatch: d => { ui.patchDev = +d.id; $('#tabs [data-view="patch"]').click(); },
  patchAll: () => { ui.patchDev = null; renderPatch(true); },
  monWeek: () => { ui.monWeek = !ui.monWeek; try { localStorage.setItem('homeatlas.monweek', ui.monWeek ? '1' : '0'); } catch (e) { /* gilt dann bis zum Neuladen */ } hook.renderMonitor(); },
  ackCheck: d => ackForm(+d.id),
  unackCheck: d => run(async () => { await api('DELETE', `/api/monitor/checks/${d.id}/ack`); await load(true); if (ui.view === 'monitor') hook.renderMonitor(); else if (ui.sel) showDevice(ui.sel, true); }, 'Quittung zurückgenommen'),
  lbGo: d => $(`#side button[data-view="${d.view}"]`).click(),
  lbAck: d => run(async () => { await api('POST', `/api/devices/${d.id}/ack`, {key: d.key, on: true}); await load(true); hook.renderInsights(true); }, 'Quittiert'),
  thEdit: d => thForm(d.id ? dev(+d.id) : null),
  mxRange: d => { ui.mxRange = d.r; ui.mxZoom = null; if (ui.sel) showDevice(ui.sel, true); },
  mxZoomOut: () => { ui.mxZoom = null; if (ui.sel) showDevice(ui.sel, true); },
  svcFromDev: d => run(async () => { const s = await api('GET', '/api/services/suggest/' + d.id); svcForm({name: s.name, url: s.url, icon: s.icon, device_id: +d.id}); }),
  svcCand: d => run(async () => { await api('POST', '/api/services/from-devices', {ids: [+d.id]}); await load(true); renderServices(true); }),
  svcCandAll: () => run(async () => { const r = await api('POST', '/api/services/from-devices', {ids: SVC.candidates.map(c => c.device_id)}); toast(`${r.created} Dienste angelegt`); await load(true); renderServices(true); }),
  svcPublish: () => publishForm(),
  nameNewCf: () => openForm('Öffentlicher DNS-Eintrag bei Cloudflare', [['name', 'Name', 'text', 'wiki.example.de'], ['rtype', 'Art', 'select', [['A', 'A: Name zeigt auf eine IPv4-Adresse'], ['AAAA', 'AAAA: Name zeigt auf eine IPv6-Adresse'], ['CNAME', 'CNAME: Name zeigt auf einen anderen Namen']]], ['value', 'Ziel', 'text', 'tunnel.example.net'], ['proxied', 'Über Cloudflare leiten (Proxy)', 'check']],
    {rtype: 'CNAME'}, async d => { if (!confirm(`„${d.name}“ wird öffentlich im Internet eingetragen. Fortfahren?`)) throw new Error('Abgebrochen'); await api('POST', '/api/names/cloudflare', {op: 'add', ...d}); renderServices(true); }),
  nameDelCf: d => { if (confirm(`Öffentlichen DNS-Eintrag „${d.n}“ bei Cloudflare löschen? Der Name ist danach von außen nicht mehr erreichbar.`)) run(async () => { await api('POST', '/api/names/cloudflare', {op: 'del', name: d.n, rtype: d.t, value: d.v}); renderServices(true); }, 'Bei Cloudflare gelöscht'); },
  nameNew: () => openForm('DNS-Eintrag in Pi-hole', [['name', 'Name', 'text', 'wiki.home.lan'], ['rtype', 'Art', 'select', [['A', 'A: Name zeigt auf eine IP-Adresse'], ['CNAME', 'CNAME: Name zeigt auf einen anderen Namen']]], ['value', 'Ziel (IP-Adresse oder Name)', 'text', (SVC && SVC.proxy) || '192.168.178.40']],
    {rtype: 'A', value: (SVC && SVC.proxy) || ''}, async d => { await api('POST', '/api/names/pihole', {op: 'add', ...d}); renderServices(true); }),
  nameDel: d => { if (confirm(`DNS-Eintrag „${d.n}“ in Pi-hole löschen?`)) run(async () => { await api('POST', '/api/names/pihole', {op: 'del', name: d.n, rtype: d.t, value: d.v}); renderServices(true); }, 'In Pi-hole gelöscht'); },
  svcEdit: d => { const s = SVC && SVC.services.find(x => x.id === +d.id); if (s) svcForm(s); },
  svcDel: d => { if (confirm(`Dienst „${d.name}“ löschen? In Caddy, Pi-hole und Cloudflare ändert das nichts.`)) run(async () => { await api('DELETE', '/api/services/' + d.id); closePanel(); await load(true); renderServices(true); }, 'Gelöscht'); },
  delKey: d => { if (confirm(`Schlüssel „${d.name}“ löschen? Skripte, die ihn nutzen, kommen dann nicht mehr an HomeAtlas.`)) api('DELETE', '/api/auth/keys/' + d.id).then(() => { toast('Schlüssel gelöscht'); loadKeys(); loadAudit(); }, x => toast(x.message, true)); },
  close: () => { ui.navBack = false; closePanel(); },
  ipamTab: d => { ui.ipamTab = d.t; renderIpam(true); },
  ipamNet: d => { ui.ipamNet = d.v === 'all' ? 'all' : +d.v; navDrawer(false); renderIpam(true); main.scrollTop = 0; },
  ipamMove: d => { const x = dev(+d.id); if (x && confirm(`${x.name}: Adresse von ${x.ip} auf ${d.ip} ändern?`)) run(async () => { await api('PUT', '/api/devices/' + x.id, {ip: d.ip}); await load(true); await loadIpam(false); }, 'Adresse übernommen'); },
  ipamNewNet: d => vlanForm({subnet: d.net, gateway: d.net.replace(/\.0\/24$/, '.1'), name: d.intf || ''}, async () => { await load(true); await loadIpam(true); }),
  ipamRefresh: () => { loadIpam(true); renderIpam(true); },
  ipamDnsFilter: d => { ui.ipamDnsFilter = d.f; renderIpam(true); },
  ipamCellOpen: d => { if (ui.view !== 'ipam') return; const [s] = ipamCell(d.ip); if (s && s.vlan_id !== ui.ipamNet && ui.ipamTab === 'addr') { ui.ipamNet = s.vlan_id; renderIpam(true); } ipamCellPanel(d.ip); },
  ipamCopy: d => { (navigator.clipboard ? navigator.clipboard.writeText(d.v) : Promise.reject()).then(() => toast(d.v + ' kopiert'), () => toast(d.v)); },
  ipamPick: (d, el) => { const id = +d.id; el.checked ? ipamPick.add(id) : ipamPick.delete(id); renderIpam(true); },
  ipamPickAll: (d, el) => { if (el.checked) main.querySelectorAll('[data-act=ipamPick]').forEach(n => ipamPick.add(+n.dataset.id)); else ipamPick.clear(); renderIpam(true); },
  ipamDomSave: () => { const v = (ipamNames._dom ?? IPAM.domain).trim(); api('POST', '/api/settings/save', {dns_domain: v}).then(() => { IPAM.domain = v; toast('Domain gespeichert'); }, er => toast(er.message, true)); },
  ipamDnsAdd: () => {
    const dom = (ipamNames._dom ?? IPAM.domain).trim(), items = IPAM.missing.filter(m => ipamPick.has(m.id)).map(m => ({hostname: ipamSlug(ipamNames[m.id] ?? m.suggest), domain: dom, ip: m.ip, description: 'HomeAtlas: ' + m.name}));
    if (!items.length) return;
    if (!confirm(`${items.length} DNS-Einträge in ${SRC[IPAM.dns_target]} anlegen?\n\n` + items.slice(0, 12).map(i => `${i.hostname}${dom ? '.' + dom : ''} → ${i.ip}`).join('\n') + (items.length > 12 ? '\n…' : ''))) return;
    ipamWrite('/api/ipam/dns', {op: 'add', items}, `${items.length} DNS-Einträge angelegt`).then(ok => { if (ok) ipamPick.clear(); });
  },
  ipamDnsSet: d => { if (confirm(`DNS-Eintrag auf ${d.ip} ändern?`)) ipamWrite('/api/ipam/dns', {op: 'set', uuid: d.u, ip: d.ip}, 'DNS-Eintrag geändert'); },
  ipamDnsDel: d => { if (confirm(`DNS-Eintrag „${d.n}“ in der OPNsense löschen?`)) ipamWrite('/api/ipam/dns', {op: 'del', uuid: d.u}, 'DNS-Eintrag gelöscht'); },
  ipamDnsOne: d => {
    const [, c] = ipamCell(d.ip), back = () => ipamCellPanel(d.ip);
    openForm('DNS-Eintrag für ' + esc(d.ip), [[['hostname', 'Hostname'], ['domain', 'Domain']], ['description', 'Beschreibung']],
      {hostname: ipamSlug(ipamDevName(d.ip, c)), domain: ipamNames._dom ?? IPAM.domain, description: 'HomeAtlas'},
      async data => { if (await ipamWrite('/api/ipam/dns', {op: 'add', items: [{...data, ip: d.ip}]}, 'DNS-Eintrag angelegt')) setTimeout(back, 0); else throw new Error('nicht angelegt'); });
    ui.ipamBack = back;
  },
  ipamResAdd: d => {
    const [, c] = ipamCell(d.ip), back = () => ipamCellPanel(d.ip);
    openForm('DHCP-Reservierung für ' + esc(d.ip), [['mac', 'MAC-Adresse'], ['hostname', 'Hostname'], ['description', 'Beschreibung']],
      {mac: d.mac, hostname: ipamSlug(ipamDevName(d.ip, c)), description: 'HomeAtlas'},
      async data => { if (await ipamWrite('/api/ipam/dhcp', {op: 'add', ip: d.ip, ...data, domain: ipamNames._dom ?? IPAM.domain}, `Reservierung in ${SRC[IPAM.dhcp_target]} angelegt`)) setTimeout(back, 0); else throw new Error('nicht angelegt'); },
      `<div class="hint" style="margin-top:12px;font-size:12.5px">Wird in ${SRC[IPAM.dhcp_target]} angelegt. Das Gerät bekommt die Adresse beim nächsten Erneuern seiner Lease.</div>`);
    ui.ipamBack = back;
  },
  ipamResDel: d => { if (confirm(`DHCP-Reservierung für ${d.ip} löschen?`)) ipamWrite('/api/ipam/dhcp', {op: 'del', uuid: d.u}, 'Reservierung gelöscht'); },
  ipamNewDev: d => {
    const [s, c] = ipamCell(d.ip), mac = c && ((c.arp && c.arp.mac) || (c.lease && c.lease.mac) || (c.res && c.res.mac)) || '';
    deviceForm({type: 'other', ip: d.ip, mac, name: ipamDevName(d.ip, c), hostname: ipamDevName(d.ip, c), vlan_id: s ? s.vlan_id : '', rack_height: 1});
  },
  ipamShow: d => { const b = $('#side [data-view=ipam]'); b.click(); ui.ipamTab = 'addr'; ui.ipamCellIp = d.ip; const go = () => { if (IPAM) ACT.ipamCellOpen({ip: d.ip}); else setTimeout(go, 200); }; go(); },
  ispEdit: d => ispForm(dev(+d.id)),
  ispLink: d => {
    const net = dev(+d.id), cand = S.devices.filter(x => ['firewall', 'router'].includes(bt(x.type))).sort((a, b) => (bt(a.type) === 'router') - (bt(b.type) === 'router'));
    linkForm({kind: 'wan', a_id: cand.length ? cand[0].id : '', b_id: net.id});
  },
  typeEdit: d => typeForm(S.types.find(t => t.key === d.k)),
  typeNew: () => typeForm({}),
  typeDel: d => {
    const t = S.types.find(x => x.key === d.k), n = S.devices.filter(x => x.type === t.key).length;
    const msg = t.custom ? `Typ „${t.label}“ löschen?${n ? `\n${n} Gerät${n === 1 ? '' : 'e'} bekommen den Typ „${(TYPEDEF[t.base] || {}).label || t.base}“.` : ''}` : `„${t.label}“ auf den Standard zurücksetzen (Bezeichnung, Icon, Bereich, Erkennung)?`;
    if (confirm(msg)) run(async () => { await api('DELETE', '/api/types/' + encodeURIComponent(t.key)); await load(true); closePanel(); renderTypes(); }, t.custom ? 'Typ gelöscht' : 'Zurückgesetzt');
  },
  iconPick: () => { const f = document.createElement('input'); f.type = 'file'; f.multiple = true; f.accept = '.svg,.png,.webp,.jpg,.jpeg'; f.onchange = () => uploadFiles([...f.files]); f.click(); },
  iconDel: d => { if (confirm(`Icon „${d.n}“ löschen?${+d.u ? `\nEs wird ${d.u}× verwendet – dort erscheint wieder das Standard-Symbol.` : ''}`)) run(async () => { await api('DELETE', '/api/icons/' + encodeURIComponent(d.n)); await load(true); renderTypes(); }, 'Icon gelöscht'); },
  goTypes: () => { ui.view = 'types'; document.querySelectorAll('#side button[data-view]').forEach(x => { const on = x.dataset.view === 'system'; x.classList.toggle('on', on); x.toggleAttribute('aria-current', on); }); $('#crumb').textContent = 'Gerätetypen & Icons'; closePanel(); render(); main.scrollTop = 0; },
  navEdit: () => navEditPanel(),
  newNav: () => navForm({}),
  editNav: d => navForm(S.navlinks.find(l => l.id === +d.id)),
  delNav: d => { const l = S.navlinks.find(x => x.id === +d.id); if (confirm(`Link „${l.label}“ aus dem Menü entfernen?`)) run(async () => { await api('DELETE', '/api/navlinks/' + l.id); await load(true); navEditPanel(); }); },
  cancel: () => { if (ui.ipamBack) { const b = ui.ipamBack; ui.ipamBack = null; b(); } else if (ui.navBack) { ui.navBack = false; navEditPanel(); } else if (ui.sel && dev(ui.sel)) showDevice(ui.sel); else closePanel(); },
  show: d => { const x = dev(+d.id); if (x) showDevice(x.id); },
  goFinds: () => $('#tabs [data-view="finds"]').click(),
  fit: fitView,
  relayout: () => {
    if (!confirm('Alle Karten neu anordnen? Deine Positionen gehen verloren.')) return;
    if (ui.viewMode === 'rooms') { try { localStorage.removeItem('homeatlas.roompos'); } catch (e) { /* egal */ } } else for (const c of ui.cards.values()) { c.x = null; c.d.x = null; }
    renderTopo(); fitView();
  },
  viewMode: d => { ui.viewMode = d.m; closePanel(); renderTopo(); fitView(); },
  floorFilter: d => { ui.floorFilter = d.id === '' ? null : +d.id; closePanel(); renderTopo(); fitView(); },
  floors: () => showFloors(),
  bundle: () => { ui.bundleOn = !ui.bundleOn; try { localStorage.setItem('homeatlas.bundle', ui.bundleOn ? '1' : '0'); } catch (e) { /* gilt dann nur bis zum Neuladen */ } if (ui.panelMode === 'bundle') closePanel(); renderTopo(); },
  backupNow: async () => { try { toast('Sichere …'); const r = await api('POST', '/api/backups'); toast('Gesichert: ' + r.name); loadBackups(); } catch (e) { toast(e.message, true); } },
  backupDel: async d => { if (!confirm('Diese Sicherung löschen?')) return; try { await api('DELETE', '/api/backups/' + encodeURIComponent(d.name)); toast('Gelöscht'); loadBackups(); } catch (e) { toast(e.message, true); } },
  showRoom: d => showRoom(d.name),
  floorAdd: () => { const i = $('#floornew'); const name = i && i.value.trim(); if (!name) return toast('Name der Etage fehlt', true);
    run(async () => { await api('POST', '/api/floors', {name, sort: Math.max(0, ...(S.floors || []).map(f => f.sort || 0)) + 1}); await load(); showFloors(); }, 'Etage angelegt'); },
  floorRename: d => { const f = S.floors.find(x => x.id === +d.id); const i = $(`input[data-floor="${d.id}"]`); const name = i && i.value.trim();
    if (!f || !name || name === f.name) return; run(async () => { await api('PUT', '/api/floors/' + f.id, {name}); await load(); showFloors(); }, 'Umbenannt'); },
  floorMove: d => { const fl = floorsSorted(), i = fl.findIndex(f => f.id === +d.id), j = i + +d.dir; if (i < 0 || j < 0 || j >= fl.length) return;
    [fl[i], fl[j]] = [fl[j], fl[i]]; dropRoomPos(null); run(async () => { for (const [k, f] of fl.entries()) if (f.sort !== k + 1) await api('PUT', '/api/floors/' + f.id, {sort: k + 1}); await load(); showFloors(); }); },
  floorDel: d => { const f = S.floors.find(x => x.id === +d.id); if (!f) return; const n = (S.rooms || []).filter(r => r.floor_id === f.id).length;
    if (!confirm(`Etage „${f.name}“ löschen?${n ? ` ${n} ${n === 1 ? 'Raum steht' : 'Räume stehen'} danach ohne Etage da.` : ''}`)) return;
    if (ui.floorFilter === f.id) ui.floorFilter = null; run(async () => { await api('DELETE', '/api/floors/' + f.id); dropRoomPos((S.rooms || []).filter(r => r.floor_id === f.id).map(r => r.name)); await load(); showFloors(); }, 'Etage gelöscht'); },
  vfilter: d => { ui.vfilter = ui.vfilter === +d.id ? null : +d.id; renderTopo(); },
  newDevice: d => deviceForm({type: d.parent ? 'container' : 'server', parent_id: d.parent || '', rack_height: 1}),
  editDevice: d => deviceForm(dev(+d.id)),
  delDevice: d => { const x = dev(+d.id), n = kidsOf(x.id).length; if (confirm(x.type === 'group' ? `Bereich „${x.name}“ auflösen? Die ${n} Geräte darin bleiben erhalten.` : `„${x.name}“${n ? ` samt ${n} enthaltenen Einträgen` : ''} löschen?`)) { closePanel(); run(() => api('DELETE', '/api/devices/' + x.id)); } },
  addAddr: d => { const x = dev(+d.id); ui.sel = x.id; openForm('Weitere Adresse', [[['ip', 'IP-Adresse'], ['mac', 'MAC-Adresse']],
    ['label', 'Bezeichnung (z. B. eth1, Storage-Netz)'], ['note', 'Notiz', 'area'], ['vlan_id', 'Netzwerk (leer = automatisch nach Subnetz)', 'select', vlanOpts()]], {},
    data => api('POST', `/api/devices/${x.id}/addrs`, data), '', true); },
  editAddr: d => { const x = dev(+d.id), a = addrsOf(x)[+d.idx]; ui.sel = x.id; openForm(`Adresse ${esc(a.ip || a.mac)}`, [[['ip', 'IP-Adresse'], ['mac', 'MAC-Adresse']],
    ['label', 'Bezeichnung (z. B. eth1, Storage-Netz)'], ['note', 'Notiz', 'area'], ['vlan_id', 'Netzwerk (leer = automatisch nach Subnetz)', 'select', vlanOpts()]], a,
    data => api('PUT', `/api/devices/${x.id}/addrs/${d.idx}`, data), '', true); },
  editPrimary: d => { const x = dev(+d.id), m = x.meta || {}; ui.sel = x.id; openForm(`Hauptadresse ${esc(x.ip || x.mac || '')}`,
    [['label', 'Bezeichnung (z. B. eth0, Verwaltung)'], ['note', 'Notiz', 'area']], {label: m.primary_label, note: m.primary_note},
    data => api('PUT', '/api/devices/' + x.id, {meta: {primary_label: data.label || null, primary_note: data.note || null}}), '', true); },
  editMemo: d => { const x = dev(+d.id); ui.sel = x.id; openForm(`Notizen zu ${esc(x.name)}`, [['memo', 'Notizen', 'area'], ['memo_show', 'Auf der Karte anzeigen', 'check']],
    {memo: x.memo, memo_show: x.memo_show}, data => api('PUT', '/api/devices/' + x.id, data), '', true); },
  memoToggle: d => { const x = dev(+d.id); run(() => api('PUT', '/api/devices/' + x.id, {memo_show: x.memo_show ? 0 : 1})); },
  addrPrimary: d => run(() => api('POST', `/api/devices/${d.id}/addrs/${d.idx}/primary`), 'Hauptadresse gewechselt'),
  delAddr: d => { if (confirm('Adresse entfernen? Beim nächsten Scan taucht sie wieder als Fund auf.')) run(() => api('DELETE', `/api/devices/${d.id}/addrs/${d.idx}`)); },
  merge: d => {
    const x = dev(+d.id); ui.sel = x.id;
    const cand = S.devices.filter(o => o.id !== x.id && !['app', 'service', 'internet'].includes(o.type)).map(o => [o.id, o.name + (o.ip ? ' · ' + o.ip : '')]);
    if (!cand.length) return toast('Kein zweites Gerät vorhanden');
    openForm(`„${esc(x.name)}“ zusammenführen`, [['other_id', 'Dieses Gerät geht in „' + esc(x.name) + '“ auf', 'select', cand]], {},
      data => api('POST', `/api/devices/${x.id}/merge`, data),
      '<p class="muted" style="flex-basis:100%;font-size:12.5px;margin:6px 0 0">IP und MAC des gewählten Geräts werden zu einer weiteren Adresse. Kabel, enthaltene Geräte und Anbindungen wandern mit, der zweite Eintrag wird entfernt.</p>', true);
  },
  attach: d => {
    const f = S.discoveries.find(z => z.id === +d.id);
    const cand = S.devices.filter(o => !['app', 'service', 'internet'].includes(o.type)).map(o => [o.id, o.name + (o.ip ? ' · ' + o.ip : '')]);
    if (!cand.length) return toast('Noch kein Gerät dokumentiert');
    openForm(`${esc(f.ip)} hinzufügen zu`, [['device_id', 'Gerät', 'select', cand]], {},
      async data => { await api('POST', `/api/devices/${data.device_id}/attach/${f.id}`); });
  },
  netMode: d => { ui.netMode = d.m; renderNets(); },
  netSort: d => { ui.netSort = ui.netSort.k === d.k ? {k: d.k, dir: -ui.netSort.dir} : {k: d.k, dir: 1}; fillNets(); },
  netCsv: () => {
    const q = x => '"' + String(x ?? '').replace(/"/g, '""') + '"';
    const lines = [['Status', 'IP', 'Gerät', 'Hostname', 'Typ', 'Raum', 'MAC', 'Hersteller', 'VLAN', 'Netzwerk'].map(q).join(';'),
      ...netFiltered().map(r => { const v = vlan(r.vlan_id) || {}; return [STATUS[r.status], r.ip, r.name, r.hostname, r.type, r.room || '', r.mac, r.vendor, v.vid ?? '', v.name || ''].map(q).join(';'); })];
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob(['\ufeff' + lines.join('\r\n')], {type: 'text/csv'})); a.download = 'homeatlas-adressen.csv'; a.click();
  },
  jump: d => {
    const x = dev(+d.id), c = ui.cards.get(topOf(x.id)); if (!c) return;
    cam.k = Math.max(cam.k, 0.75); cam.x = main.clientWidth / 2 - (c.x + c.w / 2) * cam.k; cam.y = main.clientHeight / 2 - (c.y + Math.min(c.h, 300) / 2) * cam.k;
    applyCam(); $('#tres').hidden = true; $('#topoq').value = ''; showDevice(x.id);
  },
  newWlan: () => wlanForm({}),
  editWlan: d => wlanForm(wlan(+d.id)),
  delWlan: d => { if (confirm('WLAN löschen? Geräte und Verbindungen bleiben erhalten.')) { closePanel(); run(() => api('DELETE', '/api/wlans/' + d.id)); } },
  selMode: () => { ui.selMode = !ui.selMode; if (!ui.selMode) multi.clear(); bulkBar(); renderTopo(); },
  rowSel: d => toggleMulti(+d.id),
  rowAll: (d, el) => { const ids = [...new Set(netFiltered().filter(r => r.id).map(r => r.id))]; for (const id of ids) if (multi.has(id) !== el.checked) toggleMulti(id); },
  bulkClear: () => { multi.clear(); ui.selMode = false; bulkBar(); render(); },
  bulkDel: () => {
    const ids = [...multi], kids = ids.reduce((a, id) => a + kidsOf(id).filter(k => !multi.has(k.id)).length, 0);
    if (!confirm(`${ids.length} Geräte${kids ? ` samt ${kids} enthaltenen Einträgen` : ''} löschen?`)) return;
    closePanel(); multi.clear();
    run(async () => { for (const id of ids) if (dev(id)) await api('DELETE', '/api/devices/' + id).catch(() => {}); }, 'Gelöscht');
  },
  bulkEdit: () => {
    const ids = [...multi], keep = [['', '– unverändert –']];
    openForm(`${ids.length} Geräte ändern`, [
      [['type', 'Typ', 'select', [...keep, ...typeOpts()]], ['vlan_id', 'Netzwerk', 'select', [...keep, ['none', '– keins –'], ...S.vlans.map(v => [v.id, v.vid != null ? `${vtag(v)} · ${v.name}` : v.name])]]],
      ['parent_id', 'Läuft auf / gehört zu', 'select', [...keep, ['none', '– eigenständig –'], ...S.devices.filter(d => !multi.has(d.id) && !['app', 'service'].includes(d.type)).map(d => [d.id, d.name])]],
      [['model', 'Modell (leer = unverändert)'], ['os', 'System (leer = unverändert)']], ['room', 'Raum (leer = unverändert, „-“ = Raum entfernen)'], ['icon', 'Icon (leer = unverändert)'], ['note', 'Notiz (leer = unverändert)'],
    ], {}, async data => {
      const patch = {};
      for (const [k, v] of Object.entries(data)) if (v !== '') patch[k] = v === 'none' || (k === 'room' && v === '-') ? '' : v;
      if (!Object.keys(patch).length) throw new Error('Nichts zum Ändern ausgewählt');
      let fail = 0;
      for (const id of ids) await api('PUT', '/api/devices/' + id, patch).catch(() => { fail++; });
      if (fail) throw new Error(`${fail} von ${ids.length} Geräten ließen sich nicht ändern`);
    }, `<p class="muted" style="flex-basis:100%;font-size:12.5px;margin:6px 0 0">${ids.slice(0, 8).map(id => esc(dev(id).name)).join(', ')}${ids.length > 8 ? ' …' : ''}</p>`);
  },
  bulkMerge: () => {
    const ids = [...multi];
    openForm(`${ids.length} Geräte zusammenführen`, [['target', 'Dieses Gerät bleibt bestehen', 'select', ids.map(id => [id, dev(id).name + (dev(id).ip ? ' · ' + dev(id).ip : '')])]], {},
      async data => { for (const id of ids) if (id !== +data.target) await api('POST', `/api/devices/${data.target}/merge`, {other_id: id}); multi.clear(); },
      '<p class="muted" style="flex-basis:100%;font-size:12.5px;margin:6px 0 0">Die anderen Einträge gehen in diesem auf: Ihre Adressen werden zu weiteren Adressen, Kabel und enthaltene Geräte wandern mit. Das lässt sich nicht rückgängig machen.</p>');
  },
  shelfAdd: d => {
    const sh = dev(+d.id), free = S.devices.filter(x => !x.parent_id && !x.rack_id && !shelfOf(x) && !PASSIVE.has(x.type) && x.type !== 'group');
    if (!free.length) return toast('Kein freies Gerät vorhanden');
    ui.sel = sh.id;
    openForm(`Auf „${esc(sh.name)}“ stellen`, [['dev', 'Gerät', 'select', free.map(x => [x.id, x.name])]], {}, data => api('PUT', '/api/devices/' + data.dev, {meta: {shelf: sh.id}}), '', true);
  },
  shelfRemove: d => run(() => api('PUT', '/api/devices/' + d.id, {meta: {shelf: null}})),
  ppPort: d => {
    const p = dev(+d.id), k = +d.port, pm = {...ppMap(p)}, e = pm[k] || {};
    const sws = [['', '– keiner –'], ...S.devices.filter(x => ['switch', 'router', 'firewall'].includes(x.type)).map(x => [x.id, x.name])];
    openForm(`${esc(p.name)} · Port ${k}`, [['label', 'Beschriftung (z. B. Dose Büro 2)'], ['dev', 'Endgerät hinter der Dose', 'select', devOpts()],
      [['sw', 'Gepatcht auf Switch', 'select', sws], ['sw_port', 'Switch-Port', 'text', 'z. B. 5']], ['note', 'Notiz']],
      {label: e.label || '', dev: e.dev || '', sw: e.sw || '', sw_port: e.sw_port || '', note: e.note || ''}, async data => {
        const v = {label: (data.label || '').trim(), dev: data.dev ? +data.dev : null, sw: data.sw ? +data.sw : null, sw_port: (data.sw_port || '').trim(), note: (data.note || '').trim()};
        if (ppUsed(v)) pm[k] = Object.fromEntries(Object.entries(v).filter(([, x]) => x)); else delete pm[k];
        await ppSave(p, pm); ui.sel = p.id;
      }, ppUsed(e) ? `<button class="btn" type="button" data-act="ppClear" data-id="${p.id}" data-port="${k}">Port leeren</button>` : '', true);
  },
  ppClear: d => { const p = dev(+d.id), pm = {...ppMap(p)}; delete pm[+d.port]; ui.sel = p.id; run(() => ppSave(p, pm), 'Port geleert').then(() => showDevice(p.id)); },
  ppBulk: d => {
    const p = dev(+d.id), pm = ppMap(p), n = ppN(p);
    const text = Array.from({length: n}, (_, i) => i + 1).map(k => `${k}: ${(pm[k] || {}).label || ''}`).join('\n');
    openForm(`${esc(p.name)} · Beschriftungen`, [['list', 'Eine Zeile je Port: „Nummer: Beschriftung“. Leere Beschriftung entfernt nur die Beschriftung.', 'area']], {list: text}, async data => {
      const next = {...pm};
      for (const line of (data.list || '').split('\n')) {
        const m = line.match(/^\s*(\d+)\s*[:.;\t-]?\s*(.*)$/); if (!m) continue;
        const k = +m[1]; if (k < 1 || k > n) continue;
        const e = {...(next[k] || {}), label: m[2].trim()}; if (!e.label) delete e.label;
        if (ppUsed(e)) next[k] = e; else delete next[k];
      }
      await ppSave(p, next); ui.sel = p.id;
    }, '', true);
    const ta = $('[name=list]', panel); if (ta) ta.rows = Math.min(24, n + 1);
  },
  ppPorts: d => { const n = prompt('Anzahl der Ports (1–96):', (dev(+d.id).meta || {}).ports_n || 24); if (n) run(() => api('PUT', '/api/devices/' + d.id, {meta: {ports_n: Math.min(96, Math.max(1, +n || 24))}})); },
  newGroup: () => openForm('Neuer Bereich', [['name', 'Name (z. B. Smarthome-Lampen)'], ['note', 'Beschreibung'], ['vlan_id', 'Netzwerk (für die Rahmenfarbe)', 'select', vlanOpts()], ['icon', 'Icon']],
    {icon: 'type-group'}, async data => { if (!data.name) throw new Error('Name fehlt'); ui.sel = (await api('POST', '/api/devices', {...data, type: 'group'})).id; }, '', true),
  groupAdd: d => {
    const g = dev(+d.id), cand = S.devices.filter(x => !x.parent_id && x.id !== g.id && x.type !== 'group' && !PASSIVE.has(x.type) && x.type !== 'internet');
    if (!cand.length) return toast('Keine eigenständigen Geräte vorhanden');
    ui.sel = g.id;
    openForm(`Zu „${esc(g.name)}“ hinzufügen`, [['ids', 'Geräte (Mehrfachauswahl)', 'multi', cand.map(x => [x.id, x.name + (x.ip ? ' · ' + x.ip : '')])]], {ids: []},
      async data => { if (!data.ids.length) throw new Error('Kein Gerät gewählt'); for (const id of data.ids) await api('PUT', '/api/devices/' + id, {parent_id: g.id}); }, '', true);
  },
  bulkGroup: () => {
    const ids = [...multi].filter(id => dev(id).type !== 'group'), groups = S.devices.filter(x => x.type === 'group' && !multi.has(x.id));
    openForm(`${ids.length} Geräte gruppieren`, [['target', 'Bereich', 'select', [['new', '＋ Neuer Bereich'], ...groups.map(g => [g.id, g.name])]],
      ['gname', 'Name des neuen Bereichs', 'text', 'z. B. Smarthome-Lampen']], {target: groups.length ? groups[0].id : 'new'},
      async data => {
        let gid = +data.target;
        if (data.target === 'new') { if (!data.gname) throw new Error('Name für den neuen Bereich fehlt'); gid = (await api('POST', '/api/devices', {name: data.gname, type: 'group', icon: 'type-group'})).id; }
        let fail = 0;
        for (const id of ids) await api('PUT', '/api/devices/' + id, {parent_id: gid}).catch(() => { fail++; });
        multi.clear(); ui.selMode = false;
        if (fail) throw new Error(`${fail} Geräte ließen sich nicht verschieben`);
      });
    const f = n => $(`[name=${n}]`, panel), sync = () => { f('gname').closest('label').hidden = f('target').value !== 'new'; };
    f('target').addEventListener('change', sync); sync();
  },
  delNever: () => { if (confirm('Alle Checks entfernen, die noch nie erreichbar waren?')) { ui.MON = null; run(async () => { const r = await api('DELETE', '/api/monitor/never'); setTimeout(() => toast(`${r.removed} Checks entfernt`), 50); }); } },
  monArea: d => { monOpen.add(d.k); $('#monbody').innerHTML = monBody(); },
  newCheck: d => { const x = d.dev ? dev(+d.dev) : null; checkForm({device_id: x ? x.id : '', kind: 'ping', target: x ? (x.ip || x.hostname || '') : '', interval_s: 60, enabled: 1}); },
  editCheck: d => { const c = (ui.MON && ui.MON.checks.find(x => x.id === +d.id)) || S.checks.find(x => x.id === +d.id); if (c) checkForm({...c, device: (dev(c.device_id) || {}).name}); },
  delCheck: d => { if (confirm('Check samt Verlauf löschen?')) { closePanel(); ui.MON = null; run(() => api('DELETE', '/api/monitor/checks/' + d.id)); } },
  runCheck: async d => { try { toast('Prüfe …'); const r = await api('POST', `/api/monitor/checks/${d.id}/run`); toast(r.last_error ? 'Fehlgeschlagen: ' + r.last_error : `In Ordnung${r.last_ms != null ? ' · ' + Math.round(r.last_ms) + ' ms' : ''}`, !!r.last_error); load(true); } catch (e) { toast(e.message, true); } },
  genChecks: async () => {
    let p; try { p = await api('GET', '/api/monitor/plan'); } catch (e) { return toast(e.message, true); }
    const total = Object.values(p.new).reduce((a, b) => a + b, 0);
    if (!total) return toast('Für alle dokumentierten Geräte gibt es schon Checks');
    const on = new Set(['network', 'servers', 'storage', 'apps']);
    openForm('Checks aus der Dokumentation', Object.entries(p.areas).filter(([k]) => p.new[k]).map(([k, n]) => ['a_' + k, `${n} · ${p.new[k]} ${p.new[k] === 1 ? 'neuer Check' : 'neue Checks'}`, 'check']),
      Object.fromEntries(Object.keys(p.areas).map(k => ['a_' + k, on.has(k) ? 1 : 0])),
      async data => { const areas = Object.keys(data).filter(k => data[k]).map(k => k.slice(2)); const r = await api('POST', '/api/monitor/generate', {areas}); ui.MON = null; setTimeout(() => toast(`${r.created} Checks angelegt – erste Ergebnisse in wenigen Sekunden`), 50); },
      '<p class="muted" style="flex-basis:100%;font-size:12.5px;margin:6px 0 0">Je Gerät mit IP ein Ping, je bekanntem Dienst-Port ein Port-Check, je Weboberfläche ein HTTP-Check. Vorhandene Checks bleiben unverändert; Clients und Rack-Platzhalter werden nie überwacht.</p>');
  },
  testNotify: async () => { try { const r = await api('POST', '/api/monitor/test-notify'); toast(`Testmeldung an ${r.sent} ${r.sent === 1 ? 'Ziel' : 'Ziele'} gesendet`); } catch (e) { toast(e.message, true); } },
  notiNew: d => notiForm({kind: d.kind}),
  notiEdit: d => notiForm(NOTI.notifiers.find(n => n.id === +d.id)),
  notiTest: async d => { try { toast('Sende …'); await api('POST', `/api/notifiers/${d.id}/test`); toast('Testmeldung gesendet'); } catch (e) { toast(e.message, true); } loadNotifiers(); },
  notiDel: async d => { if (!confirm('Dieses Benachrichtigungsziel löschen?')) return; try { await api('DELETE', '/api/notifiers/' + d.id); closePanel(); toast('Gelöscht'); renderSystem(); } catch (e) { toast(e.message, true); } },
  newLink: d => linkForm({a_id: +d.id, speed: '1G', kind: d.kind || 'cable'}),
  editLink: d => showLink(+d.id),
  delLink: d => { closePanel(); run(() => api('DELETE', '/api/links/' + d.id)); },
  newRack: () => openForm('Neues Rack', [['name', 'Name'], [['units', 'Höheneinheiten', 'number'], ['location', 'Standort']], ['note', 'Notiz']], {units: 24},
    async data => { if (!data.name) throw new Error('Name fehlt'); await api('POST', '/api/racks', data); }),
  editRack: d => { const r = S.racks.find(x => x.id === +d.id); openForm(esc(r.name), [['name', 'Name'], [['units', 'Höheneinheiten', 'number'], ['location', 'Standort']], ['note', 'Notiz']], r,
    async data => { await api('PUT', '/api/racks/' + r.id, data); }, `<button class="btn bad" type="button" data-act="delRack" data-id="${r.id}">Löschen</button>`); },
  delRack: d => { if (confirm('Rack löschen? Die Geräte bleiben erhalten.')) { closePanel(); run(() => api('DELETE', '/api/racks/' + d.id)); } },
  newVlan: () => vlanForm({}),
  editVlan: d => vlanForm(vlan(+d.id)),
  delVlan: d => { if (confirm('Netzwerk löschen? Die Geräte bleiben erhalten.')) { closePanel(); run(() => api('DELETE', '/api/vlans/' + d.id)); } },
  scan: d => run(() => api('POST', `/api/vlans/${d.id}/scan`), 'Scan gestartet – Ergebnisse erscheinen unter „Funde“'),
  updSkip: d => run(() => api('POST', `/api/updates/${d.id}/skip`, {key: d.key, undo: !!d.undo}), d.undo ? 'Wird wieder gemeldet' : 'Übersprungen'),
  staleDo: d => {
    const {open, finds} = staleList(), op = d.op;
    const ids = op === 'discard' ? finds.map(f => f.id) : d.id === 'all' ? open.map(x => x.id) : [+d.id];
    if (op === 'delete') {
      const n = ids.length, kids = S.devices.filter(x => ids.includes(x.parent_id)).length;
      if (!confirm(n === 1 ? `„${dev(ids[0]).name}“ löschen?${kids ? ` Die ${kids} Geräte darunter werden mitgelöscht.` : ''}` :
        `${n} Geräte löschen?${kids ? ` Dazu ${kids} Geräte, die darunter hängen.` : ''} Eine Sicherung gibt es unter System.`)) return;
    }
    run(() => api('POST', '/api/stale/cleanup', {[op]: ids}), {delete: ids.length === 1 ? 'Gelöscht' : `${ids.length} Geräte gelöscht`, keep: 'Wird behalten', unkeep: 'Wird wieder geprüft', discard: 'Alte Funde verworfen'}[op]);
  },
  approve: d => run(() => api('POST', `/api/discoveries/${d.id}/approve`), 'Übernommen'),
  ignore: d => run(() => api('POST', `/api/discoveries/${d.id}/ignore`)),
  restore: d => run(() => api('POST', `/api/discoveries/${d.id}/restore`)),
  newInteg: d => {
    const x = d.dev ? dev(+d.dev) : null, s = x && d.sug != null ? x.meta.suggestions[+d.sug] : null;
    const cfg = s ? {...s.config} : {};
    if (d.kind === 'docker' && x && isLocal(x.ip)) cfg.url = '';   // der Host, auf dem HomeAtlas läuft: Socket statt Netzwerk-API
    integForm({kind: d.kind, device_id: x ? x.id : '', name: x ? x.name : '', config: cfg});
  },
  integPick: () => integPick(),
  editInteg: d => integForm(S.integrations.find(i => i.id === +d.id)),
  delInteg: d => { if (confirm('Anbindung löschen? Bereits ausgelesene Geräte bleiben erhalten.')) run(async () => { await api('DELETE', '/api/integrations/' + d.id); closePanel(); }); },
  sync: d => run(async () => { toast('Synchronisiere …'); const r = await api('POST', `/api/integrations/${d.id}/sync`); toast(r.status, r.status.startsWith('Fehler')); }),
  logout: async () => { const r = await fetch('/api/auth/logout', {method: 'POST'}).then(x => x.json()).catch(() => ({})); location.href = r.redirect || '/login'; },
  pwUser: async d => {
    const pw = prompt(`Neues Passwort für „${d.name}“ (mindestens 10 Zeichen). Das Konto wird überall abgemeldet.`);
    if (!pw) return;
    try { await api('PUT', '/api/auth/users/' + d.id, {password: pw}); toast('Passwort gesetzt'); } catch (x) { toast(x.message, true); }
  },
  delUser: async d => {
    if (!confirm(`Benutzer „${d.name}“ löschen?`)) return;
    try { await api('DELETE', '/api/auth/users/' + d.id); renderSystem(); } catch (x) { toast(x.message, true); }
  },
  pick: d => {
    const f = document.createElement('input'); f.type = 'file'; f.accept = d.kind === 'restore' ? '.json' : '.yaml,.yml';
    f.onchange = async () => {
      const text = await f.files[0].text();
      if (d.kind === 'restore' && !confirm('Alle vorhandenen Daten ersetzen?')) return;
      run(() => d.kind === 'restore' ? api('POST', '/api/restore/all', JSON.parse(text)) : api('POST', '/api/import/inventory', text, true), 'Importiert');
      ui.camSet = false;
    };
    f.click();
  },
  svgExport: async () => {
    const svg = $('#svg').cloneNode(true), cs = [...ui.cards.values()];
    const x0 = Math.min(...cs.map(c => c.x)) - 40, y0 = Math.min(...cs.map(c => c.y)) - 40;
    const w = Math.max(...cs.map(c => c.x + c.w)) + 40 - x0, h = Math.max(...cs.map(c => c.y + c.h)) + 40 - y0;
    svg.querySelector('#world').setAttribute('transform', `translate(${-x0},${-y0})`);
    svg.querySelector('#world').classList.remove('focus');
    svg.setAttribute('xmlns', 'http://www.w3.org/2000/svg'); svg.setAttribute('viewBox', `0 0 ${w} ${h}`); svg.setAttribute('width', w); svg.setAttribute('height', h);
    svg.removeAttribute('id');
    for (const im of svg.querySelectorAll('image')) {   // Icons einbetten, damit die Datei allein funktioniert
      try { const t = await (await fetch(im.getAttribute('href'))).text(); im.setAttribute('href', 'data:image/svg+xml;base64,' + btoa(unescape(encodeURIComponent(t)))); } catch (e) { /* Icon bleibt verlinkt */ }
    }
    svg.insertAdjacentHTML('afterbegin', `<rect width="100%" height="100%" fill="${PAL.BG}"/><style>text{font-family:"Fira Sans",sans-serif}text.m{font-family:"Fira Code",monospace}.hit{fill:none;stroke:none}</style>`);
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(svg)], {type: 'image/svg+xml'}));
    a.download = 'homelab.svg'; a.click();
  },
});
document.addEventListener('keydown', e => { if (e.key === 'Escape') navDrawer(false); });
