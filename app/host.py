from fractions import Fraction
import sys, os, json, struct, threading, subprocess as sp, re, shutil
from pathlib import Path
root=Path(__file__).resolve().parent
name='local.videoqueue'
tools=root/'tools.json'
if tools.exists():
    os.environ['PATH']=os.pathsep.join(json.loads(tools.read_text(encoding='utf8'))+[os.environ['PATH']])
config=root/'folder.txt'
state=dict(Jobs=[],Paused=False,Folder=config.read_text(encoding='utf8') if config.exists() else str(Path.home()/'Downloads'/'VideoQueue'),Missing=[x for x in ['yt-dlp','ffmpeg','ffprobe'] if not shutil.which(x)])
lock=threading.Condition()
serial=0
proc=None
common=['yt-dlp','--ignore-config','--encoding','utf-8','--no-playlist','--no-color']
opts=dict(creationflags=getattr(sp,'CREATE_NO_WINDOW',0),stdin=sp.DEVNULL,encoding='utf8',errors='replace')
import tempfile
import hls,dash,platform_clip
from urllib.parse import urlsplit,parse_qs,urljoin
from urllib.request import HTTPRedirectHandler,build_opener,Request
from urllib.error import HTTPError

# Restrict both submitted URLs and short-link hops to known providers.
sites={
 'YouTube':('youtube.com music.youtube.com youtu.be',r'watch|(?:shorts|live|embed)/[\w-]{11}|[\w-]{11}'),
 'RUTUBE':('rutube.ru',r'(?:(?:live/)?video|shorts|(?:play/)?embed)/[a-z0-9]{32}|(?:video|play)/embed/\d+'),
 'VK':('vk.com vkvideo.ru vk.cc',r'(?:video|clip)-?\d+_\d+'),
 'OK':('ok.ru',r'(?:video|videoembed)/\d+(?:-\d+)?'),
 'Facebook':('facebook.com fb.watch',r'watch|reel/\d+|(?:[^/]+/)?videos/(?:[^/]+/)?\d+|video.php'),
 'Instagram':('instagram.com',r'(?:[\w.]+/)?(?:p|reels?|tv)/[\w-]+'),
 'TikTok':('tiktok.com vm.tiktok.com vt.tiktok.com',r'@[^/]+/video/\d+|t/[\w-]+'),
 'X':('twitter.com x.com t.co',r'(?:\w+|i/web)/status/\d+(?:/video/\d+)?')
}
def parse(key):
    if re.fullmatch(r'[\w-]{11}',key,re.ASCII):key='https://youtu.be/'+key
    if key.startswith('dash:') or (key.startswith('https://') and urlsplit(key).path.lower().endswith('.mpd')):
        return 'DASH',hls.check(key.removeprefix('dash:')),False
    if key.startswith('direct:'):return 'Файл',hls.check(key[7:]),False
    if key.startswith('hls:') or (key.startswith('https://') and urlsplit(key).path.lower().endswith('.m3u8')):
        return 'HLS',hls.check(key.removeprefix('hls:')),False
    u=urlsplit(key if '://' in key else 'https://'+key)
    if u.scheme not in ('https','http') or u.netloc.lower()!=u.hostname or '\\' in key:raise ValueError('Неверная ссылка')
    host=re.sub(r'^(?:www|m|mobile)\.','',u.hostname)
    path=u.path.strip('/')
    for site,(domains,pattern) in sites.items():
        if host not in domains.split():continue
        if host in ('vk.cc','fb.watch','t.co') or (site in ('Facebook','Instagram') and path.startswith('share/')):
            if path:return site,'https://'+host+u.path,True
        if site=='TikTok' and ((host in ('vm.tiktok.com','vt.tiktok.com') and re.fullmatch(r'[\w-]+',path)) or re.fullmatch('t/[a-zA-Z0-9_-]+',path)):
            return site,'https://'+host+'/'+path+'/',True
        if not re.fullmatch(pattern,path):break
        if site=='YouTube':
            vid=parse_qs(u.query).get('v',[''])[0] if path=='watch' else path.split('/')[-1]
            if not re.fullmatch(r'[\w-]{11}',vid,re.ASCII):break
            return site,'https://www.youtube.com/watch?v='+vid,False
        if site=='Facebook' and path in ('watch','video.php'):
            vid=parse_qs(u.query).get('v',[''])[0]
            if not vid.isdigit():break
            path='watch/?v='+vid
        if site=='RUTUBE':path=path.replace('shorts/','video/')
        if site in ('Instagram','TikTok','Facebook'):host='www.'+host
        return site,'https://'+host+'/'+path,False
    if u.path.lower().endswith(('.m3u8','.mpd')):
        raise ValueError('Для потока нужна HTTPS-ссылка.')
    raise ValueError('Нужна ссылка на публикацию или плейлист. Для потока без расширения выберите «Поток HLS / DASH».')

