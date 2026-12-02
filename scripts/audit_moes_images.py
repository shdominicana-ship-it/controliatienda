"""Audit MOES demo image URLs without modifying the store.
Usage: python scripts/audit_moes_images.py path/to/demo/index.html
Requires Pillow. URL availability is not visual model verification.
"""
import argparse
import concurrent.futures
import json
import re
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit
from io import BytesIO
from PIL import Image

def check(p, root, staging=None):
    result = {"sku": p["sku"], "model": p.get("model", ""), "image": p.get("image", "")}
    url = result["image"]
    if not url:
        return dict(result, status="missing")
    try:
        if url.startswith("https://"):
            request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 CONTROLIA catalog audit", "Accept": "image/*"})
            with urllib.request.urlopen(request, timeout=15) as response:
                if urlsplit(response.geturl()).scheme != "https":
                    raise ValueError("redirect not HTTPS")
                kind = response.headers.get_content_type()
                payload = response.read(12_000_001)
                if not kind.startswith("image/") or len(payload) > 12_000_000:
                    raise ValueError("not an image or exceeds size limit")
        elif url.startswith(("/images/","./images/")):
            path = (root / url.removeprefix("./").lstrip("/")).resolve()
            if not path.is_relative_to(root.resolve()):
                raise ValueError("invalid path")
            payload = path.read_bytes()
            kind = "local"
        else:
            return dict(result, status="unsupported")
        with Image.open(BytesIO(payload)) as im:
            width, height = im.size
            im.verify()
        staged = None
        if staging is not None:
            if not re.fullmatch(r"MOES-SH\d{4}", p["sku"]):
                raise ValueError("invalid SKU")
            from PIL import ImageOps
            with Image.open(BytesIO(payload)) as im:
                rgb = ImageOps.exif_transpose(im).convert("RGBA")
                rgb.thumbnail((1600,1600), Image.Resampling.LANCZOS)
                canvas = Image.new("RGB", rgb.size, "white")
                canvas.paste(rgb, mask=rgb.getchannel("A"))
                filename = p["sku"] + ".jpg"
                canvas.save(staging / filename, format="JPEG", quality=94, optimize=True)
                staged = filename
        return dict(result, status="decoded", width=width, height=height,
                    bytes=len(payload), low_resolution=min(width,height)<400, content_type=kind,
                    staged=staged)
    except Exception as exc:
        return dict(result, status="error", error=str(exc)[:250])

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("html",type=Path)
    parser.add_argument("--output",type=Path,default=Path("moes-image-audit.json"))
    parser.add_argument("--stage",type=Path,help="Optional directory for review-only JPEG copies")
    args=parser.parse_args()
    if args.stage is not None:
        args.stage.mkdir(parents=True,exist_ok=True)
    data=args.html.read_text(encoding="utf-8")
    match=re.search(r"const moesCatalog2026=(\[.*?\]);\s*\n",data,re.S)
    if not match:raise SystemExit("MOES catalog not found")
    products=json.loads(match.group(1))
    if len(products)!=128 or len({p["sku"] for p in products})!=128:
        raise SystemExit("Unexpected MOES SKU count")
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as executor:
        rows=list(executor.map(lambda p:check(p,args.html.parent,args.stage),products))
    summary={status:sum(p["status"]==status for p in rows)
             for status in ("missing","decoded","error","unsupported")}
    summary["low_resolution"]=sum(bool(p.get("low_resolution")) for p in rows)
    args.output.write_text(json.dumps({"summary":summary,"products":rows},ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(summary,ensure_ascii=False))

if __name__=="__main__":
    main()
