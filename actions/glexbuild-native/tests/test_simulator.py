import os,struct,zlib,tempfile,subprocess,unittest
from pathlib import Path
from unittest.mock import patch
from glexbuild.simulator import primary_display,screenshot
from glexbuild.model import GlexBuildError

UDID='02705C03-0C87-48E3-9E18-DA670F27CAE9'
ERROR='Cannot choose between 2 displays. Specify one with --display:\n    --display=3  LCD-1 (primary-1) 2007x2853\n    --display=1  LCD (primary) 1398x2034\nInvalid argument'
def png():
    def chunk(tag,data):
        return struct.pack('>I',len(data))+tag+data+struct.pack('>I',zlib.crc32(tag+data)&0xffffffff)
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',1,1,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(b'\x00\xff\xff\xff'))+chunk(b'IEND',b'')
class Simulator(unittest.TestCase):
    def test_exact_error_primary(self):
        self.assertEqual(primary_display(ERROR),'1')
        with self.assertRaises(GlexBuildError):primary_display(ERROR.replace('(primary)','(primary-2)'))
        with self.assertRaises(GlexBuildError):primary_display(ERROR.replace('(primary-1)','(primary)'))
        with self.assertRaises(GlexBuildError):primary_display('Failed to launch')
    @patch('glexbuild.simulator.inventory',return_value={'devices':[{'udid':UDID,'state':'Booted'}]})
    def test_retry_explicit_primary(self,_):
        commands=[]
        def fake(cmd,**kw):
            commands.append(cmd)
            if len(commands)==1:return subprocess.CompletedProcess(cmd,22,'',ERROR)
            Path(cmd[-1]).write_bytes(png());return subprocess.CompletedProcess(cmd,0,'','')
        with tempfile.TemporaryDirectory() as d,patch('glexbuild.simulator.subprocess.run',side_effect=fake):
            out=Path(d)/'frame.png';result=screenshot('xcode-27.1-arm64',UDID,out)
            self.assertIn('--display=1',commands[1]);self.assertEqual(out.read_bytes(),png());self.assertEqual(result['display'],'1')
            self.assertFalse(result['app_tested']);self.assertFalse(result['visual_quality_verified'])
            with self.assertRaises(GlexBuildError):screenshot('xcode-27.1-arm64',UDID,out)
    @patch('glexbuild.simulator.inventory',return_value={'devices':[{'udid':UDID,'state':'Booted'}]})
    def test_reject_broken_capture_and_no_fallback_explicit(self,_):
        def fake(cmd,**kw):
            Path(cmd[-1]).write_bytes(png()[:-5]);return subprocess.CompletedProcess(cmd,0,'','')
        with tempfile.TemporaryDirectory() as d,patch('glexbuild.simulator.subprocess.run',side_effect=fake):
            out=Path(d)/'frame.png'
            with self.assertRaises(GlexBuildError):screenshot('xcode-27.1-arm64',UDID,out,'1')
            self.assertFalse(out.exists())
        with tempfile.TemporaryDirectory() as d,patch('glexbuild.simulator.subprocess.run',return_value=subprocess.CompletedProcess([],22,'',ERROR)) as call:
            with self.assertRaises(GlexBuildError):screenshot('xcode-27.1-arm64',UDID,Path(d)/'frame.png','3')
            self.assertEqual(call.call_count,1)
if __name__=='__main__':unittest.main()
