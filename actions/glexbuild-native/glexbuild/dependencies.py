"""Read-only, bounded offline checks of dependency locks and profile pins."""
from __future__ import annotations
import base64
import hashlib
import json
import re
from pathlib import Path
from .model import GlexBuildError, PROFILES, detect

LIMIT = 32 * 1024 * 1024
HEX64 = re.compile(r"[0-9a-fA-F]{64}\Z")
REVISION = re.compile(r"(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})\Z")

def strong_integrity(value):
    if not isinstance(value, str): return False
    m = re.fullmatch(r"sha(256|384|512)-([A-Za-z0-9+/]+={0,2})", value)
    if not m: return False
    try: return len(base64.b64decode(m[2], validate=True)) == int(m[1]) // 8
    except ValueError: return False

def _load(root: Path, name: str):
    p = root / name
    if not p.exists() and not p.is_symlink():
        return None, None
    if p.is_symlink() or not p.is_file() or p.stat().st_size > LIMIT:
        raise GlexBuildError(f"Unsafe or oversized {name}")
    raw = p.read_bytes()
    try:
        data = json.loads(raw)
    except (ValueError, UnicodeError) as exc:
        raise GlexBuildError(f"Invalid JSON in {name}") from exc
    if not isinstance(data, dict):
        raise GlexBuildError(f"Invalid object in {name}")
    return data, hashlib.sha256(raw).hexdigest()

def inspect_dependencies(root: Path, profile_id: str) -> dict:
    profile = PROFILES[profile_id]
    issues = []
    locks = {}
    systems = detect(root)
    bazel, digest = _load(root, "MODULE.bazel.lock")
    if bazel is not None:
        registry = bazel.get("registryFileHashes")
        yanked = bazel.get("selectedYankedVersions")
        extensions = bazel.get("moduleExtensions")
        version = bazel.get("lockFileVersion")
        if not isinstance(registry, dict) or not isinstance(yanked, dict) or not isinstance(extensions, dict) or type(version) is not int:
            issues.append("Unrecognized Bazel module lock schema")
        else:
            unpinned = sum(not isinstance(v, str) or not HEX64.fullmatch(v) for v in registry.values())
            locks["bazel"] = {"sha256": digest, "schema_version": version, "registry_entries": len(registry),
                              "invalid_or_missing_registry_hashes": unpinned, "selected_yanked_versions": len(yanked),
                              "module_extensions": len(extensions)}
            if unpinned: issues.append("Bazel registry contains missing or invalid content hashes")
            if yanked: issues.append("Bazel lock contains selected yanked versions")
    elif "bazel" in systems and (root/"MODULE.bazel").is_file():
        issues.append("Bazel module lock not found")
    swift, digest = _load(root, "Package.resolved")
    if swift is not None:
        pins = swift.get("pins")
        if swift.get("version") not in (2,3) or not isinstance(pins, list):
            issues.append("Unrecognized SwiftPM lock schema (expected v2/v3 pins)")
        else:
            invalid = 0
            for pin in pins:
                state = pin.get("state") if isinstance(pin, dict) else None
                revision = state.get("revision") if isinstance(state, dict) else None
                if not isinstance(revision, str) or not REVISION.fullmatch(revision):
                    invalid += 1
            locks["swiftpm"] = {"sha256": digest, "pins":len(pins), "pins_without_commit":invalid}
            if invalid: issues.append("SwiftPM lock contains unverified revision pins")
    npm, digest = _load(root,"package-lock.json")
    if npm is not None:
        packages = npm.get("packages")
        if not isinstance(packages, dict) or npm.get("lockfileVersion") not in (2,3):
            issues.append("Unrecognized npm lock schema (expected v2/v3)")
        else:
            external = [v for k,v in packages.items() if k and not (isinstance(v,dict) and v.get("link") is True)]
            unverified = sum(not isinstance(v,dict) or not strong_integrity(v.get("integrity")) for v in external)
            locks["npm"] = {"sha256":digest,"packages":len(external),"without_strong_integrity":unverified}
            if unverified: issues.append("npm packages require integrity or local-source review")
    versions, digest = _load(root,"versions.json")
    pins = {"status":"not_declared"}
    if versions is not None and profile.platform=="Darwin":
        toolchains = versions.get("native_toolchains")
        if isinstance(toolchains, dict):
            row=toolchains.get(profile.xcode)
            expected={"host_arch":profile.arch,"xcode_build":profile.build,"sdk":profile.sdk,"runner":profile.runner}
            if not isinstance(row,dict) or any(row.get(k)!=v for k,v in expected.items()):
                issues.append("Native project toolchain pins disagree with selected profile")
                pins={"status":"mismatch","sha256":digest}
            else:
                hashes = versions.get("bazel_sha256_by_arch")
                value=hashes.get("darwin-"+profile.arch) if isinstance(hashes,dict) else None
                if "bazel" in systems and (not isinstance(value,str) or not HEX64.fullmatch(value)):
                    issues.append("Missing valid Bazel binary hash for selected host architecture")
                    pins={"status":"mismatch","sha256":digest}
                else: pins={"status":"matches_declared_profile","sha256":digest}
        elif versions.get("xcode") is not None:
            match=versions.get("xcode")==profile.xcode
            pins={"status":"matches_xcode_version_only" if match else "mismatch","sha256":digest}
            if not match: issues.append("Declared Xcode version disagrees with selected profile")
    return {"schema":1,"profile":profile_id,"scope":"offline lock and declared toolchain metadata only",
            "checked_locks":locks,"toolchain_pins":pins,"issues":issues,"passed":not issues,
            "license_and_advisory_status":"not verified; review required","native_build_verified":False}
