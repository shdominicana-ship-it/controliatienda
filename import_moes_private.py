"""Apply MOES public enrichment and optional private Dealer prices transactionally.
Run on the private server after initialization. No Dealer values belong in Git.
Default: dry run. Use --apply to commit. Private JSON is accepted via stdin.
"""
import argparse
import json
import math
from pathlib import Path
from contextlib import closing
import server
import media_v16 as media
import variants_v32b as variants
import orders_v10 as cod

ROOT = Path(__file__).resolve().parent
FIELDS = {"image", "datasheet", "verified", "model", "protocols",
          "platforms", "voltage", "hub", "desc", "tech"}

def apply(c, private=None, commit=False):
    source = json.loads((ROOT / "catalog-moes-2026-public-source.json").read_text(encoding="utf-8"))
    delta = json.loads((ROOT / "catalog-moes-demo-enrichment.json").read_text(encoding="utf-8"))
    expected = {"MOES-" + p["sku"] for p in source}
    if len(expected) != 128 or delta.get("schema") != "controlia-moes-enrichment-v1":
        raise ValueError("Catálogo fuente inválido")
    prices = None
    if private is not None:
        if private.get("schema") != "controlia-moes-dealer-v1":
            raise ValueError("Esquema privado inválido")
        prices = private.get("prices")
        if not isinstance(prices, dict) or set(prices) != expected:
            raise ValueError("Se requieren 128 códigos MOES exactos")
        for sku, v in prices.items():
            if type(v) not in (int, float) or not math.isfinite(v) or not 0 < v <= 99_999_999:
                raise ValueError("Importe Dealer inválido: " + sku)
    c.execute("BEGIN IMMEDIATE")
    try:
        rev, old = cod.snapshot(c)
        d = json.loads(json.dumps(old))
        records = [p for p in d[cod.PRODUCTS] if p.get("brand") == "MOES"]
        products = {p.get("sku"): p for p in records}
        if not expected <= products.keys() or len(products) != len(records):
            raise ValueError("Primero inicializa el catálogo MOES sin duplicados")
        edits = photos = dealer = conflicts = 0
        seen = set()
        for change in delta["changes"]:
            sku, prior, nxt = change["sku"], change["old"], change["next"]
            if sku not in expected or sku in seen or set(prior) != set(nxt) or not set(nxt) <= FIELDS:
                raise ValueError("Actualización inválida")
            seen.add(sku)
            p = products[sku]
            for k, v in nxt.items():
                current = p.get(k)
                if (current if current is not None else "") == prior[k]:
                    if current != v:
                        p[k] = v
                        edits += 1
                        photos += int(k == "image" and bool(v))
        skipped_dealer = []
        if prices is not None:
            for sku, v in prices.items():
                p = products[sku]
                if p.get("price", 0) > 0 and v > p["price"]:
                    conflicts += 1
                    skipped_dealer.append(sku)
                    continue
                if p.get("proPrice") in (None, 0, ""):
                    p["proPrice"] = v
                    dealer += 1
        server.validate(d)
        # Only trusted, exact old-to-new catalog model corrections may change a variant model.
        identity_baseline = json.loads(json.dumps(old))
        baseline_by_sku = {p.get("sku"): p for p in identity_baseline[cod.PRODUCTS]}
        for change in delta["changes"]:
            sku = change["sku"]
            if "model" in change["next"]:
                p = baseline_by_sku[sku]
                if p.get("model", "") == change["old"]["model"] and products[sku].get("model") == change["next"]["model"]:
                    p["model"] = change["next"]["model"]
        variants.protect_identity(identity_baseline, d)
        cod.protect_reserved(c, d)
        media.validate_refs(c, d)
        if commit and (edits or dealer):
            updated = c.execute("UPDATE settings SET revision=revision+1,data=? WHERE id=1 AND revision=?",
                                (json.dumps(d, ensure_ascii=False, allow_nan=False), rev))
            if updated.rowcount != 1:
                raise RuntimeError("Revisión modificada")
            c.commit()
        else:
            c.rollback()
        return {"applied": commit, "fields_updated": edits, "photos_updated": photos,
                "dealer_imported": dealer, "dealer_conflicts": conflicts,
                "dealer_conflict_skus": skipped_dealer}
    except BaseException:
        c.rollback()
        raise

if __name__ == "__main__":
    import sys
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--dealer-stdin", action="store_true")
    args = parser.parse_args()
    payload = json.load(sys.stdin) if args.dealer_stdin else None
    with closing(server.connect()) as c:
        print(json.dumps(apply(c, payload, args.apply), ensure_ascii=False))