class Direct(HTTPRedirectHandler):
    def redirect_request(self,*args):return None

def resolve(key):
    opener=build_opener(Direct)
    for _ in range(6):
        site,url,short=parse(key)
        if not short:return site,url
        try:
            with opener.open(Request(url,headers={'User-Agent':'Mozilla/5.0'}),timeout=12):break
        except HTTPError as e:
            if e.code not in (301,302,303,307,308):break
            key=urljoin(url,e.headers['Location'])
    raise ValueError('Откройте короткую ссылку и скопируйте адрес видео')

def size(f):
    return min((f.get(k) or 0 for k in ('width','height') if f.get(k)),default=0)

def formats(item):
    fs=[f for f in item.get('formats',[]) if not f.get('has_drm') and f.get('url') and f.get('format_id')]
    return ([f for f in fs if f.get('vcodec')!='none' and f.get('ext')!='mhtml'],
            [f for f in fs if f.get('acodec')!='none' and f.get('ext')!='mhtml'])

def summary(item,index):
    video,audio=formats(item)
    thumb=item.get('thumbnail') or next((t['url'] for t in reversed(item.get('thumbnails') or []) if t.get('url')),'')
    estimates={}
    duration=item.get('duration') or 0
    for f in video:
        length=f.get('filesize') or f.get('filesize_approx') or duration*(f.get('tbr') or 0)*125
        if length and size(f): estimates[str(size(f))]=round(length)
    eligible=[f for f in video if platform_clip.supported(f)]
    clip_reason=''
    if item.get('is_live'):clip_reason='Фрагменты прямого эфира не поддерживаются.'
    elif not eligible:
        if any(f.get('protocol')=='http_dash_segments' for f in video):clip_reason='Нет совместимой дорожки DASH с длительностями сегментов.'
        else:clip_reason='yt-dlp не нашёл доступных видеосегментов. Прямые файлы для фрагментов отключены.'
    return dict(ClipReason=clip_reason,ClipAudio=any(platform_clip.supported(f) for f in audio),ClipHeights=sorted(set(size(f) for f in eligible)),ClipSource=not item.get("is_live") and any(platform_clip.supported(f) for f in video+audio),Duration=duration,Estimates=estimates,Index=index,Title=(item.get('title') or str(item.get('id')))[:240],
                Thumbnail=thumb if thumb.startswith('https://') and len(thumb)<3000 else '',
                Formats=sorted({size(f) for f in video if size(f)},reverse=True),
                Video=bool(video),Audio=bool(audio))

