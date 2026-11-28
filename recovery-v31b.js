/* Recovery email UI; no external scripts or client-side secrets. */
(()=>{
const server=window.CONTROLIA_SERVER;if(!server?.email_recovery||server.admin)return;
const en=document.documentElement.lang==='en',L=(es,eng)=>en?eng:es;
const el=(tag,t)=>{const n=document.createElement(tag);if(t!==undefined)n.textContent=t;return n};
const btn=(t,fn)=>{const b=el('button',t);b.type='button';b.className='adbtn';b.onclick=fn;return b};
const api=async(path,data,csrf='')=>{const r=await fetch('/api/recovery/'+path,{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},body:JSON.stringify(data)});const x=await r.json();if(!r.ok)throw Error(x.error||'Error');return x};
function dialog(title){const d=el('dialog');d.className='v5dialog';d.dataset.noTranslate='1';const h=el('div');h.className='v5head';const body=el('div'),msg=el('p');msg.setAttribute('role','status');h.append(el('h2',title),btn(L('Cerrar','Close'),()=>d.close()));d.append(h,body,msg);document.body.append(d);d.addEventListener('close',()=>d.remove(),{once:true});d.showModal();return {d,body,msg}}
function field(f,label,type,auto){const l=el('label',label),i=el('input');i.type=type;i.required=true;if(auto)i.autocomplete=auto;l.append(i);f.append(l);return i}
function form(host,t,handler){const f=el('form');f.className='review-form';const b=el('button',t);b.type='submit';b.className='primary';host.append(f);return {f,b,finish:()=>{f.append(b);f.onsubmit=async e=>{e.preventDefault();b.disabled=true;try{await handler()}finally{b.disabled=false}}}}}
window.CONTROLIA_EMAIL_SETTINGS=async csrf=>{
 const {body,msg}=dialog(L('Correo de recuperación','Recovery email'));
 async function draw(){
  body.replaceChildren();msg.textContent='';
  try{
   const status=await api('status',{},csrf);
   body.append(el('p',status.verified?L('Correo verificado: ','Verified email: ')+status.email:L('No hay correo verificado.','No verified email.')));
   const a=form(body,L('Enviar código de verificación','Send verification code'),async()=>{try{await api('enroll',{email:email.value,password:pw.value},csrf);msg.textContent=L('Revisa tu correo y confirma el código.','Check your email and confirm the code.');pw.value=''}catch(e){msg.textContent=e.message}});
   const email=field(a.f,L('Correo nuevo','New email'),'email','email'),pw=field(a.f,L('Contraseña actual','Current password'),'password','current-password');a.finish();
   const b=form(body,L('Verificar correo','Verify email'),async()=>{try{await api('verify',{password:pw2.value,code:code.value},csrf);await draw()}catch(e){msg.textContent=e.message}});
   const code=field(b.f,L('Código de verificación','Verification code'),'text','one-time-code'),pw2=field(b.f,L('Contraseña actual','Current password'),'password','current-password');b.finish();
   if(status.verified){const c=form(body,L('Retirar correo verificado','Remove verified email'),async()=>{if(!confirm(L('¿Retirar el correo de recuperación?','Remove your recovery email?')))return;try{await api('remove',{password:pw3.value},csrf);await draw()}catch(e){msg.textContent=e.message}});const pw3=field(c.f,L('Contraseña actual','Current password'),'password','current-password');c.finish()}
  }catch(e){msg.textContent=e.message}
 }await draw()
};
window.CONTROLIA_EMAIL_RESET=()=>{
 const {body,msg}=dialog(L('Recuperar contraseña por correo','Reset password by email'));
 body.append(el('p',L('Solo funciona si verificaste previamente tu correo. También puedes usar tu código de recuperación original.','Only available if you previously verified your email. You can also use your original recovery code.')));
 const a=form(body,L('Solicitar código por correo','Request email code'),async()=>{try{await api('request',{login:login.value});user.value=login.value;msg.textContent=L('Si la cuenta tiene un correo verificado, recibirá un código.','If the account has a verified email, it will receive a code.')}catch(e){msg.textContent=e.message}});
 const login=field(a.f,L('Usuario','Username'),'text','username');a.finish();
 const b=form(body,L('Restablecer contraseña','Reset password'),async()=>{try{const r=await api('reset',{login:user.value,code:code.value,password:pw.value});body.replaceChildren(el('h3',L('Contraseña actualizada','Password updated')),el('p',L('Guarda tu nuevo código privado de recuperación. Se cerraron las sesiones anteriores.','Save your new private recovery code. Previous sessions have been revoked.')),el('code',r.recovery_code),btn(L('Volver a iniciar sesión','Sign in again'),()=>location.reload()));msg.textContent=''}catch(e){msg.textContent=e.message}});
 const user=field(b.f,L('Usuario','Username'),'text','username'),code=field(b.f,L('Código recibido por correo','Email code'),'text','one-time-code'),pw=field(b.f,L('Nueva contraseña (mín. 12 caracteres)','New password (min. 12 characters)'),'password','new-password');pw.minLength=12;b.finish()
};
})();
