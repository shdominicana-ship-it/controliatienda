"""V29B. Commercial PDFs, not tax invoices. Standard library only."""
import json,re,time,textwrap
from datetime import datetime,timezone,timedelta
from decimal import Decimal
import site_v15 as site

DEFAULT={"legal_name":"","tax_id":"","address":site.ADDRESS,"phone":"829-758-4030","tax_note":"Importes comerciales registrados; impuestos no desglosados."}
def init(c):
    c.execute("CREATE TABLE IF NOT EXISTS document_config(id INTEGER PRIMARY KEY CHECK(id=1),revision INTEGER NOT NULL,data TEXT NOT NULL)")
    c.execute("INSERT OR IGNORE INTO document_config VALUES(1,0,?)",(json.dumps(DEFAULT,ensure_ascii=False),))
def read(c):
    rev,raw=c.execute("SELECT revision,data FROM document_config WHERE id=1").fetchone()
    return {"revision":rev,"data":json.loads(raw)}
def save(c,x):
    if type(x.get("revision")) is not int or x["revision"]<0:raise ValueError("Revisión inválida.")
    d=x.get("data")
    if not isinstance(d,dict) or set(d)!=set(DEFAULT):raise ValueError("Configuración inválida.")
    clean={k:site.text(d[k],500 if k=="tax_note" else 300) for k in DEFAULT}
    if clean["tax_id"] and not re.fullmatch(r"\d{9}|\d{11}",clean["tax_id"]):raise ValueError("Identificación fiscal: introduce 9 u 11 dígitos, sin guiones.")
    if clean["tax_id"] and not clean["legal_name"]:raise ValueError("Indica la razón social registrada.")
    cur=c.execute("UPDATE document_config SET revision=revision+1,data=? WHERE id=1 AND revision=?",(json.dumps(clean,ensure_ascii=False),x["revision"]))
    return read(c) if cur.rowcount else None
def issuer(c):
    return read(c)["data"]
def date(ts):
    return datetime.fromtimestamp(ts,timezone(timedelta(hours=-4))).strftime("%d/%m/%Y %H:%M")
def money(n):
    return "RD$ "+format(Decimal(n)/100,",.2f")
def literal(s):
    # PDF WinAnsiEncoding; replace unsupported glyphs and remove control characters.
    b=str(s).encode("cp1252","replace")
    return b"("+b"".join((b"\\"+bytes([a]) if a in (40,41,92) else bytes([a]) if 32<=a!=127 else b" ") for a in b)+b")"
def wrap(s,width=78):
    return [v for line in str(s).splitlines() for v in (textwrap.wrap(line,width=width,break_long_words=True,break_on_hyphens=False) or [""])] or [""]