def scan(key):
    site,url=resolve(key)
    if site in ('HLS','DASH'):
        card=(dash if site=='DASH' else hls).describe(url)
        card.pop('Children',None)
        if card['Title'].lower() in ('master','index','manifest','playlist','stream','main','hls','dash'):
            card['Title']=site+' · '+urlsplit(url).hostname
        return site,[(card,{})]
    cmd=common+['-J','--skip-download','--playlist-end','50',url]
    res=sp.run(cmd,stdout=sp.PIPE,stderr=sp.PIPE,timeout=120,**opts)
    data=json.loads(res.stdout or 'null')
    if not isinstance(data,dict):
        detail=res.stderr.strip().split('ERROR:')[-1].strip()
        lower=detail.lower()
        if any(t in lower for t in ['login','log in','sign in','authentication']):
            raise ValueError('Платформа требует входа. Используйте публичную публикацию.')
        if '403' in lower:raise ValueError('Доступ запрещён (HTTP 403). Проверьте доступность видео без входа и обновите yt-dlp.')
        if '429' in lower:raise ValueError('Платформа ограничила частоту запросов. Попробуйте позже.')
        if 'unsupported url' in lower:raise ValueError('Не удалось распознать видео. Скопируйте прямую ссылку на публикацию.')
        raise ValueError(detail[:350] or 'Нет доступа к видео')
    entries=data.get('entries',[data])
    items=[(summary(v,n),v) for n,v in enumerate(entries,1) if v and v.get('formats')]
    if not items:raise ValueError('Нет доступных медиадорожек')
    return site,items

def probe(key):
    try:
        site,items=scan(key)
        cards=[m for m,_ in items]
        with lock:state.update(Platform=site,Items=cards,Title=cards[0]['Title'],Thumbnail=cards[0]['Thumbnail'],
            Formats=sorted({h for c in cards for h in c['Formats']},reverse=True),Probe='Доступные форматы')
    except Exception as e:
        message='Сервер не ответил вовремя' if isinstance(e,sp.TimeoutExpired) else str(e)[:500]
        with lock:state.update(Probe=message)

def run(j,args,cwd):
    global proc
    with lock:
        if j['Status']=='cancel':raise RuntimeError('Отменено')
        proc=sp.Popen(args,cwd=cwd,stdout=sp.PIPE,stderr=sp.STDOUT,**opts)
    last=''
    for line in proc.stdout:
        last=line.strip() or last
        m=re.match(r'P\s*([\d.]+)%',last)
        if m:
            with lock:j.update(Detail=last[1:],Percent=max(j.get('Percent',0),min(97,float(m[1]))))
    if proc.wait():
        if '403' in last:raise RuntimeError('Сервер не дал доступ к медиафайлу (HTTP 403).')
        if '429' in last:raise RuntimeError('Слишком много запросов (HTTP 429). Попробуйте позднее.')
        raise RuntimeError(re.sub(r'https?://\S+', '[URL]', last[-400:]) or 'Ошибка обработки')

def fetch(j,tmp,f,stem):
    fid=f['format_id']
    if not re.fullmatch(r'[\w.:-]+',fid):raise ValueError('Неподдерживаемый идентификатор формата')
    args=common+['--load-info-json','info.json','-N','8','-f',fid,'--newline','--progress','--progress-delta','0.5',
        '--progress-template','download:P%(progress._percent_str)s | %(progress._speed_str)s | %(progress._eta_str)s',
        '-o',stem+'.%(ext)s']
    if stem=='sound' or j['Mode'] in ('aac','mp3'):args+=['--retries','0','--fragment-retries','0','--abort-on-unavailable-fragments']
    run(j,args,tmp)
    path=next((p for p in tmp.glob(stem+'.*') if p.suffix not in ('.part','.ytdl','.json') and '.part-' not in p.name),None)
    if not path:raise RuntimeError('Загрузчик не создал выходной файл')
    return path

def tracks(path,job=None):
    data=sp.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(path)],stderr=sp.DEVNULL,timeout=60,**opts)
    if job is not None:
        for stream in json.loads(data)['streams']:
            if stream['codec_type']=='video' and not stream.get('disposition',{}).get('attached_pic'):
                try:
                    fps=Fraction(stream['avg_frame_rate'])
                    if fps>0:job['AverageFPS']=round(float(fps),3)
                except (KeyError,ValueError,ZeroDivisionError,TypeError,OverflowError):pass
                break
    return {s['codec_type'] for s in json.loads(data)['streams'] if not s.get('disposition',{}).get('attached_pic')}

