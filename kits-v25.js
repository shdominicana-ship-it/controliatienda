/* V25: commercial kits and catalog installation requests. */
(()=>{
const server=window.CONTROLIA_SERVER;if(!server)return;
const el=(tag,t)=>{const n=document.createElement(tag);if(t!==undefined)n.textContent=t;return n};
const btn=(t,fn)=>{const b=el('button',t);b.type='button';b.className='adbtn';b.onclick=fn;return b};
const api=async(path,data)=>{const r=await fetch(path,data===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':server.csrf||''},body:JSON.stringify(data)});const x=await r.json();if(!r.ok){const e=Error(x.error||'Error de conexión');e.status=r.status;throw e}return x};
const dialog=t=>{const d=el('dialog');d.className='v5dialog';const h=el('div');h.className='v5head';h.append(el('h2',t),btn('Cerrar',()=>d.close()));const body=el('div'),status=el('p');status.setAttribute('role','status');d.append(h,body,status);document.body.append(d);return {d,body,status}};
const field=(parent,label,type,value,change,max)=>{const l=el('label',label),i=el(type==='textarea'?'textarea':'input');if(type!=='textarea')i.type=type;if(type==='checkbox')i.checked=value;else i.value=value??'';if(max)i.maxLength=max;i.oninput=()=>change(type==='checkbox'?i.checked:i.value);l.append(i);parent.append(l);return i};
const css=el('style');css.textContent='.kit-section{margin:24px 0;border-top:1px solid #d6dce2;padding-top:18px}.kit-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:12px}.kit-card{display:flex;flex-direction:column;gap:8px;border:1px solid #d6dce2;padding:15px;background:#fff}.kit-card h3{margin:0;color:#081a39}.kit-card p{font-size:13px;margin:0;line-height:1.5}.kit-card .kit-total{color:#0755a6;font-weight:700;font-size:18px}.kit-card .primary{margin-top:auto}.kit-form{display:grid;gap:10px}.kit-form label{display:grid;gap:5px;font-size:13px}.kit-form input:not([type=checkbox]),.kit-form textarea,.kit-form select{width:100%;padding:8px;background:#fff;border:1px solid #becbd7;color:#172b43;font:inherit}.kit-form fieldset{display:grid;gap:9px;border:1px solid #d6dce2;padding:12px;min-width:0}.kit-line{display:grid;grid-template-columns:minmax(0,1fr) 75px auto;gap:8px;align-items:end}.kit-line button{padding:8px}.kit-install-btn{margin:10px 0;border:1px solid #248b33;color:#176b43;background:white;padding:10px 14px;font-weight:700}.kit-section .kit-notice{color:#596875;font-size:13px}';
document.head.append(css);
if(server.admin){
 const {d,body,status}=dialog('Kits comerciales');let state;
 const published=server.data['nexora-products-v2'];
 function draw(){
  body.replaceChildren();const f=el('form');f.className='kit-form';f.append(el('p','Crea paquetes con artículos publicados. El precio es la suma de los precios vigentes; para descuentos configura una promoción en Marketing. No se crean existencias separadas ni se garantiza compatibilidad técnica.'));
  state.kits.forEach((k,index)=>{
   const box=el('fieldset');box.append(el('legend','Kit '+(index+1)));f.append(box);
   const name=field(box,'Nombre','text',k.name,v=>k.name=v,100);name.required=true;
   field(box,'Descripción','textarea',k.description,v=>k.description=v,500);
   field(box,'Visible en la tienda','checkbox',k.enabled,v=>k.enabled=v);
   for(let j=0;j<k.items.length;j++){
    const item=k.items[j],row=el('div');row.className='kit-line';const l=el('label','Producto'),sel=el('select');
    const empty=el('option','Seleccionar');empty.value='';sel.append(empty);
    for(const p of published){const o=el('option',p.name+(p.sku?' · '+p.sku:'')+(p.active===false?' (oculto)':''));o.value=String(p.id);sel.append(o)}
    sel.value=String(item.id||'');sel.required=true;sel.onchange=()=>item.id=Number(sel.value);l.append(sel);row.append(l);
    const qty=field(row,'Cantidad','number',item.qty,v=>item.qty=Number(v));qty.min=1;qty.max=100;qty.required=true;
    row.append(btn('Quitar',()=>{k.items.splice(j,1);draw()}));box.append(row)
   }
   box.append(btn('Añadir artículo',()=>{if(k.items.length<12){k.items.push({id:0,qty:1});draw()}}),btn('Eliminar kit',()=>{if(confirm('¿Eliminar este kit?')){state.kits.splice(index,1);draw()}}))
  });
  f.append(btn('Nuevo kit',()=>{if(state.kits.length<40){state.kits.push({name:'',description:'',enabled:false,items:[{id:0,qty:1},{id:0,qty:1}]});draw()}}));
  const save=el('button','Guardar y publicar kits');save.type='submit';save.className='primary';f.append(save);
  f.onsubmit=async e=>{e.preventDefault();if(dirty){status.textContent='Publica primero el catálogo y recarga administración.';return}save.disabled=true;try{state=await api('/api/admin/kits',state);status.textContent='Kits guardados. Recarga la tienda.';draw()}catch(err){status.textContent=err.message}finally{save.disabled=false}};body.append(f);
 }
 const b=btn('Kits comerciales',async()=>{d.showModal();body.replaceChildren();status.textContent='Cargando…';try{state=await api('/api/admin/kits');status.textContent='';draw()}catch(err){status.textContent=err.message}});document.querySelector('.serverbar')?.append(b);return;
}
const installation=server.installation;
function requestInstall(items){
 if(!installation)return;
 const {d,body,status}=dialog('Solicitar instalación');d.addEventListener('close',()=>d.remove(),{once:true});
 body.append(el('p','Solicita una cotización de instalación. CONTROLIA confirmará alcance, cobertura y precio; no se contrata un servicio ni se reserva mercancía con esta solicitud.'));
 const lines=items.map(i=>({p:products.find(p=>p.id===i.id),qty:i.qty})).filter(i=>i.p);
 const f=el('form');f.className='kit-form';
 for(const l of lines)f.append(el('p',l.qty+' × '+l.p.name));
 const fields={};for(const [k,label,type,max] of [['name','Nombre','text',100],['phone','Teléfono','tel',30],['zone','Sector / municipio','text',100],['note','Detalles de la instalación','textarea',1000]]){const i=field(f,label,type,'',()=>{},max);i.required=k!=='note';fields[k]=i}
 const consent=field(f,'Autorizo a CONTROLIA a contactarme para cotizar','checkbox',false,()=>{});consent.required=true;
 const submit=el('button','Enviar solicitud de instalación');submit.type='submit';submit.className='primary';f.append(submit);body.append(f);
 let pending=null,busy=false;
 f.onsubmit=async e=>{e.preventDefault();if(busy)return;busy=true;submit.disabled=true;try{pending??={request_id:crypto.randomUUID(),source:'catalog',kind:'installation',items,name:fields.name.value,phone:fields.phone.value,zone:fields.zone.value,note:fields.note.value,consent:consent.checked};for(const i of f.elements)i.disabled=true;const r=await api('/api/advisor/request',pending);body.replaceChildren(el('h3','Solicitud recibida'),el('p','Referencia '+r.ref+'. Te contactaremos para cotizar el servicio.'));status.textContent=''}catch(err){status.textContent=err.message;if(err.status===400){pending=null;for(const i of f.elements)i.disabled=false}else status.textContent+=' Reintenta con la misma referencia.'}finally{busy=false;submit.disabled=false}};
 d.showModal()
}
if(installation){const old=detail;detail=function(id){old(id);const p=products.find(p=>p.id===id&&p.active!==false);if(!p)return;const b=btn('Solicitar instalación de este equipo',()=>requestInstall([{id:p.id,qty:1}]));b.className='kit-install-btn';document.getElementById('modalcontent').append(b)}}
const kits=server.kits||[];if(!kits.length)return;
const section=el('section');section.className='kit-section';section.append(el('h2','Kits y soluciones para tu hogar'));
const notice=el('p','Precios de los equipos vigentes, sin instalación ni envío. Las promociones aplicables se calculan al finalizar el pedido.');notice.className='kit-notice';section.append(notice);
const grid=el('div');grid.className='kit-grid';
for(const k of kits){
 const items=k.items.map(i=>({id:i.id,qty:i.qty,p:products.find(p=>p.id===i.id)}));if(items.some(i=>!i.p||purchaseLimit(i.p)<i.qty))continue;
 const c=el('article');c.className='kit-card';c.append(el('h3',k.name),el('p',k.description));for(const i of items)c.append(el('p',i.qty+' × '+i.p.name));
 const total=el('span',money(items.reduce((s,i)=>s+effective(i.p)*i.qty,0)));total.className='kit-total';c.append(total);
 const addAll=btn('Agregar kit al carrito',()=>{if(items.some(i=>(Number(cart[i.id])||0)+i.qty>purchaseLimit(i.p))){toast('Inventario insuficiente para completar el kit.');return}for(const i of items)cart[i.id]=(Number(cart[i.id])||0)+i.qty;updateCart();toast('Kit agregado al carrito');openCart()});addAll.className='primary';c.append(addAll);
 if(installation){const b=btn('Cotizar instalación del kit',()=>requestInstall(k.items));b.className='kit-install-btn';c.append(b)}grid.append(c)
}
if(grid.childElementCount){section.append(grid);document.getElementById('catalogo')?.before(section)}
})();
