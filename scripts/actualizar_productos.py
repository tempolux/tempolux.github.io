"""Lee la tienda del proveedor y genera products.json para el catálogo Tempolux.

Precio de venta = precio del proveedor + ganancia + ENVIO.
Ganancia: GANANCIA_BAJA si el costo es menor a COSTO_BAJO; si no, GANANCIA.
Solo se guarda el precio de venta (el costo no queda público).
"""
import json, os, re, html, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

BASE = "https://currencolombiaemprende.mitiendanube.com"
GANANCIA = 30000
GANANCIA_BAJA = 15000  # relojería barata
COSTO_BAJO = 40000
COSTO_MINIMO = 5000  # costos menores son errores de carga del proveedor
ENVIO = 11000
# Categoría de cada producto (el primero que coincida). Sin coincidencia: Relojes,
# porque la mayoría de relojes del proveedor se llaman solo por marca y referencia.
CATEGORIAS = [
    ("Relojeras y estuches", ["relojera", "estuche"]),
    ("Combos y kits", ["combo", "kit"]),
    ("Relojes", ["reloj", "relloj", "smartwatch", "smart watch"]),
    ("Audífonos", ["audifono", "audífono", "airpods", "auricular", "earbuds", "diadema", "manos libres"]),
    ("Parlantes", ["parlante", "bocina", "speaker"]),
    ("Power bank y cargadores", ["power bank", "powerbank", "cargador"]),
    ("Billeteras", ["billetera", "billetra", "monedero"]),
    ("Maletines y bolsos", ["maletín", "maletin", "bolso", "morral", "mochila", "canguro"]),
    ("Consolas", ["consola", "videojuego"]),
    ("Cámaras", ["cámara", "camara"]),
    ("Cuidado personal", ["cepillo", "secador", "plancha", "afeitar", "patillera"]),
    ("Gafas", ["gafas"]),
]
# El proveedor declara que es una imitación: nunca se publica.
IMITACION_DECLARADA = [r"calidad\s*aaa", r"(?<![a-z0-9])aaa(?![a-z0-9])", r"(?<![0-9])1\s*:\s*1(?![0-9])", r"r[eé]plica"]
# Marcas de terceros: precio mínimo de costo (COP) compatible con una pieza auténtica.
# Es un umbral conservador, muy por debajo del precio de lista oficial.
# Por debajo: imitación (no se publica). Por encima: requiere verificación y solo
# se publica si su id está en verificados.json.
MARCAS_TERCEROS = {
    "rolex": 12000000, "patek": 30000000, "audemars": 30000000, "hublot": 10000000,
    "cartier": 5000000, "omega": 6000000, "bvlgari": 5000000, "chanel": 6000000,
    "tag heuer": 2500000, "longines": 1800000, "tissot": 600000, "gucci": 1000000,
    "versace": 700000, "armani": 300000,
    # Electrónica y otros productos.
    "apple": 400000, "airpods": 500000, "iphone": 1500000, "jbl": 150000,
    "bose": 500000, "beats": 400000, "sony": 150000, "samsung": 150000,
    "playstation": 1500000, "nintendo": 800000, "xbox": 1000000, "gopro": 800000,
}
# Lista combinada (la usa también scripts/auditar_catalogo.py).
EXCLUIR = ["calidad aaa", "aaa", "1:1", "replica", "réplica"] + list(MARCAS_TERCEROS)
MARCAS = ["Fossil", "Tommy Hilfiger", "Michael Kors", "Invicta", "Diesel", "Guess", "Edifice", "Nautica", "Kardoo", "Mini Focus", "Mark Fairwhale", "Seiko", "Swatch", "Orient", "Reward", "Onola", "Caterpillar", "T5", "Curren", "Q&Q", "Casio", "Scottie", "Sanda", "Sinobi", "Naviforce", "Mingrui", "Joefox", "Aimeke", "Kosmo", "G-Force", "Emmguel", "Luxur", "Skmei", "Poedagar", "Benyar", "Megir", "Lige", "Smael"]
UA = {"User-Agent": "Mozilla/5.0 (compatible; TempoluxCatalog/1.0)"}


