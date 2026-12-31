"""Exercise the real Chromium Resource Timing buffer and a cached HTTPS response."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import ssl, subprocess
from playwright.sync_api import sync_playwright

requests=[]
class Server(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    def handle(self):
        try: super().handle()
        except (BrokenPipeError,ConnectionResetError): pass
    def log_message(self,*args): pass
    def do_GET(self):
        requests.append(self.path)
        self.send_response(200)
        self.send_header('Content-Length','2')
        self.send_header('Cache-Control','max-age=3600')
        self.send_header('Content-Type','text/html' if self.path=='/' else 'application/octet-stream')
        self.end_headers()
        self.wfile.write(b'OK')

with TemporaryDirectory() as tmp, sync_playwright() as pw:
    key,cert=[str(Path(tmp)/f) for f in ('key.pem','cert.pem')]
    subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-subj','/CN=localhost',
                    '-days','1','-keyout',key,'-out',cert],stderr=subprocess.DEVNULL,check=True)
    server=ThreadingHTTPServer(('127.0.0.1',0),Server)
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(cert,key)
    server.socket=ctx.wrap_socket(server.socket,server_side=True)
    Thread(target=server.serve_forever,daemon=True).start()
    import base64,hashlib
    pub=subprocess.check_output(['openssl','x509','-in',cert,'-pubkey','-noout'])
    der=subprocess.check_output(['openssl','pkey','-pubin','-outform','DER'],input=pub)
    pin=base64.b64encode(hashlib.sha256(der).digest()).decode()
    b=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox','--ignore-certificate-errors-spki-list='+pin])
    p=b.new_page()
    p.goto('https://127.0.0.1:%d/'%server.server_port)
    p.evaluate("""async()=>{
      window.msg=[];chrome.runtime={sendMessage:async m=>msg.push(m)}
      window.get=async path=>(await fetch(path)).text()
      await get('/master.mpd');await new Promise(r=>setTimeout(r,120))
      performance.clearResourceTimings()
      await get('/master.mpd');await new Promise(r=>setTimeout(r,120))
      await Promise.all(Array.from({length:190},(_,i)=>get('/'+i+'.m4s')))
      await get('/live.m3u8')
    }""")
    assert requests.count('/master.mpd')==1,requests[:5]
    assert p.evaluate("performance.getEntriesByType('resource').some(x=>x.name.endsWith('.mpd')&&x.transferSize===0)")
    def scan(): p.add_script_tag(path='extension/observe.js')
    def names(): return p.evaluate("msg.flatMap(m=>m.urls||[]).map(x=>new URL(x.name).pathname)")
    p.add_script_tag(path='extension/kind.js')
    scan()
    assert names()==['/live.m3u8','/master.mpd'],names()
    p.evaluate("performance.clearResourceTimings();msg=[]")
    scan()
    assert sorted(names())==['/live.m3u8','/master.mpd']
    p.evaluate("msg=[];window.__vqFresh=true")
    scan()
    p.wait_for_timeout(200)
    assert names()==[]
    p.evaluate("get('/new.mpd')")
    p.wait_for_function("msg.some(m=>m.urls?.length)",timeout=2500)
    assert names()==['/new.mpd']
    p.evaluate("""performance.clearResourceTimings();msg=[]
      document.head.insertAdjacentHTML('beforeend','<link rel="preload" as="fetch" href="/manifest" type="application/dash+xml">')""")
    scan()
    assert '/manifest' in names()
    b.close()
    server.shutdown()
    print('OK HTTPS cache, late HLS/DASH, 190 fragments, buffer eviction, clear, live observer, preload')
