/* V11: accounts and limited staff console. Local pilot only. */
if(window.CONTROLIA_SERVER)(()=>{
const el=(tag,t)=>{const n=document.createElement(tag);if(t!==undefined)n.textContent=t;return n};
const btn=(t,fn)=>{const b=el('button',t);b.type='button';b.className='adbtn';b.onclick=fn;return b};
const api=async(path,data,csrf='')=>{const r=await fetch(path,data===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},body:JSON.stringify(data)});const x=await r.json();if(!r.ok){const e=Error(x.error||'Error de conexión');e.status=r.status;throw e}return x};
const form=()=>{const f=el('form');f.className='orderform';return f};
const field=(f,t,k,type='text',auto)=>{const l=el('label',t),i=el('input');i.name=k;i.type=type;i.required=true;i.maxLength=type==='password'?128:100;if(type==='password')i.minLength=12;if(auto)i.autocomplete=auto;l.append(i);f.append(l);return i};
const dialog=el('dialog');dialog.className='v5dialog';const heading=el('h2',serverMode.admin?'Cuentas y permisos · V11':'Mi cuenta CONTROLIA');const h=el('div');h.className='v5head';h.append(heading,btn('Cerrar',()=>dialog.close()));const body=el('div'),msg=el('p');msg.setAttribute('role','status');dialog.append(h,body,msg);document.body.append(dialog);
const showCode=(x,again)=>{body.replaceChildren(el('h3','Guarda tu código de recuperación'),el('p','Solo se muestra ahora. Guárdalo en un lugar seguro; permite cambiar tu contraseña y no debe compartirse.'),el('code',x.recovery_code),btn('Ya lo guardé',again));msg.textContent=''};
const submit=(f,label,action)=>{const b=el('button',label);b.className='primary';b.type='submit';f.append(b);f.onsubmit=async e=>{e.preventDefault();b.disabled=true;msg.textContent='';try{await action(Object.fromEntries(new FormData(f)))}catch(err){msg.textContent=err.message}finally{b.disabled=false}}};
const moneyC=v=>money(v/100);
function orderView(o){const a=el('details');a.append(el('summary',o.ref+' · '+o.status+' · '+moneyC(o.total)),el('p','Pago: '+o.payment+' · Entrega: '+o.zone),...o.lines.map(l=>el('p',l.qty+' × '+l.name+' — '+moneyC(l.total))));return a}
async function customer(){
 body.replaceChildren();msg.textContent='';
 let a;try{a=await api('/api/account')}catch(e){if(e.status!==401){msg.textContent=e.message;return}return loginForm()}
 body.append(el('p','Bienvenido, '+a.name),btn('Cerrar sesión',async()=>{try{await api('/api/account/logout',{},a.csrf);location.reload()}catch(e){msg.textContent=e.message}}));
 if(a.role==='orders'){
  body.append(el('h3','Consola de pedidos'),el('p','Permiso de pedidos únicamente. Sin acceso a costos, usuarios ni configuración.'));
  const os=await api('/api/staff/orders');for(const o of os){const r=orderView(o);r.append(el('p',o.name+' · '+o.phone+' · '+o.address));const next={'Solicitado':['Confirmado','Cancelado'],'Confirmado':['En preparación','Cancelado'],'En preparación':[o.pickup?'Listo para retiro':'Enviado','Cancelado'],'Enviado':['Entregado','Cancelado'],'Listo para retiro':['Entregado','Cancelado']}[o.status]||[];for(const status of next)r.append(btn(status,async()=>{if(!confirm(status==='Entregado'?'¿Recibiste '+moneyC(o.total)+'?':'¿Cambiar a '+status+'?'))return;try{await api('/api/staff/order',{ref:o.ref,status,...(status==='Entregado'?{received:o.total}:{})},a.csrf);await customer()}catch(e){msg.textContent=e.message}}));body.append(r)}return;
 }
 body.append(el('p',a.role==='professional'?'Solicitud profesional: '+({approved:'Aprobada · Precio Dealer en productos con tarifa especial',pending:'Pendiente',rejected:'No aprobada'}[a.approval]):'Cliente particular'),el('h3','Mis pedidos'));
 const orders=await api('/api/account/history');if(!orders.length)body.append(el('p','Aún no hay pedidos vinculados a esta cuenta.'));for(const o of orders)body.append(orderView(o));
}
function loginForm(){body.replaceChildren();msg.textContent='';const f=form();field(f,'Usuario','login','text','username');field(f,'Contraseña','password','password','current-password');submit(f,'Iniciar sesión',async x=>{await api('/api/account/login',x);location.reload()});body.append(f,...(serverMode.site?.data.flags.registration===false?[]:[btn('Crear cuenta',register)]),btn('Recuperar contraseña',recover),el('p','También puedes comprar sin registrarte.'))}
function register(){body.replaceChildren();msg.textContent='';const f=form();field(f,'Nombre','name');field(f,'Usuario (sin espacios)','login','text','username');field(f,'Contraseña (mín. 12 caracteres)','password','password','new-password');const l=el('label','Tipo de cliente'),s=el('select');s.name='kind';for(const [v,t] of [['retail','Particular'],['professional','Profesional / instalador']]){const o=el('option',t);o.value=v;s.append(o)}l.append(s);f.append(l);submit(f,'Crear cuenta',async x=>showCode(await api('/api/account/register',x),loginForm));body.append(f,btn('Volver',loginForm))}
function recover(){body.replaceChildren();msg.textContent='';const f=form();field(f,'Usuario','login','text','username');field(f,'Código de recuperación','code','password');field(f,'Nueva contraseña','password','password','new-password');submit(f,'Restablecer contraseña',async x=>showCode(await api('/api/account/recover',x),loginForm));body.append(f,btn('Volver',loginForm))}
async function admin(){
 body.replaceChildren(el('h3','Usuarios registrados'));msg.textContent='';
 const rows=await api('/api/admin/accounts');for(const a of rows){const r=el('p',a.login+' · '+a.name+' · '+a.role+' · '+a.approval+' · '+(a.enabled?'Activo':'Deshabilitado')+' ');const actions=[a.enabled?'disable':'enable',...(a.role==='professional'?['approved','rejected']:[])];for(const action of actions){r.append(btn({disable:'Deshabilitar',enable:'Habilitar',approved:'Aprobar profesional',rejected:'Rechazar profesional'}[action],async()=>{try{await api('/api/admin/account',{id:a.id,action},serverMode.csrf);await admin()}catch(e){msg.textContent=e.message}}))}body.append(r)}
 body.append(el('h3','Crear usuario de pedidos'));const f=form();field(f,'Nombre','name');field(f,'Usuario','login','text','username');field(f,'Contraseña inicial','password','password','new-password');submit(f,'Crear operador',async x=>showCode(await api('/api/admin/staff',x,serverMode.csrf),admin));body.append(f);
 body.append(btn('Consultar auditoría',async()=>{try{const log=await api('/api/admin/audit');const list=el('div');list.append(el('h3','Auditoría de cuentas'));const names=new Map(rows.map(a=>[a.id,a.login]));for(const a of log)list.append(el('p',new Date(a.at*1000).toLocaleString('es-DO')+' · '+(names.get(a.actor)||a.actor)+' · '+a.action+' · '+(names.get(a.target)||a.target)));body.replaceChildren(list,btn('Volver',admin))}catch(e){msg.textContent=e.message}}));
}
const open=async()=>{dialog.showModal();try{await(serverMode.admin?admin():customer())}catch(e){msg.textContent=e.message}};
if(serverMode.admin){document.querySelector('.serverbar')?.append(btn('Cuentas y permisos',open))}
else{const b=btn('Mi cuenta',open);b.className='headbtn';$('cartbtn').before(b)}
})();
