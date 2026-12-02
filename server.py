"""CONTROLIA local pilot. Python 3.10+, standard library only."""
import argparse, getpass, hashlib, hmac, json, os, re, secrets, sqlite3, time
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from urllib.parse import urlsplit, parse_qs
from threading import Lock, BoundedSemaphore
import orders_v10 as cod
import promotions_v12 as promotions
import reports_v13 as reports
import advisor_v14 as advisor
import site_v15 as site
import deployment_v16 as deployment
import media_v16 as media
import accounts_v11 as accounts
import banners_v22 as banners
import recommendations_v24 as recommendations
import kits_v25 as kits
import wholesale_v27 as wholesale
import retention_v28 as retention
import documents_v29b as documents
import marketing_v30 as marketing
import reviews_v30b as reviews
import security_v31a as security
import recovery_v31b as recovery
import readiness_v32 as readiness
import variants_v32b as variants
from contextlib import closing
ROOT=Path(__file__).resolve().parent
# Test fixtures require an explicit local, disposable database.
_TEST_SEED=os.environ.get('CONTROLIA_TEST_SEED')=='1'
if _TEST_SEED and (os.environ.get('CONTROLIA_MODE','local')!='local' or not os.environ.get('CONTROLIA_DB')):
    raise RuntimeError('Los datos de prueba requieren modo local y una base de datos explícita.')
SEED=json.loads((ROOT/('seed.test.json' if _TEST_SEED else 'seed.json')).read_text(encoding='utf-8'))
DB=Path(os.environ.get('CONTROLIA_DB',ROOT/'data'/'controlia.sqlite3'))
CATALOG_PHOTO=re.compile(r'/images/products/SHD-(?:SH|QY)-\d{3}\.jpg')
MAX=4_000_000
DEPLOY=deployment.settings()
PUBLIC={'nexora-cats-v3','nexora-brands-v3','nexora-products-v2','nexora-identity-v2','nexora-hero-v3','controlia-store-contact-v4','controlia-store-content-v7','controlia-store-cod-v8'}
PRODUCT_FIELDS={'id','name','brand','cat','sub','price','sale','stock','stock_mode','active','image','art','desc','model','sku','voltage','warranty','hub','verified','datasheet','tech','protocols','platforms','variant_group','variant_title','variant_type','variant_options','audio_role','audio_mount','audio_power_type','audio_ohms','audio_rms','audio_tv','audio_channels','audio_sub_skus','audio_rear_skus'}
SESSIONS={}; LIMITS=security.RateLimits(); LOCK=Lock()
SMTP=recovery.settings()

def connect():
    c=sqlite3.connect(DB,timeout=10); c.execute('PRAGMA busy_timeout=10000'); return c