def pdf(title,ref,meta,lines,totals,notes,company):
    pages=[];ops=[];y=0
    def put(x,y,s,size=10,bold=False,color="0.08 0.15 0.25"):
        ops.append(f"BT /{'F2' if bold else 'F1'} {size} Tf {color} rg 1 0 0 1 {x} {y} Tm ".encode()+literal(s)+b" Tj ET\n")
    def start():
        nonlocal ops,y
        ops=[];pages.append(ops)
        ops.append(b"0.03 0.10 0.22 rg 0 735 612 57 re f\n0.14 0.55 0.20 rg 0 731 612 4 re f\n")
        put(42,758,"CONTROLIA",24,True,"1 1 1")
        put(42,742,"Domotica y tecnologia",9,False,"0.84 0.94 0.83")
        put(42,704,title,16,True);put(42,684,ref,11)
        put(42,665,"DOCUMENTO COMERCIAL - NO ES COMPROBANTE FISCAL",10,True,"0.53 0.22 0.08")
        put(42,30,"CONTROLIA | Documento no fiscal | Pagina "+str(len(pages)),9)
        y=641
    def need(n):
        if y-n<60:start()
    def paragraph(s,bold=False,size=10):
        nonlocal y
        for row in wrap(s,54 if size<=10 else 44):
            need(15);put(42,y,row,size,bold);y-=15
    def gap(n=8):
        nonlocal y
        y-=n
    start()
    for item in [company["legal_name"],("Identificacion fiscal: "+company["tax_id"]) if company["tax_id"] else "",company["address"],company["phone"]]:
        if item:paragraph(item)
    gap()
    for m in meta:paragraph(m)
    gap()
    paragraph("Detalle de productos / conceptos",True,12);gap(3)
    for line in lines:
        name=wrap(line["name"],54)
        need(30+len(name)*15)
        for row in name:paragraph(row,True)
        paragraph(str(line["qty"])+" x "+money(line["unit"])+"  =  "+money(line["total"]))
        gap(5)
    gap()
    for label,value in totals:paragraph(label+": "+money(value),label in ("Total","Importe recibido"),12 if label in ("Total","Importe recibido") else 10)
    gap()
    for note in notes:paragraph(note)
    paragraph(company["tax_note"] or DEFAULT["tax_note"])
    # Each content stream is a page; xref offsets count bytes, not characters.
    objects=[b"<< /Type /Catalog /Pages 2 0 R >>",b"",b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"]
    kids=[]
    for p in pages:
        page=len(objects)+1;stream=page+1;kids.append(f"{page} 0 R")
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {stream} 0 R >>".encode())
        content=b"".join(p);objects.append(f"<< /Length {len(content)} >>\nstream\n".encode()+content+b"endstream")
    objects[1]=f"<< /Type /Pages /Count {len(kids)} /Kids [{' '.join(kids)}] >>".encode()
    out=bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n");offsets=[0]
    for i,obj in enumerate(objects,1):
        offsets.append(len(out));out.extend(f"{i} 0 obj\n".encode()+obj+b"\nendobj\n")
    xref=len(out);out.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode())
    for n in offsets[1:]:out.extend(f"{n:010d} 00000 n \n".encode())
    out.extend(f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return bytes(out)
def order(c,ref):
    row=c.execute("SELECT data FROM cod_orders WHERE ref=?",(ref,)).fetchone()
    if not row:return None
    o=json.loads(row[0]);company=o.get("document_issuer")
    legacy=company is None;company=company or issuer(c)
    paid=o["status"]=="Entregado" and o["payment"]=="Recibido" and o.get("received")==o["total"]
    title="Recibo comercial de pago" if paid else "Resumen comercial del pedido"
    meta=["Fecha de pedido: "+date(o["created"]),"Estado: "+o["status"],"Pago: "+o["payment"]]
    if paid:meta.append("Pago registrado: "+date(o["history"][-1]["at"]))
    totals=[("Subtotal",o["subtotal"]),("Descuento",-o.get("discount",0)),("Envio",o["shipping"]),("Descuento de envio",-o.get("shipping_discount",0)),("Total",o["total"])]
    if paid:totals.append(("Importe recibido",o["received"]))
    notes=["Recibo de registro interno; no sustituye una factura fiscal." if paid else "No acredita pago ni constituye una factura fiscal."]
    if legacy:notes.append("Pedido anterior a V29B: datos del emisor consultados al generar el documento.")
    return pdf(title,ref,meta,o["lines"],totals,notes,company)
def quote(c,ref,revision=None):
    row=c.execute("SELECT revision,data FROM wholesale_quotes WHERE ref=?",(ref,)).fetchone()
    if not row:return None
    q=json.loads(row[1]);o=q["offer"]
    if not o or revision is not None and revision!=row[0]:return None
    company=o.get("document_issuer");legacy=company is None;company=company or issuer(c)
    valid=o["expires"]>int(time.time()) and q["status"] in ("Cotizada","Interés confirmado")
    meta=["Revision: "+str(row[0]),"Emitida: "+date(o["issued"]),"Vigente hasta: "+date(o["expires"]),"Estado: "+q["status"],"OFERTA NO VIGENTE" if not valid else "Oferta sujeta a confirmacion de venta."]
    notes=["Condiciones comerciales: "+o["terms"],"No reserva existencias, no acredita pago y no es factura fiscal."]
    if legacy:notes.append("Oferta anterior a V29B: datos del emisor consultados al generar el documento.")
    return pdf("Cotizacion comercial",ref,meta,o["lines"],[("Subtotal",o["subtotal"]),("Envio",o["shipping"]),("Total",o["total"])],notes,company)
