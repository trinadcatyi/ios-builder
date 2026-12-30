from __future__ import annotations
import json,subprocess
from .model import PROFILES,GlexBuildError
from .planner import check_local

def inventory(profile_id: str):
    p=PROFILES[profile_id];issues=check_local(p)
    if not p.xcode or issues:raise GlexBuildError('Simulator requires matching native Xcode: '+('; '.join(issues) or 'use Xcode profile'))
    raw=subprocess.run(['xcrun','simctl','list','devices','available','-j'],capture_output=True,check=True,text=True,timeout=20)
    data=json.loads(raw.stdout);runtime='iOS-'+p.sdk.replace('.','-');devices=[]
    for key,items in data['devices'].items():
        if key.endswith('.'+runtime):
            devices += [{'name':x['name'],'udid':x['udid'],'state':x['state']} for x in items if x.get('isAvailable',True)]
    return {'profile':profile_id,'runtime':p.sdk,'devices':devices,'app_tested':False}
