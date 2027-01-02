#!/usr/bin/env python3
"""Strict receipt from an actual, fresh Bazel/XCTest transcript."""
import argparse, ast, hashlib, json, re
from pathlib import Path

def expected(path):
    tree=ast.parse(path.read_text())
    values={}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets)==1 and isinstance(node.targets[0],ast.Name):
            name=node.targets[0].id
            if name=='SUITE': values[name]=ast.literal_eval(node.value)
            elif name=='METHODS':
                assert isinstance(node.value,ast.Call) and isinstance(node.value.func,ast.Name) and node.value.func.id=='frozenset' and len(node.value.args)==1
                values[name]=ast.literal_eval(node.value.args[0])
    suite=values['SUITE']; methods=values['METHODS']
    if not re.fullmatch(r'[A-Za-z0-9_]+',suite) or not methods or any(not re.fullmatch(r'test[A-Za-z0-9_]+',m) for m in methods): raise ValueError('invalid expected test contract')
    return suite,set(methods)

def validate(log,suite,methods,rc):
    if rc != 0: raise ValueError('native exit nonzero')
    if not re.search(r'^//Telegram:'+re.escape(suite)+r'\s+PASSED\b',log,re.M): raise ValueError('missing native target PASS')
    pattern=re.compile(r"^Test Case '-\[([A-Za-z0-9_.]+) (test[A-Za-z0-9_]+)\]' (started\.|passed \([0-9.]+ seconds\)\.|failed \([0-9.]+ seconds\)\.)$",re.M)
    starts=set(); passed=set()
    allowed_classes={suite, f'{suite}Lib.{suite}',f'Telegram_{suite}Lib.{suite}'}
    for klass,method,event in pattern.findall(log):
        if klass not in allowed_classes or method not in methods: raise ValueError('unexpected native case')
        if event=='started.':
            if method in starts: raise ValueError('duplicate native start')
            starts.add(method)
        elif event.startswith('passed'):
            if method not in starts or method in passed: raise ValueError('duplicate or unstarted native pass')
            passed.add(method)
        else: raise ValueError('native method failed')
    if starts!=methods or passed!=methods: raise ValueError('missing expected native cases')
    summaries=re.findall(r'^\s*Executed (\d+) tests?, with (\d+) failures? \((\d+) unexpected\)',log,re.M)
    if not summaries or any((int(n),int(f),int(u))!=(len(methods),0,0) for n,f,u in summaries): raise ValueError('invalid native XCTest summary')
    return {m:'Passed' for m in sorted(passed)}

def main():
    p=argparse.ArgumentParser()
    p.add_argument('contract',type=Path);p.add_argument('log',type=Path);p.add_argument('receipt',type=Path);p.add_argument('native_exit',type=int);p.add_argument('--test-log',type=Path,required=True)
    a=p.parse_args()
    if a.log.is_symlink() or not a.log.is_file() or not 0<a.log.stat().st_size<=8*1024*1024: raise ValueError('invalid fresh native log')
    suite,methods=expected(a.contract)
    raw=a.log.read_bytes()
    if a.test_log.is_symlink() or not a.test_log.is_file() or not 0<a.test_log.stat().st_size<=8*1024*1024: raise ValueError('invalid Bazel test.log')
    transcript=a.test_log.read_bytes()
    # CLI receipt proves target status independently; exact per-method log is authoritative.
    target_lines='\n'.join(l for l in raw.decode('utf-8').splitlines() if l.startswith('//Telegram:'+suite+' '))
    results=validate(target_lines+'\n'+transcript.decode('utf-8'),suite,methods,a.native_exit)
    receipt={'schema':1,'suite':suite,'scope':'native local models only; no UI coverage','native_test_exit':0,'methods':results,'command_log_sha256':hashlib.sha256(raw).hexdigest(),'transcript_sha256':hashlib.sha256(transcript).hexdigest()}
    with a.receipt.open('x') as f: json.dump(receipt,f,indent=2)
    print(f'Verified {len(results)} distinct native XCTest methods from complete transcript.')
if __name__=='__main__': main()
