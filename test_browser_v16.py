"""Browser smoke test with disposable DB. No production data."""
import os,re,socket,subprocess,sys,tempfile,time,urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright,expect

ROOT=Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as td:
    with socket.socket() as s:s.bind(("127.0.0.1",0));port=s.getsockname()[1]
    base=f"http://127.0.0.1:{port}"
    env={**os.environ,"CONTROLIA_MODE":"local","CONTROLIA_TEST_SEED":"1","CONTROLIA_DB":td+"/test.sqlite","CONTROLIA_ADMIN_PASSWORD":"test-browser-password-123!"}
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
            readiness=admin.request.get(base+"/api/admin/readiness")
            assert readiness.ok
            assert readiness.json()["pilot"] is True and readiness.json()["ready"] is False
            assert any(x["key"]=="issuer" and x["status"]=="pending" for x in readiness.json()["checks"])
            page.get_by_role("button",name="Preparación del lanzamiento",exact=True).click()
            expect(page.get_by_text("Verificaciones manuales obligatorias",exact=True)).to_be_visible()
            page.locator("dialog[open]").get_by_role("button",name="Cerrar",exact=True).click()

            # Quick inventory action: real server publication, no deletion or fictitious restock.
            page.get_by_role("button",name="Productos e inventario",exact=True).click()
            page.locator("#adsearch").fill("Cable de carga USB")
            row=page.locator("#adrows tr").filter(has_text="Cable de carga USB")
            expect(row.get_by_role("button",name="Marcar agotado",exact=True)).to_be_visible()
            row.get_by_role("button",name="Marcar agotado",exact=True).click()
            expect(row.get_by_role("button",name="Reponer stock",exact=True)).to_be_visible()
            if "borrador" in page.locator("#admsg").inner_text():
                page.locator("#publishbtn").click()
            expect(page.locator("#publishstatus")).to_contain_text("Publicado")
            inv=browser.new_context(viewport={"width":1440,"height":900})
            ip=inv.new_page();ip.goto(base+"/")
            card=ip.locator("#products .product").filter(has_text="Cable de carga USB")
            expect(card.locator(".tag")).to_have_text("AGOTADO")
            expect(card.locator("[data-add='19']")).to_be_disabled()
            card.locator("[data-detail='19']").first.click()
            expect(ip.locator(".detail-quantity button[type=submit]")).to_be_disabled()
            current=inv.request.get(base+"/api/catalog").json()["nexora-products-v2"]
            assert next(x for x in current if x["id"]==19)["stock"]==0
            row.get_by_role("button",name="Reponer stock",exact=True).click()
            expect(page.locator("#adform input[name=stock]")).to_have_value("0")
            page.locator("#adform input[name=stock]").fill("10")
            page.locator("#adform button[type=submit], #adform button:not([type])").first.click()
            expect(row.get_by_role("button",name="Marcar agotado",exact=True)).to_be_visible()
            page.locator("#publishbtn").click()
            expect(page.locator("#publishstatus")).to_contain_text("Publicado")
            ip.reload()
            expect(card.locator("[data-add='19']")).to_be_enabled()
            inv.close()
            page.locator("#adsearch").fill("")

            page.get_by_role("button",name="Ofertas destacadas",exact=True).click()
            expect(page.get_by_role("heading",name="Ofertas destacadas")).to_be_visible()
            page.get_by_label("Buscar producto para oferta").fill("Interruptor táctil inteligente")
            expect(page.locator(".offer-editor-row")).to_have_count(1)
            page.locator(".offer-editor-row input").fill("2000")
            page.get_by_role("button",name="Guardar ofertas en borrador").click()
            expect(page.get_by_text("Ofertas guardadas en borrador.",exact=False)).to_be_visible()
            page.locator("dialog[open]").get_by_role("button",name="Cerrar",exact=True).click()
            page.locator("#publishbtn").click()
            expect(page.locator("#publishstatus")).to_contain_text("Publicado")
            page.reload()
            csrf=page.evaluate("window.CONTROLIA_SERVER.csrf")

            r=admin.request.post(base+"/api/admin/zones",headers={"Origin":base,"X-CSRF-Token":csrf},data={"name":"Zona prueba","fee":20000,"free_from":None,"enabled":True,"pickup":False})
            assert r.ok,r.text()
            page.get_by_role("button",name="Configuración web",exact=True).click()
            expect(page.get_by_text("Políticas comerciales",exact=True)).to_be_visible()
            page.get_by_role("button",name="Cerrar",exact=True).last.click()
            page.get_by_role("button",name="Banners y campañas",exact=True).click()
            expect(page.get_by_role("heading",name="Banners y campañas")).to_be_visible()
            expect(page.get_by_label("Segundos por escena (5–30)")).to_have_value("7")
            expect(page.get_by_role("button",name="Guardar y publicar banners")).to_be_visible()
            page.get_by_role("button",name="Cerrar",exact=True).last.click()
            page.get_by_role("button",name="Productos relacionados",exact=True).click()
            expect(page.get_by_role("heading",name="Productos relacionados")).to_be_visible()
            page.get_by_label("Producto principal").select_option("1")
            page.locator(".rec-choices label").filter(has_text="Interruptor táctil inteligente").locator("input").check()
            page.get_by_role("button",name="Guardar recomendaciones").click()
            expect(page.get_by_text("Recomendaciones guardadas.",exact=False)).to_be_visible()
            page.get_by_role("button",name="Cerrar",exact=True).last.click()
            page.get_by_role("button",name="Kits comerciales",exact=True).click()
            expect(page.get_by_role("heading",name="Kits comerciales")).to_be_visible()
            page.get_by_role("button",name="Nuevo kit",exact=True).click()
            page.locator(".kit-form").get_by_label("Nombre",exact=True).fill("Kit de prueba")
            page.locator(".kit-form").get_by_label("Visible en la tienda").check()
            page.locator(".kit-line select").nth(0).select_option("1")
            page.locator(".kit-line select").nth(1).select_option("2")
            page.get_by_role("button",name="Guardar y publicar kits").click()
            expect(page.get_by_text("Kits guardados.",exact=False)).to_be_visible()
            page.get_by_role("button",name="Cerrar",exact=True).last.click()
            assert not errors,errors
            guest=browser.new_context(viewport={"width":1440,"height":900})
            p=guest.new_page();errors=[];p.on("pageerror",lambda error:errors.append(str(error)))
            p.goto(base+"/",wait_until="domcontentloaded")
            # Live search must work without Enter, including one-character queries.
            search=p.locator("#search")
            search.fill("E")
            expect(p.locator("#catalogtitle")).to_have_text("Resultados de búsqueda")
            search.fill("EM")
            assert p.locator("#search").input_value()=="EM"
            assert p.evaluate("searchScore({name:'Shelly EM',model:'EM'},'EM')>searchScore({name:'Relé',desc:'sistema'},'EM')")
            search.fill("")
            expect(p.locator(".hero-photo-default")).to_be_attached()
            assert p.evaluate("window.CONTROLIA_SERVER.email_recovery") is False
            assert guest.request.post(base+"/api/recovery/request",headers={"Origin":base},data={"login":"noaccount"}).status==503
            expect(p.locator("#ofertas-destacadas")).to_be_visible()
            expect(p.locator(".offer-feature-card").filter(has_text="Interruptor táctil inteligente")).to_contain_text("2,000")
            expect(p.locator(".offer-feature-card").first.locator("del")).to_be_visible()

            expect(p.locator("#herotitle")).to_contain_text("Un hogar más inteligente.")
            expect(p.locator(".wa-float")).to_be_visible()
            expect(p.locator(".wa-float")).to_have_attribute("href",re.compile(r"^https://wa\.me/18297584030\?text="))
            expect(p.locator(".product-art .photo-pending").first).to_be_visible()
            assert p.locator(".product-art svg").count()==0, "No usar ilustraciones como fotografías"
            expect(p.locator("#codheadline")).to_contain_text("paga al recibir",ignore_case=True)
            expect(p.locator("#codHeaderBadge")).to_be_visible()
            expect(p.locator("#codHeaderBadge")).to_contain_text("PAGA AL RECIBIR")
            expect(p.locator(".logo img.official-brand")).to_be_visible()
            assert p.locator(".logo img.official-brand").evaluate("(e)=>e.getAttribute('src')")=="/logo-controlia-06.svg"
            p.wait_for_function("document.querySelector('.logo img.official-brand').naturalWidth > 0")
            expect(p.locator(".herofoot")).to_contain_text("Tu mundo, bajo control.")
            expect(p.get_by_role("button",name="Pausar carrusel")).to_be_visible()
            p.get_by_role("button",name="Pausar carrusel").click()
            p.get_by_role("button",name="Banner siguiente").click()
            expect(p.locator("#herotitle")).to_contain_text("Protege lo que más quieres.")
            p.get_by_role("button",name="Banner anterior").click()
            expect(p.locator("#herotitle")).to_contain_text("Un hogar más inteligente.")
            assert guest.request.get(base+"/api/admin/banners").status==401
            expect(p.locator(".kit-card")).to_contain_text("Kit de prueba")
            assert guest.request.get(base+"/api/admin/kits").status==401
            p.get_by_role("button",name="Cotizar al por mayor",exact=True).click()
            quote_form=p.locator("dialog[open] .wholesale-form")
            quote_form.get_by_label("Nombre",exact=True).fill("Cliente mayorista")
            quote_form.get_by_label("Teléfono",exact=True).fill("8295550101")
            quote_form.get_by_label("Describe tu necesidad",exact=False).fill("Necesito equipos para un proyecto")
            quote_form.get_by_label("Autorizo a CONTROLIA a contactarme para esta solicitud").check()
            quote_form.get_by_role("button",name="Enviar solicitud mayorista").click()
            expect(p.locator("dialog[open]").get_by_role("heading",name="Solicitud recibida")).to_be_visible()
            quote_code=p.locator(".wholesale-receipt").inner_text()
            assert re.fullmatch("[a-f0-9]{32}",quote_code)
            qlist=admin.request.get(base+"/api/admin/wholesale")
            assert qlist.ok and len(qlist.json())==1
            assert guest.request.get(base+"/api/admin/wholesale").status==401
            qref=qlist.json()[0]["ref"]
            qoffer=admin.request.post(base+"/api/admin/wholesale",headers={"Origin":base,"X-CSRF-Token":csrf},data={"ref":qref,"revision":0,"action":"offer","lines":[{"name":"Equipo de prueba","qty":10,"unit":10000}],"shipping":0,"expires":int(time.time())+3600,"terms":"Prueba sin compromiso"})
            assert qoffer.ok,qoffer.text()
            p.get_by_role("button",name="Consultar mi cotización").click()
            expect(p.locator("dialog[open]").get_by_text("Equipo de prueba",exact=False)).to_be_visible()
            with p.expect_download() as qdownload:
                p.get_by_role("button",name="Descargar cotización PDF",exact=True).click()
            assert qdownload.value.suggested_filename==qref+".pdf"

            p.once("dialog",lambda dialog:dialog.accept())
            p.get_by_role("button",name="Confirmar interés en esta oferta").click()
            expect(p.locator("dialog[open]").get_by_text("Interés registrado.",exact=False)).to_be_visible()
            p.locator("dialog[open]").get_by_role("button",name="Cerrar",exact=True).click()

            p.get_by_role("button",name="Cotizar instalación del kit").click()
            form=p.locator("dialog[open] .kit-form")
            form.get_by_label("Nombre",exact=True).fill("Cliente prueba")
            form.get_by_label("Teléfono",exact=True).fill("8295550101")
            form.get_by_label("Sector / municipio").fill("Santo Domingo")
            form.get_by_label("Autorizo a CONTROLIA a contactarme para cotizar").check()
            form.get_by_role("button",name="Enviar solicitud de instalación").click()
            expect(p.locator("dialog[open]").get_by_role("heading",name="Solicitud recibida")).to_be_visible()
            p.locator("dialog[open]").get_by_role("button",name="Cerrar",exact=True).click()
            services=admin.request.get(base+"/api/admin/services").json()["requests"]
            assert any(s["plan"].get("source")=="catalog" and len(s["lines"])==2 for s in services)


            p.get_by_role("button",name="Contacto",exact=True).click()
            expect(p.get_by_role("heading",name="Compras al por mayor y profesionales")).to_be_visible()
            p.get_by_role("button",name="Solicitar cuenta profesional",exact=True).click()
            expect(p.get_by_role("heading",name="Solicitud de cuenta profesional")).to_be_visible()
            form=p.locator("dialog[open] form")
            form.locator('[name=name]').fill("Integrador prueba")
            form.locator('[name=login]').fill("integrador-test")
            form.locator('[name=password]').fill("test-password-123!")
            form.locator('[name=phone]').fill("8295550101")
            form.locator('[name=email]').fill("integrador@example.com")
            form.locator('[name=city]').fill("Santo Domingo")
            form.locator('[name=specialty]').fill("Domótica")
            form.locator('[name=consent]').check()
            p.get_by_role("button",name="Enviar solicitud profesional").click()
            expect(p.get_by_text("Solicitud recibida. Tu cuenta está pendiente de aprobación",exact=False)).to_be_visible()
            p.get_by_role("button",name="Cerrar perfil",exact=True).click()
            reg=admin.request.get(base+"/api/admin/accounts")
            assert reg.ok,reg.text()
            professional=next(a for a in reg.json() if a["login"]=="integrador-test")
            assert professional["approval"]=="pending" and professional["profile"]["specialty"]=="Domótica"
            assert guest.request.get(base+"/api/admin/accounts").status==401
            # Test-only price; no commercial price is written to seed.json.
            data=admin.request.get(base+"/api/admin").json()
            data["nexora-products-v2"][0]["proPrice"]=1200
            revision=page.evaluate("window.CONTROLIA_SERVER.revision")
            price_save=admin.request.post(base+"/api/publish",headers={"Origin":base,"X-CSRF-Token":csrf},data={"revision":revision,"data":data})
            assert price_save.ok,price_save.text()
            assert "professionalPrice" not in guest.request.get(base+"/api/catalog").json()["nexora-products-v2"][0]
            # Separate context checks approved visibility without modifying guest order tests.
            pro=browser.new_context()
            login=pro.request.post(base+"/api/account/login",headers={"Origin":base},data={"login":"integrador-test","password":"test-password-123!"})
            assert login.ok,login.text()
            assert all("professionalPrice" not in x for x in pro.request.get(base+"/api/catalog").json()["nexora-products-v2"])
            saved=admin.request.post(base+"/api/admin/account",headers={"Origin":base,"X-CSRF-Token":csrf},data={"id":professional["id"],"action":"approved"})
            assert saved.ok,saved.text()
            pro_page=pro.new_page()
            pro_page.goto(base+"/",wait_until="domcontentloaded")
            assert pro_page.evaluate("window.CONTROLIA_SERVER.professional") is True
            catalog=pro.request.get(base+"/api/catalog").json()["nexora-products-v2"]
            assert catalog[0]["professionalPrice"]==1200 and all("proPrice" not in x for x in catalog)
            assert "professionalPrice" not in catalog[1]
            expect(pro_page.locator(".product").first.locator(".pro-price-label")).to_contain_text("Precio Dealer")
            revoked=admin.request.post(base+"/api/admin/account",headers={"Origin":base,"X-CSRF-Token":csrf},data={"id":professional["id"],"action":"rejected"})
            assert revoked.ok and "professionalPrice" not in pro.request.get(base+"/api/catalog").json()["nexora-products-v2"][0]
            pro.close()

            expect(p.get_by_role("button",name="Diseña tu hogar inteligente",exact=True)).to_be_visible()
            p.locator('[data-add="1"]').first.click()
            p.locator("#cartbtn").click()
            expect(p.locator("#cartitems .recommendations")).to_be_visible()
            assert p.evaluate("""() => Array.from(document.querySelectorAll('#cartitems .real-photo-frame')).every(f=>{
                const r=f.getBoundingClientRect();
                return Array.from(f.querySelectorAll('.productphoto,.photo-pending')).filter(e=>!e.hidden).every(e=>{
                    const q=e.getBoundingClientRect();
                    return q.top>=r.top-1&&q.bottom<=r.bottom+1&&q.left>=r.left-1&&q.right<=r.right+1;
                });
            })"""),"Cart images and placeholders must stay in their own frames"
            p.get_by_role("button",name="Guardar carrito",exact=True).click()
            saved_form=p.locator("dialog[open] .retention-form")
            saved_form.get_by_label("Autorizo guardar este carrito durante siete días.").check()
            saved_form.get_by_role("button",name="Guardar mi carrito").click()
            expect(p.locator(".retention-receipt")).to_be_visible()
            p.get_by_role("button",name="Consultar carrito guardado").click()
            expect(p.get_by_role("button",name="Restaurar carrito")).to_be_enabled()
            p.locator("dialog[open]").get_by_role("button",name="Cerrar",exact=True).click()
            assert guest.request.get(base+"/api/admin/cart-reminders").status==401
            assert admin.request.get(base+"/api/admin/cart-reminders").json()==[]

            expect(p.locator("#cartitems .recommendation-card").first).to_contain_text("Interruptor táctil inteligente")
            assert guest.request.get(base+"/api/admin/recommendations").status==401
            p.get_by_role("button",name="Enviar pedido",exact=True).click()
            dialog=p.locator("dialog[open]").filter(has=p.get_by_role("heading",name="Completa tu pedido"))
            expect(dialog.get_by_label("Modalidad de entrega")).to_have_value(re.compile(".+"))
            dialog.get_by_label("Zona de entrega",exact=True).select_option("other")
            dialog.get_by_label("Nombre y apellido",exact=True).fill("Cliente de prueba")
            dialog.get_by_label("Teléfono / WhatsApp",exact=True).fill("8090000000")
            dialog.get_by_label("Dirección de entrega",exact=True).fill("Dirección de prueba")
            dialog.get_by_role("button",name="Enviar pedido",exact=True).click()
            expect(dialog.get_by_text(re.compile("Solicitud recibida: CTL-"))).to_be_visible()
            expect(dialog.locator(".tracking-receipt")).to_be_visible()
            code=dialog.locator(".tracking-receipt p").first.inner_text()
            assert re.fullmatch("[a-f0-9]{32}",code)
            dashboard=admin.request.get(base+"/api/admin/order-dashboard")
            assert dashboard.ok and dashboard.json()["counts"]["Solicitado"]==1
            assert guest.request.get(base+"/api/admin/order-dashboard").status==401
            dialog.get_by_role("button",name="Consultar este pedido").click()
            track=p.locator("dialog[open]").filter(has=p.get_by_role("heading",name="Rastrear mi pedido"))
            expect(track.locator(".tracking-result")).to_contain_text("Solicitado")
            ref=track.locator(".tracking-result h3").inner_text().split(" · ")[0]
            invalid=guest.request.post(base+"/api/order/track",headers={"Origin":base},data={"ref":ref,"code":"0"*32})
            assert invalid.status==404
            ok=guest.request.post(base+"/api/order/track",headers={"Origin":base},data={"ref":ref,"code":code})
            assert ok.ok and "phone" not in ok.json() and "address" not in ok.json()
            pdf=guest.request.post(base+"/api/document/pdf",headers={"Origin":base},data={"kind":"order","ref":ref,"code":code})
            assert pdf.ok and pdf.headers["content-type"]=="application/pdf"
            assert pdf.body().startswith(b"%PDF-1.4") and b"NO ES COMPROBANTE FISCAL" in pdf.body()
            denied=guest.request.post(base+"/api/document/pdf",headers={"Origin":base},data={"kind":"order","ref":ref,"code":"0"*32})
            assert denied.status==404
            assert guest.request.get(base+"/api/admin/document-config").status==401
            with p.expect_download() as dl:
                track.get_by_role("button",name="Descargar documento PDF",exact=True).click()
            assert dl.value.suggested_filename==ref+".pdf"
            # Buyer review is unavailable before delivery and payment.
            denied_review=guest.request.post(base+"/api/reviews/eligible",headers={"Origin":base},data={"ref":ref,"code":"0"*32})
            assert denied_review.status==404
            eligible=guest.request.post(base+"/api/reviews/eligible",headers={"Origin":base},data={"ref":ref,"code":code})
            assert eligible.ok and eligible.json()==[]
            order=next(o for o in admin.request.get(base+"/api/admin/orders").json() if o["ref"]==ref)
            for status in ["Confirmado","En preparación","Enviado","Entregado"]:
                if status=="Enviado":
                    assigned=admin.request.post(base+"/api/admin/order",headers={"Origin":base,"X-CSRF-Token":csrf},data={"ref":ref,"action":"assign","courier":"Mensajero prueba"})
                    assert assigned.ok,assigned.text()
                changed=admin.request.post(base+"/api/admin/order",headers={"Origin":base,"X-CSRF-Token":csrf},data={"ref":ref,"status":status,**({"received":order["total"]} if status=="Entregado" else {"shipping":0} if status=="Confirmado" else {})})
                assert changed.ok,changed.text()
            # Refresh tracking to observe paid status and submit a verified review.
            track.get_by_role("button",name="Consultar estado",exact=True).click()
            expect(track.get_by_role("button",name="Valorar compra",exact=True)).to_be_visible()
            track.get_by_role("button",name="Valorar compra",exact=True).click()
            rv=p.locator("dialog[open]").filter(has=p.get_by_role("heading",name="Valorar compra"))
            rv.get_by_label("Alias público",exact=False).fill("Cliente prueba")
            rv.get_by_label("Tu opinión",exact=True).fill("Buen producto. Entrega correcta.")
            rv.get_by_label("Valoración",exact=True).select_option("4")
            rv.get_by_label("Autorizo publicar mi alias y opinión").check()
            rv.get_by_role("button",name="Enviar opinión",exact=True).click()
            expect(rv.get_by_text("Gracias. Tu opinión está pendiente de revisión.",exact=True)).to_be_visible()
            assert guest.request.get(base+"/api/reviews?id=1").json()["count"]==0
            rr=admin.request.get(base+"/api/admin/reviews").json()[0]
            moderation=admin.request.post(base+"/api/admin/reviews",headers={"Origin":base,"X-CSRF-Token":csrf},data={"id":rr["id"],"revision":rr["revision"],"status":"published","comment":rr["comment"],"reply":"Gracias por tu compra","reason":""})
            assert moderation.ok,moderation.text()
            public=guest.request.get(base+"/api/reviews?id=1").json()
            assert public["count"]==1 and public["average"]==4
            assert guest.request.get(base+"/api/admin/reviews").status==401
            rv.get_by_role("button",name="Cerrar",exact=True).click()
            track.get_by_role("button",name="Cerrar",exact=True).click()
            if p.locator("#drawer").evaluate("(e)=>e.classList.contains('show')"):
                p.locator("#closecart").click()
            expect(p.locator("#overlay")).not_to_have_class(re.compile(r"\bshow\b"))
            p.locator('[data-detail="1"]').first.click()
            expect(p.locator(".review-section")).to_contain_text("Buen producto. Entrega correcta.")
            expect(p.locator(".review-section")).to_contain_text("Compra verificada")
            p.locator("#closemodal").click()



            assert not errors,errors
            mobile=browser.new_context(viewport={"width":390,"height":844},is_mobile=True,has_touch=True)
            m=mobile.new_page();errors=[];m.on("pageerror",lambda error:errors.append(str(error)))
            m.goto(base+"/")
            expect(m.locator("#codheadline")).to_be_visible()
            expect(m.locator("#cartbtn")).to_be_visible()
            expect(m.locator(".wa-float")).to_be_visible()
            expect(m.locator("#codHeaderBadge")).to_be_visible()
            expect(m.locator(".language-trigger")).to_be_visible()
            expect(m.locator(".language-abbreviation")).to_be_hidden()
            expect(m.locator("html")).to_have_attribute("lang","es")
            m.locator(".language-trigger").click()
            expect(m.locator(".language-options")).to_be_visible()
            m.keyboard.press("Escape")
            badge=m.locator("#codHeaderBadge")
            expect(badge).to_contain_text("Sin pago anticipado")
            assert badge.evaluate("(e)=>getComputedStyle(e).backgroundImage.includes('linear-gradient')")
            assert badge.evaluate("(e)=>e.getBoundingClientRect().right<=window.innerWidth")
            m.emulate_media(reduced_motion="reduce")
            assert badge.evaluate("(e)=>getComputedStyle(e).animationName")=="none"

            assert m.locator(".wa-float").evaluate("(e)=>getComputedStyle(e).position")== "fixed"
            assert not errors,errors
            e=browser.new_context(viewport={"width":1440,"height":900})
            ep=e.new_page();en_errors=[];ep.on("pageerror",lambda error:en_errors.append(str(error)))
            ep.goto(base+"/?lang=en")
            expect(ep.locator("html")).to_have_attribute("lang","en")
            expect(ep.locator("#ofertas-destacadas h2")).to_have_text("Featured deals")

            expect(ep.locator("#codHeaderBadge")).to_contain_text("PAY ON DELIVERY")
            expect(ep.locator("#codHeaderBadge")).to_contain_text("No upfront payment")

            expect(ep.locator("#search")).to_have_attribute("placeholder","Search products, brands and technology…")
            expect(ep.locator("#nav [data-cat='Domótica']").first).to_contain_text("Smart home")
            expect(ep.locator(".store-footer-extra address")).to_contain_text("Plaza 2B")
            expect(ep.locator(".store-footer-extra .support-link")).to_have_attribute("href",re.compile(r"^https://wa\.me/18297584030\?text="))
            ep.locator(".store-footer-extra").get_by_role("button",name="Privacy policy",exact=True).click()
            expect(ep.locator(".store-policy-dialog")).to_be_visible()
            ep.locator(".store-policy-dialog").get_by_role("button",name="Close",exact=True).click()
            language=ep.locator(".controlia-language")
            expect(language.locator(".language-trigger")).to_have_attribute("aria-expanded","false")
            expect(language.locator(".language-abbreviation")).to_have_text("EN")
            language.locator(".language-trigger").click()
            expect(language.get_by_role("button",name="English",exact=True)).to_have_attribute("aria-current","true")
            ep.keyboard.press("Escape")
            expect(language.locator(".language-options")).to_be_hidden()
            language.locator(".language-trigger").click()
            language.get_by_role("button",name="Español",exact=True).click()
            expect(ep.locator("html")).to_have_attribute("lang","es")
            expect(ep.locator(".language-abbreviation")).to_have_text("ES")
            ep.goto(base+"/")
            expect(ep.locator("html")).to_have_attribute("lang","es")
            expect(ep.locator(".store-footer-extra").get_by_role("button",name="Política de cookies")).to_be_visible()
            assert not en_errors,en_errors
            e.close()
            mc=admin.request.get(base+"/api/admin/marketing").json()["config"]
            assert guest.request.get(base+"/api/admin/marketing").status==401
            assert guest.request.get(base+"/api/admin/readiness").status==401
            mc["data"]["internal"]=True
            assert admin.request.post(base+"/api/admin/marketing",headers={"Origin":base,"X-CSRF-Token":csrf},data=mc).ok
            mcx=browser.new_context()
            mp=mcx.new_page();mp.goto(base+"/")
            expect(mp.locator(".marketing-preferences")).to_be_visible()
            mp.get_by_role("button",name="Solo esenciales",exact=True).click()
            expect(mp.locator(".marketing-preferences")).to_be_hidden()
            assert admin.request.get(base+"/api/admin/marketing").json()["report"]["counts"]["page_view"]==0
            mp.get_by_role("button",name="Preferencias de cookies",exact=True).click()
            with mp.expect_response(lambda r: r.url.endswith("/api/marketing/event")) as measurement:
                mp.get_by_role("button",name="Aceptar medición",exact=True).click()
            assert measurement.value.ok
            assert admin.request.get(base+"/api/admin/marketing").json()["report"]["counts"]["page_view"]==1
            mcx.close()
            # Add variants through the administrative editor; only real combinations appear.
            page.reload()
            page.get_by_role("button",name="Variantes de productos",exact=True).click()
            vd=page.locator("dialog[open]").filter(has=page.get_by_role("heading",name="Variantes de productos"))
            vd.get_by_label("Producto o familia").select_option("p:2")
            for buttons,color,sku,price in [("1","Blanco","VAR-W1","1500"),("2","Blanco","VAR-W2","1800"),("2","Dorado","VAR-G2","2200")]:
                vd.get_by_role("button",name="Añadir combinación",exact=True).click()
                row=vd.locator(".variant-entry").last
                row.get_by_label("Botones",exact=True).select_option(buttons)
                row.get_by_label("Color",exact=True).select_option(color)
                row.get_by_label("SKU",exact=True).fill(sku)
                row.get_by_label("Precio RD$",exact=True).fill(price)
                row.get_by_label("Existencias",exact=True).fill("5")
                row.get_by_label("Costo RD$",exact=True).fill("1000")
            vd.get_by_role("button",name="Guardar variantes en borrador").click()
            expect(vd.get_by_text("Variantes guardadas en borrador.",exact=False)).to_be_visible()
            vd.get_by_role("button",name="Cerrar",exact=True).click()
            page.locator("#publishbtn").click()
            expect(page.locator("#publishstatus")).to_contain_text("Publicado")
            vx=browser.new_context(viewport={"width":390,"height":844})
            vp=vx.new_page();vp.goto(base+"/")
            cards=vp.locator("#products .product").filter(has=vp.get_by_role("button",name="Interruptor táctil inteligente",exact=True))
            expect(cards).to_have_count(1)
            cards.get_by_role("button",name="Interruptor táctil inteligente",exact=True).click()
            selectors=vp.locator("#modalcontent .card-variants")
            def choice(key,value):
                return selectors.locator(f'button[data-variant-key="{key}"][data-choice-value="{value}"]')
            def select_gold():
                choice("Botones","2").click()
                choice("Color","Dorado").click()
                expect(choice("Color","Dorado")).to_have_attribute("aria-pressed","true")
            expect(selectors.locator('button[data-variant-key="Botones"]')).to_have_count(2)
            choice("Botones","1").click()
            expect(selectors.locator('button[data-variant-key="Color"]')).to_have_count(1)
            expect(choice("Color","Dorado")).to_have_count(0)
            choice("Botones","2").click()
            expect(selectors.locator('button[data-variant-key="Color"]')).to_have_count(2)
            select_gold()
            expect(choice("Botones","2")).to_have_attribute("aria-pressed","true")
            expect(vp.locator("#modalcontent .detailgrid > div:nth-child(2) > .price")).to_contain_text("2,200")
            close=vp.locator("#closemodal")
            before=close.bounding_box()
            vp.locator("#modalcontent").evaluate("(e)=>e.scrollTop=e.scrollHeight")
            assert vp.locator("#modalcontent").evaluate("(e)=>e.scrollTop")>0
            after=close.bounding_box()
            assert abs(before["y"]-after["y"])<1
            expect(close).to_be_in_viewport()
            close.click()
            expect(vp.locator("#modal")).not_to_be_visible()
            cards.get_by_role("button",name="Interruptor táctil inteligente",exact=True).click()
            vp.keyboard.press("Escape")
            expect(vp.locator("#modal")).not_to_be_visible()
            cards.get_by_role("button",name="Interruptor táctil inteligente",exact=True).click()
            vp.mouse.click(2,2)
            expect(vp.locator("#modal")).not_to_be_visible()
            cards.get_by_role("button",name="Interruptor táctil inteligente",exact=True).click()
            select_gold()

            qty=vp.locator("#detail-unit-qty")
            form=vp.locator(".detail-quantity")
            expect(qty).to_have_value("1")
            expect(qty).to_have_attribute("max","5")
            form.get_by_role("button",name="Aumentar cantidad",exact=True).click()
            expect(qty).to_have_value("2")
            expect(form.locator(".quantity-subtotal")).to_contain_text("4,400")
            qty.fill("3")
            expect(form.locator(".quantity-subtotal")).to_contain_text("6,600")
            qty.fill("6")
            expect(form.get_by_role("button",name="Agregar al carrito",exact=True)).to_be_disabled()
            qty.fill("3")
            form.get_by_role("button",name="Agregar al carrito",exact=True).click()
            expect(qty).to_have_attribute("max","2")
            expect(vp.locator("#cartcount")).to_have_text("3")
            choice("Color","Blanco").click()
            expect(qty).to_have_value("1")
            expect(qty).to_have_attribute("max","5")
            vp.locator("#closemodal").click()
            vp.locator("#cartbtn").click()
            expect(vp.locator("#cartitems")).to_contain_text("2 · Dorado")
            expect(vp.locator("#cartitems .qty span").first).to_have_text("3")
            expect(vp.locator("#total")).to_contain_text("6,600")
            vp.locator("#closecart").click()
            cards.locator(".heart").click()
            expect(cards.locator(".heart")).to_have_class(re.compile(r"\bon\b"))
            vp.locator("#favbtn").click()
            expect(cards).to_have_count(1)
            vp.reload()
            expect(cards.locator(".heart")).to_have_class(re.compile(r"\bon\b"))
            cards.locator(".compare-toggle").click()
            expect(cards.locator(".compare-toggle")).to_have_attribute("aria-pressed","true")
            vp.locator("#compareopen").click()
            expect(vp.locator("#comparecontent")).to_contain_text("3 combinaciones")
            expect(vp.locator("#comparecontent")).to_contain_text("Desde RD$ 1,500")
            vp.locator("#comparecontent").get_by_role("button",name="Elegir variante",exact=True).click()
            expect(selectors).to_be_visible()
            vp.locator("#closemodal").click()
            cards.locator(".heart").click()
            expect(cards.locator(".heart")).not_to_have_class(re.compile(r"\bon\b"))
            vx.close()
            # V34/V35 regression: independent guest session, no real orders or personal data.
            planner_context=browser.new_context(viewport={"width":1440,"height":1000})
            pp=planner_context.new_page();planner_errors=[]
            pp.on("pageerror",lambda error:planner_errors.append(str(error)))
            pp.goto(base+"/",wait_until="domcontentloaded")
            pp.locator("#a34nav").click()
            advisor=pp.locator("#advisor34")
            expect(advisor).to_be_visible()
            advisor.get_by_role("button",name=re.compile("Domótica inteligente")).click()
            expect(advisor.get_by_role("heading",name="Domótica · define tu sistema")).to_be_visible()
            advisor.get_by_role("button",name="← Inicio del asesor",exact=True).click()
            advisor.get_by_role("button",name=re.compile("Sistemas de audio")).click()
            advisor.get_by_role("button",name=re.compile("Audio para televisión")).click()
            advisor.get_by_role("button",name="Continuar con barra de sonido").click()
            advisor.get_by_role("button",name=re.compile("Sí, agregar subwoofer")).click()
            advisor.get_by_role("button",name=re.compile("No, por ahora")).click()
            expect(advisor).to_contain_text("Subwoofer: Sí")
            advisor.get_by_role("button",name="Cerrar ×").click()
            pp.locator("#planner35nav").click()
            planner=pp.locator("#planner35")
            expect(planner).to_be_visible()
            # Real image decode and pointer interactions; image generated locally.
            import base64
            png=base64.b64decode(pp.evaluate("""() => {
                const c=document.createElement('canvas');c.width=800;c.height=500;
                const x=c.getContext('2d');x.fillStyle='white';x.fillRect(0,0,800,500);
                x.strokeRect(20,20,760,460);return c.toDataURL('image/png').split(',')[1];
            }"""))
            upload=planner.locator("input[type=file]")
            upload.set_input_files({"name":"invalid.png","mimeType":"image/png","buffer":b"not an image"})
            expect(planner.locator(".p35status")).to_contain_text("Formato inválido")
            upload.set_input_files({"name":"plano.png","mimeType":"image/png","buffer":png})
            surface=planner.locator(".p35stage svg")
            expect(surface).to_be_visible()
            expect(planner.locator(".p35symbol")).to_have_count(10)
            assert not planner.locator(".p35advanced").first.evaluate("(e)=>e.open")
            planner.get_by_role("button",name="SM Sensor de movimiento",exact=True).click()
            surface.click(position={"x":100,"y":100})
            surface.click(position={"x":220,"y":140})
            expect(surface.locator("[data-device]")).to_have_count(2)
            planner.get_by_role("button",name="Ver presupuesto",exact=True).click()
            expect(planner.locator(".p35bom")).to_be_visible()
            estimate=planner.locator(".p35bom")
            expect(estimate).to_contain_text("2 dispositivos")
            transfer=estimate.get_by_role("button",name="Agregar presupuesto al carrito")
            expect(transfer).to_be_disabled()
            estimate.get_by_role("button",name="Elegir producto",exact=True).click()
            estimate.get_by_label("Seleccionar referencia",exact=True).select_option("6")
            estimate.get_by_role("button",name="Asignar a todos",exact=True).click()
            expect(estimate).to_contain_text("2,990")
            expect(transfer).to_be_enabled()
            pp.once("dialog",lambda dialog:dialog.dismiss())
            transfer.click()
            expect(planner).to_be_visible()
            expect(pp.locator("#cartcount")).to_have_text("0")
            pp.once("dialog",lambda dialog:dialog.accept())
            transfer.click()
            expect(planner).not_to_be_visible()
            expect(pp.locator("#cartcount")).to_have_text("2")
            expect(pp.locator("#cartitems")).to_contain_text("Sensor de movimiento")
            expect(pp.locator("#total")).to_contain_text("2,990")
            pp.locator("#closecart").click()
            pp.locator("#planner35nav").click()
            upload.set_input_files({"name":"plano.png","mimeType":"image/png","buffer":png})
            expect(surface).to_be_visible()
            expect(surface.locator("[data-device]")).to_have_count(0)
            planner.get_by_role("button",name="+ Nuevo símbolo",exact=True).click()
            planner.get_by_label("Código del símbolo").fill("S1")
            planner.get_by_label("Nombre del símbolo").fill("Duplicado")
            planner.get_by_role("button",name="Agregar símbolo",exact=True).click()
            expect(planner.locator(".p35status")).to_contain_text("código único")
            planner.get_by_label("Código del símbolo").fill("S4")
            planner.get_by_label("Nombre del símbolo").fill("Interruptor cuádruple")
            planner.get_by_role("button",name="Agregar símbolo",exact=True).click()
            expect(planner.get_by_role("button",name="S4 Interruptor cuádruple",exact=True)).to_be_visible()
            pp.reload()
            pp.locator("#planner35nav").click()
            upload.set_input_files({"name":"plano.png","mimeType":"image/png","buffer":png})
            expect(planner.get_by_role("button",name="S4 Interruptor cuádruple",exact=True)).to_be_visible()
            # Check the exact switch variants published above, not merely their family.
            pp.evaluate("""() => {
                const p=window.CONTROLIA_PLANNER_V35;
                if(!p.plannerProductMatches('s2',{variant_type:'switch',variant_options:{Botones:'2'}}))
                    throw Error('S2 rejected its matching variant');
                if(p.plannerProductMatches('s1',{variant_type:'switch',variant_options:{Botones:'2'}}))
                    throw Error('S1 accepted an S2 variant');
            }""")
            planner.get_by_role("button",name="S2 Interruptor doble",exact=True).click()
            planner.locator("summary").filter(has_text="Asignar producto al colocar").click()
            variant_picker=planner.get_by_label("Referencia de catálogo opcional",exact=True)
            expect(variant_picker.locator("option").filter(has_text="VAR-W2")).to_have_count(1)
            expect(variant_picker.locator("option").filter(has_text="VAR-G2")).to_have_count(1)
            expect(variant_picker.locator("option").filter(has_text="VAR-W1")).to_have_count(0)
            variant_picker.select_option(label=variant_picker.locator("option").filter(has_text="VAR-W2").inner_text())
            surface.click(position={"x":100,"y":100})
            planner.get_by_role("button",name="Ver presupuesto",exact=True).click()
            expect(estimate).to_contain_text("1,800")
            extras=estimate.locator(".p35accessories")
            extras.locator("summary").click()
            extras.get_by_label("Producto accesorio",exact=True).select_option("1")
            extras.get_by_label("Cantidad del accesorio",exact=True).fill("2")
            extras.get_by_role("button",name="Agregar",exact=True).click()
            assert extras.evaluate("(e)=>e.open")
            expect(extras).to_contain_text("2 × Módulo relé inteligente")
            extras.get_by_role("button",name="Quitar",exact=True).click()
            assert extras.evaluate("(e)=>e.open")
            expect(extras).not_to_contain_text("2 × Módulo relé inteligente")
            assert not planner_errors,planner_errors
            planner_context.close()

            # Mobile planner: touch-sized viewport, no production changes.
            phone=browser.new_context(viewport={"width":390,"height":844},is_mobile=True,has_touch=True)
            pm=phone.new_page();phone_errors=[];pm.on("pageerror",lambda error:phone_errors.append(str(error)))
            pm.goto(base+"/")
            pm.locator("#planner35nav").click()
            mp35=pm.locator("#planner35")
            mp35.locator("input[type=file]").set_input_files({"name":"plano.png","mimeType":"image/png","buffer":png})
            mobile_surface=mp35.locator(".p35stage svg")
            expect(mobile_surface).to_be_visible()
            mp35.get_by_role("button",name="S1 Interruptor sencillo",exact=True).tap()
            mobile_surface.tap()
            expect(mobile_surface.locator("[data-device]")).to_have_count(1)
            mp35.get_by_role("button",name="Ver presupuesto",exact=True).tap()
            mbom=mp35.locator(".p35bom")
            expect(mbom).to_contain_text("1 dispositivos")
            mbom.get_by_role("button",name="Elegir producto",exact=True).tap()
            mobile_picker=mbom.get_by_label("Seleccionar referencia",exact=True)
            expect(mobile_picker.locator("option").filter(has_text="VAR-W1")).to_have_count(1)
            expect(mobile_picker.locator("option").filter(has_text="VAR-W2")).to_have_count(0)
            assert mp35.evaluate("(e)=>e.getBoundingClientRect().width<=innerWidth")
            assert mp35.locator(".p35body").evaluate("(e)=>e.scrollWidth<=e.clientWidth+2")
            assert not phone_errors,phone_errors
            phone.close()
            # Visual audit: use fresh guest contexts and test-only catalog data.
            screenshots=ROOT/"audit-screenshots"
            screenshots.mkdir(exist_ok=True)
            for width,height in [(320,740),(390,844),(768,1024),(1440,900)]:
                ctx=browser.new_context(viewport={"width":width,"height":height},has_touch=width<=768,reduced_motion="reduce")
                ap=ctx.new_page();audit_errors=[];ap.on("pageerror",lambda error:audit_errors.append(str(error)))
                ap.goto(base+"/",wait_until="domcontentloaded")
                expect(ap.locator("#search")).to_be_visible()
                expect(ap.locator("#cartbtn")).to_be_visible()
                expect(ap.locator("#products .product").first).to_be_attached()
                # Simulate extreme image aspect ratios without depending on an external CDN.
                ap.evaluate("""() => {
                    const imgs=[...document.querySelectorAll('#products .product-art .real-photo-frame')].slice(0,2);
                    imgs.forEach((frame,i)=>{
                        frame.replaceChildren();
                        const im=document.createElement('img');im.className='productphoto';
                        im.src='data:image/svg+xml,'+encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" width="'+(i?2000:100)+'" height="'+(i?100:2000)+'"><rect width="100%" height="100%" fill="steelblue"/></svg>');
                        frame.append(im);
                    });
                }""")
                ap.wait_for_function("Array.from(document.querySelectorAll('#products .productphoto')).slice(0,2).every(i=>i.complete&&i.naturalWidth>0)")
                assert ap.evaluate("""() => Array.from(document.querySelectorAll('#products .product')).every(card=>{
                    const art=card.querySelector('.product-art').getBoundingClientRect(),info=card.querySelector('.productinfo').getBoundingClientRect();
                    const im=card.querySelector('.productphoto');
                    if(art.bottom>info.top+1)return false;
                    if(!im||im.hidden)return true;
                    const r=im.getBoundingClientRect();return r.bottom<=art.bottom+1&&r.top>=art.top-1&&r.left>=art.left-1&&r.right<=art.right+1;
                })"""),f"Product image overlaps text at {width}px"
                if width<=720:
                    assert ap.evaluate("""() => document.querySelector('.heroart').getBoundingClientRect().bottom<=document.querySelector('.herotext').getBoundingClientRect().top+1"""),f"Hero image overlaps text at {width}px"

                overflow=ap.evaluate("""() => {
                    if(document.documentElement.scrollWidth<=innerWidth+2)return [];
                    return [...document.querySelectorAll('body *')].filter(e=>{
                        const r=e.getBoundingClientRect();return r.width>0&&r.right>innerWidth+2&&
                        !e.closest('.drawer,.nav .dropdown,[hidden]')&&getComputedStyle(e).position!=='fixed';
                    }).slice(0,20).map(e=>({tag:e.tagName,id:e.id,cls:String(e.className),right:Math.round(e.getBoundingClientRect().right)}));
                }""")
                ap.screenshot(path=str(screenshots/f"{width}-01-inicio.png"),animations="disabled")
                assert ap.evaluate("document.documentElement.scrollWidth<=innerWidth+2"),f"Page horizontal overflow at {width}: {overflow}"
                product=ap.locator("#products [data-detail='1']").first
                product.scroll_into_view_if_needed()
                ap.screenshot(path=str(screenshots/f"{width}-02-catalogo.png"),animations="disabled")
                product.click()
                expect(ap.locator("#modal")).to_be_visible()
                expect(ap.locator("#closemodal")).to_be_in_viewport()
                expect(ap.locator(".detail-quantity")).to_be_visible()
                # A long specification must not move the photo down the detail panel.
                assert ap.evaluate("""() => {
                    const grid=document.querySelector('#modalcontent .detailgrid'), art=grid.querySelector('.detailart');
                    const a=art.getBoundingClientRect(), g=grid.getBoundingClientRect();
                    const text=grid.children[1].getBoundingClientRect();
                    return Math.abs(a.top-g.top)<=2 && (innerWidth<=720 ? a.bottom<=text.top+1 : Math.abs(a.top-text.top)<=2);
                }"""),f"Product detail image not aligned at top at {width}px"

                ap.screenshot(path=str(screenshots/f"{width}-03-producto.png"),animations="disabled")
                ap.locator(".detail-quantity").get_by_role("button",name="Agregar al carrito",exact=True).click()
                ap.locator("#closemodal").click()
                ap.locator("#cartbtn").click()
                expect(ap.locator("#cartcount")).to_have_text("1")
                expect(ap.locator("#closecart")).to_be_in_viewport()
                expect(ap.locator("#checkout")).to_be_visible()
                ap.screenshot(path=str(screenshots/f"{width}-04-carrito.png"),animations="disabled")
                ap.locator("#closecart").click()
                ap.locator("#a34nav").click()
                expect(ap.locator("#advisor34")).to_be_visible()
                ap.screenshot(path=str(screenshots/f"{width}-05-asesor.png"),animations="disabled")
                ap.locator("#advisor34").get_by_role("button",name="Cerrar ×").click()
                ap.locator("#planner35nav").click()
                visual=ap.locator("#planner35")
                visual.locator("input[type=file]").set_input_files({"name":"plano.png","mimeType":"image/png","buffer":png})
                layer=visual.locator(".p35stage svg")
                expect(layer).to_be_visible()
                visual.get_by_role("button",name="S1 Interruptor sencillo",exact=True).click()
                layer.click()
                expect(layer.locator("[data-device]")).to_have_count(1)
                layer.scroll_into_view_if_needed()
                ap.screenshot(path=str(screenshots/f"{width}-06-plano.png"),animations="disabled")
                visual.get_by_role("button",name="Ver presupuesto",exact=True).click()
                expect(visual.locator(".p35bom")).to_contain_text("1 dispositivos")
                assert visual.locator(".p35body").evaluate("(e)=>e.scrollWidth<=e.clientWidth+2"),f"Planner horizontal overflow at {width}"
                ap.screenshot(path=str(screenshots/f"{width}-07-presupuesto.png"),animations="disabled")
                assert not audit_errors,audit_errors
                ctx.close()
            browser.close()
            print("PASS: navegador escritorio/móvil, administración y pedido contra entrega")
    finally:
        proc.terminate();proc.wait()
