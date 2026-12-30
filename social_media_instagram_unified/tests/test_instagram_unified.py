# -*- coding: utf-8 -*-
import base64
import io
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import requests
from PIL import Image

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import HttpCase, tagged
from odoo.tools import mute_logger

from odoo.addons.social_media_base.exceptions import SocialCredentialsError

GRAPH = 'https://graph.facebook.com/v27.0/'
CALLBACK_LOG = 'odoo.addons.social_media_instagram.controllers.social_media_instagram'
real_request = requests.Session.request


class FakeMeta:
    """Answers like Meta's guide says, and refuses everything else."""

    def __init__(self):
        self.calls = []
        self.accounts = [{'id': '178', 'username': 'djtest'}]
        self.token = {'access_token': 'TOKEN', 'token_type': 'bearer'}
        self.fail = {}

    def __call__(self, session, method, url, params=None, data=None, json=None, **kwargs):
        if urlsplit(url).hostname in ('127.0.0.1', 'localhost'):
            return real_request(session, method, url, params=params, data=data, json=json, **kwargs)
        assert url.startswith(GRAPH), "called %s" % url
        path = url[len(GRAPH):]
        values = {**(params or {}), **(data or {}), **(json or {})}
        self.calls.append((method.upper(), path, values))
        status, answer = 200, self.answer(method.upper(), path, values)
        if path in self.fail:
            status, answer = self.fail[path]
        response = requests.Response()
        response.status_code = status
        response._content = __import__('json').dumps(answer).encode()
        return response

    def answer(self, method, path, values):
        if path == 'oauth/access_token':
            assert values['code'] == 'CODE' and values['client_secret'] == 'SECRET' and values['client_id'] == '111'
            assert values['redirect_uri'].endswith('/social_instagram/callback')
            return self.token
        assert values['access_token'] == self.token['access_token'], "%s without the token" % path
        if path == 'me/assigned_instagram_accounts':
            return {'data': self.accounts}
        ref, _sep, rest = path.partition('/')
        names = {account['id']: account['username'] for account in self.accounts}
        if ref in names:
            if not rest:
                assert set(values['fields'].split(',')) == {'id', 'username', 'profile_picture_url', 'followers_count'}
                return {'id': ref, 'username': names[ref], 'followers_count': 42}
            if (method, rest) == ('GET', 'media'):
                return {'data': []}
            if (method, rest) == ('POST', 'media'):
                assert values['image_url'].startswith('http') and values['caption']
                return {'id': '900'}
            if (method, rest) == ('POST', 'media_publish'):
                assert values['creation_id'] == '900'
                return {'id': '901'}
        if path == '900':
            return {'status_code': 'FINISHED'}
        if path == '901':
            return {'like_count': 3, 'comments_count': 1}
        if (method, path) == ('GET', '901/insights'):   # asked by social_media_meta
            return {'data': [{'name': 'views', 'values': [{'value': 20}]}]}
        if (method, path) == ('GET', '901/comments'):
            return {'data': [{'id': '5', 'text': 'Nice', 'username': 'fan', 'timestamp': '2027-01-01T00:00:00+0000'}]}
        raise AssertionError("Meta has no %s %s" % (method, path))


