"""Local stability and privacy smoke test on disposable actual catalog data."""
import concurrent.futures, json, os, socket, subprocess, sys, tempfile, time, urllib.request, urllib.error, sqlite3
from pathlib import Path
from contextlib import closing
import backup_v16 as backups
ROOT=Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as td:
    root=Path(td);db=root/"source.sqlite3"
    env={**os.environ,"CONTROLIA_MODE":"local","CONTROLIA_TEST_SEED":"0","CONTROLIA_DB":str(db),"CONTROLIA_ADMIN_PASSWORD":"stability-test-only-123!"}
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
    base=f"http://127.0.0.1:{port}"
    def req(path,body=None,origin=base,extra=None):
        headers={"Content-Type":"application/json","Origin":origin,**(extra or {})}
        r=urllib.request.Request(base+path,data=None if body is None else json.dumps(body).encode(),headers=headers)
        try:
            with urllib.request.urlopen(r,timeout=10) as f:return f.status,f.read()
        except urllib.error.HTTPError as e:return e.code,e.read()
    def start(dbpath):
        p=subprocess.Popen([sys.executable,str(ROOT/"server.py"),"--port",str(port)],env={**env,"CONTROLIA_DB":str(dbpath)})
        for _ in range(100):
            try:
                if req("/health")[0]==200:return p
            except OSError:time.sleep(.1)
        p.terminate();p.wait();raise AssertionError("No inicia")
    def stop(p):p.terminate();p.wait(timeout=10)
    p=start(db)
    try:
        for path in ("/api/admin","/api/admin/orders","/api/admin/accounts","/api/admin/readiness"):
            assert req(path)[0]==401,path
        assert req("/api/order",{},origin="https://example.invalid")[0]==403
        assert req("/api/catalog",extra={"Host":"example.invalid"})[0]==403
        products=json.loads(req("/api/catalog")[1])["nexora-products-v2"]
        product=next(x for x in products if x["price"]>0)
        quote={"assisted":True,"delivery":"pickup","items":[{"id":product["id"],"qty":2}]}
        code,raw=req("/api/quote",quote);assert code==200
        order={**quote,"request_id":"stability-test-duplicate-001","name":"AUDIT-PRIVATE-TEST","phone":"8090000000","expected_total":json.loads(raw)["total"]}
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            results=list(pool.map(lambda _:req("/api/order",order),range(6)))
        assert all(code==201 for code,_ in results),results
        receipts=[json.loads(raw) for _,raw in results]
        assert len({x["ref"] for x in receipts})==1
        ref=receipts[0]["ref"];token=receipts[0]["tracking_code"]
        with closing(sqlite3.connect(db)) as c:assert c.execute("SELECT COUNT(*) FROM cod_orders").fetchone()[0]==1
        assert req("/api/order/track",{"ref":ref,"code":"0"*32})[0] in (400,404)
        assert b"AUDIT-PRIVATE-TEST" not in req("/api/catalog")[1]
        assert b"AUDIT-PRIVATE-TEST" not in req("/")[1]
        print("PASS: access control, origin, host, private tracking and six concurrent duplicate requests",flush=True)
        def read(i):
            begin=time.monotonic();code,_=req("/api/catalog" if i%2 else product["image"])
            return code,time.monotonic()-begin
        with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
            results=list(pool.map(read,range(120)))
        assert all(code==200 for code,_ in results),results
        lat=sorted(t for _,t in results)
        print(f"PASS: 120 read requests / 12 workers; p95={lat[113]:.3f}s; max={lat[-1]:.3f}s (CI only)",flush=True)
        copy=backups.backup(db,root/"backups")
        restored=backups.restore_new(copy,root/"restored.sqlite3")
        try:backups.restore_new(copy,restored)
        except FileExistsError:pass
        else:raise AssertionError("Existing DB overwritten")
    finally:stop(p)
    p=start(restored)
    try:
        code,raw=req("/api/order/track",{"ref":ref,"code":token})
        assert code==200 and json.loads(raw)["status"]=="Solicitado"
        assert json.loads(req("/api/catalog")[1])["nexora-products-v2"]==products
        print("PASS: online backup, offline restoration into new file and recovered catalog/order after restart",flush=True)
    finally:stop(p)
