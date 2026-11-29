"""V28: explicitly saved carts; optional one-time manual reminder; seven-day retention."""
import json,re,secrets,time,hmac
from contextlib import closing

TTL=7*86400
DELAY=86400
def init(c):
    c.execute("CREATE TABLE IF NOT EXISTS saved_carts(ref TEXT PRIMARY KEY,request_id TEXT UNIQUE NOT NULL,fingerprint TEXT NOT NULL,token TEXT NOT NULL,created INTEGER NOT NULL,data TEXT NOT NULL)")
    purge(c)
def purge(c,now=None):
    now=int(time.time()) if now is None else now
    c.execute("DELETE FROM saved_carts WHERE created<=?",(now-TTL,))
def products(c):
    d=json.loads(c.execute("SELECT data FROM settings WHERE id=1").fetchone()[0])
    return {p["id"]:p for p in d["nexora-products-v2"] if p.get("active",True)}
def identity(p):return [p["name"],p.get("sku",""),p.get("model","")]
def save(connect,x):
    rid=x.get("request_id");items=x.get("items");reminder=x.get("reminder");phone=x.get("phone","")
    if not isinstance(rid,str) or not re.fullmatch(r"[a-zA-Z0-9_-]{16,80}",rid):raise ValueError("Referencia inválida.")
    if x.get("consent") is not True or type(reminder) is not bool:raise ValueError("Autoriza el guardado del carrito.")
    if not isinstance(phone,str) or len(phone)>30:raise ValueError("Teléfono inválido.")
    phone=phone.strip() if reminder else ""
    if reminder and (not re.fullmatch(r"[+0-9() -]{7,30}",phone) or not 10<=len(re.sub(r"\D","",phone))<=15):raise ValueError("Indica un teléfono válido para el recordatorio.")
    if not isinstance(items,list) or not 1<=len(items)<=100:raise ValueError("Carrito inválido.")
    fp=json.dumps({"items":items,"reminder":reminder,"phone":phone},sort_keys=True,ensure_ascii=False)
    with closing(connect()) as c,c:
        c.execute("BEGIN IMMEDIATE");purge(c)
        old=c.execute("SELECT ref,token,fingerprint,created FROM saved_carts WHERE request_id=?",(rid,)).fetchone()
        if old:
            if old[2]!=fp:raise ValueError("Referencia ya utilizada.")
            return {"ref":old[0],"code":old[1],"expires":old[3]+TTL}
        known=products(c);lines=[];seen=set()
        for i in items:
            if not isinstance(i,dict) or type(i.get("id")) is not int or type(i.get("qty")) is not int:raise ValueError("Artículo inválido.")
            pid=i["id"];q=i["qty"];p=known.get(pid)
            if not p or pid in seen or not 1<=q<=1000 or p["stock"]<=0 or (p.get("stock_mode")=="tracked" and q>p["stock"]):raise ValueError("Producto no disponible o duplicado.")
            seen.add(pid);lines.append({"id":pid,"qty":q,"identity":identity(p)})
        ref="CAR-"+secrets.token_hex(8).upper();token=secrets.token_hex(16);now=int(time.time())
        data={"lines":lines,"reminder":reminder,"phone":phone,"contacted":False,"created":now}
        c.execute("INSERT INTO saved_carts VALUES(?,?,?,?,?,?)",(ref,rid,fp,token,now,json.dumps(data,ensure_ascii=False)))
        return {"ref":ref,"code":token,"expires":now+TTL}
def find(c,x):
    ref=x.get("ref");code=x.get("code")
    if not isinstance(ref,str) or not isinstance(code,str):return None
    ref=ref.strip().upper();code=code.strip().lower()
    if not re.fullmatch(r"CAR-[A-F0-9]{16}",ref) or not re.fullmatch(r"[a-f0-9]{32}",code):return None
    row=c.execute("SELECT token,created,data FROM saved_carts WHERE ref=?",(ref,)).fetchone()
    if not row or row[1]+TTL<=int(time.time()) or not hmac.compare_digest(row[0],code):return None
    return ref,json.loads(row[2])
def view(c,x):
    r=find(c,x)
    if not r:return None
    ref,data=r;known=products(c);lines=[]
    for i in data["lines"]:
        p=known.get(i["id"]);valid=bool(p and identity(p)==i["identity"] and p["stock"]>0 and (p.get("stock_mode")!="tracked" or p["stock"]>=i["qty"]))
        lines.append({"id":i["id"],"name":i["identity"][0],"qty":i["qty"],"available":valid})
    return {"ref":ref,"items":lines,"expires":data["created"]+TTL,"reminder":data["reminder"]}
def delete(c,x):
    r=find(c,x)
    if not r:return False
    c.execute("DELETE FROM saved_carts WHERE ref=?",(r[0],));return True
def purchased(c,x,lines):
    # Only close a saved cart when the buyer supplies the private code and all saved items were bought.
    if not isinstance(x,dict):return
    r=find(c,x)
    if not r:return
    known=products(c);bought={i["id"]:i["qty"] for i in lines}
    if all(bought.get(i["id"],0)>=i["qty"] and i["id"] in known and identity(known[i["id"]])==i["identity"] for i in r[1]["lines"]):
        c.execute("DELETE FROM saved_carts WHERE ref=?",(r[0],))
def reminders(c):
    now=int(time.time());purge(c,now);out=[]
    for ref,raw in c.execute("SELECT ref,data FROM saved_carts WHERE created<=? ORDER BY created DESC LIMIT 500",(now-DELAY,)):
        d=json.loads(raw)
        if d["reminder"] and not d["contacted"]:out.append({"ref":ref,"phone":d["phone"],"created":d["created"],"items":[{"name":i["identity"][0],"qty":i["qty"]} for i in d["lines"]]})
    return out
def contacted(c,ref):
    now=int(time.time());purge(c,now)
    row=c.execute("SELECT created,data FROM saved_carts WHERE ref=?",(ref,)).fetchone()
    if not row or row[0]>now-DELAY:raise ValueError("Carrito no disponible para recordatorio.")
    d=json.loads(row[1])
    if not d["reminder"] or d["contacted"]:raise ValueError("Recordatorio no autorizado o ya registrado.")
    d["contacted"]=True;d["phone"]=""
    # Remove phone from the retry fingerprint too, disallow replays of contacted records.
    c.execute("UPDATE saved_carts SET data=?,fingerprint='' WHERE ref=?",(json.dumps(d,ensure_ascii=False),ref))
    return {"ok":True}
