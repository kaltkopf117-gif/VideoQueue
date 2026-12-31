from playwright.sync_api import sync_playwright
from pathlib import Path
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
 p=b.new_page(viewport={'width':480,'height':600},device_scale_factor=2)
 p.set_default_timeout(3500)
 errors=[]
 p.on('pageerror',lambda e:errors.append(str(e)))
 p.route('http://localhost:8981/**',lambda r:r.fulfill(path=Path('extension',r.request.url.split('/',3)[3])))
 p.route('https://test.invalid/**',lambda r:r.fulfill(path=next(Path('/usr/share/backgrounds').rglob('xfce-'+r.request.url.split('/',3)[3]))))
 p.add_init_script("""window.testData={enabled:false,auto:false,full:false,items:[],limit:30}
 window.mockRows=['Основы композиции','Цвет и свет в кадре'].map((Title,i)=>({
 PlayerOrigin:'https://play.md',url:'https://media.example.org/'+i+'/master.m3u8',Title,Duration:i?603:842,Thumbnail:'https://test.invalid/'+(i?'shapes.svg':'blue.jpg'),
 Formats:[1080,720,360],Estimates:{1080:521000000,720:265000000},
 Languages:[{Name:'Русский',Language:'ru',Group:'a',Default:true},{Name:'English',Language:'en',Group:'a'},{Name:'English',Language:'en',Group:'b'}],
 Groups:{1080:'a',720:'b',360:'a'}}))
 window.chrome.tabs={query:async()=>[{url:'https://example.org/lessons',id:2}]}
 window.chrome.permissions={contains:async()=>false,request:async r=>{window.perm=r;return true},remove:async()=>true}
 window.chrome.runtime={sendMessage:async r=>{
 if(r.Action==='previewFile')return {FPS:29.97,HasAudio:false,Bytes:2000000,HeightHint:720,WidthHint:1280}
 if(r.Action==='state')return JSON.stringify({Folder:'D:/Видео/Загрузки',Jobs:[]})
 if(r.Action==='add'){window.lastAdd=r;return ''}
 if(r.Action==='streams.configure'){testData.settings=r.settings;testData.limit=r.settings.limit;return {}}
 if(r.Action==='streams.auto')testData.auto=r.enabled
 if(r.Action==='streams.list')return structuredClone(testData)
 if(r.Action==='streams.start')testData.enabled=true
 if(r.Action==='streams.clear')testData.items=[]
 return {}
 }}""")
 p.goto('http://localhost:8981/popup.html')
 p.wait_for_selector('[data-state=wait]')
 def shot(name):
    p.evaluate('document.activeElement.blur()')
    p.mouse.move(0,0)
    p.locator('body').screenshot(path='/tmp/VideoQueue-224-'+name+'.png')
 shot('Wait')
 p.click('#auto')
 assert p.evaluate("perm.origins[0]")== 'https://example.org/*'
 p.evaluate('testData.checking=true')
 p.wait_for_selector('[data-state=scan]')
 p.evaluate('testData.checking=false;testData.items=mockRows')
 p.wait_for_selector('[data-state=ready]')
 p.wait_for_function("[...document.querySelectorAll('.card img')].filter(i=>i.naturalWidth).length===2")
 print(p.evaluate("[document.body.scrollHeight,document.body.scrollWidth,document.getElementById('list').clientHeight]"))
 shot('Streams')
 p.evaluate("chrome.scripting={executeScript:async()=>[{result:[{src:mockRows[0].url,time:95.7,d:842}]}]}")
 p.click('#clipButton')
 p.click('.takeTime >> nth=0')
 assert p.input_value('.clipFields input >> nth=0')=='00:01:35'
 p.locator('.clipFields input').last.fill('01:00')
 assert p.locator('.clipFoot button').last.is_disabled()
 p.locator('.clipFields input').last.fill('03:25')
 assert p.inner_text('.length').endswith('00:01:50')
 p.locator('.timeline input').last.press('ArrowRight')
 assert p.inner_text('.length').endswith('00:01:51')
 p.mouse.move(1,1)
 p.evaluate('document.activeElement.blur()')
 p.screenshot(path='/tmp/vq230.png')
 p.locator('.clipFoot button').last.click()
 assert p.locator('#add').is_disabled()
 p.click('#clipButton')
 p.locator('.clipFoot button').first.click()
 assert p.locator('#add').is_enabled()
 p.select_option('#quality','720')
 assert p.input_value('#lang')=='English'
 p.select_option('#quality','1080');p.select_option('#lang','Русский')
 p.click('#add')
 assert p.evaluate("lastAdd.PlayerOrigin==='https://play.md' && lastAdd.Language==='Русский' && lastAdd.Height===1080 && lastAdd.IDs[0].startsWith('hls:https:')")
 p.locator('.card').nth(1).click()
 p.select_option('#mode','aac');p.select_option('#quality','320')
 p.select_option('#lang','English')
 p.evaluate("document.documentElement.classList.add('dark')")
 shot('Audio')
 p.click('#add')
 assert p.evaluate("lastAdd.Language==='English' && lastAdd.Bitrate===320 && lastAdd.Mode==='aac'")
 p.select_option('#mode','silent')
 assert p.locator('#langField').is_hidden()
 p.evaluate('testData.full=true;testData.items=Array.from({length:30},(_,i)=>({...mockRows[0],url:"https://test.invalid/"+i}))')
 p.wait_for_selector('[data-state=limit]')
 assert p.inner_text('#count')=='30 / 30'
 for height,count in [(900,3),(600,2)]:
    p.evaluate("h=>{Object.defineProperty(screen,'availHeight',{value:h,configurable:true});revision='';display(structuredClone(testData))}",height)
    result=p.evaluate("""()=>{const box=$('list').getBoundingClientRect();return [Array.from($('list').children).filter(x=>x.getBoundingClientRect().bottom<=box.bottom).length,document.body.scrollHeight,$('add').getBoundingClientRect().bottom]}""")
    print(height,result)
    assert result[0]==count and result[1]<=600 and result[2]<=600
    shot('List'+str(count))
 p.evaluate('''testData.full=false;testData.items=Array.from({length:19},(_,i)=>({...mockRows[i%2],Title:['Основы композиции','Цвет и свет в кадре','Глубина резкости'][i%3],Rates:{1080:25},Playing:i===0,url:'https://media.example.org/'+i}));Object.defineProperty(screen,'availHeight',{value:900,configurable:true});display(structuredClone(testData))''')
 p.wait_for_selector('[data-state=ready]')
 shot('Example')
 p.click('#clear')
 p.evaluate("testData.full=false;testData.error='Недоступно'")
 p.wait_for_selector('[data-state=error]')
 assert p.locator('#settings').is_hidden()
 p.evaluate("""testData.error="";testData.log=["cdn.example · HTTP 206"];testData.items=[{url:"https://cdn.example/a.mp4",Title:"Preview",Direct:"MP4",Formats:[],Playing:true},mockRows[0]]""")
 p.wait_for_selector("#preview",state="visible")
 p.click('#preview')
 p.wait_for_selector('#facts:has-text("29.97 FPS")')
 assert 'Без звука' in p.inner_text('#facts')
 p.click('#close')
 assert p.locator("#settings").is_visible()
 p.select_option("#mode","mp4")
 assert p.locator("#quality").is_disabled()
 p.click("#add")
 assert p.evaluate("lastAdd.IDs[0] === 'direct:https://cdn.example/a.mp4'")
 p.select_option("#mode","mp3")
 p.select_option("#quality","320")
 p.click("#add")
 assert p.evaluate("lastAdd.Mode === 'mp3' && lastAdd.Bitrate===320")
 p.click("#configure")
 shot("Defaults")
 assert p.locator(".help").count()==10
 for i in range(10):
    p.locator(".help").nth(i).hover()
    assert p.locator("#tip").is_visible()
    assert p.evaluate("(()=>{const b=document.querySelector('#tip').getBoundingClientRect();return b.top>=0 && b.bottom<=innerHeight && b.left>=0 && b.right<=innerWidth})()")
    if i==5:p.locator("body").screenshot(path="/tmp/vq224tip.png")
 p.locator(".help").last.focus()
 p.keyboard.press("Escape")
 assert p.locator("#tip").is_hidden() and p.locator("#config").is_visible()
 assert not p.is_checked("#extended")
 p.evaluate("window.grant=chrome.permissions.request; chrome.permissions.request=async()=>false")
 p.click("#extended")
 p.click("#save")
 assert not p.is_checked('#extended') and 'Доступ не предоставлен' in p.inner_text('#invalid')
 p.evaluate("chrome.permissions.request=window.grant;chrome.permissions.remove=async r=>{window.revoked=r;return true}")
 p.click("#extended")
 p.click("#diagnostics")
 p.fill('#minSeconds','8')
 p.fill("#minimum","250")
 p.fill("#blocked","media.example.net")
 shot("Settings")
 p.click("#save")
 p.wait_for_selector("#config",state="hidden")
 assert p.evaluate("testData.settings.minimum===250 && testData.settings.minSeconds===8")
 assert p.evaluate("perm.origins[0]")== "https://*/*"
 p.click("#diag summary")
 assert "206" in p.inner_text("#log")
 p.evaluate("""window.originalRows=structuredClone(testData.items)
 testData.items[1].url+='?token=SECRET'
 testData.items[1].Title='SECRET'
 testData.error='https://hidden.example/path?token=SECRET'
 Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText:async text=>window.savedReport=text}})""")
 p.click('#reportOpen')
 report=p.input_value('#reportText')
 assert all(x in report for x in ['play.md','media.example.org','1080p','206','VideoQueue 2.4.6'])
 assert not any(x in report for x in ['SECRET','https://','D:/','master.m3u8'])
 p.click('#reportCopy')
 assert p.evaluate('window.savedReport')==report
 p.click('#reportClose')
 p.evaluate("testData.items=originalRows;testData.error='';display(structuredClone(testData))")
 print('Diagnostic report and clipboard privacy OK')
 p.locator(".card").nth(1).click()
 assert p.locator("#settings").is_visible()
 p.click("#configure")
 assert p.input_value("#minimum")=="250"
 p.click("#defaults")
 assert p.input_value("#minimum")=="500" and p.input_value("#minSeconds")=="0"
 p.select_option('#previewMode','none')
 p.click('#save')
 p.wait_for_selector('#diag',state='hidden')
 assert p.evaluate('revoked.origins[0]')=='https://*/*'
 assert p.locator('.card img').count()==0
 p.click('#configure')
 p.select_option('#previewMode','video')
 p.click('#save')
 p.locator('.card').first.click()
 p.route('https://cdn.example/**',lambda r:r.abort())
 p.click('#preview')
 assert p.locator('#player').get_attribute('src')=='https://cdn.example/a.mp4'
 p.click('#close')
 p.wait_for_function("!document.querySelector('#player').hasAttribute('src')")
 p.evaluate('''testData.items=[{...mockRows[0],Platform:"DASH",url:"https://cdn.example/film.mpd"}]''')
 p.wait_for_selector('.details b:has-text("DASH")')
 p.select_option('#mode','mp4')
 p.select_option('#quality','720')
 p.select_option('#lang','English')
 p.click('#add')
 assert p.evaluate("lastAdd.IDs[0]==='dash:https://cdn.example/film.mpd' && lastAdd.Height===720 && lastAdd.Language==='English'")
 assert not errors,errors
 print('Popup OK')
