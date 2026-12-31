import host,hls,tempfile,subprocess as sp,io,os
from pathlib import Path
from unittest.mock import patch
class Response(io.BytesIO):
    def getheader(self,key,default=None):return self.headers.get(key,default)
class Fake:
    def __init__(self,*a,**kw):pass
    def set_tunnel(self,*a):pass
    def close(self):pass
    def request(self,method,path,headers):
        self.start=int(headers.get('Range','bytes=0-')[6:-1])
    def getresponse(self):
        start=self.start
        chunk=data[start:start+4000] if ranged else data
        r=Response(chunk)
        r.status=206 if ranged else 200
        r.headers={'Content-Length':str(len(chunk)),'Content-Range':f'bytes {start}-{start+len(chunk)-1}/{len(data)}'}
        return r
with tempfile.TemporaryDirectory() as d,patch.object(hls.http.client,'HTTPSConnection',Fake),patch.object(hls,'connect',return_value=None),patch.object(hls,'public_addresses',return_value=[]):
    host.config=Path(d)/'folder.txt'
    host.state['Missing']=[]
    for fmt,codec in [('mp4','libx264'),('webm','libvpx-vp9'),('mov','prores_ks'),('silent','libx264')]:
        ranged=fmt!='mp4'
        src=Path(d)/('sample-'+fmt+'.'+('mp4' if fmt=='silent' else fmt))
        sp.check_call(['ffmpeg','-v','error','-f','lavfi','-i','testsrc2=s=128x96:r=30000/1001:d=1','-f','lavfi','-i','anullsrc=d=1','-c:v',codec,'-threads','1','-c:a','libopus' if fmt=='webm' else 'aac',*(['-an'] if fmt=='silent' else []),str(src)])
        data=src.read_bytes()
        for mode in ['mp4','silent','mp3','aac']:
            with host.lock:
                assert not host.handle(dict(Action='add',IDs=['direct:https://cdn.example/asset?token=test'],Folder=d,Height=0,Title='Тест',Mode=mode,Bitrate=192))
            j=host.state['Jobs'][-1]
            j['Status']='run'
            try:host.download(j)
            except ValueError as e:
                if fmt=='silent' and mode in ('aac','mp3') and 'нет звуковой' in str(e):continue
                raise
            out=Path(j['File'])
            if mode in ('mp4','silent'):
                assert j['HasAudio']==(mode=='mp4' and fmt!='silent')
                assert abs(j['AverageFPS']-29.97)<.01,j
                assert sp.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=nb_frames','-of','csv=p=0',str(out)]).strip()==b'30'
            else:assert host.tracks(out)=={'audio'} and out.suffix=='.'+mode
        print(fmt,'OK')
    assert not list(Path(d).glob('.vq-*'))
