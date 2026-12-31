const $=id=>document.getElementById(id)
const send=(Action,params={})=>chrome.runtime.sendMessage({Action,...params})
let tab,origin,native,items=[],chosen='',revision='',busy=false,adding=false,waiting=0
const preferences=new Map(),sent=new Set()
document.documentElement.classList.toggle('dark',localStorage.theme==='dark')
const streams=(action,params={})=>send('streams.'+action,{tabId:tab.id,...params})
const isPlatform=url=>/^https?:\/\/(?:[\w-]+\.)?(?:youtube\.com\/(?:watch\?|shorts\/|live\/|embed\/)|youtu\.be\/|rutube\.ru\/(?:video|shorts|live\/video|play\/embed|embed)\/|(?:vkvideo\.ru|vk\.com)\/(?:video|clip)|ok\.ru\/video|(?:facebook\.com|instagram\.com|tiktok\.com|x\.com|twitter\.com|fb\.watch|vk\.cc|t\.co)\/.+)/i.test(url)
async function openMain(url=''){
 const base=chrome.runtime.getURL('VideoQueue.html')
 const target=base+(url?'#url='+encodeURIComponent(url)+'&tab='+tab.id:'')
 const [existing]=await chrome.tabs.query({url:base,currentWindow:true})
 if(existing)await chrome.tabs.update(existing.id,{active:true,...(url?{url:target}:{})})
 else await chrome.tabs.create({url:target})
 window.close()
}
$('open').onclick=()=>openMain()
let config=vqDefaults,extended=false
const allHTTPS={origins:['https://*/*']}
function fill(p){
 for(const key of ['minimum','limit','minSeconds'])$(key).value=p[key]
 for(const key of ['priority','group','diagnostics'])$(key).checked=p[key]
 $('extended').checked=p===vqDefaults?false:extended
 $('blocked').value=p.blocked.join('\n')
 $('preferred').value=p.quality
 $('previewMode').value=p.preview
 $('invalid').textContent=''
}
$('configure').onclick=()=>{fill({...config});$('config').showModal()}
$('dismiss').onclick=()=>$('config').close()
$('defaults').onclick=()=>fill(vqDefaults)
$('filters').onsubmit=async e=>{
 e.preventDefault()
 try{
  const settings=vqPreferences({minSeconds:+$('minSeconds').value,minimum:+$('minimum').value,limit:+$('limit').value,
   blocked:$('blocked').value.split(/[\s,;]+/).filter(Boolean),preview:$('previewMode').value,
   quality:+$('preferred').value,priority:$('priority').checked,group:$('group').checked,diagnostics:$('diagnostics').checked})
  const want=$('extended').checked
  if(want!==extended){
   if(want){
    if(!await chrome.permissions.request(allHTTPS)){
     $('extended').checked=false
     throw Error('Доступ не предоставлен. Обычный поиск остаётся доступен.')
    }
   }else if(!await chrome.permissions.remove(allHTTPS)){
    throw Error('Проверьте доступ к сайтам в настройках браузера.')
   }
   extended=want
  }
  const result=await streams('configure',{settings})
  if(result.error)throw Error(result.error)
  $('config').close()
  await action('start')
 }catch(e){$('invalid').textContent=e.message}
}
$('viewer').onclose=()=>{
 const player=$('player')
 player.pause();player.removeAttribute('src');player.load();player.hidden=true
}
function show(kind,heading,body){
 $('signal').dataset.state=kind
 $('heading').textContent=heading
 $('message').textContent=body
}
function warn(text){$('warning').textContent=text}
function selected(){return items.find(c=>c.url===chosen)}
function syncControls(){
 const c=selected()
 $('clipButton').hidden=!clips.available(c)
 $('clipButton').textContent=clips.label(c)
 $('preview').hidden=!c
 $('preview').textContent=config.preview==='none'?'Сведения':config.preview==='video'&&c?.Direct?'Смотреть видео':'Кадр и сведения'
 $('settings').hidden=!c
 if(!c)return
 const noTrack=c.Platform==='DASH'&&c.Audio===false
 for(const option of $('mode').options)option.disabled=noTrack&&audio(option.value)
 if(noTrack&&audio(c.Mode))c.Mode='silent'
 const sound=audio(c.Mode),q=$('quality')
 $('mode').value=c.Mode
 $('qLabel').textContent=sound?'Битрейт':'Качество'
 if(sound)options(q,rates.map(k=>[k,rateLabel(k)]),c.Bitrate)
 else options(q,c.Formats.length?c.Formats.map(n=>[n,dimensions(c,n)||quality(n)]):[[0,c.Direct?(c.HeightHint?quality(c.HeightHint):'Исходное'):'Авто']],c.Height)
 q.disabled=!sound&&!c.Formats.length
 $('langField').hidden=!!c.Direct||c.Mode==='silent'
 languages($('lang'),c)
 $('lang').addEventListener('change',updateButton)
 updateButton()
}
function signature(c){return JSON.stringify([native?.Folder,c.url,c.Mode,audio(c.Mode)?c.Bitrate:c.Height,c.Language])}
function updateButton(){
 const c=selected()
 if(!c)return
 const added=sent.has(signature(c))
 $('add').disabled=!!clips.get(c)||adding||added||!native?.Folder||!!native?.Missing?.length
 $('add').classList.toggle('added',added)
 $('add').querySelector('svg').toggleAttribute('hidden',added)
 $('add').querySelector('span').textContent=clips.get(c)?'Фрагмент · только настройка границ':adding?'Добавляем…':added?'✓ В очереди':'Добавить в очередь'
 const el=$('list').querySelector('[aria-pressed=true]')
 if(el)describe(el,c)
}
$('mode').onchange=()=>{selected().Mode=$('mode').value;syncControls()}
$('quality').onchange=()=>{
 const c=selected();c[audio(c.Mode)?'Bitrate':'Height']=+$('quality').value;syncControls()
}
function choose(c){
 chosen=c.url
 Array.from($('list').children).forEach((el,i)=>{
  el.setAttribute('aria-pressed',String(items[i]===c))
  describe(el,items[i])
 })
 syncControls()
}
const previews=new Map()
function facts(c,full=false){
 const n=c.Height||c.Formats[0], fps=c.FPS||c.Rates?.[n]
 const size=c.Bytes||c.Estimates?.[n]
 const sound=c.HasAudio??(c.Languages?.some(t=>t.Group===c.Groups?.[n])?true:undefined)
 const dim=dimensions(c,n,full)||(c.Direct&&c.HeightHint?(c.WidthHint?c.WidthHint+'×'+c.HeightHint:quality(c.HeightHint)):n?quality(n):'')
 return [dim,fps?fps+' FPS':'',size?(c.Bytes?'':'≈ ')+(size/1048576).toFixed(1)+' МБ':'',
 sound===true?'Есть звук':sound===false?'Без звука':full?'Звук не определён':'',full?duration(c.Duration):''].filter(Boolean).join(' · ')
}
function describe(el,c){
 const line=el.querySelector('.details'),tag=document.createElement('b')
 tag.textContent=c.Combined?'HLS + DASH':c.Direct||c.Platform||'HLS'
 const info=facts(c)||(c.Direct?'Исходное качество':'Авто')
 line.replaceChildren(tag,info)
 line.title=info
}
$('close').onclick=()=>$('viewer').close()
$('preview').onclick=async()=>{
 const c=selected()
 if(!c)return
 const url=c.url
 function showFrame(row,note){
  const src=config.preview==='none'?'':row.Frame||(/^https:\/\//i.test(row.Thumbnail)?row.Thumbnail:'')
  $('clip').textContent=row.Title
  $('facts').textContent=facts(row,true)
  $('note').textContent=note||(!src?'Обложка недоступна.':'')
  $('still').hidden=!src
  $('still').onerror=()=>{$('still').hidden=true}
  if(src)$('still').src=src
 }
 const movie=config.preview==='video'&&c.Direct
 const fetchFrame=config.preview==='poster'&&c.Direct&&!previews.has(url)
 showFrame(c,fetchFrame?'Получаем кадр и характеристики…':c.Notice)
 if(config.preview==='none'||movie){
  $('still').hidden=true
  $('note').textContent=''
 }
 if(movie){
  const player=$('player')
  player.hidden=false
  player.onerror=()=>{if(player.hasAttribute('src'))$('note').textContent='Плеер недоступен. Попробуйте режим «Изображение».'}
  player.src=url
  player.play().catch(()=>{})
 }
 $('viewer').showModal()
 if(!fetchFrame)return
 $('preview').disabled=true
 try{
  const data=await send('previewFile',{URL:url})
  if(!data||typeof data!=='object'||data.Error)throw Error(data?.Error||'Предпросмотр недоступен')
  previews.set(url,data)
  const current=items.find(x=>x.url===url)
  if(current){
   if(!data.Bytes)delete data.Bytes
   Object.assign(current,data)
   const card=$('list').children[items.indexOf(current)]
   describe(card,current)
   card.querySelector('time').textContent=duration(current.Duration)
   if(data.Frame){
    const image=card.querySelector('img')||new Image()
    image.alt='';image.src=data.Frame
    card.querySelector('.image').prepend(image)
   }
   if(current===selected())syncControls()
  }
  showFrame({...c,...data},data.Notice)
 }catch(e){showFrame(c,e.message)}
 finally{$('preview').disabled=false}
}
function render(rows){
 const key=JSON.stringify(rows)
 if(revision===key)return
 revision=key
 const changed=config.priority&&rows[0]?.Playing&&(!items[0]?.Playing||items[0]?.url!==rows[0].url)
 const prev=changed?0:$('list').scrollTop
 for(const url of preferences.keys())if(!rows.some(c=>c.url===url))preferences.delete(url)
 for(const key of previews.keys())if(!rows.some(c=>c.url===key))previews.delete(key)
 document.body.classList.toggle('many',rows.length>1)
 document.body.classList.toggle('short',rows.length===2||screen.availHeight<720)
 items=rows.map(c=>{
  Object.assign(c,previews.get(c.url))
  if(!preferences.has(c.url)){
   const max=config.quality
   preferences.set(c.url,{Mode:localStorage.mode||'mp4',Height:c.Formats.find(n=>!max||n<=max)||c.Formats.at(-1)||0,
     Bitrate:rates.includes(+localStorage.bitrate)?+localStorage.bitrate:192,Language:''})
  }
  return Object.assign(c,preferences.get(c.url))
 })
 $('list').replaceChildren()
 $('empty').hidden=!!items.length
 items.forEach((c,i)=>{
  const card=$('row').content.firstElementChild.cloneNode(true)
  const host=new URL(c.url).hostname
  card.querySelector('strong').title=c.Title;card.querySelector('strong').textContent=c.Title
  card.querySelector('small').textContent=(c.Playing?'▶ Сейчас играет · ':'')+host
  card.querySelector('time').textContent=c.Duration?duration(c.Duration):''
  const b=document.createElement('b');b.textContent=c.Combined?'HLS + DASH':c.Direct||c.Platform||'HLS'
  card.querySelector('.details').append(b,c.Formats.length?quality(c.Formats[0])+' · макс.':'Авто')
  if(config.preview!=='none'&&(c.Frame||/^https:\/\//i.test(c.Thumbnail))){
   const img=new Image();img.alt='';img.referrerPolicy='no-referrer';img.loading='lazy';img.onerror=()=>img.remove();img.src=c.Frame||c.Thumbnail
   card.querySelector('.image').prepend(img)
  }
  card.onclick=()=>choose(c)
  $('list').append(card)
 })
 if(items.length)choose(selected()||items[0]);else{chosen='';syncControls()}
 $('list').scrollTop=prev
}
function display(s){
 if(!s.items)throw Error(s.error||'Не удалось получить список потоков')
 const next=s.settings||vqDefaults
 if(JSON.stringify(config)!==JSON.stringify(next)){
  config=next;preferences.clear();previews.clear();revision=''
 }else for(const c of items)preferences.set(c.url,{Mode:c.Mode,Height:c.Height,Bitrate:c.Bitrate,Language:c.Language})
 $('diag').hidden=!config.diagnostics
 if(!config.diagnostics)$('diag').open=false
 render(s.items)
 $('log').textContent=(s.log||[]).join('\n')||'Нет событий. Запустите видео. Для проверки заголовков включите автопоиск на сайте.'
 $('count').textContent=items.length+' / '+s.limit
 $('auto').checked=s.auto
 $('auto').disabled=false
 $('clear').disabled=!items.length&&!s.checking&&!s.error&&!s.log?.length
 $('search').disabled=s.checking&&!s.full
 if(s.full)show('limit','Достигнут лимит · '+s.limit,'Очистите список, затем запустите нужное видео.')
 else if(items.length)show('ready',items.length===1?'Видео обнаружено':'Видео обнаружены','Можно остановить воспроизведение. Выберите запись в списке.')
 else if(s.checking)show('scan','Проверяем поток','Определяем разрешения и доступные аудиодорожки.')
 else if(s.error)show('error','Поток недоступен',s.error)
 else if(Date.now()-waiting>18000)show('error','Поток пока не найден','Нажмите «Искать» для повторной проверки страницы. Если список пуст, запустите видео снова.')
 else show('wait','Запустите нужное видео на странице','Когда появится счётчик на значке, воспроизведение можно остановить.')
}
async function refresh(){
 if(busy)return
 try{
  const snapshot=await streams('list')
  if(!busy)display(snapshot)
 }catch(e){warn(e.message)}
}
async function action(type,params={}){
 busy=true
 try{
  warn('');waiting=Date.now()
  const result=await streams(type,params)
  if(result?.error)throw Error(result.error)
  display(await streams('list'))
  if(!native?.Folder)await getState()
 }catch(e){warn(e.message)}
 finally{busy=false}
}
$('search').onclick=()=>action('start')
$('clear').onclick=()=>action('clear')
$('auto').onchange=async()=>{
 const enabled=$('auto').checked, permission={origins:[origin+'/*']}
 busy=true
 try{
  if(enabled&&!await chrome.permissions.request(permission)){
   $('auto').checked=false;warn('Автопоиск выключен. Для этого сайта доступ не предоставлен.');return
  }
  await action('auto',{enabled})
  if(!enabled&&!extended)await chrome.permissions.remove(permission)
 }catch(e){warn(e.message)}
 finally{busy=false}
}
$('pick').onclick=async()=>{
 try{
  const folder=await send('choose',{Remember:true})
  if(folder==='!')throw Error('Не удалось открыть выбор папки')
  if(folder){native.Folder=folder;$('folder').textContent=folder;$('folder').title=folder;updateButton()}
 }catch(e){warn(e.message)}
}
$('reconnect').onclick=async()=>{
 if(busy)return
 busy=true
 try{
  await getState()
  warn('')
  await action('start')
 }catch(e){warn(e.message)}
 finally{busy=false}
}
async function getState(){
 $('reconnect').hidden=false
 native=JSON.parse(await send('state'))
 if(native.Error)throw Error(native.Error)
 $('reconnect').hidden=true
 if(native.Missing?.length)throw Error('Не найдены '+native.Missing.join(', ')+'. Запустите install.cmd.')
 $('folder').textContent=native.Folder
 $('folder').title=native.Folder
 updateButton()
}
$('add').onclick=async()=>{
 const c=selected()
 if(!c||adding||clips.get(c))return
 const key=signature(c)
 adding=true;updateButton()
 try{
  const error=await send('add',{IDs:[(c.Direct?'direct:':c.Platform==='DASH'?'dash:':'hls:')+c.url],Indices:[1],Title:c.Title,Duration:c.Duration,Thumbnail:c.Thumbnail,
   Mode:c.Mode,Height:c.Height,Bitrate:c.Bitrate,Language:c.Language,PlayerOrigin:c.PlayerOrigin,Folder:native.Folder})
  if(error)throw Error(error)
  sent.add(key);warn('')
 }catch(e){warn(e.message)}
 finally{adding=false;updateButton()}
}
$('clipButton').onclick=()=>clips.open(selected(),syncControls,tab.id)
async function init(){
 await clips.ready
 ;[tab]=await chrome.tabs.query({active:true,currentWindow:true})
 if(isPlatform(tab?.url))return openMain(tab.url)
 if(!tab?.url?.startsWith('https://'))return openMain()
 origin=new URL(tab.url).origin
 $('domain').textContent=new URL(origin).hostname
 waiting=Date.now()
 extended=await chrome.permissions.contains(allHTTPS)
 const initial=await streams('list')
 if(initial.enabled)display(initial)
 else await action('start')
 if(initial.enabled)await getState().catch(e=>warn(e.message))
 setInterval(refresh,750)
}
init().catch(e=>show('error','Не удалось открыть поиск',e.message))

// Keep help buttons outside labels so clicks never toggle a setting.
const explanations={
 minSeconds:'Скрывает ролики короче заданного времени. Например, 10 секунд скроют шестисекундную заставку. Укажите 0, чтобы отключить фильтр.',
 minimum:'Скрывает небольшие файлы, например короткие заставки. Укажите 0, чтобы видеть все файлы. Потоки HLS, DASH и видео без известного размера останутся в списке.',
 limit:'Сколько записей показывать на одной вкладке. Если список заполнился, очистите его и запустите нужное видео. Можно выбрать от 1 до 100.',
 blocked:'Введите домены через запятую или с новой строки. Например, example.org скроет ролики с этого сайта и его поддоменов. Сам сайт продолжит работать.',
 previewMode:'«Изображение» показывает обложку или кадр. «Видео по нажатию» открывает плеер для прямых файлов, если сайт разрешает. Для HLS и DASH доступна обложка. Без предпросмотра останутся сведения о файле.',
 preferred:'Расширение выберет лучшее качество в заданных пределах. Если все варианты выше, выберет самое низкое из доступных. Перед загрузкой качество можно изменить.',
 priority:'Сначала показываем воспроизводимое видео. Остальные ролики длиной до 10 секунд перемещаем вниз.',
 group:'Объединяет варианты одного плейлиста и совпадающие записи HLS и DASH. Для раздельного выбора протокола отключите настройку и повторите поиск.',
 extended:'Включите для видео с другого сайта. После сохранения обновите страницу и запустите ролик. Отключение отзывает общий доступ. Автопоиск для отдельных сайтов может потребовать повторного разрешения.',
 diagnostics:'Показывает, какие файлы обнаружены и почему некоторые пропущены. Включите перед повторным поиском, если нужный ролик не появился.'
}
const tip=$('tip')
let anchor
function hideTip(){
 anchor?.removeAttribute('aria-describedby')
 anchor=null
 tip.hidden=true
}
function showTip(button,text){
 hideTip()
 anchor=button
 tip.textContent=text
 tip.hidden=false
 button.setAttribute('aria-describedby','tip')
 const rect=button.getBoundingClientRect()
 const left=Math.max(8,Math.min(innerWidth-tip.offsetWidth-8,rect.left+rect.width/2-tip.offsetWidth/2))
 tip.style.left=left+'px'
 tip.style.top=(rect.bottom+8+tip.offsetHeight<innerHeight?rect.bottom+8:rect.top-tip.offsetHeight-8)+'px'
}
for(const [id,text] of Object.entries(explanations)){
 const field=$(id),label=field.parentElement
 const wrap=document.createElement('div'),button=document.createElement('button')
 button.type='button'
 button.className='help'
 button.textContent='?'
 const toggle=label.classList.contains('toggle')
 const title=Array.from(label.childNodes).find(n=>n.nodeType===3).textContent.trim()
 button.setAttribute('aria-label','Подсказка «'+title+'»')
 label.before(wrap)
 if(toggle){
  wrap.className='checkHelp'
  wrap.append(label,button)
 }else{
  label.htmlFor=id
  wrap.className='fieldHelp'
  wrap.append(label,button,field)
 }
 button.onmouseenter=button.onfocus=button.onclick=()=>showTip(button,text)
 button.onmouseleave=button.onblur=hideTip
}
$('config').addEventListener('keydown',e=>{
 if(e.key==='Escape'&&!tip.hidden){e.preventDefault();hideTip()}
})
$('config').addEventListener('close',hideTip)
$('config').addEventListener('scroll',()=>{
 if(!anchor)return
 const rect=anchor.getBoundingClientRect()
 if(rect.top<0||rect.bottom>innerHeight||!anchor.matches(':hover,:focus'))hideTip()
 else showTip(anchor,tip.textContent)
})

// Build a snapshot from known fields only. No raw errors, titles or paths.
function reportHost(value){
 try{return new URL(value).hostname||'не определён'}catch{return 'не определён'}
}
function detectionReport(s){
 const yes=v=>v?'вкл.':'выкл.'
 const lines=['VideoQueue '+document.querySelector('header small').textContent,
  'Страница · '+reportHost(origin),
  'Автопоиск · '+yes(s.auto)+' / Расширенный поиск · '+yes(extended),
  'Загрузчик · '+(native?.Error||!native?.Folder?'связь не подтверждена':native.Missing?.length?'не хватает компонентов':'подключён'),
  'Медиафайлы · '+s.items.length+' из '+s.limit+(s.checking?' · идёт проверка':''),
  'Минимальный размер · '+config.minimum+' КБ', 'Минимальная длительность · '+config.minSeconds+' сек.']
 if(s.full)lines.push('Достигнут лимит. Очистите список или увеличьте лимит.')
 if(!s.items.length&&!s.checking){
  if(!extended)lines.push('Для сторонних плееров включите расширенный поиск в настройках.')
  lines.push('Запустите ролик и нажмите «Искать».')
 }
 for(const [i,c] of s.items.entries()){
  const type=c.Combined?'HLS + DASH':c.Direct||c.Platform||'HLS'
  const resolutions=c.Formats.filter(Number.isFinite).map(n=>dimensions(c,n)||n+'p').join(', ')
  const tracks=c.Languages?.length
  const sound=tracks?'Дорожек · '+tracks:c.HasAudio===false||c.Audio===false?'Без звука':c.HasAudio?'Есть звук':'Звук не определён'
  lines.push('',(i+1)+'. '+type+(c.Playing?' · воспроизводится':'')+(c.url===chosen?' · выбран':''),
   'Сервер · '+reportHost(c.url))
  if(c.PlayerOrigin)lines.push('Плеер · '+reportHost(c.PlayerOrigin))
  if(c.Combined)lines.push('Загрузка · '+c.Platform)
  const shape=dimensions(c,c.Formats[0],true)
  if(shape)lines.push(shape)
  if(resolutions)lines.push('Качество · '+resolutions)
  const fps=c.FPS||c.Rates?.[c.Height||c.Formats[0]]
  lines.push([duration(c.Duration),Number.isFinite(fps)?fps+' FPS':'',sound].filter(Boolean).join(' · '))
 }
 lines.push('','События · сначала новые',...(s.log?.length?s.log.slice(0,30):['Нет событий']))
 return lines.join('\n')
}
$('reportOpen').onclick=async()=>{
 try{
  const s=await streams('list')
  if(!s.settings?.diagnostics)return
  $('reportText').value=detectionReport(s)
  $('copyResult').textContent=''
  $('report').showModal()
 }catch{warn('Не удалось собрать отчёт. Повторите поиск.')}
}
$('reportClose').onclick=()=>$('report').close()
$('report').onclose=()=>{$('reportText').value=''}
$('reportCopy').onclick=async()=>{
 try{
  await navigator.clipboard.writeText($('reportText').value)
  $('copyResult').textContent='Скопировано'
 }catch{
  $('reportText').focus()
  $('reportText').select()
  $('copyResult').textContent='Нажмите Ctrl+C'
 }
}