def _word(term, text):
    return re.search(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])", text) is not None


def verificados():
    try:
        with open("verificados.json", encoding="utf-8") as f:
            return set(json.load(f).get("ids", []))
    except Exception:
        return set()


VERIFICADOS = verificados()


def corregidos():
    try:
        with open("precios_corregidos.json", encoding="utf-8") as f:
            return {k: int(v) for k, v in json.load(f).get("costos", {}).items() if int(v) >= COSTO_MINIMO}
    except Exception:
        return {}


CORREGIDOS = corregidos()


def clasificar(name, cost):
    """Devuelve (publicar, motivo) para los filtros de imitación y marca."""
    low = name.lower()
    if any(re.search(rx, low) for rx in IMITACION_DECLARADA):
        return False, "imitacion_declarada"
    marcas = [m for m in MARCAS_TERCEROS if _word(m, low)]
    if not marcas:
        return True, ""
    minimo = max(MARCAS_TERCEROS[m] for m in marcas)
    if cost < minimo:
        return False, "precio_incompatible_con_autentico"
    return False, "requiere_verificacion"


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
    import unicodedata
    low = "".join(c for c in unicodedata.normalize("NFD", name.lower()) if unicodedata.category(c) != "Mn")
    for b in MARCAS:
        if b.lower() in low or b.lower().replace("&", "") in low.replace("&", ""):
            return b
    return "Otras marcas"


def tipo_of(name):
    low = name.lower()
    if re.match(r"\W*como\b", low):  # el proveedor escribe "Como" por "Combo"
        return "Combos y kits"
    for tipo, palabras in CATEGORIAS:
        if any(_word(w, low) or (len(w) > 6 and w in low) for w in palabras):
            return tipo
    return "Relojes"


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


def gallery(page):
    out = []
    for u in re.findall(r'<a href="([^"]+)" data-fancybox="product-gallery"', page):
        u = html.unescape(u)
        if u.startswith("//"):
            u = "https:" + u
        u = u.replace("http://", "https://")
        if u not in out:
            out.append(u)
    return out[:12]


def description(page, pid):
    i = page.find('data-store="product-description-%s"' % pid)
    if i < 0:
        return ""
    j = page.find('class="user-content', i)
    if j < 0 or j - i > 3000:
        return ""
    j = page.rfind("<div", 0, j)
    depth, k = 0, j
    for m in re.finditer(r"<(/?)div\b[^>]*>", page[j:]):
        depth += -1 if m.group(1) else 1
        if depth == 0:
            k = j + m.end()
            break
    raw = page[j:k]
    raw = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</h\d>", "\n", raw)
    raw = re.sub(r"(?i)<li[^>]*>", "• ", raw)
    raw = re.sub(r"<[^>]+>", "", raw)
    raw = html.unescape(raw).replace("\xa0", " ")
    lines = []
    for ln in raw.split("\n"):
        ln = re.sub(r"[ \t]+", " ", ln).strip()
        low = ln.lower()
        # Fuera: precios y datos de contacto del proveedor.
        if "$" in ln or re.search(r"\d{7,}", ln) or any(w in low for w in ["whatsapp", "currencolombia", "curren colombia", "@", "http", "mayor", "precio"]):
            continue
        if ln or (lines and lines[-1]):
            lines.append(ln)
    return "\n".join(lines).strip()[:1800]


def omitido(url, motivo, name="", extra=None):
    d = {"id": url.rstrip("/").rsplit("/", 1)[-1], "name": name, "motivo": motivo}
    d.update(extra or {})
    return {"_omitido": d}


