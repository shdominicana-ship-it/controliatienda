#!/usr/bin/env bash
# CI only: isolated Docker project; never run against production.
set -euo pipefail
cd "$(dirname "$0")/.."
export PRODUCTION_HOST=controlia-ci.example.invalid
export CONTROLIA_ADMIN_PASSWORD=ci-only-not-a-production-password-123
project="controlia-ci-runtime"
compose=(docker compose -p "$project" --env-file production.env.example -f compose.production.yml)
trap '"${compose[@]}" down -v --remove-orphans' EXIT
"${compose[@]}" up -d --build --wait app
"${compose[@]}" exec -T app python - <<'PY'
import os,json,urllib.request
host=os.environ["CONTROLIA_ORIGIN"].split("://")[1]
def req(path):
    with urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8080"+path,headers={"Host":host}),timeout=8) as r:return r.read()
req("/health")
products=json.loads(req("/api/catalog"))["nexora-products-v2"]
assert len(products)==272
assert len({p["sku"] for p in products})==272
from collections import Counter
from pathlib import Path
assert Counter(p["brand"] for p in products)=={"Shelly":42,"Qyvix":102,"MOES":128}
source=json.loads(Path("/app/catalog-moes-2026-public-source.json").read_text(encoding="utf-8"))
assert {p["sku"]:p["price"] for p in products if p["brand"]=="MOES"}=={"MOES-"+p["sku"]:p["price"] for p in source}
assert all("proPrice" not in p and "professionalPrice" not in p for p in products)
for p in products:
    image=p.get("image","")
    if p["brand"]=="MOES" and not image.startswith("/images/products/"):
        assert not image or image.startswith("https://"),p["sku"]
        continue
    assert image=="/images/products/"+p["sku"]+".jpg",p["sku"]
    assert req(image).startswith(b"\xff\xd8\xff"),p["sku"]
print("PASS: production-mode container, 272 SKUs, public-price privacy and local JPEGs")
PY
"${compose[@]}" run --rm --no-deps backup python backup_v16.py --directory /app/backups --days 14
"${compose[@]}" run --rm --no-deps backup python -c 'from pathlib import Path; import sqlite3; p=list(Path("/app/backups").glob("*.sqlite3")); assert len(p)==1; c=sqlite3.connect(p[0]); assert c.execute("PRAGMA integrity_check").fetchone()==("ok",); print("PASS: backup container with read-only source volume")'
"${compose[@]}" restart app
"${compose[@]}" up -d --wait app
echo "PASS: application restart; TLS and public DNS are not tested in CI"
