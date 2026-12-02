import base64,json,os,sqlite3,tempfile,unittest
from pathlib import Path
import deployment_v16 as deploy
import backup_v16 as backups
import media_v16 as media

class DeploymentTests(unittest.TestCase):
    def test_local_and_staging(self):
        local=deploy.settings({})
        self.assertTrue(deploy.same_origin(local,"127.0.0.1:8080","http://127.0.0.1:8080",8080))
        self.assertFalse(deploy.same_origin(local,"attacker.example","http://attacker.example",8080))
        cfg=deploy.settings({"CONTROLIA_MODE":"staging","CONTROLIA_ORIGIN":"https://staging.example.com"})
        self.assertTrue(cfg["secure"])
        self.assertTrue(deploy.same_origin(cfg,"staging.example.com","https://staging.example.com",8080))
        self.assertFalse(deploy.same_origin(cfg,"staging.example.com","http://staging.example.com",8080))
        self.assertFalse(deploy.same_origin(cfg,"wrong.example.com","https://staging.example.com",8080))
        for origin in ["http://staging.example.com","https://staging.example.com/path","https://staging.example.com:444","https://u:p@staging.example.com"]:
            with self.assertRaises(ValueError):deploy.settings({"CONTROLIA_MODE":"staging","CONTROLIA_ORIGIN":origin})
    def test_backup_and_media(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);db=root/"source.sqlite3"
            c=sqlite3.connect(db)
            try:
                c.execute("PRAGMA journal_mode=WAL")
                c.execute("CREATE TABLE settings(id INTEGER PRIMARY KEY,data TEXT)")
                c.execute("INSERT INTO settings VALUES(1,'prueba')")
                media.init(c)
                # Minimal marker test only; full decoding is not part of this pilot.
                raw=b"\xff\xd8\xff"+b"test"+b"\xff\xd9"
                value="data:image/jpeg;base64,"+base64.b64encode(raw).decode()
                url=media.store(c,value);self.assertEqual(media.store(c,value),url)
                self.assertEqual(media.get(c,url),raw)
                with self.assertRaises(ValueError):media.store(c,"data:image/jpeg;base64,PHNjcmlwdD4=")
                with self.assertRaises(ValueError):media.validate_refs(c,{"nexora-products-v2":[{"image":"/media/"+"a"*64+".jpg"}]})
                c.commit()
                old=root/"backups"/"controlia-20000101T000000Z-deadbeef.sqlite3";old.parent.mkdir();old.write_text("old");os.utime(old,(1,1))
                dest=backups.backup(db,old.parent,14)
                self.assertFalse(old.exists())
                copy=sqlite3.connect(dest)
                try:
                    self.assertEqual(copy.execute("PRAGMA integrity_check").fetchone(),("ok",))
                    self.assertEqual(copy.execute("SELECT data FROM settings").fetchone(),("prueba",))
                    self.assertEqual(media.get(copy,url),raw)
                finally:copy.close()
            finally:c.close()

    def test_restore_rehearsal(self):
        # Restaurar únicamente a una base nueva de prueba. Nunca reemplazar la activa.
        from contextlib import closing
        import accounts_v11 as accounts
        import orders_v10 as orders
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            source=root/"source.sqlite3"
            def connect(): return sqlite3.connect(source)
            with closing(connect()) as c,c:
                c.execute("PRAGMA journal_mode=WAL")
                c.execute("CREATE TABLE settings(id INTEGER PRIMARY KEY,revision INTEGER,data TEXT)")
                seed=json.loads(Path(__file__).with_name("seed.json").read_text(encoding="utf-8"))
                seed[orders.PRODUCTS][0].update(price=2000,sale=0,proPrice=1100,stock=4)
                c.execute("INSERT INTO settings VALUES(1,7,?)",(json.dumps(seed),))
                accounts.init(c);orders.init(c);media.init(c)
                raw=b"\\xff\\xd8\\xfftest\\xff\\xd9"
                url=media.store(c,"data:image/jpeg;base64,"+base64.b64encode(raw).decode())
                zone=orders.save_zone(c,dict(name="Prueba",fee=0,free_from=None,enabled=True,pickup=True))
            credentials=dict(login="restore-test",name="Prueba",password="restore-test-password",kind="professional")
            accounts.create(connect,credentials)
            token=accounts.login(connect,credentials)
            me=accounts.session(connect,token)
            accounts.change(connect,dict(id=me["id"],action="approved"))
            req=dict(zone=zone,items=[dict(id=1,qty=1)],name="Prueba",phone="8090000000",address="",request_id="restore-test-order-01",expected_total=110000)
            order=orders.create(connect,req,me["id"])
            saved=backups.backup(source,root/"backups")
            restored=root/"restored.sqlite3"
            with closing(sqlite3.connect(saved.as_uri()+"?mode=ro",uri=True)) as src,closing(sqlite3.connect(restored)) as dst:
                src.backup(dst)
                self.assertEqual(dst.execute("PRAGMA integrity_check").fetchone(),("ok",))
                self.assertEqual(dst.execute("PRAGMA foreign_key_check").fetchall(),[])
            def restored_connect(): return sqlite3.connect(restored)
            with closing(restored_connect()) as c:
                revision,data=orders.snapshot(c)
                self.assertEqual(revision,8)
                self.assertEqual(data[orders.PRODUCTS][0]["stock"],3)
                self.assertEqual(data[orders.PRODUCTS][0]["proPrice"],1100)
                self.assertEqual(orders.list_orders(c)[0]["ref"],order["ref"])
                self.assertEqual(media.get(c,url),raw)
                self.assertEqual(accounts.get(c,me["id"])["approval"],"approved")
            # El cambio posterior en la copia no afecta el original.
            accounts.change(restored_connect,dict(id=me["id"],action="disable"))
            self.assertIsNone(accounts.session(restored_connect,token))
            self.assertIsNotNone(accounts.session(connect,token))

if __name__=="__main__":unittest.main()
