import os
from hashlib import sha256
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from vf.reel_cover_delivery import fetch_cover, make_tiktok_cover_copy, _rgb, tiktok_covered_url
from vf.platforms import youtube, buffer_tiktok
from vf.platforms.base import PublishError
from vf.validate import InvalidVideo


def response(payload=None, status=200):
    obj = MagicMock(status_code=status)
    obj.json.return_value = payload
    return obj


class SignedCover(unittest.TestCase):
    def test_hash_and_scope(self):
        blob=b'\xff\xd8mock\xff\xd9'
        rid='ri-'+'a'*64
        path='/c/1797777777/'+'b'*64+'/'+rid+'/youtube/'+sha256(blob).hexdigest()+'.jpg'
        with tempfile.TemporaryDirectory() as td, patch('vf.reel_cover_delivery.http') as http:
            http.return_value = response()
            http.return_value.headers={'content-type':'image/jpeg'}
            http.return_value.iter_content.return_value=iter([blob[:5],blob[5:]])
            out=fetch_cover('https://vf.example',path,rid,'youtube',Path(td)/'cover.jpg')
            self.assertEqual(out.read_bytes(),blob)
            self.assertEqual(http.call_args.args,('GET','https://vf.example'+path))
            self.assertFalse(http.call_args.kwargs['allow_redirects'])
            for bad in (path.replace('youtube','instagram'), 'https://bad.example'+path, path+'?payload=1'):
                with self.assertRaises(InvalidVideo):
                    fetch_cover('https://vf.example',bad,rid,'youtube',Path(td)/'no.jpg')
            self.assertEqual(http.call_count,1)
            http.return_value.iter_content.return_value=iter([blob+b'!'])
            with self.assertRaises(InvalidVideo):
                fetch_cover('https://vf.example',path,rid,'youtube',Path(td)/'no.jpg')

    def test_tiktok_media_signature_and_lease(self):
        import hmac
        rid,sha='ri-'+'a'*64,'c'*64
        exp=12345+21600
        sig=hmac.new(b'secret',f'media.tiktok.{rid}.{sha}.{exp}'.encode(),'sha256').hexdigest()
        self.assertEqual(tiktok_covered_url('https://vf.example','secret',rid,sha,12345),
                         f'https://vf.example/mt/{exp}/{sig}/{rid}/{sha}.mp4')


class YoutubeCover(unittest.TestCase):
    def test_wait_then_post_exact_bytes(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'cover.jpg'
            blob=b'\xff\xd8mock\xff\xd9'; p.write_bytes(blob)
            with patch.object(youtube,'http') as http, patch.object(youtube.time,'sleep'):
                http.side_effect=[
                    response({'items':[{'id':'abc','processingDetails':{'processingStatus':'processing'}}]}),
                    response({'items':[{'id':'abc','processingDetails':{'processingStatus':'succeeded'}}]}),
                    response({'items':[{'medium':{'width':320}}]})]
                self.assertIn('bestätigt', youtube.set_thumbnail('token','abc',{'_cover_path':p}))
                self.assertEqual([x.args[0] for x in http.call_args_list],['GET','GET','POST'])
                self.assertEqual(http.call_args.kwargs['data'],blob)
                self.assertEqual(http.call_args.kwargs['params'],{'videoId':'abc','uploadType':'media'})

    def test_terminal_failure_does_not_send_thumbnail(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'cover.jpg'; p.write_bytes(b'\xff\xd8mock\xff\xd9')
            with patch.object(youtube,'http') as http:
                http.return_value=response({'items':[{'id':'abc','processingDetails':{'processingStatus':'failed'}}]})
                self.assertIn('nicht gesetzt',youtube.set_thumbnail('token','abc',{'_cover_path':p}))
                self.assertEqual(http.call_count,1)
                self.assertEqual(http.call_args.args[0],'GET')


class BufferCover(unittest.TestCase):
    def test_exact_zero_offset_and_ai(self):
        meta={'_reel_ai':True,'_buffer_service':'tiktok','_buffer_channel':'channel',
              '_media_url':'https://vf.example/mt/123/sig/rid/digest.mp4',
              '_cover_frame_ms':0,'tiktok':{'title':'test'}}
        with patch.object(buffer_tiktok,'gql') as gql:
            gql.return_value=({'createPost':{'post':{'id':'post','status':'scheduled'}}},None)
            result=buffer_tiktok.publish(None,0,{},meta,{},'record',0)
            data=gql.call_args.args[1]['input']
            self.assertEqual(result['remote_id'],'buffer:post')
            self.assertEqual(data['assets'],[{'video':{'url':meta['_media_url'],'metadata':{'thumbnailOffset':0}}}])
            self.assertEqual(data['metadata'],{'tiktok':{'isAiGenerated':True}})
            self.assertEqual(gql.call_args.kwargs['retries'],0)

    def test_invalid_offset_never_posts_and_missing_cover_keeps_old_shape(self):
        meta={'_reel_ai':True,'_buffer_service':'tiktok','_buffer_channel':'channel',
              '_media_url':'https://vf.example/m/video.mp4','tiktok':{'title':'test'}}
        with patch.object(buffer_tiktok,'gql') as gql:
            with self.assertRaises(PublishError):
                buffer_tiktok.publish(None,0,{},dict(meta,_cover_frame_ms=True),{},'record',0)
            self.assertEqual(gql.call_count,0)
            gql.return_value=({'createPost':{'post':{'id':'post','status':'scheduled'}}},None)
            buffer_tiktok.publish(None,0,{},meta,{},'record',0)
            self.assertEqual(gql.call_args.args[1]['input']['assets'],[{'video':{'url':meta['_media_url']}}])


@unittest.skipUnless(os.getenv('VF_COVER_MEDIA_TEST') and shutil.which('ffmpeg'),'opt-in full 61-second FFmpeg test')
class DerivativeMedia(unittest.TestCase):
    def test_frame_zero_only_original_preserved(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'original.mp4'; cover=Path(td)/'cover.jpg'; out=Path(td)/'delivery.mp4'
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=blue:s=1080x1920:r=60:d=61',
                            '-f','lavfi','-i','anullsrc=r=48000:cl=stereo','-t','61','-c:v','libx264',
                            '-pix_fmt','yuv420p','-preset','ultrafast','-threads','3','-c:a','aac',str(p)],check=True)
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=orange:s=1080x1920',
                            '-frames:v','1','-threads','2',str(cover)],check=True)
            digest=sha256(p.read_bytes()).hexdigest()
            proof=make_tiktok_cover_copy(p,cover,out,{'sha':digest,'duration':61,'frames':3660},92_000_000)
            self.assertEqual((proof['duration'],proof['frames'],proof['offset_ms']),(61,3660,0))
            self.assertEqual(sha256(p.read_bytes()).hexdigest(),digest)
            snap = _rgb(out,.034)
            original = _rgb(p,.034)
            self.assertLess(sum(abs(x-y) for x,y in zip(snap,original))/len(snap),4)
