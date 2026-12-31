"""Public, unencrypted HTTPS HLS VOD. FFmpeg only receives local media."""
import http.client
from urllib.request import getproxies,proxy_bypass
from urllib.parse import quote
import ipaddress
import math
import os
import json
import subprocess as sp
from functools import lru_cache
import re
import socket
import ssl
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin, urlsplit, unquote

MAX_PLAYLIST = 2 * 1024**2
MAX_PART = 64 * 1024**2
MAX_PARTS = 30000
MAX_FILE = 32 * 1024**3
def client_context():
    if os.name=='nt':
        # Use Windows chain building (including missing intermediates) and SSL policy.
        import truststore
        ctx=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    else:
        ctx=ssl.create_default_context()
    if not ctx.check_hostname or ctx.verify_mode!=ssl.CERT_REQUIRED:
        raise RuntimeError('Проверка TLS недоступна.')
    return ctx

TLS=client_context()
class Unsupported(ValueError):
    pass

def check(url):
    u=urlsplit(url)
    if (u.scheme!='https' or not u.hostname or u.port not in (None,443)
            or u.username is not None or len(url)>8192 or '\\' in url
            or '%' in u.hostname or any(ord(c)<33 for c in url)):
        raise Unsupported('Нужен общедоступный HTTPS-адрес без учётных данных.')
    return u._replace(fragment='').geturl()

def player_headers(origin):
    # Accept only an HTTPS origin. Never copy arbitrary browser headers.
    if not isinstance(origin,str) or len(origin)>261 or not re.fullmatch(r'https://[a-z0-9.-]+',origin):
        return {}
    host=origin[8:]
    if '.' not in host or host.endswith(('.local','.localhost','.internal','.lan','.home.arpa')):return {}
    if any(not re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?',label) for label in host.split('.')):return {}
    try:
        if not ipaddress.ip_address(host).is_global:return {}
    except ValueError:pass
    return {'Origin':origin,'Referer':origin+'/'}

def public_addresses(host):
    # Resolve once and connect to exactly the checked address. Keep the
    # original hostname for certificate validation and TLS SNI.
    addresses=socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)
    for _,_,_,_,addr in addresses:
        ip=ipaddress.ip_address(addr[0])
        if not ip.is_global or ip.is_multicast or ip.is_reserved or (
            ip.version==6 and (ip.ipv4_mapped or ip.sixtofour or ip.teredo or
                               ip in ipaddress.ip_network('64:ff9b::/96'))):
            raise Unsupported('Внутренние и специальные сетевые адреса запрещены.')
    return addresses

def connect(host):
    addresses=public_addresses(host)
    last=cert_error=None
    for family,kind,proto,_,addr in sorted(addresses,key=lambda x:x[0]!=socket.AF_INET)[:6]:
        sock=socket.socket(family,kind,proto)
        sock.settimeout(14)
        try:
            sock.connect(addr)
            return TLS.wrap_socket(sock,server_hostname=host)
        except OSError as exc:
            if isinstance(exc,ssl.SSLCertVerificationError):cert_error=exc
            last=exc
            sock.close()
    if cert_error:raise cert_error
    if last:raise last
    raise OSError('HTTPS connection failed')

def network_reason(exc):
    status=re.search(r'Tunnel connection failed: (\d{3})',str(exc))
    if status:return 'прокси отклонил соединение, HTTP '+status[1]
    if isinstance(exc,ssl.SSLCertVerificationError):
        number=getattr(exc,'verify_code',None)
        if number is None:return 'TLS · проверка сертификата не пройдена'
        number &= 0xffffffff
        code=f'0x{number:08X}' if number>65535 else str(number)
        if number in (9,10,0x800B0101):
            message='Срок действия сертификата. Проверьте дату и время Windows.'
        elif number in (62,64,0x800B010F):
            message='Имя сервера не совпадает с сертификатом.'
        elif number in (18,19,20,21,0x800B0109,0x800B010A):
            message='Нет доверенной цепочки. Проверьте обновления Windows и настройки HTTPS-прокси.'
        elif number in (23,0x800B010C):
            message='Сертификат отозван.'
        else:message=str(getattr(exc,'verify_message','Проверка сертификата не пройдена'))[:160]
        return f'TLS {code} · {message}'
    if isinstance(exc,ssl.SSLError):return 'ошибка TLS'
    if isinstance(exc,socket.gaierror):return 'DNS не нашёл сервер'
    if isinstance(exc,(socket.timeout,TimeoutError)):return 'истекло время ожидания'
    if isinstance(exc,http.client.IncompleteRead):return 'неполный ответ сервера'
    if isinstance(exc,(ConnectionError,http.client.RemoteDisconnected)):return 'соединение прервано'
    if isinstance(exc,UnicodeError):return 'ошибка кодировки адреса'
    return type(exc).__name__

