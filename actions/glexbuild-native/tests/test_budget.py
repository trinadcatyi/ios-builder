import unittest
from datetime import datetime,timezone
from glexbuild.budget import github_private_budget
from glexbuild.model import GlexBuildError
class Budget(unittest.TestCase):
    def setUp(self):self.now=datetime(2026,12,30,23,2,tzinfo=timezone.utc)
    def test_observed_private_quota(self):
        r=github_private_budget('12','10.04','0.062',3772,10,self.now.isoformat(),True,self.now)
        self.assertEqual(r['max_whole_minutes'],31);self.assertEqual(r['estimated_job_minutes'],63);self.assertEqual(r['required_with_reserve_minutes'],73);self.assertFalse(r['fits_observed_quota'])
    def test_full_quota_and_no_dispatch(self):
        r=github_private_budget('12','0','0.062',3772,10,self.now.isoformat(),True,self.now)
        self.assertTrue(r['fits_observed_quota']);self.assertFalse(r['remote_dispatch_authorized'])
    def test_fail_closed_stale_or_no_hard_stop(self):
        for stamp,hard in [('2026-12-30T22:30:00Z',True),(self.now.isoformat(),False),('2026-12-30T23:03:00Z',True)]:
            self.assertFalse(github_private_budget('12','0','0.062',3772,10,stamp,hard,self.now)['fits_observed_quota'])
    def test_reject_invalid(self):
        for val in ('NaN','-1','Infinity','garbage'):
            with self.assertRaises(GlexBuildError):github_private_budget('12',val,'0.062',3772,10,self.now.isoformat(),True,self.now)
if __name__=='__main__':unittest.main()
