from __future__ import annotations
import json,os,resource,subprocess,time,tempfile,uuid,re,stat,fcntl
from dataclasses import asdict
from pathlib import Path
from .model import GlexBuildError
from .planner import Plan
from .profiler import analyze

def local_test_evidence(path: Path, system: str) -> dict:
    # XCTest runner summary, not generic process liveness or native iOS evidence.
    if system!='swiftpm':return {'status':'unverified','count':None}
    if path.stat().st_size>64*1024*1024:return {'status':'unverified','count':None}
    text=path.read_text(errors='replace')
    matches=re.findall(r"Executed (\d+) tests?, with (\d+) failures?",text)
    if not matches:return {'status':'unverified','count':None}
    count,failed=map(int,matches[-1]);return {'status':'passed' if count>0 and failed==0 else 'failed','count':count,'failures':failed}

def atomic_json(path: Path, value: dict):
    fd,tmp=tempfile.mkstemp(prefix='.tmp-',dir=path.parent)
    try:
        with os.fdopen(fd,'w') as stream: json.dump(value,stream,indent=2,sort_keys=True);stream.write('\n');stream.flush();os.fsync(stream.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def private_dir(root: Path, directory: Path) -> None:
    # Never follow a project-controlled cache symlink into another directory.
    try: relative=directory.relative_to(root)
    except ValueError as e:raise GlexBuildError('Build state must live inside project root') from e
    current=root
    for part in relative.parts:
        current=current/part
        if current.is_symlink():raise GlexBuildError('Symlink in build-state path')
        if not current.exists():current.mkdir(mode=0o700)
        mode=current.stat().st_mode
        if not stat.S_ISDIR(mode) or mode & 0o077:raise GlexBuildError('Build-state directories must be owner-only')

def acquire_cache_lock(base: Path):
    fd=os.open(base/'.glexbuild-cache.lock',os.O_RDWR|os.O_CREAT|getattr(os,'O_NOFOLLOW',0),0o600)
    try:
        mode=os.fstat(fd).st_mode
        if not stat.S_ISREG(mode) or mode&0o077:raise GlexBuildError('Cache lock must be owner-only')
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        return fd
    except BlockingIOError as e:
        os.close(fd);raise GlexBuildError('Another build or cache transfer is active') from e
    except BaseException:
        os.close(fd);raise

def child_environment() -> dict:
    denied=re.compile(r"TOKEN|PASSWORD|SECRET|PASSPHRASE|CREDENTIAL|API.?HASH|(?:^|_)KEY(?:_|$)|AUTH_SOCK|ASKPASS|GLEXGRAM_",re.I)
    return {k:v for k,v in os.environ.items() if not denied.search(k)}

def execute(root: Path, plan: Plan) -> dict:
    if plan.provider!='local' or not plan.local_compatible: raise GlexBuildError('Build blocked: '+'; '.join(plan.blockers))
    old_umask=os.umask(0o077); lock_fd=None
    try:
        reports=root/'.glexbuild'/'reports'; private_dir(root,reports)
        if plan.system=='bazel':
            expected=root.parent/'.glexbuild-bazel-cache'/plan.cache_key
            if Path(plan.cache_path)!=expected:raise GlexBuildError('Unexpected Bazel cache location')
            private_dir(root.parent,expected)
        else:private_dir(root,Path(plan.cache_path))
        lock_fd=acquire_cache_lock(Path(plan.cache_path))
        stamp=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'-'+uuid.uuid4().hex[:8]
        results=[]; started=time.monotonic(); outcome=0
        for i,command in enumerate(plan.commands):
            logfile=reports/f'{stamp}.{i}.log'; begin=time.monotonic(); before=resource.getrusage(resource.RUSAGE_CHILDREN)
            command=list(command)
            trace=None;bep=None
            if plan.system=='bazel':
                trace=reports/f'{stamp}.{i}.profile.gz';bep=reports/f'{stamp}.{i}.bep.json';command.extend(['--profile='+str(trace),'--build_event_json_file='+str(bep)])
            with logfile.open('xb') as log:
                env=child_environment()
                if plan.system=='swiftpm':
                    modules=Path(plan.cache_path)/'module-cache';modules.mkdir(parents=True,exist_ok=True)
                    env['CLANG_MODULE_CACHE_PATH']=str(modules);env['SWIFTPM_MODULECACHE_OVERRIDE']=str(modules)
                p=subprocess.run(command,cwd=root,env=env,stdout=log,stderr=subprocess.STDOUT,check=False)
            after=resource.getrusage(resource.RUSAGE_CHILDREN)
            results.append({'tool':command[0],'exit_code':p.returncode,'seconds':round(time.monotonic()-begin,3),'cpu_seconds':round(after.ru_utime+after.ru_stime-before.ru_utime-before.ru_stime,3),'log':logfile.name,'test_evidence':local_test_evidence(logfile,plan.system) if plan.action=='test' else {'status':'not_run','count':None}})
            if trace is not None and trace.is_file():
                try:
                    metrics=analyze(trace,logfile,bep if bep is not None and bep.is_file() else None);profile_metrics=reports/f'{stamp}.{i}.profile.json';atomic_json(profile_metrics,metrics);results[-1]['profile_metrics']=profile_metrics.name
                except (ValueError,OSError) as exc:results[-1]['profile_metrics']='unverified'
            if p.returncode: outcome=p.returncode;break
        report={'schema':1,'run_id':stamp,'project':root.name,'system':plan.system,'action':plan.action,'fresh_output':plan.fresh_output,'profile':plan.profile,'provider':'local','cache_key':plan.cache_key,'elapsed_seconds':round(time.monotonic()-started,3),'status':'passed' if outcome==0 else 'failed','exit_code':outcome,'steps':results,'native_iOS_verified':False,'paid_cost_usd':0}
        atomic_json(reports/f'{stamp}.json',report);return report
    finally:
        if lock_fd is not None:os.close(lock_fd)
        os.umask(old_umask)
