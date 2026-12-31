const clips=(()=>{
 const drafts=new Map(),sources=new Map()
 const ready=(async()=>{
  if(!chrome.storage?.session)return
  const data=await chrome.storage.session.get(null)
  for(const [k,v] of Object.entries(data))if(k.startsWith('fragment:'))drafts.set(k,v)
 })()
 const key=c=>'fragment:'+JSON.stringify([c.URL||c.url,c.Index||1])
 const get=c=>c&&drafts.get(key(c))
 const clock=n=>[Math.floor(n/3600),Math.floor(n/60)%60,n%60].map(x=>String(x).padStart(2,'0')).join(':')
 function seconds(value){
  const s=value.trim()
  return /^(?:\d+:)?[0-5]?\d:[0-5]\d$/.test(s)?s.split(':').reduce((a,b)=>a*60+Number(b),0):NaN
 }
 const modal=document.createElement('dialog')
 modal.id='fragment'
 modal.innerHTML=`<div class="clipHead"><strong>Выбор фрагмента</strong><button type="button" aria-label="Закрыть">✕</button></div>
 <div class="clipName"></div>
 <div class="clipFields">${['Начало','Конец'].map(t=>`<div><label>${t}<input type="text" placeholder="00:00:00" maxlength="12"></label><button class="takeTime">Время плеера</button></div>`).join('')}</div>
 <div class="timeline"><div></div><input type="range" aria-label="Начало фрагмента"><input type="range" aria-label="Конец фрагмента"></div>
 <div class="scale"><span>00:00:00</span><span></span></div>
 <div class="length" aria-live="polite"></div><div class="clipError" role="alert"></div>
 <div class="clipNote">Этап 2 · Можно сохранить границы. Скачивание фрагментов пока недоступно.</div>
 <div class="clipFoot"><button>Полное видео</button><button>Сохранить границы</button></div>`
 document.body.append(modal)
 const find=s=>modal.querySelector(s),all=s=>[...modal.querySelectorAll(s)]
 const fields=all('input[type=text]'),ranges=all('input[type=range]'),[reset,save]=all('.clipFoot button')
 let current,max,id,changed,version=0
 function update(){
  const [a,b]=fields.map(f=>seconds(f.value))
  const error=!Number.isFinite(a+b)?'Введите ММ:СС или ЧЧ:ММ:СС':a>=b?'Конец должен быть позже начала':b>max?'Конец выходит за границы видео':a===0&&b===max?'Выберите часть видео или нажмите «Полное видео»':''
  find('.clipError').textContent=error
  save.disabled=!!error
  find('.length').textContent=error?'':'Длительность · '+clock(b-a)
  if(!Number.isFinite(a+b))return
  ranges[0].value=a;ranges[1].value=b
  const bar=find('.timeline div')
  bar.style.left=Math.min(100,100*a/max)+'%'
  bar.style.width=Math.max(0,(Math.min(b,max)-a)*100/max)+'%'
 }
 fields.forEach((field,i)=>{
  field.oninput=update
  field.onblur=()=>{const n=seconds(field.value);if(Number.isFinite(n))field.value=clock(n)}
  ranges[i].oninput=()=>{
   const n=i?Math.max(+ranges[0].value+1,+ranges[1].value):Math.min(+ranges[0].value,+ranges[1].value-1)
   field.value=clock(Math.max(0,Math.min(max,n)));update()
  }
 })
 async function position(){
  if(!id)throw Error()
  const query={target:{tabId:id,allFrames:true},func:()=>Array.from(document.querySelectorAll('video'),v=>({src:v.currentSrc.split('#')[0],time:v.currentTime,d:v.duration,playing:!v.paused&&!v.ended,page:location.href.split('#')[0]}))}
  let frames
  try{frames=await chrome.scripting.executeScript(query)}
  catch{query.target.allFrames=false;frames=await chrome.scripting.executeScript(query)}
  const url=(current.URL||current.url).split('#')[0]
  const media=frames.flatMap(f=>f.result||[]).filter(v=>Number.isFinite(v.time))
  let matches=media.filter(v=>v.src===url)
  if(!matches.length)matches=media.filter(v=>v.d&&Math.abs(v.d-current.Duration)<1.1&&(current.url||v.page===url))
  if(matches.length>1)matches=matches.filter(v=>v.playing)
  if(matches.length!==1)throw Error()
  return Math.floor(matches[0].time)
 }
 all('.takeTime').forEach((btn,i)=>btn.onclick=async()=>{
  const token=version
  try{
   const n=await position()
   if(token!==version)return
   fields[i].value=clock(n)
   if(i===0&&n>=seconds(fields[1].value))fields[1].value=clock(Math.min(max,n+30))
   update()
  }catch{if(token===version)find('.clipError').textContent='Не удалось определить плеер. Откройте расширение на странице видео или введите время вручную.'}
 })
 async function commit(value){
  const k=key(current),callback=changed
  try{
   if(value)await chrome.storage?.session?.set({[k]:value})
   else await chrome.storage?.session?.remove(k)
   if(value)drafts.set(k,value);else drafts.delete(k)
   modal.close();callback()
  }catch{find('.clipError').textContent='Не удалось сохранить выбор.'}
 }
 save.onclick=()=>{update();if(!save.disabled)commit(fields.map(f=>seconds(f.value)))}
 reset.onclick=()=>commit(null)
 find('.clipHead button').onclick=()=>modal.close()
 modal.onclose=()=>version++
 function reason(c){
  if(!c.ClipSource)return c.ClipReason||'Фрагмент недоступен для этого источника.'
  if(['mp3','aac'].includes(c.Mode))return c.ClipAudio===false?'Нет доступных звуковых сегментов.':''
  if(c.ClipReason)return c.ClipReason
  if(c.Height>0&&c.ClipHeights&&!c.ClipHeights.some(n=>n>0&&n<=c.Height))return 'Нет сегментов в этом качестве. Выберите «Максимум».'
  return ''
 }
 function open(c,callback,tabId){
  version++;current=c;changed=callback;max=Math.floor(c.Duration);id=tabId||sources.get(c.URL)
  find('.clipNote').textContent=c.url||['HLS','DASH'].includes(c.Platform)?'Пока можно сохранить только границы потока.':reason(c)||'Перед загрузкой проверим сегменты. Если потребуется весь ролик, задание остановится.'
  find('.clipName').textContent=c.Title
  find('.scale span:last-child').textContent=clock(max)
  const pair=get(c)||[0,Math.min(30,max-1)]
  fields.forEach((f,i)=>{f.value=clock(pair[i]);ranges[i].max=max})
  update();modal.showModal()
 }
 return {reason,clock,ready,get,open,sources,available:c=>c&&!c.Direct&&Number.isFinite(c.Duration)&&c.Duration>=2,
 label:c=>get(c)?get(c).map(clock).join(' – '):'Фрагмент'}
})()
