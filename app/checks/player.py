from playwright.sync_api import sync_playwright
import subprocess,tempfile,pathlib
with tempfile.TemporaryDirectory() as d,sync_playwright() as pw:
 file=pathlib.Path(d)/'clip.webm'
 subprocess.check_call(['ffmpeg','-v','error','-f','lavfi','-i','testsrc2=s=128x96:r=25:d=2','-c:v','libvpx',str(file)])
 b=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
 p=b.new_page()
 p.route('https://cdn.example/**',lambda r:r.fulfill(body=file.read_bytes(),content_type='video/webm'))
 p.set_content('<video muted loop><source src="https://cdn.example/clip" type="video/webm"></video>')
 p.evaluate("window.msg=[];chrome.runtime={sendMessage:async m=>msg.push(m)}")
 for n in ('kind','observe'):p.add_script_tag(path='extension/'+n+'.js')
 p.evaluate("document.querySelector('video').play()")
 p.wait_for_function("msg.some(m=>m.urls?.some(u=>u.playing&&vqKind(u.name,u.contentType)==='WebM'))",timeout=3500)
 p.wait_for_function("msg.some(m=>m.info?.some(i=>i.playing&&i.height===96))",timeout=3500)
 p.evaluate("""document.body.insertAdjacentHTML('beforeend','<video preload="none" src="https://cdn.example/sample.mov"></video>')""")
 p.wait_for_function("msg.some(m=>m.urls?.some(u=>u.name.endsWith('.mov')))",timeout=3500)
 print('Chromium playback, typed source, dynamic video OK')
 b.close()
