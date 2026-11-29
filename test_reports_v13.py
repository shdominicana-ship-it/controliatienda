import json,sqlite3,tempfile,time,unittest
from datetime import datetime
from pathlib import Path
import orders_v10 as orders
import promotions_v12 as promo
import reports_v13 as reports

class ReportTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.db=Path(self.tmp.name)/'test.sqlite';self.now=int(time.time())
        self.today=datetime.fromtimestamp(self.now,reports.RD).date().isoformat()
        with self.connect() as c:
            c.execute('CREATE TABLE settings(id INTEGER PRIMARY KEY,revision INTEGER,data TEXT)')
            d=json.loads(Path(__file__).with_name('seed.test.json').read_text(encoding='utf-8'))
            d[orders.PRODUCTS][0].update(stock=4,price=2000,sale=0)
            d[reports.PRICE]['1']={'cost':1000,'minMargin':20,'minStock':3,'reference':2500,'source':'Referencia prueba'}
            c.execute('INSERT INTO settings VALUES(1,0,?)',(json.dumps(d),))
            orders.init(c);self.zone=orders.save_zone(c,dict(name='Prueba',fee=20000,free_from=None,enabled=True,pickup=False))
        self.req=dict(zone=self.zone,items=[dict(id=1,qty=1)],name='Prueba',phone='8090000000',address='Prueba',request_id='reports-test-0001',expected_total=220000)
    def connect(self):return sqlite3.connect(self.db,timeout=10)
    def tearDown(self):self.tmp.cleanup()
    def report(self):
        with self.connect() as c:return reports.report(c,self.today,self.today)
    def promotion(self,code,amount):
        with self.connect() as c:return promo.save(c,dict(name=code,mode='coupon',kind='percent',amount=amount,code=code,minimum=0,limit=None,requirements=[],enabled=True,start=self.now-60,end=self.now+3600))
    def deliver(self,ref,total):
        for status in ['Confirmado','En preparación','Enviado','Entregado']:
            orders.change(self.connect,{'ref':ref,'status':status,'received':total})
    def test_cost_snapshot_and_cash(self):
        self.promotion('GOOD',25);self.promotion('BAD',40)
        with self.assertRaises(ValueError):orders.quote(self.connect,{**self.req,'coupon':'BAD'})
        q=orders.quote(self.connect,{**self.req,'coupon':'GOOD'})
        self.assertEqual(q['total'],170000)
        self.assertNotIn('cost',str(q))
        o=orders.create(self.connect,{**self.req,'coupon':'GOOD','expected_total':170000})
        self.assertEqual(self.report()['totals']['pending_total'],170000)
        self.assertEqual(self.report()['totals']['collected'],0)
        with self.connect() as c:
            rev,d=orders.snapshot(c);d[reports.PRICE]['1']['cost']=1800;orders.update_stock(c,d)
        self.deliver(o['ref'],170000)
        t=self.report()['totals']
        self.assertEqual((t['collected'],t['merchandise_net'],t['shipping_net'],t['known_gross_profit']),(170000,150000,20000,50000))
        self.assertEqual(t['pending_orders'],0)
        with self.connect() as c:self.assertNotIn('cost',str(orders.list_orders(c)))
        self.assertEqual(self.report()['inventory']['low'][0]['stock'],3)
    def test_missing_historical_cost(self):
        o=orders.create(self.connect,self.req)
        with self.connect() as c:c.execute('DELETE FROM order_cost_snapshots WHERE ref=?',(o['ref'],))
        self.deliver(o['ref'],220000)
        t=self.report()['totals'];self.assertEqual(t['unknown_revenue'],200000);self.assertEqual(t['known_gross_profit'],0)
    def test_allocation_and_period(self):
        lines=[{'total':1},{'total':1},{'total':1}]
        self.assertEqual(sum(reports.allocate(lines,2)),2)
        with self.assertRaises(ValueError):reports.period('2026-01-01','2025-01-01')
        with self.assertRaises(ValueError):reports.period('2024-01-01','2026-01-01')
    def test_cancelled_orders(self):
        o=orders.create(self.connect,self.req);orders.change(self.connect,{'ref':o['ref'],'status':'Cancelado'})
        t=self.report()['totals'];self.assertEqual(t['cancelled_orders'],1);self.assertEqual(t['collected'],0);self.assertEqual(t['pending_total'],0)

if __name__=='__main__':unittest.main()
