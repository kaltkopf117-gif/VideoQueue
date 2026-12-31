// Isolated world. Transfer media candidates and player metadata.
(()=>{
 const marker='__vqHLSObserver'
 const previous=globalThis[marker]
 previous?.stop()
 const fresh=!!globalThis.__vqFresh
 delete globalThis.__vqFresh
 let last='',closed=false,timer
 // Isolated per document. Never persist signed URLs to local storage.
 const manifests=new Map(fresh||previous?.page!==location.href?[]:previous.manifests)
 const seen=new Set(),started=new WeakMap()
 const send=payload=>{if(!closed)chrome.runtime.sendMessage(payload).catch(()=>{})}
 function report(entries,skip=false,history=false){
  const urls=[]
  for(const {name,contentType,initiatorType,playing} of entries){
   if(!name||name.length>8192)continue
   const kind=vqKind(name,contentType)
   if(!kind&&initiatorType!=='video'&&!contentType?.startsWith('video/'))continue
   if(kind==='Сегмент'||kind==='Blob'||!name.startsWith('https://'))continue
   const stream=kind==='DASH'||kind==='HLS'
   if(stream&&!skip){
    manifests.delete(name)
    manifests.set(name,{name,contentType})
    if(manifests.size>30)manifests.delete(manifests.keys().next().value)
   }
   const key=kind+name
   if(!playing&&(seen.has(key)||(!stream&&seen.size>=180)))continue
   if(seen.size<210)seen.add(key)
   if(!skip)urls.push({name,contentType,playing,history})
   if(urls.length>=180)break
  }
  if(urls.length)send({Action:'streamHints',urls})
 }
 function media(skip=false){
  const videos=Array.from(document.querySelectorAll('video')).sort((a,b)=>a.paused-b.paused).slice(0,30)
  const sources=[],info=[]
  const image=document.querySelector('meta[property="og:image"]')?.content
  const safePoster=s=>s?.startsWith('https://')&&s.length<2500?s:''
  for(const v of videos){
   const candidates=[{name:v.currentSrc},{name:v.src},...Array.from(v.querySelectorAll('source[src]'),e=>({name:e.src,contentType:e.type}))]
   for(const c of candidates){
    c.initiatorType='video'
    c.playing=!v.paused&&c.name===(v.currentSrc||v.src)
    sources.push(c)
   }
   const match=candidates.find(x=>x.name?.startsWith('https://'))
   info.push({src:match?.name?.split('#')[0]||'',playing:!v.paused&&!v.ended,started:started.get(v)||0,blob:v.currentSrc.startsWith('blob:'),width:v.videoWidth,audible:v.webkitAudioDecodedByteCount>0,height:v.videoHeight,poster:safePoster(v.poster||(videos.length===1?image:'')),duration:Number.isFinite(v.duration)?v.duration:0,
    title:(v.title||v.getAttribute('aria-label')||(videos.length===1?document.title:'')).slice(0,160)})
  }
  // Adobe Dynamic Media exposes an adaptive video set even when the browser
  // chooses its progressive player. Only use a matching public Scene7 asset.
  const sets=document.querySelectorAll('.smart-crop-video[data-asset-url][data-video-url]')
  for(const el of Array.from(sets).slice(0,30)){
   try{
    const u=new URL(el.dataset.videoUrl)
    const asset=el.dataset.assetUrl
    if(u.protocol!=='https:'||!u.hostname.endsWith('.scene7.com')||!u.pathname.startsWith('/is/content/')||
       !asset.endsWith('-AVS')||'/is/content/'+asset!==u.pathname+'-AVS')continue
    const src=u.origin+'/is/content/'+asset+'.m3u8'
    sources.push({name:src})
    const active=el.querySelector('video')
    info.unshift({src,playing:!!active&&!active.paused&&!active.ended,started:started.get(active)||0,poster:safePoster(el.querySelector('video')?.poster),duration:0,
      title:(el.dataset.title||(sets.length===1?document.title:'')).slice(0,160)})
   }catch{}
  }
  const key=JSON.stringify(info)
  if(key!==last){last=key;send({Action:'streamMedia',info:info.slice(0,30)})}
  report(sources,skip)
 }
 function resources(entries,history=false){
  const streams=[],files=[]
  for(const entry of entries){
   const {name,contentType,responseStatus}=entry
   if(!name||responseStatus>=400)continue
   const kind=vqKind(name,contentType)
   if(kind==='DASH'||kind==='HLS')streams.push(entry)
   else if(kind&&kind!=='Сегмент'&&kind!=='Blob')files.push(entry)
  }
  // Long videos may have hundreds of fragments before the next manifest.
  report(history?streams.reverse():streams,false,history)
  report(history?files.reverse():files,false,history)
 }
 function recover(){
  const saved=[...manifests.values()].reverse()
  resources(performance.getEntriesByType('resource'),true)
  report(saved,false,true)
  const preload=[]
  for(const el of document.querySelectorAll('link[rel~="preload"][href]')){
   if(['HLS','DASH'].includes(vqKind(el.href,el.type)))preload.push({name:el.href,contentType:el.type})
  }
  report(preload,false,true)
 }
 const observer=new PerformanceObserver(list=>resources(list.getEntries()))
 const changes=new MutationObserver(records=>{
  if(records.some(r=>r.type==='attributes'||Array.from(r.addedNodes).some(n=>n.nodeType===1&&(n.matches('video,source,.smart-crop-video')||n.querySelector('video,source,.smart-crop-video'))))){
   clearTimeout(timer);timer=setTimeout(update,150)
  }
 })
 function update(event){
  if(event?.type==='play'&&event.target instanceof HTMLVideoElement)started.set(event.target,Date.now())
  media()
 }
 function stop(){
  closed=true;clearTimeout(timer);changes.disconnect();observer.disconnect()
  for(const e of ['durationchange','ended','emptied','loadedmetadata','play','playing','pause','loadeddata','canplaythrough'])document.removeEventListener(e,update,true)
 }
 globalThis[marker]={stop,manifests,page:location.href}
 for(const e of ['durationchange','ended','emptied','loadedmetadata','play','playing','pause','loadeddata','canplaythrough'])document.addEventListener(e,update,true)
 changes.observe(document,{childList:true,subtree:true,attributes:true,attributeFilter:['src','poster','data-asset-url','data-video-url']})
 observer.observe({entryTypes:['resource']})
 media(fresh)
 if(!fresh)recover()
})()
