import base64, hashlib, json, os, struct, subprocess, sys, winreg
from pathlib import Path

root = Path(__file__).resolve().parent
name = 'local.videoqueue'
key = r'Software\Google\Chrome\NativeMessagingHosts' + chr(92) + name
user = winreg.HKEY_CURRENT_USER
manifest = root / 'native.json'
if sys.argv[1] == 'uninstall':
    try:
        if winreg.QueryValue(user,key) == str(manifest):
            winreg.DeleteKey(user,key)
    except FileNotFoundError:
        pass
    sys.exit(0)

print('Python:',sys.executable,sys.version)
ext = json.loads((root/'extension/manifest.json').read_text(encoding='utf8'))
digest = hashlib.sha256(base64.b64decode(ext['key'])).hexdigest()[:32]
eid = digest.translate(str.maketrans('0123456789abcdef','abcdefghijklmnop'))
if eid != (root/'id.txt').read_text().strip():
    raise RuntimeError('Extension ID mismatch')
print('Extension ID:',eid)
bridge = root/'bridge.cmd'
exe = sys.executable.replace('%','%%')
bridge.write_bytes(('@echo off\r\nchcp 65001 >nul 2>nul\r\n"'+exe+'" -X utf8 -u "%~dp0host.py" 2>>"%~dp0bridge.log"\r\n').encode('utf8'))
print('Testing Native Messaging...')
msg = json.dumps(dict(n=1,Action='state')).encode()
test = subprocess.run([os.environ['COMSPEC'],'/d','/c','bridge.cmd'],cwd=root,input=struct.pack('<I',len(msg))+msg,capture_output=True,timeout=15)
if test.returncode or len(test.stdout)<4 or struct.unpack('<I',test.stdout[:4])[0]!=len(test.stdout)-4:
    print(test.stderr.decode(errors='replace'))
    if (root/'bridge.log').exists():
        print((root/'bridge.log').read_text(encoding='utf8',errors='replace')[-1500:])
    raise RuntimeError('Bridge test failed')
state = json.loads(json.loads(test.stdout[4:])['result'])
print('Native Messaging OK')
print('Missing tools:',', '.join(state['Missing']) or 'none')
if state['Missing']: raise RuntimeError('Dependency check failed')
manifest.write_text(json.dumps(dict(name=name,description='VideoQueue',path=str(bridge),type='stdio',allowed_origins=['chrome-extension://'+eid+'/'])),encoding='utf8')
with winreg.CreateKey(user,key) as k:
    winreg.SetValueEx(k,'',0,winreg.REG_SZ,str(manifest))
if winreg.QueryValue(user,key)!=str(manifest):
    raise RuntimeError('Registry check failed')
print('Registry OK:',manifest)