BITRATES=(96,128,160,192,224,256,320)

def render(j,tmp,media,sound=None):
    mode=j['Mode']
    out=tmp/('result.'+(mode if mode in ('aac','mp3') else 'mp4'))
    def local(path):
        if j.get('Platform')=='Файл':return DIRECT_INPUT+['-i',str(path)]
        return (['-protocol_whitelist','file','-format_whitelist','mpegts,mov,aac,mp3'] if j.get('Platform') in ('HLS','DASH') else [])+['-i',str(path)]
    cmd=['ffmpeg','-nostdin','-y','-v','error']+local(media)
    if mode in ('aac','mp3'):
        run(j,cmd+['-map','0:a:0','-vn','-c:a','aac' if mode=='aac' else 'libmp3lame',
                   '-ar','48000','-ac','2','-b:a',str(j['Bitrate'])+'k',str(out)],tmp)
        if tracks(out)!={'audio'}:raise ValueError('Нет звуковой дорожки')
    else:
        if sound:cmd+=local(sound)
        cmd+=['-map','0:V:0','-c:v','copy']
        if mode=='mp4' and not j.get('MuteFallback'):cmd+=['-map',('1' if sound else '0')+':a:0?','-c:a','aac','-b:a','192k']
        else:cmd+=['-an']
        try:
            try:run(j,cmd+['-movflags','+faststart',str(out)],tmp)
            except RuntimeError:
                if j.get('Platform')!='Файл' or j['Status']=='cancel':raise
                # Some MOV and WebM codecs cannot be muxed into MP4.
                cmd[cmd.index('-c:v')+1:cmd.index('-c:v')+2]=['libx264','-crf','18','-fps_mode','passthrough','-enc_time_base','-1']
                run(j,cmd+['-movflags','+faststart',str(out)],tmp)
        except RuntimeError:
            if mode!='mp4' or j['Status']=='cancel':raise
            run(j,['ffmpeg','-nostdin','-y','-v','error']+local(media)+['-map','0:V:0','-c:v','copy','-an',str(out)],tmp)
        kinds=tracks(out,j)
        if 'video' not in kinds or (mode=='silent' and 'audio' in kinds):raise ValueError('Ошибка проверки MP4')
        j['HasAudio']='audio' in kinds
    return out

def receive_file(res,tmp,j,offset,total):
    if res.status==206:
        match=re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)',res.getheader('Content-Range',''))
        if not match:raise ValueError('Сервер не указал полный размер видео.')
        start,end,length=map(int,match.groups())
        if start!=offset or not start<=end<length or total not in (None,length):
            raise ValueError('Диапазоны файла не совпали. Обновите страницу.')
        total=length
        expected=end+1
    elif res.status==200 and not offset:
        total=expected=int(res.getheader('Content-Length','0')) or None
    else:
        raise ValueError(f'Сервер вернул HTTP {res.status}. Обновите страницу и повторите поиск видео.')
    if (total or 0)>hls.MAX_FILE:raise ValueError('Размер видео превышает 32 ГБ.')
    if res.getheader('Content-Type','').lower().startswith(('text/','application/json')):
        raise ValueError('Вместо видео получена страница или сообщение сервера.')
    with tmp.open('ab') as dest:
        while True:
            if j['Status']=='cancel':raise RuntimeError('Отменено')
            block=res.read(256*1024)
            if not block:break
            offset+=len(block)
            if offset>(expected or hls.MAX_FILE):raise ValueError('Превышен ожидаемый размер файла.')
            dest.write(block)
            with lock:
                j.update(Detail=f'Получено {offset/1048576:.1f} МБ',Percent=int(95*offset/total) if total else 0)
    if not offset or (expected and expected!=offset):raise ValueError('Сервер передал неполный файл.')
    return offset,total or offset

