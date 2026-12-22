// HomeAtlas – gemeinsamer Zustand der Oberfläche.
//
// ui    Werte, die mehrere Module lesen und ändern (aktuelle Ansicht, Auswahl, Filter …). Jedes Modul setzt beim Laden seine Startwerte.
// hook  Funktionen, die ein früher geladenes Modul von einem später geladenen braucht (der Kern ruft die Ansichten auf, kennt sie aber nicht).
//       Das spätere Modul trägt sie beim Laden ein; aufgerufen wird erst, wenn alles geladen ist.
// ACT   Aktionen hinter data-act. aktionen.js füllt die Liste.
export const ui = {};
export const hook = {};
export const ACT = {};
