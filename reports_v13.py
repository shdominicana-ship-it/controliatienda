"""V13 commercial reporting; monetary values are integer DOP cents.
Sales are recognized only when delivered and marked paid. Never reconstruct historical costs.
"""
import json
from datetime import datetime, date, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP, ROUND_CEILING
from collections import defaultdict

RD=timezone(timedelta(hours=-4))
PRICE="controlia-store-commercial-v7"
PRODUCTS="nexora-products-v2"
def cents(v):
    if type(v) not in (int,float) or not 0<=v<=99999999:return None
    return int((Decimal(str(v))*100).quantize(Decimal("1"),rounding=ROUND_HALF_UP))
def commercial(d,pid):
    x=d.get(PRICE,{}).get(str(pid),{})
    return x if isinstance(x,dict) else {}
def cost(d,pid):return cents(commercial(d,pid).get("cost"))
def margin_target(d,pid):
    x=commercial(d,pid).get("minMargin")
    return Decimal(str(x)) if type(x) in (int,float) and 0<=x<=99 else None
def allocate(lines,discount):
    """Allocate merchandise discount proportionally using largest remainder."""
    total=sum(l["total"] for l in lines)
    if not total:return [0]*len(lines)
    shares=[divmod(l["total"]*discount,total) for l in lines]
    out=[q for q,r in shares]
    for i in sorted(range(len(lines)),key=lambda i:(-shares[i][1],i))[:discount-sum(out)]:out[i]+=1
    return out
def private_snapshot(d,lines,discount):
    pmap={p["id"]:p for p in d[PRODUCTS]}; rows=[]
    for l,a in zip(lines,allocate(lines,discount)):
        c=cost(d,l["id"]);target=margin_target(d,l["id"]);p=pmap[l["id"]]
        rows.append({"id":l["id"],"name":l["name"],"category":p["cat"],"qty":l["qty"],"net":l["total"]-a,"cost":None if c is None else c*l["qty"],"target":None if target is None else float(target)})
    return rows
def protected(d,lines,discount):
    """When a minimum is configured, reject a merchandise promotion that breaches it.
    Missing costs with configured target fail closed for added merchandise discounts.
    Freight margin is not inferred from customer charges.
    """
    if discount<=0:return True
    for l in private_snapshot(d,lines,discount):
        if l["target"] is None:continue
        if l["cost"] is None:return False
        if l["net"]<=0:
            if l["cost"]>0 or l["target"]>0:return False
        elif Decimal(l["net"]-l["cost"])*100<Decimal(str(l["target"]))*l["net"]:return False
    return True
def init(c):
    c.execute("CREATE TABLE IF NOT EXISTS order_cost_snapshots (ref TEXT PRIMARY KEY, data TEXT NOT NULL)")
def capture(c,ref,d,q):
    rows=private_snapshot(d,q["lines"],q.get("discount",0))
    c.execute("INSERT INTO order_cost_snapshots VALUES(?,?)",(ref,json.dumps(rows,ensure_ascii=False)))
def period(start,end):
    try:
        a=date.fromisoformat(start);b=date.fromisoformat(end)
        if a.isoformat()!=start or b.isoformat()!=end or b<a or (b-a).days>366:raise ValueError()
        t0=int(datetime.combine(a,datetime.min.time(),RD).timestamp())
        t1=int(datetime.combine(b+timedelta(days=1),datetime.min.time(),RD).timestamp())
    except (ValueError,TypeError,OverflowError):raise ValueError("Fechas inválidas; máximo 367 días.")
    return t0,t1