def receive_url(url,media,j):
    offset,total=0,None
    for _ in range(4096):
        if j['Status']=='cancel':raise RuntimeError('Отменено')
        offset,total=hls.read(url,hls.MAX_FILE,receiver=lambda res:receive_file(res,media,j,offset,total),offset=offset,**({'request_headers':hls.player_headers(j.get('PlayerOrigin'))} if j.get('PlayerOrigin') else {}))
        if offset==total:break
    else:raise ValueError('Слишком много частей файла.')

def direct_download(j,tmp):
    media=tmp/'source.bin'
    receive_url(j['URL'],media,j)
    try:
        raw=sp.check_output(['ffprobe','-v','error',*DIRECT_INPUT,'-show_streams','-of','json',str(media)],stderr=sp.DEVNULL,timeout=60,**opts)
    except sp.SubprocessError:
        raise ValueError('Нет целого MP4, MOV или WebM. Возможно, это отдельный сегмент.') from None
    streams=json.loads(raw)['streams']
    video=next((s for s in streams if s['codec_type']=='video' and not s.get('disposition',{}).get('attached_pic')),None)
    if not video:raise ValueError('Не найдена видеодорожка.')
    if j['Mode'] in ('aac','mp3') and not any(s['codec_type']=='audio' for s in streams):
        raise ValueError('В выбранном файле нет звуковой дорожки.')
    j['Height']=video.get('height',0)
    return media,None,j['Height']

DIRECT_INPUT=['-protocol_whitelist','file','-format_whitelist','mov,matroska,webm']

def download(j):
    global serial
    if j.get('Platform') in ('HLS','DASH','Файл'):
        j.pop('MuteFallback',None)
        folder=Path(j['Folder'])
        folder.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=folder,prefix='.vq-') as td:
            tmp=Path(td)
            if j['Platform']=='DASH':media,sound,res=dash.prepare(j,tmp,receive_url)
            elif j['Platform']=='Файл':media,sound,res=direct_download(j,tmp)
            else:media,sound,res=hls.prepare(j,tmp)
            finish(j,tmp,media,sound,res,folder)
        return
    site,items=scan(j['URL'])
    audio_only=j['Mode'] in ('mp3','aac')
    valid=[pair for pair in items if pair[0]['Audio' if audio_only else 'Video']]
    if j['Index']:valid=[pair for pair in valid if pair[0]['Index']==j['Index']]
    if not valid:raise ValueError('Нет аудиодорожки' if audio_only else 'Нет видеодорожки')
    card,item=valid[0]
    with lock:
        if j['Status']=='cancel':return
        j['Platform']=site
        if not j['Index'] and j['All']:
            pos=state['Jobs'].index(j)+1
            for other,_ in valid[1:]:
                serial+=1
                state['Jobs'].insert(pos,dict(j,**other,ID=serial,Status='wait',Detail=''))
                pos+=1
        j.update(card)
    videos,audios=formats(item)
    if j.get('Clip'):
        folder=Path(j['Folder'])
        folder.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=folder,prefix='.vq-') as td:
            tmp=Path(td)
            out,res=platform_clip.create(j,item,videos,audios,tmp,size,run,opts)
            if not audio_only:j['HasAudio']='audio' in tracks(out,j)
            finish(j,tmp,None,None,res,folder,out)
        return
    cap=j['Height']
    if audio_only:
        selected=max(audios,key=lambda f:(f.get('vcodec')=='none',f.get('abr') or 0))
    else:
        eligible=[f for f in videos if not cap or 0<size(f)<=cap]
        if not eligible:raise ValueError('Нет подходящего разрешения. Выберите «Максимум».')
        if j['Mode']=='mp4' and not any(f.get('vcodec')=='none' for f in audios):
            eligible=[f for f in eligible if f in audios] or eligible
        selected=max(reversed(eligible),key=lambda f:(size(f), f.get('fps') or 0, (f.get('acodec')=='none')==(j['Mode']=='silent')))
    folder=Path(j['Folder'])
    folder.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder,prefix='.vq-') as td:
        tmp=Path(td)
        (tmp/'info.json').write_text(json.dumps(item),encoding='utf8')
        media=fetch(j,tmp,selected,'media')
        sound=None
        if j['Mode']=='mp4' and (selected.get('acodec')=='none' or 'audio' not in tracks(media)):
            separate=[f for f in audios if f.get('vcodec')=='none']
            if separate:
                try:sound=fetch(j,tmp,separate[-1],'sound')
                except (RuntimeError,ValueError):pass
        finish(j,tmp,media,sound,size(selected),folder)

