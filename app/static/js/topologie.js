// HomeAtlas – Topologie: Karten, Linien, Bündel, Räume und Etagen.
import {hook, ui} from './zustand.js';
import {$, ACCESS, GAP, IMG, IP4MODE, LK, NOFLOOR, NOROOM, PAD, PAL, PASSIVE, S, SPEED_W, T, TAB, TYPES, addrsOf, ago, api, bwTxt, cam, chipKids, dev, esc, fit, floorKey, floorsSorted, icon, inVlan, isNet, ispOf, kidsOf, liveOf, liveTxt, lkCol, lkOf, main, match, multi, ro, roomEntry, roomOf, roomPos, saveRoomPos, searchBox, ssidsOf, statusDot, toast, topOf, tw, typeIcon, vcol, vtag, wlan} from './kern.js';
// ------------------------------------------------------------ Topologie: Karten
// Notizen auf der Karte: Text auf die Breite umbrechen, höchstens `max` Zeilen
const memoOn = d => !!(d.memo_show && (d.memo || '').trim());
function wrapText(text, width, size, max) {
  const out = [];
  for (const para of String(text).split(/\r?\n/)) {
    let line = '';
    for (const word of para.split(/\s+/).filter(Boolean)) {
      const t = line ? line + ' ' + word : word;
      if (tw(t, size) <= width || !line) line = t; else { out.push(line); line = word; }
    }
    out.push(line);
  }
  while (out.length && !out[out.length - 1]) out.pop();
  if (out.length > max) { out.length = max; out[max - 1] = fit(out[max - 1] + ' …', width, size); if (!out[max - 1].endsWith('…')) out[max - 1] += ' …'; }
  return out.map(l => fit(l, width, size));
}
function chipH(c) {
  const g = chipKids(c).length;
  return (c.ip || c.hostname ? 60 : 46) + (memoOn(c) ? 15 : 0) + (g ? g * 19 + 8 : 0);
}
// Updates, die Anbindungen am Gerät gemeldet haben (meta.updates), ohne übersprungene Versionen
const updMark = u => u.latest || (u.count != null ? String(u.count) : '') || '1';
const updPending = d => { const m = (d && d.meta) || {}, sk = m.update_skip || {}; return (m.updates || []).filter(u => u.available && sk[u.key] !== updMark(u)); };
const UPD_SRC = {unifi: 'UniFi', opnsense: 'OPNsense', proxmox: 'Proxmox', synology: 'Synology', homeassistant: 'Home Assistant'};
function updBadge(d, x, y) {
  const n = updPending(d).length; if (!n) return '';
  return `<g class="updb"><title>${n} ${n === 1 ? 'Update' : 'Updates'} verfügbar</title><circle cx="${x}" cy="${y}" r="6.5" fill="#d9822b"/>` +
    `<path d="M${x} ${y + 3.2}V${y - 3}M${x - 2.6} ${y - 0.6}L${x} ${y - 3.2}L${x + 2.6} ${y - 0.6}" stroke="#fff" stroke-width="1.6" fill="none" stroke-linecap="round" stroke-linejoin="round"/></g>`;
}
function updSection(d) {
  const all = ((d.meta || {}).updates || []), open = updPending(d); if (!all.length) return '';
  const sk = (d.meta || {}).update_skip || {};
  const row = u => {
    const skipped = u.available && sk[u.key] === updMark(u);
    const ver = u.available ? `${esc(u.installed || '?')} → <b>${esc(u.latest || (u.count != null ? u.count + ' Pakete' : 'neu'))}</b>` : esc(u.installed || 'aktuell');
    return `<div class="rowl"><span class="dot ${u.available && !skipped ? 'warn' : 'online'}" style="${u.available && !skipped ? 'background:#d9822b' : ''}"></span>` +
      `<span style="flex:1;min-width:0">${esc(u.title)} <span class="muted" style="font-size:12px">${ver}${u.count && u.latest ? ` · ${u.count} Pakete` : ''}` +
      ` · ${esc(UPD_SRC[u.source] || u.source)}${skipped ? ' · übersprungen' : ''}</span></span>` +
      (u.url ? `<a class="btn sm" href="${esc(u.url)}" target="_blank" rel="noopener">Hinweise</a>` : '') +
      (ro() || !u.available ? '' : skipped ? `<button class="btn sm" data-act="updSkip" data-id="${d.id}" data-key="${esc(u.key)}" data-undo="1">Wieder melden</button>`
        : `<button class="btn sm" data-act="updSkip" data-id="${d.id}" data-key="${esc(u.key)}" title="Diese Version nicht mehr melden">Überspringen</button>`) + '</div>';
  };
  const ck = Math.max(...all.map(u => u.checked || 0));
  return `<h3>Updates${open.length ? ` (${open.length} offen)` : ''}</h3>` + all.map(row).join('') +
    `<div class="muted" style="font-size:12px;margin-top:4px">Stand der eigenen Prüfung der Geräte, abgefragt ${ck ? 'vor ' + ago(ck) : '–'}</div>`;
}
function updatesHtml() {
  const list = S.devices.filter(d => updPending(d).length).sort((a, b) => a.name.localeCompare(b.name));
  const known = S.devices.filter(d => ((d.meta || {}).updates || []).length).length;
  if (!known) return `<h3 class="faint" style="margin-top:26px">Updates</h3><div class="hint">Noch keine Update-Stände. Sie kommen von den Anbindungen: UniFi (Firmware), ` +
    `OPNsense, Proxmox (Pakete), Synology (DSM) und Home Assistant (alle update-Entitäten).</div>`;
  return `<h3 class="faint" style="margin-top:26px">Updates (${list.length} ${list.length === 1 ? 'Gerät' : 'Geräte'} von ${known} geprüften)</h3>` +
    (list.length ? '<div class="box">' + list.map(d => `<div class="rowl"><img src="${icon(d)}" width="18" height="18" alt=""><a href="#" data-act="show" data-id="${d.id}">${esc(d.name)}</a>` +
      `<span class="muted" style="font-size:12px;flex:1;min-width:0">${updPending(d).map(u => `${esc(u.title)} ${esc(u.installed || '')}${u.latest ? ' → ' + esc(u.latest) : u.count ? ` (${u.count} Pakete)` : ''}`).join(' · ')}</span></div>`).join('') + '</div>'
      : '<div class="hint">Alles aktuell, soweit die Geräte es selbst wissen.</div>');
}
function chipSvg(c, x, y, w, parentVlan) {
  const h = chipH(c), col = vcol(c.vlan_id), gk = chipKids(c);
  const stroke = c.vlan_id && c.vlan_id !== parentVlan ? col : PAL.BORDER;
  const off = (ui.vfilter && !inVlan(c, ui.vfilter) ? ' off' : '') + (multi.has(c.id) ? ' msel' : '');
  const pr = c.meta && LK[c.meta.proto], tag = c.meta && c.meta.vmid ? (c.type === 'vm' ? 'VM ' : 'CT ') + c.meta.vmid : pr ? pr.short : '';
  const tagW = tag ? tw(tag, 10.5, 400, true) + 8 : 0;
  let s = `<g class="chip${off}" data-id="${c.id}" transform="translate(${x.toFixed(1)},${y.toFixed(1)})">` +
    `<rect class="cb" width="${w.toFixed(1)}" height="${h}" rx="8" fill="${PAL.CHIP}" stroke="${stroke}" stroke-width="1.2"/>` +
    IMG(c.icon || typeIcon(c.type), 10, 11, 22) +
    T(40, 21, fit(c.name, w - 62 - tagW, 13.5, 600), {size: 13.5, weight: 600}) +
    (tag ? T(w - 22, 20, tag, {size: 10.5, fill: pr && !(c.meta || {}).vmid ? pr.col : PAL.FAINT, mono: true, anchor: 'end'}) : '') +
    statusDot(c, w - 11, 16, 3.6) + updBadge(c, w - 11, 34) +
    T(40, 36, fit(c.note || c.os || TYPES[c.type] || '', w - 50, 11, 400), {size: 11, fill: PAL.MUTED});
  if (c.ip || c.hostname) {
    const a = c.url && c.hostname ? c.hostname : [c.ip, addrsOf(c).length ? '+' + addrsOf(c).length : '', c.hostname].filter(Boolean).join(' · ');
    s += T(40, 51, fit(a, w - 50, 11, 400, true), {size: 11, mono: true, fill: c.url && c.hostname ? PAL.LINK : col});
  }
  const my = c.ip || c.hostname ? 62 : 48;
  if (memoOn(c)) s += T(40, my + 5, fit('✎ ' + c.memo.trim().split(/\r?\n/)[0], w - 50, 10.5), {size: 10.5, fill: '#d9c58a'});
  gk.forEach((g, i) => {
    const gy = my + (memoOn(c) ? 15 : 0) + i * 19;
    const right = g.hostname || g.note || '';
    const nameW = Math.min(tw(g.name, 12, 500), w * 0.5);
    s += IMG(g.icon || typeIcon(g.type), 13, gy, 14) + T(34, gy + 11, fit(g.name, w * 0.5, 12, 500), {size: 12, weight: 500}) +
      T(w - 10, gy + 11, fit(right, w - 54 - nameW, 10.5, 400, true), {size: 10.5, mono: true, anchor: 'end',
        fill: g.url ? PAL.LINK : PAL.MUTED});
  });
  return s + '</g>';
}
function folder(w, h, tabW, stroke, dash) {
  const r = 10, t = TAB, s = 14;
  return `<path class="frame" d="M${r},0 H${tabW - s - 4} q6,0 9,5 l${s - 5},${t - 10} q3,5 9,5 H${w - r} a${r},${r} 0 0 1 ${r},${r} ` +
    `V${h - r} a${r},${r} 0 0 1 -${r},${r} H${r} a${r},${r} 0 0 1 -${r},-${r} V${r} a${r},${r} 0 0 1 ${r},-${r} z" ` +
    `fill="${dash ? '#0e141c' : PAL.PANEL}" stroke="${stroke}" stroke-width="1.6"${dash ? ' stroke-dasharray="9 6"' : ''}/>`;
}
// Größe von Hand: Bereiche und Karten mit Inhalt (Kinder oder Hardware)
const canResize = d => d.type === 'group' || kidsOf(d.id).length > 0 || ((d.meta || {}).hw || []).length + ((d.meta || {}).hw_bmc || []).length > 0;
function buildCard(d) {
  const kids = kidsOf(d.id), hw = [...((d.meta && d.meta.hw) || []), ...((d.meta && d.meta.hw_bmc) || [])];
  const trunk = S.links.some(l => l.trunk && (l.a_id === d.id || l.b_id === d.id));
  const col = vcol(d.vlan_id), stroke = trunk || !d.vlan_id ? PAL.TRUNKB : col;
  const type = TYPES[d.type] || d.type;
  const tabW = Math.round(tw(d.name, 19, 700) + tw('\u00a0·\u00a0' + type, 13, 500) + 44);
  const extra = addrsOf(d).length;
  const grp = d.type === 'group', on = kids.filter(k => k.status === 'online').length;
  let addr = grp ? '' : [d.ip, extra ? `+${extra} ${extra > 1 ? 'Adressen' : 'Adresse'}` : '', d.hostname].filter(Boolean).join(' · ');
  let l1 = grp ? (d.note || `${kids.length} ${kids.length === 1 ? 'Gerät' : 'Geräte'}`) : d.model || d.note || '';
  let l3 = grp ? (kids.length ? `${d.note ? kids.length + ' Geräte · ' : ''}${on} online` : 'noch leer – Geräte auswählen und „Gruppieren“') : d.os || (d.model ? d.note : '') || '';
  const isp = isNet(d) ? ispOf(d) : null, L = isNet(d) ? liveOf(d) : null, ispPills = [];
  if (isp) {
    const pub = (L && L.wan_ip && !L.nat) ? L.wan_ip : isp.ip || '';
    l1 = isp.provider || l1 || 'Internet';
    addr = [pub, isp.ip4 && isp.ip4 !== 'dynamic' ? IP4MODE[isp.ip4].split(' (')[0] : L && L.cgnat ? 'CGNAT' : L && L.nat ? 'hinter NAT' : ''].filter(Boolean).join(' · ') || d.ip || '';
    l3 = [isp.access && ACCESS[isp.access] ? ACCESS[isp.access][1] : '', bwTxt(isp)].filter(Boolean).join(' · ') || l3;
    if (L) ispPills.push({t: [isp.gateway, liveTxt(L)].filter(Boolean).join(' · '), c: L.status === 'down' || L.status === 'force_down' ? '#f85149' : L.status === 'none' ? '#3fb950' : '#d29922', dot: 1});
    if (isp.dyndns) ispPills.push({t: isp.dyndns, c: PAL.MUTED});
    if (isp.ip6) ispPills.push({t: 'IPv6 ' + isp.ip6, c: PAL.MUTED});
  }
  const headW = Math.max(70 + Math.max(tw(l1, 14, 500), tw(addr, 12.5, 400, true), tw(l3, 12)) + 40,
    ssidsOf(d.id).reduce((a, w) => a + tw(w.ssid, 11.5, 500, true) + 40, 0) + 2 * PAD,
    ispPills.reduce((a, p) => a + tw(p.t, 11.5, 500, true) + (p.dot ? 34 : 22), 0) + 2 * PAD);
  // Blöcke: Gruppen (falls vorhanden) bleiben zusammen, sonst jeder Chip einzeln
  const blocks = [];
  const grouped = kids.some(k => k.meta && k.meta.group);
  for (const k of kids) {
    const g = grouped ? ((k.meta && k.meta.group) || 'Weitere') : null;
    let b = g && blocks.find(x => x.title === g);
    if (!b) { b = {title: g, chips: []}; blocks.push(b); }
    b.chips.push(k);
  }
  const n = kids.length;
  let cols = n <= 1 ? 1 : n <= 4 ? 2 : n <= 10 ? 3 : n <= 24 ? 4 : 5;
  if (!n && hw.length) cols = Math.min(hw.length, 2);
  let cw = 240;
  const has = n || hw.length;
  const minW = Math.ceil(Math.max(tabW + 60, headW, memoOn(d) ? 320 : 0, has ? 200 + 2 * PAD : 0));
  const own = d.meta || {}, sized = canResize(d) && own.w > 0;      // von Hand gezogene Größe (Griff unten rechts)
  let w = Math.ceil(Math.max(tabW + 60, headW, memoOn(d) ? 320 : 0, has ? cols * cw + (cols - 1) * GAP + 2 * PAD : 0));
  if (sized) {
    w = Math.max(minW, Math.round(own.w));
    if (has) cols = Math.max(1, Math.min(Math.max(n, hw.length, 1), Math.floor((w - 2 * PAD + GAP) / (200 + GAP))));
  }
  cw = (w - 2 * PAD - (cols - 1) * GAP) / cols;
  let s = T(16, 21, d.name, {size: 19, weight: 700}) + T(16 + tw(d.name, 19, 700), 21, '\u00a0·\u00a0' + type, {size: 13, weight: 500, fill: PAL.MUTED});
  s += IMG(d.icon || typeIcon(d.type), 18, TAB + 15, 38) + (grp ? '' : statusDot(d, w - 18, TAB + 20) + updBadge(d, w - 18, TAB + 38));
  s += T(70, TAB + 29, l1, {size: 14, weight: 500}) + T(70, TAB + 47, addr, {size: 12.5, mono: true, fill: d.vlan_id ? col : PAL.MUTED}) +
    T(70, TAB + 63, l3, {size: 12, fill: PAL.MUTED});
  let y = TAB + 80;
  if (ispPills.length) {
    let px = PAD;
    for (const p of ispPills) {
      const pw = tw(p.t, 11.5, 500, true) + (p.dot ? 32 : 20);
      s += `<rect x="${px}" y="${y - 2}" width="${pw.toFixed(1)}" height="22" rx="11" fill="${PAL.CHIP}" stroke="${p.c}" stroke-width="1.2"/>` +
        (p.dot ? `<circle cx="${px + 13}" cy="${y + 9}" r="3.6" fill="${p.c}"/>` : '') + T(px + (p.dot ? 23 : 10), y + 13, p.t, {size: 11.5, weight: 500, mono: true, fill: p.dot ? PAL.TEXT : p.c});
      px += pw + 6;
    }
    y += 30;
  }
  const ssids = ssidsOf(d.id);
  if (ssids.length) {
    let px = PAD;
    for (const w of ssids) {
      const c = w.vlan_id ? vcol(w.vlan_id) : PAL.MUTED, pw = tw(w.ssid, 11.5, 500, true) + 34;
      s += `<rect x="${px}" y="${y - 2}" width="${pw.toFixed(1)}" height="22" rx="11" fill="${PAL.CHIP}" stroke="${c}" stroke-width="1.2"/>` +
        `<path d="M${px + 9},${y + 8} a7,7 0 0 1 10,0 M${px + 11.500},${y + 11} a3.500,3.500 0 0 1 5,0" fill="none" stroke="${c}" stroke-width="1.5" stroke-linecap="round"/><circle cx="${px + 14}" cy="${y + 14}" r="1.3" fill="${c}"/>` +
        T(px + 25, y + 13, w.ssid, {size: 11.5, weight: 500, mono: true, fill: c});
      px += pw + 6;
    }
    y += 30;
  }
  if (memoOn(d)) {          // Notizzettel unter dem Kopf
    const lines = wrapText(d.memo, w - 2 * PAD - 20, 11.5, 6), bh = lines.length * 15 + 12;
    s += `<rect x="${PAD}" y="${y - 2}" width="${w - 2 * PAD}" height="${bh}" rx="6" fill="#1d1a10" stroke="#5c5230"/>` +
      `<rect x="${PAD}" y="${y - 2}" width="3.5" height="${bh}" rx="1.7" fill="#d9c58a"/>` +
      lines.map((l, i) => T(PAD + 12, y + 13 + i * 15, l, {size: 11.5, fill: '#e6dcb8'})).join('');
    y += bh + 8;
  }
  if (hw.length) {
    hw.forEach((t, i) => {
      const tx = PAD + (i % cols) * (cw + GAP), ty = y + Math.floor(i / cols) * 52;
      s += `<rect x="${tx}" y="${ty}" width="${cw}" height="44" rx="7" fill="${PAL.CHIP}" stroke="${PAL.BORDER}"/>` +
        `<rect x="${tx}" y="${ty}" width="4" height="44" rx="2" fill="#b08d57"/>` + IMG(t.icon || 'glyph-cpu', tx + 12, ty + 11, 22) +
        T(tx + 42, ty + 13, t.label || '', {size: 9, weight: 600, fill: '#b08d57', mono: true}) +
        T(tx + 42, ty + 26, fit(t.value, cw - 50, 12.5, 600), {size: 12.5, weight: 600}) +
        T(tx + 42, ty + 38, fit(t.sub, cw - 50, 10), {size: 10, fill: PAL.MUTED});
    });
    y += Math.ceil(hw.length / cols) * 52 + 4;
  }
  const colY = Array(cols).fill(y);
  for (const b of blocks) {
    const ci = colY.indexOf(Math.min(...colY)), bx = PAD + ci * (cw + GAP);
    if (b.title) { s += T(bx + 2, colY[ci] + 13, b.title.toUpperCase(), {size: 10.5, weight: 600, fill: '#b08d57'}); colY[ci] += 21; }
    for (const c of b.chips) { s += chipSvg(c, bx, colY[ci], cw, d.vlan_id); colY[ci] += chipH(c) + 8; }
    if (b.title) colY[ci] += 6;
  }
  const minH = Math.ceil(has ? Math.max(...colY, y) + PAD - 8 : (ssids.length || ispPills.length || memoOn(d) ? y + PAD - 12 : TAB + 78));
  const h = canResize(d) && own.h > 0 ? Math.max(minH, Math.round(own.h)) : minH;
  s = folder(w, h, tabW, stroke, grp) + s;
  if (canResize(d)) s += `<g class="rz" data-rz="${d.id}"><title>Größe ziehen · Doppelklick: automatische Größe</title><rect x="${w - 30}" y="${h - 30}" width="30" height="30" fill="transparent"/>` +
    `<path d="M${w - 7},${h - 17} L${w - 17},${h - 7} M${w - 7},${h - 11} L${w - 11},${h - 7}" stroke="${own.w > 0 || own.h > 0 ? PAL.TEXT || '#e6edf3' : PAL.MUTED}" stroke-width="1.8" stroke-linecap="round" fill="none"/></g>`;
  return {id: d.id, d, w, h, minW, minH, tabW, x: d.x, y: d.y, svg: s};
}

