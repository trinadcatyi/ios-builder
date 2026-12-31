"""Exact native toolchain preflight. No remote dispatch, source reads, or secrets."""
from __future__ import annotations
import argparse, json, os, platform, subprocess, sys
from pathlib import Path
from .model import PROFILES, bound_jobs, GlexBuildError


def select_developer(profile, applications=Path('/Applications')):
    for name in (f'Xcode-{profile.xcode}.app', f'Xcode_{profile.xcode}.app'):
        path=applications/name/'Contents'/'Developer'
        if path.is_dir():return path
    raise GlexBuildError('Pinned Xcode installation unavailable')


def verify(profile_id, *, applications=Path('/Applications'), host=None, run=subprocess.run):
    p=PROFILES.get(profile_id)
    if p is None or p.platform!='Darwin':raise GlexBuildError('Unknown native profile')
    if (host or (platform.system(),platform.machine()))!=(p.platform,p.arch):raise GlexBuildError('Runner OS or architecture mismatch')
    path=select_developer(p,applications)
    # The preflight requires only normal tool discovery and temporary paths.
    # Do not forward caller secrets to the child tool processes.
    env={k:os.environ[k] for k in ('PATH','HOME','TMPDIR','LANG','LC_ALL') if k in os.environ}
    env['DEVELOPER_DIR']=str(path)
    def call(args):
        return run(args,env=env,capture_output=True,text=True,timeout=15,check=True).stdout.strip()
    try:
        v=call(['xcodebuild','-version']).splitlines()
        sim=call(['xcrun','--sdk','iphonesimulator','--show-sdk-version'])
        device=call(['xcrun','--sdk','iphoneos','--show-sdk-version'])
    except (OSError,subprocess.SubprocessError) as e:raise GlexBuildError('Xcode or SDK verification failed') from e
    if v!=[f'Xcode {p.xcode}',f'Build version {p.build}'] or sim!=p.sdk or device!=p.sdk:raise GlexBuildError('Pinned Xcode build or SDK mismatch')
    return {'profile':p.id,'architecture':p.arch,'xcode':p.xcode,'xcode_build':p.build,'simulator_sdk':sim,'device_sdk':device,'developer_dir':str(path),'suggested_jobs':bound_jobs(),'native_application_tests_run':False}


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--profile',required=True);a=parser.parse_args()
    try: result=verify(a.profile)
    except GlexBuildError as e:
        print(f'GlexBuild preflight failed: {e}',file=sys.stderr);return 2
    print(json.dumps(result,sort_keys=True))
    return 0
if __name__=='__main__':sys.exit(main())
