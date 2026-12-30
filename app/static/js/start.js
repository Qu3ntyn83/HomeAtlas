// HomeAtlas – Start: Ereignisse verdrahten und die Anwendung laden.
import './zustand.js';
import './kern.js';
import './auswahl.js';
import './topologie.js';
import './panel.js';
import './racks-netze-funde.js';
import './ueberwachung.js';
import './dienste-patch-aufgaben.js';
import './geraete.js';
import './dashboard.js';
import './system.js';
import './verbindungen.js';
import './isp-typen.js';
import './ipam.js';
import './navlinks.js';
import './aktionen.js';
import {ACT, hook, ui} from './zustand.js';
import {$, S, load, panel, render, ro} from './kern.js';

const READ_OK = new Set(['flowRange', 'flowCc', 'flowBucket', 'flowOpen', 'lbGo', 'mxZoomOut', 'devGuests', 'monWeek', 'devGroup', 'devFilter', 'devTag', 'devFold', 'devPatch', 'patchAll', 'syslogOpen', 'mxRange', 'goTypes', 'ipamTab', 'ipamNet', 'ipamDnsFilter', 'ipamCellOpen', 'ipamCopy', 'ipamShow', 'monArea', 'viewMode', 'close', 'cancel', 'show', 'goFinds', 'fit', 'vfilter', 'svgExport', 'logout', 'netMode', 'netSort', 'netCsv', 'jump', 'bundle', 'svcMode', 'patchRefresh', 'patchPk', 'bkRefresh', 'goView', 'taskDoneShow']);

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
  try { const st = localStorage.getItem('homeatlas.start') || 'insights'; const b = st && st !== 'topo' && $(`#side button[data-view="${st}"]`); if (b) b.click(); } catch (e) { /* ohne eigene Wahl öffnet sich die Übersicht; ohne Speicher bleibt es bei der Topologie */ }
  setInterval(() => {
    const typing = /INPUT|SELECT|TEXTAREA/.test((document.activeElement || {}).tagName || '');   // Eingaben nicht überschreiben
    if (!ui.busy && ui.panelMode !== 'form' && !typing && !document.hidden) load(true);
  }, 15000);
})();

// Griff für Tests und die Browser-Konsole: HA.S ist der geladene Zustand, HA.st der Zustand der Oberfläche.
window.HA = {st: ui, ACT, hook, load, render, get S() { return S; }};
