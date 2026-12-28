'use strict'
const systems=['ChatGPT','Gemini','Claude']
let mode=null,subset='Todo',strong=false,reps=0,reportSequence=0
function selectedMode(){return data.demo?1:(mode??0)}
function modes(){
 return data.demo?'<span class=badge>Pruebas</span>':[['Estudio',0],['Pruebas',1]].map(([name,n])=>button(name,'mode='+n+';render()',selectedMode()===n?'on':'')).join('')
}
function inputField(k,t,x='',attrs=''){
 return '<label>'+t+'<input autocomplete="off" name="'+k+'" '+attrs+' value="'+esc(x)+'"></label>'
}
function selectField(k,t,options,x,required=false){
 return '<label>'+t+'<select name="'+k+'" '+(required?'required':'')+'>'+opt('','Selecciona',x)+(k==='code'?groupedCodes(options,x):options.map(a=>Array.isArray(a)?opt(a[0],a[1],x):opt(a,a,x)).join(''))+'</select></label>'
}
function groupedCodes(options,value){
 const groups=[['1','1 · Focal'],['2','2 · Desconocida si focal o generalizada'],['3','3 · Generalizada'],['3.1','3.1 · Ausencias'],['3.2','3.2 · Tónico-clónicas'],['3.3','Otras generalizadas'],['4','4 · Sin clasificar'],['','Otras respuestas']]
 return groups.map(([key,title])=>{
  const items=options.filter(([k])=>(k.startsWith('3.')?k.slice(0,3):/^\d/.test(k)?k[0]:'')===key)
  return items.length?'<optgroup label="'+esc(title)+'">'+items.map(([k,t])=>opt(k,t,value)).join('')+'</optgroup>':''
 }).join('')
}
function codes(){return Object.keys(data.labels).sort((a,b)=>a.localeCompare(b,'es',{numeric:true})).map(k=>[k,k+' · '+data.labels[k]])}
function submits(t){return '<div class=actions><button type=submit class=primary>'+t+'</button>'+cancel+'</div></form>'}
function fields(e){e.preventDefault();return Object.fromEntries(new FormData(e.target))}
function originOptions(){
 return Object.keys(data.origins).sort().map(k=>[k,k+' · '+data.origins[k].label])
}
function originField(value){
 return '<div style="grid-column:1/-1;min-width:0">'+selectField('origen','Fuente',originOptions(),value)+'<small id="originCitation" style="display:block;overflow-wrap:anywhere;line-height:1.45;margin-top:8px;color:#40586d" aria-live="polite"></small></div>'
}
function metaForm(v){
 const a=data.meta[v]||{},yn=['Sí','No','No valorable']
 const selections=[['sexo','Sexo',['Femenino','Masculino','Otro / no consta']],['tipo_grabacion','Tipo de grabación',['Vídeo','vEEG']],['inicio','Inicio registrado',yn],['final','Final registrado',yn],['cara','Visibilidad facial',['Completa','Parcial','Ausente']],['cuerpo','Visibilidad corporal',['Completa','Parcial','Ausente']],['audio','Audio disponible',yn],['interaccion','¿Reactivo a estímulos durante la crisis?',yn],['calidad','Calidad de imagen',['Buena','Aceptable','Deficiente']]]
 modal('<h2>Ficha técnica · '+id(v)+'</h2><video controls preload="metadata" style="max-height:24vh" onloadedmetadata="if(Number.isFinite(this.duration))$(\'lengthSec\').value=this.duration.toFixed(2)" src="/video/'+v+'"></video><p class=compact>Repite el mismo código seudónimo para los vídeos de un mismo paciente. Evita nombres, iniciales y números de historia.</p><form onsubmit="applyChange({op:\'meta\',v:'+v+',info:fields(event)})"><div class=grid>'+
 inputField('paciente','Código del paciente',a.paciente,'maxlength=32 pattern="[a-zA-Z0-9_\\-]+"')+inputField('meses','Edad en meses cumplidos',a.meses,'type=number min=0 max=215')+inputField('duracion','Duración en segundos',a.duracion,'id=lengthSec type=number min=0 step=0.01')+selections.map(([k,t,opts])=>(k==='tipo_grabacion'?originField(a.origen):'')+selectField(k,t,opts,a[k])).join('')+'</div>' +submits('Guardar ficha'))
 const source=$('body').querySelector('select[name=origen]')
 const update=()=>{$('originCitation').textContent=data.origins[source.value]?.reference||'Selecciona una única fuente del vídeo.'}
 source.onchange=update
 update()
}
function runAt(v,m,n){return data.runs.find(a=>a.v===v&&a.model===m&&a.n===n)}
function signState(r){
 if(!r)return 'Pendiente'
 return r.estado_descriptores||(/^[12]/.test(r.code)?'Pendiente':r.code==='IND'?'No valorable':'No procede')
}
function aiSigns(r){return JSON.parse(r?.descriptores||'[]')}
function signSummary(r){
 const names=aiSigns(r).map(x=>[x.nombre,x.lado,x.parte].filter(Boolean).join(' · '))
 return names.length?names.join(' → '):signState(r)
}
function descriptorCell(v,i,n){
 const r=runAt(v,systems[i],n),count=aiSigns(r).length
 const status=count?count+' seleccionado'+(count===1?'':'s'):r?signState(r):'Sin registrar'
 return '<td colspan=4><button type=button aria-label="Descriptores · '+id(v)+' · '+systems[i]+' · Consulta '+n+'" onclick="models('+[v,i,n].join(',')+')"><strong>Descriptores</strong><span>'+esc(status)+'</span></button>'+(count?'<small>'+esc(signSummary(r))+'</small>':'')+'</td>'
}
function models(v,i,n){
 if(busy||dirty.size)return notify('Guarda primero los cambios de la tabla de IA.')
 const model=systems[i],r=runAt(v,model,n),cat=data.catalog,dlg=$('aiDialog')
 const list=Object.entries(cat.grupos).flatMap(([grupo,items])=>items.map(nombre=>({grupo,nombre})))
 const chosen=aiSigns(r)
 dlg.innerHTML='<h2>'+id(v)+' · '+model+' · Consulta '+n+' de 5</h2><form id=aiForm><div class=grid>'+
 inputField('day','Fecha de consulta',r?.day,'type=date required')+
 inputField('version','Versión del modelo',r?.version,'maxlength=120')+selectField('code','Respuesta y código ILAE',codes(),r?.code,true)+
 selectField('se','Seguridad epilepsia (1–10)',Array.from({length:10},(_,i)=>i+1),r?.seguridad_epilepsia)+
 selectField('sc','Seguridad código (0–5)',[0,1,2,3,4,5,'NV'],r?.confianza_tipo_no_valorable?'NV':r?.seguridad_codigo)+'</div>'+
 '<h3>Descriptores · ILAE 2025</h3><p id=aiNA></p><div id=aiPicker><p>Marca los términos en el orden de la respuesta. Puedes seleccionar varios. Añade el lado o la región corporal si la IA los indica.</p>'+
 '<label>Resultado<select name=estado>'+['Pendiente','Ninguno','No valorable','Registrados'].map(s=>opt(s,s,signState(r))).join('')+'</select></label>'+
 '<div id=aiSeq></div><label>Buscar descriptor<input type=search id=aiSearch placeholder="Buscar por nombre o grupo"></label><div id=aiList>'+
 Object.entries(cat.grupos).map(([group,names])=>'<div><h4>'+esc(group)+'</h4>'+names.map(name=>{
  const idx=list.findIndex(x=>x.nombre===name&&x.grupo===group)
  return '<label><input type=checkbox value="'+idx+'" '+(chosen.some(x=>x.nombre===name&&x.grupo===group)?'checked':'')+'>'+esc(name)+'</label>'
 }).join('')+'</div>').join('')+'</div></div>'+
 '<p role=alert id=aiError></p><div class="actions aiSave"><button type=submit class=primary>Guardar consulta</button><button type=button id=aiCancel>Cancelar</button></div></form>'
 const f=$('aiForm'),q=f.elements,boxes=[...$('aiList').querySelectorAll('input')]
 function draw(){
  $('aiSeq').innerHTML=chosen.map((x,j)=>'<div><b>'+(j+1)+'. '+esc(x.nombre)+'</b><select aria-label="Lado '+(j+1)+'">'+opt('','Lado',x.lado)+cat.lados.map(l=>opt(l,l,x.lado)).join('')+'</select><input aria-label="Parte del cuerpo '+(j+1)+'" maxlength=80 placeholder="Parte del cuerpo" value="'+esc(x.parte)+'"><button type=button aria-label="Quitar '+esc(x.nombre)+'">×</button></div>').join('')
  Array.from($('aiSeq').children).forEach((row,j)=>{
   const x=chosen[j]
   row.querySelector('select').onchange=e=>x.lado=e.target.value
   row.querySelector('input').oninput=e=>x.parte=e.target.value.trim()
   row.querySelector('button').onclick=()=>boxes[list.findIndex(a=>a.nombre===x.nombre&&a.grupo===x.grupo)].click()
  })
 }
 for(const b of boxes)b.onchange=()=>{
  const x=list[+b.value]
  if(b.checked)chosen.push({...x,lado:'',parte:''})
  else chosen.splice(chosen.findIndex(a=>a.nombre===x.nombre&&a.grupo===x.grupo),1)
  q.estado.value=chosen.length?'Registrados':'Pendiente';draw()
 }
 q.estado.onchange=()=>{
  if(chosen.length&&q.estado.value!=='Registrados'){
   if(!confirm('¿Quitar los descriptores marcados?')){q.estado.value='Registrados';return}
   chosen.length=0;boxes.forEach(b=>b.checked=false);draw()
  }
 }
 const simple=s=>s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'')
 $('aiSearch').oninput=e=>{
  for(const b of boxes)b.parentElement.hidden=!simple(list[+b.value].grupo+' '+list[+b.value].nombre).includes(simple(e.target.value.trim()))
  for(const group of $('aiList').children)group.hidden=!group.querySelector('label:not([hidden])')
 }
 $('aiSearch').onkeydown=e=>{if(e.key==='Enter')e.preventDefault()}
 function syncAI(){
  const k=q.code.value,eligible=/^[12]/.test(k)
  q.se.disabled=k==='IND';q.se.required=!q.se.disabled
  q.sc.disabled=['NE','IND'].includes(k);q.sc.required=!q.sc.disabled
  $('aiPicker').hidden=!eligible
  $('aiNA').textContent=eligible?'':!k?'Selecciona una respuesta para continuar.':k==='IND'?'No valorable':'No procede para esta respuesta.'
 }
 q.code.onchange=syncAI;syncAI();draw()
 $('aiCancel').onclick=()=>dlg.close()
 dlg.oncancel=e=>{if(busy)e.preventDefault()}
 f.onsubmit=async e=>{
  e.preventDefault()
  if(busy)return
  const k=q.code.value,eligible=/^[12]/.test(k),sc=q.sc.value
  if(!eligible&&chosen.length&&!confirm('El nuevo código no admite estos descriptores. ¿Quitarlos de la consulta?'))return
  const payload={op:'run',model,v,n,original:r,code:k,day:q.day.value,version:q.version.value.trim(),
   seguridad_epilepsia:q.se.disabled?null:+q.se.value,seguridad_codigo:q.sc.disabled||sc==='NV'?null:+sc,confianza_tipo_no_valorable:!q.sc.disabled&&sc==='NV',
   estado_descriptores:eligible?q.estado.value:k==='IND'?'No valorable':'No procede',descriptores:eligible?chosen:[]}
  busy=true
  f.querySelectorAll('button').forEach(b=>b.disabled=true)
  try{
   await post(payload);await load()
   const top=window.scrollY
   render();window.scrollTo(0,top)
   dlg.close();notify(model+' · Consulta '+n+' guardada')
  }catch(err){$('aiError').textContent=err.message}
  finally{busy=false;f.querySelectorAll('button').forEach(b=>b.disabled=false)}
 }
 dlg.showModal();dlg.scrollTop=0
}
function referenceFields(code='',source=''){
 const options=codes().filter(([k])=>k!=='IND')
 return '<div style="display:grid;gap:12px;min-width:0;margin:16px 0">'+
 selectField('code','Código ILAE 2025',options,code,true)+
 selectField('source','Procedencia del diagnóstico',Object.entries(data.sources),source,true)+'</div>'
}
function oldCode(v){
 const a=data.votes.filter(x=>x.v===v)
 return a.length>=2&&(a[0].code===a[1].code||a.length===3)?a.at(-1).code:''
}
function diagnosis(v){
 const r=data.diagnoses[v]||{},code=r.code||oldCode(v)
 const initial=code==='NE'?'No':/^[1234]/.test(code)?'Sí':''
 const choices=['Sí','No'].map(t=>'<label><input type=radio name=episode required value="'+t+'" '+(initial===t?'checked':'')+'><span>'+t+'</span></label>').join('')
 modal('<h2>'+id(v)+' · Editar referencia</h2><p>Solo visible para administradores.</p><form id=diagnosis>'+
  '<fieldset class=episodeChoice><legend>¿Es una crisis epiléptica?</legend>'+choices+'</fieldset>'+
  '<div id=refType>'+selectField('code','Código ILAE 2025',codes().filter(([k])=>/^[1234]/.test(k)),code,true)+'</div>'+
  '<p id=nonEpileptic>NE · Episodio no epiléptico</p>'+
  selectField('source','Procedencia del diagnóstico',Object.entries(data.sources),r.source,true)+submits('Guardar referencia'))
 const form=$('diagnosis'),q=form.elements
 function sync(){
  const yes=q.episode.value==='Sí'
  $('refType').hidden=!yes
  q.code.disabled=!yes
  $('nonEpileptic').hidden=q.episode.value!=='No'
 }
 form.onchange=sync
 sync()
 form.onsubmit=e=>{
  e.preventDefault()
  const next=q.episode.value==='No'?'NE':q.code.value
  return applyChange({op:'diagnosis',v,code:next,source:q.source.value})
 }
}
function refCell(v){
 const r=data.diagnoses[v]
 return '<div style="white-space:normal;min-width:190px;margin:6px 0"><b>'+label(r?.code||oldCode(v))+'</b><br><small>'+esc(data.sources[r?.source]||'Procedencia pendiente')+'</small><br>'+button(r?'Editar referencia':'Completar referencia','diagnosis('+v+')')+'</div>'
}
function sessionProgress(p,t=0){
 const total=data.clips.length
 const first=data.reads.filter(r=>r.p===p.id&&r.trial===t).length
 const second=data.follow.filter(r=>r.p===p.id&&r.trial===t&&r.stamp).length
 return [first,second].map(n=>'<td><b>'+n+' / '+total+'</b><br><small>'+(total-n)+' pendientes</small></td>').join('')
}
function localDate(value){
 return new Date(value.replace(' ','T')+'Z').toLocaleString('es-ES',{dateStyle:'medium'})
}
function readerStage(p){
 const x=data.stages[p.id]
 return '<td><b>'+({first:'Primera sesión',waiting:'En espera',second:'Segunda sesión',done:'Completado'})[x.stage]+'</b>'+(x.opens?'<br><small>Apertura · '+localDate(x.opens)+'</small>':'')+'</td>'
}
function sessionPanel(){
 const people=active().map(p=>data.stages[p.id].stage)
 return '<article><div class=line><h2>Segunda sesión automática</h2>'+button('Actualizar progreso','go(3)')+'</div><p>El plazo comienza cuando cada investigador cierra el último caso de la primera sesión, incluidos los excluidos. En pruebas, el acceso es inmediato.</p>'+
 '<form class=actions onsubmit="saveInterval(event)"><label>Espera en días <input name=days style="width:95px" type=number min=0 max=365 step=1 required value="'+data.days+'"></label><button class=primary>Guardar intervalo</button></form><p><small>El cambio se aplica a quienes aún no han terminado la primera sesión. Las fechas ya asignadas se conservan.</small></p><div class=actions>'+
 ['Primera sesión','En espera','Segunda sesión','Completado'].map((name,i)=>'<span class=badge>'+name+' · '+people.filter(x=>x===['first','waiting','second','done'][i]).length+'</span>').join('')+'</div></article>'
}
async function saveInterval(e){
 e.preventDefault()
 const days=Number(e.target.elements.days.value)
 await post({op:'interval',days})
 await load();render();notify('Intervalo guardado')
}
function researchResult(answer){
 if(!answer)return {status:'Pendiente',tone:'pending'}
 if(answer.estado==='EXCLUIDO_RECONOCIDO')return {status:'Excluido',tone:'excluded'}
 if(answer.naturaleza==='IND')return {status:'No valorable',tone:'excluded'}
 if(answer.naturaleza==='NE')return {status:'No',tone:'negative'}
 return {status:'Sí',tone:'positive',code:answer.codigo_ilae}
}
function outcome(x){
 return '<span class="outcome '+x.tone+'">'+x.status+'</span>'
}
function reportSigns(signs,empty){
 if(!signs?.length)return '<td class="signColumn"><small>'+esc(empty)+'</small></td>'
 return '<td class="signColumn"><ol>'+signs.map(d=>{
  const detail=[d.lado,d.parte].filter(Boolean).join(' · ')
  return '<li>'+esc(d.nombre)+(detail?'<small>'+esc(detail)+'</small>':'')+'</li>'
 }).join('')+'</ol></td>'
}
function humanResult(answer){
 const x=researchResult(answer)
 const empty=!answer?'—':answer.naturaleza==='IND'?'No valorable':!/^[12]/.test(x.code)?'No procede':Array.isArray(answer.descriptores)?'Ninguno':'Sin registro'
 return '<td class=decisionCol>'+outcome(x)+'</td><td>'+(x.code?label(x.code):'—')+'</td>'+reportSigns(answer?.descriptores,empty)
}
function aiResult(run){
 const k=run?.code
 const x=researchResult(k?{naturaleza:['NE','IND'].includes(k)?k:'E',codigo_ilae:k}:null)
 const when=run?.day
 return '<td>'+outcome(x)+(x.code?' <strong>'+esc(x.code)+'</strong><small>'+esc(data.labels[x.code])+'</small>':'')+(when?'<small>'+esc(when)+'</small>':'')+'</td>'+reportSigns(aiSigns(run),run?signState(run):'—')
}
function researchBank(t){
 if(!data.clips.length)return '<p class=empty>Incorpora vídeos desde Administración.</p>'
 const byCase=list=>new Map(list.filter(r=>r.trial===t).map(r=>[r.v+':'+r.p,r.answer]))
 const first=byCase(data.reads),second=byCase(data.follow)
 const runs=new Map(data.runs.map(r=>[[r.v,r.model,r.n].join(':'),r]))
 return data.clips.map(c=>{
  const v=c.id,ref=data.diagnoses[v]
  const readers=data.people.map(p=>{
   const key=v+':'+p.id,a=first.get(key),b=second.get(key)
   if(!p.active&&!a&&!b)return ''
   return '<tr><th scope=row>'+personName(p)+'<small>'+id(p.id,'I')+(p.active?'':' · Baja')+'</small></th>'+humanResult(a)+humanResult(b)+'</tr>'
  }).join('')
  const human='<table class=peopleResults aria-label="Investigadores '+id(v)+'"><thead><tr><th rowspan=2 scope=col>Investigador</th><th colspan=3 scope=colgroup>1.ª sesión</th><th colspan=3 scope=colgroup>2.ª sesión</th></tr><tr>'+('<th scope=col>Crisis</th><th scope=col>Tipo ILAE 2025</th><th scope=col>Descriptores</th>').repeat(2)+'</tr></thead><tbody>'+(readers||'<tr><td colspan=7>Sin investigadores</td></tr>')+'</tbody></table>'
  const ai='<table class=aiResults aria-label="Determinaciones de IA '+id(v)+'"><thead><tr><th rowspan=2 scope=col>N.º</th>'+systems.map(m=>'<th colspan=2 scope=colgroup>'+m+'</th>').join('')+'</tr><tr>'+systems.map(()=>'<th scope=col>Crisis y tipo ILAE</th><th scope=col>Descriptores</th>').join('')+'</tr></thead><tbody>'+[1,2,3,4,5].map(n=>'<tr><th scope=row>'+n+'</th>'+systems.map(m=>aiResult(runs.get([v,m,n].join(':')))).join('')+'</tr>').join('')+'</tbody></table>'
  return foldClip(c,'research')+'<div class=reportHead><div><small>Referencia · '+label(ref?.code||oldCode(v))+'</small><small>'+esc(data.sources[ref?.source]||'Procedencia pendiente')+'</small></div></div><div class=reportTables><div class=scroll>'+human+'</div><div class=scroll>'+ai+'</div></div></details>'
 }).join('')
}
function researchPage(){
 const t=selectedMode()
 return title('Investigación','Consulta las valoraciones de cada vídeo y su diagnóstico de referencia.',modes())+
 '<article><h2>Progreso por sesión</h2>'+table('Investigador|1.ª sesión|2.ª sesión',active().map(p=>'<tr><td>'+personName(p)+'</td>'+sessionProgress(p,t)+'</tr>').join(''),'Sin investigadores activos.')+'</article>'+
 '<article><div class=line><h2>Banco de vídeos</h2>'+button('Actualizar resultados','go(4)')+'</div>'+researchBank(t)+'</article>'
}
function analysisPage(){
 return title('Análisis del estudio','La primera lectura y la primera ejecución de cada IA forman el análisis principal.',modes())+
 '<article><div class=actions><label>Vídeos<select onchange="subset=this.value;calculate()">'+['Todo','Vídeo','vEEG','Buena','Aceptable','Deficiente','inicio=Sí','inicio=No','audio=Sí','audio=No','cara=Completa','cara=Parcial','interaccion=Sí','interaccion=No','0–23 meses','2–5 años','6–11 años','12–17 años'].map(x=>opt(x,x,subset)).join('')+'<optgroup label="Fuente">'+originOptions().map(([k,t])=>opt('origen='+k,t,subset)).join('')+'</optgroup></select></label>'+
 '<label>IC por paciente<select onchange="reps=+this.value;calculate()">'+[0,500,2000,5000].map(n=>opt(n,n?n+' réplicas':'Sin remuestreo',reps)).join('')+'</select></label>'+
 '<label><input type=checkbox '+(strong?'checked':'')+' onchange="strong=this.checked;calculate()"> Exigir vEEG en la ficha o en todos los dictámenes antiguos</label>'+button('Exportar análisis ZIP','exportStudy()','primary')+'</div>'+
 '<p class=compact>Las κ se promedian entre parejas evaluables. La naturaleza incluye E, NE e IND. Para el tipo se requieren dos códigos ILAE. El guion indica que el resultado no se puede estimar. Los IC son condicionales a los lectores incluidos.</p></article><div id=analysisBody></div>'
}
function optionsFor(op){return {op,trial:selectedMode(),B:reps,subset,strong}}
async function calculate(){
 const node=$('analysisBody'),seq=++reportSequence
 node.innerHTML='<article role=status>Calculando las comparaciones…</article>'
 try{
 const report=await post(optionsFor('metrics'))
 if(seq!==reportSequence)return
 const [v,h,r,p,missing]=report.summary
 node.innerHTML='<div class=stats>'+stat(v,'Vídeos')+stat(h,'Clínicos con lecturas')+stat(r,'Referencias ILAE')+stat(p,'Unidades de remuestreo')+'</div>'+
 (missing?'<div class=trial>'+missing+' vídeos sin código de paciente. Cada uno se considera independiente. Completa las fichas antes de estimar los intervalos.</div>':'')+
 '<p class=sideline>El filtro de vEEG limita las referencias diagnósticas. Los análisis por fuente son exploratorios.</p>'+
 report.sections.map(group=>'<article class=analysisGroup><h2>'+esc(group.title)+'</h2><p>'+esc(group.note)+'</p>'+group.tables.map((x,i)=>{
 const heat=x.name.startsWith('Matriz'),max=heat?Math.max(1,...x.body.flatMap(row=>row.slice(1))):1
 const tr=x.body.map(row=>'<tr>'+row.map((v,j)=>heat&&j?'<td class=heat style="background:rgba(0,142,134,'+(0.04+0.55*Math.sqrt(v/max))+')">'+esc(v)+'</td>':'<td>'+esc(v)+'</td>').join('')+'</tr>').join('')
 return '<details class=studyBlock '+(i===0?'open':'')+'><summary>'+esc(x.name)+'</summary>'+table(x.head.map(esc).join('|'),tr,'No hay suficientes datos para esta selección.')+'</details>'
 }).join('')+'</article>').join('')
 }catch(e){node.innerHTML='<article>'+esc(e.message)+'</article>'}
}
async function exportStudy(){
 if(!admin)return
 notify('Preparando tablas y registros…')
 const r=await fetch('/api',{method:'POST',headers:{'X-Local':'__TOKEN__'},body:JSON.stringify(optionsFor('archive'))})
 if(!r.ok)return notify(r.status===403?'Acceso restringido':(await r.json()).error)
 const a=document.createElement('a');a.href=URL.createObjectURL(await r.blob());a.download='ILAE_'+(selectedMode()?'pruebas':'estudio')+'.zip';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000)
}
function templateCSV(){
 const lines=['video;modelo;ejecucion;codigo;seguridad_epilepsia;seguridad_codigo;version;fecha;entrada;instrucciones;ajustes;estado_descriptores;descriptores']
 for(const c of data.clips)for(const m of systems)for(let n=1;n<=5;n++)if(!runAt(c.id,m,n))lines.push([id(c.id),m,n,...Array(10).fill('')].join(';'))
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob(['\uFEFF'+lines.join('\r\n')],{type:'text/csv;charset=utf-8'}));a.download='Plantilla_IA.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000)
}
async function batchAI(el){
 const file=el.files[0];el.value='';if(!file)return
 if(file.size>24000000)throw Error('Divide el CSV en archivos de menos de 24 MB.')
 if(!confirm('Se incorporarán las filas con código sin reemplazar ejecuciones previas. ¿Continuar?'))return
 const r=await post({op:'batch',csv:await file.text()})
 await load();render();notify(r.count+' respuestas importadas')
}
const dirty=new Set()
window.addEventListener('beforeunload',event=>{if(dirty.size){event.preventDefault();event.returnValue=''}})
async function logout(){if(leave()){dirty.clear();await post({op:'logout'});location.reload()}}
function credentials(user){
 return '<h3>Acceso personal</h3><div class=grid>'+inputField('username','Usuario',user?.username,'required minlength=3 maxlength=48 autocapitalize=none spellcheck=false')+'<p class=compact>Usa de 3 a 48 letras sin tildes, números, punto, guion o guion bajo.</p>'+passwordFields(!!user)+'</div>'
}
function passwordFields(editing){
 const attrs='type=password autocomplete=new-password minlength=6 maxlength=128 '+(editing?'':'required')
 return '<label>'+(editing?'Nueva contraseña (mínimo 6 caracteres, en blanco para conservar)':'Contraseña (mínimo 6 caracteres)')+'<input name=password '+attrs+'></label><label>Confirmar contraseña<input name=confirmation '+attrs+'></label>'
}
function checkedCredentials(f){
 const x=Object.fromEntries(new FormData(f))
 if(x.password!==x.confirmation)throw Error('Las contraseñas no coinciden.')
 delete x.confirmation
 return x
}
function adminList(){
 return '<article><div class=line><h2>Administradores</h2>'+button('+ Alta de administrador','adminForm(0)')+'</div>'+table('Usuario|Estado|Gestión',data.admins.map(a=>'<tr><td>'+esc(a.username)+(a.id===data.account_id?' · Tu cuenta':'')+'</td><td><span class="badge '+(a.active?'':'gray')+'">'+(a.active?'Activo':'Baja')+'</span></td><td>'+button('Editar','adminForm('+a.id+')')+(a.id===data.account_id?'':button(a.active?'Desactivar':'Reactivar','toggleAdmin('+a.id+')'))+'</td></tr>').join(''),'')+'</article>'
}
function toggleAdmin(i){if(confirm('¿Cambiar el estado de este administrador? Se cerrarán sus sesiones.'))applyChange({op:'toggle_admin',id:i})}
function adminForm(i){
 modal('<h2>'+(i?'Editar administrador':'Alta de administrador')+'</h2><p>Acceso a la gestión de cuentas, los vídeos y los datos del estudio.</p><form id=adminFormBox>'+credentials(data.admins.find(a=>a.id===i))+submits('Guardar administrador'))
 $('adminFormBox').onsubmit=async e=>{
 e.preventDefault()
 const x=checkedCredentials(e.target)
 const r=await post({op:'administrator',id:i,...x})
 if(r.relogin)return location.reload()
 $('modal').close();await load();render();notify('Administrador guardado')
 }
}
function myPassword(){
 if(!leave())return
 dirty.clear()
 modal('<h2>Cambiar contraseña</h2><p>'+esc(data.username)+' · Deberás volver a entrar.</p><form id=passBox><label>Contraseña actual<input name=current type=password autocomplete=current-password required></label><div class=grid>'+passwordFields(false)+'</div>'+submits('Guardar y salir'))
 $('passBox').onsubmit=async e=>{e.preventDefault();await post({op:'password',...checkedCredentials(e.target)});location.reload()}
}
function thumbnail(v){
 return '<button type=button class=thumb aria-label="Reproducir '+id(v)+'" onclick="preview('+v+')"><video muted playsinline preload="none" data-clip="'+v+'"></video><span>▶</span></button>'
}
let observer
function thumbnails(){
 observer?.disconnect()
 const show=v=>{
  v.onerror=()=>{v.style.display='none'}
  v.onloadeddata=()=>{
   if(!v.isConnected||!v.videoWidth)return
   const frame=document.createElement('canvas')
   frame.width=288;frame.height=188;frame.style.cssText='width:100%;height:100%;display:block'
   const scale=Math.min(frame.width/v.videoWidth,frame.height/v.videoHeight)
   const w=v.videoWidth*scale,h=v.videoHeight*scale
   frame.getContext('2d').drawImage(v,(288-w)/2,(188-h)/2,w,h)
   v.replaceWith(frame)
   v.onloadeddata=v.onerror=null
   v.removeAttribute('src');v.load()
  }
  v.preload='auto';v.src='/video/'+v.dataset.clip+'#t=0.1'
 }
 if(!window.IntersectionObserver){document.querySelectorAll('.thumb video').forEach(show);return}
 observer=new IntersectionObserver(entries=>entries.forEach(e=>{if(e.isIntersecting){observer.unobserve(e.target);show(e.target)}}),{rootMargin:'200px'})
 document.querySelectorAll('.thumb video').forEach(v=>observer.observe(v))
}
function removeButton(v){return button('Eliminar vídeo','confirmRemoval('+v+')','danger')}
function confirmRemoval(v){
 if(dirty.size)return notify('Guarda antes los cambios de IA.')
 const clip=data.clips.find(c=>c.id===v)
 const counts=[data.reads.filter(r=>r.v===v).length,data.follow.filter(r=>r.v===v&&r.stamp).length,data.runs.filter(r=>r.v===v).length]
 modal('<h2>¿Eliminar '+id(v)+' del banco?</h2><p><strong>'+esc(clip.filename||'Sin nombre')+'</strong></p><p>Se borrarán el archivo del servidor, su ficha, la referencia diagnóstica y los registros de estudio y pruebas asociados.</p><div class=stats>'+stat(counts[0],'1.ª sesión')+stat(counts[1],'2.ª sesión')+stat(counts[2],'Registros de IA')+'</div><p>El vídeo desaparecerá de ambas sesiones para todos los investigadores. Esta acción es irreversible.</p><div class=actions><button type=button id=cancelRemoval autofocus>Cancelar</button><button type=button id=deleteNow class=danger>Eliminar definitivamente</button></div>')
 $('cancelRemoval').onclick=()=>$('modal').close()
 $('deleteNow').onclick=async e=>{
  const btn=e.currentTarget
  btn.disabled=true
  try{
   const result=await post({op:'remove_clip',v,confirm:id(v),filename:clip.filename,counts})
   $('modal').close();await load();render();notify(result.warning||'Vídeo eliminado del banco.')
  }finally{btn.disabled=false}
 }
}
function bank(){
 if(!data.clips.length)return '<p class=empty>Banco vacío. Incorpora vídeos para iniciar las lecturas.</p>'
 return '<div class="line bankTop"><div><b>Determinaciones de IA</b><small>5 por modelo y vídeo · Epilepsia 1–10 · Código 0–5 · NV = información visual insuficiente. Registra la versión y la fecha de cada consulta debajo de sus puntuaciones. Pulsa Descriptores para registrar la respuesta de cada consulta.</small></div><div class=actions><span id=pending role=status></span>'+button('Plantilla IA','templateCSV()')+'<input hidden type=file id=batch accept=".csv" onchange="batchAI(this)">'+button('Importar IA desde CSV',"$('batch').click()")+button('Guardar cambios IA','saveGrid()','primary')+'</div></div>'+
 data.clips.map(c=>foldClip(c,'admin')+'<div class="line videoTitle"><div style="flex:1;min-width:190px;overflow-wrap:anywhere"><small>Estudio · 1.ª sesión: '+c.reviews[0][0]+' · 2.ª sesión: '+c.reviews[0][1]+'</small>'+refCell(c.id)+'</div><div class=actions>'+button('Ver','preview('+c.id+')')+button('Editar nombre','renameClip('+c.id+')')+button('Ficha técnica','metaForm('+c.id+')')+removeButton(c.id)+'</div></div><div class=scroll><table class=matrix><thead><tr><th rowspan=2>N.º</th>'+systems.map(m=>'<th class=model colspan=4>'+m+'</th>').join('')+'</tr><tr>'+systems.map(()=>'<th>Crisis epiléptica</th><th>Seguridad epilepsia</th><th>Código crisis ILAE</th><th>Seguridad código</th>').join('')+'</tr></thead><tbody>'+[1,2,3,4,5].map(n=>'<tr class=determination><th rowspan=3>'+n+'</th>'+systems.map((m,i)=>cells(c.id,i,n)).join('')+'</tr><tr class=metadata>'+systems.map((m,i)=>runDetails(c.id,i,n)).join('')+'</tr><tr class=descriptorRow>'+systems.map((m,i)=>descriptorCell(c.id,i,n)).join('')+'</tr>').join('')+'</tbody></table></div></details>').join('')+
 '<p class=tip>Registro manual. Los vídeos no se envían a proveedores de IA. Los campos vacíos son datos pendientes.</p>'
}
function runDetails(v,i,n){
 const key=v+'_'+i+'_'+n,r=runAt(v,systems[i],n)
 const field=(suffix,title,type,value)=>'<td colspan=2><label>'+title+'<input type="'+type+'" maxlength=120 aria-label="'+id(v)+' '+systems[i]+' '+n+' '+title+'" id="r'+key+suffix+'" value="'+esc(value??'')+'" oninput="gridEdit(\''+key+'\',\''+suffix+'\')"></label>'+'</td>'
 return field('x','Versión','text',r?.version)+field('y','Fecha de consulta','date',r?.day)
}
function cells(v,i,n){
 const key=v+'_'+i+'_'+n,r=runAt(v,systems[i],n),k=r?.code||'',nature=['NE','IND',''].includes(k)?k:'E'
 const pick=(j,title,opts,value)=>'<td><select id="r'+key+j+'" aria-label="'+id(v)+' '+systems[i]+' '+n+' '+title+'" onchange="gridEdit(\''+key+'\',\''+j+'\')" '+(j==='a'&&nature==='IND'||['c','d'].includes(j)&&['NE','IND'].includes(nature)?'disabled':'')+'>'+opt('','—',value)+(j==='c'?groupedCodes(opts,value):opts.map(([x,t])=>opt(x,t,value)).join(''))+'</select></td>'
 return pick('b','Crisis',[['E','Sí'],['NE','No'],['IND','NV']],nature)+pick('a','Seguridad epilepsia',Array.from({length:10},(_,i)=>[i+1,i+1]),r?.seguridad_epilepsia)+pick('c','Código',codes().filter(a=>!['IND','NE'].includes(a[0])),nature==='E'?k:'')+pick('d','Seguridad código',[0,1,2,3,4,5,'NV'].map(x=>[x,x]),r?.confianza_tipo_no_valorable?'NV':r?.seguridad_codigo)
}
function picks(key){return [...'bacdxy'].map(j=>$('r'+key+j))}
function gridEdit(key,j){
 let [b,a,c,d]=picks(key)
 if(j==='b'){
  if(!b.value)a.value=''
  if(b.value!=='E')c.value=d.value=''
  if(b.value==='IND'||(a.value&&((b.value==='E')!=(+a.value>=6))))a.value=''
 }else if(j==='a'&&a.value)b.value=+a.value>=6?'E':'NE'
 else if((j==='c'&&c.value)||(j==='d'&&d.value))b.value='E'
 a.disabled=b.value==='IND';c.disabled=d.disabled=['NE','IND'].includes(b.value)
 if(c.disabled)c.value=d.value=''
 for(let el of picks(key))el.closest('td').classList.add('changed')
 dirty.add(key);$('pending').textContent=dirty.size+' sin guardar'
}
async function saveGrid(){
 if(busy||!dirty.size)return notify('No hay cambios pendientes.')
 let items=[],clear=false
 for(const key of dirty){
  let [v,i,n]=key.split('_').map(Number),model=systems[i],original=runAt(v,model,n)
  let [b,a,c,d,version,day]=picks(key).map(x=>x.value.trim())
  if(!picks(key)[5].checkValidity()){picks(key)[5].reportValidity();return}
  if(!b&&!original&&(version||day)){picks(key)[0].focus();return notify('Selecciona la naturaleza del episodio para guardar la determinación.')}
  if(!b&&!a&&!c&&!d){if(original){clear=true;items.push({v,model,n,original,clear:true,code:''})}continue}
  if(!b||b!=='IND'&&!a||b==='E'&&(!c||!d)||a&&((b==='E')!=(+a>=6))){
   picks(key)[0].focus();return notify('Completa '+id(v)+' · '+model+' · '+n+'. Sí requiere 6–10 y código. No requiere 1–5.')
  }
  items.push({v,model,n,original,version,day,code:b==='E'?c:b,seguridad_epilepsia:a?+a:null,seguridad_codigo:d&&d!=='NV'?+d:null,confianza_tipo_no_valorable:d==='NV'})
 }
 if(clear&&!confirm('¿Borrar las determinaciones que has vaciado?'))return
 busy=true
 const top=window.scrollY;const edits=document.querySelectorAll('.matrix select:not(:disabled),.matrix input');edits.forEach(x=>x.disabled=true)
 try{if(items.length)await post({op:'grid',items});await load();dirty.clear();render();window.scrollTo(0,top);notify('Determinaciones guardadas')}
 finally{edits.forEach(x=>x.disabled=false);busy=false}
}

