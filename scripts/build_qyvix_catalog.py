"""Build review branches from the public source and supplier JPEG audit."""
import json,shutil,sys
from pathlib import Path
from PIL import Image
audit,main,demo,source=map(Path,sys.argv[1:])
manifest=json.loads((source/"catalog-qyvix-2026-public-source.json").read_text())
rows=json.loads((audit/"products.json").read_text())
report=json.loads((audit/"report.json").read_text())
original={r["product"]["sku"]:r["product"] for r in manifest}
assert len(rows)==len(original)==102 and len(report)==102
assert {p["sku"] for p in rows}==set(original)
for p in rows:
    a=original[p["sku"]]
    for k in ("price","stock","id","sku","name","variant_group","variant_options"):
        assert p.get(k)==a.get(k),(p["sku"],k)
    assert "proPrice" not in p
    if p["image"]:
        assert p["image"]=="/images/products/"+p["sku"]+".jpg"
        with Image.open(audit/"images"/(p["sku"]+".jpg")) as im:im.load();assert im.format=="JPEG"
assert sum(p["stock"]==0 for p in rows)==15
def write(p,s):p.write_text(s,encoding="utf-8")
def read(p):return p.read_text(encoding="utf-8")
def dump(p,o):write(p,json.dumps(o,ensure_ascii=False,indent=2)+"\n")
for p in rows:
    n=int(p["sku"].split("-")[-1])
    if p["datasheet"] and 10<=n<=13:
        p.update(desc="Interruptor táctil para controlar la iluminación desde Tuya Smart o Smart Life. Permite temporizadores y automatizaciones.",platforms="Tuya Smart, Alexa, Google Home",tech="Instalación con neutro o capacitor según la ficha del proveedor. La cantidad de botones se selecciona en la ficha.",hub="No")
    elif p["datasheet"] and 14<=n<=19:
        p.update(desc="Interruptor táctil de vidrio templado con control Zigbee, requiere hub Tuya compatible.",platforms="Tuya Smart",tech="La ficha del proveedor indica relé de 10 A, neutro obligatorio y función repetidor Zigbee.",hub="Sí")
    elif p["datasheet"] and n==41:
        p.update(desc="Breaker inteligente de 1 polo para circuitos de 110 V, con supervisión y control mediante aplicación.",tech="Verificar calibre nominal y protecciones aplicables a la instalación antes de comprar.")
    elif p["datasheet"] and n==93:
        p.update(desc="Cerradura inteligente con cámara, pantalla y acceso por credenciales biométricas o digitales. Conectividad Wi-Fi.",platforms="Tuya Smart",tech="La ficha H32 indica Wi-Fi 2.4 GHz y batería de litio 4200 mAh. Confirmar cuerpo 6068 y configuración exacta.")
    p["verified"]="false"
for root in (main,demo/"docs"):
    dest=root/"images"/"products";dest.mkdir(parents=True,exist_ok=True)
    for p in rows:
        if p["image"]:shutil.copyfile(audit/"images"/(p["sku"]+".jpg"),dest/(p["sku"]+".jpg"))
    assert len(list(dest.glob("SHD-QY-*.jpg")))==sum(bool(p["image"]) for p in rows)
dump(main/"catalog-qyvix-2026-public.json",rows)
dump(main/"catalog-qyvix-2026-source-report.json",report)
seed=json.loads(read(main/"seed.json"));existing=seed["nexora-products-v2"]
assert len(existing)==42 and not any(p["sku"] in original for p in existing)
seed["nexora-products-v2"]=existing+rows
dump(main/"seed.json",seed)
for root,prefix in ((main,"/images/products/"),(demo/"docs","./images/products/")):
    path=root/"index.html";s=read(path)
    data=[dict(p,image=prefix+p["sku"]+".jpg" if p["image"] else "") for p in rows]
    anchor="const defaults=shellyCatalog2026;"
    assert s.count(anchor)==1
    s=s.replace(anchor,"const qyvixCatalog2026="+json.dumps(data,ensure_ascii=False,separators=(",",":"))+";\nconst defaults=[...shellyCatalog2026,...qyvixCatalog2026];",1)
    s=s.replace(r"SHD-SH-\d{3}\.jpg",r"SHD-(?:SH|QY)-\d{3}\.jpg")
    marker="// Refresh only technical data"
    idx=s.index(marker)
    s=s[:idx]+"""// Initial QYVIX import, preserving administrator edits.
if(!serverMode){try{
 if(localStorage.getItem('controlia-qyvix-catalog-20261123')!=='1'){
  const known=new Set(products.map(p=>p.sku));const ids=new Set(products.map(p=>p.id));
  const incoming=qyvixCatalog2026.filter(p=>!known.has(p.sku));
  if(incoming.some(p=>ids.has(p.id)))throw Error('ID de catálogo ya utilizado');
  products=[...products,...incoming];
  localStorage.setItem('nexora-products-v2',JSON.stringify(products));
  localStorage.setItem('controlia-qyvix-catalog-20261123','1');
 }
}catch(e){console.error('QYVIX import',e)}}
"""+s[idx:]
    s=s.replace("p.brand!=='Shelly'||String(v??'').trim()","!['Shelly','Qyvix'].includes(p.brand)||String(v??'').trim()")
    if root!=main:
        variant=read(main/"variants-v32b.js").replace("const server=window.CONTROLIA_SERVER;if(!server)return;","const server=window.CONTROLIA_SERVER||{admin:false};")
        write(root/"variants-v32b.js",variant)
        s=s.replace("</body>","<script src=\"./variants-v32b.js?v=qyvix2026\"></script></body>",1)
    write(path,s)