def init(password=None):
    DB.parent.mkdir(parents=True,exist_ok=True)
    with connect() as c:
        c.execute('CREATE TABLE IF NOT EXISTS settings (id INTEGER PRIMARY KEY CHECK(id=1), revision INTEGER NOT NULL, data TEXT NOT NULL)')
        cod.init(c)
        accounts.init(c)
        recovery.init(c)
        advisor.init(c)
        site.init(c)
        media.init(c)
        banners.init(c)
        recommendations.init(c)
        kits.init(c)
        wholesale.init(c)
        retention.init(c)
        marketing.init(c)
        reviews.init(c)
        c.execute('CREATE TABLE IF NOT EXISTS auth (id INTEGER PRIMARY KEY CHECK(id=1), salt TEXT, digest TEXT)')
        c.execute('INSERT OR IGNORE INTO settings VALUES(1,0,?)',(json.dumps(SEED,ensure_ascii=False),))
        rev,raw=c.execute('SELECT revision,data FROM settings WHERE id=1').fetchone()
        data=json.loads(raw);identity=data['nexora-identity-v2']
        if identity=={'name':'CONTROLIA','subtitle':'SMART TECH','color':'#155eea','logo':''}:
            data['nexora-identity-v2']=SEED['nexora-identity-v2'].copy()
            c.execute('UPDATE settings SET revision=?,data=? WHERE id=1',(rev+1,json.dumps(data,ensure_ascii=False)))
        if not _TEST_SEED:
            aliases=json.loads((ROOT/'catalog-photo-sources.json').read_text(encoding='utf-8'))
            current_rev,current_raw=c.execute('SELECT revision,data FROM settings WHERE id=1').fetchone()
            current=json.loads(current_raw);changed=False
            for p in current['nexora-products-v2']:
                sku=p.get('sku');old=p.get('image','')
                if sku in aliases and (not old or old in aliases[sku]):
                    new='/images/products/'+sku+'.jpg'
                    if (ROOT/new.lstrip('/')).is_file():
                        p['image']=new;changed=True
            if changed:c.execute('UPDATE settings SET revision=?,data=? WHERE id=1',(current_rev+1,json.dumps(current,ensure_ascii=False)))
        if not _TEST_SEED:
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
        if not _TEST_SEED:
            if not c.execute("SELECT 1 FROM catalog_import_history WHERE id='qy-specs-20261201-v1'").fetchone():
                delta=json.loads((ROOT/'catalog-qyvix-specs-v1-delta.json').read_text(encoding='utf-8'))
                rev,raw=c.execute('SELECT revision,data FROM settings WHERE id=1').fetchone()
                d=json.loads(raw);changed=False
                for p in d['nexora-products-v2']:
                    if p.get('brand')!='Qyvix':continue
                    for k,v in delta.get(p.get('sku'),{}).items():
                        if p.get(k,'')==v['old']:
                            p[k]=v['new'];changed=True
                if changed:
                    validate(d)
                    c.execute('UPDATE settings SET revision=?,data=? WHERE id=1',(rev+1,json.dumps(d,ensure_ascii=False)))
                c.execute("INSERT INTO catalog_import_history VALUES('qy-specs-20261201-v1')")
        if not _TEST_SEED and not c.execute("SELECT 1 FROM catalog_import_history WHERE id='moes-public-2026-08-28'").fetchone():
            rev,raw=c.execute('SELECT revision,data FROM settings WHERE id=1').fetchone()
            d=json.loads(raw)
            known={p.get('sku') for p in d['nexora-products-v2']}
            ids={p['id'] for p in d['nexora-products-v2']}
            incoming=[p for p in SEED['nexora-products-v2'] if p.get('brand')=='MOES' and p['sku'] not in known]
            if any(p['id'] in ids for p in incoming):raise ValueError('ID MOES ya utilizado')
            if incoming:
                d['nexora-products-v2'].extend(incoming)
                validate(d)
                c.execute('UPDATE settings SET revision=?,data=? WHERE id=1',(rev+1,json.dumps(d,ensure_ascii=False)))
            c.execute("INSERT INTO catalog_import_history VALUES('moes-public-2026-08-28')")
        # Add MOES references supplied only in the Dealer quotation; public price remains zero.
        if not _TEST_SEED and not c.execute("SELECT 1 FROM catalog_import_history WHERE id='moes-zero-retail-v1'").fetchone():
            rev,raw=c.execute('SELECT revision,data FROM settings WHERE id=1').fetchone()
            d=json.loads(raw)
            known={p.get('sku') for p in d['nexora-products-v2']}
            ids={p['id'] for p in d['nexora-products-v2']}
            codes={'MOES-SH0410','MOES-SH0414','MOES-SH0415','MOES-SH0417','MOES-SH0424'}
            incoming=[p for p in SEED['nexora-products-v2'] if p.get('sku') in codes and p['sku'] not in known]
            if any(p['id'] in ids for p in incoming):raise ValueError('ID MOES ya utilizado')
            if incoming:
                d['nexora-products-v2'].extend(incoming)
                validate(d)
                c.execute('UPDATE settings SET revision=?,data=? WHERE id=1',(rev+1,json.dumps(d,ensure_ascii=False)))
            c.execute("INSERT INTO catalog_import_history VALUES('moes-zero-retail-v1')")
        # Verified MOES catalog enrichment, only replacing unchanged fields.
        if not _TEST_SEED and not c.execute("SELECT 1 FROM catalog_import_history WHERE id='moes-verified-20261201-v3'").fetchone():
            rev,raw=c.execute('SELECT revision,data FROM settings WHERE id=1').fetchone()
            d=json.loads(raw)
            changes={x['sku']:x for x in json.loads('[{"sku":"MOES-SH0061","old":{"model":"Interruptor táctil Wi-Fi sin neutro","datasheet":"https://teknopolis.com.do/control-de-luces/18-ws-usl1-w-interruptor-sencillo-inteligente-blanco-.html","verified":"true","voltage":"95–130 V CA","protocols":"Wi-Fi, RF, Bluetooth","platforms":"Tuya Smart, Alexa, Google Home","hub":"No","desc":"Interruptor táctil Wi-Fi sin neutro. Botones: 1 · Color: Blanco.","tech":"No requiere neutro. Capacitor incluido según Teknópolis; carga LED/CFL 3–100 W por botón. RF 433 MHz. Referencia del fabricante: WS-USL1-W."},"next":{"model":"WS-USL1-W","datasheet":"https://teknopolis.com.do/control-de-luces/18-ws-usl1-w-interruptor-sencillo-inteligente-blanco-.html","verified":"true","voltage":"95–130 V CA","protocols":"Wi-Fi, RF","platforms":"Tuya Smart, Alexa, Google Home","hub":"No","desc":"Interruptor táctil de vidrio blanco de 1 botón sin neutro, con control remoto y memoria de encendido.","tech":"Wi-Fi 2.4 GHz, RF 433 MHz (1527); Bluetooth para emparejamiento. Capacitor incluido según distribuidor. Carga por canal: incandescente 3–300 W, LED/CFL 3–100 W."}},{"sku":"MOES-SH0062","old":{"model":"Interruptor táctil Wi-Fi sin neutro","datasheet":"https://teknopolis.com.do/control-de-luces/19-ws-usl2-w-interruptor-doble-inteligente-blanco.html","verified":"true","voltage":"95–130 V CA","protocols":"Wi-Fi, RF, Bluetooth","platforms":"Tuya Smart, Alexa, Google Home","hub":"No","desc":"Interruptor táctil Wi-Fi sin neutro. Botones: 2 · Color: Blanco.","tech":"No requiere neutro. Capacitor incluido según Teknópolis; carga LED/CFL 3–100 W por botón. RF 433 MHz. Referencia del fabricante: WS-USL2-W."},"next":{"model":"WS-USL2-W","datasheet":"https://teknopolis.com.do/control-de-luces/19-ws-usl2-w-interruptor-doble-inteligente-blanco.html","verified":"true","voltage":"95–130 V CA","protocols":"Wi-Fi, RF","platforms":"Tuya Smart, Alexa, Google Home","hub":"No","desc":"Interruptor táctil de vidrio blanco de 2 botones sin neutro, con control remoto y memoria de encendido.","tech":"Wi-Fi 2.4 GHz, RF 433 MHz (1527); Bluetooth para emparejamiento. Capacitor incluido según distribuidor. Carga por canal: incandescente 3–300 W, LED/CFL 3–100 W."}},{"sku":"MOES-SH0063","old":{"model":"Interruptor táctil Wi-Fi sin neutro","datasheet":"https://teknopolis.com.do/control-de-luces/20-ws-usl1-w-interruptor-sencillo-inteligente-blanco-.html","verified":"true","voltage":"95–130 V CA","protocols":"Wi-Fi, RF, Bluetooth","platforms":"Tuya Smart, Alexa, Google Home","hub":"No","desc":"Interruptor táctil Wi-Fi sin neutro. Botones: 3 · Color: Blanco.","tech":"No requiere neutro. Capacitor incluido según Teknópolis; carga LED/CFL 3–100 W por botón. RF 433 MHz. Referencia del fabricante: WS-USL3-W."},"next":{"model":"WS-USL3-W","datasheet":"https://teknopolis.com.do/control-de-luces/20-ws-usl1-w-interruptor-sencillo-inteligente-blanco-.html","verified":"true","voltage":"95–130 V CA","protocols":"Wi-Fi, RF","platforms":"Tuya Smart, Alexa, Google Home","hub":"No","desc":"Interruptor táctil de vidrio blanco de 3 botones sin neutro, con control remoto y memoria de encendido.","tech":"Wi-Fi 2.4 GHz, RF 433 MHz (1527); Bluetooth para emparejamiento. Capacitor incluido según distribuidor. Carga por canal: incandescente 3–300 W, LED/CFL 3–100 W."}},{"sku":"MOES-SH0160","old":{"model":"Interruptor Wi-Fi Matter con neutro","datasheet":"","verified":"false","voltage":"90-250V","protocols":"Wi-Fi, Matter","platforms":"","hub":"","desc":"Interruptor Wi-Fi Matter con neutro. Botones: 1.","tech":"Requiere conductor neutro; conectividad Matter sobre Wi-Fi. Referencia del fabricante: WS-US1-MS."},"next":{"model":"WS-US1-MS","datasheet":"https://moeshouse.com/products/matter-wifi-smart-light-switch-glass-panel-neutral-wire-required-us-standard","verified":"true","voltage":"90–250 V CA, 50/60 Hz","protocols":"Matter, Wi-Fi","platforms":"Apple Home, Alexa, Google Home, SmartThings","hub":"Controlador Matter","desc":"Interruptor táctil de vidrio de 1 canal con Matter sobre Wi-Fi.","tech":"Wi-Fi 2.4 GHz. Requiere neutro. Corriente máxima total 10 A. Compatible con ecosistemas Matter mediante el controlador correspondiente."}},{"sku":"MOES-SH0161","old":{"model":"Interruptor Wi-Fi Matter con neutro","datasheet":"","verified":"false","voltage":"90-250V","protocols":"Wi-Fi, Matter","platforms":"","hub":"","desc":"Interruptor Wi-Fi Matter con neutro. Botones: 2.","tech":"Requiere conductor neutro; conectividad Matter sobre Wi-Fi. Referencia del fabricante: WS-US2-MS."},"next":{"model":"WS-US2-MS","datasheet":"https://moeshouse.com/products/matter-wifi-smart-light-switch-glass-panel-neutral-wire-required-us-standard","verified":"true","voltage":"90–250 V CA, 50/60 Hz","protocols":"Matter, Wi-Fi","platforms":"Apple Home, Alexa, Google Home, SmartThings","hub":"Controlador Matter","desc":"Interruptor táctil de vidrio de 2 canales con Matter sobre Wi-Fi.","tech":"Wi-Fi 2.4 GHz. Requiere neutro. Corriente máxima total 10 A. Compatible con ecosistemas Matter mediante el controlador correspondiente."}},{"sku":"MOES-SH0162","old":{"model":"Interruptor Wi-Fi Matter con neutro","datasheet":"","verified":"false","voltage":"90-250V","protocols":"Wi-Fi, Matter","platforms":"","hub":"","desc":"Interruptor Wi-Fi Matter con neutro. Botones: 3.","tech":"Requiere conductor neutro; conectividad Matter sobre Wi-Fi. Referencia del fabricante: WS-US3-MS."},"next":{"model":"WS-US3-MS","datasheet":"https://moeshouse.com/products/matter-wifi-smart-light-switch-glass-panel-neutral-wire-required-us-standard","verified":"true","voltage":"90–250 V CA, 50/60 Hz","protocols":"Matter, Wi-Fi","platforms":"Apple Home, Alexa, Google Home, SmartThings","hub":"Controlador Matter","desc":"Interruptor táctil de vidrio de 3 canales con Matter sobre Wi-Fi.","tech":"Wi-Fi 2.4 GHz. Requiere neutro. Corriente máxima total 10 A. Compatible con ecosistemas Matter mediante el controlador correspondiente."}},{"sku":"MOES-SH0163","old":{"model":"Interruptor Wi-Fi Matter con neutro","datasheet":"","verified":"false","voltage":"90-250V","protocols":"Wi-Fi, Matter","platforms":"","hub":"","desc":"Interruptor Wi-Fi Matter con neutro. Botones: 4.","tech":"Requiere conductor neutro; conectividad Matter sobre Wi-Fi. Referencia del fabricante: WS-US4-MS."},"next":{"model":"WS-US4-MS","datasheet":"https://moeshouse.com/products/matter-wifi-smart-light-switch-glass-panel-neutral-wire-required-us-standard","verified":"true","voltage":"90–250 V CA, 50/60 Hz","protocols":"Matter, Wi-Fi","platforms":"Apple Home, Alexa, Google Home, SmartThings","hub":"Controlador Matter","desc":"Interruptor táctil de vidrio de 4 canales con Matter sobre Wi-Fi.","tech":"Wi-Fi 2.4 GHz. Requiere neutro. Corriente máxima total 10 A. Compatible con ecosistemas Matter mediante el controlador correspondiente."}},{"sku":"MOES-SH0130","old":{"model":"Interruptor clásico Wi-Fi","datasheet":"","verified":"false","voltage":"","protocols":"Wi-Fi","platforms":"","hub":"","desc":"Interruptor clásico Wi-Fi. Botones: 1.","tech":"Referencia del fabricante: WS-B-US1.","image":""},"next":{"model":"WS-B-US1","datasheet":"https://moeshouse.com/products/mini-push-button-smart-light-switch","verified":"true","voltage":"90–240 V CA, 50/60 Hz","protocols":"Wi-Fi","platforms":"Tuya Smart, Alexa, Google Home","hub":"No","desc":"Interruptor de pulsadores de 1 canal para controlar iluminación desde la aplicación, con horarios y control por voz.","tech":"Requiere neutro. Wi-Fi 2.4 GHz. Corriente máxima total 10 A. Encendido y apagado; no regula intensidad ni velocidad.","image":"https://moeshouse.com/cdn/shop/products/moes-wifi-1234-gang-smart-light-switch-push-button-alexa-google-app-remote-989875.jpg?v=1689109679&width=1946"}},{"sku":"MOES-SH0131","old":{"model":"Interruptor clásico Wi-Fi","datasheet":"","verified":"false","voltage":"","protocols":"Wi-Fi","platforms":"","hub":"","desc":"Interruptor clásico Wi-Fi. Botones: 2.","tech":"Referencia del fabricante: WS-B-US2."},"next":{"model":"WS-B-US2","datasheet":"https://moeshouse.com/products/mini-push-button-smart-light-switch","verified":"true","voltage":"90–240 V CA, 50/60 Hz","protocols":"Wi-Fi","platforms":"Tuya Smart, Alexa, Google Home","hub":"No","desc":"Interruptor de pulsadores de 2 canales para controlar iluminación desde la aplicación, con horarios y control por voz.","tech":"Requiere neutro. Wi-Fi 2.4 GHz. Corriente máxima total 10 A. Encendido y apagado; no regula intensidad ni velocidad."}},{"sku":"MOES-SH0132","old":{"model":"Interruptor clásico Wi-Fi","datasheet":"","verified":"false","voltage":"","protocols":"Wi-Fi","platforms":"","hub":"","desc":"Interruptor clásico Wi-Fi. Botones: 3.","tech":"Referencia del fabricante: WS-B-US3.","image":""},"next":{"model":"WS-B-US3","datasheet":"https://moeshouse.com/products/mini-push-button-smart-light-switch","verified":"true","voltage":"90–240 V CA, 50/60 Hz","protocols":"Wi-Fi","platforms":"Tuya Smart, Alexa, Google Home","hub":"No","desc":"Interruptor de pulsadores de 3 canales para controlar iluminación desde la aplicación, con horarios y control por voz.","tech":"Requiere neutro. Wi-Fi 2.4 GHz. Corriente máxima total 10 A. Encendido y apagado; no regula intensidad ni velocidad.","image":"https://moeshouse.com/cdn/shop/products/moes-wifi-1234-gang-smart-light-switch-push-button-alexa-google-app-remote-877147.jpg?v=1689109679&width=1946"}},{"sku":"MOES-SH0133","old":{"model":"Interruptor clásico Wi-Fi","datasheet":"","verified":"false","voltage":"","protocols":"Wi-Fi","platforms":"","hub":"","desc":"Interruptor clásico Wi-Fi. Botones: 4.","tech":"Referencia del fabricante: WS-B-US4."},"next":{"model":"WS-B-US4","datasheet":"https://moeshouse.com/products/mini-push-button-smart-light-switch","verified":"true","voltage":"90–240 V CA, 50/60 Hz","protocols":"Wi-Fi","platforms":"Tuya Smart, Alexa, Google Home","hub":"No","desc":"Interruptor de pulsadores de 4 canales para controlar iluminación desde la aplicación, con horarios y control por voz.","tech":"Requiere neutro. Wi-Fi 2.4 GHz. Corriente máxima total 10 A. Encendido y apagado; no regula intensidad ni velocidad."}},{"sku":"MOES-SH0203","old":{"image":"","datasheet":"","verified":"false","protocols":"Wi-Fi, Infrarrojo","platforms":"","voltage":"","hub":"","desc":" Control infrarrojo Wi-Fi con sensor de temperatura y humedad. Referencia SH0203.","tech":""},"next":{"image":"https://moeshouse.com/cdn/shop/products/wi-fi-smart-ir-remote-control-with-temperature-and-humidity-sensor-for-air-conditioner-tv-ac-563070.jpg?v=1688695160&width=1946","datasheet":"https://moeshouse.com/es/products/wifi-ir-remote-control-with-sensor","verified":"true","protocols":"Wi-Fi, Infrarrojo","platforms":"Tuya Smart, Alexa, Google Home","voltage":"5 V CC / 1 A","hub":"No","desc":"Control remoto infrarrojo para aires acondicionados y televisores compatibles, con pantalla y sensor integrado de temperatura y humedad.","tech":"Wi-Fi 2.4 GHz; IR 38 kHz, alcance de hasta 10 m. Temperatura 0–60 °C (±1 °C), humedad 0–99 % HR (±5 % HR). Alimentación Micro USB."}},{"sku":"MOES-SH0204","old":{"image":"","datasheet":"","verified":"false","protocols":"Wi-Fi, RF, Infrarrojo","platforms":"","voltage":"","hub":"","desc":" Control universal Wi-Fi IR + RF. Referencia SH0204.","tech":""},"next":{"image":"https://moeshouse.com/cdn/shop/products/newest-smart-wifi-rf-ir-universal-remote-controller-blaster-appliances-140485.jpg?v=1688695152&width=1946","datasheet":"https://moeshouse.com/products/wifi-rf-ir-universal-remote-controller","verified":"true","protocols":"Wi-Fi, Infrarrojo, RF","platforms":"Tuya Smart, Alexa, Google Home","voltage":"5 V CC / 1 A","hub":"No","desc":"Control universal Wi-Fi para equipos infrarrojos y dispositivos RF compatibles, con aprendizaje de mandos.","tech":"Wi-Fi 2.4 GHz, IR 38 kHz y RF 315/433 MHz. Control por voz para dispositivos IR compatibles; no se garantiza para RF. Micro USB."}},{"sku":"MOES-SH0230","old":{"model":"Interruptor clásico Zigbee con neutro opcional","datasheet":"","verified":"false","voltage":"","protocols":"Zigbee","platforms":"","hub":"","desc":"Interruptor clásico Zigbee con neutro opcional. Botones: 1.","tech":"Neutro opcional; variante no-Mesh según cotización. Referencia del fabricante: ZS-B-US1.","image":""},"next":{"model":"ZS-B-US1","datasheet":"https://moeshouse.com/products/zigbee-smart-light-switch-app-remote-light-switching","verified":"true","voltage":"90–240 V CA, 50/60 Hz","protocols":"Zigbee","platforms":"Tuya Smart, Alexa, Google Home","hub":"Sí","desc":"Interruptor de pulsadores Zigbee de 1 canal para automatizar iluminación y escenas.","tech":"Zigbee 3.0. Requiere hub compatible. Admite conexión con neutro o sin neutro. Corriente máxima total 10 A. No funciona como atenuador.","image":"https://moeshouse.com/cdn/shop/files/zigbee-1234-gang-smart-light-switch-alexa-google-app-remote-light-switching.jpg?v=1779778619&width=1946"}},{"sku":"MOES-SH0231","old":{"model":"Interruptor clásico Zigbee con neutro opcional","datasheet":"","verified":"false","voltage":"","protocols":"Zigbee","platforms":"","hub":"","desc":"Interruptor clásico Zigbee con neutro opcional. Botones: 2.","tech":"Neutro opcional; variante no-Mesh según cotización. Referencia del fabricante: ZS-B-US2."},"next":{"model":"ZS-B-US2","datasheet":"https://moeshouse.com/products/zigbee-smart-light-switch-app-remote-light-switching","verified":"true","voltage":"90–240 V CA, 50/60 Hz","protocols":"Zigbee","platforms":"Tuya Smart, Alexa, Google Home","hub":"Sí","desc":"Interruptor de pulsadores Zigbee de 2 canales para automatizar iluminación y escenas.","tech":"Zigbee 3.0. Requiere hub compatible. Admite conexión con neutro o sin neutro. Corriente máxima total 10 A. No funciona como atenuador."}},{"sku":"MOES-SH0232","old":{"model":"Interruptor clásico Zigbee con neutro opcional","datasheet":"","verified":"false","voltage":"","protocols":"Zigbee","platforms":"","hub":"","desc":"Interruptor clásico Zigbee con neutro opcional. Botones: 3.","tech":"Neutro opcional; variante no-Mesh según cotización. Referencia del fabricante: ZS-B-US3."},"next":{"model":"ZS-B-US3","datasheet":"https://moeshouse.com/products/zigbee-smart-light-switch-app-remote-light-switching","verified":"true","voltage":"90–240 V CA, 50/60 Hz","protocols":"Zigbee","platforms":"Tuya Smart, Alexa, Google Home","hub":"Sí","desc":"Interruptor de pulsadores Zigbee de 3 canales para automatizar iluminación y escenas.","tech":"Zigbee 3.0. Requiere hub compatible. Admite conexión con neutro o sin neutro. Corriente máxima total 10 A. No funciona como atenuador."}},{"sku":"MOES-SH0233","old":{"model":"Interruptor clásico Zigbee con neutro opcional","datasheet":"","verified":"false","voltage":"","protocols":"Zigbee","platforms":"","hub":"","desc":"Interruptor clásico Zigbee con neutro opcional. Botones: 4.","tech":"Neutro opcional; variante no-Mesh según cotización. Referencia del fabricante: ZS-B-US4."},"next":{"model":"ZS-B-US4","datasheet":"https://moeshouse.com/products/zigbee-smart-light-switch-app-remote-light-switching","verified":"true","voltage":"90–240 V CA, 50/60 Hz","protocols":"Zigbee","platforms":"Tuya Smart, Alexa, Google Home","hub":"Sí","desc":"Interruptor de pulsadores Zigbee de 4 canales para automatizar iluminación y escenas.","tech":"Zigbee 3.0. Requiere hub compatible. Admite conexión con neutro o sin neutro. Corriente máxima total 10 A. No funciona como atenuador."}},{"sku":"MOES-SH0165","old":{"image":"","datasheet":"","verified":"false","protocols":"","platforms":"","voltage":"","hub":"","desc":" Panel táctil CCP-US-AVS 5 pulgadas con gateway. Referencia SH0165.","tech":""},"next":{"image":"https://moeshouse.com/cdn/shop/files/smart-home-5-inch-touchscreen-control-in-wall-smart-panel-with-alexa-built-in-480191.jpg?v=1721111754&width=1946","datasheet":"https://moeshouse.com/es/products/smart-home-5-inch-touchscreen-control-in-wall-smart-panel-with-alexa-built-in","verified":"true","protocols":"Wi-Fi, Zigbee, Ethernet","platforms":"Tuya Smart, Alexa","voltage":"100–240 V CA, 50/60 Hz","hub":"Integrado","desc":"Panel táctil empotrable de 5 pulgadas con Alexa integrada y puerta de enlace Zigbee para administrar dispositivos y escenas compatibles.","tech":"Modelo TPP05-Z US (SKU CCP-US-AVS-MS). Requiere neutro. Admite red cableada o Wi-Fi y hasta más de 80 dispositivos Tuya Zigbee según fabricante. 72 × 127.3 × 36.5 mm con base."}}]')}
            changed=False
            for product in d['nexora-products-v2']:
                update=changes.get(product.get('sku'))
                if product.get('brand')!='MOES' or not update:continue
                for key,value in update['next'].items():
                    if product.get(key,'')==update['old'][key] and product.get(key,'')!=value:
                        product[key]=value
                        changed=True
            if changed:
                validate(d)
                c.execute('UPDATE settings SET revision=?,data=? WHERE id=1',(rev+1,json.dumps(d,ensure_ascii=False)))
            c.execute("INSERT INTO catalog_import_history VALUES('moes-verified-20261201-v3')")
        # Verified MOES catalog enrichment, preserving manual edits.
        if not _TEST_SEED and not c.execute("SELECT 1 FROM catalog_import_history WHERE id='moes-verified-20261202-v4'").fetchone():
            rev,raw=c.execute('SELECT revision,data FROM settings WHERE id=1').fetchone()
            d=json.loads(raw)
            changes={x['sku']:x for x in json.loads('[{"sku":"MOES-SH0094","old":{"datasheet":"","verified":"false","protocols":"Wi-Fi, RF","platforms":"","hub":"","voltage":"","desc":" Relé inteligente Wi-Fi + RF. Referencia SH0094.","tech":""},"next":{"datasheet":"https://teknopolis.com.do/control-de-luces/53-ms-101-wr-smart-relay-wifi-rf.html","verified":"true","protocols":"Wi-Fi, RF","platforms":"Tuya Smart, Alexa, Google Home","hub":"No","voltage":"90–250 V CA","desc":"Relé de caja para encender y apagar cargas compatibles desde una aplicación o mando RF.","tech":"Wi-Fi 2.4 GHz, RF 433 MHz de código fijo. Corriente máxima 10 A; verificar tipo de carga y corriente de arranque. Horarios y temporizadores."}},{"sku":"MOES-SH0095","old":{"image":"","datasheet":"","verified":"false","protocols":"Wi-Fi","platforms":"","hub":"","voltage":"","desc":" Módulo Wi-Fi para puerta de garaje con sensor. Referencia SH0095.","tech":""},"next":{"image":"https://moeshouse.com/cdn/shop/products/wifi-smart-garage-door-opener-controller-remote-wireless-relay-diy-module-127632.jpg?v=1670066339&width=1946","datasheet":"https://moeshouse.com/es/products/wifi-garage-door-module","verified":"true","protocols":"Wi-Fi","platforms":"Alexa, Google Home","hub":"No","voltage":"90–250 V CA, 50/60 Hz","desc":"Módulo para automatizar un motor de garaje compatible y consultar la posición de la puerta mediante su sensor.","tech":"Control remoto mediante aplicación MOES, alertas de posición e historial. Consumo en espera ≤0.2 W. Verificar compatibilidad con el motor existente."}},{"sku":"MOES-SH0207","old":{"name":"Hub Zigbee 3.0 Tuya / Smart Life","datasheet":"","verified":"false","protocols":"Zigbee","platforms":"Tuya Smart","hub":"","voltage":"","desc":" Hub Zigbee 3.0 Tuya / Smart Life. Referencia SH0207.","tech":""},"next":{"name":"Hub cableado Zigbee 3.0 Tuya / Smart Life","datasheet":"https://teknopolis.com.do/inicio/57-zhub-w-ms-hub-cableado-tuya-smart-life-zigbee-30.html","verified":"true","protocols":"Ethernet, Zigbee","platforms":"Tuya Smart","hub":"","voltage":"5 V CC / 1 A","desc":"Concentrador Zigbee conectado por cable Ethernet para administrar sensores, interruptores y otros dispositivos compatibles.","tech":"Hasta 100 dispositivos según distribuidor. Alimentación USB, adaptador no incluido. Requiere conexión Ethernet al router o switch."}},{"sku":"MOES-SH0211","old":{"datasheet":"","verified":"false","protocols":"Zigbee","platforms":"","hub":"","voltage":"","desc":" Sensor de movimiento PIR Zigbee ZSS-X-PIRL-C. Referencia SH0211.","tech":""},"next":{"datasheet":"https://teknopolis.com.do/inicio/49-wf-sms-sensor-pir-de-movimiento-inteligente.html","verified":"true","protocols":"Zigbee","platforms":"Tuya Smart, Alexa, Google Home","hub":"Sí","voltage":"Batería CR2 de 3 V","desc":"Detector PIR de movimiento con sensor de luminosidad y soporte articulado para automatización y alertas.","tech":"Zigbee 3.0. Alcance de detección 3–7 m; ángulo 120–150°. Batería no incluida según distribuidor. Requiere concentrador Zigbee compatible."}},{"sku":"MOES-SH0212","old":{"datasheet":"","verified":"false","protocols":"Zigbee","platforms":"","hub":"","voltage":"","desc":" Sensor de movimiento PIR Zigbee ZSS-X-PIR-C. Referencia SH0212.","tech":""},"next":{"datasheet":"https://teknopolis.com.do/inicio/48-wf-sms-sensor-pir-de-movimiento-inteligente.html","verified":"true","protocols":"Zigbee","platforms":"Tuya Smart, Alexa, Google Home","hub":"Sí","voltage":"Batería CR2450 de 3 V","desc":"Detector PIR de movimiento con base orientable para activar escenas y enviar avisos de actividad.","tech":"Zigbee 3.0. Alcance 3–7 m y ángulo 120–150° según distribuidor. Batería no incluida. No es un detector de presencia inmóvil por radar."}},{"sku":"MOES-SH0214","old":{"datasheet":"","verified":"false","protocols":"Zigbee","platforms":"","hub":"","voltage":"","desc":" Sensor de temperatura y humedad Zigbee ZSS-X-TH-C-EN. Referencia SH0214.","tech":""},"next":{"datasheet":"https://teknopolis.com.do/inicio/50-zss-x-th-c-sensor-de-temperatura-y-humedad-zigbee-30-.html","verified":"true","protocols":"Zigbee","platforms":"Tuya Smart","hub":"Sí","voltage":"Batería CR2032","desc":"Sensor compacto de temperatura y humedad para seguimiento ambiental y automatización.","tech":"Rango −10 a 55 °C, humedad 0–95 % HR. Precisión declarada ±0.5 °C y ±3 % HR. Dimensiones 37 × 11.6 mm. Batería no incluida según distribuidor."}},{"sku":"MOES-SH0216","old":{"datasheet":"","verified":"false","protocols":"Zigbee","platforms":"","hub":"","voltage":"","desc":" Sensor de humo Zigbee. Referencia SH0216.","tech":""},"next":{"datasheet":"https://teknopolis.com.do/inicio/54-zss-m-sa-a-sensor-de-humo-zigbee-30.html","verified":"true","protocols":"Zigbee","platforms":"Tuya Smart","hub":"Sí, para la aplicación","voltage":"Batería CR123A de 3 V","desc":"Detector de humo con alarma sonora local, luz de aviso y notificaciones mediante concentrador Zigbee.","tech":"Nivel declarado ≥85 dB a 3 m. Instalación superficial. Verificar certificaciones y normativa aplicable antes de emplearlo como sistema de protección contra incendios."}},{"sku":"MOES-SH0227","old":{"image":"","datasheet":"","verified":"false","protocols":"","platforms":"","hub":"","voltage":"","desc":" Panel táctil CCP-TY-EU-LN 4 pulgadas. Referencia SH0227.","tech":""},"next":{"image":"https://moeshouse.com/cdn/shop/products/tuya-wifi-smart-touch-screen-center-control-panel-with-voice-control-alexa-built-in-zigbee-gateway-built-in-116493.jpg?v=1688695158&width=1946","datasheet":"https://moeshouse.com/es/products/tuya-smart-center-control-panel-alexa-built-in","verified":"true","protocols":"Wi-Fi, Zigbee","platforms":"Tuya Smart, Alexa","hub":"Integrado","voltage":"100–240 V CA, 50/60 Hz","desc":"Panel de control táctil con Alexa integrada y concentrador Zigbee para gestionar dispositivos compatibles y escenas.","tech":"Modelo CCP-TY-EU-LN. Requiere neutro. Corriente nominal 74 mA. Formato europeo 86 × 86 mm; profundidad total 36.2 mm. Hasta más de 100 dispositivos compatibles según fabricante."}}]')}
            changed=False
            for product in d['nexora-products-v2']:
                update=changes.get(product.get('sku'))
                if product.get('brand')!='MOES' or not update:continue
                for field,value in update['next'].items():
                    if product.get(field,'')==update['old'][field] and product.get(field,'')!=value:
                        product[field]=value
                        changed=True
            if changed:
                validate(d)
                c.execute('UPDATE settings SET revision=?,data=? WHERE id=1',(rev+1,json.dumps(d,ensure_ascii=False)))
            c.execute("INSERT INTO catalog_import_history VALUES('moes-verified-20261202-v4')")
        # Verified MOES catalog enrichment, preserving manual edits.
        if not _TEST_SEED and not c.execute("SELECT 1 FROM catalog_import_history WHERE id='moes-verified-20261202-v5'").fetchone():
            rev,raw=c.execute('SELECT revision,data FROM settings WHERE id=1').fetchone()
            d=json.loads(raw)
            changes={x['sku']:x for x in json.loads('[{"sku":"MOES-SH0096","old":{"datasheet":"","verified":"false","protocols":"Wi-Fi","platforms":"","hub":"","voltage":"","desc":" Módulo atenuador Wi-Fi doble. Referencia SH0096.","tech":""},"next":{"datasheet":"https://teknopolis.com.do/control-de-luces/43-ws-usl2-w-interruptor-doble-inteligente-blanco.html","verified":"true","protocols":"Wi-Fi","platforms":"Tuya Smart, Alexa, Google Home","hub":"No","voltage":"90–250 V CA","desc":"Módulo de atenuación de dos canales para luminarias compatibles, con control desde aplicación y pulsadores físicos.","tech":"Requiere neutro; Wi-Fi 2.4 GHz. Capacidad declarada de 100 W LED/CFL por canal, con lámparas regulables. Utiliza pulsadores momentáneos; memoria de estado tras apagones."}},{"sku":"MOES-SH0218","old":{"image":"","datasheet":"","verified":"false","protocols":"Wi-Fi, Infrarrojo","platforms":"","hub":"","voltage":"","desc":" Termostato inteligente Wi-Fi + IR. Referencia SH0218.","tech":""},"next":{"image":"https://moeshouse.com/cdn/shop/products/moes-tuya-wifi-smart-ir-thermostat-ac-remote-controller-temperature-and-humidity-sensor-435375.png?v=1688695140&width=1445","datasheet":"https://moeshouse.com/es/products/wifi-ir-thermostat-with-ac-remote-and-sensor","verified":"true","protocols":"Wi-Fi, Infrarrojo","platforms":"Tuya Smart, Alexa, Google Home","hub":"No","voltage":"5 V CC / 1 A","desc":"Termostato con pantalla táctil y sensores ambientales para gestionar aires acondicionados compatibles mediante infrarrojos.","tech":"Wi-Fi 2.4 GHz; IR 38 kHz, alcance ≤10 m. Medición 0–60 °C (±1 °C), humedad 0–99 % HR (±5 % HR). 80 × 80 × 16 mm. Alimentación USB. Control exclusivo de aire acondicionado."}},{"sku":"MOES-SH0234","old":{"image":"","datasheet":"","verified":"false","protocols":"Zigbee, Infrarrojo","platforms":"","hub":"","voltage":"","desc":" Control infrarrojo Zigbee. Referencia SH0234.","tech":""},"next":{"image":"https://moeshouse.com/cdn/shop/products/tuya-zigbee-smart-ir-remote-control-universal-infrared-remote-controller-for-ac-tv-dvd-805650.jpg?v=1688695160&width=1445","datasheet":"https://moeshouse.com/es/products/zigbee-smart-ir-remote-control","verified":"true","protocols":"Zigbee, Infrarrojo","platforms":"Tuya Smart, Alexa, Google Home","hub":"Hub Zigbee cableado","voltage":"2 baterías AAA","desc":"Emisor universal infrarrojo Zigbee para televisores, aires acondicionados y otros equipos compatibles.","tech":"Requiere hub Zigbee cableado compatible según MOES. IR 38 kHz, alcance ≤8 m. 68 × 68 × 27 mm. Aprendizaje de mandos; no admite RF."}},{"sku":"MOES-SH0217","old":{"image":"","datasheet":"","verified":"false","protocols":"Wi-Fi, Zigbee, Bluetooth","platforms":"","hub":"","voltage":"","desc":" Hub Wi-Fi + Zigbee + Bluetooth Mesh. Referencia SH0217.","tech":""},"next":{"image":"https://moeshouse.com/cdn/shop/products/new-2nd-generation-multi-mode-smart-home-gateway-zigbee-wifi-bluetooth-mesh-hub-489958.jpg?v=1755835323&width=1445","datasheet":"https://moeshouse.com/es/products/moes-gateway-mhub-w-q-ms","verified":"true","protocols":"Wi-Fi, Zigbee, Bluetooth","platforms":"Tuya Smart, Alexa, Google Home","hub":"","voltage":"5 V CC / 2 A","desc":"Concentrador multimodo para integrar dispositivos Zigbee 3.0 y Bluetooth BLE Mesh compatibles con Smart Life.","tech":"Wi-Fi 2.4 GHz, Zigbee 3.0 y Bluetooth SIG Mesh. Capacidad declarada de 128 dispositivos. 60 × 60 × 15 mm. Temperatura −10 a 45 °C."}}]')}
            changed=False
            for product in d['nexora-products-v2']:
                update=changes.get(product.get('sku'))
                if product.get('brand')!='MOES' or not update:continue
                for field,value in update['next'].items():
                    if product.get(field,'')==update['old'][field] and product.get(field,'')!=value:
                        product[field]=value
                        changed=True
            if changed:
                validate(d)
                c.execute('UPDATE settings SET revision=?,data=? WHERE id=1',(rev+1,json.dumps(d,ensure_ascii=False)))
            c.execute("INSERT INTO catalog_import_history VALUES('moes-verified-20261202-v5')")
        # Local distributor reference updates; preserve existing merchant edits.
        if not _TEST_SEED and not c.execute("SELECT 1 FROM catalog_import_history WHERE id='moes-teknopolis-20261202-v6'").fetchone():
            rev,raw=c.execute('SELECT revision,data FROM settings WHERE id=1').fetchone()
            d=json.loads(raw)
            changes={x['sku']:x for x in json.loads('[{"sku":"MOES-SH0089","old":{"model":"Interruptor táctil Wi-Fi con neutro","datasheet":"https://teknopolis.com.do/control-de-luces/38-ws-usl1-w-interruptor-sencillo-inteligente-blanco-.html","verified":"true","protocols":"Wi-Fi","platforms":"","hub":"","voltage":"","desc":"Interruptor táctil Wi-Fi con neutro. Botones: 1 · Color: Blanco.","tech":"Requiere conductor neutro (L+N). Referencia del fabricante: WS-US1-RFW-N."},"next":{"model":"WS-US1-RFW-N","datasheet":"https://teknopolis.com.do/control-de-luces/38-ws-usl1-w-interruptor-sencillo-inteligente-blanco-.html","verified":"true","protocols":"Wi-Fi, RF, Bluetooth","platforms":"Tuya Smart, Alexa, Google Home","hub":"No","voltage":"95–130 V CA","desc":"Interruptor táctil blanco de 1 botón con neutro, retroiluminación configurable y memoria de estado.","tech":"Requiere neutro. Corriente máxima total 10 A; Wi-Fi 2.4 GHz y RF 433 MHz, estándar 1527. Configuración de comportamiento al regresar la energía."}},{"sku":"MOES-SH0090","old":{"model":"Interruptor táctil Wi-Fi con neutro","datasheet":"","verified":"false","protocols":"Wi-Fi","platforms":"","hub":"","voltage":"","desc":"Interruptor táctil Wi-Fi con neutro. Botones: 2 · Color: Blanco.","tech":"Requiere conductor neutro (L+N). Referencia del fabricante: WS-US2-RFW-N."},"next":{"model":"WS-US2-RFW-N","datasheet":"https://teknopolis.com.do/control-de-luces/39-ws-usl2-w-interruptor-doble-inteligente-blanco.html","verified":"true","protocols":"Wi-Fi, RF, Bluetooth","platforms":"Tuya Smart, Alexa, Google Home","hub":"No","voltage":"95–130 V CA","desc":"Interruptor táctil blanco de 2 botones con neutro, retroiluminación configurable y memoria de estado.","tech":"Requiere neutro. Corriente máxima total 10 A; Wi-Fi 2.4 GHz y RF 433 MHz, estándar 1527. Configuración de comportamiento al regresar la energía."}},{"sku":"MOES-SH0091","old":{"model":"Interruptor táctil Wi-Fi con neutro","datasheet":"","verified":"false","protocols":"Wi-Fi","platforms":"","hub":"","voltage":"","desc":"Interruptor táctil Wi-Fi con neutro. Botones: 3 · Color: Blanco.","tech":"Requiere conductor neutro (L+N). Referencia del fabricante: WS-US3-RFW-N."},"next":{"model":"WS-US3-RFW-N","datasheet":"https://teknopolis.com.do/control-de-luces/40-ws-usl1-w-interruptor-sencillo-inteligente-blanco-.html","verified":"true","protocols":"Wi-Fi, RF, Bluetooth","platforms":"Tuya Smart, Alexa, Google Home","hub":"No","voltage":"95–130 V CA","desc":"Interruptor táctil blanco de 3 botones con neutro, retroiluminación configurable y memoria de estado.","tech":"Requiere neutro. Corriente máxima total 10 A; Wi-Fi 2.4 GHz y RF 433 MHz, estándar 1527. Configuración de comportamiento al regresar la energía."}},{"sku":"MOES-SH0092","old":{"model":"Interruptor táctil Wi-Fi con neutro","datasheet":"","verified":"false","protocols":"Wi-Fi","platforms":"","hub":"","voltage":"","desc":"Interruptor táctil Wi-Fi con neutro. Botones: 4 · Color: Blanco.","tech":"Requiere conductor neutro (L+N). Referencia del fabricante: WS-US4-RFW-N."},"next":{"model":"WS-US4-RFW-N","datasheet":"https://teknopolis.com.do/control-de-luces/41-ws-usl1-w-interruptor-sencillo-inteligente-blanco-.html","verified":"true","protocols":"Wi-Fi, RF, Bluetooth","platforms":"Tuya Smart, Alexa, Google Home","hub":"No","voltage":"95–130 V CA","desc":"Interruptor táctil blanco de 4 botones con neutro, retroiluminación configurable y memoria de estado.","tech":"Requiere neutro. Corriente máxima total 10 A; Wi-Fi 2.4 GHz y RF 433 MHz, estándar 1527. Configuración de comportamiento al regresar la energía."}},{"sku":"MOES-SH0120","old":{"model":"Atenuador táctil Wi-Fi con neutro","datasheet":"","verified":"false","protocols":"Wi-Fi","platforms":"","hub":"","voltage":"","desc":"Atenuador táctil Wi-Fi con neutro. Botones: 1 · Color: Blanco.","tech":"Requiere conductor neutro y luminarias compatibles con atenuación. Referencia del fabricante: WS-USD1."},"next":{"model":"WS-USD1","datasheet":"https://teknopolis.com.do/inicio/76-dimmer-atenuador-smart-wifi-sencillo-blanco-compatible-con-tuya-smartlife.html","verified":"true","protocols":"Wi-Fi","platforms":"Tuya Smart, Alexa, Google Home","hub":"No","voltage":"90–250 V CA, 50/60 Hz","desc":"Atenuador táctil blanco de 1 canal para luminarias regulables. Permite horarios, ajuste de intensidad y recuperación del último estado.","tech":"Requiere neutro y red Wi-Fi de 2.4 GHz. Potencia máxima declarada: incandescente 300 W a 110 V / 600 W a 220 V; LED/CFL 75 W a 110 V / 150 W a 220 V. No asumir potencia independiente por canal."}},{"sku":"MOES-SH0121","old":{"model":"Atenuador táctil Wi-Fi con neutro","datasheet":"","verified":"false","protocols":"Wi-Fi","platforms":"","hub":"","voltage":"","desc":"Atenuador táctil Wi-Fi con neutro. Botones: 2 · Color: Blanco.","tech":"Requiere conductor neutro y luminarias compatibles con atenuación. Referencia del fabricante: WS-USD2."},"next":{"model":"WS-USD2","datasheet":"https://teknopolis.com.do/inicio/77-dimmer-atenuador-smart-wifi-sencillo-blanco-compatible-con-tuya-smartlife.html","verified":"true","protocols":"Wi-Fi","platforms":"Tuya Smart, Alexa, Google Home","hub":"No","voltage":"90–250 V CA, 50/60 Hz","desc":"Atenuador táctil blanco de 2 canales para luminarias regulables. Permite horarios, ajuste de intensidad y recuperación del último estado.","tech":"Requiere neutro y red Wi-Fi de 2.4 GHz. Potencia máxima declarada: incandescente 300 W a 110 V / 600 W a 220 V; LED/CFL 75 W a 110 V / 150 W a 220 V. No asumir potencia independiente por canal."}},{"sku":"MOES-SH0122","old":{"model":"Atenuador táctil Wi-Fi con neutro","datasheet":"","verified":"false","protocols":"Wi-Fi","platforms":"","hub":"","voltage":"","desc":"Atenuador táctil Wi-Fi con neutro. Botones: 3 · Color: Blanco.","tech":"Requiere conductor neutro y luminarias compatibles con atenuación. Referencia del fabricante: WS-USD3."},"next":{"model":"WS-USD3","datasheet":"https://teknopolis.com.do/inicio/78-dimmer-atenuador-smart-wifi-sencillo-blanco-compatible-con-tuya-smartlife.html","verified":"true","protocols":"Wi-Fi","platforms":"Tuya Smart, Alexa, Google Home","hub":"No","voltage":"90–250 V CA, 50/60 Hz","desc":"Atenuador táctil blanco de 3 canales para luminarias regulables. Permite horarios, ajuste de intensidad y recuperación del último estado.","tech":"Requiere neutro y red Wi-Fi de 2.4 GHz. Potencia máxima declarada: incandescente 300 W a 110 V / 600 W a 220 V; LED/CFL 75 W a 110 V / 150 W a 220 V. No asumir potencia independiente por canal."}},{"sku":"MOES-SH0072","old":{"datasheet":"","verified":"false","protocols":"Wi-Fi","platforms":"","voltage":"","desc":" Interruptor Wi-Fi para cortinas y shutters. Referencia SH0072.","tech":""},"next":{"datasheet":"https://teknopolis.com.do/inicio/82-ws-usr-cw-interruptor-smart-wifi-24ghz-para-cortinas-y-shutters.html","verified":"true","protocols":"Wi-Fi, RF","platforms":"Tuya Smart","voltage":"110 V CA","desc":"Interruptor blanco para el control de cortinas y shutters motorizados compatibles mediante aplicación y mando RF.","tech":"Wi-Fi 2.4 GHz y RF 433 MHz. Verificar compatibilidad eléctrica del motor antes de instalar."}},{"sku":"MOES-SH0215","old":{"datasheet":"","verified":"false","protocols":"Zigbee","platforms":"","hub":"","voltage":"","desc":" Sensor de temperatura y humedad Zigbee ZSS-M-THL-A-EN. Referencia SH0215.","tech":""},"next":{"datasheet":"https://teknopolis.com.do/inicio/55-zb-sensor-de-temperatura-y-humedad-lcd-zigbee-30.html","verified":"true","protocols":"Zigbee","platforms":"Tuya Smart","hub":"Sí","voltage":"2 baterías AAA","desc":"Sensor ambiental con pantalla LCD para consultar temperatura y humedad y activar automatizaciones a través de un hub Zigbee.","tech":"Zigbee 3.0; rango −10 a 55 °C y 0–95 % HR, precisión ±0.5 °C y ±3 % HR. Diámetro 61.2 mm, espesor 23 mm. Pilas no incluidas según distribuidor."}},{"sku":"MOES-SH0402","old":{"datasheet":"","verified":"false","protocols":"","platforms":"","hub":"","voltage":"","desc":" Teclado para cerradura BDL-BG-R2-US. Referencia SH0402.","tech":""},"next":{"datasheet":"https://teknopolis.com.do/inicio/81-teclado-bluetooth-para-cerradura-smart-moes-compatible-con-tuya-smartlife.html","verified":"true","protocols":"Bluetooth","platforms":"Tuya Smart","hub":"No","voltage":"2 baterías AAA","desc":"Teclado negro opcional para abrir mediante PIN la cerradura MOES BDL-BG-R2-US.","tech":"Se vincula como accesorio de la cerradura. No opera simultáneamente si la cerradura está conectada por Bluetooth al celular o gateway. Incluye base y elementos de montaje según distribuidor."}},{"sku":"MOES-SH0411","old":{"datasheet":"","verified":"false","protocols":"Wi-Fi","platforms":"","desc":" Cerradura F7-SL Wi-Fi con reconocimiento facial. Referencia SH0411.","tech":""},"next":{"datasheet":"https://teknopolis.com.do/inicio/117-f7-sl-cerradura-inteligente-wifi-24ghz.html","verified":"true","protocols":"Wi-Fi","platforms":"Tuya Smart","desc":"Cerradura inteligente con reconocimiento facial, cámara, micrófono, videoportero y pantalla LCD, para puertas compatibles de interior o exterior.","tech":"Wi-Fi 2.4 GHz. Verificar medidas de la puerta, montaje y condiciones de exposición antes de instalar."}}]')}
            changed=False
            for product in d['nexora-products-v2']:
                update=changes.get(product.get('sku'))
                if product.get('brand')!='MOES' or not update:continue
                for field,value in update['next'].items():
                    if product.get(field,'')==update['old'][field] and product.get(field,'')!=value:
                        product[field]=value
                        changed=True
            if changed:
                validate(d)
                c.execute('UPDATE settings SET revision=?,data=? WHERE id=1',(rev+1,json.dumps(d,ensure_ascii=False)))
            c.execute("INSERT INTO catalog_import_history VALUES('moes-teknopolis-20261202-v6')")
        # Manufacturer photographs verified by exact variant.
        if not _TEST_SEED and not c.execute("SELECT 1 FROM catalog_import_history WHERE id='moes-official-20261202-v7'").fetchone():
            rev,raw=c.execute('SELECT revision,data FROM settings WHERE id=1').fetchone()
            d=json.loads(raw)
            changes={x['sku']:x for x in json.loads('[{"sku":"MOES-SH0160","old":{"image":"","datasheet":"https://moeshouse.com/products/matter-wifi-smart-light-switch-glass-panel-neutral-wire-required-us-standard"},"next":{"image":"https://moeshouse.com/cdn/shop/files/sku-1.jpg?v=1744708938&width=416","datasheet":"https://moeshouse.com/products/matter-wifi-smart-light-switch-glass-panel-neutral-wire-required-us-standard"}},{"sku":"MOES-SH0161","old":{"image":"","datasheet":"https://moeshouse.com/products/matter-wifi-smart-light-switch-glass-panel-neutral-wire-required-us-standard"},"next":{"image":"https://moeshouse.com/cdn/shop/files/sku-2.jpg?v=1744708953&width=416","datasheet":"https://moeshouse.com/products/matter-wifi-smart-light-switch-glass-panel-neutral-wire-required-us-standard"}},{"sku":"MOES-SH0162","old":{"image":"","datasheet":"https://moeshouse.com/products/matter-wifi-smart-light-switch-glass-panel-neutral-wire-required-us-standard"},"next":{"image":"https://moeshouse.com/cdn/shop/files/sku-3.jpg?v=1744708965&width=416","datasheet":"https://moeshouse.com/products/matter-wifi-smart-light-switch-glass-panel-neutral-wire-required-us-standard"}},{"sku":"MOES-SH0163","old":{"image":"","datasheet":"https://moeshouse.com/products/matter-wifi-smart-light-switch-glass-panel-neutral-wire-required-us-standard"},"next":{"image":"https://moeshouse.com/cdn/shop/files/sku-4.jpg?v=1744708977&width=416","datasheet":"https://moeshouse.com/products/matter-wifi-smart-light-switch-glass-panel-neutral-wire-required-us-standard"}},{"sku":"MOES-SH0096","old":{"image":"","datasheet":"https://teknopolis.com.do/control-de-luces/43-ws-usl2-w-interruptor-doble-inteligente-blanco.html","tech":"Requiere neutro; Wi-Fi 2.4 GHz. Capacidad declarada de 100 W LED/CFL por canal, con lámparas regulables. Utiliza pulsadores momentáneos; memoria de estado tras apagones."},"next":{"image":"https://moeshouse.com/cdn/shop/products/wifi-2-gang-dimmer-switch-module-diy-smart-light-led-dimmable-interruptor-relay-222376.jpg?v=1688612433&width=1946","datasheet":"https://moeshouse.com/products/wifi-dimmer-module?variant=39822337671249","tech":"Wi-Fi 2.4 GHz, requiere neutro y pulsadores momentáneos. La etiqueta MS-105B indica 2 × 100 W; la ficha web indica máximo LED de 150 W. Confirmar límite de carga en el manual de la unidad antes de instalar."}},{"sku":"MOES-SH0120","old":{"image":"","datasheet":"https://teknopolis.com.do/inicio/76-dimmer-atenuador-smart-wifi-sencillo-blanco-compatible-con-tuya-smartlife.html"},"next":{"image":"https://moeshouse.com/cdn/shop/products/moes-wifi-smart-light-dimmer-touch-panel-switch-123-gang-us-version-403875.jpg?v=1671182843&width=416","datasheet":"https://moeshouse.com/es/products/us-wifi-dimmer-switch"}},{"sku":"MOES-SH0121","old":{"image":"","datasheet":"https://teknopolis.com.do/inicio/77-dimmer-atenuador-smart-wifi-sencillo-blanco-compatible-con-tuya-smartlife.html"},"next":{"image":"https://moeshouse.com/cdn/shop/products/moes-wifi-smart-light-dimmer-touch-panel-switch-123-gang-us-version-445004.jpg?v=1671182843&width=416","datasheet":"https://moeshouse.com/es/products/us-wifi-dimmer-switch"}},{"sku":"MOES-SH0122","old":{"image":"","datasheet":"https://teknopolis.com.do/inicio/78-dimmer-atenuador-smart-wifi-sencillo-blanco-compatible-con-tuya-smartlife.html"},"next":{"image":"https://moeshouse.com/cdn/shop/products/moes-wifi-dimmer-switch-smart-light-dimmer-touch-panel-switches-123-gang-us-version-651928.jpg?v=1671191335&width=1946","datasheet":"https://moeshouse.com/es/products/us-wifi-dimmer-switch"}}]')}
            changed=False
            for product in d['nexora-products-v2']:
                update=changes.get(product.get('sku'))
                if product.get('brand')!='MOES' or not update:continue
                for field,value in update['next'].items():
                    if product.get(field,'')==update['old'][field] and product.get(field,'')!=value:
                        product[field]=value
                        changed=True
            if changed:
                validate(d)
                c.execute('UPDATE settings SET revision=?,data=? WHERE id=1',(rev+1,json.dumps(d,ensure_ascii=False)))
            c.execute("INSERT INTO catalog_import_history VALUES('moes-official-20261202-v7')")
        # Prepare previously empty phone/accessory categories once, preserving admin customizations.
        if not _TEST_SEED and not c.execute("SELECT 1 FROM catalog_import_history WHERE id='phone-taxonomy-v1'").fetchone():
            rev,raw=c.execute('SELECT revision,data FROM settings WHERE id=1').fetchone()
            d=json.loads(raw)
            additions={'Celulares':['Smartphones','Teléfonos básicos'],'Accesorios':['Cargadores y adaptadores','Cables y conectores','Fundas y protectores','Protectores de pantalla','Baterías externas','Soportes para celulares','Otros accesorios']}
            changed=False
            for category in d['nexora-cats-v3']:
                if category['name'] in additions and category.get('subs')==[]:
                    category['subs']=additions[category['name']].copy()
                    changed=True
            if changed:
                validate(d)
                c.execute('UPDATE settings SET revision=?,data=? WHERE id=1',(rev+1,json.dumps(d,ensure_ascii=False)))
            c.execute("INSERT INTO catalog_import_history VALUES('phone-taxonomy-v1')")
        if not c.execute('SELECT 1 FROM auth').fetchone():
            if not password and DEPLOY['secure']:raise ValueError('Define CONTROLIA_ADMIN_PASSWORD para inicializar el servidor.')
            password=password or getpass.getpass('Crea una contraseña de administrador (mínimo 12 caracteres): ')
            if len(password)<12: raise ValueError('Contraseña demasiado corta.')
            salt=secrets.token_hex(16); c.execute('INSERT INTO auth VALUES(1,?,?)',(salt,digest(password,salt)))
    try: DB.chmod(0o600)
    except OSError: pass

