"""Checked per-reel JPEG and isolated TikTok delivery variant."""
from contextlib import closing
from hashlib import sha256
import json
import hmac
import time
from pathlib import Path
import re
import subprocess
from urllib.parse import urlsplit

from .platforms.base import http
from .reel_check import check_delivery, require, sha256_file

MAX_COVER = 2_000_000


def fetch_cover(base, signed_path, rid, platform, dest):
    """Read only a canonical path from the job-scoped claim, no redirects/auth."""
    origin = urlsplit(base)
    require(origin.scheme == 'https' and origin.hostname and origin.username is None
            and origin.password is None and not origin.query and not origin.fragment
            and origin.path in ('', '/'))
    require(re.fullmatch(r'ri-[0-9a-f]{64}', rid) and platform in ('youtube', 'tiktok'))
    m = re.fullmatch(r'/c/[0-9]{10}/[0-9a-f]{64}/'+rid+'/'+platform+r'/([0-9a-f]{64})\.jpg',
                     signed_path)
    require(m is not None)
    with closing(http('GET', base.rstrip('/')+signed_path, retries=0, timeout=20,
                      allow_redirects=False, stream=True)) as r:
        require(r.status_code == 200 and r.headers.get('content-type', '').split(';')[0] == 'image/jpeg')
        data = bytearray()
        for chunk in r.iter_content(chunk_size=65536):
            require(len(data)+len(chunk)<=MAX_COVER)
            data.extend(chunk)
    require(data.startswith(b'\xff\xd8') and data.endswith(b'\xff\xd9') and sha256(data).hexdigest()==m[1])
    with Path(dest).open('xb') as f:
        f.write(data)
    return Path(dest)


def tiktok_covered_url(base, secret, rid, cover_digest, now=None):
    origin = urlsplit(base)
    require(origin.scheme=='https' and origin.hostname and origin.username is None
            and origin.password is None and not origin.query and not origin.fragment
            and origin.path in ('','/'))
    require(re.fullmatch(r'ri-[0-9a-f]{64}',rid) and re.fullmatch(r'[0-9a-f]{64}',cover_digest))
    exp = int(time.time() if now is None else now)+6*3600
    sig = hmac.new(secret.encode(),f'media.tiktok.{rid}.{cover_digest}.{exp}'.encode(),'sha256').hexdigest()
    return f'{base.rstrip("/")}/mt/{exp}/{sig}/{rid}/{cover_digest}.mp4'


def _track(path, args, image=False):
    demux = 'image2' if image else 'mov'
    return json.loads(subprocess.check_output(
        ['ffprobe','-v','error','-protocol_whitelist','file','-f',demux,
         *args,'-of','json',str(path)], timeout=25))


def _rgb(path, timestamp=None):
    demux = 'image2' if timestamp is None else 'mov'
    return subprocess.check_output(
        ['ffmpeg','-nostdin','-v','error','-protocol_whitelist','file','-f',demux,'-i',str(path),
         *([] if timestamp is None else ['-ss',f'{timestamp:.3f}']),
         '-frames:v','1','-vf','scale=54:96,format=rgb24','-an','-f','rawvideo','-'],timeout=25)


def make_tiktok_cover_copy(source, cover, dest, proof, limit):
    """Add the same design to the first frame of a new, checked delivery only.

    Do not overwrite or add duration to the trusted master. Return proof only
    after a decoded frame matches the JPEG and differs from the original frame.
    """
    source,cover,dest = map(Path,(source,cover,dest))
    require(source.resolve()!=dest.resolve() and not dest.exists() and not dest.is_symlink())
    require((proof['duration'],proof['frames']) in ((60,1440),(61,3660),(14,420),(15,450)))
    fps=proof['frames']//proof['duration']
    require((fps,proof['duration']) in ((24,60),(60,61),(30,14),(30,15)))
    require(sha256_file(source)==proof['sha'])
    inputs=_track(cover,['-select_streams','v:0','-show_streams'],image=True)['streams']
    require(len(inputs)==1 and (inputs[0]['codec_name'],inputs[0]['width'],inputs[0]['height'])==('mjpeg',1080,1920))
    frames=proof['frames']
    offset=0
    rate=max(1600,min(10000,int((min(limit,92_000_000)-2_000_000)*8/proof['duration']/1000)-500))
    try:
        subprocess.run(
            ['ffmpeg','-nostdin','-n','-v','error','-filter_complex_threads','1',
             '-protocol_whitelist','file','-f','mov','-i',str(source),
             '-protocol_whitelist','file','-f','image2','-i',str(cover),
             '-filter_complex',f"[0:v]setpts=PTS-STARTPTS[orig];[1:v]format=yuv420p[cover];[orig][cover]overlay=enable='eq(n,0)':eof_action=repeat[out]",
             '-map','[out]','-map','0:a:0','-map_metadata','-1','-r',str(fps),'-fps_mode','cfr',
             '-frames:v',str(frames),'-c:v','libx264','-preset','veryfast','-threads','3',
             '-pix_fmt','yuv420p','-b:v',f'{rate}k','-maxrate',f'{rate}k','-bufsize',f'{rate}k',
             '-c:a','copy','-movflags','+faststart',str(dest)],check=True,timeout=420)
        final=check_delivery(dest,sha256_file(dest),dest.stat().st_size,limit)
        require((final['frames'],final['duration'])==(frames,proof['duration']) and sha256_file(source)==proof['sha'])
        actual, expected, before = _rgb(dest,offset/1000),_rgb(cover),_rgb(source,offset/1000)
        require(len(actual)==len(expected)==len(before)==54*96*3)
        score=lambda a,b: sum(abs(x-y) for x,y in zip(a,b))/len(a)
        require(score(actual,expected)<13 and score(actual,expected)<score(actual,before))
        return {**final,'offset_ms':offset,'cover_sha':sha256_file(cover)}
    except Exception:
        dest.unlink(missing_ok=True)
        raise
