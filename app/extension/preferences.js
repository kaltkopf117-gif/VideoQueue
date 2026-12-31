globalThis.vqDefaults={minSeconds:0,minimum:500,limit:30,blocked:[],priority:true,preview:'poster',quality:0,diagnostics:false,group:true}
globalThis.vqPreferences=raw=>{
 const p={...vqDefaults,...raw}
 const domains=Array.isArray(p.blocked)?p.blocked:[]
 p.blocked=[...new Set(domains.map(d=>{
  const name=String(d).trim().toLowerCase().replace(/^\*\./,'').replace(/\.$/,'')
  if(!name||/[\s/:?#@\\]/.test(name))throw Error('Укажите домен без пути и протокола')
  const host=new URL('https://'+name).hostname
  if(!/^[a-z0-9-]+(\.[a-z0-9-]+)*$/.test(host))throw Error('Проверьте домен')
  return host
 }))]
 if(p.blocked.length>100)throw Error('Допускается до 100 доменов')
 if(!Number.isInteger(p.minSeconds)||p.minSeconds<0||p.minSeconds>86400)throw Error('Укажите от 0 до 86400 секунд')
 if(!Number.isInteger(p.minimum)||p.minimum<0||p.minimum>1048576||!Number.isInteger(p.limit)||p.limit<1||p.limit>100)throw Error('Проверьте размер и лимит')
 if(!['none','poster','video'].includes(p.preview)||![0,4320,2160,1440,1080,720,480,360].includes(p.quality))throw Error('Проверьте параметры')
 return p
}
