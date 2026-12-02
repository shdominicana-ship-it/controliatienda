"""Private, transactional initial dealer prices and missing photo import."""
import json,sys
from contextlib import closing
import server
import media_v16 as media
import variants_v32b as variants
import orders_v10 as cod

def apply(c,payload):
    if payload.get("schema")!="controlia-dealer-prices-v1":raise ValueError("Formato privado inválido")
    prices=payload.get("prices");photos=payload.get("photos",{})
    expected={f"SHD-QY-{i:03}" for i in range(1,103)}
    if not isinstance(prices,dict) or set(prices)!=expected or not isinstance(photos,dict) or not set(photos)<=expected:raise ValueError("Se requieren 102 precios Dealer exactos")
    c.execute("BEGIN IMMEDIATE")
    c.execute("CREATE TABLE IF NOT EXISTS catalog_import_history (id TEXT PRIMARY KEY)")
    if c.execute("SELECT 1 FROM catalog_import_history WHERE id='qy-private-2026-11-23'").fetchone():
        return {"already_imported":True}
    rev,old=cod.snapshot(c);d=json.loads(json.dumps(old))
    products={p.get("sku"):p for p in d[cod.PRODUCTS] if p.get("brand")=="Qyvix"}
    if not expected<=set(products):raise ValueError("Primero instala el catálogo público QYVIX")
    count=0;photo_count=0
    for sku in sorted(expected):
        p=products[sku];price=prices[sku]
        if type(price) not in (int,float) or not 0<price<=p["price"]:raise ValueError("Precio Dealer inválido: "+sku)
        if p.get("proPrice") in (None,0,""):p["proPrice"]=price;count+=1
        if not p.get("image") and photos.get(sku):
            p["image"]=media.store(c,photos[sku]);photo_count+=1
    server.validate(d);variants.protect_identity(old,d);cod.protect_reserved(c,d);media.validate_refs(c,d)
    c.execute("UPDATE settings SET revision=revision+1,data=? WHERE id=1 AND revision=?",(json.dumps(d,ensure_ascii=False,allow_nan=False),rev))
    c.execute("INSERT INTO catalog_import_history VALUES('qy-private-2026-11-23')")
    return {"dealer_prices_imported":count,"pdf_photos_imported":photo_count}
if __name__=="__main__":
    with closing(server.connect()) as c,c:print(json.dumps(apply(c,json.load(sys.stdin))))
