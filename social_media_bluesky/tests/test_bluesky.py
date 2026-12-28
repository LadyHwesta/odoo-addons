# -*- coding: utf-8 -*-
import base64
import io
import os
from unittest.mock import MagicMock, patch

from PIL import Image

from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged

from ..models.social_account import MAX_IMAGE_BYTES, small_enough, text_facets

REQUEST = 'odoo.addons.social_media_bluesky.models.social_account.requests.request'


def answer(data=None, status=200):
    return MagicMock(ok=status < 400, status_code=status, content=b'x', json=lambda: data or {})


@tagged('post_install', '-at_install')
class TestBluesky(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.media = cls.env.ref('social_media_bluesky.social_media_bluesky')
        cls.account = cls.env['social.account'].create({
            'name': 'DJ', 'username': 'dj.test', 'media_id': cls.media.id, 'remote_ref': 'did:plc:abc',
            'bluesky_handle': 'dj.test', 'bluesky_app_password': 'secret-app-pass'})

    def _bluesky(self, verb, url, **kwargs):
        self.calls.append((url.rsplit('/', 1)[-1], kwargs))
        method = self.calls[-1][0]
        if method == 'com.atproto.server.createSession':
            if kwargs['json']['password'] == 'wrong':
                return answer({'error': 'AuthenticationRequired', 'message': 'Invalid'}, 401)
            return answer({'did': 'did:plc:abc', 'handle': 'dj.test', 'accessJwt': 'jwt'})
        if method == 'app.bsky.actor.getProfile':
            return answer({'displayName': 'DJ Test', 'followersCount': 7})
        if method == 'com.atproto.repo.uploadBlob':
            return answer({'blob': {'ref': 'pic'}})
        if method == 'com.atproto.repo.createRecord':
            return answer({'uri': 'at://did:plc:abc/app.bsky.feed.post/3kxyz'})
        if method == 'app.bsky.feed.getPosts':
            return answer({'posts': [{'uri': uri, 'likeCount': 3, 'replyCount': 1, 'repostCount': 2, 'quoteCount': 1}
                                     for uri in kwargs['params']['uris']]})
        return answer()

    def setUp(self):
        super().setUp()
        self.calls = []
        self.enterContext(patch(REQUEST, side_effect=self._bluesky))

    def test_links_and_hashtags_are_counted_in_bytes(self):
        text = "Café night 🎧 https://djembass.com/event/a-1. Then #DrumAndBass, not C# or https://x.test/#top"
        found = []
        for facet in text_facets(text):
            span = facet['index']
            found.append((text.encode()[span['byteStart']:span['byteEnd']].decode(), facet['features'][0]))
        self.assertEqual(
            [part for part, _feature in found],
            ['https://djembass.com/event/a-1', 'https://x.test/#top', '#DrumAndBass'])
        self.assertEqual(found[0][1]['uri'], 'https://djembass.com/event/a-1')
        self.assertEqual(found[2][1]['tag'], 'DrumAndBass')

    def test_big_pictures_are_shrunk(self):
        image = Image.frombytes('RGB', (1400, 1400), os.urandom(1400 * 1400 * 3))
        out = io.BytesIO()
        image.save(out, 'PNG')
        raw, mimetype, _size = small_enough(out.getvalue(), 'image/png')
        self.assertLessEqual(len(raw), MAX_IMAGE_BYTES)
        self.assertEqual(mimetype, 'image/jpeg')

    def test_adding_an_account(self):
        self.account.unlink()
        wizard = self.env['wizard.social.account'].create({
            'media_id': self.media.id, 'bluesky_handle': '@DJ.test ', 'bluesky_app_password': 'app-pass'})
        account = self.env['social.account'].browse(wizard.action_associate_social_account()['res_id'])
        self.assertEqual(account.name, 'DJ Test')
        self.assertEqual(account.follower_count, 7)
        self.assertEqual(account.bluesky_handle, 'dj.test')
        self.assertFalse(wizard.bluesky_app_password)

    def test_wrong_password_adds_nothing(self):
        before = self.env['social.account'].search_count([])
        wizard = self.env['wizard.social.account'].create({
            'media_id': self.media.id, 'bluesky_handle': 'dj.test', 'bluesky_app_password': 'wrong'})
        with self.assertRaises(Exception) as caught:
            wizard.action_associate_social_account()
        self.assertIn('app password', str(caught.exception))
        self.assertEqual(self.env['social.account'].search_count([]), before)

    def test_posting_with_a_picture(self):
        out = io.BytesIO()
        Image.new('RGB', (80, 40), 'red').save(out, 'JPEG')
        picture = self.env['ir.attachment'].create({
            'name': 'a.jpg', 'datas': base64.b64encode(out.getvalue()), 'mimetype': 'image/jpeg',
            'description': 'A red flyer'})
        post = self.env['social.post'].create({
            'account_ids': [(6, 0, self.account.ids)], 'message': 'Come along https://djembass.com',
            'image_ids': [(6, 0, picture.ids)]})
        post.action_create_post_account()
        self.assertEqual(post.state, 'published')
        line = post.post_account_ids
        self.assertEqual(line.post_account_url, 'https://bsky.app/profile/did:plc:abc/post/3kxyz')
        record = [kw for name, kw in self.calls if name == 'com.atproto.repo.createRecord'][0]['json']['record']
        self.assertEqual(record['embed']['images'][0]['alt'], 'A red flyer')
        self.assertEqual(record['embed']['images'][0]['aspectRatio'], {'width': 80, 'height': 40})
        self.assertEqual(len(record['facets']), 1)
        self.account._refresh_post_statistics(line)
        self.assertEqual((line.like_count, line.comment_count, line.share_count), (3, 1, 3))

    def test_too_long_is_not_sent(self):
        post = self.env['social.post'].create({
            'account_ids': [(6, 0, self.account.ids)], 'message': 'a' * 301})
        self.assertIn('300', post.message_error)
        post.action_create_post_account()
        self.assertEqual(post.state, 'draft')
        self.assertEqual(post.post_account_ids.state, 'failed')
        self.assertFalse(self.calls)

    def test_updating_with_another_account_is_refused(self):
        self.account.remote_ref = 'did:plc:other'
        with self.assertRaises(UserError):
            self.account._bluesky_connect('dj.test', 'app-pass')
