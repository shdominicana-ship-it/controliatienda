"""Check real catalog images and create local JPEG copies for review; never replace catalog data."""
import concurrent.futures, io, json, re, sys
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from PIL import Image, ImageOps

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"photo-audit"
PHOTOS=OUT/"images"/"products"
PHOTOS.mkdir(parents=True,exist_ok=True)
ALLOWED={"kb.shelly.cloud","www.shelly.com","us.shelly.com","shellyspain.com","www.shellyspain.com","theiotpro.com","www.theiotpro.com"}
MAX=12*1024*1024
Image.MAX_IMAGE_PIXELS=30_000_000
def audit(p):
    sku=p["sku"]
    row={"sku":sku,"name":p["name"],"source":p.get("image",""),"status":"failed"}
    try:
        if not re.fullmatch(r"SHD-SH-\d{3}",sku):raise ValueError("SKU no admitido")
        u=urlsplit(row["source"])
        if u.scheme!="https" or u.hostname not in ALLOWED or u.username or u.password:raise ValueError("Fuente no admitida")
        req=Request(row["source"],headers={"User-Agent":"Mozilla/5.0 (compatible; ControliaCatalogAudit/1.0)","Accept":"image/*"})
        with urlopen(req,timeout=18) as r:
            final=urlsplit(r.geturl())
            if final.scheme!="https" or final.hostname not in ALLOWED:raise ValueError("Redirección fuera de fuentes permitidas")
            row["http_status"]=r.status
            raw=r.read(MAX+1)
        if len(raw)>MAX:raise ValueError("Archivo demasiado grande")
        with Image.open(io.BytesIO(raw)) as im:
            im.load()
            row["original_size"]=list(im.size)
            if min(im.size)<100:raise ValueError("Imagen demasiado pequeña")
            im=ImageOps.exif_transpose(im).convert("RGBA")
            im.thumbnail((1200,1200),Image.Resampling.LANCZOS)
            background=Image.new("RGBA",im.size,"white")
            background.alpha_composite(im)
            dest=PHOTOS/(sku+".jpg")
            background.convert("RGB").save(dest,quality=88,optimize=True)
        row.update(status="ok",file=str(dest.relative_to(OUT)),bytes=dest.stat().st_size)
    except Exception as e:row["error"]=str(e)
    return row
products=json.loads((ROOT/"seed.json").read_text(encoding="utf-8"))["nexora-products-v2"]
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
    rows=list(pool.map(audit,products))
(OUT/"report.json").write_text(json.dumps(rows,indent=2,ensure_ascii=False),encoding="utf-8")
ok=sum(r["status"]=="ok" for r in rows)
print(f"Fotografías decodificadas: {ok}/{len(rows)}")
for r in rows:print(r["status"],r["sku"],r["name"],r.get("error",""))
sys.exit(0 if ok==len(rows) else 1)
