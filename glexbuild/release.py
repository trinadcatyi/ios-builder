from __future__ import annotations
import hashlib,json,os,re,tempfile
from pathlib import Path
from .model import GlexBuildError

def digest(path: Path):
    if path.is_symlink() or not path.is_file():raise GlexBuildError('Expected regular artifact')
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()

def checkpoint(artifact: Path, version: str, destination: Path):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,80}',version):raise GlexBuildError('Invalid version identifier')
    if destination.exists() or destination.is_symlink():raise GlexBuildError('Checkpoint already exists')
    value={'schema':1,'version':version,'artifact_name':artifact.name,'bytes':artifact.stat().st_size,'sha256':digest(artifact),'release_status':'checkpoint_only','native_validation':'not_attested'}
    fd,tmp=tempfile.mkstemp(prefix='.glexbuild-checkpoint-',dir=destination.parent)
    try:
        with os.fdopen(fd,'w') as f:json.dump(value,f,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
        os.link(tmp,destination)
    finally:os.unlink(tmp)
    return value

def verify(artifact: Path, manifest: Path):
    if manifest.stat().st_size>65536:raise GlexBuildError('Manifest too large')
    value=json.loads(manifest.read_text())
    if value.get('schema')!=1 or value.get('artifact_name')!=artifact.name or value.get('bytes')!=artifact.stat().st_size or value.get('sha256')!=digest(artifact):raise GlexBuildError('Artifact checksum or metadata mismatch')
    return {'version':value['version'],'checksum_match':True,'native_validation':'not_attested'}
