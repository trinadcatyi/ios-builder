from __future__ import annotations
import json
from pathlib import Path
from .model import GlexBuildError

def successful_test(evidence):
    return (isinstance(evidence,dict) and evidence.get('status')=='passed'
            and type(evidence.get('count')) is int and evidence['count']>0
            and type(evidence.get('failures')) is int and evidence['failures']==0)

def assess(report: Path, require_native: bool=False):
    if report.is_symlink() or not report.is_file() or report.stat().st_size>100_000:
        raise GlexBuildError('Invalid report')
    r=json.loads(report.read_text())
    if not isinstance(r,dict):
        raise GlexBuildError('Invalid report object')
    issues=[]
    if type(r.get('schema')) is not int or r['schema']!=1 or r.get('status')!='passed' or type(r.get('exit_code')) is not int or r['exit_code']!=0:
        issues.append('process did not pass')
    if r.get('action')!='test':
        issues.append('not a test invocation')
    steps=r.get('steps')
    if not isinstance(steps,list) or not steps:
        issues.append('missing test steps')
    else:
        for i,s in enumerate(steps,1):
            if (not isinstance(s,dict) or type(s.get('exit_code')) is not int or s['exit_code']!=0
                    or not successful_test(s.get('test_evidence'))):
                issues.append(f'test step {i} missing successful positive-count evidence')
    # A self-asserted JSON report cannot establish native release readiness.
    if require_native:
        issues.append('native signed evidence adapter is not implemented')
    return {'scope':'native_ios' if require_native else 'local_test','passed':not issues,'issues':issues,'native_release_ready':False}
