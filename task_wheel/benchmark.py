"""Execute a reviewed benchmark export against a named, disposable AVD snapshot."""
import argparse
import fcntl
import hashlib
import io
import json
import shlex
import subprocess
import sys
import time
import uuid
from pathlib import Path

from .store import ROOT, dump, now, require

WORK='/sdcard/Download/workspace'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def score(s, content, answer):
    kind=s['type']
    if kind=='answer_equals':
        return answer is not None and answer.strip()==s['expected'].strip()
    if kind=='file_absent':
        return content is None
    if content is None:
        return False
    if kind=='file_sha256':
        return digest(content)==s['expected']
    if kind=='text_equals':
        try:
            return content.decode('utf-8')==s['expected']
        except UnicodeDecodeError:
            return False
    if kind=='image_size':
        from PIL import Image
        try:
            with Image.open(io.BytesIO(content)) as im:
                return list(im.size)==s['expected']
        except OSError:
            return False
    raise ValueError('Unknown scorer')


def execute(args):
    public=json.loads((args.bundle/'public.json').read_text())
    private=json.loads((args.bundle/'private.json').read_text())
    require(private['task_id']==public['task_id'] and private['goal_hash']==digest(public['goal'].encode()),
            'Public/private manifests do not match')
    f=private['fixture']
    require(args.restore_snapshot==f['snapshot'],'Explicitly select the registered baseline snapshot')
    require(not args.mask or args.mask in [m['package'] for m in private['masks']], 'Unverified mask')
    files=[]
    for row in f['files']:
        src=(args.materials/row['path']).resolve()
        require(src.is_relative_to(args.materials.resolve()) and digest(src.read_bytes())==row['sha256'],
                'Fixture content differs: '+str(src))
        files.append((src,row))
    def adb(*parts):
        return subprocess.check_output([args.adb,'-s',args.serial,*parts],timeout=90)
    def shell(*parts):
        return adb('shell',shlex.join(parts)).decode().strip()
    def restore():
        reply=adb('emu','avd','snapshot','load',f['snapshot'])
        require(b'OK' in reply and b'KO' not in reply,'Snapshot restore failed')
        deadline=time.monotonic()+90
        while time.monotonic()<deadline:
            try:
                if shell('getprop','sys.boot_completed')=='1':
                    return
            except subprocess.CalledProcessError:
                pass
            time.sleep(1)
        raise ValueError('Restored emulator did not boot')
    def artifact(s):
        if s['type']=='answer_equals':
            return None
        path=WORK+'/'+s['path']
        exists=shell('sh','-c','if test -f '+shlex.quote(path)+'; then echo present; else echo missing; fi')
        require(exists in ('present','missing'),'Cannot inspect scorer target')
        return adb('exec-out',shlex.join(['cat',path])) if exists=='present' else None
    require(args.serial.startswith('emulator-') and args.serial[9:].isdigit(),'Android emulator serial required')
    require(f['avd'] in adb('emu','avd','name').decode().splitlines(),'Wrong AVD')
    args.output.mkdir(parents=True,exist_ok=True)
    import tempfile
    with (Path(tempfile.gettempdir())/('task-wheel-'+args.serial+'.lock')).open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        out=args.output/uuid.uuid4().hex
        out.mkdir()
        meta={'task_id':public['task_id'],'environment_id':private['environment_id'],
              'mask':args.mask,'start':now(),'snapshot':f['snapshot'],'status':'preparing'}
        dump(out/'result.json',meta)
        meta.update(fixture_id=private['fixture_id'],revision=private['revision'])
        try:
            restore()
            for pkg,version in private.get('package_versions',{}).items():
                lines=shell('dumpsys','package',pkg).splitlines()
                require(any(line.strip()=='versionName='+version for line in lines),
                        'Baseline package version differs: '+pkg)
            shell('mkdir','-p',WORK)
            require(not shell('ls','-A',WORK),'Baseline workspace must be empty')
            for src,row in files:
                dest=WORK+'/'+row['path']
                shell('mkdir','-p',dest.rsplit('/',1)[0])
                adb('push',str(src),dest)
                require(shell('sha256sum',dest).split()[0]==row['sha256'],'Device fixture hash differs')
            if args.mask:
                require('package:'+args.mask in shell('pm','list','packages','-e').splitlines(),'Package unavailable before mask')
                shell('pm','disable-user','--user','0',args.mask)
                require('package:'+args.mask in shell('pm','list','packages','-d').splitlines(),'Mask not applied')
            s=f['scorer']
            require(not score(s,artifact(s),None),'Scorer already passes before agent starts')
            answer=None
            if args.human:
                print('请在模拟器里独立执行目标：'+public['goal'],flush=True)
                input('完成后按回车评分并恢复快照。')
                if s['type']=='answer_equals':
                    answer=input('输入操作者的最终答案：')
                meta['actor']='human'
                meta['observation']=input('记录实际操作、受阻入口和结果：')
            else:
                meta['actor']='agent'
                runner=ROOT/'android_world/free_run.py'
                subprocess.run([sys.executable,str(runner),public['goal'],'--adb-path',args.adb,
                    '--console-port',args.serial[9:],'--grpc-port',str(args.grpc_port),
                    '--output',str(out/'trajectory'),'--max-steps',str(args.max_steps)],check=True)
                answer=None
                for log in (out/'trajectory').glob('*/steps.jsonl'):
                    for line in log.read_text().splitlines():
                        action=json.loads(line).get('action_output_json')
                        if isinstance(action,dict) and action.get('action_type')=='answer':
                            answer=action.get('text')
            meta.update(status='scored',passed=score(s,artifact(s),answer),answer=answer)
        except BaseException as exc:
            meta.update(status='error',error=str(exc))
            raise
        finally:
            meta['end']=now()
            try:
                restore()
                meta['restored']=True
            except Exception as exc:
                meta.update(restored=False,restore_error=str(exc))
                raise
            finally:
                dump(out/'result.json',meta)
    return out


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('bundle',type=Path);p.add_argument('--materials',required=True,type=Path)
    p.add_argument('--serial',required=True);p.add_argument('--restore-snapshot',required=True)
    p.add_argument('--human',action='store_true');p.add_argument('--mask');p.add_argument('--output',type=Path,default=Path('benchmark-runs'))
    p.add_argument('--grpc-port',type=int,default=8554);p.add_argument('--max-steps',type=int,default=50)
    p.add_argument('--adb',default=str(Path.home()/'Android/Sdk/platform-tools/adb'))
    print(execute(p.parse_args()))
