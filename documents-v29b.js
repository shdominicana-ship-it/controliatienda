/* V29B: protected PDF downloads and issuer settings. */
(()=>{
const server=window.CONTROLIA_SERVER;if(!server)return;
const el=(tag,t)=>{const n=document.createElement(tag);if(t!==undefined)n.textContent=t;return n};
const button=(t,fn)=>{const b=el('button',t);b.type='button';b.className='adbtn';b.onclick=fn;return b};
window.CONTROLIA_PDF=async(data,b,status)=>{
 b.disabled=true;
 try{
  const r=await fetch('/api/document/pdf',{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':server.csrf||''},body:JSON.stringify(data)});
  if(!r.ok)throw Error((await r.json()).error||'Documento no disponible.');
  if(!(r.headers.get('Content-Type')||'').startsWith('application/pdf'))throw Error('Respuesta inesperada.');
  const url=URL.createObjectURL(await r.blob()),a=el('a');a.href=url;a.download=data.ref+'.pdf';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),60000);
  if(status)status.textContent='PDF preparado para descarga.';
 }catch(e){if(status)status.textContent=e.message;else alert(e.message)}finally{b.disabled=false}
};
if(!server.admin)return;
const d=el('dialog');d.className='v5dialog';const h=el('div');h.className='v5head';h.append(el('h2','Documentos comerciales'),button('Cerrar',()=>d.close()));const body=el('div'),msg=el('p');msg.setAttribute('role','status');d.append(h,body,msg);document.body.append(d);
const api=async(data)=>{const r=await fetch('/api/admin/document-config',data===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':server.csrf},body:JSON.stringify(data)});const x=await r.json();if(!r.ok)throw Error(x.error||'Error de conexión');return x};
async function open(){
 d.showModal();body.replaceChildren();msg.textContent='Cargando…';
 try{let state=await api();msg.textContent='';body.append(el('p','Configura los datos reales del emisor. Los documentos son comerciales, no fiscales. No se generan NCF, e-CF ni se calcula ITBIS. Los cambios se aplican a pedidos y ofertas nuevos.'));
 const f=el('form');f.className='orderform';const fields={};
 for(const [k,label,max] of [['legal_name','Razón social registrada',300],['tax_id','RNC / identificación fiscal',11],['address','Dirección del emisor',300],['phone','Teléfono comercial',300],['tax_note','Nota sobre impuestos y precios',500]]){
  const l=el('label',label),i=el(k==='tax_note'?'textarea':'input');i.maxLength=max;i.value=state.data[k];if(k==='tax_id')i.inputMode='numeric';l.append(i);f.append(l);fields[k]=i
 }
 const save=el('button','Guardar datos comerciales');save.type='submit';save.className='primary';f.append(save);body.append(f);
 f.onsubmit=async e=>{e.preventDefault();save.disabled=true;try{state=await api({revision:state.revision,data:Object.fromEntries(Object.entries(fields).map(([k,i])=>[k,i.value.trim()]))});msg.textContent='Datos guardados.'}catch(err){msg.textContent=err.message}finally{save.disabled=false}};
 }catch(e){msg.textContent=e.message}
}
document.querySelector('.serverbar')?.append(button('Documentos comerciales',open));
})();