def finish(j,tmp,media,sound,res,folder,out=None):
    audio_only=j['Mode'] in ('aac','mp3')
    site=j['Platform']
    with lock:j.update(Detail='Обработка файла…')
    if out is None:out=render(j,tmp,media,sound)
    title=re.sub(r'[<>:"/\\|?*\x00-\x1f]','_',j['Title'])[:105].strip(' .') or 'Video'
    suffix=f" [{j['Bitrate']} kbps]" if audio_only else (f" [{res}p]" if res else "")
    if not audio_only and not j['HasAudio']:suffix+=' [без звука]'
    if j.get('Clip'):
        suffix+=' ['+' — '.join(f'{n//3600:02}-{n//60%60:02}-{n%60:02}' for n in j['Clip'])+']'
    stem=f'{title} [{site}]'+suffix
    dest=folder/(stem+out.suffix)
    with lock:
        if j['Status']=='cancel':return
        n=1
        while dest.exists():
            dest=folder/f'{stem} ({n}){out.suffix}'
            n+=1
        out.rename(dest)
        j.update(File=str(dest),Percent=100)

def worker():
    global proc
    while True:
        with lock:
            lock.wait_for(lambda:not state['Paused'] and any(j['Status']=='wait' for j in state['Jobs']))
            j=next(j for j in state['Jobs'] if j['Status']=='wait')
            j.update(Status='run',Detail='Получение данных…')
        try:
            download(j)
            status,msg='done',os.path.basename(j.get('File',''))
        except Exception as e:
            status,msg='error',str(e)
            if j.get('Clip'):msg=' · '.join(filter(None,[j.get('ClipInfo'),msg]))
        with lock:
            proc=None
            if j['Status']=='cancel':status,msg='stopped','Отменено'
            j.update(Status=status,Detail=msg)
