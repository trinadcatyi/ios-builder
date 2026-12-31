from __future__ import annotations
import os,shutil,subprocess,tempfile
from pathlib import Path
from .model import GlexBuildError

def transform(source: Path, destination: Path, *, recipient: str|None=None, identity: Path|None=None) -> dict:
    if (recipient is None)==(identity is None): raise GlexBuildError('Choose exactly one operation')
    if not source.is_file() or source.is_symlink():raise GlexBuildError('Expected an authorized regular input file')
    if destination.exists() or destination.is_symlink():raise GlexBuildError('Destination already exists')
    exe=shutil.which('age')
    if exe is None:raise GlexBuildError('Install trusted age CLI locally before using Vault')
    if recipient is not None:
        if not recipient.startswith('age1') or any(c.isspace() for c in recipient):raise GlexBuildError('Expected an age native public recipient')
        opts=['-r',recipient]
    else:
        if not identity.is_file() or identity.is_symlink() or identity.stat().st_mode & 0o077:raise GlexBuildError('Identity must be an owner-only regular file (chmod 600)')
        opts=['-d','-i',str(identity.resolve())]
    fd,tmp=tempfile.mkstemp(prefix='.glexbuild-vault-',dir=destination.parent)
    try:
        with source.open('rb') as src,os.fdopen(fd,'wb') as out:
            result=subprocess.run([exe,*opts],stdin=src,stdout=out,stderr=subprocess.PIPE,check=False)
            if result.returncode:raise GlexBuildError('age operation rejected; no output installed')
            out.flush();os.fsync(out.fileno())
        os.link(tmp,destination) # Atomic no-overwrite publication to local destination only.
        return {'operation':'sealed' if recipient is not None else 'opened','bytes':destination.stat().st_size,'destination':destination.name,'remote_upload':False}
    finally:os.unlink(tmp)
