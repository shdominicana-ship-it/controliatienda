/* V14 catalog advisor and service request workflow. */
if(window.CONTROLIA_SERVER)(()=>{
const el=(tag,t)=>{const n=document.createElement(tag);if(t!==undefined)n.textContent=t;return n};
const btn=(t,fn)=>{const b=el('button',t);b.type='button';b.className='adbtn';b.onclick=fn;return b};
const api=async(path,data)=>{const r=await fetch(path,data===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':serverMode.csrf||''},body:JSON.stringify(data)});const x=await r.json();if(!r.ok){const e=Error(x.error||'Error de conexión');e.status=r.status;throw e}return x};
const field=(f,label,type='text',required=true)=>{const l=el('label',label),i=el('input');i.type=type;i.required=required;l.append(i);f.append(l);return i};
const select=(f,label,values)=>{const l=el('label',label),s=el('select');for(const [v,t] of values){const o=el('option',t);o.value=v;s.append(o)}l.append(s);f.append(l);return s};
const cash=n=>money(n/100),d=el('dialog');d.className='v5dialog';const head=el('div');head.className='v5head';const title=el('h2','Diseña tu hogar inteligente');head.append(title,btn('Cerrar',()=>d.close()));const body=el('div'),msg=el('p');msg.setAttribute('role','status');d.append(head,body,msg);document.body.append(d);
const goals=[['lighting','Iluminación'],['panels','Paneles de control'],['curtains','Cortinas y shutters'],['energy','Energía'],['sensors','Sensores'],['security','Seguridad']];
const platforms=['Alexa','Google Home','Home Assistant','Apple Home','SmartThings','Tuya Smart'];
const protocols=['Wi-Fi','Zigbee','Z-Wave','Matter','Bluetooth','Thread','Ethernet','Modbus','Modbus TCP','DALI','1-Wire','LoRa','Infrarrojo','RF'];
let cfg;
if(!serverMode.admin){
 let plan,result,chosen,pending=null,submitting=false,seq=0;
 const form=el('form');form.className='orderform';const boxes=[];const choices=el('div');choices.append(el('h3','¿Qué deseas automatizar?'));
 for(const [key,label] of goals){const l=el('label'),i=el('input');i.type='checkbox';i.value=key;l.style.display='inline-flex';l.style.margin='6px 14px 6px 0';l.append(i,el('span',label));choices.append(l);boxes.push(i)}form.append(choices);
 const platform=select(form,'Plataforma que utilizas',[['','Sin preferencia'],...platforms.map(p=>[p,p])]),protocol=select(form,'Protocolo preferido',[['','Sin preferencia'],...protocols.map(p=>[p,p])]),budget=field(form,'Presupuesto total de equipos RD$ (0 = sin límite)','number'),qty=field(form,'Unidades por necesidad','number'),strict=field(form,'Solo fichas revisadas con modelo y enlace técnico','checkbox',false);
 budget.min='0';budget.max='10000000';budget.step='.01';budget.value='0';qty.min='1';qty.max='100';qty.value='1';
 const results=el('div'),summary=el('div'),service=el('div');
 const total=()=>Object.values(chosen||{}).reduce((n,p)=>n+p.subtotal,0);
 const validSelection=()=>!plan.budget||total()<=plan.budget;
 function selections(){return Object.entries(chosen).map(([goal,p])=>({goal,id:p.id}))}
 function update(){
  summary.replaceChildren(el('h3','Mi selección'),...Object.values(chosen).map(p=>el('p',p.quantity+' × '+p.name+' — '+cash(p.subtotal))),el('strong','Estimado de equipos: '+cash(total())));
  if(!validSelection())summary.append(el('p','La selección supera tu presupuesto total.'));
  if(Object.keys(chosen).length){
   const addAll=btn('Agregar selección al carrito',()=>{
    if(!validSelection())return;const counts={};for(const p of Object.values(chosen))counts[p.id]=(counts[p.id]||0)+p.quantity;
    for(const [id,q] of Object.entries(counts)){const p=products.find(x=>x.id===Number(id));if(!p||p.active===false||(Number(cart[id])||0)+q>purchaseLimit(p)){msg.textContent='El inventario disponible no alcanza. Actualiza la tienda.';return}}
    for(const [id,q] of Object.entries(counts))cart[id]=(Number(cart[id])||0)+q;updateCart();d.close();openCart();
   });addAll.disabled=!validSelection();summary.append(addAll);
  }
  summary.append(btn('Solicitar asesoría / instalación',()=>showRequest()));service.replaceChildren();pending=null;
 }
 function showRequest(){
  if(!validSelection()){msg.textContent='Ajusta el presupuesto o la selección.';return}
  service.replaceChildren(el('h3','Solicitar atención técnica'));const f=el('form');f.className='orderform';
  const kind=select(f,'Servicio',[['advice','Asesoría técnica'],...(cfg.installation?[['installation','Instalación']]:[])]),name=field(f,'Nombre'),phone=field(f,'Teléfono','tel'),zone=field(f,'Sector / municipio'),note=field(f,'Detalles del proyecto','text',false),consent=field(f,'Autorizo a CONTROLIA a contactarme por esta solicitud','checkbox');name.maxLength=100;phone.maxLength=30;zone.maxLength=100;note.maxLength=1000;
  const submit=el('button','Registrar solicitud');submit.className='primary';submit.type='submit';f.append(submit);
  f.addEventListener('input',()=>{if(!submitting)pending=null});
  f.onsubmit=async e=>{e.preventDefault();if(submitting||!f.reportValidity())return;submitting=true;submit.disabled=true;try{if(!pending)pending={request_id:crypto.randomUUID(),kind:kind.value,name:name.value,phone:phone.value,zone:zone.value,note:note.value,consent:consent.checked,plan,selections:selections()};for(const i of f.elements)i.disabled=true;const x=await api('/api/advisor/request',pending);service.replaceChildren(el('h3','Solicitud recibida'),el('p','Referencia '+x.ref+'. CONTROLIA debe contactarte para confirmar alcance, cobertura y precio. No se ha reservado mercancía ni contratado instalación.'));pending=null;msg.textContent='Solicitud registrada.'}catch(err){msg.textContent=err.message;if(err.status===400){pending=null;for(const i of f.elements)i.disabled=false}else{msg.textContent+=' Reintenta el envío con la misma referencia.'}}finally{submitting=false;submit.disabled=false}};
  service.append(f);
 }
 const search=el('button','Buscar soluciones');search.className='primary';search.type='submit';form.append(search);
 form.addEventListener('input',()=>{seq++;result=null;results.replaceChildren();summary.replaceChildren();service.replaceChildren();pending=null;msg.textContent=''});
 form.onsubmit=async e=>{e.preventDefault();const n=++seq;const input={goals:boxes.filter(x=>x.checked).map(x=>x.value),platform:platform.value,protocol:protocol.value,budget:Math.round(Number(budget.value)*100),quantity:Number(qty.value),verified_only:strict.checked};search.disabled=true;msg.textContent='Buscando opciones…';results.replaceChildren();summary.replaceChildren();service.replaceChildren();try{const r=await api('/api/advisor/recommend',input);if(n!==seq)return;plan=input;result=r;chosen={};results.append(el('p',r.notice));for(const g of r.groups){const section=el('section');section.append(el('h3',g.label));if(!g.options.length)section.append(el('p','No hay opciones disponibles con estos filtros.'));const group=el('div');for(const p of g.options){const row=el('label');row.style.cssText='display:block;border:1px solid #dce4ee;border-radius:9px;padding:10px;margin:8px 0';const radio=el('input');radio.type='radio';radio.name='advisor-'+g.goal;radio.value=p.id;radio.onchange=()=>{chosen[g.goal]=p;update()};row.append(radio,el('strong',' '+p.name+' · '+cash(p.subtotal)),el('p',p.verified?'Ficha revisada; no garantiza interoperabilidad.':'Ficha pendiente de revisión; confirmar antes de comprar.'),el('p','Modelo: '+(p.model||'Por confirmar')+' · Hub: '+(p.hub||'Por confirmar')+' · Voltaje: '+(p.voltage||'Por confirmar')));if(p.datasheet){const a=el('a','Ficha del fabricante');a.href=p.datasheet;a.target='_blank';a.rel='noopener noreferrer';row.append(a)}group.append(row)}const none=btn('Sin selección',()=>{delete chosen[g.goal];for(const i of group.querySelectorAll('input'))i.checked=false;update()});section.append(group,none);results.append(section)}update();msg.textContent='Opciones encontradas. Selecciona como máximo una por necesidad.'}catch(err){if(n===seq)msg.textContent=err.message}finally{search.disabled=false}};
 body.append(form,results,summary,service);const launch=btn('Diseña tu hogar inteligente',()=>{d.showModal()});launch.className='primary';
 api('/api/advisor').then(x=>{cfg=x;if(!x.enabled)return;title.textContent=x.title;launch.textContent=x.title;body.prepend(el('p',x.intro));document.querySelector('.hero-actions')?.append(launch)}).catch(()=>{});
}else{
 const statuses={'Pendiente':['En revisión','Cancelada'],'En revisión':['Contactada','Cancelada'],'Contactada':['Cotizada','Cancelada'],'Cotizada':['Cerrada','Cancelada']};
 async function refresh(){body.replaceChildren(el('p','Cargando…'));try{const r=await api('/api/admin/services');body.replaceChildren(el('h3','Configuración del asistente'));const f=el('form');f.className='orderform';const t=field(f,'Título'),intro=field(f,'Introducción'),enabled=field(f,'Mostrar asistente','checkbox',false),installation=field(f,'Permitir solicitudes de instalación','checkbox',false);t.value=r.config.title;intro.value=r.config.intro;enabled.checked=r.config.enabled;installation.checked=r.config.installation;t.maxLength=100;intro.maxLength=300;const b=el('button','Guardar configuración');b.type='submit';b.className='primary';f.append(b);f.onsubmit=async e=>{e.preventDefault();b.disabled=true;try{await api('/api/admin/advisor',{title:t.value,intro:intro.value,enabled:enabled.checked,installation:installation.checked});msg.textContent='Configuración guardada.'}catch(err){msg.textContent=err.message}finally{b.disabled=false}};body.append(f,el('h3','Solicitudes de servicios'),btn('Actualizar',refresh));if(!r.requests.length)body.append(el('p','No hay solicitudes.'));for(const v of r.requests){const row=el('details');row.append(el('summary',v.ref+' · '+v.status+' · '+(v.kind==='installation'?'Instalación':'Asesoría')),el('p',v.name+' · '+v.phone+' · '+v.zone),el('p',v.note),el('p','Estimado equipos: '+cash(v.estimate)),el('p','Necesidades: '+v.plan.goals.map(g=>goals.find(x=>x[0]===g)?.[1]||g).join(', ')),el('p','Plataforma: '+(v.plan.platform||'Sin preferencia')+' · Protocolo: '+(v.plan.protocol||'Sin preferencia')),...v.lines.map(p=>el('p',p.quantity+' × '+p.name+' — '+cash(p.subtotal))),el('p','Historial: '+v.history.map(h=>h.status+' '+new Date(h.at*1000).toLocaleString('es-DO')).join(' → ')));for(const status of statuses[v.status]||[])row.append(btn(status,async()=>{try{await api('/api/admin/service',{ref:v.ref,status});await refresh();msg.textContent='Estado actualizado.'}catch(err){msg.textContent=err.message}}));body.append(row)}}catch(err){msg.textContent=err.message}}
 title.textContent='Asesoría e instalaciones · V14';document.querySelector('.serverbar')?.append(btn('Asesoría e instalaciones',()=>{d.showModal();refresh()}));
}
})();
