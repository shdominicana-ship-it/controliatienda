/* V28: voluntary saved carts, private recovery and authorized manual reminders. */
(()=>{
const server=window.CONTROLIA_SERVER;if(!server)return;
const el=(tag,t)=>{const n=document.createElement(tag);if(t!==undefined)n.textContent=t;return n};
const btn=(t,fn)=>{const b=el('button',t);b.type='button';b.className='adbtn';b.onclick=fn;return b};
const api=async(path,data)=>{const r=await fetch(path,data===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':server.csrf||''},body:JSON.stringify(data)});const x=await r.json();if(!r.ok){const e=Error(x.error||'Error de conexión');e.status=r.status;throw e}return x};
const d=el('dialog');d.className='v5dialog';const head=el('div');head.className='v5head';const title=el('h2','Carritos guardados'),body=el('div'),status=el('p');status.setAttribute('role','status');head.append(title,btn('Cerrar',()=>d.close()));d.append(head,body,status);document.body.append(d);
const css=el('style');css.textContent='.retention-form{display:grid;gap:10px}.retention-form label{display:grid;gap:5px}.retention-form input:not([type=checkbox]){width:100%;padding:9px;border:1px solid #bac7d4;color:#081a39;background:white}.retention-form .consent{display:flex;gap:8px;align-items:start}.retention-receipt{overflow-wrap:anywhere;border:1px solid #b9d6bc;padding:12px}.retention-card{padding:12px;border:1px solid #d6dce2;margin:10px 0}.retention-card a,.retention-card button{display:inline-block;margin:4px}.retention-actions{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0}';document.head.append(css);
const field=(f,label,type='text',max=100)=>{const l=el('label',label),i=el('input');i.type=type;i.maxLength=max;i.required=true;l.append(i);f.append(l);return i};
const check=(f,t,required)=>{const l=el('label');l.className='consent';const i=el('input');i.type='checkbox';i.required=required;l.append(i,el('span',t));f.append(l);return i};
const submit=(f,t)=>{const b=el('button',t);b.className='primary';b.type='submit';f.append(b);return b};
if(server.admin){
 async function refresh(){
  body.replaceChildren(el('p','Solo carritos guardados hace al menos 24 horas, con autorización específica y dentro de los siete días de vigencia. No son todos los carritos abandonados. No se envía nada automáticamente.'),btn('Actualizar',refresh));status.textContent='Cargando…';
  try{const rows=await api('/api/admin/cart-reminders');status.textContent='';if(!rows.length)body.append(el('p','No hay recordatorios autorizados pendientes.'));
   for(const r of rows){const card=el('article');card.className='retention-card';card.append(el('strong',r.ref),el('p',new Date(r.created*1000).toLocaleString('es-DO')), ...r.items.map(i=>el('p',i.qty+' × '+i.name)));
    const number=r.phone.replace(/\D/g,'');const dest=number.length===10?'1'+number:number;
    if(/^[1-9]\d{10,14}$/.test(dest)){
     const a=el('a','Preparar recordatorio por WhatsApp');a.className='adbtn';a.target='_blank';a.rel='noopener noreferrer';a.href='https://wa.me/'+dest+'?text='+encodeURIComponent('Hola, somos CONTROLIA. Nos autorizaste a recordarte tu carrito guardado '+r.ref+'. Si deseas retomarlo, utiliza tu código privado en nuestra tienda. Si ya realizaste la compra, ignora este mensaje.');card.append(a);
     card.append(btn('Marcar recordatorio enviado',async()=>{if(!confirm('¿Confirmas que ya enviaste el único recordatorio autorizado?'))return;try{await api('/api/admin/cart-reminders',{ref:r.ref});await refresh();status.textContent='Recordatorio registrado.'}catch(e){status.textContent=e.message}}))
    }
    body.append(card)
   }
  }catch(e){status.textContent=e.message}
 }
 document.querySelector('.serverbar')?.append(btn('Carritos y recordatorios',()=>{d.showModal();refresh()}));return;
}
let seq=0;
function reset(t){seq++;title.textContent=t;body.replaceChildren();status.textContent='';if(!d.open)d.showModal()}
function recover(r='',c=''){
 reset('Recuperar carrito');const f=el('form');f.className='retention-form';const ref=field(f,'Referencia del carrito','text',20),code=field(f,'Código privado','password',32);ref.value=r;code.value=c;const b=submit(f,'Consultar carrito');const out=el('div');body.append(f,out);
 f.onsubmit=async e=>{e.preventDefault();const n=++seq;b.disabled=true;out.replaceChildren();try{const credentials={ref:ref.value,code:code.value};const x=await api('/api/cart/view',credentials);if(n!==seq)return;out.append(el('p','Vigente hasta: '+new Date(x.expires*1000).toLocaleString('es-DO')),...x.items.map(i=>el('p',i.qty+' × '+i.name+(i.available?'':' · No disponible'))),el('p','Se aplican los precios y las existencias actuales; no se reservó mercancía.'));
  const restore=btn('Restaurar carrito',()=>{const current=x.items.filter(i=>i.available);if(!current.length){status.textContent='Ningún artículo disponible.';return}if(!confirm('Se sustituirá el carrito actual por los artículos disponibles del carrito guardado. ¿Continuar?'))return;
   const next={};for(const i of current){const p=products.find(p=>p.id===i.id&&p.active!==false);if(!p||p.stock<i.qty){status.textContent='El catálogo cambió. Recarga la tienda antes de restaurar.';return}next[i.id]=i.qty}
   cart=next;window.CONTROLIA_SAVED_CART=credentials;updateCart();d.close();openCart()
  });restore.disabled=!x.items.some(i=>i.available);out.append(restore,btn('Eliminar carrito y cancelar recordatorio',async()=>{if(!confirm('¿Eliminar este carrito guardado y retirar la autorización de recordatorio?'))return;try{await api('/api/cart/delete',credentials);if(window.CONTROLIA_SAVED_CART?.ref===credentials.ref)window.CONTROLIA_SAVED_CART=null;out.replaceChildren(el('p','Carrito eliminado.'));status.textContent='Autorización retirada.'}catch(err){status.textContent=err.message}}));status.textContent=''
 }catch(err){if(n===seq)status.textContent=err.message}finally{if(n===seq)b.disabled=false}};if(r&&c)f.requestSubmit();
}
function save(){
 const items=Object.entries(cart).map(([id,qty])=>({id:Number(id),qty:Number(qty)}));if(!items.length)return;
 reset('Guardar carrito durante 7 días');body.append(el('p','Guarda los artículos sin reservar inventario. Podrás recuperarlos con una referencia y un código privado. Los precios y la disponibilidad pueden cambiar.'));
 const f=el('form');f.className='retention-form';const consent=check(f,'Autorizo guardar este carrito durante siete días.',true),reminder=check(f,'Autorizo un único recordatorio por WhatsApp después de 24 horas, si no completo la compra vinculada a este carrito.',false),phone=field(f,'WhatsApp / teléfono','tel',30);phone.required=false;phone.disabled=true;reminder.onchange=()=>{phone.disabled=!reminder.checked;phone.required=reminder.checked;if(!reminder.checked)phone.value=''};
 const b=submit(f,'Guardar mi carrito');body.append(f);let pending=null,busy=false;
 f.onsubmit=async e=>{e.preventDefault();if(busy)return;busy=true;b.disabled=true;try{pending??={request_id:crypto.randomUUID(),items,consent:consent.checked,reminder:reminder.checked,phone:reminder.checked?phone.value:''};for(const i of f.elements)i.disabled=true;const x=await api('/api/cart/save',pending);window.CONTROLIA_SAVED_CART={ref:x.ref,code:x.code};
  const receipt=el('div');receipt.className='retention-receipt';receipt.append(el('h3','Carrito guardado'),el('p','Referencia: '+x.ref),el('strong','Código privado'),el('p',x.code),el('p','Guarda estos datos. Válido hasta: '+new Date(x.expires*1000).toLocaleString('es-DO')),btn('Consultar carrito guardado',()=>recover(x.ref,x.code)));body.replaceChildren(receipt);status.textContent=''
 }catch(err){status.textContent=err.message;if(err.status===400){pending=null;for(const i of f.elements)i.disabled=false;phone.disabled=!reminder.checked}else status.textContent+=' Reintenta con la misma solicitud.'}finally{busy=false;b.disabled=false}}
}
d.addEventListener('close',()=>{seq++;body.replaceChildren();status.textContent=''});
const a=btn('Recuperar carrito',()=>recover());a.className='navbtn';document.getElementById('nav')?.append(a);
const foot=btn('Recuperar carrito',()=>recover());document.querySelector('.footergrid>div:last-child')?.append(foot);
const actions=el('div');actions.className='retention-actions';const saveBtn=btn('Guardar carrito',save);actions.append(saveBtn,btn('Recuperar carrito',()=>recover()));document.getElementById('checkout')?.before(actions);
const old=updateCart;updateCart=function(){old();saveBtn.disabled=!Object.keys(cart).length};updateCart();
})();
