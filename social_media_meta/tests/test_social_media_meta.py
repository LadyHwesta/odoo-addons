# -*- coding: utf-8 -*-
import json
from unittest.mock import MagicMock, patch

import requests

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import Form, HttpCase, tagged

PATH = 'odoo.addons.social_media_meta.models.social_account.requests.'
PAGES = [{'id': '71', 'name': 'Choir', 'access_token': 'PAGE'}]


def answer(body, status=200):
    return MagicMock(status_code=status, json=lambda: body)


@tagged('post_install', '-at_install')
class TestSocialMediaMeta(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.facebook = cls.env.ref('social_media_facebook.social_media_facebook')
        cls.instagram = cls.env.ref('social_media_instagram.social_media_instagram')
        cls.Account = cls.env['social.account']
        cls.put = cls.env['ir.config_parameter'].sudo().set_param

    def share(self):
        self.put('social_media_meta.relay_url', 'https://hub.example/')
        self.put('social_media_meta.relay_key', 'KEY')

    def wizard(self, media, **values):
        return self.env['wizard.social.account'].create({'media_id': media.id, **values})

    def account(self, media, **values):
        return self.Account.create({'name': "Choir", 'media_id': media.id, 'user_id': self.env.user.id, **values})

    # Signing in ---------------------------------------------------------
    def test_off(self):
        """Without an address and key, it's your own app as before."""
        self.put('social_media_meta.relay_url', False)
        self.assertFalse(self.wizard(self.facebook).meta_shared)
        self.put('social_media_meta.relay_key', 'KEY')
        for unsafe in ('http://hub.example', 'hub.example', 'ftp://hub.example'):
            self.put('social_media_meta.relay_url', unsafe)
            self.assertFalse(self.Account._meta_shared_ready(), unsafe)

    def test_start(self):
        self.share()
        wizard = self.wizard(self.facebook)
        with patch(PATH + 'post', return_value=answer({'url': 'https://hub.example/meta_connect/go/x'})) as post:
            action = wizard.action_associate_social_account()
        self.assertEqual(action['url'], 'https://hub.example/meta_connect/go/x')
        self.assertEqual(post.call_args.args, ('https://hub.example/meta_connect/start',))
        self.assertEqual(post.call_args.kwargs['json'], {
            'kind': 'facebook', 'state': wizard.csrf_state_token, 'base': self.Account.get_base_url()})
        self.assertEqual(post.call_args.kwargs['headers'], {'Authorization': 'Bearer KEY'})
        with patch(PATH + 'post', return_value=answer({'url': 'https://hub.example.evil/x'})), self.assertRaises(UserError):
            wizard._get_url_authorize()
        with patch(PATH + 'post', return_value=answer({'error': "This key isn't valid."}, 401)), \
                self.assertRaisesRegex(UserError, "This key isn't valid"):
            wizard._get_url_authorize()

    def test_facebook_comes_back(self):
        self.share()
        wizard = self.wizard(self.facebook, csrf_state_token='state')
        with patch(PATH + 'post', return_value=answer({'app_id': '5', 'pages': PAGES})) as post, \
                patch.object(type(self.Account), '_trigger_initial_sync'):
            got = self.Account.sudo().get_access_token_facebook('code', 'state')
            self.assertEqual(got, ('5', False, 'shared:state'))
            self.Account.sudo().create_facebook_accounts(*got)
        self.assertEqual(post.call_args.kwargs['json'], {'code': 'code'})
        account = self.Account.search([('facebook_account_id', '=', '71')])
        self.assertEqual((account.facebook_access_token, account.facebook_app_secret), ('PAGE', False))
        # Connecting it again suggests the same way. One with its own app keeps that.
        self.assertTrue(self.wizard(self.facebook, account_id=account.id).meta_shared)
        account.need_update = True
        with patch.object(type(self.Account), '_trigger_initial_sync'):
            self.Account.sudo().create_facebook_accounts(*got)
        self.assertFalse(account.need_update)
        account.facebook_app_secret = 'own'
        self.assertFalse(self.wizard(self.facebook, account_id=account.id).meta_shared)
        self.assertTrue(wizard.exists())

    def test_instagram_comes_back(self):
        self.share()
        self.wizard(self.instagram, csrf_state_token='state')
        Account = self.Account.sudo().with_context(instagram_oauth_state='state')
        calls = {'me/assigned_instagram_accounts': {'data': [{'id': '81', 'username': 'choir'}]}}
        with patch(PATH + 'post', return_value=answer({'app_id': '5', 'access_token': 'IG', 'expires_in': None, 'config_id': '9'})), \
                patch.object(type(self.Account), '_trigger_initial_sync'), \
                patch.object(type(self.Account), '_instagram_unified_call',
                             lambda self, method, path, values, problem: calls.get(path, {'id': path, 'username': 'choir'})):
            Account.create_instagram_accounts(*Account.get_access_token_instagram('code', 'state'))
        account = self.Account.search([('instagram_account_id', '=', '81')])
        self.assertEqual((account.instagram_access_token, account.instagram_config_id), ('IG', '9'))

    def test_window(self):
        self.share()
        with Form(self.env['wizard.social.account'].with_context(default_media_id=self.facebook.id)) as form:
            self.assertTrue(form.meta_shared)
            self.assertTrue(form._get_modifier('facebook_app_id', 'invisible'))
            form.meta_own_app = True
            self.assertFalse(form._get_modifier('facebook_app_id', 'invisible'))
            form.facebook_app_id, form.facebook_app_secret = '1', 'x'

    def test_changing_apps_signs_in_again(self):
        """Update has to go to Meta then, whatever Update Token says."""
        self.share()
        for media, kind in ((self.facebook, 'facebook'), (self.instagram, 'instagram')):
            account = self.account(media, **{kind + '_app_id': '1', kind + '_app_secret': 'own'})
            opened = self.env['wizard.social.account'].with_context(account.action_update_account()['context'])
            with Form(opened) as form:
                self.assertTrue(form.meta_own_app)
                self.assertFalse(form.update_token)
                form.meta_own_app = False
                self.assertTrue(form.update_token)
                form.meta_own_app = True
                self.assertFalse(form.update_token)
                form.meta_own_app = False
                form.update_token = False
            with patch(PATH + 'post', return_value=answer({'url': 'https://hub.example/meta_connect/go/x'})):
                self.assertEqual(form.record.action_update_account()['url'], 'https://hub.example/meta_connect/go/x')
            # Staying with the same app only refreshes the details.
            with patch.object(type(self.Account), '_update_account_data') as details:
                self.assertFalse(opened.create({}).action_update_account())
            details.assert_called_once()
            # And back to their own.
            account['%s_app_secret' % kind] = False
            wizard = opened.create({'meta_own_app': True, kind + '_app_id': '1', kind + '_app_secret': 'x'})
            self.assertIn('client_id=1&', wizard.action_update_account()['url'])

    def test_own_app_views(self):
        wizard = self.wizard(self.facebook, facebook_app_id='1', facebook_app_secret='x')
        self.assertNotIn('read_insights', wizard._get_url_authorize()['url'])
        wizard.meta_views = True
        self.assertIn('read_insights', wizard._get_url_authorize()['url'])

    # Views --------------------------------------------------------------
    def lines(self, account, number=2):
        return self.env['social.post.account'].create([{
            'account_id': account.id, 'message': "Hello", 'state': 'posted', 'remote_ref': 'r%s' % one,
            'published_date': fields.Datetime.now()} for one in range(number)])

    def views(self, media, reply, **values):
        account = self.account(media, **values)
        lines = self.lines(account)
        with patch(PATH + 'get', **reply) as get:
            account._meta_count_views(lines)
        return lines, get

    def test_facebook_views(self):
        lines, get = self.views(self.facebook, {'return_value': answer(
            {'data': [{'name': 'post_media_view', 'period': 'lifetime', 'values': [{'value': 42}]}]})}, facebook_access_token='T')
        self.assertEqual(lines.mapped('impression_count'), [42, 42])
        self.assertEqual(get.call_args.kwargs['params'], {'metric': 'post_media_view', 'access_token': 'T'})

    def test_instagram_views(self):
        lines, get = self.views(self.instagram, {'return_value': answer(
            {'data': [{'name': 'views', 'total_value': {'value': 7}}]})}, instagram_access_token='T', instagram_config_id='9')
        self.assertEqual(lines.mapped('impression_count'), [7, 7])
        self.assertTrue(get.call_args.args[0].startswith('https://graph.facebook.com/'))

    def test_no_views(self):
        """Not allowed: ask once, not for every post. Too few to tell isn't zero."""
        lines, get = self.views(self.facebook, {'return_value': answer({'error': {'code': 200}}, 403)})
        self.assertEqual(get.call_count, 1)
        lines, get = self.views(self.facebook, {'side_effect': requests.ConnectionError('access_token=T')})
        self.assertEqual(get.call_count, 1)
        lines, get = self.views(self.facebook, {'side_effect': [
            answer({'error': {'code': 100}}, 400), answer({'data': [{'values': [{'value': 3}]}]})]})
        self.assertEqual(sorted(lines.mapped('impression_count')), [0, 3])
        self.assertIsNone(self.Account._meta_views({'data': []}))

    def test_views_after_the_rest(self):
        account = self.account(self.facebook, facebook_account_id='1', facebook_access_token='T')
        lines = self.lines(account)
        likes = MagicMock(status_code=200, json=lambda: {'likes': {'summary': {'total_count': 5}}})
        with patch('odoo.addons.social_media_facebook.models.social_account.requests.get', side_effect=lambda url, **kw: (
                answer({'data': [{'values': [{'value': 9}]}]}) if url.endswith('/insights') else likes)):
            self.assertEqual(account._refresh_post_statistics(lines), lines)
        self.assertEqual(lines.mapped('like_count') + lines.mapped('impression_count'), [5, 5, 9, 9])

    # Guide --------------------------------------------------------------
    def test_guide(self):
        self.authenticate('admin', 'admin')
        self.put('social_media_meta.relay_url', False)
        self.assertIn('read_insights', self.url_open('/social-media/guide/meta').text)
        self.assertIn('App secret', self.url_open('/social-media/guide/facebook').text)
        self.assertIn('About 30 minutes', self.url_open('/social-media/guide').text)
        self.share()
        self.assertEqual(self.url_open('/social-media/guide/meta').status_code, 404)
        for page in ('start', 'facebook', 'instagram', 'problems', 'share'):
            text = self.url_open('/social-media/guide/' + page).text
            self.assertNotIn('guide/meta', text, page)
            self.assertNotIn('App secret', text, page)
        self.assertIn('Continue to Facebook', self.url_open('/social-media/guide/facebook').text)
