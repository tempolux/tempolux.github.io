import re, urllib.request
UA = {"User-Agent": "Mozilla/5.0 (compatible; TempoluxCatalog/1.0)"}
def get(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30).read().decode("utf-8", "replace")
p = get("https://currencolombiaemprende.mitiendanube.com/productos/reloj-curren-8442/")
def ctx(marker, n=1200, k=3):
    i = 0
    for _ in range(k):
        i = p.find(marker, i)
        if i < 0:
            print("NONE", marker); return
        print("CTX", marker, "@", i, re.sub(r"\s+", " ", p[i:i+n]))
        i += len(marker)
ctx('data-store="product-image', 900, 2)
ctx('js-product-slide', 700, 2)
ctx('product-description', 1500, 2)
ctx('user-content', 1500, 2)
ctx('"images"', 600, 2)
ctx('image_url', 400, 2)
pid = re.search(r'data-variants="\[\{&quot;product_id&quot;:(\d+)', p).group(1)
print("PID", pid)
imgs = re.findall(r'(?:https?:)?//[a-z0-9.-]*mitiendanube\.com/stores/[^"\s,]+?products/[^"\s,]+?-(?:480|640|1024)-0\.(?:webp|jpg|jpeg|png)', p)
seen = []
for u in imgs:
    if u not in seen: seen.append(u)
print("IMGCOUNT", len(seen))
for u in seen[:12]:
    print("IMG", u, "pos", p.find(u))
print("RELATED_POS", p.find("related"), p.find("js-related"), p.find("product-related"))
