"""Checks applied to every imported delivery, locally and inside Engine 2."""
import json
import subprocess
from pathlib import Path
from .validate import InvalidVideo, sha256_file

MAX = 92_000_000


def require(condition):
    if not condition:
        raise InvalidVideo('Invalid Reel delivery')


def check_delivery(file, sha, size, limit=MAX):
    p = Path(file)
    require(65536 <= p.stat().st_size == size <= min(MAX, limit))
    require(sha256_file(p) == sha)
    with p.open('rb') as stream:
        header = stream.read(12)
    require(header[4:8] == b'ftyp' and header[8:] in (b'isom', b'iso2', b'mp41', b'mp42', b'avc1'))
    # Force the MOV demuxer. No playlists or network protocols for imported media.
    args = ['-v', 'error', '-protocol_whitelist', 'file', '-f', 'mov']
    print('Container and digest verified', flush=True)
    data = json.loads(subprocess.check_output(
        ['ffprobe', *args, '-show_format', '-show_streams', '-of', 'json', str(p)],
        timeout=45, stderr=subprocess.DEVNULL))
    print('FFprobe completed', flush=True)
    streams = data['streams']
    require(len(streams) == 2)
    v, a = sorted(streams, key=lambda s: s['codec_type'], reverse=True)
    require((v['codec_name'], v['codec_tag_string'], v['width'], v['height'], v['pix_fmt']) == ('h264','avc1',1080,1920,'yuv420p'))
    profile = {('24/1', '1440'): (60, 1440), ('60/1', '3660'): (61, 3660), ('30/1', '420'): (14, 420), ('30/1', '450'): (15, 450)}.get(
        (v['avg_frame_rate'], v['nb_frames']))
    require(profile is not None)
    duration, frames = profile
    print('Video profile verified', flush=True)
    require(v.get('sample_aspect_ratio', '1:1') in ('1:1', 'N/A'))
    require(not any(s.get('rotation') for s in v.get('side_data_list', [])))
    require((a['codec_name'], a['channels'], a['sample_rate']) == ('aac',2,'48000'))
    for track in (data['format'], a, v):
        require(abs(float(track['duration']) - duration) < 0.025 and abs(float(track.get('start_time', 0))) < 0.025)
    print('Geometry, audio and timings verified', flush=True)
    progress = subprocess.check_output(
        ['ffmpeg','-nostdin','-xerror', *args, '-threads','3','-i',str(p),'-map','0:v','-map','0:a',
         '-fps_mode','passthrough','-progress','pipe:1','-f','null','-'], timeout=240, stderr=subprocess.DEVNULL, text=True)
    values = dict(line.split('=',1) for line in progress.splitlines() if '=' in line)
    require(int(values['frame']) == frames and values['progress'] == 'end')
    return {'sha':sha,'size':size,'frames':frames,'duration':duration}
