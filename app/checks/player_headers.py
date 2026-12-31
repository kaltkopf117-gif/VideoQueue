from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory
import host,hls
origin='https://play.md'
headers={'Origin':origin,'Referer':origin+'/'}
assert hls.player_headers(origin)==headers
for invalid in [None,{},'http://play.md','https://user@play.md','https://localhost','https://127.0.0.1',origin+'?token=private',origin+'/path',origin+'\r\nCookie: private']:
    assert hls.player_headers(invalid)=={}
master=b'''#EXTM3U
#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="sound",NAME="Main",DEFAULT=YES,URI="audio.m3u8"
#EXT-X-STREAM-INF:BANDWIDTH=123456,RESOLUTION=1280x720,AUDIO="sound"
video.m3u8'''
seen=set()
def read(url,*args,**kwargs):
    assert kwargs['request_headers']==headers
    name=url.split('/')[-1]
    seen.add(name)
    if name=='master.m3u8':return url,master
    if name.endswith('.m3u8'):return url,b'#EXTM3U\n#EXTINF:5,\n'+name.encode()+b'.ts\n#EXT-X-ENDLIST'
    return url,b'data'
with TemporaryDirectory() as d,patch.object(hls,'read',read),patch.object(host,'send') as send:
    url='https://cdn.example/master.m3u8'
    host.inspect_stream(dict(Action='inspectHLS',URL=url,PlayerOrigin=origin))
    assert send.call_args.args[1]['Formats']==[720]
    host.config=Path(d)/'folder'
    host.state['Missing']=[]
    with host.lock:
        assert not host.handle(dict(Action='add',IDs=['hls:'+url],PlayerOrigin=origin,Mode='mp4',Height=720,Folder=d))
    seen.clear()
    hls.prepare(host.state['Jobs'][-1],Path(d))
    assert seen=={'master.m3u8','video.m3u8','audio.m3u8','video.m3u8.ts','audio.m3u8.ts'}
print('Origin validation and HLS inspection, queue, audio/video OK')
