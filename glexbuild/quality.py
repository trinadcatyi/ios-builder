from __future__ import annotations
import json
from pathlib import Path
from .model import GlexBuildError

def assess(report: Path, require_native: bool=False):
    if report.is_symlink() or report.stat().st_size>100_000:raise GlexBuildError('Invalid report')
    r=json.loads(report.read_text());issues=[]
    if r.get('schema')!=1 or r.get('status')!='passed' or r.get('exit_code')!=0:issues.append('process did not pass')
    if r.get('action')!='test':issues.append('not a test invocation')
    evidence=[s.get('test_evidence',{}) for s in r.get('steps',[]) if isinstance(s,dict)]
    if not any(x.get('status')=='passed' and isinstance(x.get('count'),int) and x['count']>0 and x.get('failures')==0 for x in evidence):issues.append('no positive test-count evidence')
    # No trust in self-asserted JSON for native release: no native receipt adapter.
    if require_native:issues.append('native signed evidence adapter is not implemented')
    return {'scope':'native_ios' if require_native else 'local_test','passed':not issues,'issues':issues,'native_release_ready':False}
