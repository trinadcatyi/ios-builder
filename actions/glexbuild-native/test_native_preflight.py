import os,subprocess,tempfile,unittest
from unittest.mock import patch
from pathlib import Path
from glexbuild.native_preflight import verify
from glexbuild.model import GlexBuildError,PROFILES

class Preflight(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.calls=[]
    def tearDown(self):self.tmp.cleanup()
    def runner(self,p,version=None,sim=None,device=None):
        def run(cmd,**kw):
            self.calls.append((cmd,kw));out=version or f'Xcode {p.xcode}\nBuild version {p.build}'
            if cmd[0]=='xcrun':out=(sim if cmd[2]=='iphonesimulator' else device) or p.sdk
            return subprocess.CompletedProcess(cmd,0,out,'')
        return run
    def setup(self,profile,sep='-'):
        p=PROFILES[profile];d=self.root/f'Xcode{sep}{p.xcode}.app'/'Contents'/'Developer';d.mkdir(parents=True);return p,d
    def test_arm(self):
        p,d=self.setup('xcode-27.1-arm64');r=verify(p.id,applications=self.root,host=('Darwin','arm64'),run=self.runner(p));self.assertEqual(r['developer_dir'],str(d));self.assertFalse(r['native_application_tests_run']);self.assertEqual(len(self.calls),3)
    def test_intel(self):
        p,d=self.setup('xcode-26.6-intel','_');r=verify(p.id,applications=self.root,host=('Darwin','x86_64'),run=self.runner(p));self.assertEqual(r['device_sdk'],'26.5');self.assertTrue(all(k['env']['DEVELOPER_DIR']==str(d) for _,k in self.calls))
    def test_wrong_host(self):
        p,d=self.setup('xcode-27.1-arm64');self.assertRaises(GlexBuildError,verify,p.id,applications=self.root,host=('Darwin','x86_64'),run=self.runner(p));self.assertEqual(self.calls,[])
    def test_wrong_sdk(self):
        p,d=self.setup('xcode-26.6-intel');self.assertRaises(GlexBuildError,verify,p.id,applications=self.root,host=('Darwin','x86_64'),run=self.runner(p,device='27.1'))
    def test_wrong_xcode_build(self):
        p,d=self.setup('xcode-27.1-arm64');self.assertRaises(GlexBuildError,verify,p.id,applications=self.root,host=('Darwin','arm64'),run=self.runner(p,version='Xcode 27.1\nBuild version wrong'))
    def test_missing_installation(self):
        self.assertRaises(GlexBuildError,verify,'xcode-27.1-arm64',applications=self.root,host=('Darwin','arm64'),run=lambda *a,**k:None)
    def test_no_caller_secrets(self):
        p,d=self.setup('xcode-27.1-arm64')
        with patch.dict(os.environ,{'PRIVATE_TOKEN':'fixture','APP_API_HASH':'fixture'}):verify(p.id,applications=self.root,host=('Darwin','arm64'),run=self.runner(p))
        self.assertTrue(all('PRIVATE_TOKEN' not in k['env'] and 'APP_API_HASH' not in k['env'] for _,k in self.calls))
    def test_unknown_profile(self):self.assertRaises(GlexBuildError,verify,'unknown',applications=self.root)
if __name__=='__main__':unittest.main()
