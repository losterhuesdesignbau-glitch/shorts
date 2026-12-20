"""Adapter contract tests. No network, no production credentials, no live links."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
from vf import reel
from vf.reel_browser import origin
from vf.reel_check import check_delivery, sha256_file, InvalidVideo
from vf.platforms import buffer_tiktok as buffer, instagram, youtube
from vf.platforms.base import PublishError


def reply(data,status=200,**headers):
    obj=Mock(status_code=status,headers=headers)
    obj.json.return_value=data
    return obj


class Contracts(unittest.TestCase):
    def setUp(self):
        no_http=patch('requests.adapters.HTTPAdapter.send', side_effect=AssertionError('Offline contracts only'))
        no_http.start()
        self.addCleanup(no_http.stop)
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file=Path(tmp.name)/'stub.mp4'
        self.file.write_bytes(b'broken'*14000)
        self.job={'size':self.file.stat().st_size,'id':'ri-'+'a'*64,
                  'metadata':{'youtube':{'title':'title','description':'desc'},
                              'instagram':{'caption':'reel'},'tiktok':{'title':'clip'}}}

    def test_false_mp4_and_limit(self):
        with self.assertRaises(InvalidVideo):
            check_delivery(self.file,sha256_file(self.file),self.job['size'])
        with self.assertRaises(InvalidVideo):
            check_delivery(self.file,sha256_file(self.file),self.job['size'],1000)
        self.file.write_bytes(b'\0\0\0 ftypisom'+b'\0'*80000)
        import subprocess
        with self.assertRaises(subprocess.CalledProcessError):
            check_delivery(self.file,sha256_file(self.file),self.file.stat().st_size)

    def test_dashboard_origin(self):
        for url in ('http://invalid.test','https://invalid.test?a=1','https://user@invalid.test','https://invalid.test/path'):
            with self.assertRaises(ValueError):origin(url)
        self.assertEqual(origin('https://dashboard.test/'),'https://dashboard.test')

    @patch.object(buffer,'media_url',return_value='mock-asset')
    @patch.object(buffer,'gql')
    def test_buffer_disclosure_and_no_replay(self,gql,media):
        for platform in ['tiktok','instagram']:
            gql.reset_mock()
            gql.return_value=({'createPost':{'post':{'id':'buffer01','status':'scheduled'}}},None)
            account={'id':'one'} if platform=='tiktok' else {'id':'account','channel':'one'}
            result=reel.post(platform,self.job,self.file,account,{})
            self.assertEqual(result,{'remote_id':'buffer:buffer01','status':'scheduled'})
            self.assertEqual(gql.call_count,1)
            self.assertEqual(gql.call_args.kwargs['retries'],0)
            payload=gql.call_args.args[1]['input']
            self.assertEqual(payload['channelId'],'one')
            self.assertEqual(payload['mode'],'shareNow')
            self.assertEqual(payload['schedulingType'],'automatic')
            self.assertTrue(payload['metadata'][platform]['isAiGenerated'])
            if platform=='instagram':self.assertEqual(payload['metadata'][platform]['type'],'reel')

    @patch.object(buffer,'gql')
    def test_buffer_receipts(self,gql):
        for status,state in [('scheduled','queued'),('sending','queued'),('sent','sent'),('draft','nonpublic'),
                             ('needs_approval','nonpublic'),('error','failed'),('unexpected','pending')]:
            data={'id':'123','channelId':'one','status':status,'externalLink':'https://invalid.test/ignore'}
            gql.return_value=({'post':data},None)
            self.assertEqual(reel.receipt('tiktok','buffer:123',{'id':'one'},{}),(state,None))
            with self.assertRaises(PublishError):reel.receipt('tiktok','buffer:123',{'id':'wrong'},{})

    @patch.dict('os.environ',{'BUFFER_TIKTOK_CHANNEL_ID':''})
    @patch.object(buffer,'gql')
    def test_missing_ambiguous_paused(self,gql):
        c=dict(id='one',service='tiktok',isLocked=False,isQueuePaused=False,isDisconnected=False,name='creator')
        for channels in [[],[c,c],[dict(c,isLocked=True)],[dict(c,isDisconnected=True)],[dict(c,isQueuePaused=True)]]:
            gql.side_effect=[({'account':{'organizations':[{'id':'org'}]}},None),({'channels':channels},None)]
            with self.assertRaises(PublishError):buffer.reel_channel('tiktok')

    @patch.object(youtube,'http')
    def test_youtube_disclosure(self,http):
        http.side_effect=[reply({},location='mock-session'),reply({'id':'vid','status':{'privacyStatus':'private'}})]
        result=reel.post('youtube',self.job,self.file,{'id':'one'},{'access_token':'mock'})
        self.assertEqual(result['privacy'],'private')
        status=http.call_args_list[0].kwargs['json']['status']
        self.assertEqual(status['privacyStatus'],'public')
        self.assertIs(status['containsSyntheticMedia'],True)

    @patch.object(reel,'get')
    def test_youtube_visibility(self,get):
        for privacy,stage,state in [('private','processed','nonpublic'),('public','uploaded','pending'),
                                    ('public','processed','public'),('public','failed','failed')]:
            get.return_value={'items':[{'id':'vid','snippet':{'channelId':'one'},
                                        'status':{'privacyStatus':privacy,'uploadStatus':stage}}]}
            resp,link=reel.receipt('youtube','vid',{'id':'one'},{})
            self.assertEqual(resp,state)
            self.assertEqual(bool(link),state=='public')

    @patch.object(buffer,'media_url',return_value='https://source.test/signed.mp4')
    @patch.object(instagram,'http')
    def test_graph_ig_label_and_publish_once(self,http,media):
        quota=reply({'data':[{'config':{'quota_total':10},'quota_usage':1}]})
        http.side_effect=[quota,reply({'id':'c'}),reply({'status_code':'FINISHED'}),reply({'id':'m'})]
        tok=dict(account_id='one',access_token='mock',graph_version='v27.0',graph_base='https://graph.facebook.com')
        job=dict(self.job,_cover_url='https://source.test/scoped-cover.jpg')
        self.assertEqual(reel.post('instagram',job,self.file,{'id':'one'},tok),{'remote_id':'m'})
        data=http.call_args_list[1].kwargs['data']
        self.assertEqual((data['media_type'],data['is_ai_generated']),('REELS','true'))
        self.assertEqual(data['video_url'],'https://source.test/signed.mp4')
        self.assertEqual(data['cover_url'],'https://source.test/scoped-cover.jpg')
        self.assertNotIn('thumb_offset',data)
        self.assertNotIn('upload_type',data)
        self.assertEqual(http.call_count,4)
        self.assertEqual(http.call_args_list[-1].kwargs['retries'],0)
        http.side_effect=[quota]
        with self.assertRaises(PublishError):
            reel.post('instagram',self.job,self.file,{'id':'one'},dict(tok,graph_version='v24.0'))

    @patch.object(buffer,'reel_channel',side_effect=PublishError('missing'))
    @patch.object(reel,'get')
    def test_instagram_login_cannot_guess_disclosure(self,get,channel):
        api=Mock()
        api.token.return_value=dict(account_id='one',graph_version='v24.0')
        get.side_effect=[{'user_id':'one','username':'creator'},{'data':[{'quota_usage':0,'config':{'quota_total':10}}]}]
        with self.assertRaises(PublishError):reel.target(api,'instagram')
        channel.assert_called_once_with('instagram','creator')

    @patch.object(reel,'get')
    def test_ig_over_quota(self,get):
        api=Mock()
        api.token.return_value=dict(account_id='one',graph_version='v24.0')
        get.side_effect=[{'user_id':'one','username':'creator'},{'data':[{'quota_usage':10,'config':{'quota_total':10}}]}]
        with self.assertRaises(InvalidVideo):reel.target(api,'instagram')

    def test_single_get_integrity(self):
        mock=Mock(local=None,bucket='test')
        size=70000
        job={'key':'reels/test.mp4','size':size,'limit':92000000}
        obj={'Body':Mock(),'ContentLength':size}
        mock.s3.get_object.return_value=obj
        for i,n in enumerate([size-1,size+1,size]):
            out=self.file.with_name('delivery'+str(i)+'.mp4')
            obj['Body'].iter_chunks.return_value=[b'a'*n]
            if n==size:
                reel.fetch_delivery(mock,job,out)
                self.assertEqual(out.stat().st_size,n)
            else:
                with self.assertRaises(InvalidVideo):
                    reel.fetch_delivery(mock,job,out)
            mock.s3.get_object.assert_called_once_with(Bucket='test',Key=job['key'],ChecksumMode='ENABLED')
            obj['Body'].close.assert_called_once()
            mock.reset_mock()
            obj['Body'].reset_mock()

    @patch.object(reel,'get')
    def test_verified_34_absence_fail_closed(self,get):
        job=dict(id='ri-030934b69376de7fc8361028e1bad8173dbdb5db49b7fb905680ced97a5ce26f',
            sha='aa75532d0bf23f2f9b33b4637515775feb5864f559e2689e47a95a6c57254e90',metadata={'title':'Tilt Room | MiiTown Games'})
        account={'id':'17841432202896108'}
        tok={'graph_base':'https://graph.facebook.com'}
        get.return_value={'data':[]}
        reel.check_instagram_absent(job,account,tok)
        get.return_value={'data':[{'media_product_type':'REELS','caption':'Tilt Room | MiiTown Games','timestamp':'2026-12-20T13:15:00Z'}]}
        with self.assertRaises(InvalidVideo):reel.check_instagram_absent(job,account,tok)
        get.return_value={'data':[],'paging':{'next':'https://graph.facebook.com/page'}}
        with self.assertRaises(InvalidVideo):reel.check_instagram_absent(job,account,tok)
        get.return_value={'data':[]}
        with self.assertRaises(InvalidVideo):reel.check_instagram_absent(dict(job,sha='wrong'),account,tok)
