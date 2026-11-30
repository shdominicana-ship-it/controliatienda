"""Online SQLite backup with integrity verification and local retention."""
import argparse,os,sqlite3,time,secrets
from pathlib import Path
from datetime import datetime,timezone
from contextlib import closing

def backup(source,directory,days=14):
    source=Path(source).resolve();directory=Path(directory).resolve()
    if not source.is_file():raise FileNotFoundError(source)
    if days<1:raise ValueError("Retención mínima de un día.")
    directory.mkdir(parents=True,exist_ok=True,mode=0o700)
    stamp=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")+"-"+secrets.token_hex(4)
    destination=directory/("controlia-"+stamp+".sqlite3")
    temp=destination.with_suffix(".tmp")
    try:
        fd=os.open(temp,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600);os.close(fd)
        with closing(sqlite3.connect(source.as_uri()+"?mode=ro",uri=True,timeout=10)) as src,closing(sqlite3.connect(temp)) as dst:
            src.backup(dst,pages=256,sleep=.1)
            if dst.execute("PRAGMA integrity_check").fetchone()!=("ok",):raise RuntimeError("Respaldo no íntegro.")
        with temp.open("rb") as f:os.fsync(f.fileno())
        os.replace(temp,destination)
        cutoff=time.time()-days*86400
        for p in directory.glob("controlia-????????T??????Z-????????.sqlite3"):
            if p!=destination and p.is_file() and p.stat().st_mtime<cutoff:p.unlink()
        return destination
    finally:
        temp.unlink(missing_ok=True)

def restore_new(source,destination):
    """Validate and restore into a new path only; never overwrite a running database."""
    source=Path(source).resolve();destination=Path(destination).resolve()
    if not source.is_file():raise FileNotFoundError(source)
    if not destination.parent.is_dir():raise FileNotFoundError(destination.parent)
    if any(Path(str(destination)+suffix).exists() for suffix in ("","-wal","-shm","-journal")):raise FileExistsError(destination)
    with closing(sqlite3.connect(source.as_uri()+"?mode=ro",uri=True)) as src:
        if src.execute("PRAGMA integrity_check").fetchone()!=("ok",):raise RuntimeError("Respaldo no íntegro.")
        tables={r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {"settings","auth","cod_orders","order_tracking"}.issubset(tables):raise ValueError("No es un respaldo CONTROLIA completo.")
        fd=os.open(destination,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600);os.close(fd)
        try:
            with closing(sqlite3.connect(destination)) as dst:
                src.backup(dst)
                if dst.execute("PRAGMA integrity_check").fetchone()!=("ok",):raise RuntimeError("Restauración no íntegra.")
        except BaseException:
            destination.unlink(missing_ok=True)
            raise
    return destination

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--source",default=os.environ.get("CONTROLIA_DB","data/controlia.sqlite3"));p.add_argument("--directory",default="backups");p.add_argument("--days",type=int,default=14);p.add_argument("--interval",type=int,default=0);a=p.parse_args()
    if a.interval and a.interval<60:p.error("Intervalo mínimo: 60 segundos")
    while True:
        try:print("Respaldo verificado:",backup(a.source,a.directory,a.days),flush=True)
        except Exception as e:
            print("ERROR de respaldo:",e,flush=True)
            if not a.interval:raise
            time.sleep(min(a.interval,300));continue
        if not a.interval:break
        time.sleep(a.interval)
