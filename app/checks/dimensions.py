import hls,dash
from unittest.mock import patch
url='https://cdn.example/recording/'
for w,h in ((480,854),(854,480),(640,640)):
    mpd=f'<MPD type="static" mediaPresentationDuration="PT6S"><Period><AdaptationSet contentType="video"><Representation width="{w}" height="{h}" mimeType="video/mp4" codecs="avc1.64001e"/></AdaptationSet></Period></MPD>'.encode()
    master=f'#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=600000,RESOLUTION={w}x{h}\nvariant.m3u8'.encode()
    child=b'#EXTM3U\n#EXTINF:6,\n1.ts\n#EXT-X-ENDLIST'
    with patch.object(hls,'read',side_effect=[(url,mpd),(url,master),(url,child)]):
        for card in [dash.describe(url+'master.mpd'),hls.describe(url+'master.m3u8')]:
            assert card['Sizes']=={str(min(w,h)):[w,h]}
            assert card['Formats']==[min(w,h)]
for responses,stage in [([b'private content'],'Манифест'),([master,b'private content'],'Вариант')]:
    with patch.object(hls,'read',side_effect=[(url,r) for r in responses]):
        try:hls.describe(url+'master.m3u8')
        except ValueError as e:assert stage in str(e) and 'private' not in str(e)
        else:raise AssertionError()
print('HLS/DASH portrait, landscape, square, failed request stage OK')
