"""AES-256-GCM portable Bazel CAS/AC snapshots; authenticated before extraction."""
from __future__ import annotations
import hashlib,hmac,json,os,re,shutil,stat,tarfile,tempfile,time
from pathlib import Path,PurePosixPath
from .model import GlexBuildError,PROFILES,inspect
from .planner import make_plan
from .executor import private_dir,acquire_cache_lock
MAGIC=b'GLEXBUILD-BAZEL-CACHE-V1\n'; MAX_RAW=2*1024**3; MAX_BLOB=MAX_RAW+64*1024**2; MAX_ENTRIES=60000; CHUNK=1024**2
HEX=re.compile(r'^[0-9a-f]{64}$')

def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(CHUNK),b''):h.update(b)
    return h.hexdigest()

def portable_scope(root,profile,project_id,revision):
    if not re.fullmatch(r'[A-Za-z0-9._-]{1,80}',project_id) or not re.fullmatch(r'(?:[0-9a-f]{40}|[0-9a-f]{64})',revision):raise GlexBuildError('Invalid project identity or pinned revision')
    where=shutil.which('bazel')
    if not where:raise GlexBuildError('Pinned local Bazel binary required to establish cache scope')
    binary=Path(where).resolve(); p=PROFILES[profile]; project=inspect(root)
    config={'schema':1,'project_id':project_id,'revision':revision,'profile':p.id,'host_arch':p.arch,'xcode':p.xcode,'xcode_build':p.build,'sdk':p.sdk,'bazel_binary_sha256':sha(binary),'manifests':project['manifests'],'locks':project['lockfiles']}
    return hashlib.sha256(json.dumps(config,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def keygen(path):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'wb') as f:f.write(os.urandom(32));f.flush();os.fsync(f.fileno())
    return {'created':True,'key_bytes':32,'key_output':False}

def load_key(path,scope):
    if path.is_symlink() or not path.is_file() or path.stat().st_mode&0o077 or path.stat().st_size!=32:raise GlexBuildError('Use an owner-only regular cache key file')
    key=path.read_bytes()
    if len(key)!=32 or not HEX.fullmatch(scope):raise GlexBuildError('Invalid key or scope')
    return hmac.new(key,b'GlexBuild Bazel cache v1\n'+scope.encode(),hashlib.sha256).digest()

def allowed(name):
    p=PurePosixPath(name).parts;return len(p)==3 and p[0] in ('cas','ac') and bool(HEX.fullmatch(p[2])) and p[1]==p[2][:2] and name=='/'.join(p)

def entries(root):
    result=[]
    for table in ('cas','ac'):
        d=root/table
        if d.is_symlink() or not d.is_dir():continue
        for pref in d.iterdir():
            if pref.is_symlink() or not pref.is_dir() or not re.fullmatch('[0-9a-f]{2}',pref.name):continue
            for p in pref.iterdir():
                name=p.relative_to(root).as_posix()
                if p.is_symlink() or not allowed(name):continue
                st=p.stat()
                if stat.S_ISREG(st.st_mode) and (st.st_size>0 or table=='cas'):result.append((st.st_mtime_ns,st.st_size,name,p))
    return sorted(result,reverse=True)

def crypt(src,dst,key,scope,decrypt=False):
    try:from cryptography.hazmat.primitives.ciphers import Cipher,algorithms,modes
    except ImportError as e:raise GlexBuildError('Install trusted cryptography package locally before AES cache transfer') from e
    aad=MAGIC+scope.encode()
    if decrypt:
        size=src.stat().st_size;overhead=len(MAGIC)+12+16
        if size<=overhead or size>MAX_BLOB:raise GlexBuildError('Invalid cache envelope size')
        with src.open('rb') as f:
            if f.read(len(MAGIC))!=MAGIC:raise GlexBuildError('Invalid cache envelope')
            nonce=f.read(12);f.seek(-16,2);tag=f.read(16);f.seek(len(MAGIC)+12);remaining=size-overhead
            ctx=Cipher(algorithms.AES(key),modes.GCM(nonce,tag)).decryptor();ctx.authenticate_additional_data(aad)
            with dst.open('xb') as out:
                while remaining:
                    b=f.read(min(CHUNK,remaining))
                    if not b:raise GlexBuildError('Truncated encrypted cache')
                    out.write(ctx.update(b));remaining-=len(b)
                try:out.write(ctx.finalize())
                except Exception as e:raise GlexBuildError('Cache authentication failed') from e
    else:
        nonce=os.urandom(12);ctx=Cipher(algorithms.AES(key),modes.GCM(nonce)).encryptor();ctx.authenticate_additional_data(aad)
        with src.open('rb') as f,dst.open('xb') as out:
            out.write(MAGIC+nonce)
            for b in iter(lambda:f.read(CHUNK),b''):out.write(ctx.update(b))
            out.write(ctx.finalize());out.write(ctx.tag)
        if dst.stat().st_size>MAX_BLOB:raise GlexBuildError('Cache envelope exceeds bound')

def seal(cache,artifact,key,scope):
    if cache.is_symlink() or not cache.is_dir() or artifact.exists() or artifact.is_symlink():raise GlexBuildError('Invalid source or existing output')
    start=time.monotonic();found=entries(cache);selected=[];total=0
    for _,size,name,p in found[:MAX_ENTRIES]:
        if total+size<=MAX_RAW:selected.append((size,name,p));total+=size
    if not selected:raise GlexBuildError('No valid cache entries')
    with tempfile.TemporaryDirectory(dir=artifact.parent) as temp:
        td=Path(temp);archive=td/'cache.tar.gz';envelope=td/'cache.gbc'
        with tarfile.open(archive,'w:gz',compresslevel=1) as t:
            for size,name,p in selected:
                fd=os.open(p,os.O_RDONLY|getattr(os,'O_NOFOLLOW',0))
                with os.fdopen(fd,'rb') as f:
                    st=os.fstat(f.fileno())
                    if not stat.S_ISREG(st.st_mode) or st.st_size!=size:raise GlexBuildError('Cache changed during snapshot')
                    member=tarfile.TarInfo(name);member.size=size;member.mode=0o600;t.addfile(member,f)
        crypt(archive,envelope,key,scope);os.link(envelope,artifact)
    return {'status':'sealed','scope':scope,'eligible_files':len(found),'eligible_bytes':sum(x[1] for x in found),'selected_files':len(selected),'selected_bytes':total,'envelope_bytes':artifact.stat().st_size,'seconds':round(time.monotonic()-start,3)}

def restore(cache,artifact,key,scope):
    if artifact.is_symlink() or not artifact.is_file() or cache.exists() or cache.is_symlink():raise GlexBuildError('Invalid input or cache already exists')
    start=time.monotonic()
    with tempfile.TemporaryDirectory(dir=cache.parent) as temp:
        td=Path(temp);archive=td/'cache.tar.gz';staged=td/'staging';staged.mkdir(mode=0o700)
        crypt(artifact,archive,key,scope,True);seen=set();total=0
        with tarfile.open(archive,'r:gz') as t:
            for member in t:
                if not member.isfile() or not allowed(member.name) or member.name in seen or member.size<0 or (member.size==0 and member.name.startswith('ac/')):raise GlexBuildError('Invalid cache member')
                seen.add(member.name);total+=member.size
                if len(seen)>MAX_ENTRIES or total>MAX_RAW:raise GlexBuildError('Expanded cache limit exceeded')
                target=staged/member.name;target.parent.mkdir(parents=True,exist_ok=True);data=t.extractfile(member);h=hashlib.sha256()
                if data is None:raise GlexBuildError('Unreadable cache entry')
                with data,target.open('xb') as f:
                    for block in iter(lambda:data.read(CHUNK),b''):h.update(block);f.write(block)
                if member.name.startswith('cas/') and h.hexdigest()!=target.name:raise GlexBuildError('CAS digest mismatch')
        if not seen:raise GlexBuildError('Empty cache archive')
        if cache.exists() or cache.is_symlink():raise GlexBuildError('Cache appeared during restore')
        os.rename(staged,cache)
    return {'status':'restored','scope':scope,'restored_files':len(seen),'restored_bytes':total,'envelope_bytes':artifact.stat().st_size,'seconds':round(time.monotonic()-start,3)}

def transfer(root,profile,target,project_id,revision,keyfile,artifact,operation):
    scope=portable_scope(root,profile,project_id,revision);key=load_key(keyfile,scope)
    plan=make_plan(root,profile,system='bazel',target=target,action='build')
    base=Path(plan.cache_path);cache=base/'bazel-disk';old=os.umask(0o077);lock_fd=None
    try:
        private_dir(root.parent,base);lock_fd=acquire_cache_lock(base)
        return seal(cache,artifact,key,scope) if operation=='seal' else restore(cache,artifact,key,scope)
    finally:
        if lock_fd is not None:os.close(lock_fd)
        os.umask(old)
