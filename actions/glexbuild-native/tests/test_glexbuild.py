import contextlib,io,json,os,plistlib,struct,subprocess,tempfile,unittest,zipfile
from pathlib import Path
from glexbuild.model import detect,inspect,GlexBuildError,PROFILES
from glexbuild.planner import make_plan,provider_guard
from glexbuild.ipa import audit
from glexbuild.report import dashboard
from glexbuild.release import checkpoint,verify
from glexbuild.quality import assess
from glexbuild.executor import private_dir,child_environment,acquire_cache_lock
from unittest.mock import patch
from glexbuild.cli import main
class Tests(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
    def tearDown(self):self.tmp.cleanup()
    def test_detect_all(self):
        files={'Package.swift':'','MODULE.bazel':'','Podfile':'','pubspec.yaml':'dependencies:\n  flutter:\n','package.json':'{"dependencies":{"react-native":"1"}}','Makefile':'include $(THEOS)/makefiles/common.mk'}
        for name,value in files.items():(self.root/name).write_text(value)
        self.assertEqual(set(detect(self.root)),{'swiftpm','bazel','cocoapods','flutter','react-native','theos'})
        with self.assertRaises(GlexBuildError):make_plan(self.root,'linux-local')
        (self.root/'Podfile').unlink();(self.root/'Example.xcodeproj').mkdir();self.assertIn('xcode',detect(self.root))
    def test_cache_identity(self):
        (self.root/'MODULE.bazel').write_text('');lock=self.root/'MODULE.bazel.lock';lock.write_text('1')
        a=make_plan(self.root,'xcode-27.1-arm64','github-private',target='//a:b');b=make_plan(self.root,'xcode-26.6-intel','github-private',target='//a:b')
        self.assertNotEqual(a.cache_key,b.cache_key);self.assertFalse(Path(a.cache_path).is_relative_to(self.root));self.assertIn('--ios_multi_cpus=x86_64',b.commands[0]);self.assertIn('--nocache_test_results',b.commands[0]);self.assertFalse(b.local_compatible)
        (self.root/'example.swift').write_text('change');self.assertEqual(a.cache_key,make_plan(self.root,'xcode-27.1-arm64','github-private',target='//a:b').cache_key)
        lock.write_text('2');self.assertNotEqual(a.cache_key,make_plan(self.root,'xcode-27.1-arm64','github-private',target='//a:b').cache_key)
    def test_bazel_fresh_output_same_disk_cache(self):
        (self.root/'MODULE.bazel').touch();a=make_plan(self.root,'linux-local',system='bazel',target='//a:b');b=make_plan(self.root,'linux-local',system='bazel',target='//a:b',fresh_output=True)
        self.assertEqual(a.cache_key,b.cache_key);self.assertNotEqual(a.commands[0][1],b.commands[0][1]);self.assertIn('bazel-user-fresh-',b.commands[0][1]);self.assertEqual(next(x for x in a.commands[0] if x.startswith('--disk_cache=')),next(x for x in b.commands[0] if x.startswith('--disk_cache=')))
    def test_budget_guard(self):
        with self.assertRaises(GlexBuildError):provider_guard('github-public','private')
        self.assertFalse(provider_guard('github-public','public-associated')['remote_dispatch_supported'])
        self.assertEqual(provider_guard('local','private')['max_paid_cost_usd'],0)
    def test_ipa_good_and_unsafe(self):
        p=self.root/'test.ipa';info={'CFBundleExecutable':'App','CFBundleIdentifier':'test.local.app','CFBundleVersion':'1'}
        with zipfile.ZipFile(p,'w') as z:z.writestr('Payload/App.app/Info.plist',plistlib.dumps(info));z.writestr('Payload/App.app/App',b'\xcf\xfa\xed\xfe'+struct.pack('<I',0x100000c)+b'\x00'*32)
        r=audit(p);self.assertEqual(r['architectures'],['arm64']);self.assertFalse(r['signature_verified'])
        with zipfile.ZipFile(p,'a') as z:z.writestr('../evil','no')
        with self.assertRaises(GlexBuildError):audit(p)
    def test_dashboard_escape(self):
        d=self.root/'.glexbuild/reports';d.mkdir(parents=True);(d/'test.json').write_text(json.dumps({'run_id':'<script>','system':'swiftpm','profile':'linux-local','status':'passed','elapsed_seconds':1.2,'cache_key':'123'}));out=self.root/'index.html';self.assertEqual(dashboard(self.root,out)['runs'],1);self.assertNotIn('<script>',out.read_text());self.assertIn('&lt;script&gt;',out.read_text())
    def test_plan_reject_missing_bazel_target(self):
        (self.root/'MODULE.bazel').touch()
        with self.assertRaises(GlexBuildError):make_plan(self.root,'linux-local')
    def test_release_checkpoint(self):
        f=self.root/'test.ipa';f.write_bytes(b'original');m=self.root/'manifest.json'
        result=checkpoint(f,'1.2.3',m);self.assertEqual(result['release_status'],'checkpoint_only');self.assertTrue(verify(f,m)['checksum_match']);f.write_bytes(b'changed')
        with self.assertRaises(GlexBuildError):verify(f,m)
    def test_quality_requires_actual_test_count(self):
        r=self.root/'report.json';v={'schema':1,'status':'passed','exit_code':0,'action':'test','steps':[{'exit_code':0,'test_evidence':{'count':0,'status':'passed','failures':0}}]};r.write_text(json.dumps(v));self.assertFalse(assess(r)['passed']);v['steps'][0]['test_evidence']['count']=1;r.write_text(json.dumps(v));self.assertTrue(assess(r)['passed']);self.assertFalse(assess(r,True)['passed'])
    def test_private_state_no_symlink(self):
        folder=self.root/'safe';folder.mkdir(mode=0o700);(folder/'escape').symlink_to(self.root,target_is_directory=True)
        with self.assertRaises(GlexBuildError):private_dir(self.root,folder/'escape'/'reports')
    def test_cache_transfer_lock(self):
        d=self.root/'safe';d.mkdir(mode=0o700);fd=acquire_cache_lock(d)
        try:
            with self.assertRaises(GlexBuildError):acquire_cache_lock(d)
        finally:os.close(fd)
        fd=acquire_cache_lock(d);os.close(fd)
    def test_child_environment_secret_names_are_removed(self):
        with patch.dict(os.environ,{'PROJECT_SOURCE_KEY_B64':'synthetic','SSH_AUTH_SOCK':'synthetic','AWS_ACCESS_KEY_ID':'synthetic','SAFE_VALUE':'allowed'}):
            e=child_environment();self.assertNotIn('PROJECT_SOURCE_KEY_B64',e);self.assertNotIn('SSH_AUTH_SOCK',e);self.assertNotIn('AWS_ACCESS_KEY_ID',e);self.assertEqual(e['SAFE_VALUE'],'allowed')
    def test_public_provider_does_not_execute(self):
        (self.root/'Package.swift').touch()
        with contextlib.redirect_stderr(io.StringIO()),contextlib.redirect_stdout(io.StringIO()): self.assertEqual(main(['build',str(self.root),'--profile','linux-local','--provider','github-public','--scope','public-associated']),2)
if __name__=='__main__':unittest.main()
