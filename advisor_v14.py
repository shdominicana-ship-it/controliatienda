"""V14 catalog-based advisor and installation requests; no inferred device compatibility."""
import json, re, secrets, time
from contextlib import closing
from decimal import Decimal, ROUND_HALF_UP

PRODUCTS="nexora-products-v2"
GOALS={"lighting":"Iluminación","panels":"Paneles Touch y Controles","curtains":"Shutters y Cortinas","energy":"Energía","sensors":"Sensores","security":"Seguridad"}
PLATFORMS=("Alexa","Google Home","Home Assistant","Apple Home","SmartThings","Tuya Smart")
PROTOCOLS=("Wi-Fi","Zigbee","Z-Wave","Matter","Bluetooth","Thread","Ethernet","Modbus","Modbus TCP","DALI","1-Wire","LoRa","Infrarrojo","RF")
STATUSES={"Pendiente":["En revisión","Cancelada"],"En revisión":["Contactada","Cancelada"],"Contactada":["Cotizada","Cancelada"],"Cotizada":["Cerrada","Cancelada"],"Cerrada":[],"Cancelada":[]}
def init(c):
    c.execute("CREATE TABLE IF NOT EXISTS advisor_config (id INTEGER PRIMARY KEY CHECK(id=1), data TEXT NOT NULL)")
    c.execute("CREATE TABLE IF NOT EXISTS service_requests (ref TEXT PRIMARY KEY, request_id TEXT UNIQUE NOT NULL, fingerprint TEXT NOT NULL, data TEXT NOT NULL)")
    c.execute("INSERT OR IGNORE INTO advisor_config VALUES(1,?)",(json.dumps({"enabled":True,"installation":True,"title":"Diseña tu hogar inteligente","intro":"Encuentra opciones del catálogo y solicita asesoría técnica."}),))
def string(v,maxlen,required=True):
    if not isinstance(v,str) or len(v)>maxlen or (required and not v.strip()):raise ValueError("Texto inválido.")
    return v.strip()
def integer(v,lo,hi):
    if type(v) is not int or not lo<=v<=hi:raise ValueError("Cantidad inválida.")
    return v
def config(c):return json.loads(c.execute("SELECT data FROM advisor_config WHERE id=1").fetchone()[0])
def save_config(c,x):
    if type(x.get("enabled")) is not bool or type(x.get("installation")) is not bool:raise ValueError("Estado inválido.")
    d={"enabled":x["enabled"],"installation":x["installation"],"title":string(x.get("title"),100),"intro":string(x.get("intro"),300)}
    c.execute("UPDATE advisor_config SET data=? WHERE id=1",(json.dumps(d,ensure_ascii=False),));return d
def cents(v):return int((Decimal(str(v))*100).quantize(Decimal("1"),rounding=ROUND_HALF_UP))
def effective(p):
    sale=p.get("sale",0);price=p["price"]
    return cents(sale if 0<sale<price else price)
def spec(p,key):return {v.strip().casefold() for v in str(p.get(key,"")).split(",") if v.strip()}
def verified(p):return p.get("verified")=="true" and bool(p.get("model","").strip()) and str(p.get("datasheet","")).startswith("https://")
def matches_goal(p,g):
    return p.get("cat")=="Domótica" and p.get("sub")==GOALS[g] or g=="security" and p.get("cat")=="Seguridad Electrónica"
def recommend(d,x):
    goals=x.get("goals")
    if not isinstance(goals,list) or not 1<=len(goals)<=6 or not all(isinstance(g,str) and g in GOALS for g in goals) or len(set(goals))!=len(goals):raise ValueError("Selecciona necesidades válidas.")
    platform=string(x.get("platform",""),40,False);protocol=string(x.get("protocol",""),40,False)
    if platform and platform not in PLATFORMS or protocol and protocol not in PROTOCOLS:raise ValueError("Plataforma o protocolo inválido.")
    budget=integer(x.get("budget",0),0,1000000000);quantity=integer(x.get("quantity",1),1,100)
    strict=x.get("verified_only",False)
    if type(strict) is not bool:raise ValueError("Filtro inválido.")
    result=[]
    for g in goals:
        candidates=[]
        for p in d[PRODUCTS]:
            if not p.get("active",True) or (p["stock"]<=0 or (p.get("stock_mode")=="tracked" and p["stock"]<quantity) or quantity>1000) or not matches_goal(p,g):continue
            price=effective(p);subtotal=price*quantity
            if budget and subtotal>budget:continue
            known=verified(p)
            if platform and known and platform.casefold() not in spec(p,"platforms"):continue
            if protocol and known and protocol.casefold() not in spec(p,"protocols"):continue
            if strict and not known:continue
            # Matching a declared platform is not proof of interoperability.
            candidates.append({"id":p["id"],"name":p["name"],"brand":p["brand"],"model":p.get("model",""),"price":price,"subtotal":subtotal,"quantity":quantity,"verified":known,"platforms":p.get("platforms",""),"protocols":p.get("protocols",""),"hub":p.get("hub",""),"voltage":p.get("voltage",""),"datasheet":p.get("datasheet","") if known else ""})
        candidates.sort(key=lambda p:(not p["verified"],p["price"],p["id"]))
        result.append({"goal":g,"label":GOALS[g],"options":candidates[:8]})
    return {"groups":result,"budget":budget,"quantity":quantity,"platform":platform,"protocol":protocol,"notice":"Opciones preliminares; confirma voltaje, carga, cableado, hub, versión y compatibilidad entre modelos. No incluye instalación ni transporte."}
