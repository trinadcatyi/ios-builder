"""Read bounded Bazel Chrome Trace Profile and report numeric, non-identifying metrics."""
from __future__ import annotations
import gzip, json, math, re
from collections import defaultdict
from pathlib import Path
from .model import GlexBuildError
MAX_PROFILE=128*1024*1024
SAFE_CATEGORIES={'action processing','action execution','action check','action cache','action cache check','remote execution','remote cache check','local action execution','package creation','skyframe evaluation','build phase marker','gc notification','critical path','critical path component','spawn','sandbox creation','dependency checking','remote cache download','remote cache upload','local execution'}
CACHE_TYPES={'disk cache hit','remote cache hit','internal','local','darwin-sandbox','linux-sandbox','processwrapper-sandbox','sandboxed','worker','remote'}

def numeric(value):
    return (isinstance(value,int) and not isinstance(value,bool)) or (isinstance(value,float) and math.isfinite(value))

def union_duration(intervals):
    if not intervals:return 0
    merged=0; start,end=sorted(intervals)[0]
    for a,b in sorted(intervals)[1:]:
        if a>end:merged+=end-start;start,end=a,b
        elif b>end:end=b
    return merged+end-start

def load_trace(path: Path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size>MAX_PROFILE:raise GlexBuildError('Invalid or oversized profile')
    with path.open('rb') as f: magic=f.read(2)
    opener=gzip.open if magic==b'\x1f\x8b' else open
    with opener(path,'rb') as f:raw=f.read(MAX_PROFILE+1)
    if len(raw)>MAX_PROFILE:raise GlexBuildError('Expanded profile exceeds bound')
    data=json.loads(raw); events=data.get('traceEvents') if isinstance(data,dict) else None
    if not isinstance(events,list) or len(events)>2_000_000:raise GlexBuildError('Invalid trace event collection')
    return events

def cache_processes(log: Path):
    rows=[]
    if log.is_symlink() or not log.is_file() or log.stat().st_size>MAX_PROFILE:raise GlexBuildError('Invalid log size')
    pattern=re.compile(r'INFO: (\d+) processes: (.*)')
    with log.open(errors='replace') as f:
        for line in f:
            if not (m:=pattern.search(line)):continue
            total=int(m[1]);counts={}
            for n,kind in re.findall(r'(\d+) ([A-Za-z -]+?)(?:,|\.|$)',m[2]):
                k=kind.strip()
                if k in CACHE_TYPES:counts[k]=counts.get(k,0)+int(n)
            if sum(counts.values())>total:continue
            hit=sum(counts.get(k,0) for k in ('disk cache hit','remote cache hit'))
            rows.append({'total_processes':total,'known_counts':counts,'cached_processes':hit,'cached_process_share_pct':round(100*hit/total,3) if total and counts else None,'fully_categorized':sum(counts.values())==total})
    return rows

def uint(value):
    if isinstance(value,str) and re.fullmatch(r"[0-9]{1,19}",value):value=int(value)
    return value if isinstance(value,int) and not isinstance(value,bool) and 0<=value<=2**63-1 else None

def bep_metrics(path: Path):
    """Bazel 9.2 BuildMetrics NDJSON; local action cache and runner counts are different measures."""
    if path.is_symlink() or not path.is_file() or path.stat().st_size>MAX_PROFILE:raise GlexBuildError('Invalid or oversized BEP')
    metrics=None;finished=None
    with path.open('rb') as f:
        for line in f:
            if len(line)>16*1024*1024:raise GlexBuildError('BEP event too large')
            try:event=json.loads(line)
            except ValueError:continue # a killed compiler can leave one partial trailing event
            if not isinstance(event,dict):continue
            if isinstance(event.get('buildMetrics'),dict):metrics=event['buildMetrics']
            if isinstance(event.get('finished'),dict):
                ex=event['finished'].get('exitCode');finished=uint(ex.get('code',0)) if isinstance(ex,dict) else None
    if metrics is None:return {'complete_metrics':False,'exit_code':finished}
    result={'complete_metrics':finished is not None,'exit_code':finished,'local_action_cache':None,'runner_counts':{},'timing_ms':{},'actions':{}}
    summary=metrics.get('actionSummary',{})
    if isinstance(summary,dict):
        for name in ('actionsCreated','actionsExecuted'):
            if (n:=uint(summary.get(name))) is not None:result['actions'][name]=n
        ac=summary.get('actionCacheStatistics')
        if isinstance(ac,dict):
            hits,misses=uint(ac.get('hits',0)),uint(ac.get('misses',0))
            if hits is not None and misses is not None:
                result['local_action_cache']={'hits':hits,'misses':misses,'hit_rate_pct':round(100*hits/(hits+misses),3) if hits+misses else None}
        allowed=CACHE_TYPES|{'total','disk cache','remote cache'}
        for row in summary.get('runnerCount',[]) if isinstance(summary.get('runnerCount',[]),list) else []:
            if isinstance(row,dict) and isinstance(row.get('name'),str) and row['name'] in allowed and (n:=uint(row.get('count'))) is not None:
                result['runner_counts'][row['name']]=result['runner_counts'].get(row['name'],0)+n
    timing=metrics.get('timingMetrics',{})
    if isinstance(timing,dict):
        for name in ('wallTimeInMs','cpuTimeInMs','analysisPhaseTimeInMs','executionPhaseTimeInMs','actionsExecutionStartInMs'):
            if (n:=uint(timing.get(name))) is not None:result['timing_ms'][name]=n
        cp=timing.get('criticalPathTime')
        if isinstance(cp,str) and re.fullmatch(r'[0-9]+(?:\.[0-9]{1,9})?s',cp):
            result['critical_path_seconds']=float(cp[:-1])
    result['note']='Local action-cache hit rate counts hits/(hits+misses); disk/remote runner counts are separate, not summed into it.'
    return result

def analyze(path: Path, log: Path|None=None, bep: Path|None=None):
    events=load_trace(path)
    critical_threads={(e.get('pid'),e.get('tid')) for e in events if isinstance(e,dict) and e.get('ph')=='M' and e.get('name')=='thread_name' and isinstance(e.get('args'),dict) and e['args'].get('name')=='Critical Path' and numeric(e.get('pid')) and numeric(e.get('tid'))}
    durations=defaultdict(list); critical=[]; critical_mnemonic=defaultdict(float); earliest=None; latest=None
    for e in events:
        if not isinstance(e,dict) or e.get('ph')!='X':continue
        ts,d=e.get('ts'),e.get('dur')
        if not numeric(ts) or not numeric(d) or d<0 or abs(ts)>1e16 or d>1e16:continue
        end=ts+d;earliest=ts if earliest is None else min(earliest,ts);latest=end if latest is None else max(latest,end)
        cat=e.get('cat');cat=cat if isinstance(cat,str) and cat in SAFE_CATEGORIES else 'other'
        durations[cat].append(d)
        # Bazel documents Critical Path metadata row, not all overlapping action events.
        pid,tid=e.get('pid'),e.get('tid')
        if numeric(pid) and numeric(tid) and (pid,tid) in critical_threads:
            critical.append((ts,end))
            args=e.get('args',{});mn=args.get('mnemonic') if isinstance(args,dict) else None
            allowed={'SwiftCompile','CppCompile','CppLink','ObjcCompile','ObjcLink','MetalCompile','MetalLink','Genrule','SwiftEmitModule','ProcessInfoPlist','AssetCatalogCompile','LinkBinary','Rustc'}
            key=mn if isinstance(mn,str) and mn in allowed else 'other';critical_mnemonic[key]+=d
    result={'schema':1,'trace_event_count':len(events),'complete_event_count':sum(len(v) for v in durations.values()),'trace_span_seconds':round((latest-earliest)/1e6,6) if earliest is not None else None,'critical_path':{'reported_by_bazel':bool(critical_threads and critical),'action_blocks':len(critical),'union_seconds':round(union_duration(critical)/1e6,6) if critical else None,'sum_duration_seconds':round(sum(b-a for a,b in critical)/1e6,6) if critical else None,'mnemonic_work_seconds':{k:round(v/1e6,6) for k,v in sorted(critical_mnemonic.items())}},'category_work_seconds':{k:round(sum(v)/1e6,6) for k,v in sorted(durations.items())},'note':'Category elapsed work overlaps; not wall time. Cache process share is not action-cache hit rate. No source paths, arbitrary target names or raw traces exported.'}
    if log is not None:result['process_breakdowns']=cache_processes(log)
    if bep is not None:result['build_event_metrics']=bep_metrics(bep)
    return result
