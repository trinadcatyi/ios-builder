import subprocess,tempfile,unittest
from pathlib import Path
from glexbuild.public_workload import project_in_checkout, select_simulator
from glexbuild.model import GlexBuildError

class PublicCheckout(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.git('init','-q')
        self.git('config','user.name','Fixture')
        self.git('config','user.email','fixture@example.invalid')
        self.project=self.root/'projects'/'example'
        self.project.mkdir(parents=True)
        (self.project/'Package.swift').write_text('public fixture')
        self.git('add','projects')
        self.git('commit','-qm','fixture')
    def tearDown(self):self.temp.cleanup()
    def git(self,*args):
        return subprocess.run(['git','-C',str(self.root),*args],capture_output=True,check=True)
    def test_tracked(self):
        self.assertEqual(project_in_checkout(self.root,'projects/example'),self.project)
    def test_escape(self):
        for path in ('../secret','/tmp/secret','projects/../secret','projects/example/../../secret'):
            with self.assertRaises(GlexBuildError):project_in_checkout(self.root,path)
    def test_untracked(self):
        (self.project/'untracked.txt').write_text('fixture')
        with self.assertRaises(GlexBuildError):project_in_checkout(self.root,'projects/example')
    def test_ignored_extra_file(self):
        (self.project/'.gitignore').write_text('*.secret\n')
        self.git('add','projects/example/.gitignore')
        self.git('commit','-qm','ignore rule')
        (self.project/'local.secret').write_text('fixture')
        with self.assertRaises(GlexBuildError):project_in_checkout(self.root,'projects/example')
    def test_modified(self):
        (self.project/'Package.swift').write_text('modified')
        with self.assertRaises(GlexBuildError):project_in_checkout(self.root,'projects/example')
    def test_symlink(self):
        (self.project/'escape').symlink_to('/tmp')
        self.git('add','projects');self.git('commit','-qm','symlink')
        with self.assertRaises(GlexBuildError):project_in_checkout(self.root,'projects/example')
class NativeDestination(unittest.TestCase):
    def test_select_actual_booted_phone(self):
        a='11111111-1111-1111-1111-111111111111'
        b='22222222-2222-2222-2222-222222222222'
        devices=[{'name':'iPhone A','state':'Shutdown','udid':a},{'name':'iPhone B','state':'Booted','udid':b}]
        self.assertEqual(select_simulator(devices),b)
        self.assertEqual(select_simulator(devices,a),a)
        with self.assertRaises(GlexBuildError):select_simulator(devices,'invalid')
    def test_missing_phone(self):
        with self.assertRaises(GlexBuildError):select_simulator([])
if __name__=='__main__':unittest.main()
