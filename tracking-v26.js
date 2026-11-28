/* V26: private order lookup, live administrative counts, no automatic messaging. */
(()=>{
const server=window.CONTROLIA_SERVER;if(!server)return;
const el=(tag,t)=>{const n=document.createElement(tag);if(t!==undefined)n.textContent=t;return n};
const btn=(t,fn)=>{const b=el('button',t);b.type='button';b.className='adbtn';b.onclick=fn;return b};
const api=async(path,data)=>{const r=await fetch(path,data===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});const x=await r.json();if(!r.ok)throw Error(x.error||'Error de conexión');return x};
const css=el('style');css.textContent='.tracking-form{display:grid;gap:10px}.tracking-form label{display:grid;gap:5px}.tracking-form input{width:100%;padding:10px;border:1px solid #bdc9d5;color:#081a39;background:white}.tracking-result{margin-top:15px;border-top:1px solid #d6dce2;padding-top:12px}.tracking-result h3{color:#0755a6}.tracking-result ol{padding-left:22px}.tracking-result li{padding:6px 0}.tracking-receipt{margin-top:15px;padding:12px;border:1px solid #b9d6bc;overflow-wrap:anywhere}.tracking-receipt p{font-size:13px}.tracking-receipt button{margin:5px}.order-notice{border:1px solid #248b33!important;color:#176b43!important}.order-notice[data-pending=true]{background:#e8f5e9!important;font-weight:700}.order-summary{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:8px}.order-summary article{border:1px solid #d6dce2;padding:10px}.order-summary strong{display:block;font-size:20px;color:#0755a6}';
document.head.append(css);
const d=el('dialog');d.className='v5dialog';const head=el('div');head.className='v5head';const body=el('div'),status=el('p');status.setAttribute('role','status');head.append(el('h2',server.admin?'Avisos y seguimiento':'Rastrear mi pedido'),btn('Cerrar',()=>d.close()));d.append(head,body,status);document.body.append(d);
if(server.admin){
 const launch=btn('Avisos de pedidos',()=>{d.showModal();refresh()});launch.classList.add('order-notice');document.querySelector('.serverbar')?.append(launch);
 const summary=el('div');summary.className='order-summary';const due=el('p');body.append(el('p','Actualización cada 30 segundos mientras administración está abierta. Los avisos muestran pedidos todavía no confirmados, no mensajes enviados.'),summary,due,btn('Actualizar',()=>refresh()),btn('Abrir pedidos y entregas',()=>{d.close();Array.from(document.querySelectorAll('.serverbar button')).find(b=>b.textContent==='Pedidos y entregas')?.click()}));
 let running=false;
 async function refresh(){if(running)return;running=true;try{const x=await api('/api/admin/order-dashboard');const n=x.counts.Solicitado;launch.textContent='Avisos de pedidos'+(n?' ('+n+' nuevos)':'');launch.dataset.pending=String(n>0);summary.replaceChildren();for(const [k,v] of Object.entries(x.counts)){const row=el('article');row.append(el('span',k),el('strong',String(v)));summary.append(row)}due.textContent='Total pendiente de cobro: '+money(x.pending_payment/100);status.textContent='Actualizado: '+new Date().toLocaleTimeString('es-DO')}catch(e){launch.textContent='Avisos de pedidos · sin conexión';launch.dataset.pending='false';status.textContent=e.message}finally{running=false}}
 refresh();setInterval(()=>{if(!document.hidden)refresh()},30000);document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh()});return;
}
const f=el('form');f.className='tracking-form';const result=el('div');result.className='tracking-result';result.hidden=true;
const field=(label,max)=>{const l=el('label',label),i=el('input');i.required=true;i.maxLength=max;i.autocomplete='off';i.spellcheck=false;l.append(i);f.append(l);return i};
const ref=field('Referencia del pedido',20),code=field('Código privado de seguimiento',32);ref.placeholder='CTL-…';code.type='password';code.placeholder='Código recibido al comprar';
const reveal=btn('Mostrar código',()=>{code.type=code.type==='password'?'text':'password';reveal.textContent=code.type==='password'?'Mostrar código':'Ocultar código'});f.append(reveal);
const submit=el('button','Consultar estado');submit.className='primary';submit.type='submit';f.append(submit);
body.append(el('p','Introduce la referencia y el código privado que recibiste al confirmar la compra. No necesitas una cuenta.'),f,result,el('p','Si no tienes el código, consulta con CONTROLIA por los canales de contacto.'));
let seq=0;
f.onsubmit=async e=>{e.preventDefault();const n=++seq;submit.disabled=true;result.hidden=true;result.replaceChildren();status.textContent='Consultando…';try{const x=await api('/api/order/track',{ref:ref.value,code:code.value});if(n!==seq)return;result.append(el('h3',x.ref+' · '+x.status),el('p','Pago: '+x.payment),el('p','Total: '+money(x.total/100)),el('p',x.pickup?'Modalidad: retiro':'Modalidad: entrega'));const list=el('ol');for(const h of x.history){const li=el('li',h.status+' · '+new Date(h.at*1000).toLocaleString('es-DO'));list.append(li)}result.append(el('h4','Historial'),list);result.hidden=false;status.textContent=''}catch(err){if(n===seq)status.textContent=err.message}finally{if(n===seq)submit.disabled=false}};
d.addEventListener('close',()=>{seq++;f.reset();code.type='password';reveal.textContent='Mostrar código';submit.disabled=false;result.hidden=true;result.replaceChildren();status.textContent=''});
window.CONTROLIA_TRACK=(r='',c='')=>{ref.value=r;code.value=c;if(!d.open)d.showModal();if(r&&c)f.requestSubmit()};
const launch=btn('Rastrear pedido',()=>window.CONTROLIA_TRACK());launch.className='navbtn';document.querySelector('#nav')?.append(launch);
const foot=btn('Rastrear pedido',()=>window.CONTROLIA_TRACK());document.querySelector('.footergrid>div:last-child')?.append(foot);
})();
