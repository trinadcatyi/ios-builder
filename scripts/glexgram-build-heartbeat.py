#!/usr/bin/env python3
"""Read-only, numeric build telemetry. Never emit source, log text or paths."""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import time

INTERVAL = 60
LIMIT = 1024 * 1024
PROGRESS = re.compile(rb"^(?:INFO: )?\[\s*([0-9][0-9,]{0,11})\s*/\s*([0-9][0-9,]{0,11})\]", re.M)
CPU = re.compile(r"^CPU usage: [\d.]+% user, [\d.]+% sys, ([\d.]+)% idle", re.M)
MEM = re.compile(r"^PhysMem: (\d+(?:\.\d+)?)([KMGTP]) used\b", re.M)

def progress(data):
    # Bazel may emit CR-delimited status lines; never retain any matched label.
    candidates = PROGRESS.finditer(data.replace(b"\r", b"\n"))
    last = None
    for m in candidates:
        done, total = (int(v.replace(b",", b"")) for v in m.groups())
        if 0 <= done <= total <= 1_000_000_000 and total:
            last = (done, total)
    return last

def top_metrics(output):
    cpus, memory = CPU.findall(output), MEM.findall(output)
    cpu = None
    if cpus and 0 <= float(cpus[-1]) <= 100:
        cpu = round(100 - float(cpus[-1]), 1)
    used = None
    if memory:
        count, unit = memory[-1]
        used = round(float(count) * 1024 ** ("KMGTP".index(unit) - 1))
    return cpu, used

def command(args):
    try:
        return subprocess.run(
            args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            env={"PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "LC_ALL": "C"},
            text=True, timeout=12, check=True,
        ).stdout
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return ""

def mac_metrics():
    cpu, used = top_metrics(command(["/usr/bin/top", "-l", "2", "-s", "1", "-n", "0"]))
    total_text = command(["/usr/sbin/sysctl", "-n", "hw.memsize"]).strip()
    total = int(total_text) // 1048576 if total_text.isascii() and total_text.isdecimal() else None
    return cpu, used, total

class LogObserver:
    def __init__(self, root, started, kind="simulator"):
        self.root = Path(root)
        self.log_glob = {"simulator":"glexgram-simulator.*", "device":"glexgram-device-build.*"}[kind]
        self.started = started
        self.identity = None
        self.last = None
        self.offset = 0
        self.remainder = b""

    def sample(self, now):
        try:
            candidates = []
            for directory in self.root.glob(self.log_glob):
                st = directory.lstat()
                if not stat.S_ISDIR(st.st_mode) or st.st_mtime < self.started - 2:
                    continue
                path = directory / "build.log"
                try:
                    info = path.lstat()
                except FileNotFoundError:
                    continue
                if stat.S_ISREG(info.st_mode) and info.st_mtime >= self.started - 2:
                    candidates.append(path)
            if len(candidates) != 1:
                return None, None, None, None
            # Do not follow links or output contents. Only read a bounded tail.
            with os.fdopen(os.open(candidates[0], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
                info = os.fstat(f.fileno())
                if not stat.S_ISREG(info.st_mode):
                    return None, None, None, None
                identity = (info.st_dev, info.st_ino)
                if identity != self.identity or info.st_size < self.offset:
                    self.identity, self.offset, self.last, self.remainder = identity, 0, None, b""
                offset = max(self.offset, info.st_size - LIMIT)
                if offset != self.offset:
                    self.remainder = b""
                f.seek(offset)
                data = f.read(LIMIT)
                self.offset = offset + len(data)
                data = self.remainder + data
                lines = data.replace(b"\r", b"\n").split(b"\n")
                self.remainder = lines.pop()[-4096:]
                self.last = progress(self.remainder) or progress(b"\n".join(lines)) or self.last
                updated = dt.datetime.fromtimestamp(info.st_mtime, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                done, total = self.last or (None, None)
                return done, total, updated, max(0, int(now - info.st_mtime))
        except (OSError, ValueError, OverflowError):
            return None, None, None, None

def snapshot(observer, now):
    done, total, updated, age = observer.sample(now)
    cpu, used, ram = mac_metrics()
    try:
        free = shutil.disk_usage(observer.root).free // 1048576
    except OSError:
        free = None
    return {
        "bazel_completed": done, "bazel_total": total, "cpu_busy_pct": cpu,
        "ram_used_mib": used, "ram_total_mib": ram, "disk_free_mib": free,
        "build_log_updated_utc": updated, "build_log_age_s": age,
    }

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--runner-temp", required=True)
    p.add_argument("--kind", choices=("simulator","device"), default="simulator")
    args = p.parse_args()
    observer = LogObserver(args.runner_temp, time.time(), args.kind)
    next_tick = time.monotonic()
    while True:
        try:
            print("BUILD_HEARTBEAT " + json.dumps(snapshot(observer, time.time()), separators=(",", ":")), flush=True)
        except (OSError, ValueError, OverflowError):
            # A broken metric must not affect build or expose its inputs.
            print("BUILD_HEARTBEAT unavailable", flush=True)
        next_tick += INTERVAL
        time.sleep(max(0, next_tick - time.monotonic()))

if __name__ == "__main__":
    main()
