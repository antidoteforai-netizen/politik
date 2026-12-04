#!/usr/bin/env python3
"""Politik — « Brief-moi » : lit les flux RSS publics des médias du catalogue (data/flux-medias.json).

Garde pour chaque article le titre, le lien, la date et un extrait court (résumé du flux, 240
caractères au plus, sans balises) : c'est ce que les flux publient pour être repris. Jamais le texte
complet. Écrit data/flux.json et dashboard/flux.js (`window.FLUX`, lu par brief.html).
Un flux en échec garde ses articles précédents et porte `erreur`.

Stdlib seulement.   python3 Politik/scripts/fetch-flux.py
"""
import json, re, html, datetime, urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CAT = ROOT / "data" / "flux-medias.json"
OUT = ROOT / "data" / "flux.json"
JS = ROOT / "dashboard" / "flux.js"
UA = {"User-Agent": "Mozilla/5.0 Politik/0.6 (tableau de bord citoyen)"}
MAX_ITEMS = 15
MAX_EXTRAIT = 240
NS = {"a": "http://www.w3.org/2005/Atom", "c": "http://purl.org/rss/1.0/modules/content/", "d": "http://purl.org/dc/elements/1.1/"}


def texte(s):
    s = html.unescape(re.sub(r"<[^>]+>", " ", s or ""))
    return re.sub(r"\s+", " ", s).strip()


def court(s, n=MAX_EXTRAIT):
    s = texte(s)
    if len(s) <= n:
        return s
    return s[:n].rsplit(" ", 1)[0].rstrip(",;:. ") + "…"


def date_iso(s):
    if not s:
        return ""
    s = s.strip()
    try:
        return parsedate_to_datetime(s).astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except Exception:
        pass
    try:
        return datetime.datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except Exception:
        return ""


def lire(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=25) as r:
        return ET.fromstring(r.read())


def articles(root):
    out = []
    items = root.findall(".//item") or root.findall(".//a:entry", NS)
    for it in items:
        def g(tag):
            e = it.find(tag)
            return e.text if e is not None and e.text else ""
        titre = texte(g("title") or g("a:title"))
        lien = g("link")
        if not lien:
            l = it.find("a:link", NS)
            lien = l.get("href", "") if l is not None else ""
        resume = g("description") or g("a:summary") or g("a:content")
        d = date_iso(g("pubDate") or g("a:published") or g("a:updated") or g("d:date"))
        if titre and lien.startswith("http"):
            out.append({"t": titre, "u": lien.strip(), "d": d, "x": court(resume)})
    out.sort(key=lambda a: a["d"], reverse=True)
    return out[:MAX_ITEMS]


def main():
    cat = json.loads(CAT.read_text(encoding="utf-8"))
    ancien = {}
    if OUT.exists():
        ancien = json.loads(OUT.read_text(encoding="utf-8")).get("medias", {})
    res = {}
    for m in cat["medias"]:
        try:
            arts = articles(lire(m["flux"]))
            if not arts:
                raise ValueError("aucun article lu")
            res[m["id"]] = {"articles": arts}
            print(f'{m["id"]:14} {len(arts):3} articles')
        except Exception as e:
            prev = ancien.get(m["id"], {}).get("articles", [])
            res[m["id"]] = {"articles": prev, "erreur": str(e)[:80]}
            print(f'{m["id"]:14} ÉCHEC {e} ({len(prev)} gardés)')
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    data = {"lu_le": now, "familles": cat["familles"], "catalogue": cat["medias"], "medias": res}
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    JS.write_text("window.FLUX=" + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8")
    ok = sum(1 for v in res.values() if v["articles"] and "erreur" not in v)
    print(f"{ok}/{len(res)} flux lus, {JS.stat().st_size // 1024} Ko")


if __name__ == "__main__":
    main()
