"""CONTROLIA V10: transactional COD orders. Money stored in integer cents."""
import json, secrets, re, time, hmac
from datetime import datetime, timezone, timedelta
RD=timezone(timedelta(hours=-4))
from decimal import Decimal, ROUND_HALF_UP
from contextlib import closing
import promotions_v12 as promo
import reports_v13 as reports
import retention_v28 as retention
import documents_v29b as documents

TRANSITIONS={"Solicitado":["Confirmado","Cancelado"],"Confirmado":["En preparación","Cancelado"],"En preparación":["Enviado","Listo para retiro","Cancelado"],"Enviado":["Entregado","Cancelado"],"Listo para retiro":["Entregado","Cancelado"],"Entregado":[],"Cancelado":[]}
PRODUCTS="nexora-products-v2"
COD="controlia-store-cod-v8"

def init(c):
    retention.init(c)
    documents.init(c)
    promo.init(c)
    reports.init(c)
    c.execute("CREATE TABLE IF NOT EXISTS delivery_zones (id TEXT PRIMARY KEY, name TEXT NOT NULL, fee INTEGER NOT NULL, free_from INTEGER, enabled INTEGER NOT NULL, pickup INTEGER NOT NULL)")
    c.execute("CREATE TABLE IF NOT EXISTS cod_orders (ref TEXT PRIMARY KEY, request_id TEXT UNIQUE NOT NULL, request_json TEXT NOT NULL, data TEXT NOT NULL)")
    c.execute("CREATE TABLE IF NOT EXISTS order_tracking (ref TEXT PRIMARY KEY REFERENCES cod_orders(ref), token TEXT NOT NULL)")
def cents(v):
    return int((Decimal(str(v))*100).quantize(Decimal('1'),rounding=ROUND_HALF_UP))
def string(x,maxlen,required=True):
    if not isinstance(x,str) or len(x)>maxlen or (required and not x.strip()):raise ValueError("Campo de texto inválido.")
    return x.strip()
def integer(x,low,high):
    if type(x) is not int or not low<=x<=high:raise ValueError("Cantidad o importe inválido.")
    return x
def zones(c,public=True):
    return [dict(zip(("id","name","fee","free_from","enabled","pickup"),r)) for r in c.execute("SELECT id,name,fee,free_from,enabled,pickup FROM delivery_zones"+(" WHERE enabled=1" if public else "")+" ORDER BY name")]
def save_zone(c,x):
    zid=string(x.get("id") or secrets.token_hex(8),40)
    if not re.fullmatch(r"[a-zA-Z0-9_-]+",zid):raise ValueError("ID inválido")
    name=string(x.get("name"),100); fee=integer(x.get("fee"),0,10000000)
    free=x.get("free_from")
    if free is not None:integer(free,0,100000000)
    if type(x.get("enabled")) is not bool or type(x.get("pickup")) is not bool:raise ValueError("Estado inválido")
    if x["pickup"]:fee=0;free=None
    c.execute("INSERT INTO delivery_zones VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name,fee=excluded.fee,free_from=excluded.free_from,enabled=excluded.enabled,pickup=excluded.pickup",(zid,name,fee,free,int(x["enabled"]),int(x["pickup"])))
    return zid
def snapshot(c):
    rev,d=c.execute("SELECT revision,data FROM settings WHERE id=1").fetchone()
    return rev,json.loads(d)
def update_stock(c,d):
    c.execute("UPDATE settings SET data=?,revision=revision+1 WHERE id=1",(json.dumps(d,ensure_ascii=False,allow_nan=False),))
def purchase_limit(p, professional=False):
    if not p or not p.get('active',True) or p.get('stock',0)<=0:return 0
    retail=p.get('price',0)
    pro=p.get('proPrice')
    if retail<=0 and not (professional and retail==0 and type(pro) in (int,float) and pro>0):return 0
    return min(1000,p['stock']) if p.get('stock_mode')=='tracked' else 1000

