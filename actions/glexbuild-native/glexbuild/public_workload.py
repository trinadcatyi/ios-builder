"""Build publicly tracked, repository-associated native projects only.

No repo URL, secret, encrypted private payload, arbitrary command or private
checkout is accepted. Raw build logs remain local to the job.
"""
from __future__ import annotations
import argparse, json, os, re, subprocess, sys
from pathlib import Path
from .model import GlexBuildError, PROFILES
from .native_preflight import verify
from .planner import make_plan
from .executor import execute
from .simulator import inventory

def project_in_checkout(root: Path, project: str) -> Path:
    if not re.fullmatch(r'projects/[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*',project):
        raise GlexBuildError('Only a committed project under projects/ is supported')
    root=root.resolve(strict=True)
    target=root
    for part in project.split('/'):
        target=target/part
        if target.is_symlink(): raise GlexBuildError('Symlink project paths forbidden')
    if not target.is_dir(): raise GlexBuildError('Public project is not present')
    tree=subprocess.run(['git','-C',str(root),'ls-tree','-r','-z','HEAD','--',project+'/'],
                        capture_output=True,check=True,timeout=15).stdout
    rows=tree.split(b'\0')
    files=[]
    for line in rows:
        if not line: continue
        metadata, name=line.split(b'\t',1)
        if not metadata.startswith((b'100644 blob ',b'100755 blob ')):
            raise GlexBuildError('Only ordinary tracked project files are allowed')
        files.append(name)
    if not files: raise GlexBuildError('No committed source files')
    # Ignored or untracked files are not authorized merely because status is
    # clean. Reject extra local files and symlinked directories as well.
    actual=set()
    for directory, dirs, names in os.walk(target,followlinks=False):
        base=Path(directory)
        if any((base/d).is_symlink() for d in dirs):
            raise GlexBuildError('Symlink directory forbidden')
        for name in names:
            path=base/name
            if path.is_symlink() or not path.is_file():
                raise GlexBuildError('Unsafe local project entry')
            actual.add(os.fsencode(path.relative_to(root).as_posix()))
    if set(files)!=actual:
        raise GlexBuildError('Local files differ from tracked public project')
    # Refuse any untracked/modified project files before launching compiler.
    if subprocess.run(['git','-C',str(root),'status','--porcelain','--untracked-files=all','--',project+'/'],
                      capture_output=True,check=True,timeout=15).stdout:
        raise GlexBuildError('Project checkout must be clean')
    return target

def select_simulator(devices, requested=None):
    phones=[d for d in devices if d.get('name','').startswith('iPhone') and
            re.fullmatch(r'[0-9A-Fa-f]{8}(?:-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}',d.get('udid',''))]
    if requested:
        choices=[d for d in phones if d['udid'].lower()==requested.lower()]
        if len(choices)!=1:raise GlexBuildError('Requested simulator not present on pinned runtime')
        return choices[0]['udid']
    if not phones:raise GlexBuildError('No iPhone simulator on pinned runtime')
    return sorted(phones,key=lambda d:(d.get('state')!='Booted',d['name'],d['udid']))[0]['udid']

def main(argv=None):
    parser=argparse.ArgumentParser()
    parser.add_argument('--profile',choices=['xcode-27.1-arm64','xcode-26.6-intel'],required=True)
    parser.add_argument('--project',required=True)
    parser.add_argument('--action',choices=['build','test'],required=True)
    parser.add_argument('--system',choices=['xcode','bazel','swiftpm'],required=True)
    parser.add_argument('--target')
    parser.add_argument('--scheme')
    parser.add_argument('--simulator-udid')
    a=parser.parse_args(argv)
    try:
        root=Path(os.environ['GITHUB_WORKSPACE'])
        project=project_in_checkout(root,a.project)
        toolchain=verify(a.profile)
        os.environ['DEVELOPER_DIR']=toolchain['developer_dir']
        udid=a.simulator_udid or None
        if a.system=='xcode' and a.action=='test':
            udid=select_simulator(inventory(a.profile)['devices'],udid)
        plan=make_plan(project,a.profile,provider='local',scope='public-associated',system=a.system,target=a.target or None,scheme=a.scheme or None,action=a.action,simulator_udid=udid)
        result=execute(project,plan)
        print(json.dumps({'system':plan.system,'profile':a.profile,'action':a.action,
              'process_exit':result['exit_code'],'elapsed_seconds':result['elapsed_seconds'],
              'native_iOS_verified':False,'scope':'public-associated project process only'},sort_keys=True))
        return 0 if result['exit_code']==0 else 1
    except (KeyError, OSError, ValueError, subprocess.SubprocessError):
        print('Native workload rejected or unavailable; inspect project and exact profile.',file=sys.stderr)
        return 2
if __name__=='__main__':sys.exit(main())
