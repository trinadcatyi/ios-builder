from pathlib import Path
import html,json,os,tempfile
from .model import GlexBuildError

def dashboard(root: Path, output: Path):
    reports=root/'.glexbuild'/'reports'; rows=[]; outcomes=[]
    for path in sorted(reports.glob('*.json'),reverse=True)[:100]:
        if path.is_symlink() or not path.is_file() or path.stat().st_size>100_000:continue
        try:r=json.loads(path.read_text()); fields=[r[k] for k in ('run_id','system','profile','status','elapsed_seconds','cache_key')];fields[-1]=str(fields[-1])[:12]
        except (ValueError,TypeError,KeyError):continue
        badge='pass' if fields[3]=='passed' else 'fail'
        rows.append('<tr>'+''.join('<td>'+('<span class="'+badge+'">'+html.escape(str(x))+'</span>' if i==3 else html.escape(str(x)))+'</td>' for i,x in enumerate(fields))+'</tr>')
        outcomes.append(fields[3])
    doc='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>GlexBuild / Local build history</title><style>:root{color-scheme:dark;--muted:#a0a9b8;--line:#26303f}*{box-sizing:border-box}body{margin:0;background:#0b0e14;color:#e8ecf1;font:16px/1.5 system-ui,sans-serif}main{max-width:1060px;margin:64px auto;padding:0 24px}header{border-bottom:1px solid var(--line);margin-bottom:28px;padding-bottom:24px}small{color:#6bcead;letter-spacing:.13em;text-transform:uppercase}h1{font-size:38px;letter-spacing:-.04em;margin:8px 0}p{color:var(--muted)}aside{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:0 0 24px}.metric{border:1px solid var(--line);border-radius:12px;padding:15px 20px;background:#111720}.metric span{display:block;color:var(--muted);font-size:13px}.metric strong{letter-spacing:-.03em;font-size:28px}.pass,.fail{display:inline-block;font-size:12px;padding:2px 9px;border-radius:20px;font-weight:600}.pass{background:#15302b;color:#81e0bd}.fail{background:#342025;color:#ffb4bc}@media(max-width:600px){main{margin:28px auto;padding:0 12px}aside{grid-template-columns:1fr}h1{font-size:30px}}section{overflow:auto;border:1px solid var(--line);border-radius:12px;background:#111720}table{width:100%;border-collapse:collapse;white-space:nowrap}th,td{text-align:left;padding:14px 18px;font-size:13px;border-bottom:1px solid var(--line)}th{color:var(--muted);font-weight:600}tr:last-child td{border-bottom:0}footer{margin-top:24px;color:var(--muted);font-size:13px}</style><main><header><small>GlexBuild · Local</small><h1>Build history</h1><p>Measured local process results. A passing build is not proof of native iOS validation.</p></header><aside aria-label="Build summary"><div class="metric"><span>Recorded runs</span><strong>'''+str(len(rows))+'''</strong></div><div class="metric"><span>Passed processes</span><strong>'''+str(outcomes.count('passed'))+'''</strong></div><div class="metric"><span>Failed processes</span><strong>'''+str(len(rows)-outcomes.count('passed'))+'''</strong></div></aside><section><table><thead><tr><th>Run</th><th>System</th><th>Profile</th><th>Status</th><th>Seconds</th><th>Cache key</th></tr></thead><tbody>'''+('\n'.join(rows) if rows else '<tr><td colspan="6">No recorded builds.</td></tr>')+'''</tbody></table></section><footer>Private local data · No network calls · No source or secret values are included.</footer></main></html>'''
    if output.exists() or output.is_symlink():raise GlexBuildError('Dashboard output exists')
    fd,tmp=tempfile.mkstemp(prefix='.glexbuild-report-',dir=output.parent)
    try:
        with os.fdopen(fd,'w') as f:f.write(doc);f.flush();os.fsync(f.fileno())
        os.link(tmp,output)
    finally:os.unlink(tmp)
    return {'report':output.name,'runs':len(rows),'network':False}
