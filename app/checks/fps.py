import host,hls,tempfile,subprocess as sp,json
from pathlib import Path
def times(p):
    return json.loads(sp.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_entries','frame=best_effort_timestamp_time','-of','json',str(p)]))['frames']
assert max([dict(quality=720,fps=50,bandwidth=1),dict(quality=720,fps=25,bandwidth=2)],key=hls.variant_rank)['fps']==50
with tempfile.TemporaryDirectory() as d:
    tmp=Path(d)
    for rate in ['24000/1001','25','30000/1001','50','60000/1001','60','VFR']:
        src=tmp/'input.mp4'
        vf=['-vf',"select=if(lt(n\\,15)\\,1\\,mod(n\\,2))",'-fps_mode','vfr'] if rate=='VFR' else []
        sp.check_call(['ffmpeg','-v','error','-y','-f','lavfi','-i','testsrc2=s=96x64:d=1:r='+('30' if vf else rate),'-f','lavfi','-i','anullsrc=d=1',*vf,'-c:v','libx264','-c:a','aac',str(src)])
        for mode in ['mp4','silent']:
            job=dict(Status='run',Mode=mode)
            result=host.render(job,tmp,src)
            assert job['HasAudio']==(mode=='mp4')
            assert times(src)==times(result),rate
        print(rate,job['AverageFPS'])
