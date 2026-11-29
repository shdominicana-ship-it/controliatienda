import json,sqlite3,tempfile,time,unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import orders_v10 as orders
import promotions_v12 as promo

class PromotionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.db=Path(self.tmp.name)/'test.sqlite';self.now=int(time.time())
        with self.connect() as c:
            c.execute('CREATE TABLE settings(id INTEGER PRIMARY KEY,revision INTEGER,data TEXT)')
            seed=json.loads(Path(__file__).with_name('seed.test.json').read_text(encoding='utf-8'))
            seed[orders.PRODUCTS][0].update(stock=10,price=2000,sale=0)
            seed[orders.PRODUCTS][1].update(stock=10,price=1000,sale=0)
            c.execute('INSERT INTO settings VALUES(1,0,?)',(json.dumps(seed),))
            orders.init(c);self.zone=orders.save_zone(c,dict(name='Prueba',fee=20000,free_from=None,enabled=True,pickup=False))
        self.req=dict(zone=self.zone,items=[dict(id=1,qty=1)],name='Prueba',phone='8090000000',address='Prueba',request_id='promotion-test-0001',expected_total=220000)
    def tearDown(self):self.tmp.cleanup()
    def connect(self):return sqlite3.connect(self.db,timeout=10)
    def promotion(self,**kw):
        p=dict(name='Promoción prueba',mode='coupon',kind='percent',amount=10,code='TEST10',minimum=0,limit=None,requirements=[],enabled=True,start=self.now-60,end=self.now+3600)
        with self.connect() as c:return promo.save(c,{**p,**kw})
    def test_coupon_uses_and_cancel(self):
        p=self.promotion(limit=1)
        q=orders.quote(self.connect,{**self.req,'coupon':'test10'})
        self.assertEqual((q['discount'],q['total']),(20000,200000))
        r={**self.req,'coupon':'TEST10','expected_total':200000}
        o=orders.create(self.connect,r)
        self.assertEqual(orders.create(self.connect,r)['ref'],o['ref'])
        with self.connect() as c:self.assertEqual(promo.used(c,p['id']),1)
        with self.assertRaises(ValueError):orders.create(self.connect,{**r,'request_id':'promotion-test-0002'})
        orders.change(self.connect,{'ref':o['ref'],'status':'Cancelado'})
        with self.connect() as c:self.assertEqual(promo.used(c,p['id']),0)
        self.assertEqual(orders.quote(self.connect,r)['total'],200000)
    def test_automatic_best_and_no_stack(self):
        self.promotion(mode='quantity',requirements=[{'id':1,'qty':2}],kind='percent',amount=10)
        self.promotion(mode='combo',requirements=[{'id':1,'qty':1},{'id':2,'qty':1}],kind='fixed',amount=60000)
        self.promotion(mode='coupon',code='FREESHIP',kind='shipping')
        r={**self.req,'items':[{'id':1,'qty':2},{'id':2,'qty':1}]}
        q=orders.quote(self.connect,r)
        self.assertEqual(q['discount'],60000);self.assertEqual(q['total'],460000)
        q=orders.quote(self.connect,{**r,'coupon':'FREESHIP'})
        self.assertEqual(q['discount'],0);self.assertEqual(q['shipping_discount'],20000);self.assertEqual(q['total'],500000)
    def test_dates_minimum_and_stale_total(self):
        self.promotion(code='EXPIRED',start=self.now-3600,end=self.now-1)
        self.promotion(code='FUTURE',start=self.now+3600,end=self.now+7200)
        self.promotion(code='MINIMUM',minimum=300000)
        for code in ['EXPIRED','FUTURE','MINIMUM','UNKNOWN']:
            with self.assertRaises(ValueError):orders.quote(self.connect,{**self.req,'coupon':code})
        self.promotion()
        with self.assertRaises(ValueError):orders.create(self.connect,{**self.req,'coupon':'TEST10'})
    def test_concurrent_limit(self):
        p=self.promotion(limit=1)
        def place(i):
            try:return orders.create(self.connect,{**self.req,'coupon':'TEST10','expected_total':200000,'request_id':f'promo-race-request-{i}'})
            except ValueError:return None
        with ThreadPoolExecutor(max_workers=3) as pool:result=list(pool.map(place,range(3)))
        self.assertEqual(sum(x is not None for x in result),1)
        with self.connect() as c:self.assertEqual(promo.used(c,p['id']),1)
    def test_campaigns(self):
        with self.connect() as c:
            row=dict(title='Oferta',body='Ejemplo',start=self.now-10,end=self.now+1000,enabled=True,countdown=True,products=[1])
            v=promo.save_campaign(c,row)
            self.assertEqual(promo.campaigns(c,True)[0]['id'],v['id'])
            promo.save_campaign(c,{**row,'id':v['id'],'enabled':False})
            self.assertEqual(promo.campaigns(c,True),[])
            with self.assertRaises(ValueError):promo.save_campaign(c,{**row,'products':[999999]})

if __name__=='__main__':unittest.main()
