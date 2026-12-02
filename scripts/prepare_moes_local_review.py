"""Prepare a review-only demo with local MOES JPEGs from an image audit.
No network access; no production changes. Run on a disposable demo checkout.
"""
import argparse
import hashlib
import json
import re
import shutil
from pathlib import Path
from PIL import Image

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("html",type=Path)
    parser.add_argument("report",type=Path)
    parser.add_argument("stage",type=Path)
    args=parser.parse_args()
    content=args.html.read_text(encoding="utf-8")
    match=re.search(r"const moesCatalog2026=(\[.*?\]);\s*\n",content,re.S)
    if not match:
        raise ValueError("Catalog not found")
    records=json.loads(match.group(1))
    report=json.loads(args.report.read_text(encoding="utf-8"))
    rows={p["sku"]:p for p in report["products"]}
    if len(records)!=128 or len(rows)!=128 or {p["sku"] for p in records}!=set(rows):
        raise ValueError("SKU mismatch")
    dest=args.html.parent/"images"/"products"
    dest.mkdir(parents=True,exist_ok=True)
    changes=[]
    for p in records:
        sku=p["sku"]
        row=rows[sku]
        if row["status"]!="decoded" or not row.get("staged"):
            continue
        if not re.fullmatch(r"MOES-SH\d{4}",sku) or row["staged"]!=sku+".jpg" or row["image"]!=p["image"]:
            raise ValueError("Audit does not match current catalog")
        src=args.stage/row["staged"]
        with Image.open(src) as im:
            if im.format!="JPEG" or max(im.size)>1600:
                raise ValueError("Invalid staged JPEG")
            im.verify()
        target=dest/src.name
        if target.exists() and target.read_bytes()!=src.read_bytes():
            raise ValueError("Refusing to overwrite existing local image: "+sku)
        if not target.exists():
            shutil.copyfile(src,target)
        path="./images/products/"+src.name
        changes.append({"sku":sku,"old":p["image"],"next":path})
        p["image"]=path
    if not changes:
        raise ValueError("No recoverable images")
    content=content[:match.start(1)]+json.dumps(records,ensure_ascii=False,separators=(",",":"))+content[match.end(1):]
    old=r"SHD-(?:SH|QY)-\d{3}\.jpg"
    new=r"(?:SHD-(?:SH|QY)-\d{3}|MOES-SH\d{4})\.jpg"
    if old not in content:
        raise ValueError("Image validation pattern not found")
    content=content.replace(old,new)
    lines=content.splitlines(keepends=True)
    anchor=[i for i,l in enumerate(lines) if "controlia-moes-official-20261202-v7" in l and "localStorage.setItem" in l]
    if len(anchor)!=1:
        raise ValueError("Migration anchor not found")
    payload=json.dumps(changes,ensure_ascii=False,separators=(",",":"))
    key="controlia-moes-local-review-"+hashlib.sha256(payload.encode()).hexdigest()[:16]
    migration=("if(!serverMode){try{const key="+json.dumps(key)+";"
        "if(localStorage.getItem(key)!=='1'){const changes=new Map("+payload+
        ".map(x=>[x.sku,x]));products=products.map(p=>{const c=changes.get(p.sku);"
        "return c&&p.image===c.old?{...p,image:c.next}:p});"
        "localStorage.setItem('nexora-products-v2',JSON.stringify(products));"
        "localStorage.setItem(key,'1')}}catch(e){console.warn('MOES local review',e)}}\n")
    lines.insert(anchor[0]+1,migration)
    args.html.write_text("".join(lines),encoding="utf-8")
    print(json.dumps({"local_photos":len(changes),"remaining":128-len(changes),
                      "review_only":True},ensure_ascii=False))

if __name__=="__main__":
    main()
