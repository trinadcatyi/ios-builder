"""GlexBuild verified native capture core, also vendored into CI (stdlib only)."""
from __future__ import annotations
import subprocess

class CaptureError(ValueError):
    pass

# simctl may expose multiple LCDs even on a single booted phone.
# Only the explicit "(primary)" marker is unambiguous. Never choose by index order.
def primary_display(stderr: str) -> str:
    import re
    if "Cannot choose between" not in stderr or "Specify one with --display" not in stderr:
        raise CaptureError("Simulator screenshot failed; no explicit primary-display diagnostic")
    candidates=re.findall(r"^\s*--display=(\d+)\s+[^\n]*?\(primary\)\s+\d+x\d+\s*$",stderr,re.M)
    if len(candidates)!=1:
        raise CaptureError("Simulator has no unique primary display; specify --display")
    return candidates[0]


def capture(udid: str, output, display: str | None=None):
    """Capture a real PNG from a booted device; this is evidence, not an app test."""
    import os,re,struct,tempfile,zlib,hashlib
    from pathlib import Path
    if not re.fullmatch(r"[0-9A-Fa-f]{8}(?:-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}",udid):
        raise CaptureError("A concrete simulator UDID is required")
    if display is not None and not re.fullmatch(r"\d+",display):
        raise CaptureError("Invalid simulator display identifier")
    output=Path(output)
    if output.suffix.lower()!=".png" or not output.parent.is_dir() or output.is_symlink() or output.exists():
        raise CaptureError("Choose a new PNG path in an existing directory")
    with tempfile.TemporaryDirectory(prefix=".glexbuild-shot-",dir=output.parent) as temp:
        shot=Path(temp)/"frame.png"
        def capture(chosen):
            args=["xcrun","simctl","io",udid,"screenshot"]
            if chosen is not None:args.append("--display="+chosen)
            return subprocess.run(args+[str(shot)],capture_output=True,text=True,timeout=30)
        result=capture(display)
        if result.returncode:
            if display is not None:raise CaptureError("Explicit simulator display capture failed")
            display=primary_display(result.stderr+"\n"+result.stdout)
            shot.unlink(missing_ok=True)
            result=capture(display)
        if result.returncode or not shot.is_file() or shot.is_symlink() or shot.stat().st_size>64*1024*1024:
            raise CaptureError("Simulator did not produce bounded PNG evidence")
        data=shot.read_bytes()
        if len(data)<33 or data[:8]!=b"\x89PNG\r\n\x1a\n":
            raise CaptureError("Screenshot is not PNG")
        offset=8;dimensions=None;has_data=False;complete=False
        while offset+12<=len(data):
            size=struct.unpack_from(">I",data,offset)[0];end=offset+12+size
            if end>len(data):break
            tag=data[offset+4:offset+8];payload=data[offset+8:end-4]
            if zlib.crc32(tag+payload)&0xffffffff!=struct.unpack_from(">I",data,end-4)[0]:break
            if offset==8:
                if tag!=b"IHDR" or size!=13:break
                dimensions=struct.unpack_from(">II",payload)
                if not all(0<x<=8192 for x in dimensions):break
            if tag==b"IDAT" and size:has_data=True
            if tag==b"IEND":
                complete=size==0 and end==len(data) and has_data
                break
            offset=end
        if not complete or not dimensions:raise CaptureError("Incomplete or corrupt screenshot PNG")
        # Hard-link publishes the fresh capture atomically and refuses overwrite.
        os.chmod(shot,0o600);os.link(shot,output)
        return {"udid":udid,"display":display,"width":dimensions[0],"height":dimensions[1],"sha256":hashlib.sha256(data).hexdigest(),"bytes":len(data),"app_tested":False,"visual_quality_verified":False}
