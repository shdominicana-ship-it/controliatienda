import base64,io,json,re,sys
from pathlib import Path
from PIL import Image
source,main,demo=map(Path,sys.argv[1:])
photos=json.loads((source/"qy-pdf-photos-only.json").read_text())
assert len(photos)==52 and all(re.fullmatch(r"SHD-QY-\d{3}",k) for k in photos)
def read(p):return p.read_text(encoding="utf-8")
def write(p,s):p.write_text(s,encoding="utf-8")
def dump(p,x):write(p,json.dumps(x,ensure_ascii=False,indent=2)+"\n")
for sku,data in photos.items():
    raw=base64.b64decode(data,validate=True)
    with Image.open(io.BytesIO(raw)) as im:
        im.load()
        assert im.format=="JPEG" and min(im.size)>0
    for root in (main,demo/"docs"):
        target=root/"images"/"products"/(sku+".jpg")
        assert not target.exists()
        target.write_bytes(raw)
for root,prefix in ((main,"/images/products/"),(demo/"docs","./images/products/")):
    path=root/"index.html";s=read(path);a=s.index("const qyvixCatalog2026=")+len("const qyvixCatalog2026=");b=s.index(";\nconst defaults=",a)
    items=json.loads(s[a:b])
    for p in items:
        if p["sku"] in photos:
            assert not p["image"]
            p["image"]=prefix+p["sku"]+".jpg"
    assert len(items)==102 and all(p["image"] and "proPrice" not in p for p in items)
    write(path,s[:a]+json.dumps(items,ensure_ascii=False,separators=(",",":"))+s[b:])
for name in ("seed.json","catalog-qyvix-2026-public.json"):
    path=main/name;doc=json.loads(read(path));items=doc["nexora-products-v2"] if isinstance(doc,dict) else doc
    for p in items:
        if p["sku"] in photos:
            assert not p["image"]
            p["image"]="/images/products/"+p["sku"]+".jpg"
    assert all(p["image"] for p in items)
    dump(path,doc)
path=main/"catalog-qyvix-2026-source-report.json";report=json.loads(read(path))
for r in report:
    if r["sku"] in photos:
        r["original_status"]=r["status"];r["status"]="pdf-photo-fallback";r["image"]="/images/products/"+r["sku"]+".jpg"
dump(path,report)
path=main/"test_commercial_catalog.py";s=read(path).replace('            if not p["image"]:\n                assert p["brand"]=="Qyvix";continue\n','')
write(path,s)
path=main/"scripts/test-production-runtime.sh";s=read(path).replace('    if p["image"]:assert req(p["image"]).startswith','    assert p["image"] and req(p["image"]).startswith');write(path,s)
assert len(list((main/"images"/"products").glob("SHD-QY-*.jpg")))==102
assert len(list((demo/"docs"/"images"/"products").glob("SHD-QY-*.jpg")))==102
print("PASS: 102 QYVIX photographs, 50 website + 52 exact PDF fallback, no Dealer prices")
