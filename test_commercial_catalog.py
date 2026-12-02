"""Exercise the actual commercial catalog in a disposable database, not seed.test.json."""
import json, os, socket, subprocess, sys, tempfile, time, urllib.request, urllib.error
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as td:
    env={**os.environ,"CONTROLIA_MODE":"local","CONTROLIA_TEST_SEED":"0","CONTROLIA_DB":str(Path(td)/"audit.sqlite3"),"CONTROLIA_ADMIN_PASSWORD":"audit-test-only-123!"}
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
    base=f"http://127.0.0.1:{port}"
    proc=subprocess.Popen([sys.executable,str(ROOT/"server.py"),"--port",str(port)],env=env)
    def req(path,body=None):
        r=urllib.request.Request(base+path,data=None if body is None else json.dumps(body).encode(),headers={"Origin":base,"Content-Type":"application/json"})
        try:
            with urllib.request.urlopen(r,timeout=8) as f:return f.status,f.read()
        except urllib.error.HTTPError as e:return e.code,e.read()
    try:
        for _ in range(80):
            try:
                if req("/health")[0]==200:break
            except OSError:time.sleep(.15)
        else:raise AssertionError("Server did not start")
        code,raw=req("/api/catalog");assert code==200
        products=json.loads(raw)["nexora-products-v2"];assert len(products)==272
        assert len({p["sku"] for p in products})==272
        moes=[p for p in products if p["brand"]=="MOES"]
        assert len(moes)==128
        assert len([p for p in products if p["brand"]=="Shelly"])==42
        source=json.loads((ROOT/"catalog-moes-2026-public-source.json").read_text(encoding="utf-8"))
        expected={"MOES-"+p["sku"]:p["price"] for p in source}
        assert {p["sku"]:p["price"] for p in moes}==expected
        assert sum(p["price"]==0 for p in moes)==5
        assert all(not p.get("image") or p["image"].startswith("https://") or p["image"].startswith("/images/products/") for p in moes)
        assert sum(bool(p.get("image")) for p in moes)>=36
        qyvix=[p for p in products if p["brand"]=="Qyvix"]
        assert len(qyvix)==102 and sum(p["stock"]==0 for p in qyvix)==15
        assert not any("proPrice" in p for p in products)
        for p in products:
            if p["brand"]=="MOES" and not p.get("image","").startswith("/images/products/"):
                continue
            assert p["image"]=="/images/products/"+p["sku"]+".jpg"
            code,raw=req(p["image"]);assert code==200 and raw.startswith(b"\xff\xd8\xff") and raw.endswith(b"\xff\xd9"),p["sku"]
        print("PASS: 272 products, MOES source prices and locally assigned catalog JPEGs",flush=True)
        p=next(p for p in products if p["price"]>0)
        quote={"assisted":True,"delivery":"messenger","delivery_area":"dn","items":[{"id":p["id"],"qty":2}]}
        code,raw=req("/api/quote",quote);assert code==200,raw
        q=json.loads(raw);assert q["shipping"]==30000 and q["total"]==q["subtotal"]+30000
        for mode in ("pickup","uber"):
            code,raw=req("/api/quote",{**quote,"delivery":mode});assert code==200 and json.loads(raw)["shipping"]==0
        zero=next(p for p in products if p["price"]==0)
        assert req("/api/quote",{**quote,"items":[{"id":zero["id"],"qty":1}]})[0]==400
        order={**quote,"request_id":"catalog-audit-only-001","name":"Prueba automatizada","phone":"8090000000","address":"Dirección ficticia de prueba","expected_total":q["total"]}
        code,raw=req("/api/order",order);assert code==201,raw
        receipt=json.loads(raw);assert req("/api/order",order)[0]==201
        assert json.loads(req("/api/order",order)[1])["ref"]==receipt["ref"]
        code,raw=req("/api/order/track",{"ref":receipt["ref"],"code":receipt["tracking_code"]});assert code==200 and json.loads(raw)["status"]=="Solicitado"
        print("PASS: actual catalog quote, pickup, Uber, messenger RD$300, zero price, order and tracking",flush=True)
        with sync_playwright() as pw:
            browser=pw.chromium.launch()
            for width in (1440,390):
                page=browser.new_page(viewport={"width":width,"height":900})
                page.goto(base+"/",wait_until="domcontentloaded")
                page.locator("#search").fill("EM")
                assert "Shelly EM" in page.locator("#products .product").first.inner_text()
                page.locator("#search").fill("")
                imgs=page.locator('#products .productphoto[src*="/images/products/"]')
                assert imgs.count()>=42
                imgs.evaluate_all("(imgs)=>imgs.forEach(i=>i.loading='eager')")
                page.wait_for_function("""Array.from(document.querySelectorAll('#products .productphoto[src*="/images/products/"]')).every(i=>i.complete&&i.naturalWidth>0&&!i.hidden)""",timeout=20000)
                page.close()
                print(f"PASS: local catalog photos decoded in Chromium at {width}px",flush=True)
            browser.close()
    finally:
        proc.terminate();proc.wait(timeout=10)
