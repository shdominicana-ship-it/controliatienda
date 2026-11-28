/* V15: site administration and public presentation. */
if(window.CONTROLIA_SERVER?.site)(()=>{
const el=(tag,t)=>{const n=document.createElement(tag);if(t!==undefined)n.textContent=t;return n};
const btn=(t,fn)=>{const b=el('button',t);b.type='button';b.className='adbtn';b.onclick=fn;return b};
const api=async(path,data)=>{const r=await fetch(path,data===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':serverMode.csrf||''},body:JSON.stringify(data)});const x=await r.json();if(!r.ok)throw Error(x.error||'Error de conexión');return x};
const labels={warranty:'Garantía y soporte',returns:'Cambios y devoluciones',privacy:'Política de privacidad',cookies:'Política de cookies',delivery:'Entregas',terms:'Términos y condiciones'};
const flags={categories:'Tarjetas de categorías',navigation_offers:'Acceso a ofertas en menú y portada',favorites:'Acceso a favoritos',compare:'Comparador de productos',quotes:'Cotizaciones preliminares',campaigns:'Banners de campañas programadas',registration:'Permitir nuevas cuentas'};
const social={instagram:'Instagram',facebook:'Facebook',youtube:'YouTube',tiktok:'TikTok'};
let state=serverMode.site;
function dialog(t){const d=el('dialog');d.className='v5dialog';const h=el('div');h.className='v5head';h.append(el('h2',t),btn('Cerrar',()=>d.close()));d.append(h);document.body.append(d);return d}
function contrast(hex){const c=[1,3,5].map(i=>parseInt(hex.slice(i,i+2),16)/255).map(v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4);return .2126*c[0]+.7152*c[1]+.0722*c[2]>.179?'#101d32':'#ffffff'}
if(!serverMode.admin){
 const c=state.data;document.title=c.seo_title||identity.name+' | Tienda online';
 const root=document.documentElement; if(c.accent)root.style.setProperty('--blue',c.accent);
 const css=el('style');const accent=c.accent||identity.color;
 css.textContent='header{background:'+c.header+'}header .word,header .word small,header .headbtn,header .navbtn{color:'+contrast(c.header)+'}footer{background:'+c.footer+'}footer .word,footer .word small,footer h3,footer p,footer button,footer a,footer .footbottom{color:'+contrast(c.footer)+'!important}.productinfo .add,.cartbottom .primary{color:'+contrast(accent)+'}'+(!c.flags.categories?'#categories{display:none!important}#categories~.brandstrip{margin-top:0}':'')+(!c.flags.navigation_offers?'#offersnav,#offershero{display:none!important}':'')+(!c.flags.favorites?'#favbtn,[data-fav]{display:none!important}':'')+(!c.flags.compare?'#compareopen,.compare-toggle{display:none!important}':'')+(!c.flags.quotes?'#quoteopen{display:none!important}':'')+(!c.flags.campaigns?'section[aria-label="Campañas vigentes"]{display:none!important}':'');
 document.head.append(css);
 function menu(){
  const containers=[['nav','.navitem'],['categories','button[data-cat]'],['footcats','button[data-cat]']];
  for(const [id,selector] of containers){const host=$(id);if(!host)continue;const nodes=Array.from(host.querySelectorAll(':scope > '+selector));const name=n=>n.dataset.cat||n.querySelector('[data-cat]')?.dataset.cat;
   nodes.sort((a,b)=>{const rank=n=>{const i=c.menu_order.indexOf(name(n));return i<0?999:i};return rank(a)-rank(b)});
   for(const n of nodes){n.style.display=c.hidden_menu.includes(name(n))?'none':'';if(id==='nav')host.insertBefore(n,$('offersnav'));else host.append(n)}
  }
 }
 const oldNav=rebuildNav;rebuildNav=function(){oldNav();menu()};menu();
 const info=document.querySelector('.footergrid>div:last-child');if(info){
  const links=el('div');links.style.cssText='display:grid;gap:7px;margin-top:14px';
  for(const [k,label] of Object.entries(labels)){if(['warranty','privacy','cookies'].includes(k)||!c.policies[k])continue;const b=btn(label,()=>{const d=dialog(label);const p=el('p',c.policies[k]);p.style.whiteSpace='pre-wrap';d.append(p);d.addEventListener('close',()=>d.remove(),{once:true});d.showModal()});links.append(b)}
  if(c.faq.length)links.append(btn('Preguntas frecuentes',()=>{const d=dialog('Preguntas frecuentes');for(const q of c.faq){const r=el('details');r.append(el('summary',q.question),el('p',q.answer));d.append(r)}d.addEventListener('close',()=>d.remove(),{once:true});d.showModal()}));
  for(const [k,label] of Object.entries(social)){if(!c.socials[k])continue;const a=el('a',label);a.href=c.socials[k];a.target='_blank';a.rel='noopener noreferrer';links.append(a)}info.append(links);
 }
 return;
}
const d=dialog('Centro de configuración · V15');const body=el('div'),msg=el('p');msg.setAttribute('role','status');d.append(body,msg);
const field=(f,t,type='text',value='',max=0)=>{const l=el('label',t);const i=type==='textarea'?el('textarea'):el('input');if(type!=='textarea')i.type=type;else i.rows=6;if(type==='checkbox')i.checked=value;else i.value=value;if(max)i.maxLength=max;l.append(i);f.append(l);return i};
function editor(){
 const x=state.data;body.replaceChildren();msg.textContent='';
 const quick=el('div');quick.className='v5toolbar';
 for(const [key,title] of [['design','Identidad y logo'],['content','Portada y campañas'],['taxonomy','Categorías y marcas'],['settings','Contacto y pago al recibir']])quick.append(btn(title,()=>{d.close();document.querySelector('[data-v7nav="'+key+'"]')?.click()}));
 body.append(el('p','Los editores anteriores mantienen su funcionamiento y requieren Guardar y publicar. Esta configuración adicional se guarda directamente en el servidor.'),quick);
 const form=el('form');form.className='orderform';const section=t=>form.append(el('h3',t));
 section('Apariencia y SEO');const title=field(form,'Título SEO','text',x.seo_title,100),description=field(form,'Descripción SEO','textarea',x.seo_description,300),custom=field(form,'Usar color de acento alternativo','checkbox',!!x.accent),accent=field(form,'Color de acento','color',x.accent||identity.color),header=field(form,'Color de encabezado','color',x.header),footer=field(form,'Color de pie de página','color',x.footer);
 form.append(el('p','La tienda piloto mantiene noindex. El color alternativo sustituye el color de identidad en la tienda pública.'));
 section('Visibilidad y registro');const checks={};for(const [k,t] of Object.entries(flags))checks[k]=field(form,t,'checkbox',x.flags[k]);
 form.append(el('p','Los accesos de favoritos, comparación, cotización y campañas solo se ocultan visualmente. Ocultar campañas no desactiva los descuentos. Deshabilitar registro sí impide cuentas nuevas; las existentes siguen activas. Pago al recibir y asistente conservan sus controles propios.'));
 section('Orden y visibilidad del menú');const menu=el('div');form.append(menu);const known=cats.map(c=>c.name),ordered=[...x.menu_order.filter(k=>known.includes(k)),...known.filter(k=>!x.menu_order.includes(k))],hidden=new Set(x.hidden_menu);
 const draw=()=>{menu.replaceChildren();ordered.forEach((k,i)=>{const r=el('div');r.className='v5toolbar';const l=el('label'),b=el('input');b.type='checkbox';b.checked=!hidden.has(k);b.onchange=()=>b.checked?hidden.delete(k):hidden.add(k);l.append(b,el('span',k));r.append(l,btn('↑',()=>{if(i>0){[ordered[i-1],ordered[i]]=[ordered[i],ordered[i-1]];draw()}}),btn('↓',()=>{if(i<ordered.length-1){[ordered[i+1],ordered[i]]=[ordered[i],ordered[i+1]];draw()}}));menu.append(r)})};draw();form.append(el('p','Ocultar una categoría del menú no despublica sus productos. Para hacerlo, utiliza Productos e inventario.'));
 section('Redes sociales');const socials={};for(const [k,t] of Object.entries(social))socials[k]=field(form,t+' (URL HTTPS)','url',x.socials[k],500);
 section('Tienda y soporte técnico');const address=field(form,'Dirección física','text',x.address,300),support=field(form,'WhatsApp de soporte (código de país)','tel',x.support_whatsapp,20);
 section('Políticas comerciales');form.append(el('p','Introduce únicamente condiciones reales aprobadas. Las políticas vacías no se muestran.'));const policies={},policiesEn={};for(const [k,t] of Object.entries(labels)){policies[k]=field(form,t+' (ES)','textarea',x.policies[k],12000);policiesEn[k]=field(form,t+' (EN)','textarea',x.policies_en[k],12000)}
 section('Preguntas frecuentes');const faqBox=el('div'),rows=[];form.append(faqBox);
 function addFAQ(q={question:'',answer:''}){if(rows.length>=30)return;const r=el('div');r.className='adbox';const question=field(r,'Pregunta','text',q.question,200),answer=field(r,'Respuesta','textarea',q.answer,2000);const item={question,answer};rows.push(item);r.append(btn('Eliminar pregunta',()=>{rows.splice(rows.indexOf(item),1);r.remove()}));faqBox.append(r)}
 x.faq.forEach(addFAQ);form.append(btn('Añadir pregunta',()=>addFAQ()));
 const save=el('button','Guardar y publicar configuración');save.type='submit';save.className='primary';form.append(save);
 form.onsubmit=async e=>{e.preventDefault();if(dirty){msg.textContent='Publica primero los cambios pendientes del catálogo.';return}save.disabled=true;try{const data={address:address.value,support_whatsapp:support.value.replace(/[+()\s-]/g,''),policies_en:Object.fromEntries(Object.entries(policiesEn).map(([k,v])=>[k,v.value])),seo_title:title.value,seo_description:description.value,accent:custom.checked?accent.value:'',header:header.value,footer:footer.value,flags:Object.fromEntries(Object.entries(checks).map(([k,v])=>[k,v.checked])),socials:Object.fromEntries(Object.entries(socials).map(([k,v])=>[k,v.value])),policies:Object.fromEntries(Object.entries(policies).map(([k,v])=>[k,v.value])),faq:rows.map(r=>({question:r.question.value,answer:r.answer.value})),menu_order:ordered,hidden_menu:ordered.filter(k=>hidden.has(k))};state=await api('/api/admin/site',{revision:state.revision,data});msg.textContent='Configuración publicada. Abre la tienda en otra pestaña para comprobar.'}catch(err){msg.textContent=err.message}finally{save.disabled=false}};
 body.append(form);
}
async function open(){d.showModal();body.replaceChildren(el('p','Cargando…'));try{state=await api('/api/admin/site');editor()}catch(e){msg.textContent=e.message}}
document.querySelector('.serverbar')?.append(btn('Configuración web',open));
})();
