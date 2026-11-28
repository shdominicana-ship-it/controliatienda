import json,sqlite3,tempfile,unittest
from pathlib import Path
import accounts_v11 as a
import orders_v10 as o

class AccountTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/'test.sqlite'
        with self.connect() as c:
            c.execute('CREATE TABLE settings(id INTEGER PRIMARY KEY,revision INTEGER,data TEXT)')
            seed=json.loads(Path(__file__).with_name('seed.json').read_text(encoding='utf-8'))
            seed[o.PRODUCTS][0].update(stock=4,price=2000,sale=1500,proPrice=1000)
            c.execute('INSERT INTO settings VALUES(1,0,?)',(json.dumps(seed),))
            a.init(c);o.init(c)
            self.zone=o.save_zone(c,dict(name='Prueba',fee=0,free_from=None,enabled=True,pickup=True))
        self.x=dict(login='testpro',name='Prueba',password='test-password-123',kind='professional')
    def connect(self):return sqlite3.connect(self.path,timeout=10)
    def tearDown(self):self.tmp.cleanup()
    def test_approval_history_and_recovery(self):
        reg=a.create(self.connect,self.x); token=a.login(self.connect,self.x)
        me=a.session(self.connect,token);self.assertEqual(me['approval'],'pending')
        with self.connect() as c:
            self.assertNotIn(reg['recovery_code'],str(c.execute('SELECT * FROM accounts').fetchall()))
        req=dict(zone=self.zone,items=[dict(id=1,qty=1)],name='Prueba',phone='8090000000',address='',request_id='test-account-000001',expected_total=100000)
        self.assertEqual(o.quote(self.connect,req,me['id'])['total'],150000)
        a.change(self.connect,{'id':me['id'],'action':'approved'})
        self.assertEqual(o.quote(self.connect,req,me['id'])['total'],100000)
        self.assertEqual(o.quote(self.connect,req)['total'],150000)
        order=o.create(self.connect,req,me['id'])
        with self.connect() as c:
            self.assertEqual(a.history(c,me['id'])[0]['ref'],order['ref'])
            self.assertEqual(a.history(c,'other'),[])
        rec=a.recover(self.connect,dict(login=self.x['login'],code=reg['recovery_code'],password='new-password-1234'))
        self.assertIsNone(a.session(self.connect,token))
        with self.assertRaises(ValueError):a.recover(self.connect,dict(login=self.x['login'],code=reg['recovery_code'],password='new-password-1234'))
        self.assertNotEqual(reg['recovery_code'],rec['recovery_code'])
        with self.assertRaises(ValueError):a.login(self.connect,self.x)
        token=a.login(self.connect,{**self.x,'password':'new-password-1234'})
        a.change(self.connect,{'id':me['id'],'action':'disable'})
        self.assertIsNone(a.session(self.connect,token))
        with self.assertRaises(ValueError):o.quote(self.connect,req,me['id'])
    def test_professional_application(self):
        profile=dict(type="Integrador",phone="8295550101",email="example@example.com",company="Empresa de prueba",city="Santo Domingo",specialty="Domótica",rnc="",notes="",consent=True)
        with self.assertRaises(ValueError):a.create(self.connect,self.x,require_profile=True)
        with self.assertRaises(ValueError):a.create(self.connect,{**self.x,"profile":{**profile,"consent":False}},require_profile=True)
        a.create(self.connect,{**self.x,"profile":profile},require_profile=True)
        token=a.login(self.connect,self.x)
        me=a.session(self.connect,token)
        self.assertEqual(me["approval"],"pending")
        self.assertNotIn("profile",me)
        with self.connect() as c:
            row=a.list_accounts(c)[0]
            self.assertEqual(row["profile"],profile)
        a.change(self.connect,{"id":me["id"],"action":"approved"})
        self.assertEqual(a.session(self.connect,token)["approval"],"approved")
        a.change(self.connect,{"id":me["id"],"action":"rejected"})
        self.assertEqual(a.session(self.connect,token)["approval"],"rejected")
    def test_change_password_revokes_sessions(self):
        r=a.create(self.connect,self.x)
        token=a.login(self.connect,self.x)
        aid=a.session(self.connect,token)["id"]
        with self.assertRaises(ValueError):a.change_password(self.connect,aid,{"current_password":"wrong-password-123","new_password":"changed-password-123"})
        result=a.change_password(self.connect,aid,{"current_password":self.x["password"],"new_password":"changed-password-123"})
        self.assertNotEqual(result["recovery_code"],r["recovery_code"])
        self.assertIsNone(a.session(self.connect,token))
        with self.assertRaises(ValueError):a.login(self.connect,self.x)
        self.assertTrue(a.login(self.connect,{**self.x,"password":"changed-password-123"}))
    def test_roles(self):
        with self.assertRaises(ValueError):a.create(self.connect,{**self.x,'kind':'orders'})
        a.create(self.connect,self.x,staff=True)
        token=a.login(self.connect,self.x)
        me=a.session(self.connect,token);self.assertEqual(me['role'],'orders')
        with self.assertRaises(ValueError):a.change(self.connect,{'id':me['id'],'action':'approved'})
        with self.assertRaises(ValueError):o.quote(self.connect,{'zone':self.zone,'items':[{'id':1,'qty':1}]},me['id'])
        a.logout(self.connect,token);self.assertIsNone(a.session(self.connect,token))

if __name__=='__main__':unittest.main()
