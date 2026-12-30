# -*- coding: utf-8 -*-
from types import SimpleNamespace
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged

from odoo.addons.social_media_share.models import social_account

POSTER = 'base.group_user,social_media_base.group_social_media_user'


@tagged('post_install', '-at_install')
class TestConnect(TransactionCase):

    def _back_from(self, company, path='/social_facebook/callback'):
        return patch.object(social_account, 'request', SimpleNamespace(
            httprequest=SimpleNamespace(path=path), session={'social_connect_company': company.id}))

    def test_saved_under_the_chosen_company(self):
        usual, other = self.env.company, self.env['res.company'].create({'name': 'Other Brand'})
        self.env.user.company_ids |= other
        Account, media = self.env['social.account'], self.env['social.media'].create({'name': 'Test Media'})
        values = {'name': 'Page', 'media_id': media.id, 'remote_ref': '77'}
        with self._back_from(other):
            account = Account.create(dict(values))
            self.assertEqual(account.company_id, other)
            self.assertEqual(Account._find_account_to_associate(False, '77'), account, "Connecting again finds it")
        self.assertFalse(Account._find_account_to_associate(False, '77'))
        with self._back_from(other, '/web/dataset/call_kw'):
            self.assertEqual(Account.create(dict(values)).company_id, usual)

    def test_not_a_company_of_someone_else(self):
        other = self.env['res.company'].create({'name': 'Not Yours'})
        poster = new_test_user(self.env, 'poster', groups=POSTER)
        with self._back_from(other):
            self.assertFalse(self.env['social.account'].with_user(poster)._connect_company())

    def test_connect_window(self):
        for media in self.env['social.media'].search([('media_type', 'in', ('facebook', 'instagram'))]):
            self.env['ir.config_parameter'].set_param('web.base.url', 'https://example.com')
            wizard = self.env['wizard.social.account'].create({'media_id': media.id})
            self.assertEqual(wizard.connect_redirect_url, 'https://example.com/social_%s/callback' % media.media_type)
            self.assertFalse(wizard.connect_problem)
            wizard['%s_app_id' % media.media_type] = ' 123 '
            wizard._tidy_keys()
            self.assertEqual(wizard['%s_app_id' % media.media_type], '123')
            wizard['%s_app_id' % media.media_type] = 'My App'
            with self.assertRaises(UserError):
                wizard._tidy_keys()
            self.env['ir.config_parameter'].set_param('web.base.url', 'http://example.com')
            wizard = self.env['wizard.social.account'].create({'media_id': media.id})
            self.assertIn('https://', wizard.connect_problem)


@tagged('post_install', '-at_install')
class TestGuide(HttpCase):

    def test_every_page(self):
        new_test_user(self.env, 'poster', groups=POSTER)
        self.authenticate('poster', 'poster')
        kinds = ['facebook', 'instagram', 'bluesky', 'mastodon', 'fediverse']
        fake = SimpleNamespace(mapped=lambda name: kinds)
        Media = self.env.registry['social.media']
        with patch.object(Media, 'search', lambda *args, **kwargs: fake):
            for page in ('start', 'bluesky', 'meta', 'facebook', 'instagram', 'mastodon', 'fediverse', 'share', 'problems'):
                answer = self.url_open('/social-media/guide/%s' % page)
                self.assertEqual(answer.status_code, 200, page)
                self.assertTrue(answer.text.startswith('<!DOCTYPE html>'), page)
                self.assertIn('aria-current="page"', answer.text)
            kinds.clear()
            self.assertEqual(self.url_open('/social-media/guide/meta').status_code, 404)
            self.assertNotIn('Instagram</a>', self.url_open('/social-media/guide').text)

    def test_only_for_those_who_can_post(self):
        new_test_user(self.env, 'reader', groups='base.group_user')
        self.authenticate('reader', 'reader')
        self.assertEqual(self.url_open('/social-media/guide').status_code, 404)
