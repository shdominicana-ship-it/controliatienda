"""V25: curated kits of existing products, no implicit discount or stock reservation."""
import json
import recommendations_v24 as rec
import promotions_v12 as promo

def init(c):
    c.execute("CREATE TABLE IF NOT EXISTS kit_config(id INTEGER PRIMARY KEY CHECK(id=1),revision INTEGER NOT NULL,data TEXT NOT NULL)")
    c.execute("INSERT OR IGNORE INTO kit_config VALUES(1,0,'[]')")
def read(c):
    rev,raw=c.execute("SELECT revision,data FROM kit_config WHERE id=1").fetchone()
    return {"revision":rev,"kits":json.loads(raw)}
def save(c,rev,rows):
    if type(rev) is not int or rev<0 or not isinstance(rows,list) or len(rows)>40:raise ValueError("Configuración inválida; máximo 40 kits.")
    known={p["id"]:p for p in rec.catalog(c)}
    old={k["id"]:k for k in read(c)["kits"]}
    out=[];seen=set()
    for k in rows:
        if not isinstance(k,dict):raise ValueError("Kit inválido.")
        kid=promo.identifier(k.get("id"))
        if kid in seen:raise ValueError("Kit duplicado.")
        seen.add(kid)
        items=k.get("items")
        if not isinstance(items,list) or not 2<=len(items)<=12:raise ValueError("Selecciona de 2 a 12 productos distintos.")
        lines=[];ids=set()
        for item in items:
            if not isinstance(item,dict):raise ValueError("Producto inválido.")
            pid=promo.number(item.get("id"),1,2**53-1);qty=promo.number(item.get("qty"),1,100)
            if pid in ids or pid not in known:raise ValueError("Producto duplicado o inexistente.")
            ids.add(pid);lines.append({"id":pid,"qty":qty,"identity":rec.identity(known[pid])})
        out.append({"id":kid,"name":promo.text(k.get("name"),100),"description":promo.text(k.get("description",""),500,True),"enabled":promo.flag(k.get("enabled")),"items":lines})
    cur=c.execute("UPDATE kit_config SET revision=revision+1,data=? WHERE id=1 AND revision=?",(json.dumps(out,ensure_ascii=False),rev))
    return read(c) if cur.rowcount else None
def public(c):
    known={p["id"]:p for p in rec.catalog(c)}
    result=[]
    for k in read(c)["kits"]:
        if not k["enabled"]:continue
        if not all(i["id"] in known and known[i["id"]].get("active",True) and known[i["id"]]["stock"]>0 and (known[i["id"]].get("stock_mode")!="tracked" or known[i["id"]]["stock"]>=i["qty"]) and rec.identity(known[i["id"]])==i["identity"] for i in k["items"]):continue
        result.append({"id":k["id"],"name":k["name"],"description":k["description"],"items":[{"id":i["id"],"qty":i["qty"]} for i in k["items"]]})
    return result
