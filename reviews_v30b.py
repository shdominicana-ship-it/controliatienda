"""V30B: verified order reviews, transparent moderation and immutable original."""
import json,re,time,secrets
import orders_v10 as cod

def init(c):
    c.execute("CREATE TABLE IF NOT EXISTS product_reviews(id TEXT PRIMARY KEY,order_ref TEXT NOT NULL,product_id INTEGER NOT NULL,revision INTEGER NOT NULL,data TEXT NOT NULL,UNIQUE(order_ref,product_id))")
    c.execute("CREATE INDEX IF NOT EXISTS review_product ON product_reviews(product_id)")
    c.execute("CREATE TABLE IF NOT EXISTS review_audit(id INTEGER PRIMARY KEY,review_id TEXT NOT NULL,revision INTEGER NOT NULL,data TEXT NOT NULL,at INTEGER NOT NULL)")
def catalog(c):
    return {p["id"]:p for p in cod.snapshot(c)[1][cod.PRODUCTS] if p.get("active",True)}
def eligible(c,ref):
    row=c.execute("SELECT data FROM cod_orders WHERE ref=?",(ref,)).fetchone()
    if not row:return []
    o=json.loads(row[0])
    if o["status"]!="Entregado" or o["payment"]!="Recibido":return []
    known=catalog(c)
    return [{"id":l["id"],"name":l["name"]} for l in o["lines"] if l["id"] in known and known[l["id"]]["name"]==l["name"] and not c.execute("SELECT 1 FROM product_reviews WHERE order_ref=? AND product_id=?",(ref,l["id"])).fetchone()]
def submit(c,x,ref):
    pid=cod.integer(x.get("product_id"),1,2**53-1)
    if not any(p["id"]==pid for p in eligible(c,ref)):raise ValueError("Producto no elegible o ya valorado.")
    if x.get("consent") is not True:raise ValueError("Autoriza publicar tu opinión y alias.")
    name=cod.string(x.get("alias"),50)
    rating=cod.integer(x.get("rating"),1,5);comment=cod.string(x.get("comment"),1500)
    p=catalog(c)[pid];rid=secrets.token_hex(16);now=int(time.time())
    d={"id":rid,"product_id":pid,"identity":[p["name"],p.get("sku",""),p.get("model","")],"alias":name,"original":{"rating":rating,"comment":comment},"comment":comment,"status":"pending","reply":"","reason":"","created":now}
    c.execute("INSERT INTO product_reviews VALUES(?,?,?,?,?)",(rid,ref,pid,0,json.dumps(d,ensure_ascii=False)))
    return {"id":rid,"status":"pending"}
def moderate(c,x):
    rid=cod.string(x.get("id"),32);rev=cod.integer(x.get("revision"),0,2**53-1)
    row=c.execute("SELECT revision,data FROM product_reviews WHERE id=?",(rid,)).fetchone()
    if not row:raise ValueError("Opinión inexistente.")
    if row[0]!=rev:return None
    d=json.loads(row[1]);status=x.get("status")
    if status not in ("pending","published","hidden"):raise ValueError("Estado inválido.")
    comment=cod.string(x.get("comment"),1500);reply=cod.string(x.get("reply",""),1500,False)
    reason=cod.string(x.get("reason",""),300,False)
    if comment!=d["comment"] or status=="hidden" or d["status"]=="hidden" and status!="hidden":
        if not reason:raise ValueError("Indica el motivo de la edición u ocultación.")
    # Ratings are the buyer's own evaluation, never overwritten by staff.
    if "rating" in x and x["rating"]!=d["original"]["rating"]:raise ValueError("La puntuación original pertenece al comprador.")
    c.execute("INSERT INTO review_audit(review_id,revision,data,at) VALUES(?,?,?,?)",(rid,rev,row[1],int(time.time())))
    d.update(status=status,comment=comment,reply=reply,reason=reason)
    c.execute("UPDATE product_reviews SET revision=revision+1,data=? WHERE id=? AND revision=?",(json.dumps(d,ensure_ascii=False),rid,rev))
    return {**d,"revision":rev+1}
def admin(c):
    return [{**json.loads(raw),"revision":rev,"audit":[{"revision":r,"data":json.loads(v),"at":t} for r,v,t in c.execute("SELECT revision,data,at FROM review_audit WHERE review_id=? ORDER BY revision DESC LIMIT 20",(rid,))]} for rid,rev,raw in c.execute("SELECT id,revision,data FROM product_reviews ORDER BY rowid DESC LIMIT 200")]
def public(c,pid):
    known=catalog(c);p=known.get(pid)
    if not p:return {"count":0,"average":None,"reviews":[]}
    group=p.get("variant_group")
    members={k:v for k,v in known.items() if v.get("variant_group")==group} if group else {pid:p}
    count=total=0;items=[]
    placeholders=",".join("?" for _ in members)
    for product_id,raw in c.execute("SELECT product_id,data FROM product_reviews WHERE product_id IN ("+placeholders+") ORDER BY rowid DESC",tuple(members)):
        variant=members[product_id]
        identity=[variant["name"],variant.get("sku",""),variant.get("model","")]
        d=json.loads(raw)
        if d["status"]!="published" or d["identity"]!=identity:continue
        rating=d["original"]["rating"];count+=1;total+=rating
        if len(items)<50:
            item={"alias":d["alias"],"rating":rating,"comment":d["comment"],"edited":d["comment"]!=d["original"]["comment"],"reply":d["reply"],"created":d["created"]}
            if group:item["variant"]=variant["variant_options"]
            items.append(item)
    return {"count":count,"average":round(total/count,1) if count else None,"reviews":items,"family":bool(group)}
