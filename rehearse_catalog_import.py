"""Ensayo de importación a una NUEVA base SQLite. No modifica la base original."""
import argparse
import base64
import copy
import io
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from PIL import Image, ImageOps
from audit_catalog import read_catalog
from plan_catalog_migration import ROOT, PRODUCTS, make_plan, dealer_file, sku_key
import media_v16 as media
import orders_v10 as orders
import server

def encode_photo(path):
    # Solo archivos locales del catálogo, nunca descargar URLs durante la importación.
    if path.stat().st_size > 15_000_000:
        raise ValueError("Fotografía demasiado grande: " + path.name)
    with Image.open(path) as original:
        if original.width * original.height > 25_000_000:
            raise ValueError("Resolución excesiva: " + path.name)
        im = ImageOps.exif_transpose(original).convert("RGBA")
        im.thumbnail((1000,1000))
        rgb = Image.new("RGB", im.size, "white")
        rgb.paste(im, mask=im.getchannel("A"))
        while True:
            for quality in (88,80,72,64,52):
                buf=io.BytesIO()
                rgb.save(buf,format="JPEG",quality=quality,optimize=True)
                raw=buf.getvalue()
                if len(raw)<=119_000:
                    return "data:image/jpeg;base64,"+base64.b64encode(raw).decode("ascii")
            if min(rgb.size)<125:break
            rgb.thumbnail((max(1,int(rgb.width*.8)),max(1,int(rgb.height*.8))))
    raise ValueError("No se pudo comprimir sin reducir demasiado: "+path.name)

def apply_to_copy(c, rows, seed, docs, dealers, hide_seed=False):
    # El llamador controla una transacción BEGIN IMMEDIATE.
    rev, data = orders.snapshot(c)
    report = make_plan(rows,seed,(rev,data,{}),dealers,docs)
    if report["conflicts"] or report["dealer_conflict_skus"] or report["taxonomy_to_review"]:
        raise ValueError("Conflictos de migración, tarifas o categorías. Ejecuta el diagnóstico primero.")
    target=copy.deepcopy(data)
    new_skus=set(report["new_skus"])
    hide=set(report["seed_unchanged_ids"]) if hide_seed else set()
    imported=0
    local_photos=0
    for row in rows:
        sku=sku_key(row["sku"])
        if sku not in new_skus:
            continue  # Nunca sobrescribir registros existentes.
        p=copy.deepcopy(row)
        p.pop("professionalPrice",None)
        p.pop("proPrice",None)
        if sku in dealers:
            p["proPrice"]=float(dealers[sku])
        p["stock"]=0
        p["stock_mode"]="tracked"
        if p.get("image","").startswith("./images/"):
            p["image"]=media.store(c,encode_photo((Path(docs)/p["image"]).resolve()))
            local_photos+=1
        elif p.get("image"):
            p["image"]=""  # URL externa no verificada: mantener pendiente.
        target[PRODUCTS].append(p)
        imported+=1
    for p in target[PRODUCTS]:
        if p["id"] in hide:
            p["active"]=False  # Conservar referencias e historial; no eliminar.
    server.validate(target)
    orders.protect_reserved(c,target)
    media.validate_refs(c,target)
    c.execute("UPDATE settings SET revision=revision+1,data=? WHERE id=1 AND revision=?",
              (json.dumps(target,ensure_ascii=False,allow_nan=False),rev))
    # Revocar sesiones de cuentas en la copia, no en la base original.
    c.execute("DELETE FROM account_sessions")
    return {"mode":"rehearsal_copy","imported":imported,"matched_untouched":len(report["matched_skus"]),
            "seed_hidden":len(hide),"photos_imported":local_photos,"new_stock_zero":imported,
            "dealer_csv_count":len(dealers),"revision":rev+1,"total":len(target[PRODUCTS])}

def rehearse(source,destination,rows,seed,docs,dealers,hide_seed=False):
    source=Path(source).resolve()
    destination=Path(destination).resolve()
    if not source.is_file():raise FileNotFoundError(source)
    if source==destination:raise ValueError("La copia debe tener otra ruta.")
    # O_EXCL impide reemplazar un archivo existente.
    fd=os.open(destination,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    os.close(fd)
    try:
        with closing(sqlite3.connect(source.as_uri()+"?mode=ro",uri=True)) as src, closing(sqlite3.connect(destination)) as dst:
            src.backup(dst)
            if dst.execute("PRAGMA integrity_check").fetchone()!=("ok",):
                raise ValueError("Copia inicial no íntegra.")
            with dst:
                dst.execute("BEGIN IMMEDIATE")
                result=apply_to_copy(dst,rows,seed,docs,dealers,hide_seed)
                if dst.execute("PRAGMA integrity_check").fetchone()!=("ok",) or dst.execute("PRAGMA foreign_key_check").fetchall():
                    raise ValueError("Copia migrada no íntegra.")
        return result
    except BaseException:
        destination.unlink(missing_ok=True)
        # Solo archivos auxiliares creados para la nueva copia.
        for suffix in ("-wal","-shm","-journal"):
            Path(str(destination)+suffix).unlink(missing_ok=True)
        raise

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source-db",type=Path,required=True)
    p.add_argument("--destination-db",type=Path,required=True)
    p.add_argument("--html",type=Path,default=ROOT/"docs/index.html")
    p.add_argument("--dealer-csv",type=Path)
    p.add_argument("--hide-unchanged-seed",action="store_true")
    args=p.parse_args()
    rows=read_catalog(args.html.read_text(encoding="utf-8"))
    dealers=dealer_file(args.dealer_csv,{sku_key(r["sku"]):r for r in rows})
    seed=json.loads((ROOT/"seed.json").read_text(encoding="utf-8"))
    print(json.dumps(rehearse(args.source_db,args.destination_db,rows,seed,args.html.parent,dealers,args.hide_unchanged_seed),ensure_ascii=False,indent=2))

if __name__=="__main__":
    main()
