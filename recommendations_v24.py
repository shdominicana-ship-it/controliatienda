"""V24: curated cross-sell and category suggestions; never asserts compatibility."""
import json

DEFAULT={"enabled":True,"automatic":True,"links":{}}
def init(c):
    c.execute("CREATE TABLE IF NOT EXISTS recommendation_config (id INTEGER PRIMARY KEY CHECK(id=1),revision INTEGER NOT NULL,data TEXT NOT NULL)")
    c.execute("INSERT OR IGNORE INTO recommendation_config VALUES(1,0,?)",(json.dumps(DEFAULT),))
def read(c):
    rev,raw=c.execute("SELECT revision,data FROM recommendation_config WHERE id=1").fetchone()
    return {"revision":rev,"data":json.loads(raw)}
def catalog(c):
    return json.loads(c.execute("SELECT data FROM settings WHERE id=1").fetchone()[0])["nexora-products-v2"]
def identity(p):
    return [p.get("name",""),p.get("sku",""),p.get("model","")]
def validate(c,x):
    if not isinstance(x,dict) or set(x)!=set(DEFAULT) or type(x["enabled"]) is not bool or type(x["automatic"]) is not bool or not isinstance(x["links"],dict) or len(x["links"])>10000:
        raise ValueError("Configuración de recomendaciones inválida.")
    products={str(p["id"]):p for p in catalog(c)}
    links={}
    for k,v in x["links"].items():
        if k not in products or not isinstance(v,list) or len(v)>8 or any(type(i) is not int or str(i) not in products or str(i)==k for i in v) or len(set(v))!=len(v):
            raise ValueError("Selecciona hasta ocho productos distintos y existentes.")
        if v:
            links[k]={"source":identity(products[k]),"targets":[{"id":i,"identity":identity(products[str(i)])} for i in v]}
    return {"enabled":x["enabled"],"automatic":x["automatic"],"links":links}
def resolve(c,x,public=False):
    products={str(p["id"]):p for p in catalog(c)}
    def eligible(p):return p is not None and (not public or p.get("active",True) and p.get("stock",0)>0)
    links={}
    for k,v in x["links"].items():
        p=products.get(k)
        if not eligible(p) or identity(p)!=v["source"]:continue
        targets=[]
        for t in v["targets"]:
            q=products.get(str(t["id"]))
            if eligible(q) and identity(q)==t["identity"]:targets.append(t["id"])
        if targets:links[k]=targets
    return {"enabled":x["enabled"],"automatic":x["automatic"],"links":links}
def admin(c):
    x=read(c);return {"revision":x["revision"],"data":resolve(c,x["data"])}
def public(c):
    return resolve(c,read(c)["data"],True)
def save(c,rev,x):
    if type(rev) is not int or rev<0:raise ValueError("Revisión inválida.")
    value=validate(c,x)
    cur=c.execute("UPDATE recommendation_config SET revision=revision+1,data=? WHERE id=1 AND revision=?",(json.dumps(value,ensure_ascii=False),rev))
    return admin(c) if cur.rowcount==1 else None
