import json,tempfile,unittest
from pathlib import Path
from glexbuild.quality import assess
class QualityTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.p=Path(self.temp.name)/'report.json'
        self.step={'exit_code':0,'test_evidence':{'status':'passed','count':3,'failures':0}}
    def tearDown(self):self.temp.cleanup()
    def report(self,steps,**changes):
        self.p.write_text(json.dumps({'schema':1,'status':'passed','exit_code':0,'action':'test','steps':steps,**changes}))
        return assess(self.p)
    def test_multiple_steps_all_required(self):
        self.assertTrue(self.report([self.step,self.step])['passed'])
        for bad in [None,{}, {'exit_code':1,'test_evidence':self.step['test_evidence']},{'exit_code':0,'test_evidence':{'status':'failed','count':3,'failures':1}}]:
            self.assertFalse(self.report([self.step,bad])['passed'])
    def test_boolean_counts_and_exit_codes_not_numbers(self):
        self.assertFalse(self.report([self.step],exit_code=False)['passed'])
        for count,failures in [(True,0),(1,False)]:
            self.assertFalse(self.report([{'exit_code':0,'test_evidence':{'status':'passed','count':count,'failures':failures}}])['passed'])
    def test_empty_and_non_list(self):
        for value in (None,[],{'step':self.step}):self.assertFalse(self.report(value)['passed'])
    def test_native_fails_closed(self):
        self.report([self.step],native_iOS_verified=True);self.assertFalse(assess(self.p,True)['passed'])
if __name__=='__main__':unittest.main()