def read(url,limit,span=None,receiver=None,offset=0,request_headers=None):
    for attempt in range(2):
        try:return transfer(url,limit,span,receiver,offset,request_headers)
        except (OSError,http.client.HTTPException,UnicodeError) as exc:
            if not attempt and receiver is None and isinstance(exc,(TimeoutError,socket.timeout,ConnectionResetError,http.client.RemoteDisconnected,http.client.IncompleteRead)):
                continue
            stage='плейлист' if limit==MAX_PLAYLIST else 'сегмент' if limit==MAX_PART else 'файл'
            code=getattr(exc,'winerror',None) or getattr(exc,'errno',None)
            if isinstance(exc,ssl.SSLCertVerificationError):code=None
            domain=getattr(exc,'media_host',None) or urlsplit(url).hostname
            raise ValueError(f'HTTPS · {stage} · {domain} · {network_reason(exc)}'+(f' ({code})' if code else '')) from None

def transfer(url,limit,span,receiver,offset,request_headers):
    if span and span[1]-span[0]+1>limit:raise Unsupported('Слишком большой диапазон.')
    for _ in range(5):
        u=urlsplit(check(url))
        con=http.client.HTTPSConnection(u.hostname,443,timeout=14,context=TLS)
        try:
            # Only use an explicitly configured local environment proxy.
            proxy=urlsplit(getproxies().get('https',''))
            if proxy.hostname and proxy_bypass(u.hostname):proxy=urlsplit('')
            if proxy.scheme=='http' and proxy.hostname and proxy.username is None:
                public_addresses(u.hostname)
                con=http.client.HTTPSConnection(proxy.hostname,proxy.port or 80,timeout=18,context=TLS)
                con.set_tunnel(u.hostname,443)
            else:
                con.sock=connect(u.hostname)
            headers={'User-Agent':'VideoQueue/2.1','Accept-Encoding':'identity'}
            if request_headers:headers.update(request_headers)
            if offset:headers['Range']=f'bytes={offset}-'
            if span:headers['Range']='bytes=%d-%d'%span
            target=(u.path or '/')+('?' + u.query if u.query else '')
            con.request('GET',quote(target,safe="/%?&=;:+@,$!~*'()[]"),headers=headers)
            res=con.getresponse()
            if res.status in (301,302,303,307,308) and res.getheader('Location'):
                url=urljoin(url,res.getheader('Location'))
                continue
            if receiver:return receiver(res)
            if res.status!=(206 if span else 200):
                raise ValueError(f'Сервер потока вернул HTTP {res.status}. Обновите страницу и запустите видео снова.')
            if span and not res.getheader('Content-Range','').startswith('bytes %d-%d/'%span):
                raise ValueError('Некорректный диапазон HLS.')
            data=res.read(limit+1)
            if not data or len(data)>limit or (res.getheader('Content-Length') and int(res.getheader('Content-Length'))!=len(data)) or (span and len(data)!=span[1]-span[0]+1):
                raise ValueError('Пустой, неполный или слишком большой фрагмент HLS.')
            return u.geturl(),data
        except (OSError,http.client.HTTPException,UnicodeError) as exc:
            exc.media_host=u.hostname
            raise
        finally:con.close()
    raise ValueError('Слишком много перенаправлений.')

def attrs(line):
    pairs=re.findall(r'(?:^|,)([A-Z0-9-]+)=("[^"]*"|[^,]*)',line.split(':',1)[1])
    return {k:v.strip('"') for k,v in pairs}