// ------------------------------------------------------------ Topologie: Kabel
function rounded(p, r) {
  let d = `M${p[0][0].toFixed(1)},${p[0][1].toFixed(1)}`;
  for (let i = 1; i < p.length - 1; i++) {
    const [x0, y0] = p[i - 1], [x1, y1] = p[i], [x2, y2] = p[i + 1];
    const l1 = Math.hypot(x1 - x0, y1 - y0), l2 = Math.hypot(x2 - x1, y2 - y1), rr = Math.min(r, l1 / 2, l2 / 2);
    if (rr < 0.5) { d += ` L${x1.toFixed(1)},${y1.toFixed(1)}`; continue; }
    const ax = x1 - (x1 - x0) / l1 * rr, ay = y1 - (y1 - y0) / l1 * rr, bx = x1 + (x2 - x1) / l2 * rr, by = y1 + (y2 - y1) / l2 * rr;
    d += ` L${ax.toFixed(1)},${ay.toFixed(1)} Q${x1.toFixed(1)},${y1.toFixed(1)} ${bx.toFixed(1)},${by.toFixed(1)}`;
  }
  const e = p[p.length - 1];
  return d + ` L${e[0].toFixed(1)},${e[1].toFixed(1)}`;
}

// Verbindungen bündeln: mehrere Verbindungen gleicher Art zwischen denselben zwei Karten werden eine Linie mit Zähler,
// sobald mindestens ein Ende in einer Karte steckt (Gerät in einem Bereich, Gast auf einem Host, Gerät in einem Raum).
ui.bundleOn = (() => { try { return localStorage.getItem('homeatlas.bundle') !== '0'; } catch (e) { return true; } })(); let linksOwn = 0;
const ownSel = () => ui.bundleOn && ui.sel && !ui.cards.has(ui.sel) && dev(ui.sel) ? ui.sel : 0;
const bundleKind = l => l.kind === 'wlan' ? ['WLAN', (wlan(l.wlan_id) || {}).ssid].filter(Boolean).join(' · ') : l.kind === 'cable' || !LK[l.kind] ? 'Kabel' : LK[l.kind].short || LK[l.kind].label;
function linksSvg() {
  const segs = [], ends = new Map(), groups = new Map(), first = new Map();
  const push = (c, side, e) => { const k = c.id + side; if (!ends.has(k)) ends.set(k, {c, side, list: []}); ends.get(k).list.push(e); };
  linksOwn = ownSel();
  const pairs = [];
  for (const l of S.links) {
    const A = ui.cards.get(topOf(l.a_id)), B = ui.cards.get(topOf(l.b_id));
    if (!A || !B || A === B) continue;
    let key = null;
    if (ui.bundleOn && (A.id !== l.a_id || B.id !== l.b_id) && l.a_id !== linksOwn && l.b_id !== linksOwn) {
      const arrow = lkOf(l).style === 'arrow', pair = arrow || A.id < B.id ? A.id + '>' + B.id : B.id + '>' + A.id;
      key = [pair, l.kind, l.kind === 'wlan' ? l.wlan_id : l.vlan_id, l.trunk ? 1 : 0].join('|');
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(l.id);
    }
    pairs.push({l, A, B, key});
  }
  // zwei Linien sind noch kein Bündel: erst ab drei wird zusammengefasst
  for (const {l, A, B, key} of pairs) {
    const ids = key && groups.get(key).length >= 3 ? groups.get(key) : null;
    if (ids && ids[0] !== l.id) continue;
    if (ids) first.set(l, ids);
    let sa, sb;
    if (A.y + A.h <= B.y - 16) { sa = 'b'; sb = 't'; } else if (B.y + B.h <= A.y - 16) { sa = 't'; sb = 'b'; }
    else if (A.x + A.w <= B.x) { sa = 'r'; sb = 'l'; } else { sa = 'l'; sb = 'r'; }
    const seg = {l, A, B, sa, sb, ids: first.get(l)};
    segs.push(seg); push(A, sa, {seg, o: B, k: 'pa'}); push(B, sb, {seg, o: A, k: 'pb'});
  }
  for (const {c, side, list} of ends.values()) {
    const vert = side === 't' || side === 'b';
    list.sort((p, q) => vert ? (p.o.x + p.o.w / 2) - (q.o.x + q.o.w / 2) : (p.o.y + p.o.h / 2) - (q.o.y + q.o.h / 2));
    list.forEach((e, i) => {
      const f = (i + 1) / (list.length + 1);
      let lo, hi;
      if (side === 't') { lo = c.x + Math.min(c.tabW + 22, c.w - 44); hi = c.x + c.w - 16; e.seg[e.k] = [lo + f * (hi - lo), c.y + TAB]; }
      else if (side === 'b') { lo = c.x + 16; hi = c.x + c.w - 16; e.seg[e.k] = [lo + f * (hi - lo), c.y + c.h]; }
      else { lo = c.y + TAB + 12; hi = c.y + c.h - 12; e.seg[e.k] = [side === 'l' ? c.x : c.x + c.w, lo + f * (hi - lo)]; }
      e.seg[e.k + 'i'] = i - (list.length - 1) / 2;
    });
  }
  let out = '';
  for (const {l, A, B, sa, pa, pb, pai, pbi, ids} of segs) {
    const n = ids ? ids.length : 1, bw = n > 20 ? 4.5 : n > 5 ? 3 : n > 1 ? 1.5 : 0;
    let pts;
    if (sa === 'b' || sa === 't') { const my = (pa[1] + pb[1]) / 2 + pai * 9; pts = [pa, [pa[0], my], [pb[0], my], pb]; }
    else { const mx = (pa[0] + pb[0]) / 2 + pai * 9; pts = [pa, [mx, pa[1]], [mx, pb[1]], pb]; }
    const d = rounded(pts, 12), w = (SPEED_W[l.speed] || 2.4) + bw, col = l.vlan_id ? vcol(l.vlan_id) : PAL.LINK;
    const off = ui.vfilter && !l.trunk && l.vlan_id !== ui.vfilter ? ' off' : '';
    let p;
    const k = lkOf(l), kc = lkCol(l, col);
    const netEnd = isNet(A.d) ? A.d : isNet(B.d) ? B.d : null, wi = netEnd ? ispOf(netEnd) : {};
    if (k.style === 'wan') p = ['lte', '5g', 'sat', 'wisp'].includes(wi.access)
      ? `<path class="core" d="${d}" fill="none" stroke="${kc}" stroke-width="4" stroke-dasharray="0.1 9" stroke-linecap="round" stroke-linejoin="round"/>`
      : `<path d="${d}" fill="none" stroke="${kc}" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/><path class="core" d="${d}" fill="none" stroke="${PAL.BG}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>`;
    else if (k.style === 'arrow') p = `<path class="core" d="${d}" fill="none" stroke="${kc}" stroke-width="${1.8 + bw / 2}" stroke-dasharray="7 5" stroke-linecap="round" stroke-linejoin="round" marker-end="url(#arr-${l.kind === 'api' ? 'api' : esc(l.kind)})"/>`;
    else if (k.style === 'radio') p = `<path class="core" d="${d}" fill="none" stroke="${kc}" stroke-width="${(l.kind === 'wlan' ? 3.2 : 2.8) + bw}" stroke-dasharray="0.1 ${(l.kind === 'wlan' ? 8 : 6) + bw}" stroke-linecap="round" stroke-linejoin="round"/>`;
    else if (k.style === 'bus') p = `<path class="core" d="${d}" fill="none" stroke="${kc}" stroke-width="${2.2 + bw / 2}" stroke-dasharray="11 3 2 3" stroke-linejoin="round"/>`;
    else if (k.style === 'logical') p = `<path class="core" d="${d}" fill="none" stroke="${kc}" stroke-width="${1.6 + bw / 2}" stroke-dasharray="${l.kind === 'logical' ? '2 6' : '9 4 2 4'}" stroke-linecap="round"/>`;
    else if (l.trunk) p = `<path d="${d}" fill="none" stroke="${PAL.TRUNK}" stroke-width="${w + 3.4}" stroke-linecap="round" stroke-linejoin="round"/>` +
      `<path class="core" d="${d}" fill="none" stroke="${PAL.BG}" stroke-width="${Math.max(w - 1, 1)}" stroke-linecap="round" stroke-linejoin="round"/>`;
    else p = `<path class="core" d="${d}" fill="none" stroke="${col}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round"/>`;
    const tagAt = (pt, side, txt, c, idx) => {
      const row = Math.abs(Math.round(idx * 2)) % 4 >= 2 ? 1 : 0;
      if (!txt) return '';
      const tx = pt[0] + (side === 'l' ? -8 : 8), ty = pt[1] + (side === 't' ? -9 - row * 15 : side === 'b' ? 17 + row * 15 : -7);
      const anchor = side === 'l' ? 'end' : 'start', wd = tw(txt, 10.5, 500, true) + 8;
      return `<rect x="${(anchor === 'end' ? tx - wd + 4 : tx - 4).toFixed(1)}" y="${(ty - 11).toFixed(1)}" width="${wd.toFixed(1)}" height="15" rx="4" fill="${PAL.BG}"/>` +
        T(tx, ty, txt, {size: 10.5, weight: 500, mono: true, fill: c, anchor});
    };
    const sb = {b: 't', t: 'b', r: 'l', l: 'r'}[sa];
    const lcol = l.kind === 'cable' || !LK[l.kind] ? (l.trunk ? PAL.TRUNK : col) : kc;
    const btag = l.kind === 'wlan' ? ['WLAN', (wlan(l.wlan_id) || {}).ssid, l.note].filter(Boolean).join(' · ') : l.kind === 'logical' ? (l.note || '')
      : l.kind === 'cable' || !LK[l.kind] ? [l.speed, l.b_port].filter(Boolean).join(' · ')
      : l.kind === 'wan' ? [wi.access && ACCESS[wi.access] ? ACCESS[wi.access][1] : 'WAN', bwTxt(wi), l.note].filter(Boolean).join(' · ') : [k.short, l.note, l.b_port].filter(Boolean).join(' · ');
    const own = linksOwn && (l.a_id === linksOwn || l.b_id === linksOwn) ? ' own' : '';
    out += n > 1 ? `<g class="link bundle${off}" data-bundle="${ids.join(',')}" data-a="${A.id}" data-b="${B.id}"><title>${n} Verbindungen – anklicken für die Liste</title>${p}<path class="hit" d="${d}"/>` +
      tagAt(pb, sb, `${n}× ${bundleKind(l)}`, lcol, pbi) + '</g>'
      : `<g class="link${off}${own}" data-link="${l.id}" data-a="${A.id}" data-b="${B.id}">${p}<path class="hit" d="${d}"/>` +
      tagAt(pb, sb, btag, lcol, pbi) + tagAt(pa, sa, l.a_port || '', lcol, pai) + '</g>';
  }
  return out;
}

