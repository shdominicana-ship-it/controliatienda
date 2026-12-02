"""Integration test with temporary DB and no real credentials."""
import os,subprocess,tempfile,time,json,urllib.request,urllib.error,http.cookiejar,re,sys,socket
from pathlib import Path
ROOT=Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as td:
 env={**os.environ,'CONTROLIA_DB':td+'/test.sqlite','CONTROLIA_ADMIN_PASSWORD':'test-only-password-123!'}
 with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
 base=f'http://127.0.0.1:{port}'
 def start():
  p=subprocess.Popen([sys.executable,str(ROOT/'server.py'),'--port',str(port)],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
  for _ in range(60):
   try:urllib.request.urlopen(base+'/api/catalog',timeout=1).close();return p
   except:time.sleep(.1)
  p.terminate();raise RuntimeError('server failed to start')
 proc=start()
 jar=http.cookiejar.CookieJar();client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
 def req(path,body=None,csrf=None,origin=True,auth=True):
  headers={}
  if origin:headers['Origin']=base
  if csrf:headers['X-CSRF-Token']=csrf
  if isinstance(body,dict):body=json.dumps(body).encode();headers['Content-Type']='application/json'
  if isinstance(body,bytes) and path=='/login':headers['Content-Type']='application/x-www-form-urlencoded'
  r=urllib.request.Request(base+path,data=body,headers=headers)
  try:
   with (client.open(r) if auth else urllib.request.urlopen(r)) as f:return f.status,f.read().decode()
  except urllib.error.HTTPError as e:return e.code,e.read().decode()
 try:
  assert req('/api/admin',auth=False)[0]==401
  assert req('/api/publish',{},auth=False)[0]==401
  print('PASS: anonymous admin API and write denied')
  assert req('/login',b'password=wrong')[0]==401
  assert req('/login',b'password=test-only-password-123%21',origin=False)[0]==403
  code,html=req('/login',b'password=test-only-password-123%21');assert code==200
  payload=json.loads(re.search(r'window.CONTROLIA_SERVER=(.*?);</script>',html).group(1));assert payload['admin']
  csrf=payload['csrf']; rev=payload['revision']; data=payload['data']
  assert req('/api/publish',{'revision':rev,'data':data})[0]==403
  print('PASS: password, session and CSRF checks')
  data['nexora-products-v2'][0].update(price=2000,sale=0,proPrice=1100)
  data['controlia-store-commercial-v7']['1']={'cost':900,'supplier':'PRIVATE TEST'}
  data['controlia-store-customers-v6'].append({'email':'PRIVATE_EMAIL_TEST'})
  data['controlia-store-cod-v8']['headline']='Paga cuando recibas tu pedido'
  body={'revision':rev,'data':data}
  assert req('/api/publish',body,csrf)[0]==200
  assert req('/api/publish',body,csrf)[0]==409
  code,text=req('/api/catalog',auth=False);d=json.loads(text);assert code==200 and d['nexora-products-v2'][0]['price']==2000 and 'proPrice' not in d['nexora-products-v2'][0];assert 'PRIVATE TEST' not in text and 'PRIVATE_EMAIL_TEST' not in text and 'commercial' not in text
  public=req('/',auth=False)[1];assert 'PRIVATE TEST' not in public and 'PRIVATE_EMAIL_TEST' not in public and 'Paga cuando recibas' in public
  print('PASS: publication, stale revision conflict, public privacy and payment message')
  assert req('/logout',b'',csrf)[0]==200 and req('/api/admin')[0]==401
  print('PASS: logout invalidates session')
  proc.terminate();proc.wait();proc=start();assert json.loads(req('/api/catalog',auth=False)[1])['nexora-products-v2'][0]['price']==2000
  print('PASS: SQLite persists after restart')
  # El catálogo público no debe mostrar tarifas privadas, salvo tarifa efectiva autorizada.
  code,html=req('/login',b'password=test-only-password-123%21');assert code==200
  payload=json.loads(re.search(r'window.CONTROLIA_SERVER=(.*?);</script>',html).group(1))
  csrf=payload['csrf'];data=payload['data'];rev=payload['revision']
  data['nexora-products-v2'][0].update(variant_group='test-family',variant_title='Familia prueba',variant_type='custom',variant_options={'Color':'Blanco'},stock_mode='tracked')
  data['nexora-products-v2'][1].update(price=0,sale=0,proPrice=700)
  assert req('/api/publish',{'revision':rev,'data':data},csrf)[0]==200
  professional=dict(login='test-dealer',name='Dealer prueba',password='test-account-password',kind='professional')
  assert req('/api/account/register',professional)[0]==201
  assert req('/api/account/login',professional)[0]==200
  me=json.loads(req('/api/account')[1]);assert me['approval']=='pending'
  def catalog(auth=True):return json.loads(req('/api/catalog',auth=auth)[1])['nexora-products-v2']
  assert catalog()[0]['variant_options']=={'Color':'Blanco'}
  assert 'professionalPrice' not in catalog()[0] and 'proPrice' not in catalog()[0]
  assert req('/api/admin/account',{'id':me['id'],'action':'approved'},csrf)[0]==200
  assert catalog()[0]['professionalPrice']==1100
  assert catalog()[1]['professionalPrice']==700
  assert 'proPrice' not in catalog()[0] and 'professionalPrice' not in catalog(False)[0]
  payload=json.loads(re.search(r'window.CONTROLIA_SERVER=(.*?);</script>',req('/')[1]).group(1))
  assert payload['professional'] and payload['data']['nexora-products-v2'][0]['professionalPrice']==1100
  assert req('/api/admin/account',{'id':me['id'],'action':'rejected'},csrf)[0]==200
  assert 'professionalPrice' not in catalog()[0]
  assert req('/api/account/logout',{},me['csrf'])[0]==200
  assert req('/logout',b'',csrf)[0]==200
  print('PASS: variant fields and approved dealer catalog, revocation and privacy')
  account={'login':'test-retail','name':'Prueba','password':'test-account-password','kind':'retail'}
  assert req('/api/account/register',{**account,'kind':'orders'})[0]==400
  assert req('/api/account/register',account)[0]==201
  assert req('/api/account/login',account)[0]==200
  me=json.loads(req('/api/account')[1]);assert me['role']=='retail'
  assert req('/api/admin')[0]==401 and req('/api/admin/accounts')[0]==401
  assert req('/api/staff/orders')[0]==403
  assert req('/api/staff/order',{},me['csrf'])[0]==403
  assert req('/api/account/history')[0]==200
  assert req('/api/account/logout',{},me['csrf'])[0]==200
  assert req('/api/account')[0]==401
  code,html=req('/login',b'password=test-only-password-123%21');assert code==200
  csrf=json.loads(re.search(r'window.CONTROLIA_SERVER=(.*?);</script>',html).group(1))['csrf']
  staff={'login':'test-operator','name':'Operador prueba','password':'test-account-password'}
  assert req('/api/admin/staff',staff,csrf)[0]==200
  assert req('/logout',b'',csrf)[0]==200
  assert req('/api/account/login',staff)[0]==200
  assert req('/api/staff/orders')[0]==200
  assert req('/api/admin')[0]==401 and req('/api/admin/accounts')[0]==401
  assert req('/api/account/history')[0]==403
  assert req('/api/staff/order',{})[0]==403
  assert req('/api/admin/reports?start=2026-01-01&end=2026-01-02')[0]==401
  assert req('/api/admin/promotions')[0]==401
  assert req('/api/admin/promotion',{})[0]==401
  assert req('/api/campaigns',auth=False)[0]==200
  me=json.loads(req('/api/account')[1]);assert req('/api/account/logout',{},me['csrf'])[0]==200
  code,html=req('/login',b'password=test-only-password-123%21');assert code==200
  csrf=json.loads(re.search(r'window.CONTROLIA_SERVER=(.*?);</script>',html).group(1))['csrf']
  now=int(time.time())
  p=dict(name='Prueba promoción',mode='coupon',kind='percent',amount=10,code='HTTP10',minimum=0,limit=5,requirements=[],enabled=True,start=now-60,end=now+3600)
  assert req('/api/admin/promotion',p)[0]==403
  assert req('/api/admin/promotion',p,csrf)[0]==200
  assert req('/api/admin/promotions')[0]==200
  assert req('/api/admin/promotions',auth=False)[0]==401
  assert req('/api/admin/campaign',dict(title='Campaña prueba',body='',start=now-60,end=now+3600,enabled=True,countdown=True,products=[1]),csrf)[0]==200
  assert len(json.loads(req('/api/campaigns',auth=False)[1]))==1
  path='/api/admin/reports?start=2026-01-01&end=2026-01-02'
  assert req(path,auth=False)[0]==401
  code,report=req(path);assert code==200 and 'inventory' in json.loads(report)
  assert req('/api/admin/reports?start=invalid&end=invalid')[0]==400
  assert req('/api/admin/services',auth=False)[0]==401
  assert req('/api/advisor',auth=False)[0]==200
  plan=dict(goals=['lighting'],platform='',protocol='',budget=0,quantity=1,verified_only=False)
  code,out=req('/api/advisor/recommend',plan,auth=False);assert code==200 and json.loads(out)['groups'][0]['options']
  service=dict(request_id='http-service-test-0001',name='Prueba',phone='8090000000',zone='Prueba',kind='advice',consent=True,plan=plan,selections=[])
  code,out=req('/api/advisor/request',service,auth=False);assert code==201
  ref=json.loads(out)['ref']
  assert req('/api/admin/service',{'ref':ref,'status':'En revisión'},auth=False)[0]==401
  assert req('/api/admin/services')[0]==200
  assert req('/api/admin/service',{'ref':ref,'status':'En revisión'},csrf)[0]==200
  assert req('/api/admin/advisor',dict(enabled=False,installation=False,title='Prueba',intro='Prueba'),csrf)[0]==200
  assert req('/api/advisor/recommend',plan,auth=False)[0]==400
  assert req('/api/admin/site',auth=False)[0]==401
  code,out=req('/api/admin/site');assert code==200
  cfg=json.loads(out);cfg['data']['seo_title']='Prueba <script>bad</script>'
  cfg['data']['seo_description']='Descripción "prueba"'
  cfg['data']['flags']['registration']=False
  cfg['data']['hidden_menu']=['Audio']
  assert req('/api/admin/site',cfg)[0]==403
  assert req('/api/admin/site',cfg,csrf)[0]==200
  assert req('/api/admin/site',cfg,csrf)[0]==409
  page=req('/',auth=False)[1]
  assert 'Prueba &lt;script&gt;bad&lt;/script&gt;' in page and 'noindex,nofollow' in page
  assert req('/api/account/register',dict(login='new-user',name='Prueba',password='test-password-123',kind='retail'),auth=False)[0]==403
  assert req('/api/account/login',account,auth=False)[0]==200
  assert req('/health',auth=False)[0]==200
  import base64
  image='data:image/jpeg;base64,'+base64.b64encode(b'\xff\xd8\xfftest\xff\xd9').decode()
  assert req('/api/admin/photo',{'image':image},auth=False)[0]==401
  assert req('/api/admin/photo',{'image':image})[0]==403
  assert req('/api/admin/photo',{'image':'invalid'},csrf)[0]==400
  code,out=req('/api/admin/photo',{'image':image},csrf);assert code==201
  url=json.loads(out)['url']
  with urllib.request.urlopen(base+url) as r:
   assert r.headers.get_content_type()=='image/jpeg' and r.read()==b'\xff\xd8\xfftest\xff\xd9'
  print('PASS: health and protected JPEG uploads')
  print('PASS: site configuration permissions, revision, SEO and registration switch')
  print('PASS: advisor and private service workflow')
  print('PASS: private commercial reporting API')
  print('PASS: promotion administration, CSRF and public campaigns')
  print('PASS: customer and staff HTTP permissions, CSRF and logout')
 finally:proc.terminate();proc.wait()
