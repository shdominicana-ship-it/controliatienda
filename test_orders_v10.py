import copy, json, tempfile, unittest, sqlite3
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import orders_v10 as cod
import documents_v29b as docs
import marketing_v30 as marketing
import reviews_v30b as reviews
import variants_v32b as variants
import retention_v28 as retention
import time

class OrdersTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.db=Path(self.tmp.name)/'test.db'
        self.seed=json.loads(Path(__file__).with_name('seed.test.json').read_text(encoding='utf-8'))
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
    def test_manual_availability_multiple_units(self):
        with self.connect() as c:
            _,d=cod.snapshot(c);d[cod.PRODUCTS][0].update(stock=1,stock_mode='manual');cod.update_stock(c,d)
        r={**self.req,'items':[{'id':1,'qty':5}],'expected_total':750000}
        self.assertEqual(cod.quote(self.connect,r)['total'],750000)
        o=cod.create(self.connect,r);self.assertEqual(self.stock(),1)
        with self.connect() as c:
            _,d=cod.snapshot(c);d[cod.PRODUCTS][0]['stock']=0;cod.update_stock(c,d)
        with self.assertRaises(ValueError):cod.quote(self.connect,r)
        cod.change(self.connect,{'ref':o['ref'],'status':'Cancelado'});self.assertEqual(self.stock(),0)
    def test_assisted_order_location_and_shipping(self):
        r={**self.req,'assisted':True,'delivery':'delivery','address':'','location':{'lat':18.48,'lng':-69.9},'notes':'Llamar antes','expected_total':150000}
        self.assertEqual(cod.quote(self.connect,r)['total'],150000)
        o=cod.create(self.connect,r)
        with self.connect() as c:
            saved=cod.list_orders(c)[0];self.assertEqual(saved['location'],r['location']);self.assertTrue(saved['shipping_pending'])
        with self.assertRaises(ValueError):cod.change(self.connect,{'ref':o['ref'],'status':'Confirmado'})
        updated=cod.change(self.connect,{'ref':o['ref'],'status':'Confirmado','shipping':25000})
        self.assertEqual(updated['total'],175000);self.assertFalse(updated['shipping_pending'])
    def test_assisted_delivery_methods(self):
        for mode,area,fee,pending in [('pickup',None,0,False),('uber',None,0,False),('messenger','dn',30000,False),('messenger','sde',30000,False),('messenger','other',0,True)]:
            r={**self.req,'assisted':True,'delivery':mode,'delivery_area':area}
            q=cod.quote(self.connect,r)
            self.assertEqual(q['shipping'],fee);self.assertEqual(q['shipping_pending'],pending)
            self.assertEqual(q['total'],150000+fee)
        with self.assertRaises(ValueError):cod.quote(self.connect,{**self.req,'assisted':True,'delivery':'messenger','delivery_area':'invalid'})
        o=cod.create(self.connect,{**self.req,'assisted':True,'delivery':'messenger','delivery_area':'dn','expected_total':180000})
        with self.assertRaises(ValueError):cod.change(self.connect,{'ref':o['ref'],'status':'Confirmado','shipping':0})
        self.assertEqual(cod.change(self.connect,{'ref':o['ref'],'status':'Confirmado'})['total'],180000)
    def test_courier_collection_and_settlement(self):
        o=cod.create(self.connect,{**self.req,'assisted':True,'delivery':'messenger','delivery_area':'dn','expected_total':180000})
        ref=o['ref']
        for st in ['Confirmado','En preparación']:cod.change(self.connect,{'ref':ref,'status':st})
        with self.assertRaises(ValueError):cod.change(self.connect,{'ref':ref,'status':'Enviado'})
        cod.change(self.connect,{'ref':ref,'action':'assign','courier':'Mensajero prueba'})
        cod.change(self.connect,{'ref':ref,'status':'Enviado'})
        cod.change(self.connect,{'ref':ref,'status':'Entregado','payment_pending':True})
        with self.connect() as c:self.assertEqual(cod.dashboard(c)['delivered_due'],180000)
        data={'ref':ref,'action':'payment','received':180000,'payment_method':'cash','cash_holder':'courier'}
        cod.change(self.connect,data)
        with self.assertRaises(ValueError):cod.change(self.connect,data)
        with self.connect() as c:self.assertEqual(cod.dashboard(c)['unsettled_cash'],180000)
        with self.assertRaises(ValueError):cod.change(self.connect,{'ref':ref,'action':'settle'},'staff')
        cod.change(self.connect,{'ref':ref,'action':'settle'})
        with self.assertRaises(ValueError):cod.change(self.connect,{'ref':ref,'action':'settle'})
        with self.connect() as c:
            stats=cod.dashboard(c);self.assertEqual(stats['unsettled_cash'],0);self.assertEqual(stats['daily']['settled'],180000)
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

    def test_private_tracking_and_dashboard(self):
        o=cod.create(self.connect,self.req)
        self.assertEqual(len(o["tracking_code"]),32)
        self.assertEqual(cod.create(self.connect,self.req)["tracking_code"],o["tracking_code"])
        with self.connect() as c:
            self.assertIsNone(cod.track(c,{"ref":o["ref"],"code":"0"*32}))
            self.assertIsNone(cod.track(c,{"ref":"CTL-"+"0"*16,"code":o["tracking_code"]}))
            tracked=cod.track(c,{"ref":o["ref"],"code":o["tracking_code"]})
            self.assertEqual(tracked["status"],"Solicitado")
            self.assertEqual(set(tracked),{"ref","status","payment","created","pickup","total","history"})
            self.assertNotIn("tracking_code",cod.list_orders(c)[0])
            self.assertEqual(cod.dashboard(c)["counts"]["Solicitado"],1)
            self.assertEqual(cod.dashboard(c)["pending_payment"],170000)
        cod.change(self.connect,{"ref":o["ref"],"status":"Confirmado"},actor="private-admin")
        with self.connect() as c:
            tracked=cod.track(c,{"ref":o["ref"],"code":o["tracking_code"]})
            self.assertEqual(tracked["status"],"Confirmado")
            self.assertNotIn("actor",tracked["history"][-1])
            self.assertEqual(cod.dashboard(c)["counts"]["Solicitado"],0)
        cod.change(self.connect,{"ref":o["ref"],"status":"Cancelado"})
        with self.connect() as c:
            self.assertEqual(cod.dashboard(c)["pending_payment"],0)

    def test_saved_cart_consent_and_conversion(self):
        req={"request_id":"saved-cart-test-0001","consent":True,"reminder":True,"phone":"8295550101","items":[{"id":1,"qty":1}]}
        saved=retention.save(self.connect,req)
        self.assertEqual(saved,retention.save(self.connect,req))
        self.assertEqual(self.stock(),2)
        with self.connect() as c:
            self.assertIsNone(retention.view(c,{**saved,"code":"0"*32}))
            view=retention.view(c,saved)
            self.assertTrue(view["items"][0]["available"])
            self.assertNotIn("phone",view)
            self.assertEqual(retention.reminders(c),[])
            c.execute("UPDATE saved_carts SET created=? WHERE ref=?",(int(time.time())-86401,saved["ref"]))
            self.assertEqual(len(retention.reminders(c)),1)
        cod.create(self.connect,{**self.req,"saved_cart":{"ref":saved["ref"],"code":saved["code"]}})
        with self.connect() as c:
            self.assertIsNone(retention.view(c,saved))
            self.assertEqual(retention.reminders(c),[])
        self.assertEqual(self.stock(),1)
    def test_saved_cart_expiry_and_revocation(self):
        req={"request_id":"saved-cart-test-0002","consent":True,"reminder":False,"phone":"8295550101","items":[{"id":1,"qty":1}]}
        with self.assertRaises(ValueError):retention.save(self.connect,{**req,"consent":False})
        saved=retention.save(self.connect,req)
        with self.connect() as c:
            self.assertEqual(retention.find(c,saved)[1]["phone"],"")
            self.assertTrue(retention.delete(c,saved))
            self.assertFalse(retention.delete(c,saved))
        saved=retention.save(self.connect,{**req,"request_id":"saved-cart-test-0003","reminder":True})
        with self.connect() as c:
            c.execute("UPDATE saved_carts SET created=? WHERE ref=?",(int(time.time())-86401,saved["ref"]))
            retention.contacted(c,saved["ref"])
            self.assertEqual(retention.reminders(c),[])
            self.assertEqual(retention.find(c,saved)[1]["phone"],"")
            with self.assertRaises(ValueError):retention.contacted(c,saved["ref"])
            c.execute("UPDATE saved_carts SET created=? WHERE ref=?",(int(time.time())-retention.TTL-1,saved["ref"]))
            self.assertIsNone(retention.view(c,saved))
            retention.purge(c)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM saved_carts").fetchone()[0],0)

    def test_commercial_document_and_issuer_snapshot(self):
        with self.connect() as c:
            old=docs.read(c)
            config={**old["data"],"legal_name":"Empresa de prueba","tax_id":"123456789"}
            docs.save(c,{"revision":old["revision"],"data":config})
        o=cod.create(self.connect,self.req)
        with self.connect() as c:
            p=docs.order(c,o["ref"])
            self.assertTrue(p.startswith(b"%PDF-1.4"))
            self.assertIn(b"NO ES COMPROBANTE FISCAL",p)
            self.assertIn(b"Resumen comercial del pedido",p)
            self.assertNotIn(b"Recibo comercial de pago",p)
            self.assertIn(b"Empresa de prueba",p)
            self.assertIn(b"RD$ 1,700.00",p)
            self.assertNotIn(o["tracking_code"].encode(),p)
            self.assertNotIn(b"8090000000",p)
            self.assertIsNone(docs.order(c,"missing"))
            x=docs.read(c)
            docs.save(c,{"revision":x["revision"],"data":{**x["data"],"legal_name":"Nuevo emisor"}})
            self.assertIn(b"Empresa de prueba",docs.order(c,o["ref"]))
            self.assertNotIn(b"Nuevo emisor",docs.order(c,o["ref"]))
        for status in ["Confirmado","En preparación","Enviado"]:
            cod.change(self.connect,{"ref":o["ref"],"status":status})
        cod.change(self.connect,{"ref":o["ref"],"status":"Entregado","received":170000})
        with self.connect() as c:
            p=docs.order(c,o["ref"])
            self.assertIn(b"Recibo comercial de pago",p)
            self.assertIn(b"Importe recibido: RD$ 1,700.00",p)
        many=[{"name":"Concepto (especial) "+str(i),"qty":1,"unit":100,"total":100} for i in range(100)]
        p=docs.pdf("Prueba","TEST",[],many,[("Total",10000)],["Texto largo "*200],docs.DEFAULT)
        self.assertGreater(p.count(b"/Type /Page "),1)
        offset=int(p.split(b"startxref\n")[-1].splitlines()[0])
        self.assertEqual(p[offset:offset+4],b"xref")

    def test_marketing_counts_and_paid_ranking(self):
        with self.connect() as c:
            marketing.init(c)
            self.assertFalse(marketing.event(c,{"event":"page_view","consent":True}))
            with self.assertRaises(ValueError):marketing.event(c,{"event":"page_view","consent":False})
            old=marketing.read(c)
            x={"revision":old["revision"],"data":{**old["data"],"internal":True,"ga_id":"G-TEST1234","meta_id":"1234567890"}}
            self.assertIsNotNone(marketing.save(c,x))
            self.assertIsNone(marketing.save(c,x))
            self.assertTrue(marketing.event(c,{"event":"page_view","consent":True}))
            with self.assertRaises(ValueError):marketing.event(c,{"event":"page_view","consent":True,"phone":"123"})
            self.assertEqual(marketing.report(c)["counts"]["page_view"],1)
            self.assertNotIn("ga_id",marketing.public(c))
            self.assertEqual(marketing.public(c)["bestsellers"],[])
        o=cod.create(self.connect,self.req)
        with self.connect() as c:self.assertEqual(marketing.ranking(c),[])
        for status in ["Confirmado","En preparación","Enviado"]:
            cod.change(self.connect,{"ref":o["ref"],"status":status})
        cod.change(self.connect,{"ref":o["ref"],"status":"Entregado","received":170000})
        with self.connect() as c:
            self.assertIn(1,marketing.public(c)["bestsellers"])
            self.assertEqual(marketing.ranking(c)[0]["units"],1)

    def test_verified_reviews_and_moderation(self):
        o=cod.create(self.connect,self.req)
        ref=o["ref"]
        with self.connect() as c:
            reviews.init(c)
            self.assertEqual(reviews.eligible(c,ref),[])
        for status in ["Confirmado","En preparación","Enviado"]:
            cod.change(self.connect,{"ref":ref,"status":status})
        cod.change(self.connect,{"ref":ref,"status":"Entregado","received":170000})
        with self.connect() as c:
            self.assertEqual(reviews.eligible(c,ref)[0]["id"],1)
            req={"product_id":1,"alias":"Comprador","rating":3,"comment":"Buen equipo, entrega lenta","consent":True}
            with self.assertRaises(ValueError):reviews.submit(c,{**req,"consent":False},ref)
            r=reviews.submit(c,req,ref)
            self.assertEqual(reviews.public(c,1)["count"],0)
            with self.assertRaises(ValueError):reviews.submit(c,req,ref)
            mod={"id":r["id"],"revision":0,"status":"published","comment":"Buen equipo, entrega lenta","reply":"Gracias por tu opinión","reason":""}
            with self.assertRaises(ValueError):reviews.moderate(c,{**mod,"rating":5})
            with self.assertRaises(ValueError):reviews.moderate(c,{**mod,"comment":"Texto cambiado"})
            reviews.moderate(c,mod)
            self.assertEqual(reviews.public(c,1)["average"],3)
            self.assertIsNone(reviews.moderate(c,mod))
            reviews.moderate(c,{**mod,"revision":1,"comment":"Buen equipo, entrega lenta.","reason":"Puntuación del texto"})
            pub=reviews.public(c,1)
            self.assertTrue(pub["reviews"][0]["edited"])
            self.assertEqual(pub["reviews"][0]["rating"],3)
            self.assertNotIn("id",pub["reviews"][0])
            row=reviews.admin(c)[0]
            self.assertEqual(row["original"]["comment"],req["comment"])
            self.assertEqual(len(row["audit"]),2)
            reviews.moderate(c,{**mod,"revision":2,"status":"hidden","reason":"Solicitud del comprador"})
            self.assertEqual(reviews.public(c,1)["count"],0)

    def test_variant_identity_inventory_and_prices(self):
        group="ab"*16
        with self.connect() as c:
            rev,d=cod.snapshot(c)
            base=d[cod.PRODUCTS][0]
            base["active"]=False
            base["variant_template_hidden"]=True
            for pid,buttons,color,price,stock in [(10001,"1","Blanco",1500,5),(10002,"2","Blanco",1800,4),(10003,"2","Dorado",2200,1)]:
                p={**base,"id":pid,"active":True,"variant_group":group,"variant_title":"Interruptor prueba","variant_type":"switch","variant_options":{"Botones":buttons,"Color":color},"name":"Interruptor prueba · "+buttons+" · "+color,"sku":"SKU-"+str(pid),"price":price,"sale":0,"proPrice":None,"stock":stock}
                p.pop("variant_template_hidden")
                d[cod.PRODUCTS].append(p)
            variants.validate(d)
            cod.update_stock(c,d)
            bad=copy.deepcopy(d)
            bad[cod.PRODUCTS][-1]["variant_options"]["Color"]="Negro"
            with self.assertRaises(ValueError):variants.protect_identity(d,bad)
            duplicate=copy.deepcopy(d)
            p=copy.deepcopy(duplicate[cod.PRODUCTS][-1]);p["id"]=10004;p["sku"]="SKU-10004";duplicate[cod.PRODUCTS].append(p)
            with self.assertRaises(ValueError):variants.validate(duplicate)
        req={**self.req,"items":[{"id":10003,"qty":1}],"expected_total":240000}
        self.assertEqual(cod.quote(self.connect,req)["total"],240000)
        order=cod.create(self.connect,req)
        with self.connect() as c:
            _,d=cod.snapshot(c)
            byid={p["id"]:p for p in d[cod.PRODUCTS]}
            self.assertEqual(byid[10003]["stock"],0)
            self.assertEqual(byid[10002]["stock"],4)
            self.assertEqual(byid[10001]["stock"],5)
        with self.assertRaises(ValueError):cod.quote(self.connect,req)
        cod.change(self.connect,{"ref":order["ref"],"status":"Cancelado"})
        with self.connect() as c:
            _,d=cod.snapshot(c)
            self.assertEqual(next(p for p in d[cod.PRODUCTS] if p["id"]==10003)["stock"],1)
            reviews.init(c)
        # Buy a different variant, deliver and publish an authentic review.
        req2={**req,"request_id":"variant-review-0002","items":[{"id":10002,"qty":1}],"expected_total":200000}
        order2=cod.create(self.connect,req2)
        for status in ["Confirmado","En preparación","Enviado"]:
            cod.change(self.connect,{"ref":order2["ref"],"status":status})
        cod.change(self.connect,{"ref":order2["ref"],"status":"Entregado","received":200000})
        with self.connect() as c:
            r=reviews.submit(c,{"product_id":10002,"alias":"Comprador","rating":4,"comment":"Variante blanca de prueba","consent":True},order2["ref"])
            reviews.moderate(c,{"id":r["id"],"revision":0,"status":"published","comment":"Variante blanca de prueba","reply":"","reason":""})
            public=reviews.public(c,10003)
            self.assertTrue(public["family"])
            self.assertEqual(public["count"],1)
            self.assertEqual(public["average"],4)
            self.assertEqual(public["reviews"][0]["variant"],{"Botones":"2","Color":"Blanco"})
            self.assertEqual(reviews.public(c,10001),public)
            _,d=cod.snapshot(c)
            next(p for p in d[cod.PRODUCTS] if p["id"]==10002)["active"]=False
            cod.update_stock(c,d)
            self.assertEqual(reviews.public(c,10003)["count"],0)


if __name__=='__main__':unittest.main()
