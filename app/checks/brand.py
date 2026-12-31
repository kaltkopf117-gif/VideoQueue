import json,base64,hashlib
from pathlib import Path
from playwright.sync_api import sync_playwright
m=json.loads(Path('extension/manifest.json').read_text())
h=hashlib.sha256(base64.b64decode(m['key'])).hexdigest()[:32]
assert ''.join(chr(97+int(i,16)) for i in h)==Path('id.txt').read_text().strip()
assert m['icons']==m['action']['default_icon']
for n,path in m['icons'].items():
 data=Path('extension',path).read_bytes()
 assert int.from_bytes(data[16:20],'big')==int(n)==int.from_bytes(data[20:24],'big')
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
 p=b.new_page()
 p.route('http://localhost:8981/**',lambda r:r.fulfill(path=Path('extension',r.request.url.split('/',3)[3])))
 p.add_init_script("""window.chrome.runtime={sendMessage:async r=>r.Action==='state'?JSON.stringify({Folder:'D:/Видео',Jobs:[],Missing:[]}):''}""")
 p.goto('http://localhost:8981/index.html#url=https%3A%2F%2Fyoutu.be%2F95O9qY9x3hw')
 p.wait_for_url('**/VideoQueue.html')
 assert p.input_value('#urls')=='https://youtu.be/95O9qY9x3hw'
 p.fill('#urls','https://youtu.be/95O9qY9x3hw\nhttps://example.org/other.m3u8')
 assert len(p.evaluate('urls()'))==2
 assert p.locator('#batchHelp').is_visible() and p.evaluate('document.querySelector(".brand img").naturalWidth===32')
 p.evaluate("""cache.set(urls()[0],[{URL:urls()[0],Index:1,Platform:"YouTube",Duration:600,Video:true,Audio:true,Formats:[720],Mode:"mp4",Height:720,Title:"Demo",checked:true}]);preview()""")
 p.click(".clipBtn")
 p.click(".clipFoot button:last-child")
 assert p.locator("#add").is_disabled() and p.evaluate("!!clips.get(records[0])")
 p.evaluate("""$('urls').value=urls()[0];records[0].ClipSource=true;ready=true;counter()
 const prev=chrome.runtime.sendMessage
 chrome.runtime.sendMessage=async msg=>{if(msg.Action.startsWith('add')){window.sentClip=msg;return ''}return prev(msg)};void 0""")
 p.click('#add')
 assert p.evaluate("sentClip.Action==='addClip' && sentClip.Clip.join(',')==='0,30'")
 print('ID, icons, migration, batch input OK')
 b.close()
