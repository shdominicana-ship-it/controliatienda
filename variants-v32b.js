/* V32B: one family card, explicit sellable combinations, individual SKU and stock. */
(()=>{
const server=window.CONTROLIA_SERVER;if(!server)return;
const el=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n};
const btn=(t,fn)=>{const b=el('button',t);b.type='button';b.className='adbtn';b.onclick=fn;return b};
const en=document.documentElement.lang==='en',L=(es,eng)=>en?eng:es;
const colorNames=['Blanco','Negro','Gris oscuro','Dorado'];
const family=p=>products.filter(v=>v.variant_group===p.variant_group);
window.CONTROLIA_GROUP_VARIANTS=list=>{const out=[],map=new Map();for(const p of list){if(!p.variant_group){out.push(p);continue}const i=map.get(p.variant_group);if(i===undefined){map.set(p.variant_group,out.length);out.push(p)}else{const old=out[i];if((p.stock>0&&old.stock===0)||((p.stock>0)===(old.stock>0)&&effective(p)<effective(old)))out[i]=p}}return out};
window.CONTROLIA_VARIANT_FAV=p=>!!p.variant_group&&family(p).some(v=>favs.has(v.id));
const style=el('style');style.textContent='.variant-selectors{display:grid;gap:10px;margin:14px 0;padding:12px;border:1px solid #d6dce2;border-radius:8px}.variant-selectors label,.variant-admin label{display:grid;gap:4px;font-size:13px;font-weight:600}.variant-selectors select,.variant-admin input,.variant-admin select{width:100%;min-width:0;padding:8px;border:1px solid #aab8c8;border-radius:5px;background:white;color:#081a39}.variant-admin{display:grid;gap:10px}.variant-entry{border:1px solid #d6dce2;padding:12px;border-radius:8px;display:grid;gap:8px;margin:10px 0}.variant-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(135px,1fr));gap:8px}.variant-selectors .variant-stock{font-weight:700;color:#375f40}.variant-selectors .variant-unavailable{color:#a83b04}';document.head.append(style);
if(!server.admin){
 const original=detail;
 detail=function(id){
 const p=products.find(x=>x.id===id&&x.active!==false);if(!p)return;
 original(id);if(!p.variant_group||cardVariantEnabled(p))return;
 const host=document.querySelector('#modalcontent .detailgrid>div:nth-child(2)');if(!host)return;
 host.querySelector('h2').textContent=p.variant_title;
 const available=family(p).filter(v=>v.active!==false);
 const keys=p.variant_type==='switch'?['Color','Botones']:Object.keys(p.variant_options);
 const section=el('section');section.className='variant-selectors';section.dataset.noTranslate='1';section.append(el('strong',L('Selecciona la variante','Choose your variant')));
 for(const [i,k] of keys.entries()){
  const prior=keys.slice(0,i);const valid=available.filter(v=>prior.every(a=>v.variant_options[a]===p.variant_options[a]));
  const values=[...new Set(valid.map(v=>v.variant_options[k]))];
  const label=el('label',k==='Botones'?L('Cantidad de botones','Number of buttons'):k==='Color'?L('Color','Color'):k),s=el('select');
  s.setAttribute('aria-label',label.textContent);
  for(const v of values){const option=el('option',v);option.value=v;s.append(option)}s.value=p.variant_options[k];
  s.onchange=()=>{const candidates=valid.filter(v=>v.variant_options[k]===s.value);const compatible=candidates.filter(v=>keys.slice(i+1).every(a=>v.variant_options[a]===p.variant_options[a]));const next=compatible.find(v=>v.stock>0)||compatible[0]||candidates.find(v=>v.stock>0)||candidates[0];if(next){detail(next.id);document.querySelectorAll('.variant-selectors select')[i]?.focus()}};
  label.append(s);section.append(label)
 }
 const stock=el('p',p.stock>0?L('Disponible','In stock'):L('Agotado','Out of stock'));stock.className=p.stock>0?'variant-stock':'variant-unavailable';section.append(stock);host.querySelector('h2').after(section);
 };
 render();return;
}
const d=el('dialog');d.className='v5dialog';const head=el('div');head.className='v5head';head.append(el('h2','Variantes de productos'),btn('Cerrar',()=>d.close()));const body=el('div'),msg=el('p');msg.setAttribute('role','status');d.append(head,body,msg);document.body.append(d);
const field=(parent,label,type,value='')=>{const l=el('label',label),i=el('input');i.type=type;i.value=value??'';l.append(i);parent.append(l);return i};
const select=(parent,label,options,value)=>{const l=el('label',label),i=el('select');i.setAttribute('aria-label',label);for(const [v,t] of options){const o=el('option',t);o.value=v;i.append(o)}i.value=value??options[0]?.[0]??'';l.append(i);parent.append(l);return i};
/* Legacy Wi-Fi catalog has a reference by button count, not by color.
 * Stage a replacement family, keeping legacy IDs and past orders intact.
 * No unverified stock, Dealer price or photography is inferred. */
function qyvixColorDraft(list){
 const legacy='0000000000000000000000000000000a',group='0000000000000000000000000000100a';
 const source=list.filter(p=>p.brand==='Qyvix'&&p.variant_group===legacy);
 if(source.length!==4||source.some(p=>Object.keys(p.variant_options||{}).join(',')!=='Botones'||!['1','2','3','4'].includes(p.variant_options.Botones))||new Set(source.map(p=>p.variant_options.Botones)).size!==4||list.some(p=>p.variant_group===group))return [];
 const ids=new Set(list.map(p=>p.id)),skus=new Set(list.map(p=>String(p.sku||'').toUpperCase()));
 const out=[],shown={1:'Blanco',2:'Negro',3:'Negro',4:'Blanco'};
 for(const p of source){for(const color of ['Blanco','Negro']){
  const sku=p.sku+(color==='Blanco'?'-BL':'-NE');if(skus.has(sku.toUpperCase()))throw Error('SKU ya existente: '+sku);
  let id;do{id=crypto.getRandomValues(new Uint32Array(1))[0]+1}while(ids.has(id));ids.add(id);skus.add(sku.toUpperCase());
  const n=p.variant_options.Botones,original='/images/products/SHD-QY-'+String(9+Number(n)).padStart(3,'0')+'.jpg';
  const v={...p,id,sku,variant_group:group,variant_type:'switch',variant_options:{Botones:n,Color:color},name:p.variant_title+' · '+n+' · '+color,active:false,stock:0,sale:0,proPrice:null,image:color===shown[n]&&p.image===original?original:''};
  delete v.variant_template_hidden;out.push(v);
 }}
 return out;
}
function addQyvixColorPrep(){
 const section=el('section');section.className='variant-entry';
 section.append(el('strong','Qyvix Wi-Fi · preparar colores'),el('p','Crea ocho referencias nuevas en borrador (1–4 botones × Blanco/Negro). Conserva las cuatro referencias actuales y su historial. Antes de publicar las nuevas, configura existencias, Precio Dealer, costo y fotos; oculta las referencias anteriores cuando completes el reemplazo.'));
 const b=btn('Preparar 8 combinaciones en borrador',()=>{
  try{
   const next=qyvixColorDraft(products);if(!next.length)throw Error('La familia original no coincide o las ocho referencias ya fueron creadas.');
   if(!next.every(validProduct))throw Error('Verifica los datos de la familia original.');
   products=[...products,...next];persist();open();msg.textContent='Ocho variantes ocultas preparadas. Edita la familia nueva y revisa existencias, fotos y precios Dealer antes de publicarla.';
  }catch(e){msg.textContent=e.message}
 });
 b.disabled=products.some(p=>p.variant_group==='0000000000000000000000000000100a')||products.filter(p=>p.brand==='Qyvix'&&p.variant_group==='0000000000000000000000000000000a').length!==4;
 section.append(b);body.append(section);
}
function qyvixAudit(list){
 const rows=list.filter(p=>String(p.brand||'').trim().toLowerCase()==='qyvix'&&!p.variant_template_hidden);
 const groups=new Map(),images=new Map(),skuMap=new Map();
 for(const p of rows){
  if(p.variant_group){if(!groups.has(p.variant_group))groups.set(p.variant_group,[]);groups.get(p.variant_group).push(p)}
  if(p.image){if(!images.has(p.image))images.set(p.image,[]);images.get(p.image).push(p)}
  const sku=String(p.sku||'').trim().toUpperCase();if(sku){if(!skuMap.has(sku))skuMap.set(sku,[]);skuMap.get(sku).push(p)}
 }
 const missing=rows.filter(p=>!p.image),duplicates=[...images.values()].filter(ps=>ps.length>1),duplicateSkus=[...skuMap.values()].filter(ps=>ps.length>1);
 const familyIssues=[];
 for(const ps of groups.values()){
  const keys=Object.keys(ps[0].variant_options||{}).sort().join('|'),seen=new Set();
  for(const p of ps){const opts=p.variant_options||{},axis=Object.keys(opts).sort();const key=JSON.stringify(axis.map(k=>[k,String(opts[k]).trim().toLowerCase()]));
   if(axis.join('|')!==keys||!axis.length||axis.some(k=>!String(opts[k]??'').trim())||seen.has(key))familyIssues.push(p);
   seen.add(key);
  }
 }
 return {rows,groups,missing,duplicates,duplicateSkus,familyIssues};
}
function addQyvixAudit(choice){
 const audit=qyvixAudit(products),section=el('details');section.className='variant-entry';
 section.append(el('summary','Diagnóstico del catálogo Qyvix · '+audit.rows.length+' referencias · '+audit.groups.size+' familias'));
 const intro=el('p',audit.missing.length+' sin fotografía · '+audit.duplicates.length+' grupos con imagen compartida · '+audit.duplicateSkus.length+' SKU repetidos · '+audit.familyIssues.length+' inconsistencias de variantes.');
 section.append(intro,el('p','Revisión de datos actuales, no certifica resolución, disponibilidad física ni correspondencia visual. Las imágenes compartidas no son necesariamente errores.'));
 const rowLink=(p,label)=>btn(label+' · '+p.sku+' · '+p.name+(p.active===false?' (oculto)':''),()=>{choice.value=(p.variant_group?'g:'+p.variant_group:'p:'+p.id);choice.onchange();choice.focus()});
 const list=(title,ps)=>{if(!ps.length)return;const sub=el('div');sub.className='variant-admin';sub.append(el('strong',title));for(const p of ps)sub.append(rowLink(p,'Revisar'));section.append(sub)};
 list('Fotografías pendientes',audit.missing);
 list('SKU duplicados',audit.duplicateSkus.flat());
 list('Combinaciones inconsistentes',audit.familyIssues);
 list('Imágenes compartidas: comprobar si corresponden al producto',audit.duplicates.flat());
 body.append(section);
}
/* Upload a verified photograph directly from the individual variant row. */
function variantPhotoField(parent,value){
 const input=field(parent,'Fotografía HTTPS o archivo cargado','text',value);
 const panel=el('div');panel.style.cssText='display:grid;grid-template-columns:84px minmax(0,1fr);gap:12px;align-items:center';
 const preview=el('img');preview.alt='Vista previa de esta variante';preview.referrerPolicy='no-referrer';preview.style.cssText='width:84px;height:84px;object-fit:contain;background:#fff;border:1px solid #e2e8f0;border-radius:6px';
 const info=el('div'),fileLabel=el('label','Subir fotografía JPG, PNG o WebP'),file=el('input');file.type='file';file.accept='image/jpeg,image/png,image/webp';fileLabel.append(file);
 const status=el('small');status.setAttribute('role','status');status.textContent='Guarda las variantes y publica para aplicar la fotografía.';
 info.append(fileLabel,status);panel.append(preview,info);parent.append(panel);
 let busy=false,revision=0;
 function show(){const url=input.value.trim();if(url&&validProductImage(url)){preview.src=url;preview.hidden=false}else{preview.removeAttribute('src');preview.hidden=true}}
 preview.onerror=()=>{preview.hidden=true;status.textContent='No se pudo visualizar la fotografía. Revisa la referencia.'};
 preview.onload=()=>{preview.hidden=false};
 input.addEventListener('input',()=>{revision++;show()});show();
 file.onchange=async()=>{
  const selected=file.files?.[0];if(!selected)return;const token=++revision;let bitmap;busy=true;file.disabled=true;status.textContent='Procesando fotografía…';
  const current=()=>token===revision&&parent.isConnected&&d.open;
  try{
   if(!['image/jpeg','image/png','image/webp'].includes(selected.type)||selected.size>8000000)throw Error('Selecciona una imagen válida de hasta 8 MB.');
   bitmap=await createImageBitmap(selected);if(!bitmap.width||!bitmap.height||bitmap.width*bitmap.height>40000000)throw Error('Resolución no admitida.');
   if(!current())return;
   const canvas=el('canvas'),scale=Math.min(1,900/Math.max(bitmap.width,bitmap.height));canvas.width=Math.max(1,Math.round(bitmap.width*scale));canvas.height=Math.max(1,Math.round(bitmap.height*scale));
   const ctx=canvas.getContext('2d');if(!ctx)throw Error('No se pudo procesar la imagen.');ctx.fillStyle='#fff';ctx.fillRect(0,0,canvas.width,canvas.height);ctx.drawImage(bitmap,0,0,canvas.width,canvas.height);
   let data='';for(const q of [.9,.8,.7,.6,.5,.4,.3,.25]){data=canvas.toDataURL('image/jpeg',q);if(data&&validProductImage(data))break}
   if(!data||!validProductImage(data))throw Error('La fotografía supera el límite de compresión.');
   const response=await fetch('/api/admin/photo',{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':server.csrf},body:JSON.stringify({image:data})});
   const out=await response.json();if(!response.ok||!out.url||!validProductImage(out.url))throw Error(out.error||'No se pudo cargar la foto.');
   if(!current())return;input.value=out.url;show();status.textContent='Foto lista. Guarda las variantes y publica.';
  }catch(e){if(current())status.textContent=e.message}
  finally{bitmap?.close();busy=false;file.disabled=false;file.value=''}
 };
 return {input,isBusy:()=>busy};
}
function open(){
 d.showModal();body.replaceChildren();msg.textContent='';
 addQyvixColorPrep();
 body.append(el('p','Crea primero la ficha base en Productos. Luego define aquí únicamente las combinaciones que existen. La ficha base se oculta al crear las referencias individuales. No se transfiere automáticamente su inventario.'));
 const options=[['','Selecciona producto o familia']];const seen=new Set();
 for(const p of products){if(p.variant_group){if(seen.has(p.variant_group))continue;seen.add(p.variant_group);options.push(['g:'+p.variant_group,p.brand+' · '+p.variant_title+' (familia)'])}else if(!p.variant_template_hidden)options.push(['p:'+p.id,p.brand+' · '+p.name])}
 const choice=select(body,'Producto o familia',options,'');addQyvixAudit(choice);const editor=el('div');editor.className='variant-admin';body.append(editor);
 choice.onchange=()=>{
 editor.replaceChildren();msg.textContent='';if(!choice.value)return;
 const existing=choice.value.startsWith('g:');const groupId=existing?choice.value.slice(2):Array.from(crypto.getRandomValues(new Uint8Array(16)),n=>n.toString(16).padStart(2,'0')).join('');
 const base=existing?products.find(p=>p.variant_group===groupId):products.find(p=>p.id===Number(choice.value.slice(2)));if(!base)return;
 const old=existing?family(base):[];
 const title=existing?base.variant_title:base.name;
 const kind=select(editor,'Tipo de variante',[['switch','Interruptor: botones y color'],['custom','Atributos personalizados']],existing?base.variant_type:'switch');kind.disabled=existing;
 const attrs=field(editor,'Atributos personalizados (separados por coma)','text',existing?Object.keys(base.variant_options).join(', '):'Tamaño, Color');attrs.disabled=existing;
 const rowsBox=el('div');editor.append(rowsBox);let rows=[];
 function keys(){return kind.value==='switch'?['Botones','Color']:attrs.value.split(',').map(v=>v.trim()).filter(Boolean)}
 function row(p=null){
 const keysNow=keys();if(keysNow.length<1||keysNow.length>4||new Set(keysNow.map(v=>v.toLowerCase())).size!==keysNow.length){msg.textContent='Define entre uno y cuatro atributos diferentes.';return}
 const wrap=el('div');wrap.className='variant-entry';const grid=el('div');grid.className='variant-grid';wrap.append(grid);const fields={};
 for(const k of keysNow){const v=p?.variant_options?.[k]||'';fields[k]=kind.value==='switch'?select(grid,k,(k==='Botones'?['1','2','3','4']:colorNames).map(v=>[v,v]),v||undefined):field(grid,k,'text',v);if(p)fields[k].disabled=true}
 const sku=field(grid,'SKU','text',p?.sku||'');sku.disabled=!!p;const price=field(grid,'Precio RD$','number',p?.price??'');const sale=field(grid,'Oferta RD$','number',p?.sale||'');const pro=field(grid,'Precio Dealer RD$','number',p?.proPrice??'');const cost=field(grid,'Costo RD$','number',p?window.CONTROLIA_VARIANT_COSTS?.get(p.id)??'':'');const stock=field(grid,'Existencias','number',p?.stock??0);for(const i of [price,sale,pro,cost]){i.min='0';i.step='.01'}stock.min='0';stock.step='1';
 const photoField=variantPhotoField(wrap,p?.image||''),image=photoField.input;const visible=select(wrap,'Visibilidad',[['true','Visible'],['false','Oculta']],p?.active===false?'false':'true');
 const r={p,wrap,fields,sku,price,sale,pro,cost,stock,image,visible,photoField};rows.push(r);if(!p)wrap.append(btn('Quitar combinación',()=>{rows=rows.filter(x=>x!==r);wrap.remove()}));rowsBox.append(wrap)
 }
 const update=()=>{attrs.parentElement.hidden=kind.value!=='custom';if(!existing){rows=[];rowsBox.replaceChildren()}};kind.onchange=update;attrs.onchange=update;update();for(const p of old)row(p);
 editor.append(btn('Añadir combinación',()=>row()),btn('Guardar variantes en borrador',()=>{
 try{
 if(!rows.length)throw Error('Añade al menos una combinación.');
 if(rows.some(r=>r.photoField.isBusy()))throw Error('Espera a que terminen las cargas de fotografías antes de guardar.');
 if(title.length>80)throw Error('Acorta el nombre de la ficha base a 80 caracteres.');
 const axis=keys();if(axis.some(k=>k.length>24)||axis.length<1||axis.length>4||new Set(axis.map(v=>v.toLowerCase())).size!==axis.length)throw Error('Atributos inválidos.');
 const ids=new Set(products.map(p=>p.id));const combos=new Set();const skuSet=new Set(products.filter(p=>!old.includes(p)).map(p=>String(p.sku||'').trim().toUpperCase()).filter(Boolean));
 const next=[];const costs=[];
 for(const r of rows){
 const opts=Object.fromEntries(axis.map(k=>[k,r.fields[k]?.value.trim()||'']));
 const ck=JSON.stringify(Object.values(opts).map(v=>v.toLowerCase()));if(Object.values(opts).some(v=>!v||v.length>40)||combos.has(ck))throw Error('Combinación incompleta o repetida.');combos.add(ck);
 const sku=r.sku.value.trim();if(!sku||skuSet.has(sku.toUpperCase()))throw Error('Cada variante necesita un SKU único.');skuSet.add(sku.toUpperCase());
 let id=r.p?.id;if(!id){do{id=crypto.getRandomValues(new Uint32Array(1))[0]+1}while(ids.has(id));ids.add(id)}
 const price=Number(r.price.value),sale=Number(r.sale.value||0),pro=r.pro.value===''?null:Number(r.pro.value),stock=Number(r.stock.value),cost=r.cost.value===''?null:Number(r.cost.value);
 if(!r.price.value||!r.stock.value||price<=0||[price,sale,pro,cost].some(v=>v!==null&&(!Number.isFinite(v)||v<0||v>99999999||Math.abs(v*100-Math.round(v*100))>0.00001))||!Number.isInteger(stock)||stock<0||stock>999999)throw Error('Verifica precios, costo e inventario.');
 const p={...(r.p||base),id,variant_group:groupId,variant_title:title,variant_type:kind.value,variant_options:opts,name:title+' · '+Object.values(opts).join(' · '),sku,price,sale,proPrice:pro,stock,image:r.image.value.trim(),active:r.visible.value==='true'};delete p.variant_template_hidden;
 if(!validProduct(p))throw Error('Verifica los datos de '+p.name);next.push(p);costs.push([id,cost])
 }
 products=products.filter(p=>!old.includes(p));if(!existing)products=products.map(p=>p.id===base.id?{...p,active:false,variant_template_hidden:true}:p);products.push(...next);
 for(const [id,cost] of costs)window.CONTROLIA_VARIANT_COSTS?.set(id,cost);persist();msg.textContent='Variantes guardadas en borrador. Cierra esta ventana y usa Guardar y publicar.';
 choice.replaceChildren();choice.append(el('option','Variantes guardadas; vuelve a abrir el editor'));editor.replaceChildren();
 }catch(e){msg.textContent=e.message}
 }));
 };
}
// Import the local private MOES price file into the authenticated admin draft only.
function planMoesDealerImport(list,payload){
 if(!payload||payload.schema!=='controlia-moes-dealer-prices-v1'||payload.currency!=='DOP'||!payload.prices||Array.isArray(payload.prices)||typeof payload.prices!=='object')throw Error('Archivo privado de precios MOES inválido.');
 const entries=Object.entries(payload.prices);
 if(entries.length!==128||entries.some(([sku,value])=>!/^MOES-SH[0-9]{4}$/.test(sku)||typeof value!=='number'||!Number.isFinite(value)||value<=0||value>99999999||Math.abs(value*100-Math.round(value*100))>0.000001))throw Error('El archivo debe contener 128 importes Dealer válidos.');
 const current=new Map();
 for(const p of list)if(String(p.brand).trim().toLowerCase()==='moes'){if(current.has(p.sku))throw Error('SKU MOES duplicado: '+p.sku);current.set(p.sku,p)}
 const updates=new Map(),missing=[],conflicts=[],unchanged=[];
 for(const [sku,price] of entries){const p=current.get(sku);if(!p){missing.push(sku);continue}if(!(p.price>=0)||(p.price>0&&price>p.price)){conflicts.push(sku);continue}if(p.proPrice===price){unchanged.push(sku);continue}updates.set(p.id,price)}
 return {updates,missing,conflicts,unchanged};
}
function openMoesDealerImport(){
 const dialog=el('dialog');dialog.className='v5dialog';const head=el('div');head.className='v5head';head.append(el('h2','Importar precios Dealer MOES'),btn('Cerrar',()=>dialog.close()));
 const body=el('div');body.className='variant-admin';body.append(el('p','Selecciona el archivo JSON privado entregado por CONTROLIA. No se sube a GitHub. Los precios se incorporan a tu borrador administrativo; después usa Guardar y publicar.'));
 const file=el('input');file.type='file';file.accept='.json,application/json';const status=el('p');status.setAttribute('role','status');
 let payload=null;
 const apply=btn('Aplicar precios al borrador',()=>{try{
  if(!payload)return;const result=planMoesDealerImport(products,payload);
  if(!result.updates.size){status.textContent='No hay precios nuevos compatibles para aplicar.';return}
  if(!confirm('¿Aplicar '+result.updates.size+' precios Dealer del archivo privado al borrador?'))return;
  products=products.map(p=>result.updates.has(p.id)?{...p,proPrice:result.updates.get(p.id)}:p);persist();apply.disabled=true;status.textContent=result.updates.size+' precios actualizados en borrador. Publica para aplicar. Sin precio público: '+(result.missing.join(', ')||'ninguno')+'. Conflictos: '+(result.conflicts.join(', ')||'ninguno')+'.';
 }catch(e){status.textContent=e.message}});
 apply.disabled=true;
 file.onchange=async()=>{payload=null;apply.disabled=true;try{const selected=file.files?.[0];if(!selected||selected.size>1000000)throw Error('Selecciona el JSON privado de precios.');const parsed=JSON.parse(await selected.text());if(!dialog.open||file.files?.[0]!==selected)return;const result=planMoesDealerImport(products,parsed);payload=parsed;status.textContent=result.updates.size+' precios para aplicar; '+result.unchanged.length+' ya coinciden; sin precio público: '+(result.missing.join(', ')||'ninguno')+'; conflictos: '+(result.conflicts.join(', ')||'ninguno')+'.';apply.disabled=!result.updates.size}catch(e){status.textContent=e.message}};
 body.append(file,status,apply);dialog.append(head,body);document.body.append(dialog);dialog.addEventListener('close',()=>dialog.remove(),{once:true});dialog.showModal();
}
document.querySelector('.serverbar')?.append(btn('Importar precios Dealer MOES',openMoesDealerImport));
document.querySelector('.serverbar')?.append(btn('Variantes de productos',open));
})();
