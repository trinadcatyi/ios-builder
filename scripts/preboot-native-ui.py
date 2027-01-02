#!/usr/bin/env python3
"""Prepare a single real CI simulator for a UI XCTest. Never modifies account data."""
import json, os, pathlib, re, subprocess, sys

UUID=re.compile(r'[0-9A-Fa-f]{8}(?:-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}')

def setup(udid,rc,execute=subprocess.run):
    if not UUID.fullmatch(udid): raise ValueError('invalid simulator UUID')
    if not rc.is_file() or rc.is_symlink(): raise ValueError('invalid Bazel configuration')
    result=execute(['xcrun','simctl','list','devices','available','-j'],check=True,capture_output=True,timeout=20)
    state=json.loads(result.stdout)
    devices=[x for group in state['devices'].values() for x in group if x.get('udid')==udid and x.get('isAvailable')]
    if len(devices)!=1: raise ValueError('selected CI simulator unavailable')
    if devices[0]['state']!='Booted':
        if devices[0]['state']!='Shutdown': raise ValueError('unexpected simulator state')
        execute(['xcrun','simctl','boot',udid],check=True,timeout=120)
    execute(['xcrun','simctl','bootstatus',udid,'-b'],check=True,timeout=420)
    # Only write these flags after an actual successful bootstatus.
    args=f'\ntest --test_arg=--destination=platform=ios_simulator,id={udid}\ntest --test_env=STARTUP_TIMEOUT_SEC=420\ntest --test_timeout=1200\n'
    with rc.open('a') as f: f.write(args)
    print('Selected native simulator boot complete; explicit XCTest destination configured.')

if __name__=='__main__':
    if len(sys.argv)!=3 or os.uname().sysname!='Darwin' or os.environ.get('GITHUB_REPOSITORY')!='trinadcatyi/ios-builder': raise SystemExit('approved macOS CI runner required')
    setup(sys.argv[1],pathlib.Path(sys.argv[2]))
