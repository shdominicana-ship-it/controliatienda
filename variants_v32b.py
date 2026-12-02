"""Variant families: individual sellable SKU rows, one public catalogue family.
Existing orders keep their original numeric IDs. Never change variant identity.
"""
import re,unicodedata

PRODUCTS="nexora-products-v2"
COLORS=("Blanco","Negro","Gris oscuro","Dorado")
def clean(v,n):
    if not isinstance(v,str) or not v.strip() or v!=v.strip() or len(v)>n or any(ord(ch)<32 for ch in v):
        raise ValueError("Texto de variante inválido.")
    return v
def normalized(v):
    return unicodedata.normalize("NFC",v).casefold()
def group(p):
    return p.get("variant_group")
def label(p):
    return p["variant_title"]+" · "+" · ".join(v for v in p["variant_options"].values())
def validate(d):
    families={};skus={}
    for p in d[PRODUCTS]:
        if "variant_template_hidden" in p and (p["variant_template_hidden"] is not True or p.get("active") is not False or group(p)):
            raise ValueError("La ficha base de variantes debe permanecer oculta.")
        sku=p.get("sku","")
        if isinstance(sku,str) and sku.strip():
            skus.setdefault(normalized(sku.strip()),[]).append(p)
        metadata={"variant_group","variant_title","variant_options","variant_type"}
        if not (metadata & p.keys()):continue
        if not metadata<=p.keys():raise ValueError("Completa los datos de variante.")
        g=group(p)
        if not isinstance(g,str) or not re.fullmatch(r"[a-f0-9]{32}",g):raise ValueError("Familia de variantes inválida.")
        title=clean(p["variant_title"],80)
        t=p["variant_type"]
        if t not in ("switch","custom"):raise ValueError("Tipo de variante inválido.")
        opts=p["variant_options"]
        if not isinstance(opts,dict) or not 1<=len(opts)<=4:raise ValueError("Define de uno a cuatro atributos.")
        keys=tuple(opts)
        for k,v in opts.items():clean(k,24);clean(v,40)
        if len({normalized(k) for k in keys})!=len(keys):raise ValueError("Atributos repetidos.")
        if t=="switch":
            if keys!=("Botones","Color") or opts["Botones"] not in ("1","2","3","4") or opts["Color"] not in COLORS:raise ValueError("Configura botones y color existentes.")
        clean(sku,100)
        if p["name"]!=label(p) or len(p["name"])>120:raise ValueError("Nombre de variante inconsistente o demasiado largo.")
        if p["price"]<=0:raise ValueError("Indica un precio válido para cada variante.")
        shared=(title,p["brand"],p["cat"],p.get("sub",""),("" if p["brand"]=="MOES" else p.get("model","")),t,keys)
        combination=tuple(normalized(v) for v in opts.values())
        family=families.setdefault(g,{"shared":shared,"combinations":set()})
        if family["shared"]!=shared:raise ValueError("Marca, modelo, título y atributos deben coincidir dentro de una familia.")
        if combination in family["combinations"]:raise ValueError("Combinación de variante repetida.")
        family["combinations"].add(combination)
        if len(family["combinations"])>100:raise ValueError("Máximo 100 variantes por familia.")
    for sku,rows in skus.items():
        if len(rows)>1 and any(group(p) for p in rows):raise ValueError("SKU de variante duplicado.")
def protect_identity(old,new):
    """A variant ID never changes meaning, including inactive rows."""
    current={p["id"]:p for p in new[PRODUCTS]}
    for p in old[PRODUCTS]:
        q=current.get(p["id"])
        if p.get('variant_template_hidden') and q and not q.get('variant_template_hidden'):
            raise ValueError('La ficha base no puede volver a publicarse como producto independiente.')
        if group(p):
            if not q:raise ValueError("No elimines variantes publicadas; puedes ocultarlas.")
            for k in ("variant_group","variant_title","variant_type","variant_options","sku","name","brand","model","cat","sub"):
                if p.get(k)!=q.get(k):raise ValueError("No cambies la identidad de una variante publicada; crea otra y oculta la anterior.")
        elif q and group(q):
            raise ValueError("No conviertas un ID existente en variante. Crea referencias nuevas y oculta la original.")
