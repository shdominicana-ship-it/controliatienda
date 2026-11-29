import copy,json,sqlite3,tempfile,unittest
from pathlib import Path
import site_v15 as site
import banners_v22 as banners
import recommendations_v24 as rec
import kits_v25 as kits
import wholesale_v27 as wholesale
import documents_v29b as docs
import time
import media_v16 as media
from datetime import datetime, timezone

class SiteTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'test.sqlite'
        self.c=sqlite3.connect(self.path)
        self.c.execute('CREATE TABLE settings(id INTEGER PRIMARY KEY,revision INTEGER,data TEXT)')
        seed=json.loads(Path(__file__).with_name('seed.test.json').read_text(encoding='utf-8'))
        self.c.execute('INSERT INTO settings VALUES(1,0,?)',(json.dumps(seed),))
        site.init(self.c);self.c.commit()
    def tearDown(self):self.c.close();self.tmp.cleanup()
    def test_revision_and_defaults(self):
        old=site.read(self.c);self.assertEqual(old['revision'],0)
        self.assertTrue(old['data']['flags']['registration'])
        self.assertEqual(old['data']['socials']['instagram'],'https://www.instagram.com/controliaRD/')
        data=copy.deepcopy(old['data']);data['seo_title']='Tienda prueba';data['hidden_menu']=['Audio'];data['menu_order']=['Audio','Domótica']
        data['policies']['returns']='Condición de prueba';data['faq']=[{'question':'¿Entrega?','answer':'Según cobertura'}]
        data['socials']['instagram']='https://example.com/profile';data['flags']['registration']=False
        result=site.save(self.c,0,data);self.assertEqual(result['revision'],1);self.assertEqual(site.read(self.c),result)
        self.assertIsNone(site.save(self.c,0,data))
    def test_validation(self):
        for key,value in [('accent','red;'),('menu_order',['Audio','Audio']),('hidden_menu',['Inexistente']),('faq',[{'question':'','answer':'respuesta'}]),('socials',{**site.DEFAULT['socials'],'instagram':'javascript:alert(1)'}),('flags',{**site.DEFAULT['flags'],'registration':'false'})]:
            d=copy.deepcopy(site.DEFAULT);d[key]=value
            with self.assertRaises(ValueError):site.save(self.c,0,d)
        self.assertEqual(site.read(self.c)['revision'],0)
    def test_support_and_policies_migration(self):
        old=copy.deepcopy(site.DEFAULT)
        for k in ("address","support_whatsapp","policies_en"):old.pop(k)
        old["policies"].pop("cookies");old["policies"]["privacy"]="Privacidad anterior"
        self.c.execute("UPDATE site_config SET data=?",(json.dumps(old),))
        d=site.read(self.c)["data"]
        self.assertEqual(d["support_whatsapp"],"18297584030")
        self.assertIn("Plaza 2B",d["address"])
        self.assertEqual(d["policies"]["privacy"],"Privacidad anterior")
        self.assertEqual(d["policies"]["cookies"],"")
        d["policies_en"]["cookies"]="Test policy";d["support_whatsapp"]="18095550101"
        saved=site.save(self.c,0,d)
        self.assertEqual(saved["data"]["policies_en"]["cookies"],"Test policy")
        self.assertEqual(saved["data"]["support_whatsapp"],"18095550101")
        with self.assertRaises(ValueError):site.save(self.c,1,{**d,"support_whatsapp":"javascript:alert(1)"})
    def test_metadata_escape(self):
        d=copy.deepcopy(site.DEFAULT);d['seo_title']='<script>bad</script>';d['seo_description']='" onload="bad'
        self.assertNotIn('<script>',site.title(d,{}))
        self.assertIn('&quot;',site.meta(d));self.assertIn('noindex',site.meta(d))

    def test_banner_schedule_and_revision(self):
        media.init(self.c);banners.init(self.c)
        old=banners.read(self.c)
        self.assertEqual(len(banners.public(self.c)["banners"]),4)
        cfg=copy.deepcopy(old["data"])
        cfg["seconds"]=9
        cfg["banners"][0]["start"]="2027-01-01T08:00"
        cfg["banners"][0]["end"]="2027-01-01T10:00"
        cfg["banners"][1]["enabled"]=False
        saved=banners.save(self.c,0,cfg)
        self.assertEqual(saved["revision"],1)
        self.assertIsNone(banners.save(self.c,0,cfg))
        self.assertEqual(len(banners.public(self.c,datetime(2027,1,1,11,59,tzinfo=timezone.utc))["banners"]),2)
        self.assertEqual(len(banners.public(self.c,datetime(2027,1,1,12,0,tzinfo=timezone.utc))["banners"]),3)
        self.assertEqual(len(banners.public(self.c,datetime(2027,1,1,14,0,tzinfo=timezone.utc))["banners"]),2)
        for key,value in [("image","javascript:alert(1)"),("value","Inexistente"),("end","2026-01-01T00:00")]:
            bad=copy.deepcopy(cfg);bad["banners"][0][key]=value
            with self.assertRaises(ValueError):banners.save(self.c,1,bad)
        self.assertEqual(banners.read(self.c)["revision"],1)

    def test_recommendations_privacy_and_catalog_changes(self):
        rec.init(self.c)
        self.assertTrue(rec.public(self.c)["automatic"])
        data={"enabled":True,"automatic":False,"links":{"1":[2,3]}}
        result=rec.save(self.c,0,data)
        self.assertEqual(result["revision"],1)
        self.assertEqual(rec.public(self.c)["links"],{"1":[2,3]})
        self.assertIsNone(rec.save(self.c,0,data))
        for targets in ([1],[2,2],[99999],["2"]):
            with self.assertRaises(ValueError):rec.save(self.c,1,{**data,"links":{"1":targets}})
        d=json.loads(self.c.execute("SELECT data FROM settings").fetchone()[0])
        d["nexora-products-v2"][1]["stock"]=0
        d["nexora-products-v2"][2]["active"]=False
        self.c.execute("UPDATE settings SET data=?",(json.dumps(d),))
        self.assertEqual(rec.public(self.c)["links"],{})
        self.assertEqual(rec.admin(self.c)["data"]["links"],{"1":[2,3]})
        d["nexora-products-v2"][1]["stock"]=5
        d["nexora-products-v2"][1]["name"]="Producto reemplazado"
        self.c.execute("UPDATE settings SET data=?",(json.dumps(d),))
        self.assertEqual(rec.public(self.c)["links"],{})
        self.assertEqual(rec.admin(self.c)["data"]["links"],{"1":[3]})

    def test_kit_visibility_and_inventory(self):
        kits.init(self.c)
        self.assertEqual(kits.public(self.c),[])
        item={"name":"Kit prueba","description":"Paquete de prueba","enabled":True,"items":[{"id":1,"qty":2},{"id":2,"qty":1}]}
        saved=kits.save(self.c,0,[item])
        self.assertEqual(saved["revision"],1)
        self.assertEqual(kits.public(self.c)[0]["items"],item["items"])
        self.assertIsNone(kits.save(self.c,0,[item]))
        with self.assertRaises(ValueError):kits.save(self.c,1,[{**item,"items":[{"id":1,"qty":1},{"id":1,"qty":1}]}])
        data=json.loads(self.c.execute("SELECT data FROM settings").fetchone()[0])
        data["nexora-products-v2"][0]["stock"]=1
        self.c.execute("UPDATE settings SET data=?",(json.dumps(data),))
        self.assertEqual(kits.public(self.c),[])
        data["nexora-products-v2"][0]["stock"]=10
        data["nexora-products-v2"][1]["name"]="Reemplazado"
        self.c.execute("UPDATE settings SET data=?",(json.dumps(data),))
        self.assertEqual(kits.public(self.c),[])

    def test_wholesale_offer_and_privacy(self):
        wholesale.init(self.c);self.c.commit()
        connect=lambda:sqlite3.connect(self.path)
        req={"request_id":"wholesale-test-0001","name":"Prueba","company":"Empresa","phone":"8290000000","email":"test@example.com","note":"","consent":True,"items":[{"id":1,"qty":500}]}
        q=wholesale.create(connect,req)
        self.assertEqual(q,wholesale.create(connect,req))
        with self.assertRaises(ValueError):wholesale.create(connect,{**req,"company":"Otra"})
        self.assertIsNone(wholesale.view(self.c,{**q,"code":"0"*32}))
        view=wholesale.view(self.c,q)
        self.assertEqual(view["status"],"Solicitada")
        self.assertNotIn("phone",view);self.assertNotIn("account_id",view)
        self.assertNotIn("code",wholesale.list_admin(self.c)[0])
        before=json.loads(self.c.execute("SELECT data FROM settings").fetchone()[0])
        offer={"ref":q["ref"],"revision":0,"action":"offer","lines":[{"name":"Equipo","qty":500,"unit":150000}],"shipping":10000,"expires":int(time.time())+3600,"terms":"Total incluye los impuestos aplicables en esta prueba."}
        saved=wholesale.update(self.c,offer)
        self.assertEqual(saved["offer"]["total"],75010000)
        p=docs.quote(self.c,q["ref"],1)
        self.assertIn(b"Cotizacion comercial",p)
        self.assertIn(b"RD$ 750,100.00",p)
        self.assertNotIn(b"8290000000",p)
        self.assertIsNone(docs.quote(self.c,q["ref"],0))

        self.assertIsNone(wholesale.update(self.c,offer))
        with self.assertRaises(ValueError):wholesale.interest(self.c,{**q,"revision":0})
        accepted=wholesale.interest(self.c,{**q,"revision":1})
        self.assertEqual(accepted["status"],"Interés confirmado")
        self.assertEqual(accepted["revision"],2)
        self.assertEqual(before,json.loads(self.c.execute("SELECT data FROM settings").fetchone()[0]))
        self.assertEqual(wholesale.update(self.c,{"ref":q["ref"],"revision":2,"action":"review"})["status"],"En revisión")
        self.assertIsNone(wholesale.view(self.c,q)["offer"])
        with self.assertRaises(ValueError):wholesale.update(self.c,{**offer,"revision":3,"expires":1})

if __name__=='__main__':unittest.main()
