import json,sqlite3,tempfile,unittest
from pathlib import Path
import advisor_v14 as a

class AdvisorTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.db=Path(self.tmp.name)/'test.sqlite'
        self.d=json.loads(Path(__file__).with_name('seed.test.json').read_text(encoding='utf-8'))
        p=self.d[a.PRODUCTS][0];p.update(model='TEST-1',verified='true',datasheet='https://example.com/test',platforms='Alexa, Home Assistant',protocols='Wi-Fi',stock=10)
        with self.connect() as c:
            c.execute('CREATE TABLE settings(id INTEGER PRIMARY KEY,revision INTEGER,data TEXT)')
            c.execute('INSERT INTO settings VALUES(1,0,?)',(json.dumps(self.d),));a.init(c)
        self.plan=dict(goals=['lighting'],platform='Alexa',protocol='Wi-Fi',quantity=1,budget=500000,verified_only=True)
        self.req=dict(request_id='service-test-0001',name='Prueba',phone='8090000000',zone='Prueba',kind='installation',consent=True,plan=self.plan,selections=[dict(goal='lighting',id=1)])
    def tearDown(self):self.tmp.cleanup()
    def connect(self):return sqlite3.connect(self.db,timeout=10)
    def test_verified_and_filters(self):
        r=a.recommend(self.d,self.plan);self.assertEqual([p['id'] for p in r['groups'][0]['options']],[1])
        self.assertEqual(a.recommend(self.d,{**self.plan,'platform':'Apple Home'})['groups'][0]['options'],[])
        self.assertEqual(a.recommend(self.d,{**self.plan,'budget':1})['groups'][0]['options'],[])
        self.assertEqual(a.recommend(self.d,{**self.plan,'quantity':100})['groups'][0]['options'],[])
        r=a.recommend(self.d,{**self.plan,'verified_only':False});self.assertTrue(any(not p['verified'] for p in r['groups'][0]['options']))
        self.assertNotIn('proPrice',str(r))
    def test_request_idempotent_and_status(self):
        r=a.request_service(self.connect,self.req)
        self.assertEqual(a.request_service(self.connect,self.req),r)
        with self.assertRaises(ValueError):a.request_service(self.connect,{**self.req,'name':'Distinto'})
        with self.connect() as c:
            self.assertEqual(len(a.list_requests(c)),1)
            self.assertEqual(json.loads(c.execute('SELECT data FROM settings').fetchone()[0])[a.PRODUCTS][0]['stock'],10)
        with self.assertRaises(ValueError):a.change(self.connect,{'ref':r['ref'],'status':'Cerrada'})
        self.assertEqual(a.change(self.connect,{'ref':r['ref'],'status':'En revisión'})['status'],'En revisión')
    def test_disabled_and_invalid(self):
        for req in [{**self.req,'consent':False},{**self.req,'selections':[{'goal':'lighting','id':99999}]},{**self.req,'phone':'abc'}]:
            with self.assertRaises(ValueError):a.request_service(self.connect,req)
        with self.connect() as c:a.save_config(c,{**a.config(c),'installation':False})
        with self.assertRaises(ValueError):a.request_service(self.connect,self.req)
        self.assertIn('ref',a.request_service(self.connect,{**self.req,'kind':'advice'}))
    def test_total_budget(self):
        plan={**self.plan,'goals':['lighting','energy'],'verified_only':False,'platform':'','protocol':'','budget':500000}
        with self.assertRaises(ValueError):a.request_service(self.connect,{**self.req,'plan':plan,'selections':[{'goal':'lighting','id':1},{'goal':'energy','id':5}]})

    def test_catalog_installation(self):
        req={**self.req,"source":"catalog","items":[{"id":1,"qty":2},{"id":2,"qty":1}]}
        r=a.request_service(self.connect,req)
        self.assertEqual(a.request_service(self.connect,req),r)
        with self.connect() as c:
            row=a.list_requests(c)[0]
            self.assertEqual(row["plan"]["source"],"catalog")
            self.assertEqual([p["quantity"] for p in row["lines"]],[2,1])
            self.assertEqual(json.loads(c.execute("SELECT data FROM settings").fetchone()[0])[a.PRODUCTS][0]["stock"],10)
        for items in ([],[{"id":99999,"qty":1}],[{"id":1,"qty":0}],[{"id":1,"qty":1},{"id":1,"qty":1}]):
            with self.assertRaises(ValueError):a.request_service(self.connect,{**req,"request_id":"service-test-0002","items":items})
        with self.connect() as c:a.save_config(c,{**a.config(c),"installation":False})
        with self.assertRaises(ValueError):a.request_service(self.connect,{**req,"request_id":"service-test-0003"})

if __name__=='__main__':unittest.main()