def playlist(url,headers=None):
    base,raw=read(check(url),MAX_PLAYLIST,**({'request_headers':headers} if headers else {}))
    if not raw.startswith((b'#EXTM3U',b'\xef\xbb\xbf#EXTM3U')):
        raise Unsupported('Это не плейлист HLS.')
    lines=[s.strip() for s in raw.decode('utf-8-sig').splitlines() if s.strip()]
    if lines[0]!='#EXTM3U':raise Unsupported('Неверный заголовок HLS.')
    times=[];d=None;variants=[];audio=[];parts=[];pending=None;duration=0;offset=None;previous=None
    byte_range=None;init=None
    def child(path):return check(urljoin(base,path))
    def part(uri,desc):
        nonlocal offset,previous
        link=child(uri)
        span=None
        if desc:
            length,_,start=desc.partition('@')
            pos=int(start) if start else offset if previous==link else None
            if pos is None or pos<0 or int(length)<=0:raise Unsupported('Неверный диапазон HLS.')
            span=(pos,pos+int(length)-1)
        offset=span[1]+1 if span else None
        previous=link
        return link,span
    for line in lines:
        if line.startswith(('#EXT-X-KEY:','#EXT-X-SESSION-KEY:')):
            if attrs(line).get('METHOD')!='NONE':raise Unsupported('Зашифрованный поток не поддерживается.')
        elif line.startswith(('#EXT-X-GAP','#EXT-X-I-FRAMES-ONLY','#EXT-X-SKIP:')):
            raise Unsupported('Плейлист не содержит полной записи.')
        elif line.startswith('#EXT-X-STREAM-INF:'):pending=attrs(line)
        elif line.startswith('#EXT-X-MEDIA:'):
            a=attrs(line)
            if a.get('TYPE')=='AUDIO' and a.get('URI'):
                audio.append(dict(group=a.get('GROUP-ID'),language=a.get('LANGUAGE',''),
                    name=a.get('NAME','Аудио'),default=a.get('DEFAULT')=='YES',url=child(a['URI'])))
        elif line.startswith('#EXTINF:'):
            d=float(line.split(':',1)[1].split(',')[0])
            if d<0 or not math.isfinite(d):raise Unsupported('Ошибка длительности HLS.')
            duration+=d
        elif line.startswith('#EXT-X-MAP:'):
            a=attrs(line)
            new=part(a['URI'],a.get('BYTERANGE'))
            if init and init!=new:raise Unsupported('Изменение инициализации в записи не поддерживается.')
            if not init:parts.append(new);times.append(None)
            init=new
        elif line.startswith('#EXT-X-BYTERANGE:'):byte_range=line.split(':',1)[1]
        elif not line.startswith('#'):
            if pending is not None:
                w,_,h=pending.get('RESOLUTION','0x0').lower().partition('x')
                variants.append(dict(url=child(line),dimensions=[int(w),int(h)],quality=min(int(w),int(h)),group=pending.get('AUDIO'),
                                     fps=frame_rate(pending.get('FRAME-RATE')),bandwidth=int(pending.get('BANDWIDTH',0))))
                pending=None
            else:
                parts.append(part(line,byte_range));times.append(d);d=None
                byte_range=None
    if variants:
        if parts or len(variants)+len(audio)>200:raise Unsupported('Неподдерживаемая структура HLS.')
    elif '#EXT-X-ENDLIST' not in lines:
        raise Unsupported('Эфир ещё не завершён. Поддерживаются только записи.')
    elif not parts or not duration or len(parts)>MAX_PARTS:
        raise Unsupported('Неполная или слишком длинная запись.')
    return dict(headers=headers,url=base,variants=variants,audio=audio,parts=parts,duration=duration,times=times,discontinuous="#EXT-X-DISCONTINUITY" in lines)

@lru_cache(maxsize=128)
def sample_quality(url,origin=''):
    headers=player_headers(origin)
    media=playlist(url,headers)
    if not media['parts']:return 0
    link,span=media['parts'][0]
    data=read(link,8*1024**2,span,**({'request_headers':headers} if headers else {}))[1]
    raw=sp.check_output(['ffprobe','-v','error','-protocol_whitelist','pipe',
        '-format_whitelist','mov,mpegts','-select_streams','v:0',
        '-show_entries','stream=width,height','-of','json','pipe:0'],
        input=data,timeout=12,stderr=sp.DEVNULL,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))
    streams=json.loads(raw)['streams']
    return min(streams[0]['width'],streams[0]['height']) if streams else 0

def infer(master):
    def measure(v):
        try:v['quality']=sample_quality(v['url'],(master.get('headers') or {}).get('Origin',''))
        except (ValueError,KeyError,sp.SubprocessError,OSError):pass
    missing=[v for v in master['variants'] if not v['quality']]
    if 0<len(missing)<=6:
        with ThreadPoolExecutor(3) as pool:list(pool.map(measure,missing))
    return master

def frame_rate(value):
    try: rate=float(value)
    except (ValueError,TypeError):return 0
    return rate if 0<rate<float('inf') else 0

def variant_rank(v):
    return (v['quality'],v.get('fps',0),v['bandwidth'])

