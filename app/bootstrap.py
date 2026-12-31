import os, sys, subprocess as sp, shutil, traceback
from pathlib import Path

root = Path(__file__).resolve().parent
dest = Path(os.environ['LOCALAPPDATA']) / 'VideoQueueChrome'
packages = {
    'yt-dlp.yt-dlp': [('yt-dlp','--version')],
    'Gyan.FFmpeg': [('ffmpeg','-version'),('ffprobe','-version')],
    'DenoLand.Deno': [('deno','--version')],
}
def log(text):
    print(text,flush=True)
    with (root/'install.log').open('a',encoding='utf8') as f:
        print(text,file=f)

def refresh():
    import winreg
    paths=[]
    for hive,key in [(winreg.HKEY_LOCAL_MACHINE,r'SYSTEM\CurrentControlSet\Control\Session Manager\Environment'),(winreg.HKEY_CURRENT_USER,'Environment')]:
        try:
            with winreg.OpenKey(hive,key) as k:
                paths.append(os.path.expandvars(winreg.QueryValueEx(k,'Path')[0]))
        except OSError: pass
    paths.extend([str(dest.parent/'Microsoft'/'WinGet'/'Links'),os.environ['PATH']])
    os.environ['PATH']=';'.join(dict.fromkeys(';'.join(paths).split(';')))

def works(commands):
    ok=True
    for app,flag in commands:
        try:
            out=sp.check_output([app,flag],stderr=sp.STDOUT,timeout=25)
            log(app+' '+flag+'  '+out.decode(errors='replace').splitlines()[0])
        except (OSError,sp.SubprocessError,IndexError):
            log(app+' unavailable')
            ok=False
    return ok

def package(action,ident):
    if not shutil.which('winget'):
        raise RuntimeError('WinGet missing. Install Microsoft App Installer.')
    args=['winget',action,'-e','--id',ident,'--source','winget','--silent','--accept-source-agreements','--accept-package-agreements']

    log(' '.join(args))
    result=sp.run(args)
    log('WinGet exit: '+hex(result.returncode & 0xffffffff))
    refresh()
    if action=='upgrade' and result.returncode:
        log('No update applied. Check WinGet output for availability or errors.')

def verify_audio():
    # Test the actual FFmpeg in PATH, including the requested encoders.
    for codec, fmt in [('libmp3lame','mp3'),('aac','adts')]:
        args=['ffmpeg','-nostdin','-v','error','-f','lavfi','-i','anullsrc=r=48000:cl=stereo',
              '-t','0.25','-c:a',codec,'-b:a','320k','-f',fmt,'pipe:1']
        data=sp.check_output(args,timeout=30)
        result=sp.check_output(['ffprobe','-v','error','-show_entries','stream=codec_name',
                                '-of','csv=p=0','pipe:0'],input=data,timeout=30)
        if result.strip()!= (b'mp3' if fmt=='mp3' else b'aac'):
            raise RuntimeError('FFmpeg audio test failed: '+codec)
        log('Audio test OK: '+codec)

def main(update):
    log('Python '+sys.version+' '+sys.executable)
    refresh()
    if update and sys.version_info[:2]==(3,12):
        package('upgrade','Python.Python.3.12')
    failed=[]
    for ident,checks in packages.items():
        if not works(checks):
            package('install',ident)
        elif update:
            package('upgrade',ident)
        else:continue
        if not works(checks):failed.append(ident)
    if failed:raise RuntimeError('Check installation and PATH: '+', '.join(failed))
    verify_audio()
    required=['host.py','platform_clip.py','hls.py','dash.py','setup_host.py','id.txt','extension/manifest.json',
              'extension/preferences.js','extension/kind.js','extension/observe.js','extension/popup.js','extension/popup.html',
              'extension/popup.css','extension/media.js','extension/clip.css','extension/clip.js','extension/streams.js',
              'extension/index.html','extension/VideoQueue.html','extension/redirect.js','extension/icons/VideoQueue.svg','extension/style.css','extension/ui.js','extension/worker.js']
    required.extend('truststore/'+n+'.py' for n in ('__init__','_api','_windows','_ssl_constants'))
    required.extend(f'extension/icons/VideoQueue-{n}.png' for n in (16,24,32,48,64,128))
    if not all((root/filename).is_file() for filename in required):
        raise RuntimeError('Incomplete VideoQueue 2.4.6 package. Extract the whole ZIP.')
    import hls
    log('TLS verification enabled: '+type(hls.TLS).__module__)
    dest.mkdir(exist_ok=True)
    if root!=dest:
        for item in ('host.py','platform_clip.py','hls.py','dash.py','setup_host.py','id.txt','install.cmd','update.cmd','uninstall.cmd','bootstrap.py','README.txt'):
            shutil.copy2(root/item,dest/item)
        for name in ('truststore','truststore-0.10.5.dist-info'):
            shutil.copytree(root/name,dest/name,dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__'))
        shutil.copytree(root/'extension',dest/'extension',dirs_exist_ok=True)
    bins=list(dict.fromkeys(str(Path(shutil.which(app)).parent) for checks in packages.values() for app,_ in checks))
    (dest/'tools.json').write_text(__import__('json').dumps(bins),encoding='utf8')
    output=sp.run([sys.executable,'-X','utf8','setup_host.py','install'],cwd=dest,stdout=sp.PIPE,stderr=sp.STDOUT,encoding='utf8',errors='replace',env={**os.environ,'PYTHONIOENCODING':'utf-8'})
    log(output.stdout)
    output.check_returncode()
    log('Load unpacked extension in chrome://extensions/ from '+str(dest/'extension'))
    os.startfile(str(dest))
    for base in ('PROGRAMFILES','PROGRAMFILES(X86)','LOCALAPPDATA'):
        chrome=Path(os.environ.get(base,'C:/'))/'Google/Chrome/Application/chrome.exe'
        if chrome.is_file():
            sp.Popen([str(chrome),'chrome://extensions/'])
            break
if __name__=='__main__':
    sys.stdout.reconfigure(errors='replace')
    try:main('update' in sys.argv)
    except Exception:
        log(traceback.format_exc())
        sys.exit(1)
