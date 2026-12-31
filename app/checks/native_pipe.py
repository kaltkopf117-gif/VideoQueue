import io, json, struct, subprocess, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import host
class Partial(io.BytesIO):
    def read(self,n):return super().read(min(n,3))
def packet(i):
    data=json.dumps(dict(Action='state',n=i)).encode()
    return struct.pack('<I',len(data))+data
batch=b''.join(packet(i) for i in range(30))
stream=Partial(batch)
for i in range(30):assert host.read_request(stream)['n']==i
assert host.read_request(stream) is None
proc=subprocess.run([sys.executable,'-B','-u','host.py'],input=batch,stdout=subprocess.PIPE,check=True,timeout=15)
stream=Partial(proc.stdout)
for i in range(30):
    reply=host.read_request(stream)
    assert reply['n']==i and 'Folder' in json.loads(reply['result'])
assert not stream.read(1)
print('Native pipe OK')
