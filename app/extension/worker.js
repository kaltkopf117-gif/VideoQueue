let reason="",host,serial=0,offline=0
const pending=new Map()
function fail(action){
 const hint=/not found/i.test(reason)?'Запустите install.cmd из распакованной папки.':/forbidden/i.test(reason)?'Сверьте ID расширения с id.txt и проверьте политики Chrome.':'Повторите подключение. Если ошибка останется, проверьте %LOCALAPPDATA%\\VideoQueueChrome\\bridge.log.'
 const error='Chrome не подключился к VideoQueue. '+reason+' · '+hint+' ID '+chrome.runtime.id
 return action==='state'?JSON.stringify({Error:error,Folder:'',Jobs:[]}):action==='choose'?'!':error
}
function disconnected(port,message){
 if(host!==port)return
 host=null
 reason=message||'Native host exited'
 const lost=[...pending.values()]
 pending.clear()
 const transient=!/not found|forbidden|not allowed/i.test(reason)
 offline=Date.now()+(transient?600:5000)
 for(const call of lost){
  // Never repeat an enqueue, cancellation, folder choice or other side effect.
  if(transient&&!call.retried&&['state','inspectHLS','inspectDASH'].includes(call.req.Action)){
   setTimeout(()=>nativeCall(call.req,call.reply,true),750)
  }else call.reply(fail(call.req.Action))
 }
}
function nativeCall(req,reply,retried=false){
 if(Date.now()<offline){reply(fail(req.Action));return}
 try{
  if(!host){
   const port=host=chrome.runtime.connectNative('local.videoqueue')
   port.onMessage.addListener(({n,result})=>{
    if(host!==port)return
    const call=pending.get(n)
    pending.delete(n)
    call?.reply(result)
   })
   port.onDisconnect.addListener(()=>disconnected(port,chrome.runtime.lastError?.message))
  }
  pending.set(++serial,{req,reply,retried})
  host.postMessage({...req,n:serial})
 }catch(e){
  if(host)disconnected(host,e.message)
  else{reason=e.message;reply(fail(req.Action));return}
 }
 return true
}
importScripts('preferences.js','kind.js','streams.js')
async function fromPlayer(sender,req){
 await initWatches
 const id=sender.tab.id,s=watches.get(id)
 if(!s||blocked(s.origin))return
 if(sender.frameId){
  if(!sender.url?.startsWith('https://')||blocked(sender.url))return
  const origin=new URL(sender.url).origin
  if(origin!==s.origin&&!await chrome.permissions.contains({origins:[origin+'/*']}))return
  if(watches.get(id)!==s)return
 }
 if(req.Action==='streamMedia')rememberMedia(id,sender.frameId,req.info)
 else submitHints(id,req.urls,sender.url)
}
chrome.runtime.onMessage.addListener((req,sender,reply)=>{
 if(sender.id!==chrome.runtime.id)return
 if(req.Action==='streamMedia'){
  if(sender.tab)fromPlayer(sender,req)
  return
 }
 if(req.Action==='streamHints'){
  if(sender.tab)fromPlayer(sender,req)
  return
 }
 if(!sender.url?.startsWith(chrome.runtime.getURL('')))return
 if(req.Action.startsWith('streams.')){
  streamCommand(req).then(reply,e=>reply({error:e.message}))
  return true
 }
 return nativeCall(req,reply)
})
