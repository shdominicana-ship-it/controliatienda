import json, re, shutil, sys
from pathlib import Path
from PIL import Image
source,main,demo=map(Path,sys.argv[1:])
rows=json.loads((source/"report.json").read_text())
assert len(rows)==42 and len({r["sku"] for r in rows})==42 and all(r["status"]=="ok" for r in rows)
mapping={r["sku"]:r["source"] for r in rows}
previous="https://kb.shelly.cloud/__attachments/a_5abd601362a38d3ca159886f259a3a9bb6ee26eb596b9d9f37f54b90426486/Shelly%204Pro%20PM%20V2.jpg?cb=a3c5ee6348550c17b0270b901913c772"
aliases={k:[v]+([previous] if k=="SHD-SH-019" else []) for k,v in mapping.items()}
def write(p,s):p.write_text(s,encoding="utf-8")
def read(p):return p.read_text(encoding="utf-8")
def change(products,prefix):
    assert len(products)==42 and {p["sku"] for p in products}==set(mapping)
    for p in products:
        assert p["image"]==mapping[p["sku"]],p["sku"]
        p["image"]=prefix+p["sku"]+".jpg"
def jfile(path,dictmode=False):
    d=json.loads(read(path));change(d["nexora-products-v2"] if dictmode else d,"/images/products/")
    write(path,json.dumps(d,ensure_ascii=False,indent=2)+"\n")
for root in (main,demo/"docs"):
    dest=root/"images"/"products";dest.mkdir(parents=True,exist_ok=True)
    for row in rows:
        sku=row["sku"];assert re.fullmatch(r"SHD-SH-\d{3}",sku)
        f=source/"images"/"products"/(sku+".jpg")
        with Image.open(f) as im:
            im.load();assert im.format=="JPEG" and min(im.size)>=100
        shutil.copyfile(f,dest/f.name)
    assert len(list(dest.glob("SHD-SH-*.jpg")))==42
jfile(main/"seed.json",True)
jfile(main/"catalog-shelly-2026-public.json")
write(main/"catalog-photo-sources.json",json.dumps(aliases,ensure_ascii=False,indent=2)+"\n")
for root,prefix in [(main,"/images/products/"),(demo/"docs","./images/products/")]:
    path=root/"index.html";s=read(path)
    marker="const shellyCatalog2026=";start=s.index(marker)+len(marker)
    d,end=json.JSONDecoder().raw_decode(s[start:]);change(d,prefix)
    s=s[:start]+json.dumps(d,ensure_ascii=False,separators=(",",":"))+s[start+end:]
    s=s.replace(r"/^\/media\/[a-f0-9]{64}\.jpg$/.test(v)||",r"/^\/media\/[a-f0-9]{64}\.jpg$/.test(v)||/^(?:\.\/|\/)images\/products\/SHD-SH-\d{3}\.jpg$/.test(v)||",1)
    assert "images\\/products\\/SHD-SH-" in s
    if root!=main:
        a=s.index("// Apply newly assigned catalog photos")
        b=s.index("// Refresh only technical data",a)
        migration="""// Migrate known supplier photos only; retain custom admin photos and all other fields.
if(!serverMode){try{
 const known=%s;
 const source=new Map(defaults.map(p=>[p.sku,p]));
 const updated=products.map(p=>{const original=source.get(p.sku);if(!original||!original.image||(p.image&&!known[p.sku]?.includes(p.image)))return p;return {...p,image:original.image};});
 if(updated.some((p,i)=>p!==products[i])){products=updated;localStorage.setItem("nexora-products-v2",JSON.stringify(products));}
}catch(e){}}
"""%json.dumps(aliases,ensure_ascii=False,separators=(",",":"))
        s=s[:a]+migration+s[b:]
    write(path,s)
path=main/"server.py";s=read(path)
s=s.replace("MAX=4_000_000","CATALOG_PHOTO=re.compile(r'/images/products/SHD-SH-\\d{3}\\.jpg')\nMAX=4_000_000",1)
s=s.replace("and not media.PATH.fullmatch(image)","and not media.PATH.fullmatch(image) and not (CATALOG_PHOTO.fullmatch(image) and (ROOT/image.lstrip('/')).is_file())",1)
s=s.replace("        if media.PATH.fullmatch(p):","        if CATALOG_PHOTO.fullmatch(p):\n            return self.static_asset(p.lstrip('/'),'image/jpeg') if (ROOT/p.lstrip('/')).is_file() else self.send(404,'No encontrado','text/plain')\n        if media.PATH.fullmatch(p):",1)
s=s.replace("        if not c.execute('SELECT 1 FROM auth').fetchone():", """        if not _TEST_SEED:
            aliases=json.loads((ROOT/'catalog-photo-sources.json').read_text(encoding='utf-8'))
            current_rev,current_raw=c.execute('SELECT revision,data FROM settings WHERE id=1').fetchone()
            current=json.loads(current_raw);changed=False
            for p in current['nexora-products-v2']:
                sku=p.get('sku');old=p.get('image','')
                if sku in aliases and (not old or old in aliases[sku]):
                    new='/images/products/'+sku+'.jpg'
                    if (ROOT/new.lstrip('/')).is_file():
                        p['image']=new;changed=True
            if changed:c.execute('UPDATE settings SET revision=?,data=? WHERE id=1',(current_rev+1,json.dumps(current,ensure_ascii=False)))
        if not c.execute('SELECT 1 FROM auth').fetchone():""",1)
assert "CATALOG_PHOTO.fullmatch(p)" in s and "catalog-photo-sources.json" in s
write(path,s)
p=main/"catalog-v9.js";s=read(p);s=s.replace(r"/^https:\/\//i.test(v)||",r"/^https:\/\//i.test(v)||/^\/images\/products\/SHD-SH-\d{3}\.jpg$/.test(v)||",1);write(p,s)
print("42 JPEG verificados y copiados en cada rama; referencias locales por SKU.")
