# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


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