def report(c,start,end):
    t0,t1=period(start,end)
    d=json.loads(c.execute("SELECT data FROM settings WHERE id=1").fetchone()[0])
    totals={"paid_orders":0,"merchandise_net":0,"shipping_net":0,"collected":0,"discount":0,"known_cost":0,"known_revenue":0,"unknown_revenue":0,"unknown_orders":0,"pending_orders":0,"pending_total":0,"cancelled_orders":0}
    days=defaultdict(lambda:{"orders":0,"collected":0,"merchandise_net":0})
    products=defaultdict(lambda:{"qty":0,"net":0,"known_revenue":0,"known_cost":0,"unknown_revenue":0})
    categories=defaultdict(lambda:{"qty":0,"net":0,"known_revenue":0,"known_cost":0,"unknown_revenue":0})
    for raw,private in c.execute("SELECT o.data,s.data FROM cod_orders o LEFT JOIN order_cost_snapshots s ON s.ref=o.ref"):
        o=json.loads(raw)
        if o["status"]!="Cancelado" and o.get("payment")!="Recibido":
            totals["pending_orders"]+=1;totals["pending_total"]+=o["total"]
        if o["status"]=="Cancelado":
            if any(h["status"]=="Cancelado" and t0<=h["at"]<t1 for h in o["history"]):totals["cancelled_orders"]+=1
        if o["status"]!="Entregado" or o.get("payment")!="Recibido":continue
        delivered=o.get("paid_at") or next((h["at"] for h in reversed(o["history"]) if h["status"]=="Entregado"),None)
        if delivered is None or not t0<=delivered<t1:continue
        md=o.get("discount",0);sd=o.get("shipping_discount",0)
        net=o["subtotal"]-md;ship=o["shipping"]-sd
        totals["paid_orders"]+=1;totals["merchandise_net"]+=net;totals["shipping_net"]+=ship;totals["collected"]+=o["received"];totals["discount"]+=md+sd
        day=datetime.fromtimestamp(delivered,RD).date().isoformat();days[day]["orders"]+=1;days[day]["collected"]+=o["received"];days[day]["merchandise_net"]+=net
        rows=json.loads(private) if private else [{"id":l["id"],"name":l["name"],"category":"Sin registro histórico","qty":l["qty"],"net":l["total"]-a,"cost":None} for l,a in zip(o["lines"],allocate(o["lines"],md))]
        if any(l["cost"] is None for l in rows):totals["unknown_orders"]+=1
        for l in rows:
            k=str(l["id"]);p=products[k];p.update(id=l["id"],name=l["name"]);cat=categories[l["category"]]
            for r in (p,cat):
                r["qty"]+=l["qty"];r["net"]+=l["net"]
                if l["cost"] is None:r["unknown_revenue"]+=l["net"]
                else:r["known_cost"]+=l["cost"];r["known_revenue"]+=l["net"]
            if l["cost"] is None:totals["unknown_revenue"]+=l["net"]
            else:totals["known_cost"]+=l["cost"];totals["known_revenue"]+=l["net"]
    totals["known_gross_profit"]=totals["known_revenue"]-totals["known_cost"]
    inventory={"units":0,"known_value":0,"unknown_units":0,"low":[],"margins":[],"references":[]}
    for p in d[PRODUCTS]:
        x=commercial(d,p["id"]);c=cost(d,p["id"]);stock=p["stock"];inventory["units"]+=stock
        if c is None:inventory["unknown_units"]+=stock
        else:inventory["known_value"]+=c*stock
        threshold=x.get("minStock")
        if type(threshold) is int and stock<=threshold:inventory["low"].append({"name":p["name"],"stock":stock,"minimum":threshold})
        regular=cents(p["price"]);sale=cents(p.get("sale",0));pro=cents(p.get("proPrice"));effective=sale if sale and sale<regular else regular
        ref=cents(x.get("reference"));target=margin_target(d,p["id"])
        if ref is not None:inventory["references"].append({"name":p["name"],"price":effective,"reference":ref,"difference":ref-effective,"source":str(x.get("source",""))[:200],"date":str(x.get("referenceDate",""))[:30]})
        for label,value in [("Público",effective),("Profesional",min(pro,effective) if pro else effective)]:
            if target is not None and (c is None or (Decimal(value-c)*100<target*value) or (value==0 and target>0)):
                inventory["margins"].append({"name":p["name"],"tier":label,"price":value,"cost":c,"target":float(target),"margin":None if c is None or value==0 else round((value-c)*100/value,2)})
    return {"start":start,"end":end,"totals":totals,"days":[{"date":k,**v} for k,v in sorted(days.items())],"products":sorted(products.values(),key=lambda r:(-r["qty"],r["id"])),"categories":[{"category":k,**v} for k,v in sorted(categories.items())],"inventory":inventory}
