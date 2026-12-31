const watches=new Map()
const MAX_REQUESTS=180, activeRequests=new Set()
let prefs=vqDefaults,limit=prefs.limit
function blocked(url){
 const host=new URL(url).hostname.replace(/\.$/,'')
 return prefs.blocked.some(d=>host===d||host.endsWith('.'+d))
}
function tooSmall(bytes){return bytes>0&&bytes<prefs.minimum*1024}
function tooShort(seconds){return seconds>0&&seconds<prefs.minSeconds}
function sameRecording(a,b){
 if(a.Direct||a.Combined||a.Platform===b.Platform||a.PlayerOrigin!==b.PlayerOrigin)return false
 if(!(a.Duration>0&&b.Duration>0&&Math.abs(a.Duration-b.Duration)<0.25))return false
 const stem=url=>url.replace(/\.(mpd|m3u8)(?=\?|$)/i,'')
 if(stem(a.url)!==stem(b.url)||!a.Formats.length||a.Formats.length!==b.Formats.length)return false
 if(a.Audio!==b.Audio||a.AudioUnknown||b.AudioUnknown)return false
 if((a.Languages?.length||0)!==(b.Languages?.length||0)||(a.Languages?.length||0)>1)return false
 return a.Formats.every((n,i)=>n===b.Formats[i]&&a.Sizes?.[n]&&
  String(a.Sizes[n])===String(b.Sizes?.[n])&&
  (!a.Rates?.[n]||!b.Rates?.[n]||Math.abs(a.Rates[n]-b.Rates[n])<0.1))
}
function applySettings(raw){
 prefs=vqPreferences(raw)
 limit=prefs.limit
 for(const [id,s] of watches){
  const allowed=url=>!blocked(s.origin)&&!blocked(url)&&vqKind(url)!=='Сегмент'
  s.items=s.items.filter(c=>allowed(c.url)&&!tooShort(c.Duration)&&!(c.Direct&&tooSmall(c.Bytes))).slice(0,limit)
  s.queue=s.queue.filter(task=>allowed(task.url))
  if(!prefs.diagnostics)s.log=[]
  refreshBadge(id,s)
 }
}
chrome.storage.onChanged.addListener((changes,area)=>{
 if(area==='local'&&changes.detection)applySettings(changes.detection.newValue)
})
const tabKey=id=>'vqTab'+id
const initWatches=Promise.all([chrome.storage.session.get(null),chrome.storage.local.get(['detection','hlsLimit'])]).then(([saved,settings])=>{
 for(const [key,v] of Object.entries(saved))if(key.startsWith('vqTab')&&v.origin){
  watches.set(+key.slice(5),{...v,media:new Map(v.frames||[]),queue:[],seen:new Set(v.items.map(x=>x.url)),children:new Set(v.children),pending:0})
 }
 applySettings(settings.detection||{limit:settings.hlsLimit||30})
})
function refreshBadge(id,s){
 if(watches.get(id)!==s)return
 if(prefs.minSeconds&&s.media?.size){
  const hidden=new Set()
  for(const videos of s.media.values())for(const v of videos)if(v.src&&tooShort(v.duration))hidden.add(v.src)
  if(hidden.size)s.items=s.items.filter(c=>{
   if(!c.Direct||!hidden.has(c.url))return true
   note(s,c.url,'Файл короче '+prefs.minSeconds+' с')
   return false
  })
 }
 const n=prefs.minSeconds?withPreview(s).length:s.items.length
 const message=n>=limit?'Достигнут лимит потоков. Очистите список.':
 n?'Поток обнаружен. Можно остановить воспроизведение.':
 s.pending||s.queue.length?'Проверяем потоки…':s.error||'Запустите нужное видео на странице.'
 chrome.action.setTitle({tabId:id,title:'VideoQueue · '+message}).catch(()=>{})
 chrome.action.setBadgeText({tabId:id,text:n?String(n):''}).catch(()=>{})
 chrome.storage.session.set({[tabKey(id)]:{origin:s.origin,auto:s.auto,frames:[...(s.media||[])],items:s.items,children:[...s.children],error:s.error,log:s.log,priority:s.priority}}).catch(()=>{})
}
function forget(id){
 watches.delete(id)
 chrome.storage.session.remove(tabKey(id))
 chrome.action.setBadgeText({tabId:id,text:''}).catch(()=>{})
 chrome.action.setTitle({tabId:id,title:'VideoQueue'}).catch(()=>{})
}
async function rememberMedia(id,frame,info){
 await initWatches
 const watch=watches.get(id)
 if(!watch||!Array.isArray(info))return
 watch.media??=new Map()
 if(watch.media.size<20||watch.media.has(frame))watch.media.set(frame,info.slice(0,30))
 refreshBadge(id,watch)
}
function withPreview(s){
 const videos=[...(s?.media?.values()||[])].flat().sort((a,b)=>Number(b.playing)-Number(a.playing)||(b.started||0)-(a.started||0))
 const rows=s?.items||[]
 const matches=(c,v)=>v.src&&(c.url===v.src||c.aliases?.includes(v.src))
 function identify(v){
  const direct=rows.find(c=>c.url===v.src)
  if(direct)return direct
  const exact=rows.filter(c=>matches(c,v))
  if(exact.length)return exact.length===1?exact[0]:null
  if(!v.duration||(!v.blob&&v.src))return null
  const possible=rows.filter(c=>!c.Direct&&Math.abs(c.Duration-v.duration)<1)
  return possible.length===1?possible[0]:null
 }
 const mapping=videos.map(v=>[v,identify(v)])
 const active=mapping.find(([v,c])=>v.playing&&c)?.[1]
 if(active&&s)s.priority=active.url
 const top=prefs.priority&&(active||rows.find(c=>c.url===s.priority||c.aliases?.includes(s.priority)))
 return rows.map((c,i)=>{
  const match=mapping.find(([,item])=>item===c)?.[0]
  const {aliases,...visible}=c
  const fallback=/^(master|index|manifest|playlist|stream|main|HLS)$/i.test(c.Title)?'Видео '+(i+1):c.Title
  return {...visible,Playing:active===c,WidthHint:match?.width,HasAudio:match?.audible||undefined,HeightHint:match?.height,Duration:c.Duration||match?.duration||0,Title:match?.title||fallback,Thumbnail:match?.poster||c.Thumbnail}
 }).filter(c=>!tooShort(c.Duration)).sort((a,b)=>{
  if(!prefs.priority)return 0
  const rank=c=>c.Playing?3:c.Duration>0&&c.Duration<=10?0:c.url===top?.url?2:1
  return rank(b)-rank(a)
 })
}
async function startWatch(id,url,auto,fresh=false){
 await initWatches
 const u=new URL(url)
 if(u.protocol!=='https:')throw Error('Нужна вкладка HTTPS')
 const s={origin:u.origin,auto,items:[],seen:new Set(),children:new Set(),queue:[],pending:0,error:''}
 watches.set(id,s)
 refreshBadge(id,s)
 if(blocked(s.origin)){s.error='Сайт исключён в настройках обнаружения.';refreshBadge(id,s);return}
 if(fresh){
  const tag=()=>{globalThis.__vqFresh=true}
  try{await chrome.scripting.executeScript({target:{tabId:id,allFrames:true},func:tag})}
  catch{await chrome.scripting.executeScript({target:{tabId:id},func:tag}).catch(()=>{})}
 }
 try{
  await chrome.scripting.executeScript({target:{tabId:id,allFrames:true},files:['kind.js','observe.js']})
 }catch{
  try{await chrome.scripting.executeScript({target:{tabId:id},files:['kind.js','observe.js']})}
  catch{s.error='Разрешите доступ к странице и запустите видео.';refreshBadge(id,s)}
 }
}
function explainFailure(error){
 const text=String(error||'')
 if(text.startsWith('Манифест HLS · '))return 'основной запрос · '+explainFailure(text.slice(text.indexOf('·')+1))
 if(text.startsWith('Вариант HLS · '))return 'дочерний плейлист · '+explainFailure(text.slice(text.indexOf('·')+1))
 const code=text.match(/HTTP\s+(\d{3})\b/i)?.[1]
 if(code)return 'HTTP '+code+' · '+({
  401:'нужна авторизация',403:'доступ запрещён, обновите страницу',
  404:'поток не найден',410:'ссылка устарела',429:'повторите позже'
 }[code]||'ошибка сервера')
 if(/native|не подключился/i.test(text))return 'нет связи с загрузчиком'
 if(/сертификат|TLS/i.test(text))return 'ошибка проверки TLS'
 if(/DNS/i.test(text))return 'не удалось найти сервер'
 if(/время|timeout/i.test(text))return 'сервер не ответил вовремя'
 if(/защищён|шифрован|DRM/i.test(text))return 'защищённый поток не поддерживается'
 if(/эфир/i.test(text))return 'нужна завершённая запись'
 if(/не плейлист HLS|заголовок HLS/i.test(text))return 'сервер не вернул корректный #EXTM3U'
 if(/не содержит полной|неполная или слишком/i.test(text))return 'неполная запись или превышен лимит сегментов'
 if(/изменение инициализации/i.test(text))return 'смена инициализации не поддерживается'
 if(/диапазон/i.test(text))return 'неверный диапазон байтов'
 if(/перенаправлений/i.test(text))return 'слишком много перенаправлений'
 if(/длительности/i.test(text))return 'некорректная длительность'
 if(/вложенный/i.test(text))return 'вложенный главный плейлист'
 if(/пустой, неполный/i.test(text))return 'пустой, неполный или слишком большой ответ'
 if(/кодировка/i.test(text))return 'некорректная кодировка'
 if(/атрибут|значение|структур/i.test(text))return 'ошибка структуры плейлиста'
 if(/HTTPS-адрес|специальные сетевые/i.test(text))return 'недопустимый адрес ресурса'
 if(/HTTPS ·/i.test(text))return 'ошибка соединения HTTPS'
 return 'причина не определена'
}
function collect(s,url,info,kind='HLS',PlayerOrigin){
 if(blocked(s.origin)||blocked(url))return
 if(!info||typeof info!=='object'||!info.Formats){
  note(s,url,kind+' · '+explainFailure(info?.Error||info))
  s.error=info?.Error||'Плейлист недоступен.'
  return
 }
 for(const child of info.Children||[])if(s.children.size<1500)s.children.add(child)
 if(prefs.group)s.items=s.items.filter(x=>!s.children.has(x.url))
 if(tooShort(info.Duration)){note(s,url,kind+' · короче '+prefs.minSeconds+' с');return}
 if((prefs.group&&s.children.has(url))||s.items.some(x=>x.url===url))return
 const {Children,...card}=info
 const candidate={url,...card,Platform:kind,PlayerOrigin,aliases:Children||[]}
 const index=prefs.group?s.items.findIndex(x=>sameRecording(x,candidate)):-1
 if(index>=0){
  const existing=s.items[index]
  const [keep,other]=kind==='DASH'?[candidate,existing]:[existing,candidate]
  s.items[index]={...keep,Combined:true,aliases:[...keep.aliases,other.url,...other.aliases]}
  note(s,url,'Совпадающие HLS и DASH объединены')
  return
 }
 if(s.items.length>=limit)return
 s.items.push(candidate)
 note(s,url,kind+' · проверено')
}
function pump(){
 for(const [id,s] of watches){
  while(activeRequests.size<3&&s.queue.length&&s.items.length<limit){
   const {url,kind,PlayerOrigin}=s.queue.shift()
   if((prefs.group&&s.children.has(url)))continue
   const task={id,url}
   activeRequests.add(task);s.pending++
   nativeCall({Action:'inspect'+kind,URL:url,PlayerOrigin},info=>{
    activeRequests.delete(task);s.pending--
    if(watches.get(id)===s){collect(s,url,info,kind,PlayerOrigin);refreshBadge(id,s)}
    queueMicrotask(pump)
   })
  }
 }
}
function note(s,url,reason){
 if(!prefs.diagnostics)return
 let host='страница'
 try{host=new URL(url).hostname||host}catch{}
 s.log??=[]
 const line=host+' · '+reason
 if(s.log[0]?.slice(11)!==line)s.log.unshift(new Date().toTimeString().slice(0,8)+' · '+line)
 s.log.length=Math.min(30,s.log.length)
}
function playerOrigin(source){
 try{
  const u=new URL(source)
  if(u.protocol==='https:'&&!u.username&&!u.password&&!u.port)return u.origin
 }catch{}
 return ''
}
async function submitHints(id,urls,source){
 await initWatches
 const s=watches.get(id)
 if(!s||!Array.isArray(urls))return
 const PlayerOrigin=playerOrigin(source||s.origin)
 if(PlayerOrigin&&blocked(PlayerOrigin)){note(s,PlayerOrigin,'Плеер исключён');return}
 for(const hint of urls.slice(0,MAX_REQUESTS)){
  const raw=typeof hint==='string'?hint:hint?.name
  if(typeof raw!=='string'||raw.length>8192)continue
  const kind=typeof hint==='string'?'HLS':vqKind(raw,hint.contentType)
  if(kind==='Blob'){note(s,'','Blob · ищем исходные запросы плеера');continue}
  let u
  try{u=new URL(raw)}catch{continue}
  if(u.protocol!=='https:'||u.username||u.password){note(s,'','Нужен HTTPS');continue}
  u.hash=''
  const url=u.href
  if(blocked(s.origin)||blocked(url)){note(s,url,'Домен исключён');continue}
  if(!['HLS','DASH'].includes(kind)&&tooSmall(hint.bytes)){
   s.items=s.items.filter(c=>c.url!==url)
   if(s.seen.size<MAX_REQUESTS)s.seen.add(url)
   note(s,url,'Меньше минимального размера');continue
  }
  if(hint.status&&![200,206].includes(hint.status)&&!(hint.status===304&&['DASH','HLS'].includes(kind))){note(s,url,'Пропущено · HTTP '+hint.status);continue}
  if(!kind||kind==='Сегмент'){
   note(s,url,(kind||'Формат не определён')+' · пропущено');continue
  }
  if(hint.bytes&&!['HLS','DASH'].includes(kind)){
   const existing=s.items.find(x=>x.url===url)
   if(existing)existing.Bytes=hint.bytes
  }
  const reason=kind+(hint.fromCache?' · кеш браузера':'')+(hint.history?' · ранее загружено':'')+(hint.status?' · HTTP '+hint.status:'')
  if(hint.playing)s.priority=url
  if(s.seen.has(url)||(prefs.group&&s.children.has(url))){
   note(s,url,reason+' · повтор или дочерний поток');continue
  }
  if(s.items.length>=limit){
   if(!hint.playing||!prefs.priority){note(s,url,'Лимит списка');continue}
   s.seen.delete(s.items.pop().url)
  }
  if(s.seen.size>=MAX_REQUESTS&&!hint.playing){note(s,url,'Лимит запросов');continue}
  s.seen.add(url)
  if(kind==='HLS'||kind==='DASH')s.queue.push({url,kind,PlayerOrigin})
  else s.items.push({url,Direct:kind,Bytes:hint.bytes,Formats:[],Title:u.pathname.split('/').pop()?.slice(0,90)||kind})
  note(s,url,reason+' · найдено')
 }
 pump()
 refreshBadge(id,s)
}
function detectHeaders(e){
 if(e.tabId<0||!watches.has(e.tabId)||e.method&&e.method!=='GET')return
 if(e.initiator?.startsWith('https://')&&blocked(e.initiator)){note(watches.get(e.tabId),e.initiator,'Плеер исключён');return}
 const contentType=e.responseHeaders?.find(h=>h.name.toLowerCase()==='content-type')?.value||''
 const header=name=>e.responseHeaders?.find(h=>h.name.toLowerCase()===name)?.value
 const bytes=Number(e.statusCode===206?header('content-range')?.split('/')[1]:header('content-length'))||0
 if(vqKind(e.url,contentType)||e.type==='media')
  submitHints(e.tabId,[{name:e.url,contentType,bytes,fromCache:e.fromCache,status:e.statusCode}],e.initiator)
}
let permissionRevision=0
async function syncHeaders(){
 const revision=++permissionRevision
 const event=chrome.webRequest.onHeadersReceived
 if(event.hasListener(detectHeaders))event.removeListener(detectHeaders)
 const {origins=[]}=await chrome.permissions.getAll()
 if(revision!==permissionRevision)return
 const urls=origins.includes('https://*/*')?['https://*/*']:origins.filter(pattern=>/^https:\/\/[^*/]+\/\*$/.test(pattern))
 if(urls.length)event.addListener(detectHeaders,{urls},['responseHeaders'])
}
chrome.permissions.onAdded.addListener(syncHeaders)
chrome.permissions.onRemoved.addListener(syncHeaders)
syncHeaders()
async function navigate(e){
 await initWatches
 if(e.frameId!==0){
  const s=watches.get(e.tabId)
  if(!s||!e.url.startsWith('https://')||blocked(s.origin)||blocked(e.url))return
  if(!await chrome.permissions.contains({origins:[new URL(e.url).origin+'/*']})){
   note(s,e.url,'Нет доступа к фрейму')
   return
  }
  if(watches.get(e.tabId)!==s)return
  const target={tabId:e.tabId,frameIds:[e.frameId]}
  await chrome.scripting.executeScript({target,files:['kind.js','observe.js']}).catch(()=>note(s,e.url,'Фрейм недоступен'))
  return
 }
 const origin=new URL(e.url).origin
 if(watches.has(e.tabId))forget(e.tabId)
 if(!origin.startsWith('https://'))return
 const {autoSites=[]}=await chrome.storage.local.get('autoSites')
 if(autoSites.includes(origin)&&await chrome.permissions.contains({origins:[origin+'/*']}))
  await startWatch(e.tabId,e.url,true)
}
chrome.webNavigation.onCommitted.addListener(navigate)
chrome.webNavigation.onHistoryStateUpdated.addListener(navigate)
chrome.tabs.onRemoved.addListener(async id=>{await initWatches;if(watches.has(id))forget(id)})
chrome.permissions.onRemoved.addListener(async ()=>{
 await initWatches
 for(const [id,s] of watches)if(s.auto&&!await chrome.permissions.contains({origins:[s.origin+'/*']}))forget(id)
})
async function streamCommand(req){
 await initWatches
 const id=req.tabId
 if(!Number.isInteger(id))throw Error('Нет вкладки')
 const s=watches.get(id)
 switch(req.Action){
 case 'streams.configure':{
  await syncHeaders()
  const next=vqPreferences(req.settings)
  await chrome.storage.local.set({detection:next})
  applySettings(next)
  return {}
 }
 case 'streams.list':
  return {settings:prefs,items:withPreview(s),enabled:!!s,auto:!!s?.auto,log:s?.log||[],checking:!!(s?.pending||(s?.queue.length&&s.items.length<limit)),
          limit,full:s?.items.length>=limit,error:s?.error||''}
 case 'streams.stop':forget(id);return {}
 case 'streams.clear':
 case 'streams.start':
 case 'streams.auto':{
  const tab=await chrome.tabs.get(id)
  const origin=new URL(tab.url).origin
  let auto=s?.auto||false
  if(req.Action==='streams.auto'){
   auto=!!req.enabled
   // The popup requests the specific origin during the user gesture.
   if(auto&&!await chrome.permissions.contains({origins:[origin+'/*']}))throw Error('Нет разрешения на сайт')
   const {autoSites=[]}=await chrome.storage.local.get('autoSites')
   const sites=new Set(autoSites)
   if(auto)sites.add(origin);else sites.delete(origin)
   await chrome.storage.local.set({autoSites:[...sites]})
   if(!auto){
    for(const [other,watch] of watches)if(watch.origin===origin&&watch.auto){
     if(other===id){watch.auto=false;refreshBadge(id,watch)}
     else forget(other)
    }
    return {}
   }
  }
  if(req.Action==='streams.auto'&&s){
   s.auto=auto
   refreshBadge(id,s)
  }else await startWatch(id,tab.url,auto,req.Action==='streams.clear')
  return {}
 }
 default:throw Error('Неизвестная команда')
 }
}
