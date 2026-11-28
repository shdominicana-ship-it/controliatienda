"""V12 promotions. All prices and discount calculations use integer cents."""
import json, re, secrets, time

KINDS={"percent","fixed","shipping"}
MODES={"coupon","quantity","combo"}
def init(c):
    c.execute("CREATE TABLE IF NOT EXISTS promotions (id TEXT PRIMARY KEY, code TEXT UNIQUE, data TEXT NOT NULL)")
    c.execute("CREATE TABLE IF NOT EXISTS promotion_uses (ref TEXT PRIMARY KEY, promotion_id TEXT NOT NULL)")
    c.execute("CREATE INDEX IF NOT EXISTS promotion_uses_id ON promotion_uses(promotion_id)")
    c.execute("CREATE TABLE IF NOT EXISTS campaigns (id TEXT PRIMARY KEY, data TEXT NOT NULL)")
def text(v,n,optional=False):
    if not isinstance(v,str) or len(v)>n or (not optional and not v.strip()):raise ValueError("Texto inválido.")
    return v.strip()
def number(v,lo,hi):
    if type(v) is not int or not lo<=v<=hi:raise ValueError("Número inválido.")
    return v
def flag(v):
    if type(v) is not bool:raise ValueError("Estado inválido.")
    return v
def window(x):
    start=number(x.get("start"),0,4102444800);end=number(x.get("end"),1,4102444800)
    if end<=start:raise ValueError("La fecha final debe ser posterior a la inicial.")
    return start,end
def identifier(v):
    if v is None:return secrets.token_hex(12)
    if not isinstance(v,str) or not re.fullmatch(r"[a-f0-9]{24}",v):raise ValueError("ID inválido.")
    return v
def coupon(v):
    v=text(v,32,True).upper()
    if v and not re.fullmatch(r"[A-Z0-9_-]{3,32}",v):raise ValueError("Código de cupón inválido.")
    return v
def active(p,now):
    return p["enabled"] and p["start"]<=now<p["end"]
def used(c,pid):
    return c.execute("SELECT count(*) FROM promotion_uses WHERE promotion_id=?",(pid,)).fetchone()[0]
def products(c):
    d=json.loads(c.execute("SELECT data FROM settings WHERE id=1").fetchone()[0])
    return {p["id"] for p in d["nexora-products-v2"]}
def save(c,x):
    pid=identifier(x.get("id"));name=text(x.get("name"),100);mode=x.get("mode");kind=x.get("kind")
    if mode not in MODES or kind not in KINDS:raise ValueError("Tipo de promoción inválido.")
    code=coupon(x.get("code","")) if mode=="coupon" else ""
    if mode=="coupon" and not code:raise ValueError("Indica el código del cupón.")
    start,end=window(x);enabled=flag(x.get("enabled"))
    amount=0 if kind=="shipping" else number(x.get("amount"),1,100 if kind=="percent" else 100000000)
    minimum=number(x.get("minimum",0),0,1000000000)
    limit=x.get("limit")
    if limit is not None:number(limit,1,1000000)
    requirements=x.get("requirements",[])
    if not isinstance(requirements,list) or len(requirements)>20:raise ValueError("Requisitos inválidos.")
    if (mode=="coupon" and requirements) or (mode=="quantity" and len(requirements)!=1) or (mode=="combo" and len(requirements)<2):raise ValueError("Requisitos incompatibles con el tipo.")
    seen=set();known=products(c);normalized=[]
    for r in requirements:
        if not isinstance(r,dict):raise ValueError("Requisito inválido.")
        product=number(r.get("id"),1,2**53-1);qty=number(r.get("qty"),1,1000)
        if product in seen or product not in known:raise ValueError("Producto inexistente o duplicado.")
        seen.add(product);normalized.append({"id":product,"qty":qty})
    p={"id":pid,"name":name,"mode":mode,"kind":kind,"code":code,"amount":amount,"minimum":minimum,"limit":limit,"requirements":normalized,"start":start,"end":end,"enabled":enabled}
    conflict=c.execute("SELECT id FROM promotions WHERE code=? AND id<>?",(code,pid)).fetchone() if code else None
    if conflict:raise ValueError("Código ya registrado.")
    c.execute("INSERT INTO promotions VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET code=excluded.code,data=excluded.data",(pid,code or None,json.dumps(p,ensure_ascii=False)))
    return p
def list_admin(c):
    return [{**p,"used":used(c,p["id"])} for (r,) in c.execute("SELECT data FROM promotions ORDER BY rowid DESC") if (p:=json.loads(r))]
def eligible(c,p,lines,subtotal,now):
    if not active(p,now) or subtotal<p["minimum"] or (p["limit"] is not None and used(c,p["id"])>=p["limit"]):return False
    q={l["id"]:l["qty"] for l in lines}
    return all(q.get(r["id"],0)>=r["qty"] for r in p["requirements"])
def discount(p,subtotal,shipping):
    if p["kind"]=="shipping":return 0,shipping
    if p["kind"]=="fixed":return min(subtotal,p["amount"]),0
    return min(subtotal,(subtotal*p["amount"]+50)//100),0
def choose(c,lines,subtotal,shipping,code="",now=None,guard=None):
    now=int(time.time()) if now is None else now
    code=coupon(code)
    ps=[json.loads(r[0]) for r in c.execute("SELECT data FROM promotions WHERE code=?" if code else "SELECT data FROM promotions WHERE code IS NULL",(code,) if code else ())]
    options=[]
    for p in ps:
        if eligible(c,p,lines,subtotal,now):
            md,sd=discount(p,subtotal,shipping)
            if md+sd>0 and (guard is None or guard(md)):options.append((md+sd,p["id"],p,md,sd))
    if not options:
        if code:raise ValueError("Cupón no aplicable, vencido o agotado.")
        return None,0,0
    _,_,p,md,sd=max(options,key=lambda v:(v[0],v[1]))
    return {"id":p["id"],"name":p["name"],"code":p["code"]},md,sd
def redeem(c,ref,p):
    if p:c.execute("INSERT INTO promotion_uses VALUES(?,?)",(ref,p["id"]))
def release(c,ref):
    c.execute("DELETE FROM promotion_uses WHERE ref=?",(ref,))
def save_campaign(c,x):
    cid=identifier(x.get("id"));start,end=window(x)
    pids=x.get("products",[])
    if not isinstance(pids,list) or len(pids)>12:raise ValueError("Máximo 12 productos destacados.")
    known=products(c);seen=set()
    for p in pids:
        number(p,1,2**53-1)
        if p not in known or p in seen:raise ValueError("Producto inexistente o duplicado.")
        seen.add(p)
    v={"id":cid,"title":text(x.get("title"),100),"body":text(x.get("body",""),300,True),"start":start,"end":end,"enabled":flag(x.get("enabled")),"countdown":flag(x.get("countdown")),"products":pids}
    c.execute("INSERT INTO campaigns VALUES(?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data",(cid,json.dumps(v,ensure_ascii=False)))
    return v
def campaigns(c,public=False):
    rows=[json.loads(r[0]) for r in c.execute("SELECT data FROM campaigns ORDER BY rowid DESC")]
    if not public:return rows
    now=int(time.time())
    return [r for r in rows if active(r,now)][:5]
