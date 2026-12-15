"""Single command for a trusted Reality Repair render project. Never reads cloud credentials."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile
from .reel_check import check_delivery, require, sha256_file, MAX


def prepare(root, out, limit, render=False):
    root = root.resolve()
    out.mkdir(parents=True, exist_ok=True)
    checks = root / 'qa/films.sha256'
    if render:
        require(not checks.exists() and not list(root.glob('*.mp4')))
        for script in ('build.sh', 'finish.sh'):
            subprocess.run(['bash', script], cwd=root, check=True)
        print('Review the new cut, complete qa/final.json, then resume without --render.')
        if not (root/'qa/final.json').is_file():
            raise SystemExit('Render complete. Visual and audio review pending.')
    decision = json.loads((root / 'qa/final.json').read_text())
    require(sha256_file(checks) == decision['files'])
    require(all(decision[k].startswith('PASS ') and len(decision[k])>25
                for k in ('hook','voice','grip','pace','outcome')))
    require('PASS bind-space regression' in (root/'qa/lock.log').read_text())
    require((root/'qa/validation.log').read_text().count('VALID') == 2)
    sha, name = checks.read_text().splitlines()[0].split(maxsplit=1)
    require(Path(name).name == name and name.endswith('.mp4') and 'chat' not in name.lower())
    master = root/name
    require(sha256_file(master) == sha and 20_000_000 <= limit <= MAX)
    lines = [s.split('|',2)[2] for s in (root/'lines.tsv').read_text().splitlines() if s]
    target = out / (sha + '.mp4')
    manifest = target.with_suffix('.json')
    if target.exists() or manifest.exists():
        require(target.is_file() and manifest.is_file())
        m = json.loads(manifest.read_text())
        require(m['source']==sha and m['script']==' '.join(lines)[:1600])
        check_delivery(target,m['sha'],m['size'],limit)
        return target, manifest
    # Reserve AAC, mux overhead and a rate-control margin. Never fall back to a chat encode.
    rate = min(11100, int(limit*8/60000)-760)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        file = (Path(tmp)/'reel.mp4').resolve()
        subprocess.run(['ffmpeg','-nostdin','-v','error','-n','-threads','3','-i',str(master),
            '-map','0:v:0','-map','0:a:0','-map_metadata','-1','-vf','ass=English.ass','-c:v','libx264',
            '-threads','7','-preset','medium','-pix_fmt','yuv420p','-g','48','-b:v',f'{rate}k',
            '-maxrate',f'{rate+500}k','-bufsize','5000k','-c:a','copy','-movflags','+faststart',str(file)],
            check=True,cwd=root)
        result = check_delivery(file,sha256_file(file),file.stat().st_size,limit)
        result.update(source=sha, script=' '.join(lines)[:1600], version=1)
        file.rename(target)
        manifest.write_text(json.dumps(result,ensure_ascii=False))
    print('Ready for private import',target.name, result['size'], result['sha'])
    return target, manifest


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('project',type=Path)
    parser.add_argument('out',type=Path)
    parser.add_argument('--limit',type=int,default=MAX)
    parser.add_argument('--render',action='store_true')
    parser.add_argument('--dashboard',help='Trusted ViralFlow HTTPS origin for browser handoff')
    parser.add_argument('--mode',choices=('private','check','public'),default='private')
    parser.add_argument('--accounts',nargs=3,metavar=('INSTAGRAM','TIKTOK_BUFFER','YOUTUBE'),help='Public account IDs only')
    args=parser.parse_args()
    if args.mode=='public' and not args.accounts:
        parser.error('Public mode requires account IDs from the approved dashboard view')
    if args.mode!='private' and not args.dashboard:
        parser.error('Dashboard required for this mode')
    delivery=prepare(args.project,args.out,args.limit,args.render)
    if args.dashboard:
        from .reel_browser import handoff
        accounts=dict(zip(('instagram','tiktok','youtube'),args.accounts)) if args.accounts else None
        handoff(args.dashboard,*delivery,args.mode,accounts)
