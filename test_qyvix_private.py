"""QYVIX migration and private-price import tests. Synthetic prices only."""
import json, os, tempfile
from pathlib import Path
from contextlib import closing

with tempfile.TemporaryDirectory() as td:
    os.environ.update(CONTROLIA_MODE="local", CONTROLIA_TEST_SEED="0", CONTROLIA_DB=str(Path(td)/"qy.sqlite3"))
    import server, import_qyvix_private as private
    server.init("temporary-test-password-123!")
    delta=json.loads((server.ROOT/"catalog-qyvix-specs-v1-delta.json").read_text(encoding="utf-8"))
    key="nexora-products-v2"
    assert len(delta)==40
    with closing(server.connect()) as c,c:
        rev,raw=c.execute("SELECT revision,data FROM settings WHERE id=1").fetchone()
        d=json.loads(raw)
        q={p["sku"]:p for p in d[key] if p["brand"]=="Qyvix"}
        assert len(q)==102 and sum(p["stock"]==0 for p in q.values())==15
        for sku,changes in delta.items():
            for k,v in changes.items():
                q[sku][k]=v["old"]
        sku="SHD-QY-010"
        q[sku]["desc"]="Descripción editada manualmente"
        q[sku]["price"]=2000
        q[sku]["stock"]=0
        q[sku]["proPrice"]=1000
        c.execute("UPDATE settings SET data=? WHERE id=1",(json.dumps(d),))
        c.execute("DELETE FROM catalog_import_history WHERE id='qy-specs-20261201-v1'")
    server.init("temporary-test-password-123!")
    with closing(server.connect()) as c,c:
        d=json.loads(c.execute("SELECT data FROM settings WHERE id=1").fetchone()[0])
        q={p["sku"]:p for p in d[key] if p["brand"]=="Qyvix"}
        assert q[sku]["desc"]=="Descripción editada manualmente"
        assert q[sku]["price"]==2000 and q[sku]["stock"]==0 and q[sku]["proPrice"]==1000
        for n,changes in delta.items():
            for k,v in changes.items():
                if n==sku and k=="desc": continue
                assert q[n][k]==v["new"],(n,k)
    prices={n:1 for n in q} # Synthetic test values, never merchant prices.
    with closing(server.connect()) as c:
        try:
            with c:
                bad=dict(prices);bad["SHD-QY-102"]=999999999
                private.apply(c,{"schema":"controlia-dealer-prices-v1","prices":bad})
            raise AssertionError("Invalid import accepted")
        except ValueError:pass
        data=json.loads(c.execute("SELECT data FROM settings WHERE id=1").fetchone()[0])
        assert sum(bool(p.get("proPrice")) for p in data[key] if p["brand"]=="Qyvix")==1
        with c:
            result=private.apply(c,{"schema":"controlia-dealer-prices-v1","prices":prices})
            assert result["dealer_prices_imported"]==101
        with c:
            assert private.apply(c,{"schema":"controlia-dealer-prices-v1","prices":prices})=={"already_imported":True}
        data=json.loads(c.execute("SELECT data FROM settings WHERE id=1").fetchone()[0])
        public=server.public_data(data)
        assert all("proPrice" not in p and "professionalPrice" not in p for p in public[key])
        pro=server.public_data(data,professional=True)
        q={p["sku"]:p for p in pro[key] if p["brand"]=="Qyvix"}
        assert len(q)==102 and q[sku]["professionalPrice"]==1000
        assert all(p["professionalPrice"]==1 for n,p in q.items() if n!=sku)
        assert all("proPrice" not in p for p in pro[key])
    print("PASS: technical migration preserves manual changes; private dealer import atomic and not public")
