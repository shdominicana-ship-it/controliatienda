"""V22: revisioned banner configuration; schedule uses Dominican local time."""
import json, re
from pathlib import Path
from datetime import datetime, timezone, timedelta
import site_v15 as site
import media_v16 as media

DEFAULT=json.loads(Path(__file__).with_name("banners-v22.json").read_text(encoding="utf-8"))
RD=timezone(timedelta(hours=-4))
def init(c):
    c.execute("CREATE TABLE IF NOT EXISTS banner_config (id INTEGER PRIMARY KEY CHECK(id=1), revision INTEGER NOT NULL, data TEXT NOT NULL)")
    c.execute("INSERT OR IGNORE INTO banner_config VALUES(1,0,?)",(json.dumps(DEFAULT,ensure_ascii=False),))
def read(c):
    rev,raw=c.execute("SELECT revision,data FROM banner_config WHERE id=1").fetchone()
    return {"revision":rev,"data":json.loads(raw)}
def date(v):
    if v=="":return v
    if not isinstance(v,str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}",v):raise ValueError("Fecha inválida.")
    datetime.fromisoformat(v)
    return v
def validate(c,x):
    if not isinstance(x,dict) or set(x)!={"seconds","banners"} or type(x["seconds"]) is not int or not 5<=x["seconds"]<=30:raise ValueError("Intervalo de 5 a 30 segundos.")
    rows=x["banners"]
    if not isinstance(rows,list) or len(rows)>12:raise ValueError("Máximo 12 banners.")
    d=json.loads(c.execute("SELECT data FROM settings WHERE id=1").fetchone()[0])
    cats={"Todas",*(p["name"] for p in d["nexora-cats-v3"])}
    products={str(p["id"]) for p in d["nexora-products-v2"] if p.get("active",True)}
    out=[]
    for row in rows:
        if not isinstance(row,dict) or set(row)!=set(DEFAULT["banners"][0]):raise ValueError("Campos de banner inválidos.")
        b={k:site.text(row[k],n) for k,n in (("kicker",70),("title",70),("accent",70),("desc",240),("cta",40),("credit",150),("value",100))}
        if not all(b[k] for k in ("title","desc","cta")):raise ValueError("Completa título, descripción y botón.")
        target=row["target"]
        if target=="category" and b["value"] in cats or target=="product" and b["value"] in products or target=="offers" and b["value"]=="":pass
        else:raise ValueError("Destino no disponible.")
        image=row["image"]
        if not isinstance(image,str) or not image:raise ValueError("Selecciona una foto.")
        if media.PATH.fullmatch(image):
            if media.get(c,image) is None:raise ValueError("Fotografía no disponible.")
        else:site.url(image)
        if type(row["enabled"]) is not bool:raise ValueError("Estado inválido.")
        start,end=date(row["start"]),date(row["end"])
        if start and end and start>=end:raise ValueError("La fecha final debe ser posterior al inicio.")
        out.append({**b,"target":target,"image":image,"enabled":row["enabled"],"start":start,"end":end})
    return {"seconds":x["seconds"],"banners":out}
def save(c,rev,x):
    if type(rev) is not int or rev<0:raise ValueError("Revisión inválida.")
    value=validate(c,x)
    cur=c.execute("UPDATE banner_config SET revision=revision+1,data=? WHERE id=1 AND revision=?",(json.dumps(value,ensure_ascii=False),rev))
    return {"revision":rev+1,"data":value} if cur.rowcount==1 else None
def public(c,now=None):
    x=read(c)["data"];now=(now or datetime.now(RD)).astimezone(RD).strftime("%Y-%m-%dT%H:%M")
    d=json.loads(c.execute("SELECT data FROM settings WHERE id=1").fetchone()[0])
    cats={"Todas",*(p["name"] for p in d["nexora-cats-v3"])}
    products={str(p["id"]) for p in d["nexora-products-v2"] if p.get("active",True)}
    rows=[b for b in x["banners"] if b["enabled"] and (not b["start"] or b["start"]<=now) and (not b["end"] or now<b["end"]) and (b["target"]=="offers" or b["target"]=="category" and b["value"] in cats or b["target"]=="product" and b["value"] in products)]
    return {"seconds":x["seconds"],"banners":rows}
