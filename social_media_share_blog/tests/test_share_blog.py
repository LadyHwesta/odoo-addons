# -*- coding: utf-8 -*-
from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestShareBlog(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.account = cls.env['social.account'].create({
            'name': 'Mine', 'media_id': cls.env['social.media'].create({'name': 'Test Media'}).id})
        cls.post = cls.env['blog.post'].create({
            'name': 'New Mix', 'blog_id': cls.env['blog.blog'].create({'name': 'News'}).id,
            'content': '<p>%s</p>' % ('Something worth reading. ' * 20), 'website_published': True,
            'tag_ids': [(0, 0, {'name': 'Drum and Bass'})]})

    def test_text(self):
        text = self.post._social_share_text('facebook')
        self.assertTrue(text.startswith('New Mix\n\nSomething worth reading.'))
        self.assertIn('…', text)
        self.assertIn(self.post.website_url, text)
        self.assertTrue(text.endswith('#DrumAndBass'))

    def test_a_post_that_is_not_out_yet(self):
        out = (fields.Datetime.now() + timedelta(days=2)).replace(microsecond=0)
        self.post.post_date = out
        share = self.env['social.share'].browse(self.post.action_social_share()['res_id'])
        self.assertEqual((share.when, share.date), ('later', out))
        share.line_ids.date = out - timedelta(hours=1)
        with self.assertRaises(UserError):
            share.action_share()
        share.line_ids.date = out
        share.action_share()
        planned = self.env['social.post'].search([('share_model', '=', 'blog.post')])
        self.assertEqual(planned.state, 'planned')
        self.post.name = 'Newer Mix'
        self.assertIn('Newer Mix', planned.message)
        self.post.website_published = False
        self.assertEqual(planned.state, 'cancelled')

    def test_not_published(self):
        self.post.website_published = False
        with self.assertRaises(UserError):
            self.post.action_social_share()

    def test_open_form_from_the_list(self):
        for view, kind in (('view_blog_post_list', 'list'), ('blog_post_view_kanban', 'kanban')):
            arch = self.env['blog.post'].get_view(self.env.ref('website_blog.%s' % view).id, kind)['arch']
            self.assertIn('name="action_open_form"', arch)
        action = self.post.action_open_form()
        self.assertEqual((action['res_model'], action['res_id']), ('blog.post', self.post.id))
        form = self.env['blog.post'].get_view(*action['views'][0])['arch']
        self.assertIn('name="tag_ids"', form)
        self.assertIn('name="action_social_share"', form)

    def _share(self):
        return self.env['social.share'].browse(self.post.action_social_share()['res_id'])

    def _press(self, share, fails=False):
        """Press Share. What happened, in order: 'kept', or a post sent."""
        log, Share, Post = [], self.env.registry['social.share'], self.env.registry['social.post']

        def send(post):
            log.append(post)
            post.post_account_ids = [(0, 0, {
                'account_id': post.account_ids.id, 'message': post.message, 'state': 'failed' if fails else 'posted'})]
            post._close_publication()

        with patch.object(Share, '_keep', lambda share: log.append('kept')), \
                patch.object(Post, 'action_create_post_account', send):
            return log, share.action_share()

    def test_saved_before_anything_is_sent(self):
        """Facebook and Instagram fetch the picture: it has to be there."""
        share = self._share()
        log, action = self._press(share)
        self.assertEqual(log, ['kept', share.post_ids, 'kept'])
        self.assertEqual(action['tag'], 'display_notification')
        self.assertIn('Test Media', action['params']['message'])

    def test_pressing_twice_posts_once(self):
        for fails in (False, True):
            share = self._share()
            self._press(share, fails)
            posts = share.post_ids
            self.assertEqual(self._press(share, fails)[0], [])
            self.assertEqual(share.post_ids, posts)

    def test_a_failure_shows_the_posts(self):
        action = self._press(self._share(), fails=True)[1]
        self.assertEqual(action['res_model'], 'social.post')

    def test_top_bar_button_only_for_those_who_can_post(self):
        def models(user):
            return self.env['ir.http'].with_user(user)._social_share_models()
        group = 'base.group_user,social_media_base.group_social_media_user'
        self.assertIn('blog.post', models(new_test_user(self.env, 'poster', groups=group)))
        self.assertEqual(models(new_test_user(self.env, 'reader', groups='base.group_user')), [])

    def test_campaign(self):
        share = self._share()
        self.assertFalse(share.campaign_id)
        share.campaign_id = self.env['utm.campaign'].create({'name': 'New Mix Launch'})
        self._press(share)
        self.assertEqual(share.post_ids.campaign_id, share.campaign_id)
        self.assertEqual(self._share().campaign_id, share.campaign_id)   # remembered for next time
