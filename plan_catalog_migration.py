"""Plan de migración CONTROLIA: solo lectura, sin publicar ni cambiar SQLite."""
import argparse
import csv
import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from decimal import Decimal, InvalidOperation
from audit_catalog import audit, read_catalog

PRODUCTS = "nexora-products-v2"
ROOT = Path(__file__).resolve().parent

def sku_key(value):
    return value.strip().upper() if isinstance(value, str) else ""

def dealer_file(path, known):
    found = {}
    if path is None:
        return found
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != ["SKU", "Precio Dealer"]:
            raise ValueError("Encabezados requeridos: SKU,Precio Dealer")
        for row in reader:
            sku = sku_key(row.get("SKU"))
            if sku not in known or sku in found:
                raise ValueError("SKU dealer desconocido o repetido: " + sku)
            try:
                value = Decimal(row.get("Precio Dealer", "").strip())
                if not value.is_finite() or not 0 < value <= 99999999 or value != value.quantize(Decimal("0.01")):
                    raise ValueError()
            except (InvalidOperation, ValueError, AttributeError):
                raise ValueError("Precio dealer inválido: " + sku) from None
            public = Decimal(str(known[sku]["price"]))
            if public > 0 and value > public:
                raise ValueError("Precio dealer superior al público: " + sku)
            found[sku] = value
    return found

def read_db(path):
    db = Path(path).resolve()
    if not db.is_file():
        raise FileNotFoundError(db)
    with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as c:
        c.execute("PRAGMA query_only=ON")
        c.execute("BEGIN")
        rev, raw = c.execute("SELECT revision,data FROM settings WHERE id=1").fetchone()
        tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        counts = {t: c.execute("SELECT COUNT(*) FROM " + t).fetchone()[0] if t in tables else None for t in ("cod_orders", "accounts")}
        return rev, json.loads(raw), counts

def make_plan(rows, seed, existing=None, dealers=None, docs=None):
    report = audit(rows, docs)
    if report["errors"]:
        raise ValueError("Auditoría fallida: " + "; ".join(report["errors"][:10]))
    source = {sku_key(p["sku"]): p for p in rows}
    dealers = dealers or {}
    if not set(dealers).issubset(source):
        raise ValueError("SKU dealer no está en catálogo")
    target = existing[1] if existing is not None else seed
    live = target[PRODUCTS]
    seed_by_id = {p["id"]: p for p in seed[PRODUCTS]}
    by_id, by_sku, conflicts = {}, {}, []
    for p in live:
        key = sku_key(p.get("sku"))
        if p["id"] in by_id:
            conflicts.append("ID existente duplicado: " + str(p["id"]))
        by_id[p["id"]] = p
        if key:
            if key in by_sku:
                conflicts.append("SKU existente duplicado: " + key)
            by_sku[key] = p
    new, matched, pending, preserved, stock, dealer_conflicts = [], [], [], [], [], []
    photos = []
    for sku,p in source.items():
        current = by_sku.get(sku)
        if current is None:
            new.append(sku)
            if p["id"] in by_id:
                conflicts.append("ID de origen ocupado: " + sku)
        else:
            matched.append(sku)
            if p["id"] in by_id and by_id[p["id"]] is not current:
                conflicts.append("ID y SKU identifican registros distintos: " + sku)
            if current.get("proPrice") is not None:
                preserved.append(sku)
                if sku in dealers and Decimal(str(current["proPrice"])) != dealers[sku]:
                    dealer_conflicts.append(sku)
        if sku not in dealers and sku not in preserved:
            pending.append(sku)
        if p.get("stock_mode") != "tracked":
            stock.append(sku)
        if not p.get("image") or not p["image"].startswith("./images/"):
            photos.append(sku)
    untouched = [p for p in live if sku_key(p.get("sku")) not in source]
    seed_exact = [p["id"] for p in untouched if p == seed_by_id.get(p["id"])]
    other = [p["id"] for p in untouched if p["id"] not in seed_exact]
    cats = {c["name"]:set(c["subs"]) for c in target["nexora-cats-v3"]}
    taxonomy = sorted({(p["cat"],p.get("sub","")) for p in rows if p["cat"] not in cats or (p.get("sub") and p["sub"] not in cats[p["cat"]])})
    return {
        "mode":"plan_only", "target":"existing_db" if existing is not None else "seed_only",
        "revision":existing[0] if existing else None, "target_counts":existing[2] if existing else None,
        "source_count":len(rows),"target_count":len(live),
        "source_sha256":hashlib.sha256(json.dumps(rows,sort_keys=True,ensure_ascii=False).encode()).hexdigest(),
        "brands":report["stats"],"new_skus":new,"matched_skus":matched,
        "seed_unchanged_ids":seed_exact,"other_existing_ids":other,"conflicts":conflicts,
        "dealer_csv_count":len(dealers),"preserve_existing_dealer_skus":preserved,
        "dealer_conflict_skus":dealer_conflicts,"dealer_pending_skus":pending,
        "stock_to_confirm_skus":stock,"photo_pending_or_external_skus":photos,
        "taxonomy_to_review":[{"category":c,"subcategory":s} for c,s in taxonomy],
        "variant_count":sum(bool(p.get("variant_group")) for p in rows),
        "blockers":[
            "Solo diagnóstico: falta importación transaccional.",
            "Validar agrupación de variantes y conversión de fotos a /media/ en servidor.",
            "No tratar stock manual del demo como inventario físico.",
            "Verificar precios dealer y aprobar retirada de registros semilla.",
            "Respaldar y ensayar primero en copia aislada."
        ]
    }

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--html",type=Path,default=ROOT/"docs/index.html")
    p.add_argument("--seed",type=Path,default=ROOT/"seed.json")
    p.add_argument("--db",type=Path,help="SQLite existente, abierta en solo lectura")
    p.add_argument("--dealer-csv",type=Path,help="CSV privado fuera del repositorio")
    args=p.parse_args()
    rows=read_catalog(args.html.read_text(encoding="utf-8"))
    seed=json.loads(args.seed.read_text(encoding="utf-8"))
    dealers=dealer_file(args.dealer_csv,{sku_key(r["sku"]):r for r in rows})
    result=make_plan(rows,seed,read_db(args.db) if args.db else None,dealers,args.html.parent)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return int(bool(result["conflicts"] or result["dealer_conflict_skus"]))

if __name__=="__main__":
    raise SystemExit(main())
