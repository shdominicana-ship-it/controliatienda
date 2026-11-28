"""V11 accounts, isolated from the legacy owner login. Local pilot."""
import hashlib, hmac, secrets, re, time, json, sqlite3
from contextlib import closing

def init(c):
    c.execute("CREATE TABLE IF NOT EXISTS accounts (id TEXT PRIMARY KEY, login TEXT UNIQUE NOT NULL, name TEXT NOT NULL, salt TEXT NOT NULL, digest TEXT NOT NULL, recovery TEXT NOT NULL, role TEXT NOT NULL, approval TEXT NOT NULL, enabled INTEGER NOT NULL)")
    c.execute("CREATE TABLE IF NOT EXISTS account_sessions (token TEXT PRIMARY KEY, account_id TEXT NOT NULL, csrf TEXT NOT NULL, expires INTEGER NOT NULL)")
    c.execute("CREATE TABLE IF NOT EXISTS account_audit (id INTEGER PRIMARY KEY, actor TEXT NOT NULL, action TEXT NOT NULL, target TEXT NOT NULL, at INTEGER NOT NULL)")
def key(v):return hashlib.sha256(v.encode()).hexdigest()
def password(v):
    if not isinstance(v,str) or not 12<=len(v)<=128:raise ValueError("Contraseña de 12 a 128 caracteres.")
    salt=secrets.token_hex(16)
    return salt,derive(v,salt)
def derive(v,salt):return hashlib.pbkdf2_hmac("sha256",v.encode(),bytes.fromhex(salt),600000).hex()
def username(v):
    if not isinstance(v,str) or not re.fullmatch(r"[a-zA-Z0-9._-]{4,60}",v.strip()):raise ValueError("Usuario de 4 a 60 letras, números, puntos, guiones o guion bajo.")
    return v.strip().lower()
def audit(c,actor,action,target):
    c.execute("INSERT INTO account_audit(actor,action,target,at) VALUES(?,?,?,?)",(actor,action,target,int(time.time())))
def create(connect,x,staff=False):
    login=username(x.get("login"));name=x.get("name")
    if not isinstance(name,str) or not 1<=len(name.strip())<=100:raise ValueError("Nombre inválido.")
    role="orders" if staff else x.get("kind","retail")
    if role not in ("retail","professional","orders") or (role=="orders" and not staff):raise ValueError("Tipo inválido.")
    salt,digest=password(x.get("password"));code=secrets.token_urlsafe(32);aid=secrets.token_hex(16)
    try:
        with closing(connect()) as c,c:
            c.execute("INSERT INTO accounts VALUES(?,?,?,?,?,?,?,?,?)",(aid,login,name.strip(),salt,digest,key(code),role,"pending" if role=="professional" else "none",1))
            audit(c,"owner" if staff else aid,"create",aid)
    except sqlite3.IntegrityError:raise ValueError("Usuario no disponible.")
    return {"login":login,"recovery_code":code}
def get(c,aid):
    row=c.execute("SELECT id,login,name,role,approval,enabled FROM accounts WHERE id=?",(aid,)).fetchone()
    return dict(zip(("id","login","name","role","approval","enabled"),row)) if row else None
def login(connect,x):
    u=username(x.get("login"));p=x.get("password")
    if not isinstance(p,str) or not 12<=len(p)<=128:raise ValueError("Credenciales inválidas.")
    with closing(connect()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT id,salt,digest,enabled FROM accounts WHERE login=?",(u,)).fetchone()
        actual=derive(p,row[1] if row else "00"*16)
        if not row or not hmac.compare_digest(actual,row[2]) or not row[3]:raise ValueError("Credenciales inválidas.")
        token=secrets.token_urlsafe(32);csrf=secrets.token_urlsafe(32)
        c.execute("DELETE FROM account_sessions WHERE expires<?",(int(time.time()),))
        c.execute("INSERT INTO account_sessions VALUES(?,?,?,?)",(key(token),row[0],csrf,int(time.time())+28800))
        return token
def session(connect,token):
    if not token or len(token)>100:return None
    with closing(connect()) as c:
        row=c.execute("SELECT account_id,csrf FROM account_sessions WHERE token=? AND expires>?",(key(token),int(time.time()))).fetchone()
        if not row:return None
        a=get(c,row[0])
        if not a or not a["enabled"]:return None
        return {**a,"csrf":row[1]}
def logout(connect,token):
    with closing(connect()) as c,c:c.execute("DELETE FROM account_sessions WHERE token=?",(key(token),))
def recover(connect,x):
    u=username(x.get("login"));code=x.get("code")
    if not isinstance(code,str) or not 30<=len(code)<=100:raise ValueError("Datos de recuperación inválidos.")
    salt,digest=password(x.get("password"));newcode=secrets.token_urlsafe(32)
    with closing(connect()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT id,recovery,enabled FROM accounts WHERE login=?",(u,)).fetchone()
        if not row or not row[2] or not hmac.compare_digest(key(code),row[1]):raise ValueError("Datos de recuperación inválidos.")
        c.execute("UPDATE accounts SET salt=?,digest=?,recovery=? WHERE id=?",(salt,digest,key(newcode),row[0]))
        c.execute("DELETE FROM account_sessions WHERE account_id=?",(row[0],));audit(c,row[0],"recover",row[0])
    return {"recovery_code":newcode}
def list_accounts(c):
    return [dict(zip(("id","login","name","role","approval","enabled"),r)) for r in c.execute("SELECT id,login,name,role,approval,enabled FROM accounts ORDER BY login LIMIT 1000")]
def change(connect,x):
    aid=x.get("id");action=x.get("action")
    if not isinstance(aid,str):raise ValueError("Cuenta inválida.")
    with closing(connect()) as c,c:
        c.execute("BEGIN IMMEDIATE");a=get(c,aid)
        if not a:raise ValueError("Cuenta inexistente.")
        if action in ("approved","rejected") and a["role"]=="professional":
            c.execute("UPDATE accounts SET approval=? WHERE id=?",(action,aid))
        elif action in ("enable","disable"):
            c.execute("UPDATE accounts SET enabled=? WHERE id=?",(int(action=="enable"),aid))
            if action=="disable":c.execute("DELETE FROM account_sessions WHERE account_id=?",(aid,))
        else:raise ValueError("Operación inválida.")
        audit(c,"owner",action,aid)
        return get(c,aid)
def history(c,aid):
    return [o for (r,) in c.execute("SELECT data FROM cod_orders ORDER BY rowid DESC") if (o:=json.loads(r)).get("account_id")==aid][:100]
def audit_rows(c):
    return [dict(zip(("actor","action","target","at"),r)) for r in c.execute("SELECT actor,action,target,at FROM account_audit ORDER BY id DESC LIMIT 200")]
