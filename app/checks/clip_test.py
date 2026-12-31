import host,hls,platform_clip,subprocess as sp,sys,tempfile,json,threading,http.server as http
from functools import partial
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit
class Server(http.SimpleHTTPRequestHandler):
 def log_message(self,*a):pass
with tempfile.TemporaryDirectory() as d:
 root=Path(d)
 sp.check_call(['ffmpeg','-loglevel','error','-f','lavfi','-i','testsrc2=size=320x180:rate=30:duration=20','-f','lavfi','-i','anullsrc=r=48000:d=20','-map','0:v','-map','1:a','-c:v','libx264','-preset','veryfast','-g','60','-sc_threshold','0','-c:a','aac','-seg_duration','2','-hls_playlist','1','-f','dash','test.mpd'],cwd=d)
 server=http.ThreadingHTTPServer(('127.0.0.1',0),partial(Server,directory=d))
 threading.Thread(target=server.serve_forever,daemon=True).start()
 base='http://127.0.0.1:%d/'%server.server_port
 host.state['Missing']=[]
 host.config=root/'folder.txt'
 used=[]
 def read(link,*args,**kwargs):
    path=root/urlsplit(link).path[1:]
    used.append(path.name)
    return link,path.read_bytes()
 for name in ['master.m3u8','test.mpd']:
    data=json.loads(sp.check_output([sys.executable,'-m','yt_dlp','--ignore-config','--proxy','','-J','--skip-download',base+name]).decode().replace(base,'https://test.example/'))
    data['duration']=20
    print([(f['protocol'],f.get('acodec'),f.get('vcodec'),str(f.get('fragments',[])[:2])[:145]) for f in data['formats']])
    with patch.object(hls,'read',read),patch.object(host,'scan',return_value=('YouTube',[(host.summary(data,1),data)])),patch.object(host,'fetch',side_effect=AssertionError('full download')):
        for mode in ['mp4','silent','mp3','aac']:
            used.clear()
            with host.lock:
                assert not host.handle(dict(Action='addClip',IDs=['https://youtu.be/95O9qY9x3hw'],Indices=[1],Folder=d,Clip=[9,13],Mode=mode,Height=0))
            j=host.state['Jobs'][-1];j['Status']='run'
            host.download(j)
            print(name,mode,len(used),j.get('AverageFPS'),j.get('HasAudio'))
            assert sum(x.startswith('chunk-') for x in used)<=7
            if mode in ('mp4','silent'):assert j['HasAudio']==(mode=='mp4') and j['AverageFPS']==30
        used.clear()
        j['Clip']=[0,19]
        j['Mode']='silent'
        try:host.download(j)
        except ValueError:pass
        else:raise AssertionError()
        assert not any(x.endswith('.m4s') for x in used)
 server.shutdown()