// ------------------------------------------------------------ Topologie: Layout + Rendern
function autoLayout(all) {
  const tiers = [[], [], [], [], [], []];
  let maxY = 0;
  for (const c of ui.cards.values()) {
    if (!all && c.x != null) { maxY = Math.max(maxY, c.y + c.h); continue; }
    const t = {internet: 0, router: 1, firewall: 2, switch: 3}[c.d.type];
    tiers[t !== undefined ? t : (kidsOf(c.id).length ? 5 : 4)].push(c);
  }
  let y = all ? 70 : maxY + 110;
  const moved = [];
  for (const row of tiers) {
    const lines = [[]]; let cur = 0;
    for (const c of row) {
      if (cur + c.w > 2600 && lines[lines.length - 1].length) { lines.push([]); cur = 0; }
      lines[lines.length - 1].push(c); cur += c.w + 70;
    }
    for (const line of lines) {
      if (!line.length) continue;
      const total = line.reduce((a, c) => a + c.w, 0) + 70 * (line.length - 1);
      let x = 1300 - total / 2;
      for (const c of line) { c.x = Math.round(x); c.y = y; x += c.w + 70; moved.push({id: c.id, x: c.x, y: c.y}); }
      y += Math.max(...line.map(c => c.h)) + 110;
    }
  }
  for (const m of moved) { const d = dev(m.id); d.x = m.x; d.y = m.y; }
  if (moved.length && !ro()) api('POST', '/api/positions/save', moved).catch(e => toast(e.message, true));
}
function fitView() {
  const cs = [...ui.cards.values()];
  if (!cs.length) return;
  const bx = ui.viewMode === 'rooms' ? ui.floorBoxes : [], all = [...cs, ...bx];
  const x0 = Math.min(...all.map(c => c.x)), y0 = Math.min(...all.map(c => c.y));
  const x1 = Math.max(...all.map(c => c.x + c.w)), y1 = Math.max(...all.map(c => c.y + c.h));
  const W = main.clientWidth, H = main.clientHeight;
  cam.k = Math.min((W - 40) / (x1 - x0), (H - 110) / (y1 - y0), 1.4);
  cam.x = (W - (x1 - x0) * cam.k) / 2 - x0 * cam.k; cam.y = 64 - y0 * cam.k;
  applyCam();
}
function applyCam() { const w = $('#world'); if (w) w.setAttribute('transform', `translate(${cam.x.toFixed(1)},${cam.y.toFixed(1)}) scale(${cam.k.toFixed(4)})`); }
function buildRoomCard(id, name, members, pos) {
  const order = ['internet', 'router', 'firewall', 'switch', 'ap', 'hypervisor', 'server', 'nas'];
  const rank = m => { const i = order.indexOf(m.type); return i < 0 ? 99 : i; };
  members = [...members].sort((a, b) => rank(a) - rank(b) || a.name.localeCompare(b.name));
  const n = members.length, on = members.filter(m => m.status === 'online').length;
  const tabW = Math.round(tw(name, 19, 700) + tw('\u00a0·\u00a0Raum', 13, 500) + 44);
  const cols = n <= 1 ? 1 : n <= 4 ? 2 : n <= 10 ? 3 : n <= 24 ? 4 : 5;
  const w = Math.ceil(Math.max(tabW + 60, 280, cols * 240 + (cols - 1) * GAP + 2 * PAD)), cw = (w - 2 * PAD - (cols - 1) * GAP) / cols;
  let s = T(16, 21, name, {size: 19, weight: 700}) + T(16 + tw(name, 19, 700), 21, '\u00a0·\u00a0Raum', {size: 13, weight: 500, fill: PAL.MUTED}) +
    T(PAD + 2, TAB + 24, `${n} ${n === 1 ? 'Gerät' : 'Geräte'} · ${on} online`, {size: 12.5, fill: PAL.MUTED});
  const colY = Array(cols).fill(TAB + 38);
  for (const m of members) { const ci = colY.indexOf(Math.min(...colY)); s += chipSvg(m, PAD + ci * (cw + GAP), colY[ci], cw, null); colY[ci] += chipH(m) + 8; }
  const h = Math.ceil(Math.max(...colY) + PAD - 8);
  return {id, d: {id, name, type: 'room'}, room: name, w, h, tabW, x: pos ? pos.x : null, y: pos ? pos.y : null, svg: folder(w, h, tabW, name === NOROOM ? PAL.TRUNKB : '#6b7c93', true) + s};
}
function buildRoomCards(tops) {
  const by = new Map();
  for (const d of tops) { const r = roomOf(d); if (!by.has(r)) by.set(r, []); by.get(r).push(d); }
  const fl = floorsSorted(), rank = nm => { const k = floorKey(nm); const i = fl.findIndex(f => f.id === k); return i < 0 ? fl.length : i; };
  if (ui.floorFilter != null && fl.length) for (const nm of [...by.keys()]) if (floorKey(nm) !== ui.floorFilter) by.delete(nm);
  const names = [...by.keys()].sort((a, b) => rank(a) - rank(b) || (a === NOROOM) - (b === NOROOM) || a.localeCompare(b)), pos = roomPos();
  ui.roomIds = new Map(names.map((nm, i) => [nm, -(i + 1)]));
  ui.cards = new Map(names.map(nm => [ui.roomIds.get(nm), buildRoomCard(ui.roomIds.get(nm), nm, by.get(nm), pos[nm])]));
  // Räume ohne gemerkte Position: je Etage ein Band von oben nach unten, darin zeilenweise
  // Mit Etagen: kommt ein Raum ohne Position dazu, alle neu anordnen, sonst überlappen sich die Bänder
  const fresh = fl.length && [...ui.cards.values()].some(c => c.x == null);
  if (fresh) for (const c of ui.cards.values()) { c.x = null; c.y = null; }
  const bands = fl.length ? [...fl.map(f => f.id), 0] : [null];
  let y = 70;
  for (const b of bands) {
    const cs = [...ui.cards.values()].filter(c => b === null || floorKey(c.room) === b);
    if (!cs.length) continue;
    const placed = cs.filter(c => c.x != null);
    if (placed.length) y = Math.max(y, Math.max(...placed.map(c => c.y + c.h)) + 140);
    let x = 60, rowH = 0, any = false;
    for (const c of cs) {
      if (c.x != null) continue;
      if (x > 60 && x + c.w > 2500) { x = 60; y += rowH + 90; rowH = 0; }
      c.x = x; c.y = y; x += c.w + 80; rowH = Math.max(rowH, c.h); any = true;
    }
    if (any) y += rowH + 140;
  }
  if (fresh && ui.floorFilter == null) try {             // neue Anordnung merken, damit Verschieben danach erhalten bleibt
    const p = roomPos(); for (const c of ui.cards.values()) p[c.room] = {x: c.x, y: c.y};
    localStorage.setItem('homeatlas.roompos', JSON.stringify(p));
  } catch (e) { /* gilt dann nur bis zum Neuladen */ }
}
// Hintergrund je Etage: Rahmen um alle Räume der Etage mit Beschriftung
function floorsSvg() {
  ui.floorBoxes = [];
  if (ui.viewMode !== 'rooms' || !(S.floors || []).length) return '';
  let s = '';
  for (const f of [...floorsSorted(), {id: 0, name: NOFLOOR}]) {
    const cs = [...ui.cards.values()].filter(c => floorKey(c.room) === f.id);
    if (!cs.length) continue;
    const x0 = Math.min(...cs.map(c => c.x)) - 30, y0 = Math.min(...cs.map(c => c.y)) - 62;
    const x1 = Math.max(...cs.map(c => c.x + c.w)) + 30, y1 = Math.max(...cs.map(c => c.y + c.h)) + 30;
    ui.floorBoxes.push({x: x0, y: y0, w: x1 - x0, h: y1 - y0});
    s += `<g class="floor" data-floor="${f.id}"><rect x="${x0}" y="${y0}" width="${x1 - x0}" height="${y1 - y0}" rx="18" fill="${f.id ? 'rgba(120,150,190,.06)' : 'rgba(120,120,120,.04)'}" stroke="${f.id ? 'rgba(120,150,190,.35)' : 'rgba(140,140,140,.3)'}" stroke-dasharray="${f.id ? '0' : '6 6'}"/>` +
      T(x0 + 20, y0 + 30, f.name, {size: 18, weight: 700, fill: f.id ? PAL.TEXT || '#e6edf3' : PAL.MUTED}) +
      T(x0 + 26 + tw(f.name, 18, 700), y0 + 30, `\u00a0·\u00a0Etage · ${cs.length} ${cs.length === 1 ? 'Raum' : 'Räume'}`, {size: 12.5, fill: PAL.MUTED}) + '</g>';
  }
  return s;
}
function toggleMulti(id) {
  if (!dev(id)) return;
  multi.has(id) ? multi.delete(id) : multi.add(id);
  document.querySelectorAll(`.card[data-id="${id}"], .chip[data-id="${id}"]`).forEach(n => n.classList.toggle('msel', multi.has(id)));
  document.querySelectorAll(`input[data-act="rowSel"][data-id="${id}"]`).forEach(n => { n.checked = multi.has(id); });
  bulkBar();
}
function bulkBar() {
  let b = $('#bulk');
  if (!multi.size || ro()) { if (b) b.remove(); return; }
  if (!b) { b = document.createElement('div'); b.id = 'bulk'; document.body.appendChild(b); }
  b.innerHTML = `<b>${multi.size} ausgewählt</b><button class="btn sm pri" data-act="bulkEdit">Ändern</button><button class="btn sm" data-act="bulkGroup">Gruppieren</button>` +
    (multi.size > 1 ? '<button class="btn sm" data-act="bulkMerge">Zusammenführen</button>' : '') +
    '<button class="btn sm bad" data-act="bulkDel">Löschen</button><button class="btn sm" data-act="bulkClear">Aufheben</button>';
}
function cardNode(c) {
  const off = ui.vfilter && !inVlan(c.d, ui.vfilter) && !S.devices.some(k => topOf(k.id) === c.id && inVlan(k, ui.vfilter)) ? ' off' : '';
  return `<g class="card${off}${ui.sel === c.id ? ' sel' : ''}${multi.has(c.id) ? ' msel' : ''}" data-id="${c.id}" transform="translate(${c.x},${c.y})">${c.svg}</g>`;
}
function renderTopo() {
  const tops = S.devices.filter(d => !d.parent_id && !PASSIVE.has(d.type));
  if (!tops.length) {
    main.className = '';
    main.innerHTML = `<div class="page"><div class="hint"><b>Noch keine Geräte.</b><br>Lege unter <b>Netzwerke</b> ein Netz an und starte einen Scan, ` +
      `füge Geräte von Hand hinzu oder importiere unter <b>System</b> eine <span class="mono">inventory.yaml</span> ` +
      `(Format von homelab-diagram).<div class="acts"><button class="btn pri" data-act="newDevice">+ Gerät</button></div></div></div>`;
    return;
  }
  if (ui.viewMode === 'rooms') buildRoomCards(S.devices.filter(roomEntry));
  else {
    ui.cards = new Map(tops.map(d => [d.id, buildCard(d)]));
    if ([...ui.cards.values()].some(c => c.x == null)) autoLayout([...ui.cards.values()].every(c => c.x == null));
  }
  const marker = (id, c) => `<marker id="arr-${id}" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="${c}"/></marker>`;
  main.innerHTML = `<svg id="svg"><defs>${Object.entries(LK).filter(([, v]) => v.style === 'arrow').map(([k, v]) => marker(k, v.col)).join('')}</defs><g id="world" class="world"><g id="floors">${floorsSvg()}</g><g id="links">${linksSvg()}</g>` +
    `<g id="cards">${[...ui.cards.values()].map(cardNode).join('')}</g></g></svg>` +
    `<div id="vbar">${ui.viewMode === 'rooms' && (S.floors || []).length ? `<button class="vp fp${ui.floorFilter == null ? ' on' : ''}" data-act="floorFilter" data-id="">Alle Etagen</button>` +
      floorsSorted().map(f => `<button class="vp fp${ui.floorFilter === f.id ? ' on' : ''}" data-act="floorFilter" data-id="${f.id}">${esc(f.name)}</button>`).join('') + '<span class="vsep"></span>' : ''}${S.vlans.map(v => `<button class="vp${ui.vfilter === v.id ? ' on' : ''}" style="border-left-color:${esc(v.color)}" data-act="vfilter" data-id="${v.id}">${esc(vtag(v))}${v.vid != null ? ' · ' + esc(v.name) : ''}</button>`).join('')}</div>` +
    `<div id="legend"><i style="height:8px"></i><span>10G</span><i style="height:3.8px"></i><span>2.5G</span><i style="height:2.4px"></i><span>1G</span>` +
    `<i class="tr"></i><span>Trunk (tagged)</span><i class="wl"></i><span>WLAN</span><i class="ap"></i><span>API (Pfeil = fragt ab)</span><i class="lg"></i><span>logisch</span>` +
    [...new Set([...S.links.map(l => l.kind), ...S.devices.map(d => (d.meta || {}).proto)])].filter(k => LK[k] && (LK[k].home || k === 'wan')).map(k => `<i class="lk ${LK[k].style}" style="--c:${LK[k].col}"></i><span>${esc(LK[k].short)}</span>`).join('') + '</div>' +
    `<div id="tsearch">${searchBox('topoq', '', 'Gerät suchen …')}<div id="tres" hidden></div></div>` +
    `<div id="tools"><span class="seg"><button class="btn${ui.viewMode === 'normal' ? ' on' : ''}" data-act="viewMode" data-m="normal">Normal</button><button class="btn${ui.viewMode === 'rooms' ? ' on' : ''}" data-act="viewMode" data-m="rooms">Räume</button></span>` +
    (ui.viewMode === 'rooms' ? '<button class="btn" data-act="floors">Etagen</button>' : '') + `<button class="btn" data-act="newDevice">+ Gerät</button><button class="btn" data-act="newGroup">+ Bereich</button><button class="btn${ui.selMode ? ' pri' : ''}" data-act="selMode" title="Auch: Strg/Umschalt + Klick">${ui.selMode ? 'Auswahl beenden' : 'Auswählen'}</button><button class="btn" data-act="relayout">Auto-Layout</button><button class="btn${ui.bundleOn ? ' tog' : ''}" data-act="bundle" aria-pressed="${ui.bundleOn}" title="Mehrere Verbindungen zwischen denselben Karten als eine Linie mit Zähler zeichnen">Bündeln</button>` +
    `<button class="btn" data-act="fit">Einpassen</button><button class="btn" data-act="svgExport">SVG</button></div>`;
  if (!ui.camSet) { fitView(); ui.camSet = true; } else applyCam();
  bindCanvas();
  focusSel();
  $('#topoq').addEventListener('input', e => {
    const q = e.target.value, box = $('#tres');
    const hits = q.trim() ? S.devices.filter(d => match(q, d.name, d.ip, d.hostname, d.mac, d.vendor, d.model, d.note, d.room, TYPES[d.type], ((d.meta || {}).tags || []).join(' '), (d.meta || {}).area_own, addrsOf(d).map(a => [a.ip, a.label, a.note].join(' ')).join(' '), hook.ppRefs(d.id).map(r => `${r.pp.name} ${r.e.label || ''}`).join(' '))).slice(0, 10) : [];
    box.hidden = !q.trim();
    box.innerHTML = hits.map(d => `<button data-act="jump" data-id="${d.id}"><img src="${icon(d)}" width="18" height="18" alt=""><b>${esc(d.name)}</b><span class="mono">${esc(d.ip || '')}</span></button>`).join('') ||
      '<span class="muted" style="padding:8px 10px;display:block">Keine Treffer</span>';
  });
}
function focusSel() {
  const w = $('#world'); if (!w) return;
  if (ownSel() !== linksOwn && $('#links')) $('#links').innerHTML = linksSvg();
  const t = ui.sel ? topOf(ui.sel) : null, own = w.querySelector('.link.own') ? '.link.own' : '.link';
  w.classList.toggle('focus', !!t && ui.cards.has(t));
  w.querySelectorAll('.hl').forEach(n => n.classList.remove('hl'));
  if (!t) return;
  w.querySelectorAll(own).forEach(n => {
    if (+n.dataset.a === t || +n.dataset.b === t) {
      n.classList.add('hl');
      const o = w.querySelector(`.card[data-id="${+n.dataset.a === t ? n.dataset.b : n.dataset.a}"]`); if (o) o.classList.add('hl');
    }
  });
  const me = w.querySelector(`.card[data-id="${t}"]`); if (me) me.classList.add('hl');
}
function resizeCard(card) {
  const node = card.node, nc = buildCard(dev(card.id));
  Object.assign(card, nc, {node});
  node.innerHTML = nc.svg;
  $('#links').innerHTML = linksSvg(); focusSel();
}
function bindCanvas() {
  const svg = $('#svg'), pts = new Map();
  let mode = null, start = null, card = null, moved = false, pinch = null;
  let lastRz = {id: 0, t: 0};
  svg.addEventListener('wheel', e => {
    e.preventDefault();
    const r = svg.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top;
    const k = Math.min(3, Math.max(0.08, cam.k * Math.exp(-e.deltaY * 0.0015)));
    cam.x = mx - (mx - cam.x) * k / cam.k; cam.y = my - (my - cam.y) * k / cam.k; cam.k = k; applyCam();
  }, {passive: false});
  svg.addEventListener('pointerdown', e => {
    pts.set(e.pointerId, [e.clientX, e.clientY]);
    svg.setPointerCapture(e.pointerId);
    if (pts.size === 2) {
      const [a, b] = [...pts.values()];
      pinch = {d: Math.hypot(a[0] - b[0], a[1] - b[1]), k: cam.k, cx: (a[0] + b[0]) / 2, cy: (a[1] + b[1]) / 2, x: cam.x, y: cam.y};
      mode = 'pinch'; return;
    }
    const cn = e.target.closest('.card'), rz = e.target.closest('.rz');
    moved = false; start = [e.clientX, e.clientY];
    if (rz && cn && !ro() && dev(+rz.dataset.rz)) { card = ui.cards.get(+cn.dataset.id); mode = 'size'; start.push(card.w, card.h); card.node = cn; }
    else if (cn) { card = ui.cards.get(+cn.dataset.id); mode = 'card'; start.push(card.x, card.y); card.node = cn; card.hit = e.target; }
    else { mode = 'pan'; start.push(cam.x, cam.y); card = null; }
    start.target = e.target;
  });
  svg.addEventListener('pointermove', e => {
    if (!pts.has(e.pointerId)) return;
    pts.set(e.pointerId, [e.clientX, e.clientY]);
    if (mode === 'pinch' && pts.size === 2) {
      const [a, b] = [...pts.values()], d = Math.hypot(a[0] - b[0], a[1] - b[1]);
      const r = svg.getBoundingClientRect(), cx = pinch.cx - r.left, cy = pinch.cy - r.top;
      const k = Math.min(3, Math.max(0.08, pinch.k * d / pinch.d));
      cam.x = cx - (cx - pinch.x) * k / pinch.k; cam.y = cy - (cy - pinch.y) * k / pinch.k; cam.k = k; applyCam(); return;
    }
    const dx = e.clientX - start[0], dy = e.clientY - start[1];
    if (!moved && Math.hypot(dx, dy) < 5) return;
    moved = true; ui.busy = true;
    if (mode === 'pan') { cam.x = start[2] + dx; cam.y = start[3] + dy; applyCam(); }
    else if (mode === 'size') {
      const d = dev(card.id);
      d.meta = {...(d.meta || {}), w: Math.max(card.minW, Math.round(start[2] + dx / cam.k)), h: Math.max(card.minH, Math.round(start[3] + dy / cam.k))};
      resizeCard(card);
    }
    else if (mode === 'card') {
      card.x = Math.round(start[2] + dx / cam.k); card.y = Math.round(start[3] + dy / cam.k);
      card.node.setAttribute('transform', `translate(${card.x},${card.y})`);
      if (ui.viewMode === 'rooms' && $('#floors')) $('#floors').innerHTML = floorsSvg();
      $('#links').innerHTML = linksSvg(); focusSel();
    }
  });
  const up = e => {
    if (!pts.has(e.pointerId)) return;
    pts.delete(e.pointerId);
    if (mode === 'pinch') { if (pts.size < 2) mode = null; return; }
    ui.busy = false;
    if (mode === 'size') {
      const d = dev(card.id);
      if (d && moved) {
        const c = ui.cards.get(d.id);        // gleich hoch wie der Inhalt = Höhe wieder automatisch
        if (d.meta.h <= c.minH + 4) d.meta.h = null;
        api('PUT', '/api/devices/' + d.id, {meta: {w: d.meta.w, h: d.meta.h}}).catch(er => toast(er.message, true));
      }
      if (d && !moved) {                  // zweimal kurz hintereinander angetippt: zurück zur automatischen Größe
        const now = Date.now();
        if (lastRz.id === d.id && now - lastRz.t < 450 && (d.meta.w || d.meta.h)) {
          d.meta = {...d.meta, w: null, h: null}; resizeCard(card);
          api('PUT', '/api/devices/' + d.id, {meta: {w: null, h: null}}).catch(er => toast(er.message, true));
        }
        lastRz = {id: d.id, t: now};
      }
      mode = null; return;
    }
    if (mode === 'card' && moved) {
      const d = dev(card.id);
      if (!d) saveRoomPos(card.room, card.x, card.y);
      else { d.x = card.x; d.y = card.y; }
      if (d && !ro()) api('POST', '/api/positions/save', [{id: card.id, x: card.x, y: card.y}]).catch(er => toast(er.message, true));
    } else if (!moved) {
      const t = start.target, chip = t.closest('.chip'), cn = t.closest('.card'), ln = t.closest('.link');
      if ((ui.selMode || e.ctrlKey || e.metaKey || e.shiftKey) && (chip || cn) && !ro()) toggleMulti(+(chip || cn).dataset.id);
      else if (chip) hook.showDevice(+chip.dataset.id); else if (cn && +cn.dataset.id < 0) hook.showRoom(ui.cards.get(+cn.dataset.id).room); else if (cn) hook.showDevice(+cn.dataset.id);
      else if (ln && ln.dataset.bundle) hook.showBundle(ln.dataset.bundle.split(',').map(Number)); else if (ln) hook.showLink(+ln.dataset.link); else hook.closePanel();
    }
    mode = null;
  };
  svg.addEventListener('pointerup', up); svg.addEventListener('pointercancel', up);
}

Object.assign(hook, {bulkBar, fitView, renderTopo});

export {applyCam, bulkBar, bundleKind, fitView, focusSel, renderTopo, toggleMulti, updSection, updatesHtml};
