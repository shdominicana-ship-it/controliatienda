"""Collect TechnOgar product references and local JPEGs without changing the PDF prices."""
import json,re,unicodedata,urllib.request,urllib.parse,io,sys,concurrent.futures
from pathlib import Path
from PIL import Image,ImageOps
from bs4 import BeautifulSoup
ROOT=Path(__file__).resolve().parents[1]
rows=json.loads((ROOT/"catalog-qyvix-2026-public-source.json").read_text())
OUT=ROOT/"qyvix-audit";OUT.mkdir(exist_ok=True)
photos=OUT/"images";photos.mkdir(exist_ok=True)
host="technogar-rd.com"
def read(url,maxsize=15_000_000):
    u=urllib.parse.urlsplit(url)
    if u.scheme!="https" or u.hostname not in (host,"www."+host):raise ValueError("Fuente fuera de TechnOgar")
    with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0 (compatible; ControliaCatalogAudit/1.0)"}),timeout=20) as r:
        final=urllib.parse.urlsplit(r.geturl())
        if final.scheme!="https" or final.hostname not in (host,"www."+host):raise ValueError("Redirección fuera de TechnOgar")
        raw=r.read(maxsize+1)
    if len(raw)>maxsize:raise ValueError("Archivo excesivo")
    return raw
def norm(s):
    return " ".join(re.findall(r"[a-z0-9]+",unicodedata.normalize("NFKD",s).encode("ascii","ignore").decode().lower()))
pages={}
try:
    soup=BeautifulSoup(read("https://technogar-rd.com/"),"html.parser")
    for a in soup.select("a[href]"):
        url=urllib.parse.urljoin("https://technogar-rd.com/",a["href"])
        if "/product/" in urllib.parse.urlsplit(url).path:
            title=a.get_text(" ",strip=True)
            if title:pages.setdefault(norm(title),url)
except Exception as e:print("Homepage error",e)
api={}
try:
    for page in range(1,8):
        products=json.loads(read(f"https://technogar-rd.com/wp-json/wc/store/v1/products?per_page=100&page={page}"))
        if not isinstance(products,list) or not products:break
        for p in products:
            name=BeautifulSoup(p["name"],"html.parser").get_text()
            api[norm(name)]=p
            pages.setdefault(norm(name),p.get("permalink",""))
        if len(products)<100:break
except Exception as e:print("API error",e)
print("Found",len(pages),"public product links and",len(api),"API products")
def audit(row):
    p=row["product"].copy();title=row["sourceTitle"]
    result={"sku":p["sku"],"title":title,"status":"unmatched","source":"","image":""}
    if not title:return p,result
    key=norm(title);url=pages.get(key)
    if not url:return p,result
    result["source"]=url;p["datasheet"]=url;result["status"]="source-linked"
    try:
        soup=BeautifulSoup(read(url),"html.parser")
        header=soup.select_one("h1.product_title") or soup.select_one("h1")
        if not header or norm(header.get_text(" ",strip=True))!=key:raise ValueError("Título no coincide")
        # Never copy long supplier prose or offers; preserve PDF descriptions and pricing.
        candidate=""
        if not row["requiresExactPhoto"]:
            a=api.get(key,{})
            if a.get("images"):candidate=a["images"][0].get("src","")
            if not candidate:
                meta=soup.select_one('meta[property="og:image"]')
                candidate=meta.get("content","") if meta else ""
        else:
            # Exact variants only, matching every declared attribute.
            opts=p.get("variant_options",{})
            form=soup.select_one("form.variations_form[data-product_variations]")
            variants=json.loads(form.get("data-product_variations","[]")) if form else []
            def match(v):
                if not opts:return False
                attrs=v.get("attributes",{})
                if len(attrs)!=len(opts):return False
                for k,val in opts.items():
                    keys={"botones":["botones","boton","gang"],"color":["color"],"canales":["canal","gang"],"diseno":["diseno"],"kit":["kit"]}.get(norm(k),[norm(k)])
                    found=[str(x) for a,x in attrs.items() if any(t in norm(a) for t in keys)]
                    if len(found)!=1:return False
                    n=norm(found[0]);expected=norm(val)
                    if not n or not (n==expected or (expected.isdigit() and re.match(r"^"+expected+r"(?: |$)",n))):return False
                return True
            matches=[v for v in variants if match(v)] if isinstance(variants,list) else []
            if len(matches)==1:candidate=matches[0].get("image",{}).get("src","")
        if not candidate:
            result["status"]="variant-or-kit-needs-review"
            return p,result
        with Image.open(io.BytesIO(read(candidate))) as im:
            im.load()
            if min(im.size)<100:raise ValueError("Resolución insuficiente")
            im=ImageOps.exif_transpose(im).convert("RGBA");im.thumbnail((1200,1200))
            bg=Image.new("RGBA",im.size,"white");bg.alpha_composite(im)
            path=photos/(p["sku"]+".jpg");bg.convert("RGB").save(path,quality=88,optimize=True)
        p["image"]="/images/products/"+path.name
        result.update(status="photo-downloaded",image=candidate)
    except Exception as e:result["error"]=str(e)
    return p,result
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
    result=list(pool.map(audit,rows))
products=[r[0] for r in result];report=[r[1] for r in result]
assert len(products)==102 and sum(p["stock"]==0 for p in products)==15
(OUT/"products.json").write_text(json.dumps(products,ensure_ascii=False,indent=2))
(OUT/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
for r in report:print(r["sku"],r["status"],r["source"],r.get("error",""))
print("Photo downloads:",sum(r["status"]=="photo-downloaded" for r in report),"/102")