def digest(p,salt): return hashlib.pbkdf2_hmac('sha256',p.encode(),bytes.fromhex(salt),600_000).hex()
def check_password(p):
    if not isinstance(p,str) or len(p)>512:return False
    with connect() as c: salt,d=c.execute('SELECT salt,digest FROM auth WHERE id=1').fetchone()
    return hmac.compare_digest(digest(p,salt),d)
def snapshot():
    with connect() as c: r,d=c.execute('SELECT revision,data FROM settings WHERE id=1').fetchone()
    return r,json.loads(d)
def public_data(d,professional=False):
    result={k:d[k] for k in PUBLIC if k in d}
    result['nexora-products-v2']=[{k:v for k,v in p.items() if k in PRODUCT_FIELDS} for p in d['nexora-products-v2'] if p.get('active',True)]
    if professional:
        by_id={p['id']:p for p in d['nexora-products-v2']}
        for p in result['nexora-products-v2']:
            src=by_id[p['id']];pro=src.get('proPrice')
            if type(pro) in (int,float) and pro>0 and (src['price']==0 or pro<=src['price']):
                retail=src['sale'] if 0<src.get('sale',0)<src['price'] else src['price']
                p['professionalPrice']=min(retail,pro) if retail>0 else pro
    return result

def approved_professional(a):
    return bool(a and a['role']=='professional' and a['approval']=='approved' and a['enabled'])

