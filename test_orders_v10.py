import copy, json, tempfile, unittest, sqlite3
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import orders_v10 as cod

class OrdersTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.db=Path(self.tmp.name)/'test.db'
        self.seed=json.loads(Path(__file__).with_name('seed.json').read_text(encoding='utf-8'))
        self.seed[cod.PRODUCTS][0].update(stock=2,price=2000,sale=1500)
        with self.connect() as c:
            c.execute('CREATE TABLE settings (id INTEGER PRIMARY KEY, revision INTEGER, data TEXT)')
            c.execute('INSERT INTO settings VALUES(1,0,?)',(json.dumps(self.seed),))
            cod.init(c)
            self.zone=cod.save_zone(c,dict(name='Zona de prueba',fee=20000,free_from=300000,enabled=True,pickup=False))
        self.req=dict(zone=self.zone,items=[dict(id=1,qty=1)],name='Prueba',phone='8090000000',address='Dirección ficticia',request_id='test-request-000001',expected_total=170000)
    def tearDown(self):self.tmp.cleanup()
    def connect(self):return sqlite3.connect(self.db,timeout=10)
    def stock(self):
        with self.connect() as c:return cod.snapshot(c)[1][cod.PRODUCTS][0]['stock']
    def test_quote_and_cancel(self):
        q=cod.quote(self.connect,self.req);self.assertEqual(q['total'],170000)
        o=cod.create(self.connect,self.req);self.assertEqual(self.stock(),1)
        self.assertEqual(cod.create(self.connect,self.req)['ref'],o['ref']);self.assertEqual(self.stock(),1)
        with self.assertRaises(ValueError):cod.create(self.connect,{**self.req,'address':'distinta'})
        with self.connect() as c:
            d=copy.deepcopy(self.seed);d[cod.PRODUCTS]=d[cod.PRODUCTS][1:]
            with self.assertRaises(ValueError):cod.protect_reserved(c,d)
        cod.change(self.connect,{'ref':o['ref'],'status':'Cancelado'})
        self.assertEqual(self.stock(),2)
        with self.assertRaises(ValueError):cod.change(self.connect,{'ref':o['ref'],'status':'Cancelado'})
        self.assertEqual(self.stock(),2)
    def test_shipping_and_paid(self):
        r={**self.req,'items':[{'id':1,'qty':2}],'expected_total':300000}
        self.assertEqual(cod.quote(self.connect,r)['shipping'],0)
        o=cod.create(self.connect,r);self.assertEqual(self.stock(),0)
        for s in ['Confirmado','En preparación','Enviado']:cod.change(self.connect,{'ref':o['ref'],'status':s})
        with self.assertRaises(ValueError):cod.change(self.connect,{'ref':o['ref'],'status':'Entregado','received':1})
        paid=cod.change(self.connect,{'ref':o['ref'],'status':'Entregado','received':300000})
        self.assertEqual(paid['payment'],'Recibido');self.assertEqual(self.stock(),0)
    def test_invalid_and_concurrent(self):
        for r in [{**self.req,'expected_total':1},{**self.req,'zone':'invalid'},{**self.req,'items':[{'id':1,'qty':3}]},{**self.req,'items':[{'id':1,'qty':1},{'id':1,'qty':1}]}]:
            with self.assertRaises(ValueError):cod.create(self.connect,r)
        def place(i):
            try:return cod.create(self.connect,{**self.req,'request_id':f'test-request-00000{i}'})
            except ValueError:return None
        with ThreadPoolExecutor(max_workers=3) as pool:results=list(pool.map(place,range(3)))
        self.assertEqual(sum(x is not None for x in results),2);self.assertEqual(self.stock(),0)
    def test_pickup_and_disabled(self):
        with self.connect() as c:pickup=cod.save_zone(c,dict(name='Retiro prueba',fee=50000,free_from=None,enabled=True,pickup=True))
        q=cod.quote(self.connect,{**self.req,'zone':pickup});self.assertEqual(q['shipping'],0)
        with self.connect() as c:cod.save_zone(c,dict(id=pickup,name='Retiro prueba',fee=0,free_from=None,enabled=False,pickup=True))
        with self.assertRaises(ValueError):cod.quote(self.connect,{**self.req,'zone':pickup})

if __name__=='__main__':unittest.main()