def parse(url):
    page = get(url)
    if not page:
        return omitido(url, "no_se_pudo_leer")
    m = re.search(r'<meta property="og:title" content="([^"]+)"', page)
    if not m:
        return omitido(url, "sin_titulo")
    name = re.sub(r"\s*\*+\s*$", "", html.unescape(html.unescape(m.group(1))).strip())
    m = re.search(r'<meta property="og:image:secure_url" content="([^"]+)"', page) or \
        re.search(r'<meta property="og:image" content="([^"]+)"', page)
    img = m.group(1) if m else ""
    if img.startswith("//"):
        img = "https:" + img
    img = img.replace("http://", "https://")
    # El primer data-variants de la página es el producto principal.
    m = re.search(r'data-variants="([^"]+)"', page)
    if not m:
        return omitido(url, "sin_variantes", name)
    pid = re.search(r'product_id&quot;:(\d+)', m.group(1))
    pid = pid.group(1) if pid else ""
    try:
        variants = json.loads(html.unescape(m.group(1)))
    except Exception:
        return omitido(url, "variantes_ilegibles", name)
    avail = [v for v in variants if v.get("available") and v.get("price_number")]
    if not avail:
        return omitido(url, "sin_stock", name)
    price = min(float(v["price_number"]) for v in avail)
    if price < COSTO_MINIMO:
        slug_ = url.rstrip("/").rsplit("/", 1)[-1]
        if slug_ in CORREGIDOS:
            print(f"PRECIO_CORREGIDO {url} proveedor={price} usado={CORREGIDOS[slug_]}")
            price = float(CORREGIDOS[slug_])
        else:
            print(f"PRECIO_SOSPECHOSO {url} costo={price}")
            return omitido(url, "precio_sospechoso", name, {"costo": price})  # precio mal cargado en el proveedor; no se publica a pérdida
    colors, seen_c = [], set()
    for v in variants:
        c = (v.get("option0") or "").strip()
        if not c or c.lower() in seen_c:
            continue
        seen_c.add(c.lower())
        vi = v.get("image_url") or ""
        if vi.startswith("//"):
            vi = "https:" + vi
        colors.append({"c": c[:1].upper() + c[1:], "img": vi.replace("http://", "https://"), "ok": bool(v.get("available"))})
    slug = url.rstrip("/").rsplit("/", 1)[-1]
    ok, motivo = clasificar(name, price)
    if not ok and not (motivo == "requiere_verificacion" and slug in VERIFICADOS):
        return {"_excluido": {"id": slug, "name": name, "motivo": motivo, "costo": int(price)}}
    return {
        "id": slug,
        "name": name,
        "brand": brand_of(name),
        "gender": gender_of(name),
        "tipo": tipo_of(name),
        "price": int(round(price)) + (GANANCIA_BAJA if price < COSTO_BAJO else GANANCIA) + ENVIO,
        "img": img,
        "stock": True,
        "_imgs": gallery(page) or ([img] if img else []),
        "_desc": description(page, pid),
        "_colors": colors,
    }


DIAS_NUEVO = 10


def marcar_nuevos(rows):
    """Registra en vistos.json la fecha en que aparece cada reloj; los que
    aparecieron en los últimos DIAS_NUEVO días llevan "nuevo": fecha."""
    import datetime
    hoy = datetime.date.today()
    try:
        with open("vistos.json", encoding="utf-8") as f:
            vistos = json.load(f)
    except Exception:
        vistos = None
    base = vistos is None
    vistos = vistos or {}
    for r in rows:
        if r["id"] not in vistos:
            vistos[r["id"]] = "base" if base else hoy.isoformat()
        f = vistos[r["id"]]
        if f != "base":
            try:
                d = datetime.date.fromisoformat(f)
                if (hoy - d).days <= DIAS_NUEVO:
                    r["nuevo"] = f
            except ValueError:
                pass
    with open("vistos.json", "w", encoding="utf-8") as fh:
        json.dump(vistos, fh, ensure_ascii=False, indent=0, sort_keys=True)
    print(f"NUEVOS {sum(1 for r in rows if r.get('nuevo'))}")