def calculate(c,d,x,account_id=None):
    professional=False
    if account_id:
        row=c.execute("SELECT role,approval,enabled FROM accounts WHERE id=?",(account_id,)).fetchone()
        if not row or not row[2] or row[0] not in ("retail","professional"):raise ValueError("Cuenta no habilitada para comprar.")
        professional=row[0]=="professional" and row[1]=="approved"
    if not d.get(COD,{}).get("enabled"):raise ValueError("Pago al recibir no disponible.")
    mode=None; area=None; shipping_pending=False
    if x.get("assisted") is True:
        mode=x.get("delivery")
        area=x.get("delivery_area")
        if mode not in ("delivery","pickup","uber","messenger"):raise ValueError("Selecciona modalidad de entrega.")
        if mode=="messenger" and area not in ("dn","sde","other"):raise ValueError("Selecciona la zona del mensajero.")
        if mode!="messenger":area=None
        label={"pickup":"Retiro en tienda","uber":"Uber solicitado y pagado por el cliente","messenger":"Mensajero CONTROLIA","delivery":"Por coordinar"}[mode]
        if area:label+=" · "+{"dn":"Distrito Nacional","sde":"Santo Domingo Este","other":"Otra localidad / interior"}[area]
        shipping_pending=mode=="delivery" or (mode=="messenger" and area=="other")
        z={"name":label,"pickup":mode=="pickup","fee":30000 if mode=="messenger" and area in ("dn","sde") else 0,"free_from":None}
    else:
        zid=string(x.get("zone"),40); z=next((z for z in zones(c) if z["id"]==zid),None)
        if not z:raise ValueError("Zona de entrega no habilitada.")
    raw=x.get("items")
    if not isinstance(raw,list) or not 1<=len(raw)<=100:raise ValueError("Carrito inválido.")
    products={p["id"]:p for p in d[PRODUCTS]};seen=set();lines=[]
    for item in raw:
        if not isinstance(item,dict):raise ValueError("Artículo inválido")
        pid=integer(item.get("id"),1,2**53-1);qty=integer(item.get("qty"),1,1000);p=products.get(pid)
        if pid in seen or not p or not p.get("active",True) or purchase_limit(p,professional)<qty:raise ValueError("Artículo repetido, no disponible o sin inventario suficiente.")
        seen.add(pid); sale=p.get("sale",0);unit=cents(sale if 0<sale<p["price"] else p["price"])
        if professional and p.get("proPrice") is not None and p["proPrice"]>0:unit=min(unit,cents(p["proPrice"])) if unit>0 else cents(p["proPrice"])
        if unit<=0:raise ValueError("Artículo sin precio de venta válido.")
        lines.append({"id":pid,"name":p["name"],"sku":p.get("sku",""),"variant_options":p.get("variant_options",{}),"qty":qty,"unit":unit,"total":unit*qty,"stock_reserved":p.get("stock_mode")=="tracked"})
    subtotal=sum(l["total"] for l in lines)
    shipping=0 if z["pickup"] or (z["free_from"] is not None and subtotal>=z["free_from"]) else z["fee"]
    promotion,discount,shipping_discount=promo.choose(c,lines,subtotal,0 if mode in ("pickup","uber","messenger") else shipping,x.get("coupon",""),guard=lambda discount: reports.protected(d,lines,discount))
    return {"lines":lines,"subtotal":subtotal,"shipping":shipping,"discount":discount,"shipping_discount":shipping_discount,"promotion":promotion,"total":subtotal+shipping-discount-shipping_discount,"zone":z["name"],"pickup":bool(z["pickup"]),"professional":professional,"delivery_method":mode,"delivery_area":area,"shipping_pending":shipping_pending}
def quote(connect,x,account_id=None):
    with closing(connect()) as c:
        c.execute("BEGIN");_,d=snapshot(c)
        return calculate(c,d,x,account_id)
