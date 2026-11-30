"""Revisión de solo lectura de los relojes que excluyen los filtros AAA, 1:1 y de marca.

No publica nada. Imprime una línea REVISION {json} por producto afectado.
"""
import json, re, html
from concurrent.futures import ThreadPoolExecutor
import actualizar_productos as sync

TERMS = ["calidad aaa", "aaa", "1:1", "rolex", "hublot", "cartier", "patek", "audemars", "omega",
         "tag heuer", "tissot", "longines", "bvlgari", "chanel", "gucci", "versace", "armani"]


def inspect(url):
    page = sync.get(url)
    m = re.search(r'<meta property="og:title" content="([^"]+)"', page or "")
    if not m:
        return None
    name = re.sub(r"\s*\*+\s*$", "", html.unescape(html.unescape(m.group(1))).strip())
    low = name.lower()
    hits = [t for t in TERMS if t in low]
    if not hits:
        return None
    mv = re.search(r'data-variants="([^"]+)"', page)
    price, avail, pid = None, False, ""
    if mv:
        try:
            vs = json.loads(html.unescape(mv.group(1)))
            ok = [v for v in vs if v.get("available") and v.get("price_number")]
            avail = bool(ok)
            ps = [float(v["price_number"]) for v in (ok or vs) if v.get("price_number")]
            price = int(min(ps)) if ps else None
            pid = str(vs[0].get("product_id", "")) if vs else ""
        except Exception:
            pass
    desc = sync.description(page, pid) if pid else ""
    return {"id": url.rstrip("/").rsplit("/", 1)[-1], "name": name, "hits": hits, "cost": price,
            "stock": avail, "desc": desc[:700]}


def main():
    urls = sync.product_urls()
    with ThreadPoolExecutor(max_workers=6) as ex:
        rows = [r for r in ex.map(inspect, urls) if r]
    for r in rows:
        print("REVISION " + json.dumps(r, ensure_ascii=False))
    print(f"TOTAL {len(rows)}")


if __name__ == "__main__":
    main()
