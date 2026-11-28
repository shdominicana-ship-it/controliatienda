/* CONTROLIA advisor V34A. Compatibility never inferred from a shared protocol. */
(()=>{
const server=window.CONTROLIA_SERVER;if(!server)return;
const el=(tag,t)=>{const n=document.createElement(tag);if(t!==undefined)n.textContent=t;return n};
const btn=(t,fn)=>{const b=el('button',t);b.type='button';b.className='adbtn';b.onclick=fn;return b};
const en=document.documentElement.lang==='en',L=(es,eng)=>en?eng:es;
const api=async(path,data)=>{const r=await fetch(path,data===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':server.csrf||''},body:JSON.stringify(data)});const x=await r.json();if(!r.ok)throw Error(x.error||'Error de conexión');return x};
const d=el('dialog');d.className='v5dialog';d.dataset.noTranslate='1';const head=el('div');head.className='v5head';const close=btn('×',()=>d.close());close.className='close';close.setAttribute('aria-label',L('Cerrar','Close'));head.append(el('h2',server.admin?'Asesor CONTROLIA · Compatibilidad':L('Asesor CONTROLIA','CONTROLIA Advisor')),close);const body=el('div'),msg=el('p');msg.setAttribute('role','status');d.append(head,body,msg);document.body.append(d);
const css=el('style');css.textContent='.smart-advisor-form{display:grid;gap:12px}.smart-advisor-form label{display:grid;gap:5px;font-weight:600;font-size:13px}.smart-advisor-form select,.smart-advisor-form input:not([type=checkbox]),.smart-advisor-form textarea{width:100%;min-width:0;padding:10px;border:1px solid #bac8d3;border-radius:6px;background:white;color:#081a39;font:inherit}.smart-advisor-options{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:14px 0}.smart-advisor-options button{padding:14px;border:1px solid #b8c8d7;border-radius:8px;background:white;color:#0755a6;font-weight:700;text-align:left}.smart-advisor-result,.smart-advisor-rule{border:1px solid #d6dce2;border-radius:8px;padding:14px;margin:12px 0}.smart-advisor-result h3{margin:0 0 8px}.smart-advisor-result a{color:#0755a6}.smart-advisor-rule summary{cursor:pointer;font-weight:600}.smart-advisor-menu{font:inherit;font-weight:700;color:#0755a6!important;background:transparent;border:0;padding:10px;white-space:nowrap}';document.head.append(css);
const statusLabels={compatible:L('Compatibilidad documentada','Documented compatibility'),requires:L('Requisitos adicionales','Additional requirements'),incompatible:L('No compatible en el uso indicado','Not compatible for this use'),unknown:L('Compatibilidad por confirmar','Compatibility unconfirmed')};
function input(parent,label,type,value=''){const l=el('label',label),i=el(type==='textarea'?'textarea':'input');if(type!=='textarea')i.type=type;if(type==='checkbox')i.checked=!!value;else i.value=value;l.append(i);parent.append(l);return i}
function select(parent,label,options,value=''){const l=el('label',label),s=el('select');s.setAttribute('aria-label',label);for(const [v,t] of options){const o=el('option',t);o.value=v;s.append(o)}s.value=value;l.append(s);parent.append(l);return s}
const label=p=>[p.brand,p.model||p.name,p.sku,p.variant_options?Object.values(p.variant_options).join(' · '):''].filter(Boolean).join(' · ');
const options=ps=>[['',L('Seleccionar modelo','Select model')],...ps.map(p=>[String(p.id),label(p)])];
function open(){if(!d.open)d.showModal();msg.textContent='';body.replaceChildren()}
if(server.admin){
 let cfg;const ps=()=>server.data['nexora-products-v2'].filter(p=>!p.variant_template_hidden);
 async function admin(){open();msg.textContent='Cargando…';try{cfg=await api('/api/admin/smart-advisor');drawAdmin()}catch(e){msg.textContent=e.message}}
 function drawAdmin(){
 body.replaceChildren();msg.textContent='';const form=el('div');form.className='smart-advisor-form';body.append(el('p','Registra combinaciones de dos referencias verificadas. Indica el uso exacto, el modo de operación, las condiciones y una fuente técnica. El sistema no deduce compatibilidad por protocolo o marca.'));
 const enabled=input(form,'Mostrar Asesor CONTROLIA','checkbox',cfg.data.enabled);const saveEnabled=btn('Guardar visibilidad',()=>save({...cfg.data,enabled:enabled.checked}));form.append(saveEnabled);body.append(form);
 const list=el('div');body.append(el('h3','Reglas técnicas registradas'),list);
 const pmap=new Map(ps().map(p=>[p.id,p]));
 for(const r of cfg.data.rules){const row=el('details');row.className='smart-advisor-rule';row.append(el('summary',(pmap.has(r.a)?label(pmap.get(r.a)):'Referencia retirada')+' + '+(pmap.has(r.b)?label(pmap.get(r.b)):'Referencia retirada')+' · '+statusLabels[r.status]),el('p',r.scope),el('p',r.conditions),el('p','Última revisión: '+new Date(r.checked*1000).toLocaleDateString('es-DO')),btn('Editar / volver a verificar',()=>edit(r)),btn('Eliminar regla',()=>{if(confirm('¿Eliminar esta regla de compatibilidad?'))save({...cfg.data,rules:cfg.data.rules.filter(x=>x!==r)})}));list.append(row)}
 if(!cfg.data.rules.length)list.append(el('p','No hay reglas verificadas. Las consultas mostrarán compatibilidad por confirmar.'));
 const editor=el('div');body.append(btn('Nueva regla técnica',()=>edit()),editor);
 function edit(r){
 editor.replaceChildren();const f=el('form');f.className='smart-advisor-form';editor.append(f);f.append(el('h3',r?'Editar regla':'Nueva regla'));
 const a=select(f,'Referencia A',options(ps()),r?String(r.a):''),b=select(f,'Referencia B',options(ps()),r?String(r.b):'');a.disabled=b.disabled=!!r;
 const status=select(f,'Resultado técnico',Object.keys(statusLabels).filter(x=>x!=='unknown').map(k=>[k,statusLabels[k]]),r?.status||'requires');
 const scope=input(f,'Uso y modo de operación verificados','text',r?.scope||'');scope.required=true;scope.maxLength=400;
 const conditions=input(f,'Condiciones, dependencias y limitaciones','textarea',r?.conditions||'');conditions.required=true;conditions.maxLength=1000;
 const evidence=input(f,'Enlace HTTPS a ficha, manual o evidencia','url',r?.evidence||'');evidence.required=true;evidence.maxLength=500;
 const verified=input(f,'Confirmo haber revisado esta combinación y su evidencia técnica','checkbox');verified.required=true;
 const sb=el('button','Guardar regla técnica');sb.type='submit';sb.className='primary';f.append(sb);
 f.onsubmit=e=>{e.preventDefault();if(!verified.checked)return;const next={a:Number(a.value),b:Number(b.value),status:status.value,scope:scope.value,conditions:conditions.value,evidence:evidence.value,reverify:true};save({...cfg.data,rules:[...cfg.data.rules.filter(x=>x!==r),next]})};
 editor.scrollIntoView({block:'nearest'});
 }
 }
 async function save(data){if(dirty){msg.textContent='Publica primero los cambios del catálogo y vuelve a abrir el asesor.';return}try{cfg=await api('/api/admin/smart-advisor',{revision:cfg.revision,data});drawAdmin();msg.textContent='Configuración guardada.'}catch(e){msg.textContent=e.message}}
 document.querySelector('.serverbar')?.append(btn('Asesor CONTROLIA',admin));return;
}
if(!server.smart_advisor_enabled)return;
function home(){open();body.append(el('p',L('Cuéntanos qué deseas hacer. Te ayudamos a identificar los requisitos antes de comprar.','Tell us what you want to do. We help identify requirements before you buy.')));
 const choices=el('div');choices.className='smart-advisor-options';
 for(const [t,fn] of [[L('Domótica','Smart home'),()=>guide('home')],[L('Audio','Audio'),()=>guide('audio')],[L('Comprobar compatibilidad','Check compatibility'),()=>check()]])choices.append(btn(t,fn));body.append(choices,el('p',L('Las recomendaciones guiadas están en desarrollo. Puedes verificar dos modelos del catálogo mediante registros técnicos revisados.','Guided recommendations are under development. Check two catalog models against reviewed technical records.')))}
function guide(kind){body.replaceChildren(btn(L('Volver','Back'),home));body.append(el('h3',kind==='home'?L('Domótica','Smart home'):L('Audio','Audio')));
 const f=el('div');f.className='smart-advisor-form';body.append(f);
 const q=kind==='home'?select(f,L('¿Qué deseas automatizar?','What do you want to automate?'),[['',''],['lighting',L('Luces','Lights')],['curtains',L('Cortinas','Curtains')],['sensors',L('Sensores','Sensors')],['other',L('Otro proyecto','Other project')]]):select(f,L('¿Qué sistema de sonido necesitas?','What sound system do you need?'),[['',''],['ambient',L('Audio ambiental','Background audio')],['theater','Home Theater'],['zones',L('Audio multizona','Multiroom audio')]]);
 const existing=select(f,L('¿Tienes equipos instalados?','Do you have existing equipment?'),[['',''],['yes',L('Sí','Yes')],['no','No'],['unknown',L('No estoy seguro','Not sure')]]);
 const note=el('p');note.textContent=kind==='home'?L('Para ampliar un sistema, necesitamos conocer la aplicación, el modelo del hub y el protocolo de cada equipo.','To expand a system we need the app, hub model and device protocols.'):L('Para recomendar audio necesitamos dimensiones, zonas, tipo de bocinas, impedancia, potencia y conexiones.','Audio recommendations require room size, zones, speaker type, impedance, power and connections.');
 f.append(note,btn(L('Verificar dos modelos del catálogo','Check two catalog models'),()=>check(kind)),btn(L('Consultar asesoría técnica','Ask for technical help'),()=>{const text=[q.options[q.selectedIndex]?.text,existing.options[existing.selectedIndex]?.text].filter(Boolean).join(' · ');window.open('https://wa.me/18297584030?text='+encodeURIComponent('Hola CONTROLIA, necesito asesoría de '+(kind==='home'?'domótica':'audio')+' · '+text),'_blank','noopener,noreferrer')}));
}
function check(kind=''){body.replaceChildren(btn(L('Volver','Back'),home));const f=el('form');f.className='smart-advisor-form';body.append(el('h3',L('Comprobar dos referencias','Check two models')),f);
 const ps=products.filter(p=>p.active!==false&&(!kind||(kind==='audio'?p.cat==='Audio':['Domótica','Seguridad Electrónica'].includes(p.cat))));
 const a=select(f,L('Primer equipo','First device'),options(ps)),b=select(f,L('Segundo equipo','Second device'),options(ps));a.required=b.required=true;
 const submit=el('button',L('Comprobar compatibilidad','Check compatibility'));submit.type='submit';submit.className='primary';f.append(submit);const out=el('section');out.className='smart-advisor-result';out.hidden=true;body.append(out);let seq=0;
 f.onchange=()=>{seq++;out.hidden=true};
 f.onsubmit=async e=>{e.preventDefault();const n=++seq;submit.disabled=true;out.hidden=true;msg.textContent='';try{const r=await api('/api/smart-advisor/check',{a:Number(a.value),b:Number(b.value)});if(n!==seq)return;out.replaceChildren(el('h3',statusLabels[r.status]),el('p',r.scope||''),el('p',r.conditions));if(r.evidence){const link=el('a',L('Consultar fuente técnica','Technical source'));link.href=r.evidence;link.target='_blank';link.rel='noopener noreferrer';out.append(link,el('p',L('Revisión: ','Reviewed: ')+new Date(r.checked*1000).toLocaleDateString('es-DO')))}out.append(el('small',L('Comprueba las condiciones de instalación. No constituye garantía de seguridad ni de interoperabilidad fuera del uso documentado.','Check installation requirements. Not a safety or interoperability guarantee outside the documented use.')));out.hidden=false}catch(e){msg.textContent=e.message}finally{submit.disabled=false}};
 body.append(el('p',L('¿Tu equipo no está en el catálogo? Solicita asesoría; no seleccionaremos un modelo parecido por suposición.','Device not listed? Request advice; we will not assume a similar model is equivalent.')));
}
function menu(){const nav=document.getElementById('nav');if(!nav||nav.querySelector('[data-smart-advisor]'))return;const b=btn(L('Asesor CONTROLIA','CONTROLIA Advisor'),home);b.className='navbtn smart-advisor-menu';b.dataset.smartAdvisor='1';nav.append(b)}
menu();const nav=document.getElementById('nav');if(nav)new MutationObserver(menu).observe(nav,{childList:true});
const launch=btn(L('Asesor CONTROLIA','CONTROLIA Advisor'),home);launch.className='secondary';document.querySelector('.hero-actions')?.append(launch);
})();
