import base64,json,os,sqlite3,tempfile,unittest
from pathlib import Path
import deployment_v16 as deploy
import backup_v16 as backups
import media_v16 as media
import security_v31a as security
import readiness_v32 as readiness
import orders_v10 as cod
import site_v15 as site
import marketing_v30 as marketing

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
    def test_production_settings(self):
        env={"CONTROLIA_MODE":"production","CONTROLIA_ORIGIN":"https://shop.example.com","CONTROLIA_TRUSTED_PROXY":"172.31.240.2"}
        cfg=deploy.settings(env)
        self.assertTrue(cfg["secure"])
        self.assertEqual(cfg["mode"],"production")
        self.assertTrue(deploy.same_origin(cfg,"shop.example.com","https://shop.example.com",8080))
        with self.assertRaises(ValueError):deploy.settings({**env,"CONTROLIA_TRUSTED_PROXY":""})
        self.assertNotIn("noindex",site.meta(site.DEFAULT,indexable=True))
        self.assertIn("noindex",site.meta(site.DEFAULT))
    def test_proxy_and_bounded_rate_limits(self):
        self.assertEqual(security.client_ip("127.0.0.1","1.2.3.4"),"127.0.0.1")
        self.assertEqual(security.client_ip("172.31.240.2","1.2.3.4","172.31.240.2"),"1.2.3.4")
        self.assertEqual(security.client_ip("172.31.240.2","1.2.3.4, 5.6.7.8","172.31.240.2"),"172.31.240.2")
        self.assertEqual(security.client_ip("172.31.240.3","1.2.3.4","172.31.240.2"),"172.31.240.3")
        now=[0];lim=security.RateLimits(capacity=2,clock=lambda:now[0])
        self.assertTrue(lim.take("login","a",1));self.assertFalse(lim.take("login","a",1))
        self.assertTrue(lim.take("login","b",1));self.assertFalse(lim.take("login","c",1))
        now[0]=301;self.assertTrue(lim.take("login","c",1))
    def test_rate_limit_concurrent_and_exact_expiry(self):
        from concurrent.futures import ThreadPoolExecutor
        now=[0]
        limiter=security.RateLimits(capacity=8,window=300,clock=lambda:now[0])
        with ThreadPoolExecutor(max_workers=12) as pool:
            decisions=list(pool.map(lambda _:limiter.take("login","192.0.2.5",5),range(40)))
        self.assertEqual(sum(decisions),5)
        self.assertTrue(limiter.take("quote","192.0.2.5",1))
        self.assertTrue(limiter.take("login","192.0.2.6",5))
        now[0]=299
        self.assertFalse(limiter.take("login","192.0.2.5",5))
        now[0]=300
        self.assertTrue(limiter.take("login","192.0.2.5",5))

    def test_forwarded_identity_validation(self):
        proxy="172.31.240.2"
        for supplied in ("", "garbage", "192.0.2.1:1234", "192.0.2.1, 192.0.2.2"):
            self.assertEqual(security.client_ip(proxy,supplied,proxy),proxy)
        self.assertEqual(security.client_ip("192.0.2.5","192.0.2.8",proxy),"192.0.2.5")
        self.assertEqual(security.client_ip(proxy,"2001:db8::1",proxy),"2001:db8::1")
        self.assertEqual(security.client_ip("invalid","192.0.2.1",proxy),"unknown")

    def test_readiness_is_private_advisory_and_readonly(self):
        c=sqlite3.connect(":memory:")
        try:
            c.execute("CREATE TABLE settings(id INTEGER PRIMARY KEY,revision INTEGER,data TEXT)")
            seed=json.loads(Path(__file__).with_name("seed.test.json").read_text(encoding="utf-8"))
            c.execute("INSERT INTO settings VALUES(1,0,?)",(json.dumps(seed),))
            cod.init(c);site.init(c);marketing.init(c)
            before=c.total_changes
            result=readiness.audit(c)
            self.assertFalse(result["ready"])
            checks={x["key"]:x for x in result["checks"]}
            self.assertEqual(checks["models"]["status"],"pending")
            self.assertEqual(checks["issuer"]["status"],"pending")
            self.assertEqual(checks["delivery"]["status"],"pending" if not seed[cod.COD]["enabled"] else "ok")
            self.assertEqual(checks["offers"]["status"],"warning")
            self.assertEqual(c.total_changes,before)
        finally:c.close()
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

if __name__=="__main__":unittest.main()
