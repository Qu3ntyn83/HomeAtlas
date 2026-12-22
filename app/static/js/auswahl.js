// HomeAtlas – Auswahlfelder mit Suche.
import {esc} from './kern.js';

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

export {comboize, fold};
