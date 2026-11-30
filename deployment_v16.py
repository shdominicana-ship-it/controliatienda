"""Explicit local/staging configuration. Staging is NOT a production launch."""
import os,re,ipaddress
from urllib.parse import urlsplit

def settings(env=None):
    env=os.environ if env is None else env
    mode=env.get("CONTROLIA_MODE","local")
    if mode not in ("local","staging","production"):raise ValueError("CONTROLIA_MODE debe ser local, staging o production.")
    if mode=="local":return {"mode":mode,"host":"127.0.0.1","origin":None,"authority":None,"secure":False}
    origin=env.get("CONTROLIA_ORIGIN","")
    p=urlsplit(origin)
    if p.scheme!="https" or not p.hostname or p.username or p.password or p.path or p.query or p.fragment or p.port is not None or origin!="https://"+p.hostname or not re.fullmatch(r"[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?",p.hostname) or "." not in p.hostname:
        raise ValueError("CONTROLIA_ORIGIN debe ser https://dominio, sin ruta ni puerto.")
    proxy=env.get("CONTROLIA_TRUSTED_PROXY","")
    if proxy:
        try:proxy=str(ipaddress.ip_address(proxy))
        except ValueError:raise ValueError("CONTROLIA_TRUSTED_PROXY debe ser una IP exacta.")
    if mode=="production" and not proxy:raise ValueError("Producción requiere CONTROLIA_TRUSTED_PROXY.")
    return {"mode":mode,"host":"0.0.0.0","origin":origin,"authority":p.hostname,"secure":True,"proxy":proxy or None}

def allowed_host(cfg,host,port):
    return host==cfg["authority"] if cfg["secure"] else host in (f"127.0.0.1:{port}",f"localhost:{port}")

def same_origin(cfg,host,origin,port):
    return allowed_host(cfg,host,port) and origin==(cfg["origin"] if cfg["secure"] else "http://"+host)