def choose(master,height,headers=None):
    if not master['variants']:return dict(url=master['url'],quality=0,group=None),master
    options=[v for v in master['variants'] if not height or 0<v['quality']<=height]
    if not options:raise ValueError('Нет доступного разрешения в выбранном диапазоне.')
    variant=max(options,key=variant_rank)
    media=playlist(variant['url'],headers)
    if media['variants']:raise Unsupported('Вложенный главный плейлист не поддерживается.')
    return variant,media

def playlist_error(exc):
    if isinstance(exc,UnicodeError):return 'неверная кодировка UTF-8'
    if isinstance(exc,KeyError):return 'пропущен обязательный атрибут'
    if isinstance(exc,Unsupported) or str(exc).startswith(('HTTPS ·','Сервер потока','Слишком много перенаправлений','Пустой,','Некорректный диапазон')):
        return str(exc)
    return 'некорректное значение в плейлисте'

def describe(url,headers=None):
    try:root=infer(playlist(url,headers))
    except (ValueError,KeyError,OverflowError) as exc:raise ValueError('Манифест HLS · '+playlist_error(exc)) from None
    try:variant,media=choose(root,0,headers)
    except (ValueError,KeyError,OverflowError) as exc:raise ValueError('Вариант HLS · '+playlist_error(exc)) from None
    tracks=root['audio']
    seconds=media['duration']
    sizes={v['quality']:round(v['bandwidth']*seconds/8) for v in sorted(root['variants'],key=variant_rank) if v['quality'] and v['bandwidth']}
    label=unquote(urlsplit(url).path.split('/')[-1]).split('.m3u8')[0]
    return dict(Index=1,Title=label[:140] or 'HLS',Duration=seconds,Thumbnail='',Estimates=sizes,
        Sizes={str(v['quality']):v['dimensions'] for v in sorted(root['variants'],key=variant_rank) if min(v['dimensions'])>0},
        Rates={str(v['quality']):v.get('fps',0) for v in sorted(root['variants'],key=variant_rank)},
        Video=True,Audio=True,AudioUnknown=not tracks,Formats=sorted({v['quality'] for v in root['variants'] if v['quality']},reverse=True),
        Languages=[dict(Name=t['name'],Language=t['language'],Group=t['group'],Default=t['default']) for t in tracks],
        Groups={str(v['quality']):v['group'] for v in sorted(root['variants'],key=variant_rank)},
        Children=[v['url'] for v in root['variants']+tracks],Master=bool(root['variants']))

def retrieve(media,path,job,low,high):
    if not media['parts']:raise Unsupported('Вложенный плейлист дорожки не поддерживается.')
    def chunk(p):
        if job['Status']=='cancel':raise RuntimeError('Отменено')
        options={'request_headers':media['headers']} if media.get('headers') else {}
        return read(p[0],MAX_PART,p[1],**options)[1]
    parts=media['parts']
    with path.open('wb') as f,ThreadPoolExecutor(3) as pool:
        for start in range(0,len(parts),3):
            for n,data in enumerate(pool.map(chunk,parts[start:start+3]),start+1):
                if job['Status']=='cancel':raise RuntimeError('Отменено')
                if f.tell()+len(data)>MAX_FILE:raise ValueError('Превышен лимит 32 ГиБ для дорожки.')
                f.write(data)
                job.update(Percent=low+(high-low)*n/len(parts),Detail=f"{job.get('Platform','HLS')} · {n} / {len(parts)}")
    return path

def prepare(job,tmp):
    headers=player_headers(job.get('PlayerOrigin'))
    master=infer(playlist(job['URL'],headers))
    variant,media=choose(master,job['Height'] if job['Mode'] in ('mp4','silent') else 0,headers)
    tracks=[t for t in master['audio'] if t['group']==variant['group']]
    language=job.get('Language')
    if language and job['Mode']!='silent':
        tracks=[t for t in tracks if language in (t['language'],t['name'])]
        if not tracks and job['Mode'] in ('mp3','aac'):raise ValueError('Язык недоступен для этого качества.')
        if not tracks:job['MuteFallback']=True
    track=max(tracks,key=lambda t:t['default']) if tracks else None
    if job['Mode'] in ('mp3','aac'):
        if track:media=playlist(track['url'],headers)
        return retrieve(media,tmp/'audio.bin',job,0,96),None,0
    separate=track and job['Mode']=='mp4'
    video=retrieve(media,tmp/'video.bin',job,0,82 if separate else 96)
    audio=None
    if separate:
        try:audio=retrieve(playlist(track['url'],headers),tmp/'sound.bin',job,82,96)
        except Unsupported:raise
        except ValueError:
            job['MuteFallback']=True
    return video,audio,variant['quality']
