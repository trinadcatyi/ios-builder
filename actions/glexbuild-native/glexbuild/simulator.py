from __future__ import annotations
import json,subprocess,re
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

from .simulator_capture import capture,primary_display as _primary_display,CaptureError

def primary_display(stderr: str):
    try:return _primary_display(stderr)
    except CaptureError as err:raise GlexBuildError(str(err)) from err

def screenshot(profile_id: str, udid: str, output, display: str | None=None):
    if not re.fullmatch(r"[0-9A-Fa-f]{8}(?:-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}",udid):raise GlexBuildError("A concrete simulator UDID is required")
    if display is not None and not re.fullmatch(r"\d+",display):raise GlexBuildError("Invalid simulator display identifier")
    devices=inventory(profile_id)["devices"]
    if not any(d["udid"].lower()==udid.lower() and d["state"]=="Booted" for d in devices):
        raise GlexBuildError("Requested simulator is not booted on the pinned runtime")
    try:return {"profile":profile_id,**capture(udid,output,display)}
    except CaptureError as err:raise GlexBuildError(str(err)) from err
