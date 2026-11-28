/* Verified reviews; customer rating is immutable for administrators. */
(()=>{
const server=window.CONTROLIA_SERVER;if(!server)return;
const el=(tag,t)=>{const n=document.createElement(tag);if(t!==undefined)n.textContent=t;return n};
const btn=(t,fn)=>{const b=el('button',t);b.type='button';b.className='adbtn';b.onclick=fn;return b};
const api=async(path,data,csrf=server.csrf||'')=>{const r=await fetch(path,data===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},body:JSON.stringify(data)});const x=await r.json();if(!r.ok)throw Error(x.error||'Error de conexión');return x};
const css=el('style');css.textContent='.review-section{border-top:1px solid #d6dce2;margin-top:20px;padding-top:16px}.review-card{border:1px solid #d6dce2;padding:12px;margin:10px 0;overflow-wrap:anywhere}.review-card p{white-space:pre-wrap}.review-stars{color:#a64a04;font-weight:700}.review-form{display:grid;gap:9px}.review-form label{display:grid;gap:5px}.review-form input:not([type=checkbox]),.review-form select,.review-form textarea{width:100%;padding:8px;border:1px solid #b8c8d7;background:#fff;color:#081a39}.review-original{background:#f5f7fa;padding:10px}.review-form textarea{min-height:80px}';document.head.append(css);
const stars=n=>'★'.repeat(n)+'☆'.repeat(5-n)+' · '+n+'/5';
const field=(f,label,type,value='',required=true)=>{const l=el('label',label),i=el(type==='textarea'?'textarea':'input');if(type!=='textarea')i.type=type;if(type==='checkbox')i.checked=!!value;else i.value=value;i.required=required;l.append(i);f.append(l);return i};
function select(f,label,options,value){const l=el('label',label),i=el('select');i.setAttribute('aria-label',label);for(const [v,t] of options){const o=el('option',t);o.value=v;i.append(o)}i.value=value;l.append(i);f.append(l);return i}
function dialog(title){const d=el('dialog');d.className='v5dialog';const h=el('div');h.className='v5head';const body=el('div'),msg=el('p');msg.setAttribute('role','status');h.append(el('h2',title),btn('Cerrar',()=>d.close()));d.append(h,body,msg);document.body.append(d);return {d,body,msg}}
function submit(f,t){const b=el('button',t);b.className='primary';b.type='submit';f.append(b);return b}
if(server.admin){
 const {d,body,msg}=dialog('Opiniones y valoraciones');let filter='all';
 async function refresh(){body.replaceChildren();msg.textContent='Cargando…';try{
 const rows=await api('/api/admin/reviews');msg.textContent='';body.append(el('p','Puedes corregir textos, ocultar información personal, publicar u ocultar opiniones y responder al comprador. Las estrellas originales no se modifican. Las ediciones se identifican en la tienda.'));
 const toolbar=el('div');const choice=select(toolbar,'Estado',[['all','Todas'],['pending','Pendientes'],['published','Publicadas'],['hidden','Ocultas']],filter);choice.onchange=()=>{filter=choice.value;refresh()};body.append(toolbar);
 for(const r of rows.filter(r=>filter==='all'||r.status===filter)){
 const card=el('details');card.className='review-card';card.append(el('summary',r.identity[0]+' · '+r.original.rating+'/5 · '+r.status),el('p','Alias: '+r.alias));
 const orig=el('div');orig.className='review-original';orig.append(el('strong','Opinión original · '+stars(r.original.rating)),el('p',r.original.comment));card.append(orig);
 const f=el('form');f.className='review-form';
 const status=select(f,'Visibilidad',[['pending','Pendiente'],['published','Publicada'],['hidden','Oculta']],r.status);
 const comment=field(f,'Texto público','textarea',r.comment);comment.maxLength=1500;
 const reply=field(f,'Respuesta de CONTROLIA','textarea',r.reply,false);reply.maxLength=1500;
 const reason=field(f,'Motivo de edición u ocultación','text','',false);reason.maxLength=300;
 const save=submit(f,'Guardar opinión');card.append(f);
 f.onsubmit=async e=>{e.preventDefault();save.disabled=true;try{await api('/api/admin/reviews',{id:r.id,revision:r.revision,status:status.value,comment:comment.value,reply:reply.value,reason:reason.value});await refresh();msg.textContent='Opinión actualizada.'}catch(err){msg.textContent=err.message}finally{save.disabled=false}};
 const hist=el('details');hist.append(el('summary','Historial de cambios'));for(const a of r.audit)hist.append(el('p',new Date(a.at*1000).toLocaleString('es-DO')+' · '+a.data.status+' · '+a.data.comment+' · '+a.data.reason));card.append(hist);body.append(card)
 }if(!rows.length)body.append(el('p','Todavía no hay opiniones.'));
 }catch(err){msg.textContent=err.message}}
 document.querySelector('.serverbar')?.append(btn('Opiniones y valoraciones',()=>{d.showModal();refresh()}));return;
}
const en=document.documentElement.lang==='en',L=(es,eng)=>en?eng:es;
window.CONTROLIA_REVIEW=async(credentials,csrf='')=>{
 const {d,body,msg}=dialog(L('Valorar compra','Review purchase'));d.dataset.noTranslate='1';d.addEventListener('close',()=>d.remove(),{once:true});d.showModal();msg.textContent=L('Cargando…','Loading…');
 try{const items=await api('/api/reviews/eligible',credentials,csrf);msg.textContent='';if(!items.length){body.append(el('p',L('No hay productos entregados pendientes de valoración.','No delivered products awaiting review.')));return}
 const f=el('form');f.className='review-form';const product=select(f,L('Producto','Product'),items.map(i=>[String(i.id),i.name]),String(items[0].id));const rating=select(f,L('Valoración','Rating'),Array.from({length:5},(_,i)=>[String(5-i),stars(5-i)]),'5');const alias=field(f,L('Alias público (no uses datos personales)','Public nickname (avoid personal details)'),'text');alias.maxLength=50;
 const comment=field(f,L('Tu opinión','Your review'),'textarea');comment.maxLength=1500;
 const consent=field(f,L('Autorizo publicar mi alias y opinión','I authorize publishing my nickname and review'),'checkbox',false);
 const b=submit(f,L('Enviar opinión','Submit review'));body.append(f);
 f.onsubmit=async e=>{e.preventDefault();b.disabled=true;try{await api('/api/reviews/submit',{...credentials,product_id:Number(product.value),rating:Number(rating.value),alias:alias.value,comment:comment.value,consent:consent.checked},csrf);body.replaceChildren(el('p',L('Gracias. Tu opinión está pendiente de revisión.','Thank you. Your review is awaiting moderation.')))}catch(err){msg.textContent=err.message}finally{b.disabled=false}}
 }catch(e){msg.textContent=e.message}
};
const previous=detail;detail=function(id){
 previous(id);const host=document.getElementById('modalcontent');if(!host)return;
 const section=el('section');section.className='review-section';section.dataset.noTranslate='1';section.append(el('h3',L('Opiniones de compradores','Buyer reviews')));host.append(section);
 api('/api/reviews?id='+encodeURIComponent(id)).then(r=>{
 if(!section.isConnected)return;
 if(r.family)section.append(el('p',L('Opiniones de las variantes visibles de este modelo. Cada opinión indica la combinación comprada.','Reviews for visible variants of this model. Each review identifies the purchased combination.')));
 if(!r.count){section.append(el('p',L('Aún no hay opiniones publicadas.','No published reviews yet.')));return}
 const score=el('p',r.average.toFixed(1)+'/5 · '+r.count+' '+L('opiniones','reviews'));score.className='review-stars';section.append(score);
 for(const v of r.reviews){const c=el('article');c.className='review-card';c.append(el('strong',v.alias+' · '+stars(v.rating)),el('p',L('Compra verificada','Verified purchase')),el('p',v.comment));if(v.variant){const variant=el('small',L('Variante comprada: ','Purchased variant: ')+Object.entries(v.variant).map(([k,val])=>k+': '+val).join(' · '));c.insertBefore(variant,c.lastChild)}if(v.edited)c.append(el('small',L('Texto editado por moderación','Text edited by moderator')));if(v.reply)c.append(el('p','CONTROLIA: '+v.reply));section.append(c)}
 }).catch(()=>section.append(el('p',L('Opiniones no disponibles.','Reviews unavailable.'))));
};
})();
