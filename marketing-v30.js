/* V30: opt-in aggregate counts. No third-party scripts in pilot. */
(()=>{
const server=window.CONTROLIA_SERVER;if(!server?.marketing)return;
const el=(tag,t)=>{const n=document.createElement(tag);if(t!==undefined)n.textContent=t;return n};
const btn=(t,fn)=>{const b=el('button',t);b.type='button';b.className='adbtn';b.onclick=fn;return b};
const api=async(path,data)=>{const r=await fetch(path,data===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':server.csrf||''},body:JSON.stringify(data)});const x=await r.json();if(!r.ok)throw Error(x.error||'Error de conexión');return x};
const css=el('style');css.textContent='.marketing-preferences{position:fixed;z-index:80;bottom:16px;left:16px;width:min(410px,calc(100vw - 32px));padding:16px;background:white;color:#081a39;border:1px solid #c9d5e0;box-shadow:0 5px 18px #081a3933;border-radius:10px}.marketing-preferences p{font-size:13px;line-height:1.5}.marketing-preferences button{margin:4px}.marketing-preferences[hidden]{display:none!important}.marketing-counts{display:grid;grid-template-columns:repeat(auto-fit,minmax(135px,1fr));gap:8px;margin:10px 0}.marketing-counts article{border:1px solid #c9d5e0;padding:12px}.marketing-counts strong{font-size:22px;display:block;color:#0755a6}.marketing-config label{display:grid;gap:5px;margin:8px 0}.marketing-config input:not([type=checkbox]),.marketing-config textarea{padding:8px;width:100%;border:1px solid #b8c8d7;background:#fff;color:#081a39}';document.head.append(css);
if(server.admin){
 const d=el('dialog');d.className='v5dialog';const h=el('div');h.className='v5head';h.append(el('h2','Marketing y SEO'),btn('Cerrar',()=>d.close()));const body=el('div'),msg=el('p');msg.setAttribute('role','status');d.append(h,body,msg);document.body.append(d);
 async function refresh(){body.replaceChildren();msg.textContent='Cargando…';try{
  const x=await api('/api/admin/marketing');let state=x.config;msg.textContent='';
  body.append(el('h3','Últimos 30 días · eventos agregados'),el('p','No son visitantes únicos ni conversiones verificadas. Se cuentan únicamente eventos de navegadores que aceptan medición. Los pedidos entregados se calculan aparte.'));
  const grid=el('div');grid.className='marketing-counts';for(const [k,t] of [['page_view','Vistas de página'],['product_view','Vistas de producto'],['add_to_cart','Añadidos al carrito'],['checkout_open','Inicio de pedido'],['order_requested','Confirmaciones de solicitud']]){const card=el('article');card.append(el('span',t),el('strong',String(x.report.counts[k]||0)));grid.append(card)}body.append(grid,el('h3','Productos vendidos · histórico'));
  if(!x.report.ranking.length)body.append(el('p','Todavía no hay productos entregados y cobrados.'));
  else for(const p of x.report.ranking.slice(0,20))body.append(el('p',p.name+' · '+p.units+' unidades'));
  const f=el('form');f.className='marketing-config';const inputs={};
  for(const [k,t,type] of [['internal','Activar medición interna voluntaria','checkbox'],['bestsellers','Mostrar orden por más vendidos','checkbox'],['seo_title_en','Título SEO en inglés','text'],['seo_description_en','Descripción SEO en inglés','textarea'],['social_image','Imagen social HTTPS (opcional)','url'],['ga_id','ID Google Analytics 4 (G-...)','text'],['meta_id','ID Meta Pixel','text']]){
   const l=el('label',t),i=el(type==='textarea'?'textarea':'input');if(type!=='textarea')i.type=type;if(type==='checkbox')i.checked=state.data[k];else i.value=state.data[k];l.append(i);f.append(l);inputs[k]=i
  }
  f.append(el('p','Los identificadores externos se guardan, pero no se cargan Google Analytics ni Meta Pixel en esta versión. El sitio piloto permanece bloqueado para indexación. Configura SEO en español desde Configuración web.'));
  const save=el('button','Guardar marketing');save.type='submit';save.className='primary';f.append(save);body.append(f,btn('Actualizar estadísticas',refresh));
  f.onsubmit=async e=>{e.preventDefault();save.disabled=true;try{state=await api('/api/admin/marketing',{revision:state.revision,data:Object.fromEntries(Object.entries(inputs).map(([k,i])=>[k,i.type==='checkbox'?i.checked:i.value.trim()]))});msg.textContent='Configuración guardada. Recarga la tienda.'}catch(err){msg.textContent=err.message}finally{save.disabled=false}}
 }catch(e){msg.textContent=e.message}}
 document.querySelector('.serverbar')?.append(btn('Marketing y SEO',()=>{d.showModal();refresh()}));return;
}
const config=server.marketing,en=document.documentElement.lang==='en',L=(es,eng)=>en?eng:es;
if(config.bestsellers.length){const o=el('option',L('Más vendidos','Best sellers'));o.value='bestsellers';document.getElementById('sort')?.append(o)}
if(en&&config.seo_title_en)document.title=config.seo_title_en;
const key='controlia-measurement-v30';let consent='';try{consent=localStorage.getItem(key)||''}catch{}
let counted=false;
function event(name){if(config.internal&&consent==='yes')fetch('/api/marketing/event',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({event:name,consent:true}),keepalive:true}).catch(()=>{})}
window.CONTROLIA_METRIC=event;
function pageView(){if(!counted&&consent==='yes'&&config.internal){counted=true;event('page_view')}}
if(config.internal){
 const panel=el('section');panel.className='marketing-preferences';panel.dataset.noTranslate='1';panel.setAttribute('aria-label',L('Preferencias de medición','Measurement preferences'));
 panel.append(el('strong',L('Privacidad y medición','Privacy and measurement')),el('p',L('Podemos contar visitas y acciones de compra de forma agregada, sin guardar identificadores de visitante. Es opcional. No activamos publicidad ni rastreadores externos.','We can count visits and shopping actions in aggregate, without storing visitor identifiers. This is optional. No advertising or third-party trackers are enabled.')));
 function choice(v){consent=v;try{localStorage.setItem(key,v)}catch{}panel.hidden=true;pageView()}
 const deny=btn(L('Solo esenciales','Essential only'),()=>choice('no')),allow=btn(L('Aceptar medición','Allow measurement'),()=>choice('yes'));panel.append(deny,allow);panel.hidden=consent==='yes'||consent==='no';document.body.append(panel);
 const pref=btn(L('Preferencias de cookies','Cookie preferences'),()=>{panel.hidden=false;deny.focus()});pref.dataset.noTranslate='1';document.querySelector('.store-footer-extra>div:nth-child(2)')?.append(pref);pageView();
}
})();