def validate(d):
    if not isinstance(d,dict) or set(d)!=set(SEED): raise ValueError('Campos de configuración inválidos.')
    for k,v in d.items():
        if type(v) is not type(SEED[k]): raise ValueError('Tipo inválido: '+k)
    cats=d['nexora-cats-v3']; products=d['nexora-products-v2']; ids=set(); names={}
    if not cats or len(cats)>100 or len(products)>10000: raise ValueError('Tamaño de catálogo inválido.')
    for c in cats:
        if not isinstance(c,dict) or not isinstance(c.get('name'),str) or not c['name'] or c['name'] in names or not isinstance(c.get('subs'),list) or not all(isinstance(x,str) for x in c['subs']):raise ValueError('Categoría inválida.')
        names[c['name']]=c['subs']
    for p in products:
        if not isinstance(p,dict) or type(p.get('id')) is not int or p['id']<=0 or p['id'] in ids: raise ValueError('ID de producto inválido.')
        ids.add(p['id'])
        if not isinstance(p.get('name'),str) or not p['name'].strip() or p.get('cat') not in names or (p.get('sub') and p['sub'] not in names[p['cat']]):raise ValueError('Producto o categoría inválida.')
        if type(p.get('stock')) is not int or p['stock']<0 or type(p.get('active')) is not bool:raise ValueError('Inventario inválido.')
        if p.get('stock_mode','manual') not in ('manual','tracked'):raise ValueError('Modo de inventario inválido.')
        for k in ('price','sale','proPrice'):
            v=p.get(k,0)
            if k=='proPrice' and v is None:continue
            if type(v) not in (int,float) or not 0<=v<=99_999_999:raise ValueError('Precio inválido.')
        if p.get('sale',0)>0 and p['sale']>=p['price']:raise ValueError('Oferta inválida.')
        image=p.get('image','')
        if not isinstance(image,str) or (image and not re.match(r'^https://',image,re.I) and not media.PATH.fullmatch(image) and not (CATALOG_PHOTO.fullmatch(image) and (ROOT/image.lstrip('/')).is_file()) and not (len(image)<=160000 and re.fullmatch(r'data:image/jpeg;base64,[A-Za-z0-9+/]+={0,2}',image))):raise ValueError('Imagen inválida.')

        audio_limits={'audio_role':40,'audio_mount':40,'audio_power_type':20,'audio_ohms':20,'audio_rms':20,'audio_tv':100,'audio_channels':30,'audio_sub_skus':500,'audio_rear_skus':500}
        for key,limit in audio_limits.items():
            if key in p and (not isinstance(p[key],str) or len(p[key])>limit):raise ValueError('Ficha de audio inválida.')
        for key,allowed in {'audio_role':('','bar','sub','rear','speaker','amp','accessory'),'audio_mount':('','ceiling','inwall','wall','floor','outdoor'),'audio_power_type':('','active','passive')}.items():
            if p.get(key,'') not in allowed:raise ValueError('Clasificación de audio inválida.')
        for key in ('audio_ohms','audio_rms'):
            v=p.get(key,'')
            if v and (not re.fullmatch(r'[0-9]{1,5}(\.[0-9]{1,3})?',v) or float(v)<=0):raise ValueError('Valor eléctrico de audio inválido.')
        if p.get('audio_channels') and not re.fullmatch(r'[0-9]{1,2}\.[0-9]{1,2}(\.[0-9]{1,2})?',p['audio_channels']):raise ValueError('Canales de audio inválidos.')
        if any(v.strip().lower() not in ('earc','arc','optical') for v in p.get('audio_tv','').split(',') if v.strip()):raise ValueError('Conexión de audio inválida.')
        for key in ('audio_sub_skus','audio_rear_skus'):
            if any(len(v.strip())>80 or any(ord(ch)<32 for ch in v) for v in p.get(key,'').split(',') if v.strip()):raise ValueError('SKU de audio inválido.')
    variants.validate(d)
    cod=d['controlia-store-cod-v8']; identity=d['nexora-identity-v2']
    if type(cod.get('enabled')) is not bool or not all(isinstance(cod.get(k),str) and len(cod[k])<=500 for k in ('headline','sub','terms')):raise ValueError('Condiciones de entrega inválidas.')
    if not re.fullmatch(r'#[0-9a-fA-F]{6}',str(identity.get('color',''))) or not isinstance(identity.get('name'),str):raise ValueError('Identidad inválida.')
    if len(d['controlia-store-customers-v6'])>10000 or len(d['controlia-store-orders-v6'])>10000:raise ValueError('Registros demasiado grandes.')

