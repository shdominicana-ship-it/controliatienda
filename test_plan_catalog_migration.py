import copy
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from decimal import Decimal
from plan_catalog_migration import PRODUCTS,ROOT,make_plan,read_db,dealer_file
from audit_catalog import read_catalog

class MigrationPlanTests(unittest.TestCase):
    def setUp(self):
        self.rows=read_catalog((ROOT/"docs/index.html").read_text(encoding="utf-8"))
        self.seed=json.loads((ROOT/"seed.json").read_text(encoding="utf-8"))
    def test_real_catalog_plan(self):
        report=make_plan(self.rows,self.seed,docs=ROOT/"docs")
        self.assertEqual(report["source_count"],len(self.rows))
        self.assertEqual(len(report["new_skus"]),len(self.rows))
        self.assertEqual(len(report["seed_unchanged_ids"]),len(self.seed[PRODUCTS]))
        self.assertEqual(report["conflicts"],[])
        self.assertEqual(report["dealer_csv_count"],0)
        self.assertEqual(len(report["dealer_pending_skus"]),len(self.rows))
    def test_existing_private_data_preserved(self):
        target=copy.deepcopy(self.seed)
        p=copy.deepcopy(self.rows[0]);p["proPrice"]=100
        target[PRODUCTS].append(p)
        target[PRODUCTS][0]["stock"]=13
        before=copy.deepcopy(target)
        sku=p["sku"]
        report=make_plan(self.rows,self.seed,(5,target,{"cod_orders":2,"accounts":1}),{sku:Decimal("120")})
        self.assertIn(sku,report["matched_skus"])
        self.assertIn(sku,report["preserve_existing_dealer_skus"])
        self.assertIn(sku,report["dealer_conflict_skus"])
        self.assertIn(target[PRODUCTS][0]["id"],report["other_existing_ids"])
        self.assertEqual(target,before)
        self.assertEqual(report["revision"],5)
    def test_collision(self):
        target=copy.deepcopy(self.seed)
        target[PRODUCTS][0]["id"]=self.rows[0]["id"]
        report=make_plan(self.rows,self.seed,(1,target,{}))
        self.assertTrue(report["conflicts"])
    def test_private_csv(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"dealer.csv";p=self.rows[0];sku=p["sku"]
            path.write_text("SKU,Precio Dealer\n"+sku+",100.00\n",encoding="utf-8")
            known={sku:p}
            self.assertEqual(dealer_file(path,known),{sku:Decimal("100.00")})
            for row in ("UNKNOWN,100",sku+",-1",sku+",NaN",sku+",100.001",sku+",99999999",sku+",100\n"+sku+",100"):
                path.write_text("SKU,Precio Dealer\n"+row+"\n",encoding="utf-8")
                with self.assertRaises(ValueError):dealer_file(path,known)
    def test_read_only_db(self):
        with tempfile.TemporaryDirectory() as td:
            db=Path(td)/"test.sqlite"
            with sqlite3.connect(db) as c:
                c.execute("CREATE TABLE settings(id INTEGER PRIMARY KEY,revision INTEGER,data TEXT)")
                c.execute("INSERT INTO settings VALUES(1,2,?)",(json.dumps(self.seed),))
            before=db.read_bytes()
            existing=read_db(db)
            self.assertEqual(existing[0],2)
            self.assertEqual(existing[1],self.seed)
            self.assertEqual(db.read_bytes(),before)
            self.assertEqual(make_plan(self.rows,self.seed,existing)["target"],"existing_db")

if __name__=="__main__":unittest.main()
