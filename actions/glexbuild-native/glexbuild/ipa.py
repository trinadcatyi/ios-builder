from __future__ import annotations
import hashlib,plistlib,struct,zipfile,stat
from pathlib import Path,PurePosixPath
from .model import GlexBuildError

def macho_arch(data: bytes) -> list[str]:
    if len(data)<8:return []
    codes={0x100000c:'arm64',0x1000007:'x86_64',12:'arm',7:'x86'}
    magic=data[:4]
    if magic in (b'\xcf\xfa\xed\xfe',b'\xce\xfa\xed\xfe'): return [codes.get(struct.unpack_from('<I',data,4)[0],'unknown')]
    if magic in (b'\xfe\xed\xfa\xcf',b'\xfe\xed\xfa\xce'): return [codes.get(struct.unpack_from('>I',data,4)[0],'unknown')]
    if magic in (b'\xca\xfe\xba\xbe',b'\xca\xfe\xba\xbf'):
        n=struct.unpack_from('>I',data,4)[0]; width=32 if magic[-1]==0xbf else 20
        if not 0<n<=32 or 8+n*width>len(data):return []
        return [codes.get(struct.unpack_from('>I',data,8+i*width)[0],'unknown') for i in range(n)]
    return []

def audit(path: Path) -> dict:
    digest=hashlib.sha256();
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):digest.update(chunk)
    with zipfile.ZipFile(path) as z:
        items=z.infolist()
        if len(items)>100000: raise GlexBuildError('Too many ZIP members')
        names=set(); total=0
        for x in items:
            p=PurePosixPath(x.filename); total+=x.file_size
            if not x.filename or p.is_absolute() or '..' in p.parts or '\\' in x.filename or x.filename in names or stat.S_ISLNK(x.external_attr>>16):raise GlexBuildError('Unsafe ZIP member')
            if total>16*1024**3:raise GlexBuildError('IPA expansion exceeds audit bound')
            names.add(x.filename)
        candidates=[n for n in names if len(PurePosixPath(n).parts)==3 and n.startswith('Payload/') and n.endswith('.app/Info.plist')]
        if len(candidates)!=1:raise GlexBuildError('Expected exactly one top-level application bundle')
        info=candidates[0]; bundle=info.rsplit('/',1)[0]; meta=z.getinfo(info)
        if meta.file_size>1024*1024:raise GlexBuildError('Info.plist too large')
        plist=plistlib.loads(z.read(info)); exe=plist.get('CFBundleExecutable')
        if not isinstance(exe,str) or not exe or '/' in exe or '\\' in exe or exe in ('.','..'):raise GlexBuildError('Invalid executable name')
        if bundle+'/'+exe not in names:raise GlexBuildError('Main executable missing')
        with z.open(bundle+'/'+exe) as f: arch=macho_arch(f.read(4096))
        if not arch:raise GlexBuildError('Main executable is not a recognized Mach-O')
        return {'sha256':digest.hexdigest(),'bundle_id':plist.get('CFBundleIdentifier'),'version':plist.get('CFBundleShortVersionString'),'build':plist.get('CFBundleVersion'),'architectures':arch,'has_code_resources':bundle+'/_CodeSignature/CodeResources' in names,'has_embedded_profile':bundle+'/embedded.mobileprovision' in names,'signature_verified':False,'signature_note':'Metadata only; cryptographic codesign validation requires an authorized native Mac','files':len(items),'uncompressed_bytes':total}
