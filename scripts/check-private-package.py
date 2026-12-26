#!/usr/bin/env python3
"""Fail-closed package policy for this small, pinned synthetic iOS probe only."""
import plistlib
import stat
import struct
import sys
import zipfile

def check(path):
    expected = {"Payload/", "Payload/IPAProbe.app/", "Payload/IPAProbe.app/IPAProbe", "Payload/IPAProbe.app/Info.plist"}
    with zipfile.ZipFile(path) as z:
        items = z.infolist()
        if {i.filename for i in items} != expected or len(items) != len(expected):
            raise ValueError("Unexpected package contents")
        for i in items:
            mode = i.external_attr >> 16
            if stat.S_ISLNK(mode) or (mode and not (stat.S_ISREG(mode) or stat.S_ISDIR(mode))):
                raise ValueError("Unexpected file type")
            if i.file_size > 2 * 1024 * 1024:
                raise ValueError("Unexpected package size")
        if z.testzip() is not None:
            raise ValueError("CRC")
        plist = plistlib.loads(z.read("Payload/IPAProbe.app/Info.plist"))
        if (plist.get("CFBundleIdentifier"), plist.get("CFBundleExecutable"), plist.get("CFBundleSupportedPlatforms")) != ("com.trinadcatyi.ipaprobe", "IPAProbe", ["iPhoneOS"]):
            raise ValueError("Bundle mismatch")
        exe = z.read("Payload/IPAProbe.app/IPAProbe")
    if b"Private module loaded successfully" not in exe:
        raise ValueError("Private fixture marker missing")
    magic, cpu, _, ft, ncmds, sizeofcmds, _, _ = struct.unpack_from("<8I", exe)
    if (magic, cpu, ft) != (0xFEEDFACF, 0x0100000C, 2) or 32 + sizeofcmds > len(exe):
        raise ValueError("Executable type")
    pos = 32
    platforms = []
    for _ in range(ncmds):
        cmd, size = struct.unpack_from("<II", exe, pos)
        if size < 8 or pos + size > 32 + sizeofcmds:
            raise ValueError("Load command bounds")
        if cmd == 0x1D:
            raise ValueError("Unexpected code signature")
        if cmd == 0x32:
            platforms.append(struct.unpack_from("<I", exe, pos + 8)[0])
        if cmd == 0x2:
            symoff, nsyms, _, _ = struct.unpack_from("<4I", exe, pos + 8)
            if symoff + nsyms * 16 > len(exe):
                raise ValueError("Symbol table bounds")
            if any(exe[symoff + j * 16 + 4] & 0xE0 for j in range(nsyms)):
                raise ValueError("Debug symbols")
        pos += size
    if pos != 32 + sizeofcmds or 2 not in platforms:
        raise ValueError("Not iPhoneOS device binary")

if __name__ == "__main__":
    try:
        check(sys.argv[1])
    except Exception:
        print("Private IPA package failed security validation.", file=sys.stderr)
        sys.exit(1)
    print("Verified exact private probe package: ARM64 iPhoneOS, unsigned, no source/debug members or STAB symbols.")
