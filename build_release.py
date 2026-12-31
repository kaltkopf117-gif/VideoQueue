"""Run python3 build_release.py from the repository to package committed app files."""
from pathlib import Path
import io, json, subprocess, zipfile

guides = {
    'Инструкция по установке VideoQueue.txt': 'Установка VideoQueue в Google Chrome',
    'INSTALL.en.txt': 'Install VideoQueue in Google Chrome',
}
root = Path(__file__).resolve().parent

def build():
    data = subprocess.check_output(['git','archive','--format=zip','HEAD:app'],cwd=root)
    with zipfile.ZipFile(io.BytesIO(data)) as source:
        version = json.loads(source.read('extension/manifest.json'))['version']
        target = Path.cwd()/f'VideoQueue-{version}-RU-EN.zip'
        output = io.BytesIO()
        with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as release:
            for guide, title in guides.items():
                text = source.read(guide).decode('utf-8-sig')
                for token in ('install.cmd', 'SUCCESS', 'chrome://extensions/',
                              r'%LOCALAPPDATA%\VideoQueueChrome\extension', title):
                    if token not in text:
                        raise ValueError(f'{guide} is missing {token}')
                text = text.replace(title, title.replace('VideoQueue', f'VideoQueue {version}'), 1)
                release.writestr(guide, ('\r\n'.join(text.splitlines())+'\r\n').encode('utf-8-sig'))
            for item in source.infolist():
                if item.filename not in guides:
                    release.writestr(item, source.read(item))
    with zipfile.ZipFile(output) as check:
        if check.testzip() or not check.read('install.cmd') or any(
                version not in check.read(name).decode('utf-8-sig') for name in guides):
            raise ValueError('Release verification failed')
    target.write_bytes(output.getvalue())
    print(target)

if __name__=='__main__':
    build()
