import host,hls,dash,subprocess as sp,tempfile,json
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit
url='https://example.org/test.mpd'
with tempfile.TemporaryDirectory() as d:
 root=Path(d)
 host.config=root/'folder.txt'
 host.state['Missing']=[]
 def read(link,*args,**kwargs):
    if verify:assert kwargs.get("request_headers")==hls.player_headers("https://play.md")
    return link,(root/urlsplit(link).path[1:]).read_bytes()
 with patch.object(hls,'read',read):
    for timeline in ['1','0']:
        sp.check_call(['ffmpeg','-y','-v','error','-f','lavfi','-i','testsrc2=s=320x180:r=30000/1001:d=3','-f','lavfi','-i','anullsrc=d=3','-map','0:v','-map','0:v','-map','1:a','-map','1:a','-metadata:s:a:0','language=eng','-metadata:s:a:1','language=rus','-c:a','aac','-c:v','libx264','-g','30','-b:v:0','400k','-b:v:1','150k','-s:v:1','160x90','-use_timeline',timeline,'-seg_duration','1','-adaptation_sets','id=0,streams=v id=1,streams=2 id=2,streams=3','-f','dash','test.mpd'],cwd=d)
        verify=False
        site,items=host.scan(url)
        verify=True
        card=items[0][0]
        assert site=='DASH' and card['Formats']==[180,90] and len(card['Languages'])==2,card
        for mode in ('mp4','silent','mp3','aac'):
            with host.lock:
                assert not host.handle(dict(Action='add',PlayerOrigin='https://play.md',IDs=['dash:'+url],Folder=d,Mode=mode,Height=90 if mode=='mp4' else 180,Language=card['Languages'][1]['Name']))
            j=host.state['Jobs'][-1]
            j['Status']='run'
            host.download(j)
            out=j['File']
            assert host.tracks(out)==({'video','audio'} if mode=='mp4' else {'video'} if mode=='silent' else {'audio'})
            if mode in ('mp4','silent'):
                v=json.loads(sp.check_output(['ffprobe','-v','error','-select_streams','v','-show_streams','-of','json',out]))['streams'][0]
                assert v['height']==j['Height'] and v['nb_frames']=='90' and abs(j['AverageFPS']-29.97)<.01,v
        print('DASH timeline',timeline,'OK')
    verify=False
    for bad in ['<MPD type="dynamic"><Period/></MPD>','<MPD><Period><ContentProtection/></Period></MPD>','<!DOCTYPE MPD><MPD/>','<MPD><Period/><Period/></MPD>']:
        (root/'test.mpd').write_text(bad)
        try:dash.describe(url)
        except ValueError:continue
        raise AssertionError(bad)
    print('Rejections OK')
