const $=id=>document.getElementById(id)
const call=(Action,data={})=>chrome.runtime.sendMessage({Action,...data})
const icons={YouTube:['▶','#e72131'],RUTUBE:['R','#193062'],VK:['VK','#0077ff'],OK:['OK','#e86800'],Facebook:['f','#176fea'],Instagram:['◎','linear-gradient(45deg,#ff8731,#e02878,#7836eb)'],TikTok:['♪','#101018'],X:['𝕏','#17191f']}
const modes={mp4:'Видео + звук',silent:'Видео без звука',mp3:'Аудио MP3',aac:'Аудио AAC'}
const heights=[4320,2160,1440,1080,720,480,360,240,144]
const make=(tag,text='',cls='')=>{const el=document.createElement(tag);el.textContent=text;el.className=cls;return el}
function badge(site){
 const [mark,color]=icons[site]||['▶','#6256cc']
 const i=make('i',mark);i.style.background=color;i.title=site;return i
}
for(const site in icons)$('sites').append(badge(site))
function theme(dark){
 document.documentElement.classList.toggle('dark',dark)
 $('theme').textContent=dark?'☀ Светлая':'☾ Тёмная'
}
theme(localStorage.theme==='dark')
$('theme').onclick=()=>{const dark=!document.documentElement.classList.contains('dark');theme(dark);localStorage.theme=dark?'dark':'light'}
options($('mode'),Object.entries(modes),localStorage.mode||'mp4')
const defaults={
 Height:Number(localStorage.height??2160),
 Bitrate:rates.includes(+localStorage.bitrate)?+localStorage.bitrate:192
}
function qualitySelector(el,mode,prefs,available,title='',card=null){
 const music=audio(mode)
 const label=music?'Битрейт аудио':'Качество до'
 if(el===$('quality'))$('qualityTitle').textContent=label
 el.setAttribute('aria-label',label+' '+title)
 el.title=music?'Целевой битрейт выходного файла':'Максимальное разрешение по меньшей стороне'
 if(music)options(el,rates.map(n=>[n,rateLabel(n)]),prefs.Bitrate)
 else options(el,[0,...available].map(n=>[n,card&&n&&dimensions(card,n)||quality(n)]),prefs.Height)
 el.disabled=!music&&!available.length
}
function globalQuality(){qualitySelector($('quality'),$('mode').value,defaults,heights,'для всех')}
globalQuality()
function streamLabel(value){
 try{
  const u=new URL(value.replace(/^(hls|dash):/i,''))
  return u.hostname
 }catch{return 'Ссылка'}
}
$('streamOpen').onclick=()=>{
 $('streamForm').reset()
 $('streamError').textContent=''
 $('streamDialog').showModal()
 $('streamURL').focus()
}
$('streamClose').onclick=()=>$('streamDialog').close()
$('streamForm').onsubmit=e=>{
 e.preventDefault()
 const raw=$('streamURL').value.trim(),type=$('streamType').value
 try{
  const u=new URL(raw)
  if(u.protocol!=='https:'||u.username||u.password||u.port||/\s/.test(raw))throw Error()
  const found=/\.(m3u8|mpd)$/i.exec(u.pathname)?.[1].toLowerCase()
  const inferred=found==='m3u8'?'hls':found==='mpd'?'dash':''
  if(!type&&!inferred){
   $('streamError').textContent='Укажите тип потока HLS или MPEG-DASH.'
   return
  }
  const link=raw.split('#')[0].replace(/^https:/i,'https:')
  append(type&&type!==inferred?type+':'+link:link)
  $('streamDialog').close()
 }catch{$('streamError').textContent='Укажите HTTPS-ссылку без логина, пароля и нестандартного порта.'}
}
function entry(c){
 const el=$('entry').content.firstElementChild.cloneNode(true)
 const t=el.querySelector('.thumb');t.append(badge(c.Platform))
 if(c.Thumbnail?.startsWith('https://')){
  const img=new Image();img.alt='';img.loading='lazy';img.referrerPolicy='no-referrer';img.onerror=()=>img.remove();img.src=c.Thumbnail;t.append(img)
 }
 if(c.Duration>0){
 const n=Math.floor(c.Duration)
 t.append(make('span',duration(n)))
 }
 el.querySelector('.source').append(badge(c.Platform),c.Platform)
 if(['HLS','DASH'].includes(c.Platform)&&c.URL&&!c.Title.includes(streamLabel(c.URL)))el.querySelector('.source').append(make('small',streamLabel(c.URL)))
 el.querySelector('h3').textContent=c.Title
 el.title=['HLS','DASH'].includes(c.Platform)?c.Folder||c.Title:c.URL||c.Folder||''
 return el
}
let state={},cache=new Map(),pending='',timer,ready=false,submitting=false,oldJobs='',records=[]
const urls=()=>[...new Set($('urls').value.trim().split(/\s+/).filter(Boolean))]
const selected=()=>records.filter(c=>c.checked&&!c.issue)
function validate(c){
 c.issue=audio(c.Mode)
   ? (!c.Audio?'У ролика нет доступного звука. Выберите видео.':'')
   : !c.Video?'Доступно только аудио. Выберите MP3 или AAC.'
   : c.Height<0?'Нет разрешения в пределах лимита. Выберите другое качество.':''
}
const blockedClip=c=>clips.get(c)&&clips.reason(c)
function counter(){
 const n=selected().length
 $('all').checked=n>0&&n===records.filter(c=>!c.issue).length;$('all').indeterminate=n>0&&n<records.length
 $('add').disabled=selected().some(blockedClip)||!n||submitting||!ready||!!state.Missing?.length||urls().some(u=>!cache.has(u))
 $('add').textContent=selected().some(blockedClip)?'Фрагмент недоступен для источника':'＋ Добавить в очередь'+(n?' · '+n:'')
}
function apply(c){
 c.Mode=$( 'mode').value

 c.Bitrate=defaults.Bitrate
 const cap=defaults.Height
 c.Height=cap?(c.Formats.find(n=>n<=cap)??(c.Formats.length?-1:0)):0
}
function preview(){
 $('cards').replaceChildren();records=[]
 for(const url of urls()){
  const group=cache.get(url)
  if(!group)continue
  if(group.error){$('cards').append(make('p','Ссылка '+(urls().indexOf(url)+1)+' · '+streamLabel(url)+' — '+group.error,'error'));continue}
  for(const c of group){
   records.push(c)
   const el=entry(c),box=make('input'),mode=make('select'),q=make('select')
   box.type='checkbox';box.checked=c.checked;box.ariaLabel='Выбрать '+c.Title
   box.onchange=()=>{c.checked=box.checked;counter()};el.prepend(box)
   mode.ariaLabel='Формат '+c.Title;q.ariaLabel='Качество '+c.Title
   options(mode,Object.entries(modes),c.Mode)
   for(const opt of mode.options)opt.disabled=audio(opt.value)?!c.Audio:!c.Video
   const lang=make('select')
   lang.ariaLabel='Язык озвучки '+c.Title
   function switchMode(){
    c.Mode=mode.value
    qualitySelector(q,c.Mode,c,c.Formats,c.Title,c)
    if(!audio(c.Mode)&&c.Height<0){
     const opt=new Option('Выберите…','-1');opt.disabled=true;q.add(opt);q.value='-1'
    }
    update()
   }
   function update(){
    c[audio(c.Mode)?'Bitrate':'Height']=+q.value
    if(['HLS','DASH'].includes(c.Platform))languages(lang,c)
    validate(c);box.disabled=!!c.issue;box.checked=c.checked&&!c.issue;counter()
    const meta=el.querySelector('.meta')
    meta.classList.toggle('error',!!c.issue)
    if(c.issue){meta.textContent=c.issue;return}
    const res=c.Height||c.Formats[0]
    const bytes=clips.get(c)?0:audio(c.Mode)?c.Duration*c.Bitrate*125:c.Estimates?.[res]
    if(blockedClip(c)){meta.textContent=clips.reason(c);meta.classList.add('error');return}
    const stream=['HLS','DASH'].includes(c.Platform)
    const fps=stream&&!audio(c.Mode)&&c.Rates?.[res]
    const sound=stream&&c.Mode!=='silent'&&c.AudioUnknown?'Звук не подтверждён':''
    meta.textContent=[audio(c.Mode)?rateLabel(c.Bitrate):res?(dimensions(c,res,true)||quality(res)):stream?'Исходное качество':'Авто',fps?Number(fps.toFixed(2))+' кадр/с':'',sound,bytes?'≈ '+(bytes/1048576).toFixed(1)+' МБ':'',!audio(c.Mode)&&(!c.Audio||c.Mode==='silent')?'Без звука':''].filter(Boolean).join(' · ')
   }
   q.onchange=update;mode.onchange=switchMode;switchMode()
   el.querySelector('.controls').append(mode,q);if(['HLS','DASH'].includes(c.Platform)&&c.Languages?.length)el.querySelector('.controls').append(lang);if(clips.available(c)){
    const edit=make('button',clips.label(c),'clipBtn')
    edit.onclick=()=>clips.open(c,preview)
    el.querySelector('.grow').append(document.createElement('br'),edit)
   }
   $('cards').append(el)
  }
 }
 counter()
}
$('mode').onchange=()=>{
 localStorage.mode=$('mode').value
 globalQuality();records.forEach(apply);preview()
}
$('quality').onchange=()=>{
 const music=audio($('mode').value),value=+$('quality').value
 if(music)localStorage.bitrate=defaults.Bitrate=value
 else localStorage.height=defaults.Height=value
 for(const c of records){
  if(music)c.Bitrate=value
  else c.Height=value?(c.Formats.find(n=>n<=value)??(c.Formats.length?-1:0)):0
 }
 preview()
}
$('all').onchange=()=>{records.forEach(c=>c.checked=$('all').checked);preview()}
function input(){
 clearTimeout(timer);$('notice').textContent=''
 const list=urls()
 for(const url of cache.keys())if(!list.includes(url))cache.delete(url)
 preview();timer=setTimeout(()=>{timer=null;scan()},650)
}
$('urls').oninput=input
$('retry').onclick=()=>{cache.clear();input()}
async function scan(){
 const list=urls(),next=list.find(u=>!cache.has(u))
 $('hint').textContent=!list.length?'Вставьте ссылку на видео, .m3u8 или .mpd. Для адресов без расширения выберите «Поток HLS / DASH».':next?'Проверка ссылок · '+(list.length-list.filter(u=>!cache.has(u)).length)+' из '+list.length:'Проверено ссылок · '+list.length
 $('retry').hidden=!list.length||!!pending
 if(!next||timer||pending||!ready||state.Probe==='Проверка…'||submitting)return
 pending=next
 try{
 const err=await call('probe',{IDs:[next]})
 if(err){cache.set(next,{error:err});pending='';preview()}
 }catch{pending=''}
}
$('paste').onclick=async()=>{try{append(await navigator.clipboard.readText())}catch{$('notice').textContent='Используйте Ctrl + V';$('urls').focus()}}
function append(url){if(url){$('urls').value=[$('urls').value.trim(),url].filter(Boolean).join('\n');input()}}
function take(){const params=new URLSearchParams(location.hash.slice(1)),url=params.get('url');if(url&&params.has('tab'))clips.sources.set(url,+params.get('tab'));append(url);history.replaceState(null,'',location.pathname)}
window.onhashchange=take;take()
$('browse').onclick=async()=>{
 $('browse').disabled=true
 try{const path=await call('choose');if(path==='!')$('notice').textContent='Введите путь вручную';else if(path)$('folder').value=path}
 finally{$('browse').disabled=false}
}
$('add').onclick=async()=>{
 if(submitting||selected().some(blockedClip))return
 submitting=true;counter();$('notice').textContent=''
 try{
 for(const c of selected()){
 const err=await call(clips.get(c)?'addClip':'add',{Clip:clips.get(c),IDs:[c.URL],Indices:[c.Index],Mode:c.Mode,Language:c.Language,Bitrate:c.Bitrate,Height:c.Height,Folder:$('folder').value.trim(),Title:c.Title,Thumbnail:c.Thumbnail,Duration:c.Duration})
 if(err)throw Error(err)
 c.checked=false
 }
 $('urls').value=urls().filter(u=>cache.get(u)?.error||cache.get(u)?.some(c=>c.issue||c.checked)).join('\n');input()
 }catch(e){$('notice').textContent=e.message;preview()}
 finally{submitting=false;counter()}
}
$('urls').onkeydown=e=>{if(e.ctrlKey&&e.key==='Enter')$('add').click()}
function track(percent){
 const t=make('div','','track'),b=make('div');b.style.width=Math.min(100,percent)+'%';t.append(b);return t
}
const terminal=['done','stopped','error']
function queue(){
 const jobs=state.Jobs||[],n=jobs.length
 $('pause').textContent=state.Paused?'Продолжить':'Пауза очереди'
 $('pause').title='Текущий файл будет обработан до конца'
 $('count').textContent=n
 const key=JSON.stringify(jobs);if(key===oldJobs)return
 oldJobs=key
 const list=$('jobs'),summary=$('summary')
 list.replaceChildren();summary.replaceChildren()
 const done=jobs.filter(j=>j.Status==='done').length
 $('clear').hidden=!done
 if(!n){const box=make('div','','empty');box.append(make('b','Очередь пуста'),'Добавьте ссылки, чтобы начать загрузку');list.append(box);return}
 const pct=Math.floor(jobs.reduce((a,j)=>a+(terminal.includes(j.Status)?100:j.Percent||0),0)/n)
 summary.append(make('b','Обработано '+pct+'%  ·  Готово '+done+' из '+n),track(pct))
 for(const j of jobs){
 const el=entry(j),controls=el.querySelector('.controls')
 const status={wait:'В очереди',run:'Загрузка',cancel:'Отмена…',stopped:'Отменено',done:'Готово',error:'Ошибка'}[j.Status]
 el.querySelector('.source').append(make('span',status,'pill '+j.Status))
 el.querySelector('.meta').textContent=[j.Mode==='mp4'&&j.HasAudio===false?'Сохранено без звука':modes[j.Mode],audio(j.Mode)?rateLabel(j.Bitrate):quality(j.Height),j.AverageFPS&&('ср. '+j.AverageFPS+' кадр/с'),j.Language,j.Clip?.map(clips.clock).join(' – '),j.Detail||j.Folder].filter(Boolean).join(' · ')
 if(j.Status==='run')el.querySelector('.grow').append(track(j.Percent))
 function action(a,name){const b=make('button',name,'link');b.onclick=()=>call(a,{ID:j.ID});controls.append(b)}
 if(j.Status==='run')action('cancel','Отменить')
 else if(j.Status!=='cancel'){
 if(j.Status==='done')action('open','В папке')
 if(['error','stopped'].includes(j.Status))action('retry','Повторить')
 action('remove','Убрать')
 }
 list.append(el)
 }
}
for(const a of ['pause','clear'])$(a).onclick=()=>call(a)
async function poll(){
 try{
 const s=JSON.parse(await call('state'))
 if(s.Error)throw Error(s.Error)
 state=s;ready=true
 $('connection').textContent='● Подключено';$('connection').className='done'
 $('warn').textContent=s.Missing?.length?'Не найдены '+s.Missing.join(', ')+'. Запустите install.cmd.':''
 if(!$('folder').dataset.init){$('folder').value=s.Folder;$('folder').dataset.init='1'}
 if(pending&&s.Source===pending&&s.Probe!=='Проверка…'){
 const data=(s.Items||[]).filter(c=>c.Video||c.Audio).map(c=>{c.Platform=s.Platform;c.URL=pending;c.checked=true;apply(c);return c})
 cache.set(pending,data.length?data:{error:s.Probe||'Нет видео'});pending='';preview()
 }
 queue();counter();await scan()
 }catch(e){ready=false;pending='';$('warn').textContent=e.message;$('connection').textContent='Нет связи';$('connection').className='error';counter()}
 finally{setTimeout(poll,650)}
}
clips.ready.then(poll)
