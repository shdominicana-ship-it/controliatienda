"""Improve exact QYVIX photos, preferring TechnOgar originals.
Never use generative reconstruction, replace uncertain models or expose dealer data.
"""
import base64,concurrent.futures, functools, hashlib, io,json,re,sys,unicodedata,urllib.request,urllib.parse
from collections import Counter
from pathlib import Path
from PIL import Image,ImageOps,ImageFilter,ImageChops,ImageStat
from bs4 import BeautifulSoup
ROOT=Path(__file__).resolve().parents[1]
main,demo=map(Path,sys.argv[1:])
out=ROOT/"quality-audit";out.mkdir(exist_ok=True)
catalog=json.loads((main/"catalog-qyvix-2026-public.json").read_text())
sources={x["sku"]:x for x in json.loads((main/"catalog-qyvix-2026-source-report.json").read_text())}
refdata=json.loads((ROOT/"qy-variant-pdf-reference.json").read_text())
assert len(catalog)==102 and len(sources)==102
HOST="technogar-rd.com"
def safe(url):
    u=urllib.parse.urlsplit(url)
    return u.scheme=="https" and u.hostname in (HOST,"www."+HOST) and not u.username and not u.password
@functools.lru_cache(maxsize=350)
def read(url,limit=18_000_000):
    if not safe(url):raise ValueError("Outside supplier")
    with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0 (compatible; ControliaCatalogPhotoReview/1.0)","Accept":"*/*"}),timeout=15) as r:
        if not safe(r.geturl()):raise ValueError("Outside supplier redirect")
        b=r.read(limit+1)
    if len(b)>limit:raise ValueError("Too large")
    return b
def decode(b):
    with Image.open(io.BytesIO(b)) as im:
        if im.width*im.height>45_000_000:raise ValueError("Too many pixels")
        im.load();im=ImageOps.exif_transpose(im).convert("RGBA")
        bg=Image.new("RGBA",im.size,"white");bg.alpha_composite(im)
        return bg.convert("RGB")
def norm(s):
    return " ".join(re.findall(r"[a-z0-9]+",unicodedata.normalize("NFKD",str(s)).encode("ascii","ignore").decode().lower()))
def base_url(url):
    u=urllib.parse.urlsplit(url)
    path=re.sub(r"(?:-\d{2,5}x\d{2,5}|-scaled)(?=\.[^.\/]+$)","",u.path)
    return urllib.parse.urlunsplit((u.scheme,u.netloc,path,"",""))
def crop_white(im):
    # Remove only exterior near-white margins; retain every colored mark, text and logo.
    mask=ImageChops.difference(im,Image.new("RGB",im.size,"white")).convert("L").point(lambda v:255 if v>16 else 0)
    bbox=mask.getbbox()
    if not bbox:return im
    x0,y0,x1,y1=bbox;pad=max(3,int(max(x1-x0,y1-y0)*.025))
    if (x1-x0)*(y1-y0)<im.width*im.height*.025:return im
    return im.crop((max(0,x0-pad),max(0,y0-pad),min(im.width,x1+pad),min(im.height,y1+pad)))
def compare(a,b):
    # Strict near-duplicate check on normalized image content, not a model classifier.
    def tile(x):
        x=crop_white(x);x.thumbnail((96,96),Image.Resampling.LANCZOS)
        if max(x.size)<96:
            ratio=96/max(x.size);x=x.resize((max(1,round(x.width*ratio)),max(1,round(x.height*ratio))),Image.Resampling.LANCZOS)
        c=Image.new("RGB",(100,100),"white");c.paste(x,((100-x.width)//2,(100-x.height)//2));return c
    a,b=tile(a),tile(b)
    err=sum(ImageStat.Stat(ImageChops.difference(a,b)).mean)/3
    def dh(x):
        v=list(x.convert("L").resize((9,8),Image.Resampling.LANCZOS).getdata())
        return [v[y*9+i]>v[y*9+i+1] for y in range(8) for i in range(8)]
    dist=sum(x!=y for x,y in zip(dh(a),dh(b)))
    return err,dist
def exact(a,b): 
    e,d=compare(a,b);return e<=10 and d<=7
def metric(im):
    return max(crop_white(im).size)
@functools.lru_cache(maxsize=75)
def page(url):
    if not url:return [],[]
    try:s=BeautifulSoup(read(url),"html.parser")
    except Exception:return [],[]
    # Only media from the actual product gallery and its variation form, never recommendations or ads.
    imgs=[]
    for i in s.select(".woocommerce-product-gallery img, .woocommerce-product-gallery a[href], .ct-product-gallery img, .ct-product-gallery a[href]"):
        for k in ("data-large_image","data-src","src","href"):
            v=i.get(k)
            if v:imgs.append(v)
        for k in ("srcset","data-srcset"):
            for v in i.get(k,"").split(","):
                if v.strip():imgs.append(v.strip().split()[0])
    meta=s.select_one('meta[property="og:image"]')
    if meta:imgs.append(meta.get("content",""))
    form=s.select_one("form.variations_form[data-product_variations]")
    try:variants=json.loads(form["data-product_variations"]) if form else []
    except Exception:variants=[]
    if not isinstance(variants,list):variants=[]
    for v in variants:
        for k in ("full_src","src"):
            if v.get("image",{}).get(k):imgs.append(v["image"][k])
    urls=[]
    for v in imgs:
        if safe(v) and "/wp-content/uploads/" in urllib.parse.urlsplit(v).path:
            v=base_url(v)
            if v not in urls:urls.append(v)
    return urls[:14],variants
def opt_match(p,v):
    opts=p.get("variant_options",{})
    if not opts:return False
    attrs=v.get("attributes",{})
    if not isinstance(attrs,dict) or not attrs:return False
    # Only explicit complete variation choices. Never accept wildcard attributes.
    aliases={"botones":("boton","botones","gang","tecla","cantidad"),"color":("color",),"canales":("canal","gang"),"diseno":("diseno","forma"),"kit":("kit","panel","opcion")}
    if len(attrs)!=len(opts):return False
    for k,val in opts.items():
        keys=aliases.get(norm(k),(norm(k),))
        matches=[norm(x) for a,x in attrs.items() if any(y in norm(a) for y in keys)]
        if len(matches)!=1 or not matches[0]:return False
        expected=norm(val);actual=matches[0]
        if expected.isdigit():
            if not re.fullmatch(expected+r"(?: (?:gang|boton|botones|canal|canales|tecla|teclas|polo|polos))?",actual):return False
        elif actual!=expected:return False
    return True
def get_image(url):
    if not url:return None
    try:return decode(read(url))
    except Exception:return None
duplicate_web=Counter(base_url(x["image"]) for x in sources.values() if safe(x.get("image","")))
# Read all 102 references before processing. The existing PDF photo is the trusted fallback for unresolved variants.
def reference(p,current):
    sku=p["sku"]
    return decode(base64.b64decode(refdata[sku],validate=True)) if sku in refdata else current
def improve(p):
    sku=p["sku"];s=sources[sku];path=main/"images"/"products"/(sku+".jpg")
    old=decode(path.read_bytes());ref=reference(p,old)
    old_source=s.get("image","");web=safe(old_source)
    shared=web and duplicate_web[base_url(old_source)]>1
    # A shared image across different variants cannot establish an exact model.
    chosen=ref if shared and sku in refdata else old
    selected="pdf-processed" if s["status"]=="pdf-photo-fallback" or (shared and sku in refdata) else "existing-web-processed"
    selected_url="";evidence="Conservative fallback; no new product detail inferred"
    original_url=base_url(old_source) if web else ""
    if web and not shared:
        for url in dict.fromkeys([original_url,old_source]):
            im=get_image(url)
            if im is not None and exact(old,im) and metric(im)>=metric(chosen):
                chosen=im;selected="supplier-original";selected_url=url;evidence="Same previously approved photograph, near-duplicate match"
    urls,variants=page(s.get("source",""))
    opts=p.get("variant_options",{})
    matches=[v for v in variants if opt_match(p,v)]
    # Use variation-specific image only when the attribute match is complete and image is unique.
    varurls=[]
    if len(matches)==1:
        v=matches[0];raw=v.get("image",{}).get("full_src") or v.get("image",{}).get("src","")
        if safe(raw):
            candidate=base_url(raw)
            used=sum(1 for x in variants if safe(x.get("image",{}).get("full_src") or x.get("image",{}).get("src","")) and base_url(x.get("image",{}).get("full_src") or x["image"]["src"])==candidate)
            if used==1:varurls=[candidate]
    if varurls:
        for url in varurls:
            im=get_image(url)
            # Exact option metadata is necessary; compare with reference to avoid differing models or kits.
            if im is not None and exact(ref,im) and metric(im)>metric(chosen):
                chosen=im;selected="supplier-variant-original";selected_url=url;evidence="Unique exact variation attributes and near-duplicate PDF reference"
    # Find the same actual picture in the supplier gallery. Require a strict near-duplicate match.
    # Never substitute merely similar looking hardware.
    if not selected.startswith("supplier") or metric(chosen)<900:
        for url in urls:
            im=get_image(url)
            if im is None or metric(im)<=metric(chosen):continue
            if exact(ref,im):
                chosen=im;selected="supplier-gallery-match";selected_url=url;evidence="Near-duplicate of exact reference photograph on linked supplier product page"
    native=chosen.size;content=crop_white(chosen);native_content=content.size
    # Keep whole object with comfortable padding. Lanczos, mild unsharp mask only.
    # Upscaling is labelled and does not imply recovered optical detail.
    ratio=1040/max(content.size)
    content=content.resize((max(1,round(content.width*ratio)),max(1,round(content.height*ratio))),Image.Resampling.LANCZOS)
    if ratio>1.15:
        content=content.filter(ImageFilter.UnsharpMask(radius=1.0,percent=85,threshold=4))
    canvas=Image.new("RGB",(1200,1200),"white");canvas.paste(content,((1200-content.width)//2,(1200-content.height)//2))
    stream=io.BytesIO();canvas.save(stream,format="JPEG",quality=94,subsampling=0,optimize=True)
    raw=stream.getvalue()
    with Image.open(io.BytesIO(raw)) as im:im.load();assert im.size==(1200,1200) and im.format=="JPEG"
    report=dict(sku=sku,method=selected,source_url=selected_url,product_url=s.get("source",""),evidence=evidence,old_dimensions=list(old.size),native_dimensions=list(native),native_content_dimensions=list(native_content),output_dimensions=[1200,1200],upscale=round(max(1,ratio),2),limited_native_detail=max(native_content)<500,original_bytes=path.stat().st_size,new_bytes=len(raw),shared_old_photo=bool(shared))
    return report,raw
with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
    results=list(pool.map(improve,catalog))
report=[]
for r,raw in results:
    sku=r["sku"];report.append(r)
    for root in (main,demo/"docs"):
        (root/"images"/"products"/(sku+".jpg")).write_bytes(raw)
    print(sku,r["method"],r["old_dimensions"],"native",r["native_content_dimensions"],"upscale",r["upscale"],flush=True)
assert len(report)==102
for root in (main,demo/"docs"):
    assert len(list((root/"images"/"products").glob("SHD-QY-*.jpg")))==102
(main/"catalog-qyvix-image-quality-report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
(out/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
# Comparison sheets for human review, without changing the catalog itself.
for start in range(0,102,12):
    from PIL import ImageDraw
    part=report[start:start+12];sheet=Image.new("RGB",(1200,((len(part)+3)//4)*330),"white");draw=ImageDraw.Draw(sheet)
    for j,r in enumerate(part):
        sku=r["sku"];x=(j%4)*300;y=(j//4)*330
        im=decode((main/"images"/"products"/(sku+".jpg")).read_bytes());im.thumbnail((270,270));sheet.paste(im,(x+15,y+10))
        draw.text((x+10,y+285),sku,fill="black")
        draw.text((x+10,y+300),r["method"][:35],fill="black")
    sheet.save(out/f"contact-{start+1:03}.jpg",quality=90)
print("SUMMARY",json.dumps({"count":len(report),"methods":dict(Counter(r["method"] for r in report)),"low_native":sum(r["limited_native_detail"] for r in report),"old_shared":sum(r["shared_old_photo"] for r in report)}),flush=True)
