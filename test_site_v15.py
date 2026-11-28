import copy,json,sqlite3,tempfile,unittest
from pathlib import Path
import site_v15 as site

class SiteTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'test.sqlite'
        self.c=sqlite3.connect(self.path)
        self.c.execute('CREATE TABLE settings(id INTEGER PRIMARY KEY,revision INTEGER,data TEXT)')
        seed=json.loads(Path(__file__).with_name('seed.json').read_text(encoding='utf-8'))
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
    def test_metadata_escape(self):
        d=copy.deepcopy(site.DEFAULT);d['seo_title']='<script>bad</script>';d['seo_description']='" onload="bad'
        self.assertNotIn('<script>',site.title(d,{}))
        self.assertIn('&quot;',site.meta(d));self.assertIn('noindex',site.meta(d))

if __name__=='__main__':unittest.main()
