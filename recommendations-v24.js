/* V24: catalog-based suggestions and explicit administrator curated links. */
(()=>{
const server=window.CONTROLIA_SERVER;
if(!server)return;
const cfg=server.recommendations;
const el=(tag,t)=>{const n=document.createElement(tag);if(t!==undefined)n.textContent=t;return n};
const btn=(t,fn)=>{const b=el('button',t);b.type='button';b.onclick=fn;return b};
const css=el('style');css.textContent='.recommendations{margin-top:20px;padding:16px 0;border-top:1px solid #d6dce2}.recommendations h3{margin:0 0 8px;font-size:16px}.recommendations p{font-size:12px;color:#596875;margin:4px 0 12px}.recommendation-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:9px}.recommendation-card{display:flex;flex-direction:column;gap:6px;padding:9px;border:1px solid #d6dce2;background:#fff;min-width:0}.recommendation-card .real-photo-frame{height:82px;min-height:0}.recommendation-card .real-photo-frame img{max-width:100%;height:82px;object-fit:contain}.recommendation-card .photo-pending{font-size:10px}.recommendation-card strong{font-size:12px;overflow-wrap:anywhere}.recommendation-card button{font-size:12px;padding:7px 9px;white-space:normal}.recommendation-card .price{font-size:14px;color:#0755a6;font-weight:700}.recommendation-card small{font-size:11px;color:#176b43}.recommendation-card .secondary{border:1px solid #b7c8da;color:#0755a6;background:#fff}.recommendation-editor{display:grid;gap:10px}.recommendation-editor label{display:grid;gap:6px}.recommendation-editor input:not([type=checkbox]),.recommendation-editor select{padding:8px;width:100%;border:1px solid #c6d0db;background:white;color:#172b43}.recommendation-editor .rec-choices{max-height:260px;overflow:auto;border:1px solid #d6dce2;padding:10px;display:grid;gap:9px}.recommendation-editor .rec-choices label{display:flex;gap:7px;align-items:start}.recommendation-editor .rec-choices input{width:auto}.recommendation-editor .rec-check{display:flex;align-items:center;gap:8px}.recommendation-editor .rec-check input{width:auto}#drawer .recommendation-grid{grid-template-columns:repeat(2,minmax(0,1fr))}@media(max-width:480px){.recommendation-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}';
document.head.append(css);
if(server.admin){
 const api=async(path,data)=>{const r=await fetch(path,data===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':server.csrf},body:JSON.stringify(data)});const x=await r.json();if(!r.ok)throw Error(x.error||'Error de conexión');return x};
 const d=el('dialog');d.className='v5dialog';const header=el('div');header.className='v5head';header.append(el('h2','Productos relacionados'),btn('Cerrar',()=>d.close()));const body=el('div'),status=el('p');status.setAttribute('role','status');d.append(header,body,status);document.body.append(d);
 let state,source='',search='';
 function draw(){
  body.replaceChildren();const f=el('form');f.className='recommendation-editor';const published=server.data['nexora-products-v2'];const list=published.slice().sort((a,b)=>a.name.localeCompare(b.name,'es'));const x=state.data;
  f.append(el('p','Configura recomendaciones comerciales por producto. La selección no certifica compatibilidad técnica; comprueba modelo, protocolo y alimentación antes de recomendar accesorios. Las sugerencias automáticas se basan solo en la categoría.'));
  for(const [key,label] of [['enabled','Mostrar recomendaciones en fichas y carrito'],['automatic','Sugerir artículos de la misma categoría si faltan recomendaciones manuales']]){const l=el('label');l.className='rec-check';const c=el('input');c.type='checkbox';c.checked=x[key];c.onchange=()=>x[key]=c.checked;l.append(c,el('span',label));f.append(l)}
  const l=el('label','Producto principal'),sel=el('select');const placeholder=el('option','Seleccionar producto');placeholder.value='';sel.append(placeholder);for(const p of list){const o=el('option',p.name+(p.sku?' · '+p.sku:'')+(p.active===false?' · Oculto':''));o.value=String(p.id);sel.append(o)}sel.value=source;sel.onchange=()=>{source=sel.value;search='';draw()};l.append(sel);f.append(l);
  if(source){
   const selected=x.links[source]||[];const count=el('p',selected.length+' de 8 seleccionados');const filter=el('input');filter.placeholder='Buscar productos complementarios';filter.value=search;const choices=el('div');choices.className='rec-choices';
   const drawChoices=()=>{choices.replaceChildren();const q=search.toLowerCase();for(const p of list.filter(p=>String(p.id)!==source&&(selected.includes(p.id)||[p.name,p.brand,p.model,p.sku].join(' ').toLowerCase().includes(q)))){const label=el('label'),c=el('input');c.type='checkbox';c.checked=selected.includes(p.id);c.onchange=()=>{if(c.checked&&selected.length>=8){c.checked=false;status.textContent='Máximo ocho recomendaciones por producto.';return}if(c.checked)selected.push(p.id);else selected.splice(selected.indexOf(p.id),1);if(selected.length)x.links[source]=selected;else delete x.links[source];count.textContent=selected.length+' de 8 seleccionados'};label.append(c,el('span',p.name+(p.model?' · '+p.model:'')+(p.active===false?' (oculto)':'')));choices.append(label)}};
   filter.oninput=()=>{search=filter.value;drawChoices()};drawChoices();f.append(count,filter,choices);
   const remove=btn('Quitar todas las recomendaciones de este producto',()=>{delete x.links[source];draw()});f.append(remove);
  }
  f.append(el('p',Object.keys(x.links).length+' productos con recomendaciones manuales. Las relaciones son unidireccionales.'));
  const save=el('button','Guardar recomendaciones');save.type='submit';save.className='primary';f.append(save);f.onsubmit=async e=>{e.preventDefault();if(dirty){status.textContent='Publica primero los cambios del catálogo y vuelve a abrir este editor.';return}save.disabled=true;try{state=await api('/api/admin/recommendations',{revision:state.revision,data:x});status.textContent='Recomendaciones guardadas. Recarga la tienda para verlas.';draw()}catch(err){status.textContent=err.message}finally{save.disabled=false}};body.append(f);
 }
 const b=btn('Productos relacionados',async()=>{d.showModal();body.replaceChildren();status.textContent='Cargando…';try{state=await api('/api/admin/recommendations');source='';search='';status.textContent='';draw()}catch(err){status.textContent=err.message}});b.className='adbtn';document.querySelector('.serverbar')?.append(b);return;
}
if(!cfg?.enabled)return;
function suggestions(ids,limit=4){
 const key=p=>p.variant_group?'family:'+p.variant_group:'id:'+p.id;const used=new Set(products.filter(p=>ids.includes(p.id)).map(key)),picked=[];const available=products.filter(p=>p.active!==false&&p.stock>0);
 const push=(p,manual)=>{if(p&&!used.has(key(p))&&picked.length<limit){used.add(key(p));picked.push({p,manual})}};
 for(const id of ids)for(const target of cfg.links[String(id)]||[])push(available.find(p=>p.id===target),true);
 if(cfg.automatic){for(const id of ids){const source=products.find(p=>p.id===id);if(!source)continue;const candidates=available.filter(p=>p.cat===source.cat).sort((a,b)=>Number(b.sub===source.sub)-Number(a.sub===source.sub)||a.id-b.id);for(const p of candidates)push(p,false)}}
 return picked;
}
function availablePrices(p){return products.filter(v=>v.variant_group===p.variant_group&&v.active!==false&&v.stock>0).map(effective)}
function section(host,ids,cartMode=false){
 if(!host)return;host.querySelector(':scope > .recommendations')?.remove();const rec=suggestions(ids);if(!rec.length)return;
 const wrap=el('section');wrap.className='recommendations';wrap.append(el('h3',cartMode?'Completa tu compra':'También te puede interesar'),el('p','Sugerencias comerciales; confirma la compatibilidad técnica antes de comprar.'));
 const grid=el('div');grid.className='recommendation-grid';
 for(const {p,manual} of rec){const card=el('article');card.className='recommendation-card';const image=el('div');image.innerHTML=photo(p);card.append(image,el('strong',p.variant_title||p.name),el('small',manual?'Recomendado por CONTROLIA':'De la misma categoría'));const price=el('span',p.variant_group?'Desde '+money(Math.min(...availablePrices(p))):money(effective(p)));price.className='price';card.append(price);if(!cartMode){const view=btn('Ver detalles',()=>detail(p.id));view.className='secondary';card.append(view)}const addBtn=p.variant_group?btn('Elegir variante',()=>{if(cartMode)closeCart();detail(p.id)}):btn('Agregar al carrito',()=>add(p.id));addBtn.className='primary';card.append(addBtn);grid.append(card)}
 wrap.append(grid);host.append(wrap);
}
const oldDetail=detail;detail=function(id){oldDetail(id);section($('modalcontent'),[id])};
const oldCart=updateCart;updateCart=function(){oldCart();section($('cartitems'),Object.keys(cart).map(Number),true)};
updateCart();
})();