@tagged('post_install', '-at_install')
class TestInstagramUnified(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.media = cls.env.ref('social_media_instagram.social_media_instagram')
        cls.admin = cls.env.ref('base.user_admin')
        cls.admin.group_ids |= cls.env.ref('social_media_base.group_social_media_manager')

    def setUp(self):
        super().setUp()
        self.meta = FakeMeta()
        meta = self.meta
        self.startPatcher(patch.object(
            requests.Session, 'request', lambda session, method, url, **kw: meta(session, method, url, **kw)))

    def wizard(self, **values):
        return self.env['wizard.social.account'].with_user(self.admin).create({
            'media_id': self.media.id, 'instagram_app_id': ' 111 ', 'instagram_app_secret': 'SECRET',
            'instagram_config_id': '30061', **values})

    def accounts(self):
        return self.env['social.account'].with_context(active_test=False).search([('media_type', '=', 'instagram')])

    def connect(self, **values):
        """All the way: the button, Meta's screens, and back."""
        wizard = self.wizard(**values)
        wizard.action_associate_social_account()
        self.authenticate('admin', 'admin')
        answer = self.url_open('/social_instagram/callback?code=CODE&state=%s' % wizard.csrf_state_token,
                               allow_redirects=False)
        self.assertEqual(answer.status_code, 303)
        self.env.invalidate_all()
        return self.accounts()

    def test_sign_in_address(self):
        wizard = self.wizard()
        url = urlsplit(wizard.action_associate_social_account()['url'])
        self.assertEqual((url.hostname, url.path), ('www.facebook.com', '/v27.0/dialog/oauth'))
        values = {key: value[0] for key, value in parse_qs(url.query).items()}
        self.assertEqual(values, {
            'client_id': '111', 'config_id': '30061', 'response_type': 'code', 'prompt': 'login',
            'state': wizard.csrf_state_token,
            'redirect_uri': self.env['social.account']._instagram_redirect_uri()})
        self.assertNotIn('SECRET', url.query)
        with self.assertRaises(UserError):
            self.wizard(instagram_config_id='config_id=30061').action_associate_social_account()

    def test_older_app_keeps_the_old_sign_in(self):
        url = self.wizard(instagram_config_id=False).action_associate_social_account()['url']
        self.assertTrue(url.startswith('https://www.instagram.com/'))
        account = self.env['social.account'].create({
            'name': 'Old', 'media_id': self.media.id, 'remote_ref': '1', 'instagram_account_id': '1'})
        self.assertTrue(account._instagram_graph_url().startswith('https://graph.instagram.com/'))

    def test_connect_and_post(self):
        account = self.connect()
        self.assertEqual(len(account), 1)
        self.assertEqual((account.remote_ref, account.username, account.instagram_config_id), ('178', 'djtest', '30061'))
        self.assertFalse(account.expire_access_token_date, "a token that never expires has no date")
        self.assertFalse(self.env['wizard.social.account'].search([('csrf_state_token', '!=', False)]),
                         "the secret doesn't stay in the window's record")
        account._update_account_data()
        self.assertEqual(account.follower_count, 42)

        picture = io.BytesIO()
        Image.new('RGB', (400, 400), 'purple').save(picture, 'JPEG')
        post = self.env['social.post'].create({
            'message': 'Bass Night', 'account_ids': [Command.set(account.ids)],
            'image_ids': [Command.create({
                'name': 'a.jpg', 'mimetype': 'image/jpeg', 'datas': base64.b64encode(picture.getvalue())})]})
        post.action_create_post_account()
        line = self.env['social.post.account'].search([('post_id', '=', post.id)])
        self.assertEqual((line.state, line.remote_ref), ('posted', '901'))
        self.assertEqual(line.get_comments()['data'][0]['actor'], 'fan')
        account._refresh_post_statistics(line)
        self.assertEqual(line.like_count, 3)

    def test_several_accounts(self):
        self.meta.accounts.append({'id': '179', 'username': 'second'})
        accounts = self.connect()
        self.assertEqual(set(accounts.mapped('username')), {'djtest', 'second'})
        self.assertEqual(set(accounts.mapped('instagram_account_id')), {'178', '179'})

    def test_connect_again(self):
        self.meta.token['expires_in'] = 60 * 86400
        account = self.connect()
        self.assertEqual((account.expire_access_token_date - fields.Date.today()).days, 60)
        self.meta.token = {'access_token': 'NEW'}
        self.assertEqual(self.connect(), account)
        self.assertEqual(account.instagram_access_token, 'NEW')
        self.assertFalse(account.expire_access_token_date)
        self.assertEqual(self.wizard(account_id=account.id, instagram_config_id='30061').instagram_config_id, '30061')
        window = self.env['wizard.social.account'].with_user(self.admin).create(
            {'media_id': self.media.id, 'account_id': account.id})
        self.assertEqual(window.instagram_config_id, '30061', "it's remembered")

    @mute_logger(CALLBACK_LOG)
    def test_nothing_shared(self):
        self.meta.accounts = []
        self.assertFalse(self.connect())

    @mute_logger(CALLBACK_LOG)
    def test_refused(self):
        self.meta.fail['oauth/access_token'] = (400, {'error': {'message': 'Bad code', 'code': 100}})
        self.assertFalse(self.connect())
        with self.assertRaisesRegex(UserError, 'Bad code'):
            self.env['social.account']._instagram_unified_call('POST', 'oauth/access_token', {
                'code': 'CODE', 'client_secret': 'SECRET', 'client_id': '111',
                'redirect_uri': 'https://x/social_instagram/callback'}, 'Sign-in')

    def test_unreachable_keeps_the_token_out(self):
        with patch.object(requests, 'request', side_effect=requests.ConnectionError('…?access_token=TOKEN')), \
                self.assertRaises(UserError) as caught:
            self.env['social.account']._instagram_unified_call('GET', 'me', {'access_token': 'TOKEN'}, 'Problem')
        self.assertNotIn('TOKEN', str(caught.exception))

    def test_token_runs_out(self):
        account = self.connect()
        today = fields.Date.today()
        account.expire_access_token_date = fields.Date.add(today, days=3)
        account.validate_access_token()
        account.expire_access_token_date = today
        with self.assertRaises(SocialCredentialsError):
            account.validate_access_token()
        self.assertFalse(account._refresh_credentials())
