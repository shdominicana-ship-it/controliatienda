"""Auditoría de catálogo público CONTROLIA. No escribe ni publica datos."""
import argparse
import json
import math
import re
from pathlib import Path
from urllib.parse import urlsplit

BRANDS = {"shellyCatalog2026": "Shelly", "qyvixCatalog2026": "Qyvix", "moesCatalog2026": "MOES"}

def read_catalog(html):
    rows = []
    for variable, brand in BRANDS.items():
        marker = re.search(r"\bconst\s+" + variable + r"\s*=\s*", html)
        if not marker:
            raise ValueError("Catálogo ausente: " + variable)
        values, _ = json.JSONDecoder().raw_decode(html[marker.end():])
        if not isinstance(values, list) or not values:
            raise ValueError("Catálogo vacío o inválido: " + variable)
        for row in values:
            if not isinstance(row, dict) or row.get("brand") != brand:
                raise ValueError("Marca o registro inválido: " + variable)
        rows.extend(values)
    return rows

def number(value):
    return type(value) in (int, float) and math.isfinite(value)

def audit(rows, docs=None):
    errors, warnings = [], []
    stats, ids, skus, variants = {}, set(), set(), set()
    for p in rows:
        sku = p.get("sku")
        label = str(sku)
        brand = p.get("brand", "Sin marca")
        group = stats.setdefault(brand, dict(total=0, local=0, external=0, missing=0, zero_price=0, unverified=0, dealer_present=0))
        group["total"] += 1
        key = sku.strip().upper() if isinstance(sku, str) else ""
        if not key or key in skus:
            errors.append(label + ": SKU vacío o duplicado")
        skus.add(key)
        pid = p.get("id")
        if type(pid) is not int or pid <= 0 or pid in ids:
            errors.append(label + ": ID inválido o duplicado")
        if type(pid) is int:
            ids.add(pid)
        for field in ("name", "desc", "cat"):
            if not isinstance(p.get(field), str) or not p[field].strip():
                errors.append(label + ": falta " + field)
        price = p.get("price")
        if not number(price) or price < 0:
            errors.append(label + ": precio inválido")
        elif price == 0:
            group["zero_price"] += 1
            warnings.append(label + ": precio final pendiente")
        sale = p.get("sale", 0)
        if not number(sale) or sale < 0 or (sale > 0 and (not number(price) or sale >= price)):
            errors.append(label + ": oferta inválida")
        dealer = p.get("proPrice")
        if dealer is not None:
            group["dealer_present"] += 1
            if not number(dealer) or dealer <= 0 or (number(price) and price > 0 and dealer > price):
                errors.append(label + ": precio dealer inválido")
        stock = p.get("stock")
        if type(stock) is not int or stock < 0:
            errors.append(label + ": inventario inválido")
        if type(p.get("active")) is not bool:
            errors.append(label + ": estado inválido")
        vg = p.get("variant_group")
        if vg:
            opts = p.get("variant_options")
            if not isinstance(vg, str) or not isinstance(opts, dict) or not opts or any(not isinstance(k, str) or not isinstance(v, str) or not v.strip() for k,v in opts.items()):
                errors.append(label + ": opciones de variante inválidas")
            else:
                signature = (vg, tuple(sorted((k.strip().casefold(), v.strip().casefold()) for k,v in opts.items())))
                if signature in variants:
                    errors.append(label + ": variante duplicada")
                variants.add(signature)
        image = p.get("image") or ""
        if not isinstance(image, str):
            errors.append(label + ": ruta de imagen inválida")
        elif not image:
            group["missing"] += 1
            warnings.append(label + ": fotografía pendiente")
        elif image.startswith("./images/"):
            group["local"] += 1
            if docs is not None:
                base = Path(docs).resolve()
                path = (base / image).resolve()
                if not path.is_relative_to(base / "images") or not path.is_file():
                    errors.append(label + ": archivo de imagen ausente o ruta fuera de images")
                elif path.stat().st_size == 0:
                    errors.append(label + ": imagen vacía")
        elif urlsplit(image).scheme == "https" and urlsplit(image).hostname:
            group["external"] += 1
            warnings.append(label + ": fotografía externa")
        else:
            errors.append(label + ": ruta de imagen no admitida")
        if p.get("verified") not in (True, "true"):
            group["unverified"] += 1
    return {"stats": stats, "errors": errors, "warnings": warnings,
            "note": "Las fotografías existentes no se validan visualmente. Precios dealer ausentes del HTML público no prueban ausencia en el servidor privado."}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--html", type=Path, default=Path("docs/index.html"))
    parser.add_argument("--output", type=Path, help="Reporte JSON opcional fuera del catálogo")
    args = parser.parse_args()
    report = audit(read_catalog(args.html.read_text(encoding="utf-8")), args.html.parent)
    data = json.dumps(report, ensure_ascii=False, indent=2)
    print(data)
    if args.output:
        args.output.write_text(data + "\n", encoding="utf-8")
    return int(bool(report["errors"]))

if __name__ == "__main__":
    raise SystemExit(main())
