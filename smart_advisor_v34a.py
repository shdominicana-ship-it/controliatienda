"""Explicit, evidence-backed compatibility records. No protocol-based inference."""
import json, re, time, hashlib
from urllib.parse import urlsplit
import orders_v10 as cod

STATES=("compatible","requires","incompatible")
FIELDS=("id","name","brand","model","sku","variant_group","variant_options","protocols","platforms","voltage","hub","tech","datasheet","verified")
def signature(p):
    return hashlib.sha256(json.dumps({k:p.get(k) for k in FIELDS},sort_keys=True,ensure_ascii=False).encode()).hexdigest()
def catalog(c):
    return {p["id"]:p for p in cod.snapshot(c)[1][cod.PRODUCTS]}
def init(c):
    c.execute("CREATE TABLE IF NOT EXISTS smart_advisor(id INTEGER PRIMARY KEY CHECK(id=1), revision INTEGER NOT NULL, data TEXT NOT NULL)")
    c.execute("INSERT OR IGNORE INTO smart_advisor VALUES(1,0,?)",(json.dumps({"enabled":True,"rules":[]}),))
def read(c):
    rev,raw=c.execute("SELECT revision,data FROM smart_advisor WHERE id=1").fetchone()
    return {"revision":rev,"data":json.loads(raw)}
def string(v,n):
    if not isinstance(v,str) or not v.strip() or len(v)>n:raise ValueError("Completa los campos técnicos requeridos.")
    return v.strip()
def pair(x):
    if not isinstance(x,dict):raise ValueError("Solicitud inválida.")
    a=cod.integer(x.get("a"),1,2**53-1);b=cod.integer(x.get("b"),1,2**53-1)
    if a==b:raise ValueError("Selecciona dos referencias distintas.")
    return sorted([a,b])
def save(c,x):
    rev=cod.integer(x.get("revision"),0,2**53-1)
    old=read(c)
    if rev!=old["revision"]:return None
    d=x.get("data")
    if not isinstance(d,dict) or type(d.get("enabled")) is not bool or not isinstance(d.get("rules"),list) or len(d["rules"])>1000:raise ValueError("Configuración inválida.")
    products=catalog(c);seen=set();rules=[]
    previous={(r["a"],r["b"]):r for r in old["data"]["rules"]}
    for r in d["rules"]:
        a,b=pair(r)
        if (a,b) in seen or a not in products or b not in products:raise ValueError("Referencias inexistentes o regla duplicada.")
        seen.add((a,b));pa,pb=products[a],products[b]
        status=r.get("status")
        if status not in STATES:raise ValueError("Estado inválido.")
        evidence=string(r.get("evidence"),500)
        u=urlsplit(evidence)
        if u.scheme!="https" or not u.hostname or u.username or u.password:raise ValueError("Indica una fuente técnica HTTPS.")
        scope=string(r.get("scope"),400);conditions=string(r.get("conditions"),1000)
        if not all(isinstance(p.get("model"),str) and p["model"].strip() and isinstance(p.get("sku"),str) and p["sku"].strip() for p in (pa,pb)):raise ValueError("Registra modelo y SKU de ambas referencias antes de confirmar.")
        record={"a":a,"b":b,"status":status,"evidence":evidence,"scope":scope,"conditions":conditions}
        prev=previous.get((a,b))
        if prev and all(prev.get(k)==v for k,v in record.items()) and r.get("reverify") is not True:
            record.update(sig=prev["sig"],checked=prev["checked"])
        else:
            if r.get("reverify") is not True:raise ValueError("Confirma la revisión técnica de la regla nueva o modificada.")
            record.update(sig=[signature(pa),signature(pb)],checked=int(time.time()))
        rules.append(record)
    config={"enabled":d["enabled"],"rules":rules}
    c.execute("UPDATE smart_advisor SET revision=revision+1,data=? WHERE id=1 AND revision=?",(json.dumps(config,ensure_ascii=False),rev))
    return {"revision":rev+1,"data":config}
def check(c,x):
    a,b=pair(x);cfg=read(c)["data"]
    if not cfg["enabled"]:raise ValueError("Asesor no disponible.")
    ps=catalog(c);pa,pb=ps.get(a),ps.get(b)
    if not pa or not pb or not pa.get("active",True) or not pb.get("active",True):raise ValueError("Referencia no disponible.")
    unknown={"status":"unknown","scope":"","conditions":"No existe una verificación vigente para esta combinación. No asumas compatibilidad por compartir marca, protocolo o aplicación."}
    for r in cfg["rules"]:
        if (r["a"],r["b"])!=(a,b):continue
        if r["sig"]!=[signature(pa),signature(pb)]:return unknown
        return {k:r[k] for k in ("status","scope","conditions","evidence","checked")}
    return unknown
