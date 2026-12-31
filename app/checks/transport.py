from unittest.mock import patch
import hls,platform_clip,socket,ssl,http.client
from pathlib import Path
from tempfile import TemporaryDirectory
url='https://cdn.example/movie.m3u8?token=PRIVATE'
headers={'User-Agent':'Test agent','Cookie':'PRIVATE','Authorization':'PRIVATE','Referer':'https://ok.ru/video/1?token=PRIVATE'}
f=dict(protocol='m3u8_native',url=url,http_headers=headers)
manifest='#EXTM3U\n'+''.join(f'#EXTINF:10,\n{i}.ts\n' for i in range(22))+'#EXT-X-ENDLIST'
for exc,tag in [(socket.gaierror(),'DNS'),(ssl.SSLCertVerificationError(),'TLS'),(TimeoutError(),'время'),(OSError('Tunnel connection failed: 403 Forbidden'),'403')]:
 with patch.object(hls,'transfer',side_effect=exc):
    try:platform_clip.plan(f,[60,90])
    except ValueError as e:
        assert tag in str(e) and 'PRIVATE' not in str(e) and 'плейлист' in str(e),str(e)
    else:raise AssertionError()
calls=[]
def request(link,limit,span,receiver,offset,request_headers):
 assert request_headers=={'User-Agent':'Test agent','Referer':'https://ok.ru/'}
 calls.append(link)
 if len(calls)==1:raise http.client.RemoteDisconnected()
 return link,manifest.encode() if link==url else b'part'
with patch.object(hls,'transfer',request),TemporaryDirectory() as tmp:
 p=platform_clip.plan(f,[60,90])
 hls.retrieve(p,Path(tmp)/'parts',dict(Status='run'),0,94)
 assert len(calls)==7
print('HTTPS diagnostics, redaction, retry and header propagation OK')