def create(connect,x,account_id=None):
    request_id=string(x.get("request_id"),80)
    if not re.fullmatch(r"[a-zA-Z0-9_-]{16,80}",request_id):raise ValueError("Referencia de solicitud inválida.")
    name=string(x.get("name"),100);phone=string(x.get("phone"),30);address=string(x.get("address",""),300,False)
    if not re.fullmatch(r"[+0-9() -]{7,30}",phone) or len(re.sub(r"\D","",phone))<7:raise ValueError("Teléfono inválido.")
    notes=string(x.get("notes",""),500,False)
    location=x.get("location")
    if location is not None:
        if not isinstance(location,dict) or set(location)!={"lat","lng"}:raise ValueError("Ubicación inválida.")
        lat,lng=location["lat"],location["lng"]
        if type(lat) not in (int,float) or type(lng) not in (int,float) or not -90<=lat<=90 or not -180<=lng<=180:raise ValueError("Ubicación inválida.")
        location={"lat":round(lat,6),"lng":round(lng,6)}
    expected=integer(x.get("expected_total"),0,10**14)
    fingerprint=json.dumps({**x,**({'account_id':account_id} if account_id else {})},sort_keys=True,ensure_ascii=False)
    with closing(connect()) as c, c:
        c.execute("BEGIN IMMEDIATE")
        existing=c.execute("SELECT request_json,data FROM cod_orders WHERE request_id=?",(request_id,)).fetchone()
        if existing:
            if existing[0]!=fingerprint:raise ValueError("Referencia ya utilizada con otros datos.")
            o=json.loads(existing[1]);return receipt(c,o)
        _,d=snapshot(c);q=calculate(c,d,x,account_id)
        if q["total"]!=expected:raise ValueError("El total cambió. Revisa y cotiza nuevamente.")
        if not q["pickup"] and not address and not (x.get("assisted") is True and location is not None):raise ValueError("Indica la dirección o ubicación de entrega.")
        ref="CTL-"+secrets.token_hex(8).upper()
        o={**q,"document_issuer":documents.issuer(c),"account_id":account_id,"ref":ref,"name":name,"phone":phone,"address":address,"location":location,"notes":notes,"assisted":x.get("assisted") is True,"shipping_pending":q["shipping_pending"],"status":"Solicitado","payment":"Pendiente","created":int(time.time()),"history":[{"status":"Solicitado","at":int(time.time())}]}
        quantities={l["id"]:l["qty"] for l in q["lines"] if l["stock_reserved"]}
        for p in d[PRODUCTS]:
            p["stock"]-=quantities.get(p["id"],0)
        update_stock(c,d)
        c.execute("INSERT INTO cod_orders VALUES(?,?,?,?)",(ref,request_id,fingerprint,json.dumps(o,ensure_ascii=False)))
        promo.redeem(c,ref,q["promotion"])
        reports.capture(c,ref,d,q)
        retention.purchased(c,x.get('saved_cart'),q['lines'])
        return receipt(c,o)
def receipt(c,o):
    row=c.execute("SELECT token FROM order_tracking WHERE ref=?",(o["ref"],)).fetchone()
    if row:token=row[0]
    else:
        token=secrets.token_hex(16)
        c.execute("INSERT INTO order_tracking VALUES(?,?)",(o["ref"],token))
    return {"ref":o["ref"],"total":o["total"],"status":o["status"],"tracking_code":token}
def track(c,x):
    ref=x.get("ref");token=x.get("code")
    if not isinstance(ref,str) or not isinstance(token,str):raise ValueError("Referencia o código inválido.")
    ref=ref.strip().upper();token=token.strip().lower()
    if not re.fullmatch(r"CTL-[A-F0-9]{16}",ref) or not re.fullmatch(r"[a-f0-9]{32}",token):return None
    row=c.execute("SELECT t.token,o.data FROM order_tracking t JOIN cod_orders o ON o.ref=t.ref WHERE t.ref=?",(ref,)).fetchone()
    if not row or not hmac.compare_digest(row[0],token):return None
    o=json.loads(row[1])
    return {"ref":o["ref"],"status":o["status"],"payment":o["payment"],"created":o["created"],"pickup":o["pickup"],"total":o["total"],"history":[{"status":h["status"],"at":h["at"]} for h in o["history"]]}
def dashboard(c):
    counts={k:0 for k in TRANSITIONS}
    due=0; today=datetime.now(RD).date(); daily={"delivered":0,"collected":0,"cash":0,"transfer":0,"unspecified":0,"settled":0}; unsettled=0; delivered_due=0
    def is_today(at):
        return bool(at and datetime.fromtimestamp(at,RD).date()==today)
    for (raw,) in c.execute("SELECT data FROM cod_orders"):
        o=json.loads(raw);counts[o["status"]]+=1
        if o["payment"]=="Pendiente" and o["status"]!="Cancelado":
            due+=o["total"]
            if o["status"]=="Entregado":delivered_due+=o["total"]
        if o["status"]=="Entregado" and any(h["status"]=="Entregado" and is_today(h["at"]) for h in o["history"]):daily["delivered"]+=1
        if o["payment"]=="Recibido":
            at=o.get("paid_at") or next((h["at"] for h in reversed(o["history"]) if h["status"]=="Entregado"),None)
            if is_today(at):
                daily["collected"]+=o["received"]
                method=o.get("payment_method","unspecified");daily[method if method in ("cash","transfer") else "unspecified"]+=o["received"]
            if o.get("cash_holder")=="courier" and not o.get("settled_at"):unsettled+=o["received"]
            if is_today(o.get("settled_at")):daily["settled"]+=o["received"]
    return {"counts":counts,"pending_payment":due,"delivered_due":delivered_due,"unsettled_cash":unsettled,"daily":daily,"date":today.isoformat()}
def list_orders(c):
    return [json.loads(r[0]) for r in c.execute("SELECT data FROM cod_orders ORDER BY rowid DESC LIMIT 500")]
