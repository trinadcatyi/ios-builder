import base64,json,tempfile,unittest
from pathlib import Path
from glexbuild.dependencies import inspect_dependencies
from glexbuild.model import GlexBuildError
class DependencyTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
    def tearDown(self): self.temp.cleanup()
    def write(self,name,data): (self.root/name).write_text(json.dumps(data))
    def bazel(self,h='a'*64,yanked=None):
        (self.root/'MODULE.bazel').touch()
        self.write('MODULE.bazel.lock',{'lockFileVersion':28,'registryFileHashes':{'https://private.example/code':h},'selectedYankedVersions':yanked or {},'moduleExtensions':{}})
    def test_hash_and_no_private_urls(self):
        self.bazel();r=inspect_dependencies(self.root,'linux-local');self.assertTrue(r['passed']);self.assertEqual(r['checked_locks']['bazel']['registry_entries'],1);self.assertNotIn('private.example',json.dumps(r));self.assertFalse(r['native_build_verified'])
    def test_invalid_hash_and_yanked(self):
        self.bazel('bad',{'private-module':'reason'});r=inspect_dependencies(self.root,'linux-local');self.assertFalse(r['passed']);self.assertEqual(len(r['issues']),2)
    def test_missing_bazel_lock(self):
        (self.root/'MODULE.bazel').touch();self.assertFalse(inspect_dependencies(self.root,'linux-local')['passed'])
    def test_swift_and_npm(self):
        self.write('Package.resolved',{'version':3,'pins':[{'identity':'private','state':{'revision':'a'*40}}]})
        self.write('package-lock.json',{'lockfileVersion':3,'packages':{'':{},'node_modules/private':{'integrity':'sha512-'+base64.b64encode(b'a'*64).decode()}}})
        r=inspect_dependencies(self.root,'linux-local');self.assertTrue(r['passed']);self.assertNotIn('private',json.dumps(r))
        self.write('Package.resolved',{'version':3,'pins':[{'state':{'branch':'main'}}]});self.assertFalse(inspect_dependencies(self.root,'linux-local')['passed'])
    def test_reject_short_npm_digest(self):
        self.write('package-lock.json', {'lockfileVersion':3,'packages':{'node_modules/short':{'integrity':'sha512-YWJjZA=='}}})
        self.assertFalse(inspect_dependencies(self.root,'linux-local')['passed'])
    def test_profile_requires_architecture_pin(self):
        self.bazel()
        row={'host_arch':'x86_64','xcode_build':'17F113','sdk':'26.5','runner':'macos-26-intel'}
        d={'native_toolchains':{'26.6':row},'bazel_sha256_by_arch':{'darwin-x86_64':'a'*64}}
        self.write('versions.json',d);self.assertTrue(inspect_dependencies(self.root,'xcode-26.6-intel')['passed']);self.assertFalse(inspect_dependencies(self.root,'xcode-27.1-arm64')['passed'])
        d['bazel_sha256_by_arch']={};self.write('versions.json',d);self.assertFalse(inspect_dependencies(self.root,'xcode-26.6-intel')['passed'])
    def test_symlink_rejected(self):
        self.write('hidden.json',{});(self.root/'Package.resolved').symlink_to('hidden.json')
        with self.assertRaises(GlexBuildError):inspect_dependencies(self.root,'linux-local')
if __name__=='__main__':unittest.main()
