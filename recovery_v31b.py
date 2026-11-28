"""V31B: optional verified recovery email, TLS SMTP and one-use hashed codes."""
import os,re,secrets,time,hmac,smtplib,ssl
from email.message import EmailMessage
from contextlib import closing
import accounts_v11 as accounts

def init(c):
    c.execute("CREATE TABLE IF NOT EXISTS recovery_emails(account_id TEXT PRIMARY KEY, email TEXT NOT NULL UNIQUE)")
    c.execute("CREATE TABLE IF NOT EXISTS email_codes(account_id TEXT NOT NULL,purpose TEXT NOT NULL,email TEXT NOT NULL,digest TEXT NOT NULL,expires INTEGER NOT NULL,issued INTEGER NOT NULL,PRIMARY KEY(account_id,purpose))")
def address(v):
    if not isinstance(v,str) or len(v)>150 or not re.fullmatch(r"[A-Za-z0-9.!#$%&'*+/=?^_\x60{|}~-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,63}",v.strip()):raise ValueError("Correo inválido.")
    return v.strip().lower()
def settings(env=None):
    env=os.environ if env is None else env
    if env.get("CONTROLIA_SMTP_ENABLED","0")!="1":return None
    host=env.get("CONTROLIA_SMTP_HOST","");user=env.get("CONTROLIA_SMTP_USER","");pw=env.get("CONTROLIA_SMTP_PASSWORD","");sender=address(env.get("CONTROLIA_SMTP_FROM",""))
    port=int(env.get("CONTROLIA_SMTP_PORT","465"))
    if not re.fullmatch(r"[A-Za-z0-9.-]{1,253}",host) or not user or not pw or port not in (465,587):raise ValueError("Configuración SMTP incompleta; usa TLS 465 o STARTTLS 587.")
    return {"host":host,"user":user,"password":pw,"sender":sender,"port":port}
def send(cfg,to,purpose,code):
    msg=EmailMessage()
    msg["From"]=cfg["sender"];msg["To"]=to
    msg["Subject"]="CONTROLIA | "+("Verificación de correo" if purpose=="verify" else "Recuperación de contraseña")
    msg.set_content("Código privado de CONTROLIA:\n\n"+code+"\n\nVálido durante 15 minutos y para un solo uso. No compartas este código. Si no solicitaste esta operación, ignora el mensaje.\n\nCONTROLIA")
    context=ssl.create_default_context()
    if cfg["port"]==465:
        with smtplib.SMTP_SSL(cfg["host"],465,timeout=10,context=context) as smtp:
            smtp.login(cfg["user"],cfg["password"]);smtp.send_message(msg)
    else:
        with smtplib.SMTP(cfg["host"],587,timeout=10) as smtp:
            smtp.ehlo();smtp.starttls(context=context);smtp.ehlo();smtp.login(cfg["user"],cfg["password"]);smtp.send_message(msg)
def issue(c,aid,purpose,email):
    now=int(time.time())
    c.execute("DELETE FROM email_codes WHERE expires<=?",(now,))
    old=c.execute("SELECT issued FROM email_codes WHERE account_id=? AND purpose=?",(aid,purpose)).fetchone()
    if old and now-old[0]<60:return None
    code=secrets.token_urlsafe(24)
    c.execute("INSERT INTO email_codes VALUES(?,?,?,?,?,?) ON CONFLICT(account_id,purpose) DO UPDATE SET email=excluded.email,digest=excluded.digest,expires=excluded.expires,issued=excluded.issued",(aid,purpose,email,accounts.key(code),now+900,now))
    return code
def verify_code(c,aid,purpose,code):
    if not isinstance(code,str) or not re.fullmatch(r"[A-Za-z0-9_-]{32}",code):raise ValueError("Código inválido o vencido.")
    row=c.execute("SELECT email,digest,expires FROM email_codes WHERE account_id=? AND purpose=?",(aid,purpose)).fetchone()
    if not row or row[2]<=int(time.time()) or not hmac.compare_digest(row[1],accounts.key(code)):raise ValueError("Código inválido o vencido.")
    return row[0]
def confirm_password(c,aid,pw):
    row=c.execute("SELECT salt,digest,enabled FROM accounts WHERE id=?",(aid,)).fetchone()
    if not row or not row[2] or not isinstance(pw,str) or not 12<=len(pw)<=128 or not hmac.compare_digest(accounts.derive(pw,row[0]),row[1]):raise ValueError("Contraseña actual incorrecta.")
def enrollment(c,aid,x):
    email=address(x.get("email"));confirm_password(c,aid,x.get("password"))
    other=c.execute("SELECT 1 FROM recovery_emails WHERE email=? AND account_id<>?",(email,aid)).fetchone()
    if other:raise ValueError("No es posible utilizar ese correo.")
    return email,issue(c,aid,"verify",email)
def confirm(c,aid,x):
    confirm_password(c,aid,x.get("password"));email=verify_code(c,aid,"verify",x.get("code"))
    if c.execute("SELECT 1 FROM recovery_emails WHERE email=? AND account_id<>?",(email,aid)).fetchone():raise ValueError("No es posible utilizar ese correo.")
    c.execute("INSERT INTO recovery_emails VALUES(?,?) ON CONFLICT(account_id) DO UPDATE SET email=excluded.email",(aid,email))
    c.execute("DELETE FROM email_codes WHERE account_id=?",(aid,))
    accounts.audit(c,aid,"recovery_email_verified",aid)
    return {"verified":True}
def remove(c,aid,x):
    confirm_password(c,aid,x.get("password"))
    c.execute("DELETE FROM recovery_emails WHERE account_id=?",(aid,));c.execute("DELETE FROM email_codes WHERE account_id=?",(aid,))
    accounts.audit(c,aid,"recovery_email_removed",aid)
    return {"verified":False}
def status(c,aid):
    row=c.execute("SELECT email FROM recovery_emails WHERE account_id=?",(aid,)).fetchone()
    return {"verified":bool(row),"email":row[0] if row else ""}
def request(c,x):
    # Identical public response for existing, absent or disabled accounts.
    try:login=accounts.username(x.get("login"))
    except ValueError:return None
    row=c.execute("SELECT a.id,e.email FROM accounts a JOIN recovery_emails e ON e.account_id=a.id WHERE a.login=? AND a.enabled=1",(login,)).fetchone()
    if not row:return None
    code=issue(c,row[0],"reset",row[1])
    return (row[1],code) if code else None
def reset(c,x):
    login=accounts.username(x.get("login"))
    row=c.execute("SELECT id FROM accounts WHERE login=? AND enabled=1",(login,)).fetchone()
    if not row:raise ValueError("Código inválido o vencido.")
    aid=row[0];email=verify_code(c,aid,"reset",x.get("code"))
    if not c.execute("SELECT 1 FROM recovery_emails WHERE account_id=? AND email=?",(aid,email)).fetchone():raise ValueError("Código inválido o vencido.")
    salt,digest=accounts.password(x.get("password"));new=secrets.token_urlsafe(32)
    c.execute("UPDATE accounts SET salt=?,digest=?,recovery=? WHERE id=?",(salt,digest,accounts.key(new),aid))
    c.execute("DELETE FROM account_sessions WHERE account_id=?",(aid,));c.execute("DELETE FROM email_codes WHERE account_id=?",(aid,))
    accounts.audit(c,aid,"recover_email",aid)
    return {"recovery_code":new}
