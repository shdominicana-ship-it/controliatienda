/* V27: wholesale requests, negotiated offers, private lookup. */
(()=>{
const server=window.CONTROLIA_SERVER;if(!server)return;
const el=(tag,t)=>{const n=document.createElement(tag);if(t!==undefined)n.textContent=t;return n};
const btn=(t,fn)=>{const b=el('button',t);b.type='button';b.className='adbtn';b.onclick=fn;return b};
const api=async(path,data)=>{const r=await fetch(path,data===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':server.csrf||''},body:JSON.stringify(data)});const x=await r.json();if(!r.ok){const e=Error(x.error||'Error de conexión');e.status=r.status;throw e}return x};
const d=el('dialog');d.className='v5dialog';const head=el('div');head.className='v5head';const title=el('h2','Cotizaciones mayoristas'),body=el('div'),msg=el('p');msg.setAttribute('role','status');head.append(title,btn('Cerrar',()=>d.close()));d.append(head,body,msg);document.body.append(d);
const css=el('style');css.textContent='.wholesale-form{display:grid;gap:10px}.wholesale-form label{display:grid;gap:4px}.wholesale-form input:not([type=checkbox]),.wholesale-form select,.wholesale-form textarea{width:100%;padding:8px;border:1px solid #b8c5d1;background:white;color:#081a39;font:inherit}.wholesale-line{display:grid;grid-template-columns:minmax(0,1fr) 70px auto;gap:7px;align-items:end}.wholesale-offer-line{display:grid;grid-template-columns:minmax(0,1fr) 65px 100px auto;gap:6px;align-items:end}.wholesale-card{border:1px solid #d6dce2;padding:12px;margin:10px 0;overflow-wrap:anywhere}.wholesale-card summary{font-weight:700;color:#0755a6;cursor:pointer}.wholesale-total{font-size:18px;font-weight:700;color:#0755a6}.wholesale-receipt{overflow-wrap:anywhere}.wholesale-form button{white-space:normal}@media(max-width:480px){.wholesale-line,.wholesale-offer-line{display:flex;flex-wrap:wrap}.wholesale-line label,.wholesale-offer-line label{flex:1 1 100px}}';document.head.append(css);
const field=(parent,label,type,value='',required=true,max)=>{const l=el('label',label),i=el(type==='textarea'?'textarea':'input');if(type!=='textarea')i.type=type;if(type==='checkbox')i.checked=!!value;else i.value=value;i.required=required;if(max)i.maxLength=max;l.append(i);parent.append(l);return i};
const submit=(f,t)=>{const b=el('button',t);b.type='submit';b.className='primary';f.append(b);return b};
const cash=n=>money(n/100);
const date=t=>new Date(t*1000).toLocaleString('es-DO',{timeZone:'America/Santo_Domingo'});
const amount=v=>{if(!/^\d+(\.\d{1,2})?$/.test(v))throw Error('Importe inválido.');return Math.round(Number(v)*100)};
function offerSummary(host,q){
 host.append(el('h3',q.ref+' · '+q.status));
 if(q.offer){
  const o=q.offer;
  for(const l of o.lines)host.append(el('p',l.qty+' × '+l.name+' · '+cash(l.unit)+' = '+cash(l.total)));
  host.append(el('p','Subtotal: '+cash(o.subtotal)),el('p','Envío: '+cash(o.shipping)),el('strong','Total: '+cash(o.total)),el('p','Vigente hasta: '+date(o.expires)),el('p',o.terms));
  if(q.expired||o.expires*1000<=Date.now())host.append(el('p','Oferta vencida; solicita una actualización.'));
 }
}
if(server.admin){
 async function refresh(){
  msg.textContent='Cargando…';body.replaceChildren();
  try{
   const rows=await api('/api/admin/wholesale');msg.textContent='';body.append(btn('Actualizar',refresh));
   if(!rows.length)body.append(el('p','No hay solicitudes de cotización.'));
   for(const q of rows){
    const box=el('details');box.className='wholesale-card';box.append(el('summary',q.ref+' · '+q.status+' · '+(q.company||q.name)),el('p',q.name+' · '+q.company),el('p',q.phone+' · '+q.email),el('p',q.note),...q.items.map(l=>el('p',l.qty+' × '+l.name+' · '+l.model+' '+l.sku)));
    offerSummary(box,q);if(q.offer){const pdfButton=btn('Descargar cotización PDF',()=>window.CONTROLIA_PDF({kind:'quote',ref:q.ref,revision:q.revision},pdfButton,msg));box.append(pdfButton)}box.append(el('p','Historial: '+q.history.map(h=>h.status+' '+date(h.at)).join(' → ')));
    if(q.status==='Cerrada'){body.append(box);continue}
    const edit=el('div');
    const change=async(action)=>{try{await api('/api/admin/wholesale',{ref:q.ref,revision:q.revision,action});await refresh();msg.textContent='Estado actualizado.'}catch(e){msg.textContent=e.message}};
    if(q.status!=='En revisión')box.append(btn('Pasar a revisión',()=>{if(confirm('¿Retirar la oferta anterior y revisar esta solicitud?'))change('review')}));
    box.append(btn('Cerrar solicitud',()=>{if(confirm('¿Cerrar esta solicitud?'))change('close')}));
    const digits=q.phone.replace(/\D/g,'');const dest=digits.length===10?'1'+digits:digits;
    if(/^[1-9]\d{10,14}$/.test(dest)){const a=el('a','Preparar mensaje al cliente');a.href='https://wa.me/'+dest+'?text='+encodeURIComponent('Hola, somos CONTROLIA. Tu solicitud '+q.ref+' está en estado '+q.status+'. Consulta con tu código privado.');a.target='_blank';a.rel='noopener noreferrer';a.className='adbtn';box.append(a)}
    if(q.status!=='Interés confirmado')box.append(btn('Preparar oferta',()=>{
     edit.replaceChildren();const f=el('form');f.className='wholesale-form';
     const lines=el('div');f.append(lines);const inputs=[];
     function addLine(v={}){
      if(inputs.length>=50)return;
      const row=el('div');row.className='wholesale-offer-line';
      const name=field(row,'Concepto','text',v.name||'',true,160),qty=field(row,'Cantidad','number',v.qty||1),unit=field(row,'Unitario RD$','number',v.unit===undefined?'':String(v.unit/100));
      qty.min=1;qty.max=10000;unit.min=0;unit.step='.01';
      const item={name,qty,unit,row};inputs.push(item);row.append(btn('Quitar',()=>{inputs.splice(inputs.indexOf(item),1);row.remove()}));lines.append(row);
     }
     (q.offer?.lines||q.items).forEach(addLine);
     f.append(btn('Añadir concepto',()=>addLine()));
     const shipping=field(f,'Envío RD$','number',q.offer?String(q.offer.shipping/100):'0');shipping.min=0;shipping.step='.01';
     const expires=field(f,'Fecha de vencimiento (fin del día RD)','date');const terms=field(f,'Condiciones, impuestos, garantía y plazo de entrega','textarea',q.offer?.terms||'',true,2000);
     const total=el('p');total.className='wholesale-total';f.append(total);
     f.oninput=()=>{try{total.textContent='Total estimado: '+cash(inputs.reduce((n,l)=>n+Number(l.qty.value)*amount(l.unit.value),amount(shipping.value)))}catch{total.textContent='Completa precios y cantidades.'}};
     const save=submit(f,'Publicar oferta');f.onsubmit=async e=>{e.preventDefault();save.disabled=true;try{const data={ref:q.ref,revision:q.revision,action:'offer',lines:inputs.map(l=>({name:l.name.value,qty:Number(l.qty.value),unit:amount(l.unit.value)})),shipping:amount(shipping.value),expires:Math.floor(new Date(expires.value+'T23:59:59-04:00').getTime()/1000),terms:terms.value};await api('/api/admin/wholesale',data);await refresh();msg.textContent='Oferta publicada.'}catch(err){msg.textContent=err.message}finally{save.disabled=false}};edit.append(f);f.oninput();
    }));
    box.append(edit);body.append(box)
   }
  }catch(err){msg.textContent=err.message}
 }
 document.querySelector('.serverbar')?.append(btn('Cotizaciones mayoristas',()=>{d.showModal();refresh()}));return;
}
let seq=0;
function reset(t){seq++;title.textContent=t;body.replaceChildren();msg.textContent='';if(!d.open)d.showModal()}
function lookup(r='',c=''){
 reset('Consultar cotización');const f=el('form');f.className='wholesale-form';const ref=field(f,'Referencia de cotización','text',r,true,20),code=field(f,'Código privado','password',c,true,32),b=submit(f,'Consultar cotización'),out=el('div');body.append(f,out);
 const render=q=>{out.replaceChildren();offerSummary(out,q);if(q.offer){const credentials={ref:q.ref,code:code.value,revision:q.revision};const pdfButton=btn('Descargar cotización PDF',()=>window.CONTROLIA_PDF({kind:'quote',...credentials},pdfButton,msg));out.append(pdfButton)}if(q.status==='Cotizada'&&!q.expired)out.append(btn('Confirmar interés en esta oferta',async()=>{if(!confirm('¿Deseas que CONTROLIA te contacte para confirmar la compra? Esto no registra un pedido.'))return;try{const x=await api('/api/wholesale/interest',{ref:ref.value,code:code.value,revision:q.revision});render(x);msg.textContent='Interés registrado. CONTROLIA confirmará disponibilidad y condiciones.'}catch(err){msg.textContent=err.message}}))};
 f.onsubmit=async e=>{e.preventDefault();const n=++seq;b.disabled=true;out.replaceChildren();try{const q=await api('/api/wholesale/view',{ref:ref.value,code:code.value});if(n===seq){render(q);msg.textContent=''}}catch(err){if(n===seq)msg.textContent=err.message}finally{if(n===seq)b.disabled=false}};if(r&&c)f.requestSubmit();
}
function request(fromCart=false){
 reset('Solicitar cotización mayorista');body.append(el('p','Cotiza cantidades especiales, compras de empresa o proyectos. No necesitas una cuenta profesional. No se reserva inventario ni se confirma una compra.'));
 const f=el('form');f.className='wholesale-form';const name=field(f,'Nombre','text','',true,100),company=field(f,'Empresa (opcional)','text','',false,120),phone=field(f,'Teléfono','tel','',true,30),email=field(f,'Correo (opcional)','email','',false,120),note=field(f,'Describe tu necesidad (opcional si seleccionas productos)','textarea','',false,1000);const lines=el('div');f.append(lines);const inputs=[];
 function addLine(id=0,q=1){
  if(inputs.length>=50)return;
  const row=el('div');row.className='wholesale-line';const l=el('label','Producto'),sel=el('select');sel.required=true;const empty=el('option','Seleccionar');empty.value='';sel.append(empty);
  for(const p of products.filter(p=>p.active!==false)){const o=el('option',p.name+(p.model?' · '+p.model:''));o.value=String(p.id);sel.append(o)}sel.value=id?String(id):'';l.append(sel);row.append(l);const qty=field(row,'Cantidad','number',q);qty.min=1;qty.max=10000;const item={sel,qty,row};inputs.push(item);row.append(btn('Quitar',()=>{inputs.splice(inputs.indexOf(item),1);row.remove()}));lines.append(row)
 }
 if(fromCart)Object.entries(cart).forEach(([id,q])=>addLine(Number(id),q));
 f.append(btn('Añadir producto',()=>addLine()));const consent=field(f,'Autorizo a CONTROLIA a contactarme para esta solicitud','checkbox');const b=submit(f,'Enviar solicitud mayorista');body.append(f,btn('Consultar una cotización existente',()=>lookup()));
 let pending=null,busy=false;
 f.onsubmit=async e=>{e.preventDefault();if(busy)return;busy=true;b.disabled=true;try{pending??={request_id:crypto.randomUUID(),name:name.value,company:company.value,phone:phone.value,email:email.value,note:note.value,consent:consent.checked,items:inputs.map(i=>({id:Number(i.sel.value),qty:Number(i.qty.value)}))};for(const i of f.elements)i.disabled=true;const q=await api('/api/wholesale/request',pending);body.replaceChildren(el('h3','Solicitud recibida'),el('p','Referencia: '+q.ref));const receipt=el('p',q.code);receipt.className='wholesale-receipt';body.append(el('strong','Código privado de cotización'),receipt,el('p','Guarda ambos valores en un lugar seguro.'),btn('Consultar mi cotización',()=>lookup(q.ref,q.code)));msg.textContent=''}catch(err){msg.textContent=err.message;if(err.status===400||err.status===403){pending=null;for(const i of f.elements)i.disabled=false}else msg.textContent+=' Reintenta con la misma solicitud.'}finally{busy=false;b.disabled=false}};
}
d.addEventListener('close',()=>{seq++;body.replaceChildren();msg.textContent=''});
const launch=btn('Cotizar al por mayor',()=>request());launch.className='navbtn';document.querySelector('#nav')?.append(launch);
const foot=btn('Cotizaciones mayoristas',()=>request());document.querySelector('.footergrid>div:last-child')?.append(foot);
const cartBtn=btn('Solicitar cotización de este carrito',()=>request(true));document.getElementById('checkout')?.before(cartBtn);
const old=updateCart;updateCart=function(){old();cartBtn.disabled=!Object.keys(cart).length};updateCart();
})();
