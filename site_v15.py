"""V15 site configuration: explicit public fields, revisioned writes, safe plain text."""
import json,re
from urllib.parse import urlsplit
from html import escape

FLAGS=("categories","navigation_offers","favorites","compare","quotes","campaigns","registration")
SOCIALS=("instagram","facebook","youtube","tiktok")
POLICIES=("warranty","returns","privacy","delivery","terms","cookies")
DEFAULT={"seo_title":"","seo_description":"","accent":"","header":"#ffffff","footer":"#101d32","socials":{k:("https://www.instagram.com/controliaRD/" if k=="instagram" else "") for k in SOCIALS},"policies":{k:"" for k in POLICIES},"faq":[],"flags":{k:True for k in FLAGS},"menu_order":[],"hidden_menu":[]}
ADDRESS="Calle Núñez de Cáceres No. 22, Plaza 2B, San Gerónimo, D.N., República Dominicana"
SUPPORT="18297584030"
DEFAULT["address"]=ADDRESS
DEFAULT["support_whatsapp"]=SUPPORT
DEFAULT["policies_en"]={k:"" for k in POLICIES}
def normalize(x):
    return {**DEFAULT,**x,"policies":{**DEFAULT["policies"],**x.get("policies",{})},"policies_en":{**DEFAULT["policies_en"],**x.get("policies_en",{})}}
def init(c):
    c.execute("CREATE TABLE IF NOT EXISTS site_config (id INTEGER PRIMARY KEY CHECK(id=1), revision INTEGER NOT NULL, data TEXT NOT NULL)")
    c.execute("INSERT OR IGNORE INTO site_config VALUES(1,0,?)",(json.dumps(DEFAULT),))
def text(v,maxlen):
    if not isinstance(v,str) or len(v)>maxlen:raise ValueError("Texto inválido o demasiado largo.")
    return v.strip()
def url(v):
    v=text(v,500)
    if not v:return ""
    p=urlsplit(v)
    if p.scheme!="https" or not p.hostname or p.username or p.password or any(ch.isspace() for ch in v) or "\\" in v:raise ValueError("Enlace HTTPS inválido.")
    return v
def color(v):
    if not isinstance(v,str) or not re.fullmatch(r"#[a-fA-F0-9]{6}",v):raise ValueError("Color inválido.")
    return v
def read(c):
    rev,raw=c.execute("SELECT revision,data FROM site_config WHERE id=1").fetchone()
    return {"revision":rev,"data":normalize(json.loads(raw))}
def validate(c,x):
    if not isinstance(x,dict) or set(x)!=set(DEFAULT):raise ValueError("Configuración inválida.")
    support=text(x["support_whatsapp"],20)
    if support and not re.fullmatch(r"[1-9]\d{7,14}",support):raise ValueError("WhatsApp de soporte inválido.")
    for k,keys in (("flags",FLAGS),("socials",SOCIALS),("policies",POLICIES),("policies_en",POLICIES)):
        if not isinstance(x[k],dict) or set(x[k])!=set(keys):raise ValueError("Campos inválidos: "+k)
    if not all(type(v) is bool for v in x["flags"].values()):raise ValueError("Estado inválido.")
    faq=x["faq"]
    if not isinstance(faq,list) or len(faq)>30:raise ValueError("Máximo 30 preguntas.")
    questions=[]
    for q in faq:
        if not isinstance(q,dict) or set(q)!={"question","answer"}:raise ValueError("Pregunta inválida.")
        a=text(q["question"],200);b=text(q["answer"],2000)
        if not a or not b:raise ValueError("Completa la pregunta y respuesta.")
        questions.append({"question":a,"answer":b})
    known={p["name"] for p in json.loads(c.execute("SELECT data FROM settings WHERE id=1").fetchone()[0])["nexora-cats-v3"]}
    menus={}
    for k in ("menu_order","hidden_menu"):
        v=x[k]
        if not isinstance(v,list) or len(v)>100 or not all(isinstance(a,str) and a in known for a in v) or len(v)!=len(set(v)):raise ValueError("Menú inválido; revisa categorías publicadas.")
        menus[k]=v
    return {"address":text(x["address"],300),"support_whatsapp":support,"policies_en":{k:text(x["policies_en"][k],12000) for k in POLICIES},"seo_title":text(x["seo_title"],100),"seo_description":text(x["seo_description"],300),"accent":color(x["accent"]) if x["accent"]!="" else "","header":color(x["header"]),"footer":color(x["footer"]),"socials":{k:url(x["socials"][k]) for k in SOCIALS},"policies":{k:text(x["policies"][k],12000) for k in POLICIES},"faq":questions,"flags":x["flags"],**menus}
def save(c,rev,x):
    if type(rev) is not int or rev<0:raise ValueError("Revisión inválida.")
    value=validate(c,x)
    cur=c.execute("UPDATE site_config SET revision=revision+1,data=? WHERE id=1 AND revision=?",(json.dumps(value,ensure_ascii=False),rev))
    return {"revision":rev+1,"data":value} if cur.rowcount==1 else None
def meta(cfg,indexable=False):
    # Pilot is never indexed; title and description are editable for later deployment.
    return ('' if indexable else '<meta name="robots" content="noindex,nofollow">')+('<meta name="description" content="'+escape(cfg["seo_description"],quote=True)+'">' if cfg["seo_description"] else '')
def title(cfg,identity):
    return escape(cfg["seo_title"] or str(identity.get("name","CONTROLIA"))+" | Tienda online",quote=True)
