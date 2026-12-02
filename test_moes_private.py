"""Integration checks for MOES importer using synthetic prices and an isolated database."""
import json
import os
import tempfile
from pathlib import Path
from contextlib import closing

def main():
    with tempfile.TemporaryDirectory() as td:
        os.environ.update(CONTROLIA_MODE="local", CONTROLIA_TEST_SEED="0",
                          CONTROLIA_DB=str(Path(td)/"moes.sqlite3"))
        import server
        import import_moes_private as importer
        server.init("temporary-test-password-123!")
        key="nexora-products-v2"
        delta=json.loads((server.ROOT/"catalog-moes-demo-enrichment.json").read_text(encoding="utf-8"))
        with closing(server.connect()) as c:
            rev, raw=c.execute("SELECT revision,data FROM settings WHERE id=1").fetchone()
            data=json.loads(raw)
            records={p["sku"]:p for p in data[key] if p["brand"]=="MOES"}
            assert len(records)==128
            for change in delta["changes"]:
                records[change["sku"]].update(change["old"])
            # Simulate an administrator's edits, never overwrite these.
            manual=next(ch for ch in delta["changes"] if "desc" in ch["next"])["sku"]
            records[manual]["desc"]="Descripción manual de prueba"
            records[manual]["stock"]=0
            records[manual]["proPrice"]=1
            c.execute("UPDATE settings SET data=? WHERE id=1",(json.dumps(data),))
            c.commit()
            def snapshot():
                return c.execute("SELECT revision,data FROM settings WHERE id=1").fetchone()
            baseline=snapshot()
            prices={sku:2 for sku in records}
            conflict=next(sku for sku,p in records.items() if p["price"]>0 and sku!=manual)
            prices[conflict]=records[conflict]["price"]+1
            payload={"schema":"controlia-moes-dealer-v1","prices":prices}
            result=importer.apply(c,payload)
            assert not result["applied"] and result["fields_updated"]>0
            assert result["dealer_conflict_skus"]==[conflict]
            assert snapshot()==baseline
            bad={"schema":payload["schema"],"prices":dict(prices)}
            del bad["prices"][conflict]
            try:
                importer.apply(c,bad,True)
            except ValueError:
                pass
            else:
                raise AssertionError("Incomplete input accepted")
            assert snapshot()==baseline
            result=importer.apply(c,payload,True)
            assert result["applied"] and result["dealer_imported"]==126
            rev2,raw2=snapshot()
            assert rev2==baseline[0]+1
            changed=json.loads(raw2)
            after={p["sku"]:p for p in changed[key] if p["brand"]=="MOES"}
            for sku,p in records.items():
                for field in ("price","stock","active","id","variant_options","variant_group"):
                    assert after[sku].get(field)==p.get(field),(sku,field)
            assert after[manual]["desc"]=="Descripción manual de prueba"
            assert after[manual]["proPrice"]==1
            assert after[conflict].get("proPrice") in (None,0,"")
            for sku,p in after.items():
                if sku not in (manual,conflict):
                    assert p["proPrice"]==2
            for ch in delta["changes"]:
                for field,value in ch["next"].items():
                    if ch["sku"]==manual and field=="desc":
                        continue
                    assert after[ch["sku"]].get(field)==value,(ch["sku"],field)
            assert all("proPrice" not in p and "professionalPrice" not in p
                       for p in server.public_data(changed)[key])
            pro={p["sku"]:p for p in server.public_data(changed,professional=True)[key]}
            for sku,p in after.items():
                if p["price"]==0 and sku not in (manual,conflict):
                    assert pro[sku]["professionalPrice"]==2
            before_repeat=snapshot()
            repeat=importer.apply(c,payload,True)
            assert repeat["fields_updated"]==repeat["dealer_imported"]==0
            assert snapshot()==before_repeat
        print("PASS: MOES dry run, protected edits, Dealer conflicts, private visibility, idempotence")

if __name__=="__main__":
    main()
