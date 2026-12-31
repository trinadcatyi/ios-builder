from __future__ import annotations
import hashlib,json,platform,shutil,subprocess,re,uuid
from dataclasses import dataclass,asdict
from pathlib import Path
from .model import PROFILES, SYSTEMS, Profile, GlexBuildError, detect, inspect, bound_jobs

@dataclass(frozen=True)
class Plan:
    system: str
    action: str
    fresh_output: bool
    profile: str
    host: dict
    provider: str
    cache_key: str
    cache_path: str
    jobs: int
    commands: list[list[str]]
    local_compatible: bool
    blockers: list[str]
    budget: dict


def provider_guard(provider: str, scope: str) -> dict:
    # A planning tool cannot prove hosted quota or authorize spending. Public
    # infrastructure only builds its own public project; no private-workload relay.
    if provider=='github-public' and scope!='public-associated': raise GlexBuildError('Public hosted runner requires its own associated public project; private workloads are not dispatched')
    return {'max_paid_cost_usd':0,'remote_dispatch_supported':False,'provider':provider,'scope':scope,'status':'local_only' if provider=='local' else 'plan_only_quota_unverified'}

def check_local(profile: Profile) -> list[str]:
    if platform.system()!=profile.platform or platform.machine()!=profile.arch:
        return [f'Requires {profile.platform}/{profile.arch}, actual {platform.system()}/{platform.machine()}']
    if not profile.xcode: return []
    if not shutil.which('xcodebuild') or not shutil.which('xcrun'): return ['Xcode command line tools unavailable']
    try:
        version=subprocess.run(['xcodebuild','-version'],capture_output=True,text=True,timeout=10,check=True).stdout.splitlines()
        sdk=subprocess.run(['xcrun','--sdk','iphonesimulator','--show-sdk-version'],capture_output=True,text=True,timeout=10,check=True).stdout.strip()
    except (OSError,subprocess.SubprocessError): return ['Xcode preflight failed']
    if version[:2] != [f'Xcode {profile.xcode}',f'Build version {profile.build}'] or sdk!=profile.sdk: return ['Selected Xcode / SDK does not match pinned profile']
    return []

def make_plan(root: Path, profile_id: str, provider='local', scope='private', system=None, target=None, scheme=None, action='test',simulator_udid=None,fresh_output=False) -> Plan:
    if profile_id not in PROFILES: raise GlexBuildError('Unknown profile')
    p=PROFILES[profile_id]; budget=provider_guard(provider,scope)
    found=detect(root)
    if system is None:
        if len(found)!=1: raise GlexBuildError('No unambiguous build system; select --system explicitly after inspection')
        system=found[0]
    if system not in SYSTEMS or system not in found: raise GlexBuildError('Build system was not detected at this project root')
    if action not in ('build','test'): raise GlexBuildError('Unknown action')
    if fresh_output and system!='bazel':raise GlexBuildError('Fresh output root is currently supported for Bazel only')
    if system not in ('swiftpm','bazel') and not p.xcode: raise GlexBuildError('Selected system requires a native macOS profile')
    inputs=inspect(root);locks=inputs['lockfiles'];manifests=inputs['manifests']
    tool={'swiftpm':'swift','bazel':'bazel','xcode':'xcodebuild','cocoapods':'xcodebuild','react-native':'xcodebuild','flutter':'flutter','theos':'make'}[system]
    identity=None
    if provider=='local' and shutil.which(tool):
        executable=Path(shutil.which(tool)).resolve();st=executable.stat();identity={'path':str(executable),'size':st.st_size,'mtime_ns':st.st_mtime_ns}
    # Dependency and environment identity are stable across edited source files.
    material=json.dumps({'project':str(root),'system':system,'profile':asdict(p),'locks':locks,'manifests':manifests,'local_tool':identity},sort_keys=True,separators=(',',':')).encode()
    key=hashlib.sha256(material).hexdigest()
    # Bazel 9 rejects repo-contents cache inside its own main repository.
    cache=(root.parent/'.glexbuild-bazel-cache'/key) if system=='bazel' else (root/'.glexbuild'/'cache'/key)
    jobs=bound_jobs(); commands=[]; blockers=check_local(p) if provider=='local' else ['Remote execution is not implemented; verify entitlement, quota and runner availability separately']
    if system=='swiftpm': commands=[['swift',action,'--scratch-path',str(cache/'swiftpm'),'--cache-path',str(cache/'swiftpm-downloads'),'--config-path',str(cache/'swiftpm-config'),'--security-path',str(cache/'swiftpm-security'),'--jobs',str(jobs)]]
    elif system=='bazel':
        if not target or not target.startswith('//') or '\n' in target: raise GlexBuildError('Bazel requires an explicit //target')
        user_root=cache/('bazel-user-fresh-'+uuid.uuid4().hex if fresh_output else 'bazel-user')
        startup=['bazel',f'--output_user_root={user_root}']
        system_ca=Path('/etc/ssl/certs/java/cacerts')
        if p.platform=='Linux' and provider=='local' and system_ca.is_file():
            # Use the host's maintained Java trust roots; do not disable TLS
            # verification or accept arbitrary registries/certificates.
            startup.append(f'--host_jvm_args=-Djavax.net.ssl.trustStore={system_ca}')
        commands=[startup+[action,target,f'--disk_cache={cache/"bazel-disk"}',f'--jobs={jobs}']]
        if (root/'MODULE.bazel.lock').is_file(): commands[0].append('--lockfile_mode=error')
        if p.xcode: commands[0].append('--ios_multi_cpus='+('sim_arm64' if p.arch=='arm64' else 'x86_64'))
        if action=='test': commands[0].append('--nocache_test_results')
    elif system in ('xcode','cocoapods','react-native'):
        if not scheme or scheme.startswith('-') or '\n' in scheme: raise GlexBuildError('Explicit Xcode scheme required')
        base=root/'ios' if system=='react-native' else root
        containers=sorted(base.glob('*.xcworkspace')) or sorted(base.glob('*.xcodeproj'))
        if len(containers)!=1: raise GlexBuildError('Exactly one Xcode container required; select a specific project root')
        container=containers[0]; flag='-workspace' if container.suffix=='.xcworkspace' else '-project'
        if system in ('cocoapods','react-native') and flag!='-workspace': blockers.append('Install/resolve dependencies using the authorized project workflow first; workspace missing')
        destination='generic/platform=iOS Simulator'
        if simulator_udid is not None:
            if not re.fullmatch(r'[0-9A-Fa-f]{8}-(?:[0-9A-Fa-f]{4}-){3}[0-9A-Fa-f]{12}',simulator_udid):raise GlexBuildError('Invalid simulator UDID')
            destination='platform=iOS Simulator,id='+simulator_udid
        elif action=='test': blockers.append('Select an actual simulator UDID before native XCTest; generic destination cannot run UI tests')
        commands=[['xcodebuild',flag,str(container),'-scheme',scheme,'-derivedDataPath',str(cache/'derived-data'),'-jobs',str(jobs),'-destination',destination,action]]
    elif system=='flutter': commands=[['flutter','test']] if action=='test' else [['flutter','build','ios','--simulator','--debug']]
    elif system=='theos':
        if action=='test': raise GlexBuildError('Theos tests require an explicit project-owned test target')
        commands=[['make',f'-j{jobs}','package']]
    if provider=='local' and commands and not shutil.which(commands[0][0]): blockers.append('Missing tool: '+commands[0][0])
    return Plan(system,action,fresh_output,p.id,asdict(p),provider,key,str(cache),jobs,commands,not blockers,blockers,budget)
