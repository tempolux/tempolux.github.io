"""Lee la tienda del proveedor y genera products.json para el catálogo Tempolux.

Precio de venta = precio del proveedor + GANANCIA + ENVIO.
Solo se guarda el precio de venta (el costo no queda público).
"""
import json, re, html, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

BASE = "https://currencolombiaemprende.mitiendanube.com"
GANANCIA = 30000
ENVIO = 11000
# Réplicas de marcas de lujo: no se publican.
EXCLUIR = ["calidad aaa", "aaa", "1:1", "replica", "réplica", "audifono", "audífono", "airpods", "power bank", "relojera", "rolex", "hublot", "cartier", "patek", "audemars", "omega", "tag heuer", "michael kors", "invicta", "tissot", "longines", "bvlgari", "chanel", "gucci", "versace", "armani", "diesel", "fossil", "tommy", "guess"]
MARCAS = ["Mini Focus", "Mark Fairwhale", "Seiko", "Swatch", "Orient", "Reward", "Onola", "Caterpillar", "T5", "Curren", "Q&Q", "Casio", "Scottie", "Sanda", "Sinobi", "Naviforce", "Mingrui", "Joefox", "Aimeke", "Kosmo", "G-Force", "Emmguel", "Luxur", "Skmei", "Poedagar", "Benyar", "Megir", "Lige", "Smael"]
UA = {"User-Agent": "Mozilla/5.0 (compatible; TempoluxCatalog/1.0)"}


def get(url, tries=3):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:  # noqa
            if i == tries - 1:
                print("ERROR", url, e, file=sys.stderr)
                return ""
            time.sleep(2 * (i + 1))


def product_urls():
    xml = get(BASE + "/sitemap.xml")
    urls = re.findall(r"<loc>\s*(https?://[^<]+/productos/[^<]+?)\s*</loc>", xml)
    seen, out = set(), []
    for u in urls:
        u = html.unescape(u)
        if u not in seen:
            seen.add(u)
            out.append(u)
    return out


def brand_of(name):
    low = name.lower()
    for b in MARCAS:
        if b.lower() in low or b.lower().replace("&", "") in low.replace("&", ""):
            return b
    return "Otras marcas"


def gender_of(name):
    low = name.lower()
    if "pareja" in low:
        return "Pareja"
    if any(w in low for w in ["dama", "mujer"]):
        return "Dama"
    if any(w in low for w in ["infantil", "niño", "nino", "niña"]):
        return "Niños"
    if "unisex" in low:
        return "Unisex"
    if any(w in low for w in ["hombre", "caballero"]):
        return "Hombre"
    return ""


def parse(url):
    page = get(url)
    if not page:
        return None
    m = re.search(r'<meta property="og:title" content="([^"]+)"', page)
    og_title = html.unescape(m.group(1)).strip() if m else ""
    norm = lambda t: re.sub(r"[^a-z0-9]", "", (t or "").lower())
    products = []
    for block in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', page, re.S):
        try:
            data = json.loads(block.strip())
        except Exception:
            continue
        items = data if isinstance(data, list) else data.get("@graph", [data])
        for d in items:
            if isinstance(d, dict) and d.get("@type") == "Product":
                products.append(d)
    # La página trae también productos relacionados: usar el que coincide con el título.
    cands = [d for d in products if og_title and norm(d.get("name")) and norm(d.get("name")) in norm(og_title)]
    main_p = max(cands, key=lambda d: len(norm(d.get("name")))) if cands else None
    if main_p is None and products and not og_title:
        main_p = products[0]
    name = price = img = None
    stock = True
    for d in ([main_p] if main_p else []):
                name = d.get("name") or name
                im = d.get("image")
                if isinstance(im, list):
                    im = im[0] if im else None
                if isinstance(im, dict):
                    im = im.get("url")
                img = im or img
                offers = d.get("offers") or {}
                if isinstance(offers, list):
                    offers = offers[0] if offers else {}
                p = offers.get("price") or offers.get("lowPrice")
                if p:
                    price = float(p)
                av = str(offers.get("availability", ""))
                if av and "InStock" not in av:
                    stock = False
    if not name:
        return None  # sin datos fiables del producto principal
    if not img:
        m = re.search(r'<meta property="og:image(?::secure_url)?" content="([^"]+)"', page)
        img = m.group(1) if m else None
    if price is None:
        m = re.search(r'<meta property="(?:product:price:amount|tiendanube:price)" content="([\d.,]+)"', page)
        if m:
            price = float(m.group(1).replace(",", ""))
    if not name or not price:
        return None
    name = re.sub(r"\s*\*+\s*$", "", html.unescape(name).strip())
    if any(x in name.lower() for x in EXCLUIR):
        return None
    if img and img.startswith("//"):
        img = "https:" + img
    slug = url.rstrip("/").rsplit("/", 1)[-1]
    return {
        "id": slug,
        "name": name,
        "brand": brand_of(name),
        "gender": gender_of(name),
        "price": int(round(price)) + GANANCIA + ENVIO,
        "img": img or "",
        "stock": stock,
    }


def main():
    urls = product_urls()
    print(f"{len(urls)} productos en el sitemap")
    with ThreadPoolExecutor(max_workers=6) as ex:
        rows = [r for r in ex.map(parse, urls) if r]
    rows = [r for r in rows if r["stock"]]
    seen, uniq = set(), []
    for r in rows:
        k = (r["name"].lower(), r["price"])
        if k not in seen:
            seen.add(k)
            uniq.append(r)
    rows = uniq
    print(f"{len(rows)} productos publicados (con stock, sin réplicas)")
    if len(rows) < 20:
        sys.exit("Muy pocos productos: no se sobrescribe el catálogo")
    with open("products.json", "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, separators=(",", ":"))


if __name__ == "__main__":
    main()