const expandedClips=new Set()
function completionTitle(v,done){
 return id(v)+' · Información '+(done?'completa. Marcar como incompleta':'incompleta. Marcar como completa')
}
function completionButton(c){
 const done=!!c.complete,title=completionTitle(c.id,done)
 return '<button type=button class=completeness aria-pressed="'+done+'" aria-label="'+title+'" title="'+title+'" onclick="markComplete(event,this,'+c.id+')">'+(done?'✓':'!')+'</button>'
}
async function markComplete(event,el,v){
 event.preventDefault();event.stopPropagation()
 if(el.disabled)return
 el.disabled=true
 try{
  const result=await post({op:'completion',v,complete:el.getAttribute('aria-pressed')!=='true'})
  const clip=data.clips.find(c=>c.id===v)
  if(clip)clip.complete=Number(result.complete)
  el.setAttribute('aria-pressed',String(result.complete))
  el.textContent=result.complete?'✓':'!'
  el.title=completionTitle(v,result.complete);el.setAttribute('aria-label',el.title)
 }catch(e){notify(e.message)}finally{el.disabled=false}
}
function foldClip(c,area){
 const key=area+c.id
 return '<details class=clipFold '+(expandedClips.has(key)?'open ':'')+'ontoggle="expandedClips[this.open?\'add\':\'delete\'](\''+key+'\')"><summary>'+completionButton(c)+thumbnail(c.id).replace('onclick="','onclick="event.preventDefault();event.stopPropagation();')+'<strong>'+id(c.id)+' · '+esc(c.filename||'Sin nombre')+'</strong></summary>'
}
function backupDialog(){
 if(dirty.size)return notify('Guarda los cambios de IA antes de crear la copia.')
 modal('<h2>Copia SQL para MySQL</h2><p>Incluye los datos guardados de estudio y pruebas, las cuentas con sus verificadores de contraseña y los catálogos. Guarda el archivo en un lugar protegido.</p><form method="post" action="/mysql" target="_blank" onsubmit="setTimeout(()=>{this.reset();document.getElementById(\'modal\').close()},100)"><input type=hidden name=token value="__TOKEN__"><label><input type=checkbox name=videos value=1 checked> Incluir los archivos de vídeo</label><p>Con vídeos, el SQL puede ocupar más del doble del tamaño del banco. Comprueba que termine con la marca FIN COPIA antes de importarlo.</p><label>Contraseña de administrador<input required type=password name=password autocomplete=current-password maxlength=128></label><div class=actions><button class=primary>Descargar SQL</button>'+cancel+'</div></form>')
}