def request_service(connect,x):
    request_id=string(x.get("request_id"),80)
    if not re.fullmatch(r"[a-zA-Z0-9_-]{16,80}",request_id):raise ValueError("Referencia inválida.")
    name=string(x.get("name"),100);phone=string(x.get("phone"),30);zone=string(x.get("zone"),100);note=string(x.get("note",""),1000,False)
    if not re.fullmatch(r"[+0-9() -]{7,30}",phone) or len(re.sub(r"\D","",phone))<7:raise ValueError("Teléfono inválido.")
    kind=x.get("kind")
    if kind not in ("advice","installation"):raise ValueError("Servicio inválido.")
    if x.get("consent") is not True:raise ValueError("Autoriza el contacto para esta solicitud.")
    plan=x.get("plan",{})
    if not isinstance(plan,dict):raise ValueError("Plan inválido.")
    selections=x.get("selections",[])
    if not isinstance(selections,list) or len(selections)>6 or not all(isinstance(s,dict) for s in selections):raise ValueError("Selección inválida.")
    fingerprint=json.dumps(x,sort_keys=True,ensure_ascii=False)
    with closing(connect()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        old=c.execute("SELECT fingerprint,data FROM service_requests WHERE request_id=?",(request_id,)).fetchone()
        if old:
            if old[0]!=fingerprint:raise ValueError("Referencia ya utilizada.")
            return {"ref":json.loads(old[1])["ref"]}
        cfg=config(c)
        if not cfg["enabled"] or kind=="installation" and not cfg["installation"]:raise ValueError("Servicio no disponible.")
        if x.get("source")=="catalog":
            if kind!="installation":raise ValueError("Servicio inválido.")
            items=x.get("items")
            if not isinstance(items,list) or not 1<=len(items)<=12:raise ValueError("Selecciona productos para instalar.")
            d=json.loads(c.execute("SELECT data FROM settings WHERE id=1").fetchone()[0])
            known={p["id"]:p for p in d[PRODUCTS] if p.get("active",True)}
            lines=[];seen=set()
            for item in items:
                if not isinstance(item,dict):raise ValueError("Producto inválido.")
                pid=integer(item.get("id"),1,2**53-1);qty=integer(item.get("qty"),1,100)
                p=known.get(pid)
                if not p or pid in seen:raise ValueError("Producto no disponible o duplicado.")
                seen.add(pid)
                unit=effective(p)
                lines.append({"id":pid,"name":p["name"],"model":p.get("model",""),"quantity":qty,"subtotal":unit*qty})
            total=sum(l["subtotal"] for l in lines)
            plan={"goals":[],"platform":"","protocol":"","source":"catalog"}
        else:
            d=json.loads(c.execute("SELECT data FROM settings WHERE id=1").fetchone()[0]);suggestions=recommend(d,plan)
            groups={g["goal"]:{p["id"]:p for p in g["options"]} for g in suggestions["groups"]};lines=[];seen=set()
            for s in selections:
                goal=s.get("goal");pid=integer(s.get("id"),1,2**53-1)
                if not isinstance(goal,str) or goal in seen or pid not in groups.get(goal,{}):raise ValueError("Actualiza la selección del asistente.")
                seen.add(goal);lines.append({"goal":goal,**groups[goal][pid]})
            total=sum(l["subtotal"] for l in lines)
            if suggestions["budget"] and total>suggestions["budget"]:raise ValueError("La selección supera el presupuesto.")
            combined={}
            for l in lines:combined[l["id"]]=combined.get(l["id"],0)+l["quantity"]
            stock={p["id"]:(min(1000,p["stock"]) if p.get("stock_mode")=="tracked" else 1000 if p["stock"]>0 else 0) for p in d[PRODUCTS]}
            if any(q>stock[pid] for pid,q in combined.items()):raise ValueError("Inventario insuficiente.")
        ref="SRV-"+secrets.token_hex(8).upper();now=int(time.time())
        row={"ref":ref,"name":name,"phone":phone,"zone":zone,"note":note,"kind":kind,"plan":plan,"lines":lines,"estimate":total,"status":"Pendiente","created":now,"history":[{"status":"Pendiente","at":now}]}
        c.execute("INSERT INTO service_requests VALUES(?,?,?,?)",(ref,request_id,fingerprint,json.dumps(row,ensure_ascii=False)))
        return {"ref":ref}
def list_requests(c):
    return [json.loads(r[0]) for r in c.execute("SELECT data FROM service_requests ORDER BY rowid DESC LIMIT 500")]
def change(connect,x):
    ref=string(x.get("ref"),80);status=string(x.get("status"),30)
    with closing(connect()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT data FROM service_requests WHERE ref=?",(ref,)).fetchone()
        if not row:raise ValueError("Solicitud inexistente.")
        v=json.loads(row[0])
        if status not in STATUSES[v["status"]]:raise ValueError("Cambio no permitido.")
        v["status"]=status;v["history"].append({"status":status,"at":int(time.time())})
        c.execute("UPDATE service_requests SET data=? WHERE ref=?",(json.dumps(v,ensure_ascii=False),ref))
        return v
