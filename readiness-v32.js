/* V32: read-only launch readiness, never an automatic production switch. */
(()=>{
const server=window.CONTROLIA_SERVER;if(!server?.admin)return;
const el=(tag,t)=>{const n=document.createElement(tag);if(t!==undefined)n.textContent=t;return n};
const btn=(t,fn)=>{const b=el('button',t);b.type='button';b.className='adbtn';b.onclick=fn;return b};
const css=el('style');css.textContent='.readiness-row{border-bottom:1px solid #d6dce2;padding:10px 0}.readiness-row summary{cursor:pointer;font-weight:700}.readiness-row p{font-size:13px;line-height:1.4}.readiness-row[data-status=ok] summary{color:#256b30}.readiness-row[data-status=pending] summary{color:#9d3005}.readiness-row[data-status=warning] summary{color:#815800}';document.head.append(css);
const d=el('dialog');d.className='v5dialog';const h=el('div');h.className='v5head';h.append(el('h2','Preparación del lanzamiento'),btn('Cerrar',()=>d.close()));const body=el('div'),msg=el('p');msg.setAttribute('role','status');d.append(h,body,msg);document.body.append(d);
async function refresh(){
 body.replaceChildren();msg.textContent='Cargando…';
 try{const response=await fetch('/api/admin/readiness');const r=await response.json();if(!response.ok)throw Error(r.error||'Error');msg.textContent='';
 const pending=r.checks.filter(x=>x.status==='pending').length,warnings=r.checks.filter(x=>x.status==='warning').length;
 body.append(el('p','Diagnóstico de datos publicados · Revisión '+r.revision),el('strong',pending+' verificaciones pendientes · '+warnings+' recomendaciones'),el('p','Esto no autoriza el lanzamiento. Aunque todos los campos estén completos, se requieren pruebas reales y aprobación comercial.'),btn('Actualizar diagnóstico',refresh));
 const labels={ok:'Completo',pending:'Pendiente',warning:'Revisar'};
 for(const x of r.checks){const row=el('details');row.className='readiness-row';row.dataset.status=x.status;row.append(el('summary',labels[x.status]+' — '+x.label),el('p',x.detail));if(x.examples.length){const ul=el('ul');for(const v of x.examples)ul.append(el('li',v));row.append(ul)}body.append(row)}
 body.append(el('h3','Verificaciones manuales obligatorias'));const ul=el('ul');for(const t of r.manual)ul.append(el('li',t));body.append(ul)
 }catch(e){msg.textContent=e.message}
}
document.querySelector('.serverbar')?.append(btn('Preparación del lanzamiento',()=>{d.showModal();refresh()}));
})();
