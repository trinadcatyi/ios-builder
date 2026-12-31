import gzip,json,tempfile,unittest
from pathlib import Path
from glexbuild.profiler import analyze,cache_processes,bep_metrics
class ProfileTests(unittest.TestCase):
    def test_numeric_only_and_critical_union(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'profile.gz';l=Path(d)/'bazel.log';data={'otherData':{'output_base':'/private/source'},'traceEvents':[{'ph':'M','name':'thread_name','pid':1,'tid':0,'args':{'name':'Critical Path'}},{'ph':'X','cat':'critical path','name':'PRIVATE TARGET','pid':1,'tid':0,'ts':0,'dur':2_000_000,'args':{'mnemonic':'SwiftCompile'}},{'ph':'X','cat':'critical path','name':'private file','pid':1,'tid':0,'ts':1_000_000,'dur':2_000_000,'args':{'mnemonic':'private-secret'}},{'ph':'X','cat':'action processing','name':'other private source','pid':1,'tid':4,'ts':0,'dur':3_500_000},{'ph':'X','cat':'private-source','name':'token','ts':2,'dur':10}]}
            with gzip.open(p,'wt') as f:json.dump(data,f)
            l.write_text('INFO: 100 processes: 30 disk cache hit, 10 remote cache hit, 60 local.\n');r=analyze(p,l);self.assertEqual(r['critical_path']['union_seconds'],3);self.assertEqual(r['critical_path']['sum_duration_seconds'],4);self.assertEqual(r['process_breakdowns'][0]['cached_process_share_pct'],40);self.assertNotIn('private',json.dumps(r));self.assertNotIn('SECRET',json.dumps(r))
    def test_bep_actual_cache_counter_semantics(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'events.json';p.write_text('\n'.join(json.dumps(x) for x in [{'id':{'buildMetrics':{}},'buildMetrics':{'actionSummary':{'actionsCreated':'10','actionsExecuted':'4','actionCacheStatistics':{'hits':6,'misses':4},'runnerCount':[{'name':'disk cache hit','count':2},{'name':'private-target','count':99}]},'timingMetrics':{'wallTimeInMs':'1000','criticalPathTime':'0.400s'}}},{'finished':{'exitCode':{'name':'SUCCESS'}}}]))
            r=bep_metrics(p);self.assertEqual(r['local_action_cache']['hit_rate_pct'],60);self.assertEqual(r['runner_counts'],{'disk cache hit':2});self.assertTrue(r['complete_metrics']);self.assertEqual(r['critical_path_seconds'],0.4);self.assertNotIn('private-target',json.dumps(r))
    def test_bep_missing_metrics(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'events.json';p.write_text('{"started":{}}\n{"partial"')
            self.assertFalse(bep_metrics(p)['complete_metrics'])
    def test_no_fake_critical_path(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'profile.json';p.write_text(json.dumps({'traceEvents':[{'ph':'X','cat':'action processing','ts':1,'dur':2}]}));r=analyze(p);self.assertFalse(r['critical_path']['reported_by_bazel']);self.assertIsNone(r['critical_path']['union_seconds'])
if __name__=='__main__':unittest.main()
