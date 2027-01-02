#!/usr/bin/env python3
"""Apply reviewed, narrowly scoped UI-runner follow-up after authenticated staging."""
import hashlib, pathlib, re, sys
EXPECTED='5b01a622245b4b43e6218fb1013f45d4d04dce778c809d1fd9b2b7f10402e425'

def change(source):
    if hashlib.sha256(source.encode()).hexdigest()!=EXPECTED: raise ValueError('exact private QA script revision not reviewed')
    def replace(old,new):
        nonlocal source
        if source.count(old)!=1: raise ValueError('private QA anchor changed')
        source=source.replace(old,new,1)
    # Avoid the old failure path: shutdown the only already-booted usable sim
    # and have xctestrunner create another device with a 60s boot timeout.
    replace('xcrun simctl shutdown "$GLEXGRAM_SIMULATOR_UDID" > "$private/smoke-shutdown.log" 2>&1 || true',
            'printf "%s\\n" "Selected smoke simulator retained for startup XCTest." > "$private/smoke-shutdown.log"')
    old='  date +%s > "${raw}-started"\n  rc=0'
    new='''  # Use a single fully booted CI simulator for UI tests. A boot failure
  # is evidence, not a reason to drop the independent models suite.
  : > "$private/$suite.log"
  if [[ "$suite" != models ]]; then
    boot_rc=0
    python3 "$GITHUB_WORKSPACE/scripts/preboot-native-ui.py" "$GLEXGRAM_SIMULATOR_UDID" .bazelrc >> "$private/$suite.log" 2>&1 || boot_rc=$?
    if [[ "$boot_rc" != 0 ]]; then
      failed=1
      printf '{"status":"failed","stage":"simulator-boot","native_exit":%d}\\n' "$boot_rc" > "$private/receipts/$suite-status.json"
      continue
    fi
  else
    xcrun simctl shutdown "$GLEXGRAM_SIMULATOR_UDID" >> "$private/smoke-shutdown.log" 2>&1 || true
  fi
  date +%s > "${raw}-started"
  rc=0'''
    replace(old,new)
    replace('> "$private/$suite.log" 2>&1 || rc=$?', '>> "$private/$suite.log" 2>&1 || rc=$?')
    # Targeted native verification already confirmed strict 11-method evidence
    # from Bazel's separate test.log. The hostless Apple runner need not produce
    # xcresult. Preserve command transcript and raw test.log separately.
    replace('''      python3 GlexGramQA/native-local-model-evidence.py "$raw" "${raw}-started" "$private/receipts/local-models.json" "$rc" >> "$private/$suite.log" 2>&1 || gate=$?''',
            '''      model_testlog="bazel-testlogs/Telegram/GlexGramLocalModelsTests/test.log"
      if [[ -f "$model_testlog" && "$model_testlog" -nt "${raw}-started" && ! -L "$model_testlog" ]]; then
        cp "$model_testlog" "$private/models-test.log"
      fi
      python3 "$GITHUB_WORKSPACE/scripts/verify-model-test-log.py" GlexGramQA/native-local-model-evidence.py "$private/$suite.log" "$private/receipts/local-models.json" "$rc" --test-log "$private/models-test.log" >> "$private/verification.log" 2>&1 || gate=$?''')
    replace('startup.log models.log $(test ! -f authenticated.log || echo authenticated.log)',
            'startup.log models.log $(test ! -f models-test.log || echo models-test.log) $(test ! -f verification.log || echo verification.log) $(test ! -f authenticated.log || echo authenticated.log)')
    return source

def main():
    if len(sys.argv)!=2: raise SystemExit('private script path required')
    path=pathlib.Path(sys.argv[1])
    if path.is_symlink() or not path.is_file(): raise ValueError('invalid private QA path')
    result=change(path.read_text())
    path.write_text(result)
if __name__=='__main__': main()
