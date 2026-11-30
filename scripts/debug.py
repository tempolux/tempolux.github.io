import re, urllib.request
UA = {"User-Agent": "Mozilla/5.0 (compatible; TempoluxCatalog/1.0)"}
def get(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30).read().decode("utf-8", "replace")
B = "https://currencolombiaemprende.mitiendanube.com"
p = get(B + "/productos/reloj-curren-8442/")
print("LEN", len(p))
for m in re.findall(r'<meta property="og:[^>]+>', p)[:12]:
    print("META", m[:200])
for b in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', p, re.S)[:4]:
    print("LD", re.sub(r"\s+", " ", b)[:700])
i = p.find("data-variants")
print("VARIANTS", p[i:i+900] if i >= 0 else "none")
for u in [B + "/productos/?page=2", B + "/productos/page/2/", B + "/marcas/?page=2"]:
    try:
        l = get(u)
        print("LIST", u, len(l), l.count("js-item-product"), l.count("data-variants"))
    except Exception as e:
        print("LIST", u, "ERR", e)
l = get(B + "/productos/")
i = l.find("js-item-product")
print("ITEM", re.sub(r"\s+", " ", l[i:i+3000]))
print("PAGES", sorted(set(re.findall(r'href="([^"]*page[=/]\d+[^"]*)"', l)))[:15])
