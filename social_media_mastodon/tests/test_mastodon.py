# -*- coding: utf-8 -*-
import base64
import io
from unittest.mock import MagicMock, patch

from PIL import Image

from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged

MODULE = 'odoo.addons.social_media_mastodon.models.social_account'


@tagged('post_install', '-at_install')
class TestMastodon(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.media = cls.env.ref('social_media_mastodon.social_media_mastodon')
        cls.account = cls.env['social.account'].create({
            'name': 'DJ', 'username': 'dj@music.example.com', 'media_id': cls.media.id,
            'remote_ref': '42@music.example.com', 'mastodon_server': 'music.example.com', 'mastodon_token': 'token'})

    def setUp(self):
        super().setUp()
        self.calls, self.address, self.processing = [], '93.184.216.34', 1
        self.enterContext(patch(MODULE + '.requests.request', side_effect=self._mastodon))
        self.enterContext(patch(MODULE + '.time.sleep'))
        self.enterContext(patch(
            MODULE + '.socket.getaddrinfo', side_effect=lambda *a, **k: [(2, 1, 6, '', (self.address, 443))]))

    def _mastodon(self, verb, url, **kwargs):
        path = url.split('/', 3)[3]
        self.calls.append((verb, path, kwargs))
        status, data = 200, {}
        if path == 'api/v1/accounts/verify_credentials':
            data = {'id': '42', 'username': 'dj', 'display_name': 'DJ Test', 'followers_count': 9}
        elif path == 'api/v2/instance':
            data = {'configuration': {'statuses': {'max_characters': 1000}}}
        elif path == 'api/v2/media':
            status, data = 202, {'id': '7'}
        elif path == 'api/v1/media/7':
            status, data = (206, {'id': '7'}) if self.processing else (200, {'id': '7'})
            self.processing = 0
        elif path.startswith('api/v1/statuses'):
            data = {'id': '99', 'url': 'https://music.example.com/@dj/99', 'favourites_count': 4,
                    'replies_count': 2, 'reblogs_count': 1}
        return MagicMock(status_code=status, json=lambda: data)

    def test_adding_an_account(self):
        self.account.unlink()
        wizard = self.env['wizard.social.account'].create({
            'media_id': self.media.id, 'mastodon_server': 'https://Music.example.com/', 'mastodon_token': 'abc'})
        account = self.env['social.account'].browse(wizard.action_associate_social_account()['res_id'])
        self.assertEqual(account.username, 'dj@music.example.com')
        self.assertEqual(account.mastodon_characters, 1000)
        self.assertEqual(account.web_url, 'https://music.example.com/@dj')

    def test_only_public_servers(self):
        for address in ('127.0.0.1', '192.168.30.1', '10.77.0.1', '169.254.169.254', '::1'):
            self.address = address
            with self.assertRaises(UserError):
                self.env['social.account']._mastodon_connect('music.example.com', 'abc')
        for server in ('localhost', '127.0.0.1', 'a.com:8069', 'a.com/x', 'user@a.com', ''):
            with self.assertRaises(UserError):
                self.env['social.account']._mastodon_connect(server, 'abc')
        self.assertFalse(self.calls)

    def test_posting_waits_for_the_picture(self):
        out = io.BytesIO()
        Image.new('RGB', (80, 40), 'red').save(out, 'JPEG')
        picture = self.env['ir.attachment'].create({
            'name': 'a.jpg', 'datas': base64.b64encode(out.getvalue()), 'mimetype': 'image/jpeg',
            'description': 'A red flyer'})
        post = self.env['social.post'].create({
            'account_ids': [(6, 0, self.account.ids)], 'message': 'Come along', 'image_ids': [(6, 0, picture.ids)]})
        post.action_create_post_account()
        self.assertEqual(post.state, 'published')
        line = post.post_account_ids
        self.assertEqual(line.post_account_url, 'https://music.example.com/@dj/99')
        upload = [kw for _verb, path, kw in self.calls if path == 'api/v2/media'][0]
        self.assertEqual(upload['data']['description'], 'A red flyer')
        sent = [kw for _verb, path, kw in self.calls if path == 'api/v1/statuses'][0]
        self.assertEqual(sent['json'], {'status': 'Come along', 'visibility': 'public', 'media_ids': ['7']})
        self.assertTrue(sent['headers']['Idempotency-Key'])
        self.assertFalse(sent['allow_redirects'])
        self.account._refresh_post_statistics(line)
        self.assertEqual((line.like_count, line.comment_count, line.share_count), (4, 2, 1))

    def test_length_counts_links_as_23(self):
        link = 'https://example.com/' + 'a' * 400
        post = self.env['social.post'].create({
            'account_ids': [(6, 0, self.account.ids)], 'message': 'x' * 470 + ' ' + link})
        self.assertFalse(post.message_error)
        post.message = 'x' * 480 + ' ' + link
        self.assertIn('500', post.message_error)
