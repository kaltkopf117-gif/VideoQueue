"""Static, unencrypted MPEG-DASH. All network access uses the checked HTTPS transport."""
import math,re
import xml.etree.ElementTree as ET
from fractions import Fraction
from urllib.parse import urljoin,urlsplit
import hls

def duration(value):
    m=re.fullmatch(r'P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:([\d.]+)S)?)?',value)
    return sum(float(v or 0)*k for v,k in zip(m.groups(),(86400,3600,60,1))) if m else 0

def manifest(url,headers=None):
    base,data=hls.read(url,hls.MAX_PLAYLIST,**({'request_headers':headers} if headers else {}))
    if re.search(br'<!\s*(DOCTYPE|ENTITY)',data,re.I) or b'\0' in data:
        raise ValueError('Неподдерживаемый XML.')
    try:root=ET.fromstring(data)
    except ET.ParseError:raise ValueError('Сервер не вернул корректный MPD.') from None
    for node in root.iter():
        node.tag=node.tag.split('}')[-1]
        if node.tag in ('ContentProtection','pssh','Laurl'):
            raise ValueError('Защищённый DASH не поддерживается.')
    periods=root.findall('Period')
    if root.tag!='MPD':raise ValueError('Сервер не вернул MPD.')
    if root.get('type','static')!='static':raise ValueError('Прямой эфир DASH не поддерживается.')
    if len(periods)!=1:raise ValueError('Поддерживаются записи DASH с одним периодом.')
    period=periods[0]
    seconds=duration(period.get('duration') or root.get('mediaPresentationDuration',''))
    videos,audios={},{}
    for i,group in enumerate(period.findall('AdaptationSet')):
        for rep in group.findall('Representation'):
            attrs={**group.attrib,**rep.attrib}
            kind=attrs.get('contentType') or attrs.get('mimeType','').split('/')[0]
            if kind not in ('video','audio') or 'webm' in attrs.get('mimeType',''):continue
            if len(videos)+len(audios)>200:raise ValueError('Слишком много вариантов DASH.')
            if group.find("Role[@value='trickmode']") is not None:continue
            chain=[root,period,group,rep]
            link=base
            for level in chain:
                path=level.findtext('BaseURL')
                if path:link=hls.check(urljoin(link,path.strip()))
            try:fps=float(Fraction(attrs.get('frameRate','0')))
            except (ValueError,ZeroDivisionError,OverflowError):fps=0
            rate=int(attrs.get('bandwidth',0))
            track=dict(chain=chain,base=link,rate=rate,fps=fps,id=rep.get('id',''),seconds=seconds)
            if kind=='video':
                width,height=int(attrs.get('width',0)),int(attrs.get('height',0))
                if width>0 and height>0:
                    track['dimensions']=[width,height]
                    height=min(width,height)
                old=videos.get(height)
                if not old or (fps,rate)>(old['fps'],old['rate']):videos[height]=track
            else:
                name=(group.findtext('Label') or attrs.get('lang') or 'Аудио')[:64]+' · '+str(i+1)
                if rate>=audios.get(name,{}).get('rate',0):audios[name]=track
    if not videos:raise ValueError('Нет поддерживаемого MP4-видео в DASH.')
    title=root.findtext('ProgramInformation/Title') or urlsplit(base).path.split('/')[-1].rsplit('.',1)[0]
    return videos,audios,seconds,title

def describe(url,headers=None):
    videos,audios,secs,title=manifest(url,headers)
    audio=next(iter(audios.values()),{}).get('rate',0)
    return dict(Index=1,Platform='DASH',Title=title[:140] or 'DASH',Thumbnail='',Duration=secs,
        Video=True,Audio=bool(audios),Formats=sorted(filter(None,videos),reverse=True),
        Sizes={str(h):t["dimensions"] for h,t in videos.items() if "dimensions" in t},
        Rates={str(h):round(t['fps'],3) for h,t in videos.items()},
        Estimates={h:round((t['rate']+audio)*secs/8) for h,t in videos.items() if secs and t['rate']},
        Groups={str(h):'dash' for h in videos},Children=[],
        Languages=[dict(Name=name,Group='dash',Default=i==0) for i,name in enumerate(audios)])

