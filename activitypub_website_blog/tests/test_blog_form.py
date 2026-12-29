# -*- coding: utf-8 -*-
from odoo.tests import Form, TransactionCase, new_test_user, tagged
from odoo.tools.safe_eval import safe_eval


@tagged('post_install', '-at_install')
class TestBlogForm(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.site_a, cls.site_b = cls.env['website'].create([
            {'name': 'A', 'domain': 'https://a.example'}, {'name': 'B', 'domain': 'https://b.example'}])
        cls.actor_a, cls.actor_b = cls.env['activitypub.actor'].create([
            {'name': 'A', 'username': 'form-a', 'website_id': cls.site_a.id},
            {'name': 'B', 'username': 'form-b', 'website_id': cls.site_b.id}])

    def _choices(self, website):
        domain = safe_eval(self.env['blog.blog']._fields['activitypub_actor_id'].domain, {'website_id': website.id})
        return self.env['activitypub.actor'].search(domain) & (self.actor_a | self.actor_b)

    def test_only_the_websites_addresses(self):
        self.assertEqual(self._choices(self.site_a), self.actor_a)

    def test_every_address_when_no_website_is_set(self):
        self.assertEqual(self._choices(self.env['website']), self.actor_a | self.actor_b)

    def test_someone_who_never_sees_the_website_box(self):
        user = new_test_user(self.env, 'one_site', groups='website.group_website_designer,activitypub.group_activitypub_manager')
        user.write({'group_ids': [(3, self.env.ref('website.group_multi_website').id)]})
        with Form(self.env['blog.blog'].with_user(user)) as form:
            form.name = 'News'
            form.activitypub_actor_id = self.actor_a
        self.assertEqual(form.record.activitypub_actor_id, self.actor_a)

    def test_another_websites_address_is_cleared(self):
        self.env.user.group_ids = [(4, self.env.ref('website.group_multi_website').id)]
        with Form(self.env['blog.blog']) as form:
            form.name = 'News'
            form.activitypub_actor_id = self.actor_a
            form.website_id = self.site_a
            self.assertEqual(form.activitypub_actor_id, self.actor_a)
            form.website_id = self.site_b
            self.assertFalse(form.activitypub_actor_id)
