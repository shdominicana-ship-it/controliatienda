"""V30: aggregate opt-in storefront counters and real delivered-product ranking."""
import json,re,time
from datetime import datetime,timezone,timedelta
from collections import Counter
import site_v15 as site
EVENTS=("page_view","product_view","add_to_cart","checkout_open","order_requested")
DEFAULT={"internal":False,"bestsellers":True,"ga_id":"","meta_id":"","social_image":"","seo_title_en":"","seo_description_en":""}
def init(c):
    c.execute("CREATE TABLE IF NOT EXISTS marketing_config(id INTEGER PRIMARY KEY CHECK(id=1),revision INTEGER NOT NULL,data TEXT NOT NULL)")
    c.execute("INSERT OR IGNORE INTO marketing_config VALUES(1,0,?)",(json.dumps(DEFAULT),))
    c.execute("CREATE TABLE IF NOT EXISTS marketing_counts(day TEXT NOT NULL,event TEXT NOT NULL,count INTEGER NOT NULL,PRIMARY KEY(day,event))")
def read(c):
    rev,raw=c.execute("SELECT revision,data FROM marketing_config WHERE id=1").fetchone()
    return {"revision":rev,"data":json.loads(raw)}
def save(c,x):
    rev=x.get("revision");d=x.get("data")
    if type(rev) is not int or rev<0 or not isinstance(d,dict) or set(d)!=set(DEFAULT):raise ValueError("Configuración inválida.")
    if any(type(d[k]) is not bool for k in ("internal","bestsellers")):raise ValueError("Estado inválido.")
    v={**d,"ga_id":site.text(d["ga_id"],25),"meta_id":site.text(d["meta_id"],25),"social_image":site.url(d["social_image"]),"seo_title_en":site.text(d["seo_title_en"],100),"seo_description_en":site.text(d["seo_description_en"],300)}
    if v["ga_id"] and not re.fullmatch(r"G-[A-Z0-9]{4,20}",v["ga_id"]):raise ValueError("ID de GA4 inválido.")
    if v["meta_id"] and not re.fullmatch(r"[0-9]{5,25}",v["meta_id"]):raise ValueError("ID de Meta Pixel inválido.")
    cur=c.execute("UPDATE marketing_config SET revision=revision+1,data=? WHERE id=1 AND revision=?",(json.dumps(v,ensure_ascii=False),rev))
    return read(c) if cur.rowcount else None
def day():
    return datetime.now(timezone(timedelta(hours=-4))).date()
def event(c,x):
    if not isinstance(x,dict) or set(x)!={"event","consent"} or x.get("consent") is not True or x.get("event") not in EVENTS:raise ValueError("Evento no autorizado.")
    if not read(c)["data"]["internal"]:return False
    today=day()
    c.execute("DELETE FROM marketing_counts WHERE day<?",((today-timedelta(days=89)).isoformat(),))
    c.execute("INSERT INTO marketing_counts VALUES(?,?,1) ON CONFLICT(day,event) DO UPDATE SET count=count+1",(today.isoformat(),x["event"]))
    return True
def ranking(c):
    d=json.loads(c.execute("SELECT data FROM settings WHERE id=1").fetchone()[0])
    products={p["id"]:p for p in d["nexora-products-v2"] if p.get("active",True)}
    counts=Counter()
    for (raw,) in c.execute("SELECT data FROM cod_orders"):
        o=json.loads(raw)
        if o["status"]!="Entregado" or o["payment"]!="Recibido":continue
        for l in o["lines"]:
            p=products.get(l["id"])
            if p and p["name"]==l["name"]:counts[l["id"]]+=l["qty"]
    return [{"id":pid,"name":products[pid]["name"],"units":qty} for pid,qty in sorted(counts.items(),key=lambda x:(-x[1],x[0]))]
def public(c):
    d=read(c)["data"]
    return {"internal":d["internal"],"bestsellers":[x["id"] for x in ranking(c)[:100]] if d["bestsellers"] else [],"seo_title_en":d["seo_title_en"],"seo_description_en":d["seo_description_en"]}
def report(c):
    start=(day()-timedelta(days=29)).isoformat()
    rows=[{"day":d,"event":e,"count":n} for d,e,n in c.execute("SELECT day,event,count FROM marketing_counts WHERE day>=? ORDER BY day,event",(start,))]
    counts={e:sum(r["count"] for r in rows if r["event"]==e) for e in EVENTS}
    return {"counts":counts,"days":rows,"ranking":ranking(c)[:100]}