def publish(rev,d):
    validate(d)
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        _,old=cod.snapshot(c)
        variants.protect_identity(old,d)
        cod.protect_reserved(c,d)
        media.validate_refs(c,d)
        cur=c.execute('UPDATE settings SET revision=revision+1,data=? WHERE id=1 AND revision=?',(json.dumps(d,ensure_ascii=False,allow_nan=False),rev))
        if cur.rowcount!=1:return None
    return rev+1

def js_json(obj):return json.dumps(obj,ensure_ascii=True,allow_nan=False).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
LOGIN='''<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>CONTROLIA · Administración</title><style>body{font:16px Arial;background:#101d32;color:white;display:grid;place-items:center;min-height:90vh}form{display:grid;gap:15px;width:min(340px,84vw);background:white;color:#101d32;padding:28px;border-radius:16px}input,button{font:inherit;padding:12px;border-radius:8px;border:1px solid #9ca3af}button{background:#155eea;color:white;border:0}a{color:#155eea}</style><form method="post" action="/login"><h1>CONTROLIA</h1><b>Administración privada</b><label>Contraseña</label><input name="password" type="password" required autocomplete="current-password" maxlength="512"><button>Iniciar sesión</button><a href="/">Volver a tienda</a><small>Entorno de prueba local.</small></form></html>'''
class BoundedHTTPServer(ThreadingHTTPServer):
    # Bound worker threads and queue, including slow or idle clients.
    request_queue_size=64
    def __init__(self,*args,**kwargs):
        self.slots=BoundedSemaphore(32)
        super().__init__(*args,**kwargs)
    def process_request(self,request,client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:super().process_request(request,client_address)
        except BaseException:
            self.slots.release()
            raise
    def process_request_thread(self,request,client_address):
        try:super().process_request_thread(request,client_address)
        finally:self.slots.release()

class Handler(BaseHTTPRequestHandler):
    def send(self,status,body,ctype='text/html; charset=utf-8',headers=(),cache='no-store'):
        if isinstance(body,str):body=body.encode('utf-8')
        self.send_response(status); self.send_header('Content-Type',ctype)
        if status!=304:self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control',cache);self.send_header('X-Content-Type-Options','nosniff');self.send_header('X-Frame-Options','DENY');self.send_header('Referrer-Policy','same-origin');self.send_header('Content-Security-Policy',"frame-ancestors 'none'; base-uri 'none'; object-src 'none'; form-action 'self'")
        if DEPLOY['mode']!='production' or urlsplit(self.path).path!='/':self.send_header('X-Robots-Tag','noindex, nofollow')
        self.send_header('Permissions-Policy','camera=(), microphone=(), geolocation=(self)')
        for k,v in headers:
            if k.lower()=='set-cookie' and DEPLOY['secure']:v+='; Secure'
            self.send_header(k,v)
        self.end_headers();self.wfile.write(body)
    def static_asset(self,path,ctype):
        # Only fixed, non-personal JS and logo paths call this helper.
        # Revalidate every time: updated code is never held for a stale TTL.
        raw=(ROOT/path).read_bytes()
        etag='"'+hashlib.sha256(raw).hexdigest()+'"'
        cache='private, no-cache'
        candidates=[v.strip().removeprefix('W/') for v in self.headers.get('If-None-Match','').split(',')]
        if etag in candidates or '*' in candidates:
            return self.send(304,b'',ctype,(('ETag',etag),),cache=cache)
        return self.send(200,raw,ctype,(('ETag',etag),),cache=cache)
    def api(self,status,obj):self.send(status,json.dumps(obj,ensure_ascii=False),'application/json; charset=utf-8')
    def token(self):
        try:c=SimpleCookie(self.headers.get('Cookie',''));return c['controlia_session'].value if 'controlia_session' in c else ''
        except:return ''
    def session(self):
        with LOCK:
            for k,v in list(SESSIONS.items()):
                if v['expires']<time.time():del SESSIONS[k]
            return SESSIONS.get(self.token())
    def account_token(self):
        try:
            c=SimpleCookie(self.headers.get('Cookie',''))
            return c['controlia_account'].value if 'controlia_account' in c else ''
        except:return ''
    def account(self):return accounts.session(connect,self.account_token())
    def allow_attempt(self,kind,limit=10):
        peer=security.client_ip(self.client_address[0],self.headers.get('X-Controlia-Client-IP'),DEPLOY.get('proxy'))
        return LIMITS.take(kind,peer,limit)
    def setup(self):
        self.request.settimeout(20)
        super().setup()
    def log_request(self,code='-',size='-'):
        # Avoid writing query strings, credentials or request bodies to the access log.
        path=urlsplit(self.path).path
        self.log_message("%s %s %s",self.command,path,code)
    def same_origin(self):
        return deployment.same_origin(DEPLOY,self.headers.get('Host',''),self.headers.get('Origin'),self.server.server_port)
    def body(self):
        if self.headers.get('Transfer-Encoding') or len(self.headers.get_all('Content-Length',[]))!=1:raise ValueError('Formato de solicitud inválido.')
        n=int(self.headers.get('Content-Length','0'))
        if not 0<n<=MAX:raise ValueError('Tamaño de solicitud inválido.')
        try:data=self.rfile.read(n)
        except TimeoutError:raise ValueError('Tiempo de solicitud agotado.')
        if len(data)!=n:raise ValueError('Solicitud incompleta.')
        return data
    def page(self,admin=False):
        rev,d=snapshot();sess=self.session() if admin else None
        professional=approved_professional(self.account()) if not admin else False
        payload={'admin':admin,'revision':rev,'data':d if admin else public_data(d,professional),'csrf':sess['csrf'] if sess else '','professional':professional}
        with closing(connect()) as c:
            cfg=site.read(c)
            payload['marketing']=marketing.public(c)
            marketing_cfg=marketing.read(c)['data']
            payload['banners']=banners.public(c)
            payload['recommendations']=recommendations.public(c)
            payload['kits']=kits.public(c)
            payload['installation']=bool(advisor.config(c)['enabled'] and advisor.config(c)['installation'])
        payload['site']=cfg
        payload['email_recovery']=bool(SMTP)
        payload['production']=DEPLOY['mode']=='production'
        html=(ROOT/'index.html').read_text(encoding='utf-8')
        html=re.sub(r'<title>.*?</title>',lambda m:'<title>'+site.title(cfg['data'],d['nexora-identity-v2'])+'</title>',html,count=1)
        lang=parse_qs(urlsplit(self.path).query).get('lang',['es'])[0]
        if not admin and lang=='en':
            cfg={'revision':cfg['revision'],'data':{**cfg['data'],'seo_title':marketing_cfg['seo_title_en'] or cfg['data']['seo_title'],'seo_description':marketing_cfg['seo_description_en'] or cfg['data']['seo_description']}}
            html=html.replace('<html lang="es">','<html lang="en">',1)
        if not admin:
            from html import escape
            og='<meta property="og:type" content="website"><meta property="og:title" content="'+site.title(cfg['data'],d['nexora-identity-v2'])+'"><meta property="og:description" content="'+escape(cfg['data']['seo_description'],quote=True)+'">'
            if marketing_cfg['social_image']:og+='<meta property="og:image" content="'+escape(marketing_cfg['social_image'],quote=True)+'">'
            html=html.replace('</head>',og+'</head>',1)
        html=html.replace('</head>',site.meta(cfg['data'],indexable=DEPLOY['mode']=='production' and not admin)+'<script>window.CONTROLIA_SERVER='+js_json(payload)+';</script></head>',1)
        html=html.replace('</body>','<script src="/orders-v10.js"></script><script src="/accounts-v11.js"></script><script src="/promotions-v12.js"></script><script src="/reports-v13.js"></script><script src="/advisor-v14.js"></script><script src="/site-v15.js"></script><script src="/banners-v22.js"></script><script src="/recommendations-v24.js"></script><script src="/kits-v25.js"></script><script src="/tracking-v26.js"></script><script src="/wholesale-v27.js"></script><script src="/retention-v28.js"></script><script src="/documents-v29b.js"></script><script src="/store-i18n-v29a.js"></script><script src="/marketing-v30.js"></script><script src="/reviews-v30b.js"></script><script src="/featured-offers-v31a.js"></script><script src="/recovery-v31b.js"></script><script src="/readiness-v32.js"></script><script src="/variants-v32b.js"></script></body>',1)
        self.send(200,html)
    def do_GET(self):
        if not deployment.allowed_host(DEPLOY,self.headers.get('Host',''),self.server.server_port):return self.api(403,{'error':'Host no autorizado'})
        p=urlsplit(self.path).path
        if p=='/health':
            try:
                with closing(connect()) as c:c.execute('SELECT revision FROM settings WHERE id=1').fetchone()
                return self.api(200,{'status':'ok'})
            except sqlite3.Error:return self.api(503,{'status':'unavailable'})
        if p=='/':return self.page()
        if p=='/admin':return self.page(True) if self.session() else self.send(200,LOGIN.replace('Entorno de prueba local.','Acceso exclusivo para personal autorizado.') if DEPLOY['mode']=='production' else LOGIN)
        if CATALOG_PHOTO.fullmatch(p):
            return self.static_asset(p.lstrip('/'),'image/jpeg') if (ROOT/p.lstrip('/')).is_file() else self.send(404,'No encontrado','text/plain')
        if media.PATH.fullmatch(p):
            with closing(connect()) as c:raw=media.get(c,p)
            return self.send(200,raw,'image/jpeg') if raw else self.send(404,'No encontrado','text/plain')
        if p=='/logo-controlia-06.svg':return self.static_asset('logo-controlia-06.svg','image/svg+xml')
        if p=='/logo.svg':return self.static_asset('logo.svg','image/svg+xml')
        if p=='/orders-v10.js':return self.static_asset('orders-v10.js','application/javascript; charset=utf-8')
        if p=='/accounts-v11.js':return self.static_asset('accounts-v11.js','application/javascript; charset=utf-8')
        if p=='/promotions-v12.js':return self.static_asset('promotions-v12.js','application/javascript; charset=utf-8')
        if p=='/reports-v13.js':return self.static_asset('reports-v13.js','application/javascript; charset=utf-8')
        if p=='/advisor-v14.js':return self.static_asset('advisor-v14.js','application/javascript; charset=utf-8')
        if p=='/documents-v29b.js':return self.static_asset('documents-v29b.js','application/javascript; charset=utf-8')
        if p=='/marketing-v30.js':return self.static_asset('marketing-v30.js','application/javascript; charset=utf-8')
        if p=='/robots.txt':return self.send(200,('User-agent: *\nDisallow: /admin\nDisallow: /api/\nDisallow: /login\n' if DEPLOY['mode']=='production' else 'User-agent: *\nDisallow: /\n'),'text/plain; charset=utf-8')
        if p=='/variants-v32b.js':return self.static_asset('variants-v32b.js','application/javascript; charset=utf-8')
        if p=='/readiness-v32.js':return self.static_asset('readiness-v32.js','application/javascript; charset=utf-8')
        if p=='/api/admin/readiness':
            if not self.session():return self.api(401,{'error':'No autorizado'})
            with closing(connect()) as c:
                c.execute('BEGIN')
                return self.api(200,readiness.audit(c,DEPLOY['secure'],bool(SMTP),DEPLOY['mode']=='production'))
        if p=='/recovery-v31b.js':return self.static_asset('recovery-v31b.js','application/javascript; charset=utf-8')
        if p=='/featured-offers-v31a.js':return self.static_asset('featured-offers-v31a.js','application/javascript; charset=utf-8')
        if p=='/reviews-v30b.js':return self.static_asset('reviews-v30b.js','application/javascript; charset=utf-8')
        if p=='/api/reviews':
            try:
                pid=int(parse_qs(urlsplit(self.path).query).get('id',['0'])[0])
                if not 1<=pid<=2**53-1:raise ValueError('Producto inválido')
                with closing(connect()) as c:return self.api(200,reviews.public(c,pid))
            except (ValueError,OverflowError):return self.api(400,{'error':'Producto inválido'})
        if p=='/api/admin/reviews':
            if not self.session():return self.api(401,{'error':'No autorizado'})
            with closing(connect()) as c:return self.api(200,reviews.admin(c))
        if p=='/api/admin/marketing':
            if not self.session():return self.api(401,{'error':'No autorizado'})
            with closing(connect()) as c:return self.api(200,{'config':marketing.read(c),'report':marketing.report(c)})
        if p=='/api/admin/document-config':
            if not self.session():return self.api(401,{'error':'No autorizado'})
            with closing(connect()) as c:return self.api(200,documents.read(c))
        if p=='/store-i18n-v29a.js':return self.static_asset('store-i18n-v29a.js','application/javascript; charset=utf-8')
        if p=='/site-v15.js':return self.static_asset('site-v15.js','application/javascript; charset=utf-8')
        if p=='/banners-v22.js':return self.static_asset('banners-v22.js','application/javascript; charset=utf-8')
        if p=='/recommendations-v24.js':return self.static_asset('recommendations-v24.js','application/javascript; charset=utf-8')
        if p=='/kits-v25.js':return self.static_asset('kits-v25.js','application/javascript; charset=utf-8')
        if p=='/api/admin/kits':
            if not self.session():return self.api(401,{'error':'No autorizado'})
            with closing(connect()) as c:return self.api(200,kits.read(c))
        if p=='/api/admin/recommendations':
            if not self.session():return self.api(401,{'error':'No autorizado'})
            with closing(connect()) as c:return self.api(200,recommendations.admin(c))
        if p=='/api/admin/banners':
            if not self.session():return self.api(401,{'error':'No autorizado'})
            with closing(connect()) as c:return self.api(200,banners.read(c))
        if p=='/api/admin/site':
            if not self.session():return self.api(401,{'error':'No autorizado'})
            with closing(connect()) as c:return self.api(200,site.read(c))
        if p=='/api/advisor':
            with closing(connect()) as c:return self.api(200,advisor.config(c))
        if p=='/api/admin/services':
            if not self.session():return self.api(401,{'error':'No autorizado'})
            with closing(connect()) as c:return self.api(200,{'config':advisor.config(c),'requests':advisor.list_requests(c)})
        if p=='/api/admin/reports':
            if not self.session():return self.api(401,{'error':'No autorizado'})
            q=parse_qs(urlsplit(self.path).query)
            try:
                with closing(connect()) as c:
                    c.execute('BEGIN')
                    return self.api(200,reports.report(c,q.get('start',[''])[0],q.get('end',[''])[0]))
            except (ValueError,TypeError,KeyError,OverflowError) as e:return self.api(400,{'error':str(e)})
        if p=='/api/campaigns':
            with closing(connect()) as c:return self.api(200,promotions.campaigns(c,True))
        if p=='/api/admin/promotions':
            if not self.session():return self.api(401,{'error':'No autorizado'})
            with closing(connect()) as c:return self.api(200,{'promotions':promotions.list_admin(c),'campaigns':promotions.campaigns(c)})
        if p=='/api/account':
            a=self.account()
            return self.api(200,a) if a else self.api(401,{'error':'Inicia sesión'})
        if p in ('/api/account/history','/api/staff/orders'):
            a=self.account()
            if not a:return self.api(401,{'error':'Inicia sesión'})
            with closing(connect()) as c:
                if p=='/api/staff/orders':
                    if a['role']!='orders':return self.api(403,{'error':'No autorizado'})
                    return self.api(200,cod.list_orders(c))
                if a['role'] not in ('retail','professional'):return self.api(403,{'error':'No autorizado'})
                rows=accounts.history(c,a['id'])
                for o in rows:
                    o.pop('account_id',None)
                    for h in o['history']:h.pop('actor',None)
                return self.api(200,rows)
        if p in ('/api/admin/accounts','/api/admin/audit'):
            if not self.session():return self.api(401,{'error':'No autorizado'})
            with closing(connect()) as c:return self.api(200,accounts.list_accounts(c) if p.endswith('accounts') else accounts.audit_rows(c))
        if p=='/api/zones':
            with connect() as c:return self.api(200,cod.zones(c))
        if p=='/api/admin/zones':
            if not self.session():return self.api(401,{'error':'No autorizado'})
            with connect() as c:return self.api(200,cod.zones(c,False))
        if p=='/tracking-v26.js':return self.static_asset('tracking-v26.js','application/javascript; charset=utf-8')
        if p=='/wholesale-v27.js':return self.static_asset('wholesale-v27.js','application/javascript; charset=utf-8')
        if p=='/retention-v28.js':return self.static_asset('retention-v28.js','application/javascript; charset=utf-8')
        if p=='/api/admin/cart-reminders':
            if not self.session():return self.api(401,{'error':'No autorizado'})
            with closing(connect()) as c,c:return self.api(200,retention.reminders(c))
        if p=='/api/admin/wholesale':
            if not self.session():return self.api(401,{'error':'No autorizado'})
            with closing(connect()) as c:return self.api(200,wholesale.list_admin(c))
        if p=='/api/admin/order-dashboard':
            if not self.session():return self.api(401,{'error':'No autorizado'})
            with closing(connect()) as c:return self.api(200,cod.dashboard(c))
        if p=='/api/admin/orders':
            if not self.session():return self.api(401,{'error':'No autorizado'})
            with connect() as c:return self.api(200,cod.list_orders(c))
        if p=='/api/catalog':return self.api(200,public_data(snapshot()[1],approved_professional(self.account())))
        if p=='/api/admin':return self.api(200,snapshot()[1]) if self.session() else self.api(401,{'error':'No autorizado'})
        self.send(404,'No encontrado','text/plain; charset=utf-8')
    def do_POST(self):
        p=urlsplit(self.path).path
        if not self.same_origin():return self.api(403,{'error':'Origen no autorizado'})
        if p in ('/api/recovery/status','/api/recovery/enroll','/api/recovery/verify','/api/recovery/remove','/api/recovery/request','/api/recovery/reset'):
            if not SMTP:return self.api(503,{'error':'Recuperación por correo no habilitada.'})
            if not self.allow_attempt(p,8):return self.api(429,{'error':'Demasiadas solicitudes. Intenta en cinco minutos.'})
            try:
                x=json.loads(self.body())
                if not isinstance(x,dict):raise ValueError('Solicitud inválida.')
                if p.endswith('/request'):
                    with closing(connect()) as c,c:
                        c.execute('BEGIN IMMEDIATE');message=recovery.request(c,x)
                    if message:
                        try:recovery.send(SMTP,message[0],'reset',message[1])
                        except Exception:self.log_error('SMTP: no se pudo enviar código de recuperación')
                    return self.api(200,{'ok':True})
                if p.endswith('/reset'):
                    with closing(connect()) as c,c:
                        c.execute('BEGIN IMMEDIATE');result=recovery.reset(c,x)
                    return self.send(200,json.dumps(result),'application/json',(('Set-Cookie','controlia_account=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0'),))
                a=self.account()
                if not a:return self.api(401,{'error':'Inicia sesión.'})
                if not hmac.compare_digest(self.headers.get('X-CSRF-Token',''),a['csrf']):return self.api(403,{'error':'Token inválido.'})
                with closing(connect()) as c,c:
                    c.execute('BEGIN IMMEDIATE')
                    if p.endswith('/status'):return self.api(200,recovery.status(c,a['id']))
                    if p.endswith('/verify'):return self.api(200,recovery.confirm(c,a['id'],x))
                    if p.endswith('/remove'):return self.api(200,recovery.remove(c,a['id'],x))
                    email,code=recovery.enrollment(c,a['id'],x)
                if not code:return self.api(429,{'error':'Espera un minuto antes de solicitar otro código.'})
                try:recovery.send(SMTP,email,'verify',code)
                except Exception:
                    self.log_error('SMTP: no se pudo enviar código de verificación')
                    return self.api(503,{'error':'No se pudo enviar el correo. Intenta más tarde.'})
                return self.api(200,{'ok':True})
            except (ValueError,TypeError,KeyError,OverflowError) as e:return self.api(400,{'error':str(e)})
        if p in ('/api/account/register','/api/account/login','/api/account/recover'):
            if not self.allow_attempt(p,8):return self.api(429,{'error':'Demasiados intentos. Intenta en cinco minutos.'})
            try:
                x=json.loads(self.body())
                if not isinstance(x,dict):raise ValueError('Solicitud inválida')
                if p.endswith('register'):
                    with closing(connect()) as c:
                        if not site.read(c)['data']['flags']['registration']:return self.api(403,{'error':'Registro temporalmente deshabilitado.'})
                    return self.api(201,accounts.create(connect,x,require_profile=True))
                if p.endswith('recover'):return self.api(200,accounts.recover(connect,x))
                token=accounts.login(connect,x)
                if self.account_token():accounts.logout(connect,self.account_token())
                return self.send(200,'{"ok":true}','application/json',(('Set-Cookie',f'controlia_account={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age=28800'),))
            except (ValueError,TypeError,KeyError,OverflowError) as e:return self.api(400,{'error':str(e)})
        if p in ('/api/account/logout','/api/staff/order','/api/account/password'):
            a=self.account()
            if not a:return self.api(401,{'error':'Inicia sesión'})
            if not hmac.compare_digest(self.headers.get('X-CSRF-Token',''),a['csrf']):return self.api(403,{'error':'Token inválido'})
            if p=='/api/account/password':
                if not self.allow_attempt('account-password',5):return self.api(429,{'error':'Demasiados intentos.'})
                try:
                    x=json.loads(self.body())
                    if not isinstance(x,dict):raise ValueError('Solicitud inválida.')
                    result=accounts.change_password(connect,a['id'],x)
                    return self.send(200,json.dumps(result),'application/json',(('Set-Cookie','controlia_account=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0'),))
                except (ValueError,TypeError,KeyError,OverflowError) as e:return self.api(400,{'error':str(e)})
            if p.endswith('logout'):
                accounts.logout(connect,self.account_token())
                return self.send(200,'{"ok":true}','application/json',(('Set-Cookie','controlia_account=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0'),))
            if a['role']!='orders':return self.api(403,{'error':'No autorizado'})
            try:
                x=json.loads(self.body())
                if not isinstance(x,dict):raise ValueError('Solicitud inválida')
                return self.api(200,cod.change(connect,x,a['id']))
            except (ValueError,TypeError,KeyError,OverflowError) as e:return self.api(400,{'error':str(e)})
        if p in ('/api/advisor/recommend','/api/advisor/request'):
            if not self.allow_attempt(p,40 if p.endswith('recommend') else 8):return self.api(429,{'error':'Demasiadas solicitudes. Intenta en cinco minutos.'})
            try:
                x=json.loads(self.body())
                if not isinstance(x,dict):raise ValueError('Solicitud inválida')
                if p.endswith('request'):return self.api(201,advisor.request_service(connect,x))
                with closing(connect()) as c:
                    c.execute('BEGIN')
                    if not advisor.config(c)['enabled']:raise ValueError('Asistente no disponible.')
                    d=json.loads(c.execute('SELECT data FROM settings WHERE id=1').fetchone()[0])
                    return self.api(200,advisor.recommend(d,x))
            except (ValueError,TypeError,KeyError,OverflowError) as e:return self.api(400,{'error':str(e)})
        if p in ('/api/wholesale/request','/api/wholesale/view','/api/wholesale/interest'):
            if not self.allow_attempt(p,8 if p.endswith('request') else 20):return self.api(429,{'error':'Demasiadas solicitudes. Intenta en cinco minutos.'})
            try:
                x=json.loads(self.body())
                if not isinstance(x,dict):raise ValueError('Solicitud inválida')
                if p.endswith('request'):
                    a=self.account()
                    if a and a['role']=='orders':return self.api(403,{'error':'Cierra la sesión de personal.'})
                    return self.api(201,wholesale.create(connect,x,a['id'] if a else None))
                with closing(connect()) as c,c:
                    c.execute('BEGIN IMMEDIATE' if p.endswith('interest') else 'BEGIN')
                    result=wholesale.interest(c,x) if p.endswith('interest') else wholesale.view(c,x)
                return self.api(200,result) if result else self.api(404,{'error':'Referencia o código incorrecto.'})
            except (ValueError,TypeError,KeyError,OverflowError) as e:return self.api(400,{'error':str(e)})
        if p in ('/api/cart/save','/api/cart/view','/api/cart/delete'):
            if not self.allow_attempt(p,8 if p.endswith('save') else 20):return self.api(429,{'error':'Demasiadas solicitudes. Intenta en cinco minutos.'})
            try:
                x=json.loads(self.body())
                if not isinstance(x,dict):raise ValueError('Solicitud inválida')
                if p.endswith('save'):return self.api(201,retention.save(connect,x))
                with closing(connect()) as c,c:
                    c.execute('BEGIN IMMEDIATE')
                    retention.purge(c)
                    result=retention.view(c,x) if p.endswith('view') else {'ok':True} if retention.delete(c,x) else None
                return self.api(200,result) if result else self.api(404,{'error':'Carrito vencido o código incorrecto.'})
            except (ValueError,TypeError,KeyError,OverflowError) as e:return self.api(400,{'error':str(e)})
        if p in ('/api/reviews/eligible','/api/reviews/submit'):
            if not self.allow_attempt(p,20):return self.api(429,{'error':'Demasiadas solicitudes.'})
            try:
                x=json.loads(self.body())
                if not isinstance(x,dict):raise ValueError('Solicitud inválida')
                ref=x.get('ref')
                if not isinstance(ref,str) or not re.fullmatch(r'CTL-[A-F0-9]{16}',ref):raise ValueError('Referencia inválida')
                with closing(connect()) as c,c:
                    c.execute('BEGIN IMMEDIATE' if p.endswith('submit') else 'BEGIN')
                    authorized=isinstance(x.get('code'),str) and bool(cod.track(c,x))
                    if not authorized:
                        a=self.account()
                        row=c.execute('SELECT data FROM cod_orders WHERE ref=?',(ref,)).fetchone()
                        authorized=bool(a and row and a['role'] in ('retail','professional') and hmac.compare_digest(self.headers.get('X-CSRF-Token',''),a['csrf']) and json.loads(row[0]).get('account_id')==a['id'])
                    if not authorized:return self.api(404,{'error':'Pedido no disponible.'})
                    result=reviews.submit(c,x,ref) if p.endswith('submit') else reviews.eligible(c,ref)
                return self.api(200,result)
            except (ValueError,TypeError,KeyError,OverflowError) as e:return self.api(400,{'error':str(e)})
        if p=='/api/marketing/event':
            if not self.allow_attempt(p,120):return self.api(429,{'error':'Demasiados eventos.'})
            try:
                x=json.loads(self.body())
                with closing(connect()) as c,c:
                    c.execute('BEGIN IMMEDIATE')
                    result=marketing.event(c,x)
                return self.api(200,{'recorded':result})
            except (ValueError,TypeError,KeyError,OverflowError) as e:return self.api(400,{'error':str(e)})
        if p=='/api/document/pdf':
            if not self.allow_attempt(p,30):return self.api(429,{'error':'Demasiadas solicitudes. Intenta en cinco minutos.'})
            try:
                x=json.loads(self.body())
                if not isinstance(x,dict):raise ValueError('Solicitud inválida')
                ref=x.get('ref','');kind=x.get('kind')
                if not isinstance(ref,str) or kind not in ('order','quote') or not re.fullmatch(('CTL-' if kind=='order' else 'COT-')+r'[A-F0-9]{16}',ref):raise ValueError('Referencia inválida')
                sess=self.session()
                owner=bool(sess and hmac.compare_digest(self.headers.get('X-CSRF-Token',''),sess['csrf']))
                with closing(connect()) as c:
                    c.execute('BEGIN')
                    if kind=='order':
                        authorized=owner
                        if not authorized and isinstance(x.get('code'),str):authorized=bool(cod.track(c,x))
                        if not authorized:
                            a=self.account()
                            if a and a['role'] in ('retail','professional'):
                                row=c.execute('SELECT data FROM cod_orders WHERE ref=?',(ref,)).fetchone()
                                authorized=bool(row and json.loads(row[0]).get('account_id')==a['id'])
                        data=documents.order(c,ref) if authorized else None
                    else:
                        authorized=owner or (isinstance(x.get('code'),str) and bool(wholesale.view(c,x)))
                        rev=x.get('revision')
                        if type(rev) is not int or rev<0:raise ValueError('Revisión inválida')
                        data=documents.quote(c,ref,rev) if authorized else None
                if not data:return self.api(404,{'error':'Documento no disponible o versión modificada.'})
                return self.send(200,data,'application/pdf',(('Content-Disposition','attachment; filename="'+ref+'.pdf"'),))
            except (ValueError,TypeError,KeyError,OverflowError) as e:return self.api(400,{'error':str(e)})
        if p=='/api/order/track':
            if not self.allow_attempt(p,20):return self.api(429,{'error':'Demasiadas consultas. Intenta en cinco minutos.'})
            try:
                x=json.loads(self.body())
                if not isinstance(x,dict):raise ValueError('Solicitud inválida')
                with closing(connect()) as c:r=cod.track(c,x)
                return self.api(200,r) if r else self.api(404,{'error':'Referencia o código incorrecto.'})
            except (ValueError,TypeError,KeyError,OverflowError) as e:return self.api(400,{'error':str(e)})
        if p in ('/api/quote','/api/order'):
            if not self.allow_attempt(p,60 if p=='/api/quote' else 15):return self.api(429,{'error':'Demasiadas solicitudes. Intenta en cinco minutos.'})
            try:
                x=json.loads(self.body())
                if not isinstance(x,dict):raise ValueError('Solicitud inválida')
                x.pop('account_id',None)
                a=self.account()
                if a and a['role']=='orders':return self.api(403,{'error':'Cierra la sesión de personal para comprar.'})
                aid=a['id'] if a else None
                return self.api(200 if p=='/api/quote' else 201,cod.quote(connect,x,aid) if p=='/api/quote' else cod.create(connect,x,aid))
            except (ValueError,TypeError,KeyError,OverflowError) as e:return self.api(400,{'error':str(e)})
        if p=='/login':
            if not self.allow_attempt('owner-login',5):return self.send(429,'Demasiados intentos. Intenta en cinco minutos.','text/plain; charset=utf-8')
            try:pw=parse_qs(self.body().decode()).get('password',[''])[0]
            except:return self.send(400,'Solicitud inválida')
            if not check_password(pw):return self.send(401,LOGIN.replace('</form>','<p>Contraseña incorrecta.</p></form>'))
            token=secrets.token_urlsafe(32)
            with LOCK:SESSIONS.pop(self.token(),None);SESSIONS[token]={'csrf':secrets.token_urlsafe(32),'expires':time.time()+8*3600}
            return self.send(303,'',headers=(('Location','/admin'),('Set-Cookie',f'controlia_session={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age=28800')))
        sess=self.session()
        if not sess:return self.api(401,{'error':'Inicia sesión nuevamente.'})
        if not hmac.compare_digest(self.headers.get('X-CSRF-Token',''),sess['csrf']):return self.api(403,{'error':'Token inválido'})
        if p=='/logout':
            with LOCK:SESSIONS.pop(self.token(),None)
            return self.send(200,'OK','text/plain',(('Set-Cookie','controlia_session=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0'),))
        if p=='/api/admin/photo':
            try:
                x=json.loads(self.body())
                if not isinstance(x,dict):raise ValueError('Solicitud inválida')
                with closing(connect()) as c,c:
                    url=media.store(c,x.get('image'))
                return self.api(201,{'url':url})
            except (ValueError,TypeError,KeyError,OverflowError) as e:return self.api(400,{'error':str(e)})
        if p=='/api/admin/reviews':
            try:
                x=json.loads(self.body())
                if not isinstance(x,dict):raise ValueError('Solicitud inválida')
                with closing(connect()) as c,c:
                    c.execute('BEGIN IMMEDIATE')
                    result=reviews.moderate(c,x)
                return self.api(200,result) if result else self.api(409,{'error':'Opinión modificada. Actualiza antes de guardar.'})
            except (ValueError,TypeError,KeyError,OverflowError) as e:return self.api(400,{'error':str(e)})
        if p=='/api/admin/marketing':
            try:
                x=json.loads(self.body())
                if not isinstance(x,dict):raise ValueError('Solicitud inválida')
                with closing(connect()) as c,c:
                    c.execute('BEGIN IMMEDIATE')
                    result=marketing.save(c,x)
                return self.api(200,result) if result else self.api(409,{'error':'Configuración modificada. Actualiza antes de guardar.'})
            except (ValueError,TypeError,KeyError,OverflowError) as e:return self.api(400,{'error':str(e)})
        if p=='/api/admin/document-config':
            try:
                x=json.loads(self.body())
                if not isinstance(x,dict):raise ValueError('Solicitud inválida')
                with closing(connect()) as c,c:
                    c.execute('BEGIN IMMEDIATE')
                    result=documents.save(c,x)
                return self.api(200,result) if result else self.api(409,{'error':'Configuración modificada. Actualiza antes de guardar.'})
            except (ValueError,TypeError,KeyError,OverflowError) as e:return self.api(400,{'error':str(e)})
        if p=='/api/admin/cart-reminders':
            try:
                x=json.loads(self.body())
                if not isinstance(x,dict) or not isinstance(x.get('ref'),str):raise ValueError('Solicitud inválida')
                with closing(connect()) as c,c:
                    c.execute('BEGIN IMMEDIATE')
                    result=retention.contacted(c,x['ref'])
                return self.api(200,result)
            except (ValueError,TypeError,KeyError,OverflowError) as e:return self.api(400,{'error':str(e)})
        if p=='/api/admin/wholesale':
            try:
                x=json.loads(self.body())
                if not isinstance(x,dict):raise ValueError('Solicitud inválida')
                with closing(connect()) as c,c:
                    c.execute('BEGIN IMMEDIATE')
                    result=wholesale.update(c,x)
                return self.api(200,result) if result else self.api(409,{'error':'La cotización cambió. Actualiza antes de guardar.'})
            except (ValueError,TypeError,KeyError,OverflowError) as e:return self.api(400,{'error':str(e)})
        if p=='/api/admin/kits':
            try:
                x=json.loads(self.body())
                with closing(connect()) as c,c:
                    c.execute('BEGIN IMMEDIATE')
                    result=kits.save(c,x['revision'],x['kits'])
                return self.api(200,result) if result else self.api(409,{'error':'Configuración modificada. Recarga antes de guardar.'})
            except (ValueError,TypeError,KeyError,OverflowError) as e:return self.api(400,{'error':str(e)})
        if p=='/api/admin/recommendations':
            try:
                x=json.loads(self.body())
                with closing(connect()) as c,c:
                    c.execute('BEGIN IMMEDIATE')
                    result=recommendations.save(c,x['revision'],x['data'])
                return self.api(200,result) if result else self.api(409,{'error':'Configuración modificada. Recarga antes de guardar.'})
            except (ValueError,TypeError,KeyError,OverflowError) as e:return self.api(400,{'error':str(e)})
        if p=='/api/admin/banners':
            try:
                x=json.loads(self.body())
                with closing(connect()) as c,c:
                    c.execute('BEGIN IMMEDIATE')
                    result=banners.save(c,x['revision'],x['data'])
                return self.api(200,result) if result else self.api(409,{'error':'Otra sesión modificó los banners. Recarga antes de guardar.'})
            except (ValueError,TypeError,KeyError,OverflowError) as e:return self.api(400,{'error':str(e)})
        if p=='/api/admin/site':
            try:
                x=json.loads(self.body())
                with closing(connect()) as c,c:
                    c.execute('BEGIN IMMEDIATE')
                    result=site.save(c,x['revision'],x['data'])
                return self.api(200,result) if result else self.api(409,{'error':'Configuración modificada por otra sesión. Recarga antes de guardar.'})
            except (ValueError,TypeError,KeyError,OverflowError) as e:return self.api(400,{'error':str(e)})
        if p in ('/api/admin/advisor','/api/admin/service'):
            try:
                x=json.loads(self.body())
                if not isinstance(x,dict):raise ValueError('Solicitud inválida')
                if p.endswith('service'):return self.api(200,advisor.change(connect,x))
                with closing(connect()) as c,c:
                    result=advisor.save_config(c,x)
                return self.api(200,result)
            except (ValueError,TypeError,KeyError,OverflowError) as e:return self.api(400,{'error':str(e)})
        if p in ('/api/admin/promotion','/api/admin/campaign'):
            try:
                x=json.loads(self.body())
                if not isinstance(x,dict):raise ValueError('Solicitud inválida')
                with closing(connect()) as c,c:
                    c.execute('BEGIN IMMEDIATE')
                    result=promotions.save(c,x) if p.endswith('promotion') else promotions.save_campaign(c,x)
                return self.api(200,result)
            except (ValueError,TypeError,KeyError,OverflowError,sqlite3.IntegrityError) as e:return self.api(400,{'error':str(e)})
        if p in ('/api/admin/account','/api/admin/staff'):
            try:
                x=json.loads(self.body())
                if not isinstance(x,dict):raise ValueError('Solicitud inválida')
                return self.api(200,accounts.create(connect,x,staff=True) if p.endswith('staff') else accounts.change(connect,x))
            except (ValueError,TypeError,KeyError,OverflowError) as e:return self.api(400,{'error':str(e)})
        if p in ('/api/admin/zones','/api/admin/order'):
            try:
                x=json.loads(self.body())
                if not isinstance(x,dict):raise ValueError('Solicitud inválida')
                if p=='/api/admin/zones':
                    with connect() as c: zid=cod.save_zone(c,x)
                    return self.api(200,{'id':zid})
                return self.api(200,cod.change(connect,x))
            except (ValueError,TypeError,KeyError,OverflowError) as e:return self.api(400,{'error':str(e)})
        if p=='/api/publish':
            try:
                x=json.loads(self.body());rev=x['revision'];d=x['data']
                if type(rev) is not int:raise ValueError('Revisión inválida.')
                r=publish(rev,d)
                return self.api(200,{'revision':r}) if r is not None else self.api(409,{'error':'Otro administrador publicó cambios. Exporta tu respaldo y recarga antes de publicar.'})
            except (ValueError,TypeError,KeyError,OverflowError) as e:return self.api(400,{'error':str(e)})
        self.api(404,{'error':'No encontrado'})
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--port',type=int,default=8080);args=parser.parse_args();init(os.environ.get('CONTROLIA_ADMIN_PASSWORD'));print('CONTROLIA '+DEPLOY['mode']+': '+(DEPLOY['origin'] or f'http://127.0.0.1:{args.port}'),flush=True);BoundedHTTPServer((DEPLOY['host'],args.port),Handler).serve_forever()
