"""V11 accounts, isolated from the legacy owner login. Local pilot."""
import hashlib, hmac, secrets, re, time, json, sqlite3
from contextlib import closing

def init(c):
    c.execute("CREATE TABLE IF NOT EXISTS accounts (id TEXT PRIMARY KEY, login TEXT UNIQUE NOT NULL, name TEXT NOT NULL, salt TEXT NOT NULL, digest TEXT NOT NULL, recovery TEXT NOT NULL, role TEXT NOT NULL, approval TEXT NOT NULL, enabled INTEGER NOT NULL)")
    c.execute("CREATE TABLE IF NOT EXISTS account_sessions (token TEXT PRIMARY KEY, account_id TEXT NOT NULL, csrf TEXT NOT NULL, expires INTEGER NOT NULL)")
    c.execute("CREATE TABLE IF NOT EXISTS account_audit (id INTEGER PRIMARY KEY, actor TEXT NOT NULL, action TEXT NOT NULL, target TEXT NOT NULL, at INTEGER NOT NULL)")
    c.execute("CREATE TABLE IF NOT EXISTS recovery_emails(account_id TEXT PRIMARY KEY, email TEXT NOT NULL UNIQUE)")
    c.execute("CREATE TABLE IF NOT EXISTS email_codes(account_id TEXT NOT NULL,purpose TEXT NOT NULL,email TEXT NOT NULL,digest TEXT NOT NULL,expires INTEGER NOT NULL,issued INTEGER NOT NULL,PRIMARY KEY(account_id,purpose))")
    c.execute("CREATE TABLE IF NOT EXISTS professional_profiles (account_id TEXT PRIMARY KEY REFERENCES accounts(id), data TEXT NOT NULL, submitted INTEGER NOT NULL)")
def professional_profile(x):
    if not isinstance(x,dict):raise ValueError("Completa la solicitud profesional.")
    def clean(k,n,required=True):
        v=x.get(k,"")
        if not isinstance(v,str) or len(v.strip())>n or (required and not v.strip()):raise ValueError("Revisa el campo "+k+".")
        return v.strip()
    kind=clean("type",30)
    if kind not in ("Integrador","Técnico instalador","Empresa","Distribuidor"):raise ValueError("Selecciona el tipo de negocio.")
    phone=clean("phone",30)
    if not re.fullmatch(r"[+0-9() -]{7,30}",phone) or len(re.sub(r"\D","",phone))<7:raise ValueError("Teléfono inválido.")
    email=clean("email",150)
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",email):raise ValueError("Correo inválido.")
    if x.get("consent") is not True:raise ValueError("Autoriza el contacto para evaluar tu solicitud.")
    return {"type":kind,"phone":phone,"email":email,"company":clean("company",120,False),"city":clean("city",100),"specialty":clean("specialty",200),"rnc":clean("rnc",30,False),"notes":clean("notes",600,False),"consent":True}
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
def create(connect,x,staff=False,require_profile=False):
    login=username(x.get("login"));name=x.get("name")
    if not isinstance(name,str) or not 1<=len(name.strip())<=100:raise ValueError("Nombre inválido.")
    role="orders" if staff else x.get("kind","retail")
    if role not in ("retail","professional","orders") or (role=="orders" and not staff):raise ValueError("Tipo inválido.")
    profile=professional_profile(x.get("profile")) if role=="professional" and (require_profile or "profile" in x) else None
    salt,digest=password(x.get("password"));code=secrets.token_urlsafe(32);aid=secrets.token_hex(16)
    try:
        with closing(connect()) as c,c:
            c.execute("INSERT INTO accounts VALUES(?,?,?,?,?,?,?,?,?)",(aid,login,name.strip(),salt,digest,key(code),role,"pending" if role=="professional" else "none",1))
            if profile is not None:c.execute("INSERT INTO professional_profiles VALUES(?,?,?)",(aid,json.dumps(profile,ensure_ascii=False),int(time.time())))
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
        c.execute("DELETE FROM account_sessions WHERE account_id=?",(row[0],));c.execute("DELETE FROM email_codes WHERE account_id=?",(row[0],));audit(c,row[0],"recover",row[0])
    return {"recovery_code":newcode}
def change_password(connect,aid,x):
    current=x.get("current_password");new=x.get("new_password")
    if not isinstance(current,str) or not 12<=len(current)<=128 or current==new:raise ValueError("Contraseña actual inválida o nueva contraseña repetida.")
    salt,digest=password(new)
    code=secrets.token_urlsafe(32)
    with closing(connect()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT salt,digest,enabled FROM accounts WHERE id=?",(aid,)).fetchone()
        if not row or not row[2] or not hmac.compare_digest(derive(current,row[0]),row[1]):raise ValueError("Contraseña actual incorrecta.")
        c.execute("UPDATE accounts SET salt=?,digest=?,recovery=? WHERE id=?",(salt,digest,key(code),aid))
        c.execute("DELETE FROM account_sessions WHERE account_id=?",(aid,))
        c.execute("DELETE FROM email_codes WHERE account_id=?",(aid,))
        audit(c,aid,"password_change",aid)
    return {"recovery_code":code}
def list_accounts(c):
    rows=[]
    for r in c.execute("SELECT a.id,a.login,a.name,a.role,a.approval,a.enabled,p.data,p.submitted FROM accounts a LEFT JOIN professional_profiles p ON p.account_id=a.id ORDER BY CASE WHEN a.approval='pending' THEN 0 ELSE 1 END,a.login LIMIT 1000"):
        row=dict(zip(("id","login","name","role","approval","enabled"),r[:6]))
        if r[6]:row.update(profile=json.loads(r[6]),submitted=r[7])
        rows.append(row)
    return rows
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
            if action=="disable":
                c.execute("DELETE FROM account_sessions WHERE account_id=?",(aid,));c.execute("DELETE FROM email_codes WHERE account_id=?",(aid,))
        else:raise ValueError("Operación inválida.")
        audit(c,"owner",action,aid)
        return get(c,aid)
def history(c,aid):
    return [o for (r,) in c.execute("SELECT data FROM cod_orders ORDER BY rowid DESC") if (o:=json.loads(r)).get("account_id")==aid][:100]
def audit_rows(c):
    return [dict(zip(("actor","action","target","at"),r)) for r in c.execute("SELECT actor,action,target,at FROM account_audit ORDER BY id DESC LIMIT 200")]
