import hls,ssl,truststore
from unittest.mock import patch
with patch.object(hls.os,'name','nt'):
 ctx=hls.client_context()
 assert isinstance(ctx,truststore.SSLContext)
 assert ctx.check_hostname and ctx.verify_mode==ssl.CERT_REQUIRED
for code in (0x800b0109,0x800b010f,0x800b0101,0x800b010a,0x800b010c,20,62):
 exc=ssl.SSLCertVerificationError(1,'failure')
 exc.verify_code=code
 with patch.object(hls,'transfer',side_effect=exc) as fn:
    try:hls.read('https://cdn.example/v?secret=123',hls.MAX_PLAYLIST)
    except ValueError as e:
        assert fn.call_count==1 and 'secret' not in str(e) and (f'0x{code:08X}' if code>65535 else str(code)) in str(e)
    else:raise AssertionError()
print('TLS context and diagnostic codes OK')
