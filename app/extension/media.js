// Shared by the main window and the toolbar popup.
const rates=[96,128,160,192,224,256,320]
const rateLabel=k=>k+' кбит/с'
const quality=n=>({4320:'8K · 4320p',2160:'4K · 2160p',1440:'2K · 1440p'})[n]||(n?n+'p':'Максимум')
const audio=m=>m==='mp3'||m==='aac'
function options(el,values,pref){
 el.replaceChildren()
 for(const [k,v] of values)el.add(new Option(v,k))
 el.value=String(pref)
 if(el.selectedIndex<0)el.selectedIndex=0
}
function dimensions(c,n,orientation=false){
 const [w,h]=c.Sizes?.[n]||[c.WidthHint,c.HeightHint]
 if(!(w>0&&h>0))return ''
 return w+'×'+h+(orientation?' · '+(w===h?'Квадратное':w>h?'Горизонтальное':'Вертикальное'):'')
}
function duration(seconds){
 const n=Math.floor(seconds||0)
 if(!n)return ''
 const pad=x=>String(x).padStart(2,'0')
 return (n>=3600?Math.floor(n/3600)+':':'')+pad(Math.floor(n/60)%60)+':'+pad(n%60)
}
function languages(el,c){
 const height=audio(c.Mode)||!c.Height?c.Formats[0]||0:c.Height
 const group=c.Groups?.[height]
 const tracks=(c.Languages||[]).filter(t=>t.Group===group && c.Mode!=='silent')
 let choices=tracks.map(t=>[t.Name,t.Name+(t.Language&&!t.Name.toLowerCase().includes(t.Language.toLowerCase())?' · '+t.Language:'')])
 if(!choices.length)choices=[['',c.Mode==='silent'?'Без звука':'Авто']]
 const pref=tracks.find(t=>t.Name===c.Language)||tracks.find(t=>t.Default)||tracks[0]
 options(el,choices,pref?.Name||'')
 el.disabled=!tracks.length
 c.Language=el.value
 el.title=el.selectedOptions[0].text
 el.onchange=()=>{c.Language=el.value;el.title=el.selectedOptions[0].text}
}
