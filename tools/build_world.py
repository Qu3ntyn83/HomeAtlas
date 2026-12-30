"""Erzeugt app/static/world.json für die Weltansicht der Verbindungen.

Quelle: world-atlas (Natural Earth, gemeinfrei). Aufruf einmalig, das Ergebnis liegt im Repo:

    npm i world-atlas@2 && pip install pycountry
    python tools/build_world.py node_modules/world-atlas app/static/world.json

Formen kommen aus der groben Karte (110m), die Mittelpunkte aller Länder aus der feineren (50m), damit auch
Singapur oder Hongkong einen Punkt haben. Projektion: abstandstreue Zylinderprojektion, 1000 Einheiten breit.
"""
import gettext
import json
import sys

import pycountry

W, LAT_TOP, LAT_BOT = 1000, 84, -58
K = W / 360
H = round((LAT_TOP - LAT_BOT) * K)
FIX = {"-99": None}                                  # ohne ISO-Nummer: Nordzypern, Somaliland, Kosovo (siehe NAME_FIX)
NAME_FIX = {"Kosovo": "XK"}
DE = gettext.translation("iso3166-1", pycountry.LOCALES_DIR, languages=["de"])


def topo(path):
    t = json.load(open(path))
    sx, sy = t["transform"]["scale"]
    tx, ty = t["transform"]["translate"]
    arcs = []
    for a in t["arcs"]:
        x = y = 0
        pts = []
        for dx, dy in a:
            x, y = x + dx, y + dy
            pts.append((x * sx + tx, y * sy + ty))
        arcs.append(pts)

    def ring(idx):
        out = []
        for i in idx:
            pts = arcs[i] if i >= 0 else arcs[~i][::-1]
            out += pts[1:] if out else pts
        return out

    res = {}
    for g in t["objects"]["countries"]["geometries"]:
        polys = g["arcs"] if g["type"] == "MultiPolygon" else [g["arcs"]]
        res[(str(g.get("id")), g["properties"].get("name", ""))] = [[ring(r) for r in p] for p in polys]
    return res


def iso(num, name):
    if name in NAME_FIX:
        return NAME_FIX[name]
    try:
        return pycountry.countries.get(numeric=str(num).zfill(3)).alpha_2
    except (AttributeError, LookupError):
        return None


def proj(lon, lat):
    return (lon + 180) * K, (LAT_TOP - lat) * K


def area_centroid(ring):
    a = cx = cy = 0
    for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
        f = x0 * y1 - x1 * y0
        a += f
        cx += (x0 + x1) * f
        cy += (y0 + y1) * f
    if abs(a) < 1e-12:
        return 0, ring[0]
    return abs(a) / 2, (cx / (3 * a), cy / (3 * a))


def centroid(polys):
    """Mittelpunkt der größten Fläche – Frankreich liegt damit in Europa, nicht zwischen Paris und Cayenne."""
    def unwrap(r):                                   # Ring über die Datumsgrenze (Russland, Fidschi): Westlängen nach Osten anhängen
        return [(lon + 360 if lon < 0 else lon, lat) for lon, lat in r] if max(q[0] for q in r) - min(q[0] for q in r) > 180 else r
    lon, lat = max((area_centroid(unwrap(p[0])) for p in polys), key=lambda x: x[0])[1]
    return (lon - 360 if lon > 180 else lon), lat


def path(polys):
    d = []
    for p in polys:
        for r in p:
            pts = [proj(*q) for q in r]
            if all(y > H + 2 for _, y in pts):       # Antarktis
                continue
            if max(x for x, _ in pts) - min(x for x, _ in pts) > W * 0.9:   # Ring über die Datumsgrenze: würde quer durchs Bild laufen
                continue
            out, last = [], None
            for x, y in pts:
                q = (round(x, 1), round(min(max(y, 0), H), 1))
                if q != last:
                    out.append(q)
                    last = q
            if len(out) >= 3:
                d.append("M" + "L".join(f"{x:g},{y:g}" for x, y in out) + "Z")
    return "".join(d)


def main(src, dst):
    coarse, fine = topo(f"{src}/countries-110m.json"), topo(f"{src}/countries-50m.json")
    out = {}
    for (num, name), polys in fine.items():
        cc = iso(num, name)
        if not cc or cc == "AQ":
            continue
        x, y = proj(*centroid(polys))
        c = pycountry.countries.get(alpha_2=cc)
        out[cc] = {"id": cc, "n": DE.gettext(c.name) if c else name, "x": round(x, 1), "y": round(y, 1)}
    for (num, name), polys in coarse.items():
        cc = iso(num, name)
        if cc and cc in out:
            out[cc]["d"] = path(polys)
    if "XK" in out:
        out["XK"]["n"] = "Kosovo"
    rest = "".join(path(p) for (num, name), p in coarse.items() if not iso(num, name))   # Gebiete ohne Code: nur als Land zeichnen
    data = {"w": W, "h": H, "rest": rest, "c": sorted(out.values(), key=lambda c: c["id"])}
    json.dump(data, open(dst, "w"), ensure_ascii=False, separators=(",", ":"))
    print(len(out), "Länder,", sum(1 for c in out.values() if c.get("d")), "mit Form,", H, "hoch")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
