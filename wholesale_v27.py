"""V27: private wholesale quote requests and commercial offers; no stock reservation."""
import json,re,secrets,time,hmac
from contextlib import closing
import orders_v10 as cod
import documents_v29b as documents

def init(c):
    documents.init(c)
    c.execute("CREATE TABLE IF NOT EXISTS wholesale_quotes(ref TEXT PRIMARY KEY,request_id TEXT UNIQUE NOT NULL,fingerprint TEXT NOT NULL,token TEXT NOT NULL,revision INTEGER NOT NULL,data TEXT NOT NULL)")
def create(connect,x,aid=None):
    rid=cod.string(x.get("request_id"),80)
    if not re.fullmatch(r"[a-zA-Z0-9_-]{16,80}",rid):raise ValueError("Referencia inválida.")
    if x.get("consent") is not True:raise ValueError("Autoriza el contacto para esta cotización.")
    name=cod.string(x.get("name"),100);company=cod.string(x.get("company",""),120,False)
    phone=cod.string(x.get("phone"),30);email=cod.string(x.get("email",""),120,False)
    if not re.fullmatch(r"[+0-9() -]{7,30}",phone) or len(re.sub(r"\D","",phone))<7:raise ValueError("Teléfono inválido.")
    if email and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",email):raise ValueError("Correo inválido.")
    note=cod.string(x.get("note",""),1000,False)
    items=x.get("items")
    if not isinstance(items,list) or len(items)>50 or not items and not note:raise ValueError("Indica los productos o describe tu necesidad.")
    fp=json.dumps({"request":x,"account_id":aid},sort_keys=True,ensure_ascii=False)
    with closing(connect()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        old=c.execute("SELECT ref,fingerprint,token FROM wholesale_quotes WHERE request_id=?",(rid,)).fetchone()
        if old:
            if old[1]!=fp:raise ValueError("Referencia ya utilizada.")
            return {"ref":old[0],"code":old[2]}
        _,d=cod.snapshot(c);known={p["id"]:p for p in d[cod.PRODUCTS] if p.get("active",True)}
        lines=[];seen=set()
        for i in items:
            if not isinstance(i,dict):raise ValueError("Artículo inválido.")
            pid=cod.integer(i.get("id"),1,2**53-1);qty=cod.integer(i.get("qty"),1,10000);p=known.get(pid)
            if not p or pid in seen:raise ValueError("Artículo inexistente, oculto o repetido.")
            seen.add(pid);lines.append({"id":pid,"name":p["name"],"sku":p.get("sku",""),"model":p.get("model",""),"qty":qty})
        ref="COT-"+secrets.token_hex(8).upper();token=secrets.token_hex(16);now=int(time.time())
        data={"ref":ref,"name":name,"company":company,"phone":phone,"email":email,"note":note,"account_id":aid,"items":lines,"status":"Solicitada","offer":None,"created":now,"history":[{"status":"Solicitada","at":now}]}
        c.execute("INSERT INTO wholesale_quotes VALUES(?,?,?,?,?,?)",(ref,rid,fp,token,0,json.dumps(data,ensure_ascii=False)))
        return {"ref":ref,"code":token}
def list_admin(c):
    return [{**json.loads(raw),"revision":rev} for rev,raw in c.execute("SELECT revision,data FROM wholesale_quotes ORDER BY rowid DESC LIMIT 500")]
def view(c,x):
    ref=x.get("ref");code=x.get("code")
    if not isinstance(ref,str) or not isinstance(code,str):raise ValueError("Datos inválidos.")
    ref=ref.strip().upper();code=code.strip().lower()
    if not re.fullmatch(r"COT-[A-F0-9]{16}",ref) or not re.fullmatch(r"[a-f0-9]{32}",code):return None
    row=c.execute("SELECT token,revision,data FROM wholesale_quotes WHERE ref=?",(ref,)).fetchone()
    if not row or not hmac.compare_digest(row[0],code):return None
    q=json.loads(row[2]);offer=q["offer"];expired=bool(offer and offer["expires"]<=int(time.time()))
    return {"ref":q["ref"],"status":q["status"],"items":q["items"],"offer":offer,"expired":expired,"revision":row[1],"history":q["history"]}
def update(c,x):
    ref=cod.string(x.get("ref"),30);rev=cod.integer(x.get("revision"),0,2**53-1)
    row=c.execute("SELECT revision,data FROM wholesale_quotes WHERE ref=?",(ref,)).fetchone()
    if not row:raise ValueError("Cotización inexistente.")
    if row[0]!=rev:return None
    q=json.loads(row[1]);action=x.get("action");now=int(time.time())
    if q["status"]=="Cerrada":raise ValueError("Cotización cerrada.")
    if action=="offer":
        if q["status"]=="Interés confirmado":raise ValueError("Cierra o revisa la solicitud antes de emitir otra oferta.")
        lines=x.get("lines")
        if not isinstance(lines,list) or not 1<=len(lines)<=50:raise ValueError("Agrega hasta 50 líneas de oferta.")
        normalized=[]
        for l in lines:
            if not isinstance(l,dict):raise ValueError("Línea inválida.")
            name=cod.string(l.get("name"),160);qty=cod.integer(l.get("qty"),1,10000);unit=cod.integer(l.get("unit"),0,10000000000)
            normalized.append({"name":name,"qty":qty,"unit":unit,"total":qty*unit})
        shipping=cod.integer(x.get("shipping"),0,1000000000)
        expires=cod.integer(x.get("expires"),now+60,now+366*86400)
        terms=cod.string(x.get("terms"),2000)
        subtotal=sum(l["total"] for l in normalized)
        if subtotal+shipping>10**14:raise ValueError("Importe demasiado alto.")
        q["offer"]={"document_issuer":documents.issuer(c),"lines":normalized,"subtotal":subtotal,"shipping":shipping,"total":subtotal+shipping,"expires":expires,"terms":terms,"issued":now}
        q["status"]="Cotizada"
    elif action=="review":
        if q["status"] not in ("Solicitada","Cotizada","Interés confirmado"):raise ValueError("Estado inválido.")
        q["offer"]=None;q["status"]="En revisión"
    elif action=="close":q["status"]="Cerrada"
    else:raise ValueError("Acción inválida.")
    q["history"].append({"status":q["status"],"at":now})
    c.execute("UPDATE wholesale_quotes SET revision=revision+1,data=? WHERE ref=? AND revision=?",(json.dumps(q,ensure_ascii=False),ref,rev))
    return {**q,"revision":rev+1}
def interest(c,x):
    q=view(c,x)
    if q is None:return None
    if q["status"]!="Cotizada" or q["expired"] or not q["offer"]:raise ValueError("Oferta no disponible; solicita una actualización.")
    if type(x.get("revision")) is not int or x["revision"]!=q["revision"]:raise ValueError("La oferta cambió; consulta nuevamente.")
    raw=c.execute("SELECT data FROM wholesale_quotes WHERE ref=?",(q["ref"],)).fetchone()[0]
    data=json.loads(raw);data["status"]="Interés confirmado";data["history"].append({"status":data["status"],"at":int(time.time())})
    c.execute("UPDATE wholesale_quotes SET revision=revision+1,data=? WHERE ref=?",(json.dumps(data,ensure_ascii=False),q["ref"]))
    return view(c,x)
