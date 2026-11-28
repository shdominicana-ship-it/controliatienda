"""Binary JPEG storage, separate from catalog JSON, included in SQLite backups."""
import base64,binascii,hashlib,re

PATH=re.compile(r"/media/([a-f0-9]{64})\.jpg")
MAX=120000
def init(c):
    c.execute("CREATE TABLE IF NOT EXISTS product_media (digest TEXT PRIMARY KEY, jpeg BLOB NOT NULL)")
def store(c,data):
    if not isinstance(data,str) or not data.startswith("data:image/jpeg;base64,") or len(data)>160000:raise ValueError("JPEG comprimido inválido.")
    try:raw=base64.b64decode(data.split(",",1)[1],validate=True)
    except (ValueError,binascii.Error):raise ValueError("JPEG inválido.")
    if not 4<len(raw)<=MAX or not raw.startswith(b"\xff\xd8\xff") or not raw.endswith(b"\xff\xd9"):raise ValueError("JPEG inválido.")
    digest=hashlib.sha256(raw).hexdigest()
    c.execute("INSERT OR IGNORE INTO product_media VALUES(?,?)",(digest,raw))
    return "/media/"+digest+".jpg"
def get(c,path):
    m=PATH.fullmatch(path)
    if not m:return None
    row=c.execute("SELECT jpeg FROM product_media WHERE digest=?",(m[1],)).fetchone()
    return row[0] if row else None
def validate_refs(c,d):
    for p in d["nexora-products-v2"]:
        image=p.get("image","")
        if image.startswith("/media/") and get(c,image) is None:raise ValueError("La fotografía no existe en este servidor.")
