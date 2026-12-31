from __future__ import annotations
import hashlib, json, os, platform, shutil
from dataclasses import dataclass, asdict
from pathlib import Path

LOCKS = ('Package.resolved','MODULE.bazel.lock','Podfile.lock','pubspec.lock','package-lock.json','yarn.lock','pnpm-lock.yaml','Cargo.lock')
MANIFESTS = ('Package.swift','MODULE.bazel','WORKSPACE','WORKSPACE.bazel','Podfile','pubspec.yaml','package.json','versions.json','.bazelversion','Makefile')
SYSTEMS = ('xcode','bazel','swiftpm','cocoapods','flutter','react-native','theos')

@dataclass(frozen=True)
class Profile:
    id: str
    platform: str
    arch: str
    xcode: str | None
    sdk: str | None
    build: str | None
    runner: str | None

def load_profiles():
    data=json.loads(Path(__file__).with_name('profiles.json').read_text())
    if data['schema']!=1: raise ValueError('Unsupported profile schema')
    result={}
    for row in data['profiles']:
        row=dict(row)
        if row['arch']=='native':row['arch']=platform.machine()
        p=Profile(**row)
        if p.id in result or p.platform not in ('Linux','Darwin') or p.arch not in ('arm64','aarch64','x86_64'):
            raise ValueError('Invalid or duplicate profile')
        if p.platform=='Darwin' and not all((p.xcode,p.sdk,p.build,p.runner)):
            raise ValueError('Native profiles require exact toolchain pins')
        result[p.id]=p
    return result

PROFILES=load_profiles()

class GlexBuildError(ValueError): pass

def project_root(path: str | Path) -> Path:
    try: p=Path(path).expanduser().resolve(strict=True)
    except OSError as e: raise GlexBuildError('Project path does not exist') from e
    if not p.is_dir(): raise GlexBuildError('Project path is not a directory')
    return p

def read_small(path: Path, limit=1_000_000) -> str:
    if path.is_symlink() or not path.is_file() or path.stat().st_size>limit: return ''
    return path.read_text(errors='replace')

def detect(root: Path) -> list[str]:
    result=[]
    if (root/'pubspec.yaml').is_file() and 'flutter:' in read_small(root/'pubspec.yaml'): result.append('flutter')
    try: pkg=json.loads(read_small(root/'package.json') or '{}')
    except (ValueError,TypeError): pkg={}
    if isinstance(pkg,dict) and any(isinstance(pkg.get(k),dict) and 'react-native' in pkg[k] for k in ('dependencies','devDependencies')): result.append('react-native')
    if any((root/x).is_file() for x in ('MODULE.bazel','WORKSPACE','WORKSPACE.bazel')): result.append('bazel')
    if (root/'Package.swift').is_file(): result.append('swiftpm')
    if (root/'Podfile').is_file(): result.append('cocoapods')
    elif any(x.is_dir() for pat in ('*.xcodeproj','*.xcworkspace') for x in root.glob(pat)): result.append('xcode')
    if 'THEOS' in read_small(root/'Makefile'): result.append('theos')
    return result

def inspect(root: Path) -> dict:
    locks={name:hashlib.sha256((root/name).read_bytes()).hexdigest() for name in LOCKS if (root/name).is_file() and not (root/name).is_symlink() and (root/name).stat().st_size<=32*1024*1024}
    manifests={name:hashlib.sha256((root/name).read_bytes()).hexdigest() for name in MANIFESTS if (root/name).is_file() and not (root/name).is_symlink() and (root/name).stat().st_size<=2*1024*1024}
    license_files=sorted(x.name for x in root.iterdir() if x.is_file() and x.name.upper().startswith(('LICENSE','COPYING','NOTICE')))
    return {'project':root.name,'systems':detect(root),'lockfiles':locks,'manifests':manifests,'license_files':license_files,'license_status':'manual_review_required' if license_files else 'not_found','native_test_status':'not_run'}

def bound_jobs() -> int:
    cpu=os.cpu_count() or 1
    if hasattr(os,'sched_getaffinity'): cpu=min(cpu,len(os.sched_getaffinity(0)))
    try:
        quota,period=Path('/sys/fs/cgroup/cpu.max').read_text().split();cpu=min(cpu,max(1,int(quota)//int(period)))
    except (OSError,ValueError,ZeroDivisionError):pass
    try: ram=os.sysconf('SC_PAGE_SIZE')*os.sysconf('SC_PHYS_PAGES')
    except (OSError,ValueError,AttributeError): ram=4*1024**3
    # Respect Linux container caps, not only host-installed RAM.
    for path in (Path('/sys/fs/cgroup/memory.max'),Path('/sys/fs/cgroup/memory/memory.limit_in_bytes')):
        try: ram=min(ram,int(path.read_text().strip()))
        except (OSError,ValueError): pass
    return max(1,min(cpu,8,ram//(2*1024**3)))

def profile_json(p: Profile) -> dict: return asdict(p)
