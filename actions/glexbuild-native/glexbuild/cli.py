from __future__ import annotations
import argparse,json,sys,zipfile,platform,shutil,subprocess
from dataclasses import asdict
from pathlib import Path
from . import __version__
from .model import PROFILES,SYSTEMS,GlexBuildError,project_root,inspect,profile_json
from .planner import make_plan,check_local
from .executor import execute
from .ipa import audit
from .vault import transform
from .report import dashboard
from .release import checkpoint,verify
from .simulator import inventory,screenshot
from .quality import assess
from .profiler import analyze
from .cache import transfer,keygen
from .budget import github_private_budget
from .dependencies import inspect_dependencies

def output(value):print(json.dumps(value,indent=2,ensure_ascii=False,sort_keys=True))
def main(argv=None):
    p=argparse.ArgumentParser(prog='glexbuild',description='Local-first build planning and verified local builds; no automatic paid or remote job dispatch.')
    p.add_argument('--version',action='version',version=__version__);sub=p.add_subparsers(dest='command',required=True)
    i=sub.add_parser('inspect');i.add_argument('project')
    a=sub.add_parser('dependencies');a.add_argument('project');a.add_argument('--profile',choices=PROFILES,required=True)
    sub.add_parser('profiles'); d=sub.add_parser('doctor');d.add_argument('--profile',choices=PROFILES,required=True)
    for name in ('plan','build'):
        q=sub.add_parser(name);q.add_argument('project');q.add_argument('--profile',choices=PROFILES,required=True);q.add_argument('--system',choices=SYSTEMS);q.add_argument('--provider',choices=['local','github-private','github-public','codemagic','bitrise','azure'],default='local');q.add_argument('--scope',choices=['private','public-associated'],default='private');q.add_argument('--target');q.add_argument('--scheme');q.add_argument('--simulator-udid');q.add_argument('--fresh-output',action='store_true',help='Bazel: fresh output root, same persistent disk cache');q.add_argument('--action',choices=['build','test'],default='test')
    a=sub.add_parser('ipa');a.add_argument('file')
    a=sub.add_parser('budget');a.add_argument('--included',required=True);a.add_argument('--used',required=True);a.add_argument('--rate',required=True);a.add_argument('--job-seconds',required=True);a.add_argument('--reserve-minutes',default='10');a.add_argument('--observed-at',required=True);a.add_argument('--hard-stop',action='store_true')
    a=sub.add_parser('dashboard');a.add_argument('project');a.add_argument('output')
    a=sub.add_parser('checkpoint');a.add_argument('artifact');a.add_argument('output');a.add_argument('--version-id',required=True)
    a=sub.add_parser('verify');a.add_argument('artifact');a.add_argument('manifest')
    a=sub.add_parser('simulators');a.add_argument('--profile',choices=PROFILES,required=True)
    a=sub.add_parser('screenshot');a.add_argument('output');a.add_argument('--profile',choices=PROFILES,required=True);a.add_argument('--udid',required=True);a.add_argument('--display')
    a=sub.add_parser('quality');a.add_argument('report');a.add_argument('--require-native',action='store_true')
    a=sub.add_parser('profile');a.add_argument('trace');a.add_argument('--log');a.add_argument('--bep')
    a=sub.add_parser('cache-keygen');a.add_argument('keyfile')
    a=sub.add_parser('cache');a.add_argument('operation',choices=['seal','restore']);a.add_argument('project');a.add_argument('artifact');a.add_argument('--keyfile',required=True);a.add_argument('--profile',choices=PROFILES,required=True);a.add_argument('--target',required=True);a.add_argument('--project-id',required=True);a.add_argument('--revision',required=True)
    v=sub.add_parser('vault');v.add_argument('operation',choices=['seal','open']);v.add_argument('source');v.add_argument('destination');g=v.add_mutually_exclusive_group(required=True);g.add_argument('--recipient');g.add_argument('--identity')
    args=p.parse_args(argv)
    try:
        if args.command=='inspect':output(inspect(project_root(args.project)))
        elif args.command=='dependencies':
            result=inspect_dependencies(project_root(args.project),args.profile);output(result);return 0 if result['passed'] else 1
        elif args.command=='profiles':output([profile_json(x) for x in PROFILES.values()])
        elif args.command=='doctor':
            profile=PROFILES[args.profile];issues=check_local(profile);output({'profile':profile_json(profile),'compatible':not issues,'issues':issues,'tools':{x:bool(shutil.which(x)) for x in ('swift','bazel','xcodebuild','xcrun','pod','flutter','node','make','age')}});return 1 if issues else 0
        elif args.command=='ipa':output(audit(Path(args.file)))
        elif args.command=='budget':
            result=github_private_budget(args.included,args.used,args.rate,args.job_seconds,args.reserve_minutes,args.observed_at,args.hard_stop);output(result);return 0 if result['fits_observed_quota'] else 1
        elif args.command=='dashboard':output(dashboard(project_root(args.project),Path(args.output)))
        elif args.command=='checkpoint':output(checkpoint(Path(args.artifact),args.version_id,Path(args.output)))
        elif args.command=='verify':output(verify(Path(args.artifact),Path(args.manifest)))
        elif args.command=='simulators':output(inventory(args.profile))
        elif args.command=='screenshot':output(screenshot(args.profile,args.udid,args.output,args.display))
        elif args.command=='profile':output(analyze(Path(args.trace),Path(args.log) if args.log else None,Path(args.bep) if args.bep else None))
        elif args.command=='cache-keygen':output(keygen(Path(args.keyfile)))
        elif args.command=='cache':output(transfer(project_root(args.project),args.profile,args.target,args.project_id,args.revision,Path(args.keyfile),Path(args.artifact),args.operation))
        elif args.command=='quality':
            result=assess(Path(args.report),args.require_native);output(result);return 0 if result['passed'] else 1
        elif args.command=='vault':
            if (args.operation=='seal') != bool(args.recipient):raise GlexBuildError('seal requires recipient; open requires identity')
            output(transform(Path(args.source),Path(args.destination),recipient=args.recipient,identity=Path(args.identity) if args.identity else None))
        else:
            root=project_root(args.project);plan=make_plan(root,args.profile,args.provider,args.scope,args.system,args.target,args.scheme,args.action,args.simulator_udid,args.fresh_output)
            if args.command=='plan':output(asdict(plan))
            else:
                result=execute(root,plan);output(result);return 0 if result['exit_code']==0 else 1
        return 0
    except (GlexBuildError,OSError,zipfile.BadZipFile,ValueError,subprocess.SubprocessError) as e:
        print(f'glexbuild: {e}',file=sys.stderr);return 2
