"""Plan bounded transfers for segmented formats returned by yt-dlp."""
import math,json,subprocess as sp
from urllib.parse import urljoin,urlsplit
import hls

UNAVAILABLE='Нет подходящего сегментированного потока. Полное видео не загружалось.'

def playlist_format(f):
    return f.get('protocol') in ('m3u8_native','m3u8') or urlsplit(f.get('url') or '').path.lower().endswith('.m3u8')

def supported(f):
    return not f.get('has_drm') and (f.get('url') or '').startswith('https://') and (
        playlist_format(f) or
        (f.get('protocol')=='http_dash_segments' and f.get('ext')!='webm' and
         any(x.get('duration') for x in f.get('fragments') or [])))

def headers_for(f):
    allowed={'user-agent':'User-Agent','accept':'Accept','accept-language':'Accept-Language','origin':'Origin','referer':'Referer'}
    result={}
    for name,value in (f.get('http_headers') or {}).items():
        key=allowed.get(name.lower())
        if not key or not isinstance(value,str) or not value.isascii() or not value.isprintable() or len(value)>2048:continue
        if key in ('Origin','Referer'):
            u=urlsplit(value)
            if u.scheme!='https' or not u.hostname or u.username is not None:continue
            value='https://'+u.netloc+('/' if key=='Referer' else '')
        result[key]=value
    return result

def plan(f,interval):
    a,b=interval
    if playlist_format(f):
        p=hls.playlist(f['url'],headers_for(f))
        if p['variants']:
            _,p=hls.choose(p,f.get('height') or 0,headers_for(f))
        if p['discontinuous']:raise ValueError('В плейлисте есть разрывы времени. Попробуйте другой вариант качества.')
        parts=p['parts']
        times=p['times']
    else:
        parts,times=[],[]
        for seg in f['fragments']:
            path=seg.get('url') or seg.get('path')
            if not path or seg.get('range') or seg.get('byte_range'):raise ValueError(UNAVAILABLE)
            link=hls.check(urljoin(f.get('fragment_base_url') or f['url'],path))
            parts.append((link,None))
            times.append(seg.get('duration'))
    init=[]
    if times and times[0] is None:
        init,parts,times=parts[:1],parts[1:],times[1:]
    if len(times)!=len(parts) or len(parts)>hls.MAX_PARTS:raise ValueError(UNAVAILABLE)
    elapsed=0
    chosen=[]
    for part,d in zip(parts,times):
        if not isinstance(d,(float,int)) or not math.isfinite(d) or d<=0:raise ValueError(UNAVAILABLE)
        if elapsed<b-1e-6 and elapsed+d>a+1e-6:
            if not chosen:skip=a-elapsed
            chosen.append(part)
        elapsed+=d
    if not chosen or elapsed+0.1<b or set(chosen)==set(parts) or len({u for u,_ in parts+init})!=len(parts+init):
        raise ValueError('Нельзя изолировать фрагмент без риска полной загрузки. Выберите меньший интервал.')
    first=parts.index(chosen[0])
    last=first+len(chosen)
    if not init and playlist_format(f) and f.get('vcodec')!='none':
        if first and len(chosen)+1<len(parts):
            chosen.insert(0,parts[first-1])
            skip+=times[first-1]
        if last<len(parts) and len(chosen)+1<len(parts):
            chosen.append(parts[last])
    return dict(headers=headers_for(f),parts=init+chosen,skip=max(0,skip))

def create(job,item,videos,audios,tmp,size,run,opts):
    a,b=job['Clip']
    if item.get('is_live') or not 0<=a<b<=job['Duration'] or b-a>=job['Duration']:raise ValueError(UNAVAILABLE)
    mode=job['Mode']
    only=mode in ('aac','mp3')
    cap=job['Height']
    if job.get('Platform') in ('VK','OK'):
        origin=urlsplit(job['URL'])
        for fmt in videos+audios:
            headers={**(item.get('http_headers') or {}),**(fmt.get('http_headers') or {})}
            if origin.scheme=='https' and origin.hostname:
                headers.setdefault('Referer','https://'+origin.hostname+'/')
            fmt['http_headers']=headers
    sound=[f for f in audios if supported(f)]
    choices=sound if only else [f for f in videos if supported(f) and (not cap or 0<size(f)<=cap)]
    if not choices:
        if not only and any(supported(t) for t in videos):raise ValueError('Нет сегментов в выбранном качестве. Выберите «Максимум».')
        raise ValueError(UNAVAILABLE)
    rank=lambda f:(f.get('vcodec')=='none',f.get('abr') or 0) if only else (size(f),f.get('fps') or 0,f in sound)
    for f in sorted(choices,key=rank,reverse=True):
        if job['Status']=='cancel':raise RuntimeError('Отменено')
        try:p=plan(f,(a,b))
        except ValueError as e:reason=str(e);continue
        break
    else:raise ValueError(reason)
    extra=None
    if mode=='mp4' and f.get('acodec')=='none':
        tracks=[t for t in sound if t.get('vcodec')=='none' and t.get('manifest_url')==f.get('manifest_url')]
        if tracks:
            try:extra=plan(max(tracks,key=lambda t:t.get('abr') or 0),(a,b))
            except ValueError:pass
    job['ClipInfo']=str(f.get('protocol') or 'HLS')+' · '+str(len(p['parts']))+' частей'
    media=hls.retrieve(p,tmp/'clip.bin',job,0,75 if extra else 94)
    if extra:
        try:audio=hls.retrieve(extra,tmp/'sound.bin',job,75,94)
        except ValueError:extra=None
    def source(path,skip):
        return ['-itsoffset',str(p['skip']-skip),'-protocol_whitelist','file','-format_whitelist','mov,mpegts,aac,mp3','-i',str(path)]
    out=tmp/('result.'+(mode if only else 'mp4'))
    base=['ffmpeg','-nostdin','-y','-v','error']+source(media,p['skip'])
    video=['-map','0:V:0','-c:v','libx264','-crf','18','-fps_mode','passthrough','-enc_time_base','-1']
    args=base+(source(audio,extra['skip']) if extra else [])+['-ss',str(p['skip']),'-t',str(b-a)]
    if only:args+=['-map','0:a:0','-vn','-c:a','libmp3lame' if mode=='mp3' else 'aac','-b:a',str(job['Bitrate'])+'k']
    elif mode=='silent':args+=video+['-an']
    else:args+=video+['-map','1:a:0?' if extra else '0:a:0?','-c:a','aac','-b:a','192k']
    job.update(Detail='Обработка фрагмента…',Percent=96)
    try:run(job,args+[str(out)],tmp)
    except RuntimeError:
        if mode!='mp4' or job['Status']=='cancel':raise
        run(job,base+['-ss',str(p['skip']),'-t',str(b-a)]+video+['-an',str(out)],tmp)
    data=json.loads(sp.check_output(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(out)],timeout=45,**opts))
    kind='audio' if only else 'video'
    main=next((s for s in data['streams'] if s['codec_type']==kind),None)
    if not main:raise ValueError('После обработки отсутствует дорожка '+kind+'.')
    actual=float(main.get('duration') or data['format'].get('duration',0))
    if not math.isfinite(actual) or abs(actual-(b-a))>0.35:
        raise ValueError(f"Проверка {f['protocol']} · получено {actual:.2f} с, ожидалось {b-a} с. Попробуйте другое качество.")
    job['Duration']=b-a
    return out,size(f)