def handle(r):
    global serial
    a=r['Action']
    jobs=state['Jobs']
    if a=='state':
        # Chrome limits each native response to 1 MiB. Avoid resending metadata
        # that is only useful for choosing a format once a job has started.
        public=[{k:v for k,v in j.items() if k not in ('Estimates','Formats','URL','File')} for j in jobs]
        return json.dumps(dict(state,Jobs=public),ensure_ascii=False)
    if a=='choose':
        import tkinter as tk
        from tkinter import filedialog
        w=tk.Tk();w.withdraw();w.attributes('-topmost',True)
        try:
            chosen=filedialog.askdirectory(parent=w,initialdir=state['Folder']).replace('/','\\')
            if chosen and r.get('Remember'):
                config.write_text(chosen,encoding='utf8')
                state['Folder']=chosen
            return chosen
        finally:w.destroy()
    if a in ('add','addClip','probe'):
        ids=r['IDs']
        if not ids:return 'Проверьте ссылки'
        platforms=[parse(i)[0] for i in ids]
        mode=r.get('Mode','mp4')
        if mode not in ('mp4','silent','mp3','aac'):return 'Неверный режим'
        bitrate=r.get('Bitrate',192)
        if type(bitrate) is not int or bitrate not in BITRATES:return 'Недопустимый битрейт'
        indices=r.get('Indices',[])
        if indices and (len(ids)!=1 or any(type(n)!=int or not 1<=n<=50 for n in indices)):return 'Неверный выбор'
        clip=r.get('Clip')
        if a=='addClip':
            if platforms[0] in ('HLS','DASH','Файл') or len(indices)!=1 or not isinstance(clip,list) or len(clip)!=2 or any(type(n)!=int for n in clip) or not 0<=clip[0]<clip[1]:
                return 'Недопустимый фрагмент'
        elif clip is not None:return 'Нужна команда добавления фрагмента'
        if a=='probe':
            if 'Файл' in platforms:return 'Выберите файл в окне расширения.'
            if state.get('Probe')=='Проверка…':return 'Дождитесь проверки'
            state.update(Probe='Проверка…',Source=ids[0],Formats=[],Items=[],Title='',Thumbnail='',Platform=platforms[0])
            threading.Thread(target=probe,args=(ids[0],),daemon=True).start()
            return ''
        if state['Missing']:return 'Установите недостающие программы и перезапустите Chrome'
        folder=os.path.normpath(r['Folder'])
        if not os.path.isabs(folder) or not 0<=int(r['Height'])<=99999:return 'Укажите полный путь и качество'
        config.write_text(folder,encoding='utf8')
        state['Folder']=folder
        for i,site in zip(ids,platforms):
            for n in dict.fromkeys(indices or [0]):
                serial+=1
                jobs.append(dict(ID=serial,Clip=clip,Platform=site,Title=str(r.get("Title") or site)[:240],Thumbnail=str(r.get("Thumbnail",""))[:3000],Duration=r.get("Duration",0),URL=parse(i)[1] if site in ('HLS','DASH','Файл') else i,Language=str(r.get('Language') or '')[:100],Mode=mode,Bitrate=bitrate,Index=n,All=r.get('All',True),
                                 PlayerOrigin=hls.player_headers(r.get('PlayerOrigin')).get('Origin') if site in ('HLS','DASH') else None,
                                 Folder=folder,Height=int(r['Height']),Status='wait',Percent=0))
    if a=='pause':state['Paused']=not state['Paused']
    for j in jobs[:]:
        if a=='clear' and j['Status']=='done':jobs.remove(j)
        if j['ID']!=r.get('ID'):continue
        if a=='remove' and j['Status'] not in ('run','cancel'):jobs.remove(j)
        if a=='retry' and j['Status'] in ('error','stopped'):j.update(Status='wait',Detail='',Percent=0)
        if a=='open' and j['Status']=='done':os.startfile(j['Folder'])
        if a=='cancel' and j['Status']=='run':
            j['Status']='cancel'
            if proc and proc.poll() is None:
                sp.run(['taskkill','/T','/F','/PID',str(proc.pid)],stdout=sp.DEVNULL,**opts)
    lock.notify_all()
    return ''
output_lock=threading.Lock()
def send(r,result):
    data=json.dumps(dict(n=r['n'],result=result),ensure_ascii=False).encode()
    if len(data)>1000000 and r.get('Action')=='state':
        small=json.loads(result)
        for x in small['Jobs']+small.get('Items',[]):x.pop('Thumbnail',None)
        data=json.dumps(dict(n=r['n'],result=json.dumps(small,ensure_ascii=False)),ensure_ascii=False).encode()
    if len(data)>1000000:
        data=json.dumps(dict(n=r['n'],result='{}')).encode()
    with output_lock:
        packet=memoryview(struct.pack('<I',len(data))+data)
        while packet:
            written=sys.stdout.buffer.write(packet)
            if not written:raise BrokenPipeError('Native output closed')
            packet=packet[written:]
        sys.stdout.buffer.flush()

