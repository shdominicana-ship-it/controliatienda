"""Regresión del panel demo. Datos ficticios en navegador aislado."""
import json
import tempfile
from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parent

def run():
    server = ThreadingHTTPServer(("127.0.0.1",0), partial(SimpleHTTPRequestHandler,directory=str(ROOT/"docs")))
    thread = Thread(target=server.serve_forever,daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        with sync_playwright() as pw, tempfile.TemporaryDirectory() as td:
            browser = pw.chromium.launch()
            context = browser.new_context(viewport={"width":1440,"height":900},locale="es-DO",accept_downloads=True)
            context.route("**/*",lambda r:r.continue_() if r.request.url.startswith(base+"/") else r.abort())
            page = context.new_page()
            errors = []
            page.on("pageerror",lambda e:errors.append(str(e)))
            page.goto(base+"/",wait_until="domcontentloaded")
            def products():
                return page.evaluate("JSON.parse(localStorage.getItem('nexora-products-v2'))")
            def product(pid):
                return next(p for p in products() if p["id"]==pid)
            def open_products():
                page.locator("#adminlink").click()
                page.locator('[data-v7nav="products"]').click()
                expect(page.locator("#adsearch")).to_be_visible()
            def edit(pid, sku):
                page.locator("#adsearch").fill(sku)
                expect(page.locator(f'[data-edit="{pid}"]')).to_be_visible()
                page.locator(f'[data-edit="{pid}"]').click()
                expect(page.locator("#adeditor")).to_be_visible()
            open_products()
            for pid,sku in [(30021,"MOES-SH0173"),(30097,"MOES-SH0400"),(30101,"MOES-SH0404"),(30060,"MOES-SH0105")]:
                before=product(pid)
                edit(pid,sku)
                form=page.locator("#adform")
                expect(form.locator('[name="hub"]')).to_have_value(before.get("hub",""))
                for field in ("protocols","platforms"):
                    selected=form.locator(f'[name="{field}"]').evaluate("(el)=>Array.from(el.selectedOptions,x=>x.value)")
                    assert set(selected)==set(x.strip() for x in before.get(field,"").split(",") if x.strip()),(sku,field,selected,before[field])
                form.get_by_role("button",name="Guardar producto",exact=True).click()
                expect(page.locator("#adeditor")).to_be_hidden()
                after=product(pid)
                for field in ("price","stock","image","hub","sku","id","variant_group","variant_options"):
                    assert before.get(field)==after.get(field),(sku,field)
                for field in ("protocols","platforms"):
                    assert set(before.get(field,"").split(", "))==set(after.get(field,"").split(", ")),(sku,field)
            edit(30021,"MOES-SH0173")
            page.locator('#adform [name="price"]').fill("1500")
            page.locator('#adform [name="proPrice"]').fill("1000")
            page.locator("#adform").get_by_role("button",name="Guardar producto",exact=True).click()
            expect(page.locator("#adeditor")).to_be_hidden()
            assert product(30021)["price"]==1500 and product(30021)["proPrice"]==1000
            page.locator('[data-soldout="30021"]').click()
            expect(page.locator('[data-restock="30021"]')).to_be_visible()
            assert product(30021)["stock"]==0
            page.locator("#adclose").click()
            page.locator("#search").fill("MOES-SH0173")
            expect(page.locator('[data-add="30021"]')).to_be_disabled()
            page.reload(wait_until="domcontentloaded")
            assert product(30021)["stock"]==0 and product(30021)["proPrice"]==1000
            open_products()
            page.locator("#adsearch").fill("MOES-SH0173")
            page.locator('[data-restock="30021"]').click()
            page.locator('#adform [name="stock"]').fill("1")
            page.locator("#adform").get_by_role("button",name="Guardar producto",exact=True).click()
            expect(page.locator('[data-soldout="30021"]')).to_be_visible()
            page.locator('[data-v7nav="backup"]').click()
            with page.expect_download() as info:
                page.locator("#adexport").click()
            backup=Path(td)/"backup.json"
            info.value.save_as(backup)
            data=json.loads(backup.read_text(encoding="utf-8"))
            assert len(data["products"])>=272
            assert next(p for p in data["products"] if p["id"]==30021)["proPrice"]==1000
            # Invalid imports must leave the catalog untouched.
            previous=products()
            page.locator("#adfile").set_input_files({"name":"invalid.json","mimeType":"application/json","buffer":b"{}"})
            expect(page.locator("#admsg")).to_have_text("Archivo inválido. No se modificó el catálogo.")
            assert previous==products()
            assert not errors, errors
            print("PASS: edición, fichas, precio dealer local, agotado, reposición, recarga y respaldo")
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)

if __name__=="__main__":
    run()
