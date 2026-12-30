#!/usr/bin/env bash
# This script tests only GlexBuild's own non-confidential public fixture.
# It must never accept a private repo, project path, authentication token, or key.
set -euo pipefail
umask 077
case "${1:-}" in seed|restore) phase="$1";; *) exit 2;; esac
: "${RUNNER_TEMP:?}"
test "$(uname -s)" = Linux; test "$(uname -m)" = x86_64
python3 -c 'import sys; assert sys.version_info[:2]==(3,12)'
root="$(cd "$(dirname "$0")/.." && pwd -P)"
work="$RUNNER_TEMP/glexbuild-public-$phase"
mkdir -m 700 "$work" "$work/bin" "$work/project"
trap 'rm -rf "$work"' EXIT
# Trusted pinned public tooling. No private source, no secret, no provider API token.
curl --fail --location --retry 0 --connect-timeout 15 --max-time 120 https://releases.bazel.build/9.2.0/release/bazel-9.2.0-linux-x86_64 -o "$work/bin/bazel"
printf '%s  %s\n' 7668a95db1250f12c40407251e4e203b4ec8bf39bc495d2f485b2d8c99048694 "$work/bin/bazel" | sha256sum -c -
chmod 755 "$work/bin/bazel"
python3 -m venv "$work/venv"
"$work/venv/bin/python" -m pip --isolated --disable-pip-version-check install --no-input --only-binary=:all: --require-hashes --index-url https://pypi.org/simple --timeout 15 --retries 1 -r "$root/ci/public-fixture-crypto-requirements.txt"
export PATH="$work/bin:$work/venv/bin:$PATH"; cd "$root"
# The fixture is explicitly public. This deterministic test key is NOT a credential
# and does not provide confidentiality for any real project. No real secret is accessed.
python - "$work/fixture-key" <<'PY'
import hashlib,os,sys
fd=os.open(sys.argv[1],os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
with os.fdopen(fd,'wb') as f:f.write(hashlib.sha256(b'GlexBuild public non-confidential fixture test key v1').digest())
PY
cp fixtures/bazel-profile/{BUILD.bazel,MODULE.bazel,MODULE.bazel.lock,input.txt} "$work/project/"
revision=$(python - "$work/project" <<'PY'
import hashlib,sys
from pathlib import Path
p=Path(sys.argv[1]);h=hashlib.sha256()
for n in ('BUILD.bazel','MODULE.bazel','MODULE.bazel.lock','input.txt'):h.update(n.encode()+b'\0'+(p/n).read_bytes())
print(h.hexdigest())
PY
)
artifact="$RUNNER_TEMP/glexbuild-public-fixture-cache.gbc"
args=(--keyfile "$work/fixture-key" --profile linux-local --target //:result --project-id glexbuild-public-fixture --revision "$revision")
if [[ "$phase" == seed ]]; then
  test ! -e "$artifact"
  python -m glexbuild build "$work/project" --profile linux-local --system bazel --target //:result --action build > "$work/result.json"
  python -m glexbuild cache seal "$work/project" "$artifact" "${args[@]}"
else
  test -s "$artifact"
  python -m glexbuild cache restore "$work/project" "$artifact" "${args[@]}"
  python -m glexbuild build "$work/project" --profile linux-local --system bazel --target //:result --action build --fresh-output > "$work/result.json"
fi
python - "$work" "$phase" <<'PY'
import json,sys
from pathlib import Path
w=Path(sys.argv[1]);r=json.loads((w/'result.json').read_text());assert r['status']=='passed' and r['exit_code']==0
m=json.loads((w/'project/.glexbuild/reports'/r['steps'][0]['profile_metrics']).read_text())['build_event_metrics'];assert m['complete_metrics'] and m['exit_code']==0
count=m['runner_counts'];print('Public GlexBuild fixture:',sys.argv[2],'wall seconds',r['elapsed_seconds'],'measured runners',count,'critical_path_seconds',m.get('critical_path_seconds'))
if sys.argv[2]=='restore':assert count.get('disk cache hit',0)==3,'Expected 3/3 fixture spawn disk-cache hits on fresh runner'
PY
