"""Pruebas de la tienda estática con catálogo real, sin contactos externos."""
from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parent

def run():
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=str(ROOT / "docs")))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            for width,height in [(1440,900),(1024,768),(768,1024),(390,844)]:
                context = browser.new_context(viewport={"width":width,"height":height}, locale="es-DO", reduced_motion="reduce")
                context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(base + "/") else route.abort())
                page = context.new_page()
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto(base + "/", wait_until="domcontentloaded")
                expect(page.locator("#codheadline")).to_be_visible()
                expect(page.locator("#cartbtn")).to_be_visible()
                search = page.locator("#search")
                search.fill("SHD-SH-001")
                card = page.locator(".product").filter(has=page.locator('[data-add="10001"]'))
                expect(card).to_have_count(1)
                expect(card.locator(".productphoto")).to_be_attached()
                card.locator(".product-art").scroll_into_view_if_needed()
                expect(card.locator(".productphoto")).to_be_visible()
                page.wait_for_function("(selector) => document.querySelector(selector)?.naturalWidth > 0", arg='[data-detail="10001"] img')
                card.locator('[data-card-step="1"]').click()
                expect(card.locator("input[type=number]")).to_have_value("2")
                card.locator('[data-add="10001"]').click()
                expect(page.locator("#cartcount")).to_have_text("2")
                page.locator("#cartbtn").click()
                expect(page.locator("#drawer")).to_have_class(__import__("re").compile("show"))
                expect(page.locator("#cartitems .qty span")).to_have_text("2")
                page.locator('#cartitems [data-delta="-1"]').click()
                expect(page.locator("#cartcount")).to_have_text("1")
                expect(page.locator("#checkout")).to_be_enabled()
                page.locator("#checkout").click()
                expect(page.locator("#orderbox")).to_be_visible()
                page.locator("#closecart").click()
                card.locator(".product-art").click()
                expect(page.locator("#modalcontent")).to_contain_text("Shelly 1 Gen4")
                expect(page.locator("#detail-unit-qty")).to_have_value("1")
                page.locator("#closemodal").click()
                if width == 1440:
                    search.fill("MOES-SH0061")
                    family = page.locator(".product").filter(has=page.locator('[data-card-choice="30001"]'))
                    expect(family).to_have_count(1)
                    expect(family.locator('[data-variant-key="Botones"][data-choice-value="2"]')).to_be_visible()
                    family.locator('[data-variant-key="Botones"][data-choice-value="2"]').click()
                    expect(page.locator('.product [data-variant-key="Botones"][data-choice-value="2"][aria-pressed="true"]')).to_be_visible()
                page.reload(wait_until="domcontentloaded")
                expect(page.locator("#cartcount")).to_have_text("1")
                page.locator("#cartbtn").click()
                page.locator('#cartitems [data-remove="10001"]').click()
                expect(page.locator("#cartcount")).to_have_text("0")
                expect(page.locator("#checkout")).to_be_disabled()
                page.locator("#closecart").click()
                assert not errors, (width,errors)
                print(f"PASS: demo {width}x{height}, búsqueda, imágenes, cantidades, detalle y carrito")
                context.close()
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)

if __name__ == "__main__":
    run()