path=main/"server.py";s=read(path).replace(r"SHD-SH-\d{3}\.jpg",r"SHD-(?:SH|QY)-\d{3}\.jpg")
anchor="        if not c.execute('SELECT 1 FROM auth').fetchone():"
assert anchor in s
s=s.replace(anchor,"""        if not _TEST_SEED:
            c.execute('CREATE TABLE IF NOT EXISTS catalog_import_history (id TEXT PRIMARY KEY)')
            if not c.execute("SELECT 1 FROM catalog_import_history WHERE id='qy-public-2026-11-23'").fetchone():
                rev,raw=c.execute('SELECT revision,data FROM settings WHERE id=1').fetchone()
                d=json.loads(raw)
                known={p.get('sku') for p in d['nexora-products-v2']}
                ids={p['id'] for p in d['nexora-products-v2']}
                incoming=[p for p in SEED['nexora-products-v2'] if p.get('brand')=='Qyvix' and p['sku'] not in known]
                if any(p['id'] in ids for p in incoming):raise ValueError('ID QYVIX ya utilizado')
                if incoming:
                    d['nexora-products-v2'].extend(incoming)
                    validate(d)
                    c.execute('UPDATE settings SET revision=?,data=? WHERE id=1',(rev+1,json.dumps(d,ensure_ascii=False)))
                c.execute("INSERT INTO catalog_import_history VALUES('qy-public-2026-11-23')")
"""+anchor,1)
write(path,s)
for filename in ("readiness_v32.py","catalog-v9.js"):
    path=main/filename;write(path,read(path).replace(r"SHD-SH-\d{3}\.jpg",r"SHD-(?:SH|QY)-\d{3}\.jpg"))
path=main/"test_commercial_catalog.py";s=read(path)
s=s.replace('assert len(products)==42','assert len(products)==144').replace('assert len({p["sku"] for p in products})==42','assert len({p["sku"] for p in products})==144\n        qyvix=[p for p in products if p["brand"]=="Qyvix"]\n        assert len(qyvix)==102 and sum(p["stock"]==0 for p in qyvix)==15\n        assert not any("proPrice" in p for p in products)')
s=s.replace('        for p in products:\n            assert p["image"]','        for p in products:\n            if not p["image"]:\n                assert p["brand"]=="Qyvix";continue\n            assert p["image"]')
s=s.replace('PASS: 42/42 actual catalog JPEGs served locally','PASS: all assigned commercial catalog JPEGs served locally')
s=s.replace('assert imgs.count()==42','assert imgs.count()>=42')
s=s.replace('PASS: all 42 photos decoded','PASS: all displayed catalog photos decoded')
write(path,s)
path=main/"scripts/test-production-runtime.sh";s=read(path).replace("assert len(products)==42","assert len(products)==144").replace('for p in products:assert req(p["image"]).startswith(b"\\xff\\xd8\\xff")','for p in products:\n    if p["image"]:assert req(p["image"]).startswith(b"\\xff\\xd8\\xff")').replace("42 local JPEGs","catalog local JPEGs");write(path,s)
shutil.copyfile(source/"scripts/import_qyvix_private.py",main/"import_qyvix_private.py")
path=main/"docs/PRODUCTION-LAUNCH.md";s=read(path).replace("41 precios positivos y el Shelly EM","precios públicos vigentes y el Shelly EM")
s+="\n## Carga privada de QYVIX antes de publicar\nEl repositorio público contiene Precio 1; no contiene Precio Dealer. Conserva QYVIX_Importacion_Privada.json fuera del repositorio y con permisos 600. Inicializa primero solo el servicio app, sin proxy público, y ejecuta:\n\n    docker compose -p controlia-production --env-file .env.production -f compose.production.yml up -d --build --wait app\n    docker compose -p controlia-production --env-file .env.production -f compose.production.yml exec -T app python import_qyvix_private.py < \"$HOME/QYVIX_Importacion_Privada.json\"\n\nLa carga privada aplica 102 precios Dealer por SKU y fotos del PDF solo cuando falta una foto web. No reemplaza fotos o precios Dealer ya editados. Verificar catálogo y cuenta Dealer autorizada antes de publicar. El documento fuente indica precios sin ITBIS; confirmar tratamiento fiscal. Nunca subir el JSON a GitHub.\n"
write(path,s)
print("144 referencias; QYVIX=102; agotados=15; imágenes web locales=",sum(bool(p["image"]) for p in rows))
