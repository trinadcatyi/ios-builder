import hashlib,os,tempfile,unittest
from pathlib import Path
from glexbuild.cache import keygen,load_key,seal,restore
from glexbuild.model import GlexBuildError
class CacheTests(unittest.TestCase):
    def test_roundtrip_tamper_wrong_scope(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);keygen(p/'key');key=load_key(p/'key','a'*64);data=b'fixture object';name=hashlib.sha256(data).hexdigest();src=p/'cache';cas=src/'cas'/name[:2]/name;cas.parent.mkdir(parents=True);cas.write_bytes(data);bad=src/'secret.txt';bad.write_text('fixture not cache');a=p/'archive.gbc';m=seal(src,a,key,'a'*64);self.assertEqual(m['selected_files'],1);dst=p/'restored';self.assertEqual(restore(dst,a,key,'a'*64)['restored_files'],1);self.assertEqual((dst/'cas'/name[:2]/name).read_bytes(),data);self.assertFalse((dst/'secret.txt').exists());
            with self.assertRaises(GlexBuildError):restore(p/'wrong',a,key,'b'*64)
            self.assertFalse((p/'wrong').exists());blob=bytearray(a.read_bytes());blob[-17]^=1;(p/'tamper').write_bytes(blob)
            with self.assertRaises(GlexBuildError):restore(p/'tampered',p/'tamper',key,'a'*64)
            self.assertFalse((p/'tampered').exists())
    def test_reject_cas_digest_mismatch(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);keygen(p/'key');key=load_key(p/'key','a'*64);src=p/'cache';name='0'*64;cas=src/'cas'/name[:2]/name;cas.parent.mkdir(parents=True);cas.write_bytes(b'wrong digest');a=p/'archive.gbc';seal(src,a,key,'a'*64)
            with self.assertRaises(GlexBuildError):restore(p/'restored',a,key,'a'*64)
            self.assertFalse((p/'restored').exists())
if __name__=='__main__':unittest.main()
