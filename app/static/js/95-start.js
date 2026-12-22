// ---------- eigene Links im Seitenmenü: mit oder ohne Kategorie, Kategorien einklappbar (je Browser gemerkt)
const NAV_LINK_ICO = '<svg class="ni" viewBox="0 0 24 24" aria-hidden="true"><path d="M10 14a4 4 0 0 0 5.700 0l3-3a4 4 0 0 0-5.700-5.700l-1 1M14 10a4 4 0 0 0-5.700 0l-3 3a4 4 0 0 0 5.700 5.700l1-1"/></svg>';
const navClosed = v => { try { if (v === undefined) return JSON.parse(localStorage.getItem('homeatlas.navgrp') || '[]'); localStorage.setItem('homeatlas.navgrp', JSON.stringify(v)); } catch (e) { /* ohne Speicher bleibt alles offen */ } return []; };
const navGroups = () => { const g = new Map(); for (const l of S.navlinks || []) { const k = l.grp || ''; if (!g.has(k)) g.set(k, []); g.get(k).push(l); } return [...g.entries()].sort((a, b) => (a[0] === '') - (b[0] === '') || a[0].localeCompare(b[0])); };
function renderNavLinks() {
  const closed = navClosed(), link = l => `<a href="${esc(l.url)}" target="_blank" rel="noopener noreferrer" title="${esc(l.label)} – ${esc(l.url)}">` +
    (l.icon ? `<img src="${iconUrl(l.icon)}" alt="">` : NAV_LINK_ICO) + `<span class="nl">${esc(l.label)}</span>` +
    '<svg class="ext ni" viewBox="0 0 24 24" aria-hidden="true"><path d="M14 5h5v5M19 5l-8 8M11 7H6v11h11v-5"/></svg></a>';
  let h = '';
  for (const [g, ls] of navGroups().sort((a, b) => (b[0] === '') - (a[0] === ''))) {
    if (!g) { h += ls.map(link).join(''); continue; }
    const open = !closed.includes(g);
    h += `<button class="grp" data-grp="${esc(g)}" aria-expanded="${open}"><span>${esc(g)}</span><span class="cnt">${ls.length}</span>` +
      `<svg class="chev ni" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg></button><div class="sub"${open ? '' : ' hidden'}>${ls.map(link).join('')}</div>`;
  }
  if (S.role !== 'read') h += `<button class="tool" data-act="navEdit" title="Links im Menü bearbeiten"><svg class="ni" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg><span class="nl">${(S.navlinks || []).length ? 'Links bearbeiten' : 'Link hinzufügen'}</span></button>`;
  if ($('#navlinks').innerHTML !== h) $('#navlinks').innerHTML = h;
}
$('#navlinks').addEventListener('click', e => {
  const g = e.target.closest('.grp');
  if (g) { const c = new Set(navClosed()), k = g.dataset.grp; c.has(k) ? c.delete(k) : c.add(k); navClosed([...c]); renderNavLinks(); }
  else if (e.target.closest('a,.tool')) navDrawer(false);
});
function navEditPanel() {
  const row = l => `<div class="rowl">${l.icon ? `<img src="${iconUrl(l.icon)}" alt="">` : NAV_LINK_ICO}<div style="min-width:0;flex:1"><b>${esc(l.label)}</b><small>${esc(l.url)}</small></div>` +
    `<button class="btn sm" data-act="editNav" data-id="${l.id}">Ändern</button><button class="btn sm danger" data-act="delNav" data-id="${l.id}" aria-label="${esc(l.label)} löschen">×</button></div>`;
  sel = null;
  openPanel(`<div class="phead"><h2>Links im Menü</h2>${closeBtn}</div><div class="navedit"><p class="muted" style="margin:0 0 10px">Schnellzugriff auf Weboberflächen, z. B. Radarr oder das IPMI. ` +
    `Links mit derselben Kategorie stehen im Menü als aufklappbare Gruppe; sie öffnen in einem neuen Tab.</p><button class="btn pri" data-act="newNav">+ Link</button>` +
    (navGroups().sort((a, b) => (b[0] === '') - (a[0] === '')).map(([g, ls]) => `<h3>${g ? esc(g) : 'Ohne Kategorie'}</h3>` + ls.map(row).join('')).join('') || '<div class="hint" style="margin-top:12px">Noch keine Links.</div>') + '</div>', 'nav');
}
let navBack = false, ipamBack = null;
function navForm(l) {
  const isNew = !l.id, withUrl = S.devices.filter(d => d.url && /^https?:\/\//i.test(d.url)).sort((a, b) => a.name.localeCompare(b.name));
  openForm(isNew ? 'Neuer Link' : esc(l.label), [
    ...(isNew && withUrl.length ? [['pick', 'Aus einem Gerät übernehmen', 'select', [['', '– von Hand eintragen –'], ...withUrl.map(d => [d.id, `${d.name} · ${d.url}`])]]] : []),
    ['label', 'Bezeichnung', 'text', 'z. B. Radarr'], ['url', 'Adresse', 'url', 'https://…'], ['grp', 'Kategorie (leer = direkt im Menü)', 'text', 'z. B. Medien, Verwaltung'],
    ['icon', 'Icon'], ['sort', 'Reihenfolge (kleinere Zahl steht weiter oben)', 'number'],
  ], {sort: 0, ...l}, async data => {
    delete data.pick;
    if (!data.label || !data.url) throw new Error('Bezeichnung und Adresse fehlen');
    data.sort = +data.sort || 0;
    if (isNew) await api('POST', '/api/navlinks', data); else await api('PUT', '/api/navlinks/' + l.id, data);
    await load(true); navBack = false; setTimeout(navEditPanel, 0);
  });
  const f = $('form', panel), groups = navGroups().map(g => g[0]).filter(Boolean);
  $('[name=grp]', f).setAttribute('list', 'navgrplist');
  f.insertAdjacentHTML('beforeend', `<datalist id="navgrplist">${groups.map(g => `<option value="${esc(g)}">`).join('')}</datalist>`);
  navBack = true;
  if ($('[name=pick]', f)) $('[name=pick]', f).addEventListener('change', e => {
    const d = dev(+e.target.value); if (!d) return;
    $('[name=label]', f).value = d.name; $('[name=url]', f).value = d.url; $('[name=icon]', f).value = d.icon || '';
    $('[name=icon]', f).dispatchEvent(new Event('input', {bubbles: true}));
  });
}
const READ_OK = new Set(['goTypes', 'ipamTab', 'ipamNet', 'ipamDnsFilter', 'ipamCellOpen', 'ipamCopy', 'ipamShow', 'monArea', 'viewMode', 'close', 'cancel', 'show', 'goFinds', 'fit', 'vfilter', 'svgExport', 'logout', 'netMode', 'netSort', 'netCsv', 'jump', 'bundle', 'svcMode', 'patchRefresh', 'patchPk', 'bkRefresh', 'goView', 'taskDoneShow']);
const ro = () => S && S.role === 'read';
document.head.insertAdjacentHTML('beforeend', '<style>' + Object.keys(ACT).filter(a => !READ_OK.has(a)).map(a => `body.ro [data-act="${a}"]`).join(',') + '{display:none!important}body.ro .rbody{cursor:default}body.ro .rdev{cursor:pointer}</style>');
document.addEventListener('click', e => {
  const b = e.target.closest('[data-act]');
  if (!b || !ACT[b.dataset.act]) return;
  if (ro() && !READ_OK.has(b.dataset.act)) return;
  if (b.tagName === 'A') e.preventDefault();
  ACT[b.dataset.act](b.dataset, b);
});
document.addEventListener('keydown', e => { if (e.key === 'Escape' && !panel.hidden) ACT.cancel(); });

(async () => {
  try { await Promise.all(['400 13px "Fira Sans"', '600 13px "Fira Sans"', '700 19px "Fira Sans"', '500 13px "Fira Sans"', '400 12px "Fira Code"', '500 12px "Fira Code"'].map(f => document.fonts.load(f))); } catch (e) { /* Fallback-Schrift */ }
  await load();
  try { const st = localStorage.getItem('homeatlas.start'); const b = st && st !== 'topo' && $(`#side button[data-view="${st}"]`); if (b) b.click(); } catch (e) { /* ohne Speicher bleibt es bei der Topologie */ }
  setInterval(() => {
    const typing = /INPUT|SELECT|TEXTAREA/.test((document.activeElement || {}).tagName || '');   // Eingaben nicht überschreiben
    if (!busy && panelMode !== 'form' && !typing && !document.hidden) load(true);
  }, 15000);
})();