def record_payment(o,x,actor):
    if o["payment"]!="Pendiente" or o["status"]!="Entregado":raise ValueError("Solo se puede registrar un cobro pendiente de un pedido entregado.")
    paid=integer(x.get("received"),0,10**14)
    if paid!=o["total"]:raise ValueError("El importe recibido debe coincidir con el total.")
    method=x.get("payment_method","unspecified")
    holder=x.get("cash_holder","store")
    if method not in ("cash","transfer","unspecified"):raise ValueError("Método de pago inválido.")
    if holder not in ("store","courier"):raise ValueError("Responsable del efectivo inválido.")
    if holder=="courier" and (method!="cash" or o.get("delivery_method")!="messenger" or not o.get("courier")):raise ValueError("Solo el mensajero asignado puede tener efectivo pendiente de liquidación.")
    o.update(payment="Recibido",received=paid,payment_method=method,cash_holder=holder,paid_at=int(time.time()),paid_by=actor or "owner")
def change(connect,x,actor=None):
    ref=string(x.get("ref"),80);action=x.get("action","status");status=x.get("status")
    if action not in ("status","assign","payment","settle"):raise ValueError("Acción inválida.")
    if action=="status":status=string(status,40)
    with closing(connect()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT data FROM cod_orders WHERE ref=?",(ref,)).fetchone()
        if not row:raise ValueError("Pedido no encontrado.")
        o=json.loads(row[0])
        if action!="status":
            if action=="assign":
                if o.get("delivery_method")!="messenger" or o["status"] not in ("Confirmado","En preparación","Enviado"):raise ValueError("Asignación no disponible para este pedido.")
                o["courier"]=string(x.get("courier"),100);o["assigned_at"]=int(time.time());o["assigned_by"]=actor or "owner"
            elif action=="payment":record_payment(o,x,actor)
            else:
                if actor is not None:raise ValueError("Solo administración puede liquidar efectivo.")
                if o["payment"]!="Recibido" or o.get("cash_holder")!="courier" or o.get("settled_at"):raise ValueError("No hay efectivo pendiente de liquidar.")
                o["settled_at"]=int(time.time());o["settled_by"]="owner"
            c.execute("UPDATE cod_orders SET data=? WHERE ref=?",(json.dumps(o,ensure_ascii=False),ref))
            return o
        if status not in TRANSITIONS[o["status"]]:raise ValueError("Cambio de estado no permitido.")
        if (status=="Enviado" and o["pickup"]) or (status=="Listo para retiro" and not o["pickup"]):raise ValueError("Estado incompatible con entrega.")
        if status=="Confirmado" and o.get("assisted"):
            fixed=not o.get("shipping_pending",True)
            fee=integer(x.get("shipping",o["shipping"] if fixed else None),0,10000000)
            if fixed and fee!=o["shipping"]:raise ValueError("La tarifa de esta modalidad es fija.")
            if o["pickup"] and fee:raise ValueError("El retiro no tiene tarifa de envío.")
            o["shipping"]=fee
            o["shipping_pending"]=False
            o["total"]=o["subtotal"]-o.get("discount",0)+fee-o.get("shipping_discount",0)
            o["operator_notes"]=string(x.get("operator_notes",""),500,False)
            o["confirmed_by"]=actor or "owner"
        if status=="Enviado" and o.get("delivery_method")=="messenger" and not o.get("courier"):raise ValueError("Asigna el mensajero antes de despachar.")
        if status=="Entregado":
            o["status"]="Entregado"
            if x.get("payment_pending") is not True:record_payment(o,x,actor)
        if status=="Cancelado":
            _,d=snapshot(c);byid={p["id"]:p for p in d[PRODUCTS]}
            for l in o["lines"]:
                if l["id"] not in byid:raise ValueError("Restauración de inventario requiere recuperar el producto.")
                if l.get("stock_reserved",True) and byid[l["id"]].get("stock_mode")=="tracked":
                    byid[l["id"]]["stock"]+=l["qty"]
            update_stock(c,d);promo.release(c,ref);o["payment"]="Cancelado"
        o["status"]=status;o["history"].append({"status":status,"at":int(time.time()),"actor":actor or "owner"})
        c.execute("UPDATE cod_orders SET data=? WHERE ref=?",(json.dumps(o,ensure_ascii=False),ref))
        return o
def protect_reserved(c,d):
    ids={p["id"] for p in d[PRODUCTS]}
    for (raw,) in c.execute("SELECT data FROM cod_orders"):
        o=json.loads(raw)
        if o["status"] not in ("Entregado","Cancelado") and any(l["id"] not in ids for l in o["lines"]):raise ValueError("No elimines productos con pedidos activos; puedes ocultarlos.")
