"""V32: read-only readiness assessment. No automatic launch authorization."""
import json,re
from pathlib import Path
import media_v16 as media
from decimal import Decimal
import orders_v10 as cod
import reports_v13 as reports
import site_v15 as site
import documents_v29b as documents
import marketing_v30 as marketing

def audit(c,secure=False,smtp=False,production=False):
    rev,d=cod.snapshot(c);cfg=site.read(c)["data"];issuer=documents.read(c)["data"];m=marketing.read(c)["data"]
    items=[p for p in d[cod.PRODUCTS] if p.get("active",True)]
    rows=[]
    def add(key,label,ok,detail,required=True,examples=None):
        rows.append({"key":key,"label":label,"status":"ok" if ok else ("pending" if required else "warning"),"detail":detail,"examples":(examples or [])[:20]})
    def missing(key,label,predicate,required=True):
        bad=[p["name"] for p in items if not predicate(p)]
        add(key,label,bool(items) and not bad,f"{len(bad)} de {len(items)} referencias visibles requieren revisión.",required,bad)
    add("catalog","Catálogo visible",bool(items),f"{len(items)} productos visibles. Confirmar que corresponden al inventario real.")
    missing("models","Modelos y SKU",lambda p:bool(str(p.get("model") or "").strip() and str(p.get("sku") or "").strip()))
    skus={}
    for p in items:
        k=str(p.get("sku") or "").strip().casefold()
        if k:skus.setdefault(k,[]).append(p["name"])
    dup=[n for names in skus.values() if len(names)>1 for n in names]
    add("sku_unique","SKU únicos",not dup,f"{len(dup)} referencias con SKU duplicado.",True,dup)
    def photo_ok(p):
        v=p.get("image","")
        if re.fullmatch(r"/images/products/SHD-(?:SH|QY)-\d{3}\.jpg",v):return (Path(__file__).resolve().parent/v.lstrip("/")).is_file()
        if media.PATH.fullmatch(v):return media.get(c,v) is not None
        return bool(v)
    missing("photos","Fotografías de producto",photo_ok)
    missing("specs","Fichas técnicas revisadas",lambda p:p.get("verified")=="true",False)
    missing("prices","Precios pendientes (no comprables)",lambda p:p.get("price",0)>0,False)
    missing("costs","Costos registrados",lambda p:reports.cost(d,p["id"]) is not None,False)
    available=[p for p in items if cod.purchase_limit(p)>0]
    manual_count=sum(p.get("stock_mode")!="tracked" for p in items)
    offers=[p for p in available if 0<p.get("sale",0)<p.get("price",0)]
    add("stock","Productos habilitados para compra",bool(available),f"{len(available)} comprables; {manual_count} referencias con disponibilidad manual. Confirmar disponibilidad antes de aceptar.")
    add("offers","Ofertas permanentes",len(offers)>=4,f"{len(offers)} ofertas activas con stock. Meta comercial: 4–6.",False)
    below=[]
    for p in items:
        cost=reports.cost(d,p["id"])
        if cost is None:continue
        prices=[reports.cents(p["price"])]
        for k in ("sale","proPrice"):
            x=reports.cents(p.get(k))
            if x and x>0:prices.append(x)
        unit=min(prices);target=reports.margin_target(d,p["id"])
        if unit<cost or (target is not None and (unit<=0 or Decimal(unit-cost)*100<target*unit)):below.append(p["name"])
    cost_known=sum(reports.cost(d,p["id"]) is not None for p in items)
    add("margin","Precios frente a costo y margen",not below and cost_known==len(items),f"{len(below)} referencias bajo costo o margen; {len(items)-cost_known} sin costo registrado. No incluye flete ni gastos operativos.",bool(below),below)
    zones=cod.zones(c)
    enabled=d[cod.COD].get("enabled") is True
    add("delivery","Entrega asistida y pago al recibir",enabled,f"Retiro, Uber pagado por cliente y mensajero propio RD$300 en DN/SDE. Otras localidades por confirmar. {len(zones)} zonas opcionales configuradas.")
    add("contact","Contacto comercial y técnico",bool(cfg["address"] and cfg["support_whatsapp"] and d["controlia-store-contact-v4"].get("whatsapp")),"Comprobar números, atención y dirección.")
    add("issuer","Datos del emisor",bool(issuer["legal_name"] and issuer["tax_id"] and issuer["address"]),"Razón social, identificación fiscal y dirección. No valida identidad ante DGII.")
    policies=[k for k in site.POLICIES if not cfg["policies"].get(k)]
    policies_en=[k for k in site.POLICIES if not cfg["policies_en"].get(k)]
    add("policies_es","Políticas comerciales en español",not policies,f"{len(policies)} textos sin configurar; aprobación jurídica manual pendiente.",True,policies)
    add("policies_en","Políticas comerciales en inglés",not policies_en,f"{len(policies_en)} textos sin configurar.",False,policies_en)
    add("seo","Metadatos SEO",bool(cfg["seo_title"] and cfg["seo_description"] and m["seo_title_en"] and m["seo_description_en"]),"Portada indexable en producción; revisar metadatos y dominio.",False)
    add("smtp","Correo de recuperación configurado",smtp,"Configuración no implica que el proveedor entregue mensajes.",False)
    add("https","Configuración de entorno HTTPS",secure,"Modo producción configurado; verificar certificado y proxy." if production else "Entorno local o staging; verificar HTTPS en producción.",True)
    manual=["Inventario, precios, fotos y modelos aprobados; retirar datos de ejemplo.","Revisión fiscal y política de garantía, devoluciones y privacidad.","Prueba de compra real controlada y restauración de respaldo externo.","Servidor público, dominio, HTTPS, supervisión, seguridad y pruebas de carga.","Revisión de traducciones completas y dispositivos reales."]
    return {"revision":rev,"checks":rows,"manual":manual,"ready":False,"pilot":not production}
