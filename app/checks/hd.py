import host,hls,platform_clip,tempfile,subprocess as sp
from pathlib import Path
from unittest.mock import patch
with tempfile.TemporaryDirectory() as td:
 d=Path(td)
 sp.check_call(['ffmpeg','-v','error','-f','lavfi','-i','color=s=1920x1080:r=30:d=75','-f','lavfi','-i','anullsrc=r=48000:d=75','-c:v','libx264','-preset','ultrafast','-threads','3','-g','180','-sc_threshold','0','-c:a','aac','-f','hls','-hls_flags','split_by_time','-hls_time','2','-hls_list_size','0','test.m3u8'],cwd=d)
 f=dict(url='https://cdn.example/test.m3u8',protocol='m3u8_native',height=1080)
 for a in [30]:
    used=[]
    def read(url,*args):
        path=d/url.split('/')[-1];used.append(path.name)
        return url,path.read_bytes()
    with patch.object(hls,'read',read):
        j=dict(Mode='mp4',Clip=[a,a+30],Duration=75,Status='run',Height=1080)
        try:
            out,_=platform_clip.create(j,{},[f],[f],d,host.size,host.run,host.opts)
            print(a,used,host.tracks(out))
            print(sp.check_output(['ffprobe','-v','error','-select_streams','v','-show_entries','stream=duration,nb_frames','-of','csv=p=0',str(out)]))
        except Exception:raise
