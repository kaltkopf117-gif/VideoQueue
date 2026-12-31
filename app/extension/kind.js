// Shared by the service worker and the isolated page observer.
globalThis.vqKind=(name,type='')=>{
 const path=name.split(/[?#]/)[0], mime=(type||'').split(';')[0].trim().toLowerCase()
 if(name.startsWith('blob:'))return 'Blob'
 if(/mpegurl$/.test(mime)||/\.m3u8$/i.test(path))return 'HLS'
 if(/\.(m4s|ts|cmfv|cmfa)$/i.test(path))return 'Сегмент'
 if(mime==='application/dash+xml'||/\.mpd$/i.test(path))return 'DASH'
 // DASH/fMP4 initialization metadata is not a playable movie.
 if(/\/(?:[0-9]{2,5}p[_-]|audio[_-]|video[_-])?init(?:ialization)?(?:[-_]\d+)?\.mp4$/i.test(path))return 'Сегмент'
 if(mime==='video/mp4')return 'MP4'
 if(mime==='video/webm')return 'WebM'
 if(mime==='video/quicktime')return 'MOV'
 if(/^(audio|text|image)\//.test(mime))return ''
 if(/\.(mp4|m4v)$/i.test(path))return 'MP4'
 if(/\.mov$/i.test(path))return 'MOV'
 if(/\.webm$/i.test(path))return 'WebM'
 return ''
}
