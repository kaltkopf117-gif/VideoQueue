const assert=require('assert'),fs=require('fs')
require('../extension/kind.js')
for(const n of ['360p_init','720p_init','audio_init','init','init-1'])
 assert.equal(vqKind('https://i.simpalsmedia.com/video/'+n+'.mp4?v=1','video/mp4'),'Сегмент')
assert.equal(vqKind('https://example.org/film.mp4'),'MP4')
const ports=[]
global.chrome={runtime:{id:'test',connectNative(){
 const p={out:[],onMessage:{addListener:f=>p.receive=f},onDisconnect:{addListener:f=>p.drop=f},postMessage:x=>p.out.push(x)}
 ports.push(p)
 return p
},onMessage:{addListener(){}}}}
global.importScripts=()=>{}
eval(fs.readFileSync('extension/worker.js','utf8'))
const result=[]
for(const Action of ['state','inspectDASH','add'])nativeCall({Action},x=>result.push(x))
ports[0].drop()
assert.equal(result.length,1)
setTimeout(()=>{
 assert.deepEqual(ports[1].out.map(r=>r.Action),['state','inspectDASH'])
 ports[1].receive({n:ports[1].out[0].n,result:'ok'})
 ports[1].drop()
 assert.equal(result[1],'ok')
 assert.equal(result.length,3)
 console.log('Init filters and bounded reconnect OK')
},950)
