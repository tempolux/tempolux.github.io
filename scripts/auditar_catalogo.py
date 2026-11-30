"""Auditoria de solo lectura; genera informe local, no publica productos."""
import json, html, re, csv
from pathlib import Path
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import unquote
import actualizar_productos as sync

ROOT = Path(__file__).resolve().parents[1]

def inspect(url):
    slug = unquote(url.rstrip("/").rsplit("/", 1)[-1])
    row = dict(id=slug, url=url, name="", price=None, status="error")
    try:
        page = sync.get(url)
        title = re.search(r'<meta property="og:title" content="([^"]+)"', page)
        if not title:
            return row
        row["name"] = re.sub(r"\s*\*+\s*$", "", html.unescape(html.unescape(title.group(1))).strip())
        if any(x in row["name"].lower() for x in sync.EXCLUIR):
            row["status"] = "excluido"
            return row
        m = re.search(r'data-variants="([^"]+)"', page)
        variants = json.loads(html.unescape(m.group(1))) if m else None
        if not isinstance(variants, list) or not variants:
            return row
        available = [v for v in variants if v.get("available")]
        if not available:
            if all("available" in v for v in variants):
                row["status"] = "agotado"
            return row
        prices = [float(v["price_number"]) for v in available if v.get("price_number")]
        if not prices:
            return row
        row.update(status="disponible", price=int(round(min(prices))) + sync.GANANCIA + sync.ENVIO)
    except Exception as e:
        row["error"] = str(e)
    return row

def main():
    current = json.loads((ROOT / "products.json").read_text(encoding="utf-8"))
    indexed = {unquote(p["id"]): p for p in current}
    urls = sync.product_urls()
    if not urls:
        raise SystemExit("Sitemap inaccesible o vacio; auditoria no concluyente")
    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = list(pool.map(inspect, urls))
    seen = set()
    for row in rows:
        p = indexed.get(row["id"])
        row["publicado"] = p is not None
        row["precio_actual"] = p.get("price") if p else None
        if row["status"] != "disponible":
            continue
        key = (row["name"].lower(), row["price"])
        if key in seen:
            row["status"] = "duplicado_segun_regla"
        else:
            seen.add(key)
            row["status"] = ("precio_desactualizado" if p["price"] != row["price"] else "cargado") if p else "pendiente"
    ids = {r["id"] for r in rows}
    for slug, p in indexed.items():
        if slug not in ids:
            rows.append(dict(id=slug, name=p["name"], status="no_en_sitemap", publicado=True, precio_actual=p["price"]))
    counts = {}
    for r in rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    summary = dict(fecha=datetime.now(timezone.utc).isoformat(), publicados=len(current), urls_proveedor=len(urls), estados=counts, errores=counts.get("error",0), advertencia="Pendientes observados; errores y sitemap parcial pueden afectar el total")
    out = ROOT / "auditoria"
    out.mkdir(exist_ok=True)
    (out / "informe.json").write_text(json.dumps(dict(resumen=summary, productos=rows), ensure_ascii=False, indent=2), encoding="utf-8")
    with (out / "informe.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["id","name","url","status","publicado","precio_actual","price","error"], extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps(summary, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
