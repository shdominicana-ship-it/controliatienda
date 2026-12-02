import copy
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from decimal import Decimal
from PIL import Image
from rehearse_catalog_import import rehearse,ROOT,PRODUCTS
from audit_catalog import read_catalog
import media_v16 as media
import orders_v10 as orders
import accounts_v11 as accounts

class ImportRehearsalTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.db=self.root/"original.sqlite"
        self.dest=self.root/"copy.sqlite"
        self.seed=json.loads((ROOT/"seed.json").read_text(encoding="utf-8"))
        self.rows=read_catalog((ROOT/"docs/index.html").read_text(encoding="utf-8"))
        with closing(sqlite3.connect(self.db)) as c,c:
            c.execute("CREATE TABLE settings(id INTEGER PRIMARY KEY,revision INTEGER,data TEXT)")
            c.execute("INSERT INTO settings VALUES(1,9,?)",(json.dumps(self.seed),))
            orders.init(c);accounts.init(c);media.init(c)
    def tearDown(self):self.tmp.cleanup()
    def test_full_commercial_catalog(self):
        before=self.db.read_bytes()
        key=self.rows[0]["sku"]
        result=rehearse(self.db,self.dest,self.rows,self.seed,ROOT/"docs",{key:Decimal("100")},True)
        self.assertEqual(self.db.read_bytes(),before)
        self.assertEqual(result["imported"],len(self.rows))
        self.assertEqual(result["seed_hidden"],len(self.seed[PRODUCTS]))
        self.assertEqual(result["photos_imported"],sum(p["image"].startswith("./images/") for p in self.rows))
        with closing(sqlite3.connect(self.dest)) as c:
            rev,data=orders.snapshot(c)
            self.assertEqual(rev,10)
            self.assertEqual(len(data[PRODUCTS]),len(self.rows)+len(self.seed[PRODUCTS]))
            migrated={p["sku"]:p for p in data[PRODUCTS] if p.get("sku")}
            for old in self.rows:
                new=migrated[old["sku"]]
                self.assertEqual(new["stock"],0)
                self.assertEqual(new["stock_mode"],"tracked")
                for k in ("id","price","sale","sku","model","variant_group","variant_options","protocols","platforms","tech"):
                    self.assertEqual(new.get(k),old.get(k),(old["sku"],k))
                if old["image"].startswith("./images/"):
                    self.assertTrue(media.get(c,new["image"]).startswith(bytes([255,216,255])))
                else:self.assertEqual(new["image"],"")
            self.assertEqual(migrated[key]["proPrice"],100)
            self.assertTrue(all(p["active"] is False for p in data[PRODUCTS][:len(self.seed[PRODUCTS])]))
            self.assertEqual(c.execute("PRAGMA integrity_check").fetchone(),("ok",))
        with self.assertRaises(FileExistsError):
            rehearse(self.db,self.dest,self.rows,self.seed,ROOT/"docs",{})
    def test_existing_records_untouched(self):
        existing=copy.deepcopy(self.rows[0])
        existing.update(image="",price=300,proPrice=200,stock=17)
        with closing(sqlite3.connect(self.db)) as c,c:
            data=copy.deepcopy(self.seed)
            data[PRODUCTS].append(existing)
            c.execute("UPDATE settings SET data=? WHERE id=1",(json.dumps(data),))
        result=rehearse(self.db,self.dest,[self.rows[0]],self.seed,ROOT/"docs",{})
        self.assertEqual(result["matched_untouched"],1)
        with closing(sqlite3.connect(self.dest)) as c:
            self.assertEqual(orders.snapshot(c)[1][PRODUCTS][-1],existing)
    def test_bad_image_rolls_back_copy(self):
        docs=self.root/"docs";(docs/"images").mkdir(parents=True)
        Image.new("RGB",(180,180),"white").save(docs/"images/good.jpg")
        (docs/"images/bad.jpg").write_bytes(b"not a photo")
        rows=copy.deepcopy(self.rows[:2])
        rows[0]["image"]="./images/good.jpg"
        rows[1]["image"]="./images/bad.jpg"
        before=self.db.read_bytes()
        with self.assertRaises(Exception):
            rehearse(self.db,self.dest,rows,self.seed,docs,{})
        self.assertFalse(self.dest.exists())
        self.assertEqual(self.db.read_bytes(),before)
    def test_conflict_does_not_overwrite(self):
        before=self.db.read_bytes()
        with self.assertRaises(ValueError):
            rehearse(self.db,self.db,self.rows,self.seed,ROOT/"docs",{})
        self.assertEqual(self.db.read_bytes(),before)

if __name__=="__main__":unittest.main()
