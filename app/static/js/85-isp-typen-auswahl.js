// ------------------------------------------------------------ Internetzugang (ISP)
function ispSection(d) {
  const i = ispOf(d), L = liveOf(d), f = (k, v) => v ? `<dt>${k}</dt><dd>${v}</dd>` : '';
  const pub = L && L.wan_ip ? `<span class="mono">${esc(L.wan_ip)}</span>${L.nat ? ' <span class="muted">(privat – Router/Modem davor macht NAT)</span>' : L.cgnat ? ' <span class="muted">(CGNAT-Bereich)</span>' : ''}` : i.ip ? `<span class="mono">${esc(i.ip)}</span>` : '';
  const st = L ? `<span class="dot ${L.status === 'down' || L.status === 'force_down' ? 'offline' : 'online'}"></span> ${esc(L.text || L.status)} · ${esc(liveTxt(L))}` +
    `<span class="muted"> · ${esc(i.gateway || '')}${L.monitor ? ', prüft ' + esc(L.monitor) : ''} · ${ago(L.at)}</span>` : '';
  const empty = !i.provider && !i.access && !L;
  let h = `<h3>Internetzugang</h3>`;
  if (empty) h += `<p class="muted" style="font-size:12.5px;margin:0 0 8px">Anbieter, Zugangsart, Bandbreite und öffentliche Adresse eintragen. Mit OPNsense-Anbindung kommen Zustand, Latenz und WAN-Adresse von selbst.</p>`;
  else h += `<dl class="facts">${f('Anbieter', esc(i.provider || ''))}${f('Zugang', i.access && ACCESS[i.access] ? esc(ACCESS[i.access][0]) : '')}` +
    f('Bandbreite', i.down || i.up ? `↓ ${mbit(+i.down || 0)} · ↑ ${mbit(+i.up || 0)}` : '') + f('Zustand', st) + f('Öffentl. IPv4', pub) +
    f('IPv4', i.ip4 ? esc(IP4MODE[i.ip4] || i.ip4) : '') + f('IPv6', [i.ip6 ? esc(i.ip6) : '', L && L.wan_ip6 ? `<span class="mono">${esc(L.wan_ip6)}</span>` : ''].filter(Boolean).join(' · ')) +
    f('DynDNS', i.dyndns ? `<span class="mono">${esc(i.dyndns)}</span>` : '') + f('Modem / ONT', esc(i.modem || '')) +
    f('Kundennr.', i.customer ? `<span class="mono">${esc(i.customer)}</span>` : '') + f('Hotline', i.hotline ? `<a href="tel:${esc(i.hotline.replace(/[^\d+]/g, ''))}">${esc(i.hotline)}</a>` : '') +
    f('Vertrag', esc([i.contract_end ? 'Laufzeit bis ' + i.contract_end : '', i.cost ? i.cost + ' € / Monat' : ''].filter(Boolean).join(' · '))) + '</dl>';
  if (!ro()) h += `<div class="acts"><button class="btn sm" data-act="ispEdit" data-id="${d.id}">${empty ? 'Anschluss eintragen' : 'Anschluss bearbeiten'}</button>` +
    (S.links.some(l => l.kind === 'wan' && (l.a_id === d.id || l.b_id === d.id)) ? '' : `<button class="btn sm" data-act="ispLink" data-id="${d.id}">WAN-Verbindung anlegen</button>`) + '</div>';
  return h;
}
function ispForm(d) {
  const i = ispOf(d), gws = S.gateways || [];
  openForm('Internetzugang · ' + esc(d.name), [
    [['provider', 'Anbieter', 'text', 'z. B. Telekom, Vodafone, Deutsche Glasfaser'], ['access', 'Zugang', 'select', [['', '–'], ...Object.entries(ACCESS).map(([k, v]) => [k, v[0]])]]],
    [['down', 'Download (Mbit/s)', 'number'], ['up', 'Upload (Mbit/s)', 'number']],
    [['ip4', 'IPv4', 'select', [['', '–'], ...Object.entries(IP4MODE)]], ['ip', 'Öffentliche IPv4 (bei statisch)', 'text', 'z. B. 203.0.113.10']],
    [['ip6', 'IPv6-Präfix', 'text', 'z. B. /56 delegiert'], ['dyndns', 'DynDNS-Name', 'text', 'z. B. home.example.de']],
    ['gateway', 'OPNsense-Gateway (Zustand, Latenz, WAN-Adresse)', 'select', [['', gws.length ? '– keins –' : '– keine OPNsense-Anbindung –'], ...gws.map(g => [g.name, `${g.name}${g.address ? ' · ' + g.address : ''}`])]],
    ['modem', 'Modem / ONT', 'text', 'z. B. FRITZ!Box 5590 Fiber im Bridge-Modus'],
    [['customer', 'Kundennummer'], ['hotline', 'Hotline / Störung', 'text', 'z. B. 0800 330 1000']],
    [['contract_end', 'Mindestlaufzeit bis', 'text', 'z. B. 03/2027'], ['cost', 'Kosten € / Monat', 'text']],
  ], i, async data => {
    for (const k of ['down', 'up']) data[k] = data[k] ? +data[k] : null;
    await api('PUT', '/api/devices/' + d.id, {meta: {isp: data}, ...(d.model || !data.provider ? {} : {})});
    sel = d.id;
  }, '', true);
}
// ------------------------------------------------------------ Gerätetypen & Icons
let typeQ = '';
const AREA_LABEL = {network: 'Netzwerk', servers: 'Server', storage: 'Speicher', apps: 'Dienste', smarthome: 'Smarthome', clients: 'Endgeräte', other: 'Sonstiges'};
const fileB64 = f => new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(r.result); r.onerror = () => no(new Error('Datei nicht lesbar')); r.readAsDataURL(f); });
const iconName = fn => fn.replace(/\.[a-z0-9]+$/i, '').toLowerCase().replace(/ä/g, 'ae').replace(/ö/g, 'oe').replace(/ü/g, 'ue').replace(/ß/g, 'ss').replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 40);
async function uploadIcon(file, name) {
  if (!/\.(svg|png|webp|jpe?g)$/i.test(file.name)) throw new Error(`${file.name}: nur SVG, PNG, WebP oder JPG`);
  if (file.size > 512 * 1024) throw new Error(`${file.name}: größer als 512 KB`);
  const data = await fileB64(file), body = {name: name || iconName(file.name), data};
  try { return await api('POST', '/api/icons', body); }
  catch (e) {
    if (!/gibt es schon/.test(e.message) || !confirm(`${e.message}. Ersetzen?`)) throw e;
    return api('POST', '/api/icons', {...body, replace: 1});
  }
}
async function uploadFiles(files) {
  let last = null, n = 0;
  for (const f of files) { try { last = await uploadIcon(f); n++; } catch (e) { toast(e.message, true); } }
  if (n) { await load(true); toast(n === 1 ? `Icon „${last.name}“ hochgeladen` : `${n} Icons hochgeladen`); if (view === 'types') renderTypes(); }
  return last;
}
function renderTypes() {
  const can = !ro(), q = fold(typeQ.trim());
  const list = S.types.filter(t => !['patchpanel', 'shelf', 'blank', 'cablemgmt'].includes(t.key) || q).filter(t => !q || fold(`${t.label} ${t.key} ${t.default_label || ''}`).includes(q));
  const used = {}; for (const d of S.devices) used[d.type] = (used[d.type] || 0) + 1;
  const tile = t => `<button class="ttile${t.hidden ? ' hid' : ''}" ${can ? `data-act="typeEdit" data-k="${esc(t.key)}"` : ''} title="${esc(t.label)} (${esc(t.key)})">` +
    `<img src="${iconUrl(typeIcon(t.key))}" alt="" width="34" height="34"><b>${esc(t.label)}</b><span class="mono">${esc(t.key)}</span>` +
    `<em>${used[t.key] ? used[t.key] + ' Gerät' + (used[t.key] === 1 ? '' : 'e') : 'nicht verwendet'}</em>` +
    `<i class="tags">${t.custom ? `<span class="tg c">eigener · wie ${esc((TYPEDEF[t.base] || {}).label || t.base)}</span>` : t.changed ? '<span class="tg">angepasst</span>' : ''}` +
    `${t.hidden ? '<span class="tg">ausgeblendet</span>' : ''}${(t.rules.vendor.length + t.rules.hostname.length) ? '<span class="tg r">Erkennung</span>' : ''}</i></button>`;
  let h = `<div class="page tpage"><div class="bar"><h2>Gerätetypen &amp; Icons</h2>${can ? '<button class="btn pri" data-act="typeNew">+ Eigener Typ</button><button class="btn" data-act="iconPick">Icons hochladen</button>' : ''}</div>` +
    `<p class="muted tintro">Jeder Typ hat Bezeichnung, Icon, Bereich (Überwachung, Übersichten) und optional Stichwörter, an denen der Scan ihn erkennt. ` +
    `Eigene Typen verhalten sich wie ihre Vorlage – etwa ob sie ins Rack passen oder als Endgerät gelten.</p>` +
    `<input class="inp tsearch" id="typeq" type="search" placeholder="Typ suchen …" value="${esc(typeQ)}" aria-label="Typ suchen">`;
  for (const [a, label] of Object.entries(AREA_LABEL)) {
    const ts = list.filter(t => t.area === a);
    if (ts.length) h += `<h3 class="tarea">${label} <span class="muted">${ts.length}</span></h3><div class="tgrid">${ts.map(tile).join('')}</div>`;
  }
  if (!list.length) h += '<div class="hint">Kein Typ passt zur Suche.</div>';
  const icons = S.icons || [];
  h += `<h3 class="tarea">Eigene Icons <span class="muted">${icons.length}</span></h3>` +
    `<div class="idrop${can ? '' : ' ro'}" id="idrop">${icons.map(i => `<div class="itm"><img src="${iconUrl(i.name)}" alt="" width="40" height="40">` +
      `<b title="${esc(i.name)}">${esc(i.label)}</b><span class="mono">${esc(i.name)}</span><em>${i.used ? i.used + '× verwendet' : 'nicht verwendet'} · ${i.kind.toUpperCase()}</em>` +
      (can ? `<button class="btn sm bad" data-act="iconDel" data-n="${esc(i.name)}" data-u="${i.used}" aria-label="${esc(i.label)} löschen">×</button>` : '') + '</div>').join('')}` +
    (can ? `<button class="itm add" data-act="iconPick"><span>+</span><b>Hochladen</b><em>SVG, PNG, WebP, JPG · bis 512 KB<br>oder Dateien hierher ziehen</em></button>` : '') + '</div>' +
    `<p class="muted" style="font-size:12.5px;margin-top:10px">Ein hochgeladenes Icon heißt <span class="mono">up-name</span> und steht in jedem Icon-Feld zur Auswahl – ` +
    `bei Typen, Geräten und Links im Menü. SVG-Dateien werden beim Hochladen von Skripten und externen Verweisen bereinigt.</p></div>`;
  main.innerHTML = h;
  const z = $('#idrop');
  if (can && z) {
    z.addEventListener('dragover', e => { e.preventDefault(); z.classList.add('over'); });
    z.addEventListener('dragleave', () => z.classList.remove('over'));
    z.addEventListener('drop', e => { e.preventDefault(); z.classList.remove('over'); uploadFiles([...e.dataTransfer.files]); });
  }
  $('#typeq').addEventListener('input', e => { typeQ = e.target.value; const pos = e.target.selectionStart; renderTypes(); const n = $('#typeq'); n.focus(); n.setSelectionRange(pos, pos); });
}
function typeForm(t) {
  const isNew = !t.key, bases = S.types.filter(x => !x.custom && !x.special).map(x => [x.key, x.label]).sort((a, b) => a[1].localeCompare(b[1], 'de'));
  const n = t.key ? S.devices.filter(d => d.type === t.key).length : 0;
  const extra = isNew ? '' : t.custom ? `<button class="btn bad" type="button" data-act="typeDel" data-k="${esc(t.key)}">Typ löschen</button>`
    : t.changed ? `<button class="btn" type="button" data-act="typeDel" data-k="${esc(t.key)}">Auf Standard zurücksetzen</button>` : '';
  openForm(isNew ? 'Eigener Gerätetyp' : esc(t.label), [
    ['label', isNew ? 'Bezeichnung' : `Bezeichnung${t.custom ? '' : ` (Standard: ${esc(t.default_label)})`}`, 'text', 'z. B. Smartwatch, USV, Wärmepumpe'],
    ['icon', 'Icon'],
    ...(isNew || t.custom ? [['base', 'Verhält sich wie', 'select', bases]] : []),
    ['area', 'Bereich', 'select', Object.entries(AREA_LABEL)],
    ['vendor', 'Erkennung: Hersteller enthält (durch Komma getrennt)', 'text', 'z. B. apple, samsung'],
    ['hostname', 'Erkennung: Hostname enthält (durch Komma getrennt)', 'text', 'z. B. iphone, watch'],
    ...(isNew ? [] : [['hidden', 'In der Typ-Auswahl ausblenden', 'check']]),
  ], {base: 'other', area: 'other', ...t, icon: t.icon || '', vendor: (t.rules || {vendor: []}).vendor.join(', '), hostname: (t.rules || {hostname: []}).hostname.join(', ')}, async data => {
    if (!data.label) throw new Error('Bezeichnung fehlt');
    const body = {label: data.label, icon: data.icon.trim().toLowerCase(), area: data.area, rules: {vendor: data.vendor, hostname: data.hostname}};
    if ('hidden' in data) body.hidden = data.hidden;
    if (data.base) body.base = data.base;
    if (isNew) await api('POST', '/api/types', body); else await api('PUT', '/api/types/' + encodeURIComponent(t.key), body);
    await load(true); setTimeout(() => { if (view === 'types') renderTypes(); }, 0);
  }, `${extra}${!isNew && n ? `<p class="muted" style="font-size:12.5px;margin-top:12px">${n} Gerät${n === 1 ? '' : 'e'} mit diesem Typ.</p>` : ''}` +
    `<p class="muted" style="font-size:12.5px;margin-top:8px">Bereich: wo der Typ in Überwachung und Übersichten einsortiert wird. Erkennung: trifft ein Stichwort, schlägt der Scan diesen Typ vor (eigene Typen zuerst).</p>`);
  const ic = $('[name=icon]', panel); if (ic && !ic.value) ic.placeholder = `leer = ${typeIcon(t.key || 'other')}`;
  const base = $('[name=base]', panel);
  if (base && isNew) base.addEventListener('change', () => { const a = $('[name=area]', panel); if (a && TYPEDEF[base.value]) { a.value = TYPEDEF[base.value].area; a.dispatchEvent(new Event('change')); } });
}
// ------------------------------------------------------------ Auswahlfelder mit Suche
// Lange Auswahllisten bekommen ein Eingabefeld: Tippen grenzt ein (ohne Groß-/Kleinschreibung und Akzente),
// Pfeiltasten wählen, Enter übernimmt. Das eigentliche <select> bleibt im Formular und trägt den Wert.
const fold = s => (s || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '');
let comboSeq = 0;
function comboize(sel) {
  if (sel.dataset.combo || sel.options.length < 8) return;
  sel.dataset.combo = 1;
  if (sel.multiple) return multiFilter(sel);
  const id = 'cb' + (++comboSeq), wrap = document.createElement('div'), inp = document.createElement('input'), list = document.createElement('div');
  wrap.className = 'combo';
  Object.assign(inp, {type: 'text', className: 'cbin', autocomplete: 'off', spellcheck: false, placeholder: 'Tippen zum Suchen …'});
  inp.setAttribute('role', 'combobox'); inp.setAttribute('aria-expanded', 'false'); inp.setAttribute('aria-controls', id); inp.setAttribute('aria-autocomplete', 'list');
  list.className = 'cblist'; list.id = id; list.setAttribute('role', 'listbox'); list.hidden = true;
  sel.parentNode.insertBefore(wrap, sel); wrap.append(sel, inp, list);
  sel.classList.add('cbsel'); sel.tabIndex = -1; sel.setAttribute('aria-hidden', 'true');
  const label = () => (sel.selectedOptions[0] || {}).textContent || '';
  let items = [], act = 0;
  inp.value = label();
  const mark = (t, q) => { if (!q) return esc(t); const i = fold(t).indexOf(q); return i < 0 ? esc(t) : esc(t.slice(0, i)) + '<mark>' + esc(t.slice(i, i + q.length)) + '</mark>' + esc(t.slice(i + q.length)); };
  const draw = q => {
    q = fold(q.trim());
    items = [...sel.options].filter(o => !q || fold(o.textContent).includes(q));
    act = Math.max(0, items.indexOf(sel.selectedOptions[0]));
    list.innerHTML = items.slice(0, 200).map((o, i) => `<div role="option" id="${id}-${i}" data-i="${i}" class="${i === act ? 'act' : ''}${o.selected ? ' cur' : ''}${o.value === '' ? ' none' : ''}" aria-selected="${o.selected}">${mark(o.textContent, q)}</div>`).join('') +
      (items.length > 200 ? `<div class="more">… ${items.length - 200} weitere – genauer suchen</div>` : '') + (items.length ? '' : '<div class="more">Kein Treffer</div>');
    list.hidden = false; inp.setAttribute('aria-expanded', 'true'); move(0);
  };
  const move = d => {
    if (!items.length) return;
    act = (act + d + Math.min(items.length, 200)) % Math.min(items.length, 200);
    list.querySelectorAll('[role=option]').forEach(n => n.classList.toggle('act', +n.dataset.i === act));
    const n = list.querySelector(`[data-i="${act}"]`); if (n) { n.scrollIntoView({block: 'nearest'}); inp.setAttribute('aria-activedescendant', n.id); }
  };
  const close = () => { list.hidden = true; inp.setAttribute('aria-expanded', 'false'); inp.removeAttribute('aria-activedescendant'); };
  const choose = o => { if (!o) return; sel.value = o.value; inp.value = o.textContent; close(); sel.dispatchEvent(new Event('change', {bubbles: true})); };
  inp.addEventListener('focus', () => { inp.select(); draw(''); });
  inp.addEventListener('input', () => draw(inp.value));
  inp.addEventListener('keydown', e => {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); if (list.hidden) draw(''); else move(e.key === 'ArrowDown' ? 1 : -1); }
    else if (e.key === 'Enter') { if (!list.hidden) { e.preventDefault(); choose(items[act]); } }
    else if (e.key === 'Escape') { if (!list.hidden) { e.preventDefault(); e.stopPropagation(); inp.value = label(); close(); } }
    else if (e.key === 'Tab' && !list.hidden && inp.value.trim() && fold(inp.value) !== fold(label())) choose(items[act]);
  });
  list.addEventListener('mousedown', e => { const n = e.target.closest('[role=option]'); if (n) { e.preventDefault(); choose(items[+n.dataset.i]); } });
  inp.addEventListener('blur', () => setTimeout(() => { close(); inp.value = label(); }, 120));
  sel.addEventListener('change', () => { if (document.activeElement !== inp) inp.value = label(); });
}
function multiFilter(sel) {
  const inp = document.createElement('input'), cnt = document.createElement('small');
  Object.assign(inp, {type: 'search', className: 'cbin mf', placeholder: 'In der Liste suchen …', autocomplete: 'off', spellcheck: false});
  inp.setAttribute('aria-label', 'Liste filtern');
  cnt.className = 'mfc muted';
  sel.parentNode.insertBefore(inp, sel); sel.after(cnt);
  sel.size = Math.min(10, Math.max(5, sel.options.length));
  const count = () => { const n = sel.selectedOptions.length; cnt.textContent = n ? `${n} ausgewählt` : ''; };
  inp.addEventListener('input', () => { const q = fold(inp.value.trim()); for (const o of sel.options) o.hidden = !!q && !fold(o.textContent).includes(q) && !o.selected; });
  inp.addEventListener('keydown', e => { if (e.key === 'Enter') e.preventDefault(); });
  sel.addEventListener('change', count); count();
}