def parts(track):
    base=track['base']
    attrs={}
    timeline=listing=None
    for level in track['chain']:
        template=level.find('SegmentTemplate')
        if template is not None:
            attrs.update(template.attrib)
            if template.find('SegmentTimeline') is not None:timeline=template.find('SegmentTimeline')
        if level.find('SegmentList') is not None:listing=level.find('SegmentList')
    result=[]
    def add(path,span=None):
        if len(result)>=hls.MAX_PARTS:raise ValueError('Слишком много частей DASH.')
        limits=None
        if span:
            a,b=map(int,span.split('-'))
            if not 0<=a<=b:raise ValueError('Неверный диапазон DASH.')
            limits=(a,b)
        if len(path)>8192:raise ValueError('Слишком длинный адрес DASH.')
        result.append((hls.check(urljoin(base,path)),limits))
    if listing is not None:
        init=listing.find('Initialization')
        if init is not None:add(init.get('sourceURL',''),init.get('range'))
        for seg in listing.findall('SegmentURL'):add(seg.get('media',''),seg.get('mediaRange'))
        return result
    if not attrs:
        if not any(n.findtext('BaseURL') for n in track['chain'][2:]):raise ValueError('Нет адреса дорожки DASH.')
        return None
    number=int(attrs.get('startNumber',1))
    scale=int(attrs.get('timescale',1))
    offset=int(attrs.get('presentationTimeOffset',0))
    end=offset+math.ceil(track['seconds']*scale)
    def expand(pattern,time):
        if len(pattern)>8192 or len(track['id'])>256 or pattern.count('$')>50:
            raise ValueError('Слишком длинный шаблон DASH.')
        values=dict(RepresentationID=track['id'],Bandwidth=track['rate'],Time=time,Number=number)
        def sub(m):
            if m[0]=='$$':return '$'
            return str(values[m[1]]).zfill(int(m[2] or 0))
        return re.sub(r'\$\$|\$(RepresentationID|Bandwidth|Time|Number)(?:%0(\d{1,2})d)?\$',sub,pattern)
    if 'initialization' in attrs:add(expand(attrs['initialization'],0))
    if 'media' not in attrs:raise ValueError('Нет шаблона сегментов DASH.')
    entries=timeline.findall('S') if timeline is not None else [dict(d=attrs.get('duration',0),r=-1,t=offset)]
    time=0
    for i,s in enumerate(entries):
        time=int(s.get('t',time))
        step=int(s.get('d',0))
        count=int(s.get('r',0))+1
        if step<=0 or count<0:raise ValueError('Неверная длительность сегмента DASH.')
        if count==0:
            stop=int(entries[i+1].get('t',end)) if i+1<len(entries) else end
            count=math.ceil((stop-time)/step)
            if count<=0:raise ValueError('Не определена длина записи DASH.')
        for _ in range(count):
            add(expand(attrs['media'],time))
            number+=1
            time+=step
    return result

def prepare(job,tmp,receive):
    headers=hls.player_headers(job.get('PlayerOrigin'))
    videos,audios,_,_=manifest(job['URL'],headers)
    def get(track,name,lo,hi):
        path=tmp/name
        segments=parts(track)
        if segments is not None:return hls.retrieve(dict(parts=segments,headers=headers),path,job,lo,hi)
        receive(track['base'],path,job)
        return path
    sound=audios.get(job['Language']) if job.get('Language') else next(iter(audios.values()),None)
    if job['Mode'] in ('mp3','aac'):
        if not sound:raise ValueError('В DASH нет выбранной аудиодорожки.')
        return get(sound,'audio.bin',0,96),None,0
    cap=job['Height']
    height=max((h for h in videos if not cap or 0<h<=cap),default=None)
    if height is None:raise ValueError('Выбранное разрешение DASH недоступно.')
    video=get(videos[height],'video.bin',0,80)
    audio=None
    if sound and job['Mode']=='mp4':
        try:audio=get(sound,'sound.bin',80,96)
        except ValueError:job['MuteFallback']=True
    return video,audio,height
