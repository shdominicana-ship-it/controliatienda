"""Browser smoke test with disposable DB. No production data."""
import os,re,socket,subprocess,sys,tempfile,time,urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright,expect

ROOT=Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as td:
    with socket.socket() as s:s.bind(("127.0.0.1",0));port=s.getsockname()[1]
    base=f"http://127.0.0.1:{port}"
    env={**os.environ,"CONTROLIA_MODE":"local","CONTROLIA_DB":td+"/test.sqlite","CONTROLIA_ADMIN_PASSWORD":"test-browser-password-123!"}
    proc=subprocess.Popen([sys.executable,str(ROOT/"server.py"),"--port",str(port)],env=env)
    try:
        for _ in range(80):
            try:urllib.request.urlopen(base+"/health",timeout=1).close();break
            except OSError:time.sleep(.15)
        else:raise RuntimeError("server failed to start")
        with sync_playwright() as pw:
            browser=pw.chromium.launch()
            admin=browser.new_context(viewport={"width":1440,"height":900})
            page=admin.new_page();errors=[];page.on("pageerror",lambda error:errors.append(str(error)))
            page.goto(base+"/admin");page.locator("input[name=password]").fill(env["CONTROLIA_ADMIN_PASSWORD"])
            page.get_by_role("button",name="Iniciar sesión",exact=True).click()
            expect(page.locator("#publishbtn")).to_be_visible()
            expect(page.get_by_role("button",name="Configuración web",exact=True)).to_be_visible()
            csrf=page.evaluate("window.CONTROLIA_SERVER.csrf")
            r=admin.request.post(base+"/api/admin/zones",headers={"Origin":base,"X-CSRF-Token":csrf},data={"name":"Zona prueba","fee":20000,"free_from":None,"enabled":True,"pickup":False})
            assert r.ok,r.text()
            page.get_by_role("button",name="Configuración web",exact=True).click()
            expect(page.get_by_text("Políticas comerciales",exact=True)).to_be_visible()
            page.get_by_role("button",name="Cerrar",exact=True).last.click()
            assert not errors,errors
            guest=browser.new_context(viewport={"width":1440,"height":900})
            p=guest.new_page();errors=[];p.on("pageerror",lambda error:errors.append(str(error)))
            p.goto(base+"/",wait_until="domcontentloaded")
            expect(p.locator(".hero-photo-default")).to_be_attached()
            expect(p.locator(".product-art .photo-pending").first).to_be_visible()
            assert p.locator(".product-art svg").count()==0, "No usar ilustraciones como fotografías"
            expect(p.locator("#codheadline")).to_contain_text("paga al recibir",ignore_case=True)
            expect(p.get_by_role("button",name="Diseña tu hogar inteligente",exact=True)).to_be_visible()
            p.locator('[data-add="1"]').first.click()
            p.locator("#cartbtn").click()
            p.get_by_role("button",name="Hacer pedido · Paga al recibir",exact=True).click()
            dialog=p.locator("dialog[open]").filter(has=p.get_by_role("heading",name="Compra ahora y paga al recibir"))
            expect(dialog.get_by_label("Zona de entrega o retiro")).to_have_value(re.compile(".+"))
            dialog.get_by_label("Nombre",exact=True).fill("Cliente de prueba")
            dialog.get_by_label("Teléfono",exact=True).fill("8090000000")
            dialog.get_by_label("Dirección",exact=True).fill("Dirección de prueba")
            dialog.get_by_role("button",name="Calcular total").click()
            expect(dialog.get_by_role("button",name="Confirmar pedido contra entrega")).to_be_enabled()
            dialog.get_by_role("button",name="Confirmar pedido contra entrega").click()
            expect(dialog.get_by_text(re.compile("Solicitud recibida: CTL-"))).to_be_visible()
            assert not errors,errors
            mobile=browser.new_context(viewport={"width":390,"height":844},is_mobile=True,has_touch=True)
            m=mobile.new_page();errors=[];m.on("pageerror",lambda error:errors.append(str(error)))
            m.goto(base+"/")
            expect(m.locator("#codheadline")).to_be_visible()
            expect(m.locator("#cartbtn")).to_be_visible()
            assert not errors,errors
            # Comprobar los recursos reales del servidor y el encabezado en cuatro tamaños.
            for width,height in ((1440,900),(1024,768),(768,1024),(390,844)):
                ctx=browser.new_context(viewport={"width":width,"height":height},reduced_motion="reduce")
                visual=ctx.new_page();js_errors=[]
                visual.on("pageerror",lambda error:js_errors.append(str(error)))
                visual.goto(base+"/",wait_until="domcontentloaded")
                expect(visual.locator(".logo img.official-brand").first).to_be_visible()
                expect(visual.locator(".controlia-language .language-trigger")).to_be_visible()
                expect(visual.locator(".hero-rotation")).to_be_visible()
                assert visual.locator(".logo img.official-brand").first.evaluate("(e)=>e.complete && e.naturalWidth>0")
                assert visual.evaluate("document.documentElement.scrollWidth <= innerWidth+2"),width
                for asset in ("logo-controlia-06.svg","banners-v22.js","store-i18n-v29a.js"):
                    assert ctx.request.get(base+"/"+asset).ok,asset
                assert ctx.request.get(base+"/seed.json").status==404
                assert ctx.request.get(base+"/server.py").status==404
                assert ctx.request.get(base+"/docs/index.html").status==404
                assert not js_errors,js_errors
                ctx.close()
            browser.close()
            print("PASS: navegador escritorio/móvil, administración y pedido contra entrega")
    finally:
        proc.terminate();proc.wait()
