from playwright.sync_api import sync_playwright
from pathlib import Path
from tempfile import TemporaryDirectory
import host,hls
master=b'''#EXTM3U
#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="a",NAME="English",DEFAULT=YES,URI="en.m3u8"
#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="a",NAME="Italian",URI="it.m3u8"
#EXT-X-STREAM-INF:BANDWIDTH=2300000,RESOLUTION=1280x720,FRAME-RATE=30,AUDIO="a"
video.m3u8'''
mpd=b'''<MPD type="static" mediaPresentationDuration="PT37S"><Period>
<AdaptationSet contentType="video" frameRate="30"><Representation id="1" height="360" width="640" mimeType="video/mp4" codecs="avc1.64001e"/></AdaptationSet>
<AdaptationSet contentType="audio" lang="en"><Representation id="2" mimeType="audio/mp4" codecs="mp4a.40.2"/></AdaptationSet></Period></MPD>'''
def read(url,*a,**kw):
    if 'video.m3u8' in url:return url,b'#EXTM3U\n#EXTINF:37,\n1.ts\n#EXT-X-ENDLIST'
    return url,mpd if '.mpd' in url else master
hls.read=read
original=host.scan
def scan(key):
    if key.startswith('https://youtu.be/'):
        return 'YouTube',[(dict(Index=1,Title='Demo',Thumbnail='',Video=True,Audio=True,Duration=45,Formats=[720]),{})]
    return original(key)
host.scan=scan
def call(msg):
    with host.lock:return host.handle(msg)
with TemporaryDirectory() as tmp,sync_playwright() as w:
    host.state.update(Missing=[],Folder=tmp)
    host.config=Path(tmp)/'settings'
    b=w.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
    p=b.new_page()
    p.expose_function('bridge',call)
    p.add_init_script("chrome.runtime={sendMessage:window.bridge}")
    p.route('http://localhost:8981/**',lambda r:r.fulfill(path=Path('extension',r.request.url.split('/',3)[3])))
    p.goto('http://localhost:8981/VideoQueue.html')
    p.fill('#urls','https://a.example/master.m3u8?token=TEST\nhttps://b.example/master.mpd\nhttps://youtu.be/95O9qY9x3hw')
    p.click('#streamOpen')
    p.fill('#streamURL','https://c.example/play?id=42')
    p.click('#streamForm .primary')
    assert 'Укажите тип' in p.inner_text('#streamError')
    p.select_option('#streamType','hls')
    p.click('#streamForm .primary')
    p.wait_for_function('document.querySelectorAll("#cards article").length===4',timeout=9500)
    cards=p.locator('#cards article')
    assert '30 кадр/с' in cards.first.inner_text() and '00:37' in cards.first.inner_text()
    cards.first.locator('select').last.select_option('Italian')
    cards.nth(1).locator('select').first.select_option('aac')
    cards.nth(1).locator('select').nth(1).select_option('320')
    p.click('#add')
    p.wait_for_function("document.querySelector('#urls').value===''")
    jobs=host.state['Jobs']
    assert [j['Platform'] for j in jobs]==['HLS','DASH','YouTube','HLS']
    assert jobs[0]['Language']=='Italian' and jobs[0]['URL'].endswith('?token=TEST')
    assert jobs[1]['Mode']=='aac' and jobs[1]['Bitrate']==320
    assert jobs[-1]['URL']=='https://c.example/play?id=42'
    b.close()
    print('Mixed queue, opaque link, direct manifests, language, rate OK')