def paginas_producto(rows):
    """Una página pequeña por reloj (p/<id>.html) con la foto como vista previa
    para WhatsApp; abre la ficha del reloj en el catálogo."""
    os.makedirs("p", exist_ok=True)
    keep = set()
    for r in rows:
        e = lambda t: html.escape(str(t), quote=True)
        img = re.sub(r"-(1024-1024|480-0)\.", "-640-0.", r["img"] or "")
        dest = "../#p-" + r["id"]
        precio = "$" + format(r["price"], ",").replace(",", ".")
        doc = ('<!DOCTYPE html><html lang="es"><head><meta charset="utf-8">'
               '<meta name="viewport" content="width=device-width,initial-scale=1">'
               f'<title>{e(r["name"])} · Tempo Lux</title>'
               f'<meta property="og:title" content="{e(r["name"])} · {e(precio)}">'
               '<meta property="og:description" content="Tempo Lux · Envío gratis en Bogotá y Soacha">'
               f'<meta property="og:image" content="{e(img)}">'
               '<meta property="og:type" content="product">'
               f'<meta http-equiv="refresh" content="0;url={e(dest)}">'
               f'<link rel="canonical" href="{e(dest)}"></head><body>'
               f'<a href="{e(dest)}">{e(r["name"])}</a>'
               f'<script>location.replace({json.dumps(dest)})</script></body></html>')
        fn = r["id"] + ".html"
        keep.add(fn)
        with open(os.path.join("p", fn), "w", encoding="utf-8") as f:
            f.write(doc)
    for old in os.listdir("p"):
        if old not in keep:
            os.remove(os.path.join("p", old))


def main():
    urls = product_urls()
    print(f"{len(urls)} productos en el sitemap")
    with ThreadPoolExecutor(max_workers=6) as ex:
        rows = [r for r in ex.map(parse, urls) if r]
    omit = [r["_omitido"] for r in rows if "_omitido" in r]
    rows = [r for r in rows if "_omitido" not in r]
    for o in sorted(omit, key=lambda o: (o["motivo"], o["name"])):
        print("OMITIDO " + json.dumps(o, ensure_ascii=False))
    res_o = {}
    for o in omit:
        res_o[o["motivo"]] = res_o.get(o["motivo"], 0) + 1
    print("OMITIDOS_RESUMEN " + json.dumps(res_o, ensure_ascii=False))
    excl = [r["_excluido"] for r in rows if "_excluido" in r]
    rows = [r for r in rows if "_excluido" not in r and r["stock"]]
    for e in sorted(excl, key=lambda e: (e["motivo"], e["name"])):
        print("EXCLUIDO " + json.dumps(e, ensure_ascii=False))
    resumen = {}
    for e in excl:
        resumen[e["motivo"]] = resumen.get(e["motivo"], 0) + 1
    print("EXCLUIDOS_RESUMEN " + json.dumps(resumen, ensure_ascii=False))
    seen, uniq = set(), []
    for r in rows:
        k = (r["name"].lower(), r["price"])
        if k not in seen:
            seen.add(k)
            uniq.append(r)
        else:
            print("DUPLICADO " + json.dumps({"id": r["id"], "name": r["name"], "price": r["price"]}, ensure_ascii=False))
    rows = uniq
    print(f"{len(rows)} productos publicados (con stock, sin réplicas)")
    tipos = {}
    for r in rows:
        tipos[r["tipo"]] = tipos.get(r["tipo"], 0) + 1
    print("CATEGORIAS " + json.dumps(tipos, ensure_ascii=False))
    if len(rows) < 20:
        sys.exit("Muy pocos productos: no se sobrescribe el catálogo")
    os.makedirs("detalles", exist_ok=True)
    keep = set()
    for r in rows:
        det = {"imgs": r.pop("_imgs"), "desc": r.pop("_desc"), "colors": r.pop("_colors")}
        r["n"] = len(det["imgs"])
        r["c"] = sum(1 for c in det["colors"] if c["ok"])
        fn = os.path.join("detalles", r["id"] + ".json")
        keep.add(os.path.basename(fn))
        with open(fn, "w", encoding="utf-8") as f:
            json.dump(det, f, ensure_ascii=False, separators=(",", ":"))
    for old in os.listdir("detalles"):
        if old not in keep:
            os.remove(os.path.join("detalles", old))
    marcar_nuevos(rows)
    paginas_producto(rows)
    for r in rows:
        r.pop("stock", None)
    with open("products.json", "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, separators=(",", ":"))


if __name__ == "__main__":
    main()
