/* V22: lightweight rotating hero and owner-only banner editor. */
(()=>{
const cfg=window.CONTROLIA_SERVER?.banners||window.CONTROLIA_DEMO_BANNERS;
const server=window.CONTROLIA_SERVER;
const el=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n};
const btn=(text,fn)=>{const b=el('button',text);b.type='button';b.onclick=fn;return b};
const css=el('style');css.textContent=
'.hero-rotation{position:absolute;z-index:3;bottom:12px;right:17px;display:flex;align-items:center;gap:7px;background:#102237c9;color:#fff;padding:5px 7px;border-radius:4px}.hero-rotation button{color:#fff;background:transparent;border:1px solid #ffffff50;border-radius:3px;min-width:32px;height:34px;padding:4px;font-size:14px}.hero-rotation .slide-dot{min-width:24px;width:24px;border:0;font-size:19px;opacity:.55}.hero-rotation .slide-dot[aria-current=true]{opacity:1}.hero-rotation button:focus-visible{outline:2px solid white;outline-offset:2px}.hero-rotation button:hover{background:#ffffff20}.hero-rotation[hidden]{display:none!important}.hero-v22-photo{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;object-position:center;opacity:0;transition:opacity .65s ease;pointer-events:none;animation:banner-zoom 14s ease-in-out infinite alternate}.hero-v22-photo.visible{opacity:1}.hero-v22-credit{position:absolute;bottom:8px;left:12px;font-size:10px;color:#fff;background:#142a3caa;padding:2px 5px;z-index:2}.hero-v22-active .photo-credit{display:none}.hero-v22-active .heroText,.hero-v22-active .herotext{padding-bottom:70px}.hero-v22-active .heroPhoto{animation:none}.hero-v22-active .heroart .v7logoimg{display:none!important}.banner-editor{display:grid;gap:12px}.banner-editor label{display:grid;gap:4px;font-size:13px}.banner-editor input:not([type=checkbox]),.banner-editor textarea,.banner-editor select{width:100%;padding:8px;border:1px solid #c7d1dc;background:white;color:#22364c;font:inherit}.banner-editor fieldset{border:1px solid #d0d9e4;padding:12px;margin:0;min-width:0;display:grid;gap:10px}.banner-editor .banner-row-buttons{display:flex;gap:8px;flex-wrap:wrap}.banner-editor .banner-row-buttons button{padding:6px 10px}.banner-editor img{width:100%;max-height:120px;object-fit:cover}.banner-editor .primary{margin-top:10px}@keyframes banner-zoom{from{transform:scale(1)}to{transform:scale(1.045)}}@media(max-width:720px){.hero-rotation{right:10px;bottom:10px;gap:3px}.hero-rotation button{min-width:28px;height:32px}.hero-v22-credit{bottom:46px;left:15px}.hero-v22-active .heroText,.hero-v22-active .herotext{padding-bottom:86px}.hero-v22-active .hero{min-height:0}}@media(prefers-reduced-motion:reduce){.hero-v22-photo{animation:none;transition:none}}';
document.head.append(css);
if(server?.admin&&!server.banners)return; // No ofrecer un editor sin API habilitada.
if(server?.admin){
 const d=el('dialog');d.className='v5dialog';const head=el('div');head.className='v5head';const content=el('div'),status=el('p');status.setAttribute('role','status');head.append(el('h2','Banners y campañas'),btn('Cerrar',()=>d.close()));d.append(head,content,status);document.body.append(d);
 const api=async(path,data)=>{const r=await fetch(path,data===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':server.csrf},body:JSON.stringify(data)});const x=await r.json();if(!r.ok)throw Error(x.error||'Error de conexión');return x};
 let state,uploading=0;
 const fresh=()=>({kicker:'',title:'',accent:'',desc:'',cta:'Ver productos',target:'category',value:'Todas',image:'',credit:'',enabled:false,start:'',end:''});
 function draw(){
  content.replaceChildren();const f=el('form');f.className='banner-editor';const field=(parent,title,type,val,change,max)=>{const l=el('label',title),i=el(type==='textarea'?'textarea':'input');if(type!=='textarea')i.type=type;if(type==='checkbox')i.checked=val;else i.value=val;if(max)i.maxLength=max;i.oninput=()=>change(type==='checkbox'?i.checked:i.value);l.append(i);parent.append(l);return i};
  const select=(parent,title,options,val,change)=>{const l=el('label',title),i=el('select');for(const [v,t] of options){const o=el('option',t);o.value=v;i.append(o)}i.value=val;i.onchange=()=>change(i.value);l.append(i);parent.append(l);return i};
  f.append(el('p','Programa las escenas con horario de República Dominicana (UTC−4). Los cambios y fechas se aplican al recargar la tienda. Si no hay banners activos, se conserva la portada original.'));
  const seconds=field(f,'Segundos por escena (5–30)','number',state.data.seconds,v=>state.data.seconds=Number(v));seconds.min=5;seconds.max=30;seconds.required=true;
  state.data.banners.forEach((b,i)=>{
   const box=el('fieldset');box.append(el('legend','Banner '+(i+1)));f.append(box);
   field(box,'Activo','checkbox',b.enabled,v=>b.enabled=v);
   for(const [k,t,n] of [['kicker','Etiqueta',70],['title','Título',70],['accent','Segunda línea',70],['desc','Descripción',240],['cta','Texto del botón',40],['credit','Crédito fotográfico',150]])field(box,t,k==='desc'?'textarea':'text',b[k],v=>b[k]=v,n);
   select(box,'Destino',[['category','Categoría'],['product','Producto'],['offers','Ofertas']],b.target,v=>{b.target=v;b.value=v==='category'?'Todas':'';draw()});
   if(b.target==='category')select(box,'Categoría',[['Todas','Todo el catálogo'],...cats.map(c=>[c.name,c.name])],b.value,v=>b.value=v);
   if(b.target==='product')select(box,'Producto',[['','Seleccionar'],...products.filter(p=>p.active!==false).map(p=>[String(p.id),p.name])],b.value,v=>b.value=v);
   field(box,'Foto (URL HTTPS o archivo del servidor)','text',b.image,v=>b.image=v,500);
   if(b.image&&(b.image.startsWith('https://')||/^\/media\/[a-f0-9]{64}\.jpg$/.test(b.image))){const img=el('img');img.src=b.image;img.alt='Vista previa';img.loading='lazy';box.append(img)}
   const fl=el('label','Subir fotografía JPEG, PNG o WebP'),file=el('input');file.type='file';file.accept='image/jpeg,image/png,image/webp';fl.append(file);box.append(fl);
   file.onchange=async()=>{if(!file.files[0])return;uploading++;status.textContent='Preparando fotografía…';let bitmap;try{if(file.files[0].size>12000000)throw Error('Máximo 12 MB.');bitmap=await createImageBitmap(file.files[0]);const canvas=el('canvas');const ratio=Math.min(1,1400/Math.max(bitmap.width,bitmap.height));canvas.width=Math.max(1,Math.round(bitmap.width*ratio));canvas.height=Math.max(1,Math.round(bitmap.height*ratio));const ctx=canvas.getContext('2d');ctx.fillStyle='white';ctx.fillRect(0,0,canvas.width,canvas.height);ctx.drawImage(bitmap,0,0,canvas.width,canvas.height);let data='';for(let q=.83;q>=.23;q-=.1){data=canvas.toDataURL('image/jpeg',q);if(data.length<=160000)break}if(data.length>160000)throw Error('Foto demasiado grande; recorta o reduce resolución.');const x=await api('/api/admin/photo',{image:data});b.image=x.url;status.textContent='Fotografía cargada. Guarda los banners para publicar.';draw()}catch(e){status.textContent=e.message}finally{bitmap?.close();uploading--}};
   field(box,'Inicio (opcional)','datetime-local',b.start,v=>b.start=v);field(box,'Fin (opcional)','datetime-local',b.end,v=>b.end=v);
   const controls=el('div');controls.className='banner-row-buttons';controls.append(btn('Subir ↑',()=>{if(i>0){[state.data.banners[i-1],state.data.banners[i]]=[b,state.data.banners[i-1]];draw()}}),btn('Bajar ↓',()=>{if(i<state.data.banners.length-1){[state.data.banners[i+1],state.data.banners[i]]=[b,state.data.banners[i+1]];draw()}}),btn('Eliminar',()=>{if(confirm('¿Eliminar este banner?')){state.data.banners.splice(i,1);draw()}}));box.append(controls);
  });
  f.append(btn('Agregar banner',()=>{if(state.data.banners.length<12){state.data.banners.push(fresh());draw()}else status.textContent='Máximo 12 banners.'}));
  const save=el('button','Guardar y publicar banners');save.type='submit';save.className='primary';f.append(save);f.onsubmit=async e=>{e.preventDefault();if(uploading){status.textContent='Espera a que termine la carga.';return}save.disabled=true;try{state=await api('/api/admin/banners',{revision:state.revision,data:state.data});status.textContent='Banners publicados. Recarga la tienda para verlos.';draw()}catch(e){status.textContent=e.message}finally{save.disabled=false}};content.append(f);
 }
 const open=async()=>{d.showModal();content.replaceChildren();status.textContent='Cargando…';try{state=await api('/api/admin/banners');status.textContent='';draw()}catch(e){status.textContent=e.message}};
 const b=btn('Banners y campañas',open);b.className='adbtn';document.querySelector('.serverbar')?.append(b);return;
}
const rows=cfg?.banners||[];
const hero=document.querySelector('.hero');if(!hero||!rows.length)return;
const host=hero.querySelector('.heroart,.heroPhoto'),heading=hero.querySelector('h1'),label=hero.querySelector('.kicker,.eyebrow'),desc=hero.querySelector('.heroText p,.herotext p'),cta=hero.querySelector('.hero-buttons .primary,.hero-actions .primary');if(!host||!heading||!label||!desc||!cta)return;
hero.classList.add('hero-v22-active');hero.setAttribute('aria-label','Portada comercial');
const credit=el('span');credit.className='hero-v22-credit';hero.append(credit);
const controls=el('div');controls.className='hero-rotation';controls.setAttribute('aria-label','Controles de portada');
const prev=btn('‹',()=>manual(index-1));prev.setAttribute('aria-label','Banner anterior');
const next=btn('›',()=>manual(index+1));next.setAttribute('aria-label','Banner siguiente');
const pause=btn('Ⅱ',()=>{paused=!paused;syncPause();schedule()});
const dots=rows.map((r,i)=>{const b=btn('•',()=>manual(i));b.className='slide-dot';b.setAttribute('aria-label','Banner '+(i+1)+': '+r.title);return b});controls.append(prev,...dots,next,pause);controls.hidden=rows.length<2;hero.append(controls);
const reduced=matchMedia('(prefers-reduced-motion: reduce)');let paused=reduced.matches,hover=false,focus=false,index=0,timer,seq=0,activeImg=null,startX=null;
function syncPause(){pause.textContent=paused?'▶':'Ⅱ';pause.setAttribute('aria-label',paused?'Reproducir carrusel':'Pausar carrusel');pause.setAttribute('aria-pressed',String(paused))}
function schedule(){clearTimeout(timer);if(!paused&&!hover&&!focus&&!document.hidden&&rows.length>1)timer=setTimeout(()=>{show(index+1);schedule()},cfg.seconds*1000)}
function show(n){index=(n+rows.length)%rows.length;const b=rows[index],token=++seq;label.textContent=b.kicker;heading.replaceChildren(document.createTextNode(b.title));if(b.accent){const em=el('em',b.accent);heading.append(el('br'),em)}desc.textContent=b.desc;cta.textContent=b.cta+' →';cta.removeAttribute('data-cat');credit.textContent=b.credit?'Foto: '+b.credit:'';credit.hidden=!b.credit;dots.forEach((d,i)=>d.setAttribute('aria-current',String(i===index)));
 const im=el('img');im.className='hero-v22-photo';im.alt='';im.referrerPolicy='no-referrer';im.onload=()=>{if(token!==seq)return;host.append(im);requestAnimationFrame(()=>requestAnimationFrame(()=>im.classList.add('visible')));const old=activeImg;activeImg=im;if(old){old.classList.remove('visible');setTimeout(()=>old.remove(),750)}};
 im.onerror=()=>{if(token===seq){if(activeImg){activeImg.remove();activeImg=null}credit.hidden=true}};
 im.src=b.image;
}
function manual(n){show(n);schedule()}
cta.onclick=e=>{e.preventDefault();e.stopPropagation();const b=rows[index];if(b.target==='product'&&server){detail(Number(b.value));return}if(b.target==='offers'&&server){document.getElementById('offershero')?.click();return}const value=b.value==='Seguridad Electrónica'&&!server?'Seguridad electrónica':b.value;if(server)go(value||'Todas');else choose(value||'Todas')};
hero.addEventListener('mouseenter',()=>{hover=true;schedule()});hero.addEventListener('mouseleave',()=>{hover=false;schedule()});hero.addEventListener('focusin',()=>{focus=true;schedule()});hero.addEventListener('focusout',e=>{if(!hero.contains(e.relatedTarget)){focus=false;schedule()}});
hero.addEventListener('touchstart',e=>{startX=e.touches[0]?.clientX??null},{passive:true});hero.addEventListener('touchend',e=>{if(startX!==null&&e.changedTouches[0]){const dx=e.changedTouches[0].clientX-startX;if(Math.abs(dx)>55)manual(index+(dx<0?1:-1))}startX=null},{passive:true});document.addEventListener('visibilitychange',schedule);reduced.addEventListener('change',e=>{if(e.matches){paused=true;syncPause();schedule()}});
syncPause();show(0);schedule();
})();