def preview(url):
    import base64,math
    cap=3*1024**2
    def sample(res):
        if res.status not in (200,206):raise ValueError('Предпросмотр недоступен · HTTP '+str(res.status))
        length=res.getheader('Content-Length','')
        if res.status==206:
            m=re.fullmatch(r'bytes 0-\d+/(\d+|\*)',res.getheader('Content-Range',''))
            if not m:raise ValueError('Не удалось получить начало файла.')
            length=m[1]
        return res.read(cap),int(length) if length.isdigit() else 0
    data,size=hls.read(url,cap,span=(0,cap-1),receiver=sample)
    result=dict(Bytes=size)
    with tempfile.TemporaryDirectory() as td:
        src=Path(td)/'sample.bin'
        src.write_bytes(data)
        inputs=['-v','error',*DIRECT_INPUT,'-i',str(src)]
        def call(cmd):
            return sp.check_output(cmd,timeout=8,stderr=sp.DEVNULL,creationflags=opts['creationflags'])
        try:
            meta=json.loads(call(['ffprobe',*inputs,'-show_streams','-show_format','-of','json']))
            streams=meta['streams']
            video=next(s for s in streams if s['codec_type']=='video' and not s.get('disposition',{}).get('attached_pic'))
            result.update(WidthHint=video.get('width'),HeightHint=video.get('height'),HasAudio=any(s['codec_type']=='audio' for s in streams))
            duration=float(meta['format'].get('duration') or 0)
            if math.isfinite(duration) and duration>0:result['Duration']=duration
            for key in ('avg_frame_rate','r_frame_rate'):
                try:rate=float(Fraction(video.get(key,'0')))
                except (ValueError,ZeroDivisionError):continue
                if 0<rate<1000:
                    result['FPS']=round(rate,3)
                    break
            for skip in (['-ss','0.5'],[]):
                frame=call(['ffmpeg','-nostdin',*inputs,*skip,'-map','0:V:0','-frames:v','1','-vf','scale=560:316:force_original_aspect_ratio=decrease','-f','image2pipe','-c:v','mjpeg','pipe:1'])
                if frame:
                    result['Frame']='data:image/jpeg;base64,'+base64.b64encode(frame).decode()
                    break
        except (sp.SubprocessError,ValueError,KeyError,StopIteration):pass
    if not result.get('Frame'):result['Notice']='В начале файла нет доступного кадра.'
    return result

def inspect_stream(r):
    try:result=preview(r['URL']) if r['Action']=='previewFile' else (dash if r['Action']=='inspectDASH' else hls).describe(r['URL'],hls.player_headers(r.get('PlayerOrigin')))
    except Exception as e:result=dict(Error=str(e)[:180] if isinstance(e,ValueError) else 'Не удалось проверить видео')
    send(r,result)

def read_exact(pipe,size):
    data=bytearray()
    while len(data)<size:
        chunk=pipe.read(size-len(data))
        if not chunk:
            if not data:return None
            raise EOFError('Incomplete Native Messaging packet')
        data.extend(chunk)
    return data

def read_request(pipe):
    header=read_exact(pipe,4)
    if header is None:return None
    size=struct.unpack('<I',header)[0]
    if not 0<size<=64*1024*1024:raise ValueError('Invalid native message length')
    payload=read_exact(pipe,size)
    if payload is None:raise EOFError('Missing native message')
    return json.loads(payload)

if __name__=='__main__':
    if os.name=='nt':
        import msvcrt
        for stream in (sys.stdin,sys.stdout):
            msvcrt.setmode(stream.fileno(),os.O_BINARY)
    print('VideoQueue 2.4.6 native start pid',os.getpid(),file=sys.stderr)
    threading.Thread(target=worker,daemon=True).start()
    inspectors=hls.ThreadPoolExecutor(3)
    while True:
        r=read_request(sys.stdin.buffer)
        if r is None:break
        if r['Action'] in ('inspectHLS','inspectDASH','previewFile'):
            inspectors.submit(inspect_stream,r)
            continue
        try:
            with lock:result=handle(r)
        except Exception as e:result='!' if r['Action']=='choose' else str(e)
        send(r,result)
