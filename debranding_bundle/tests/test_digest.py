# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestDigestBanner(TransactionCase):

    def test_the_digest_has_no_odoo_app_banner(self):
        digest = self.env['digest.digest'].create({'name': 'Daily'})
        body = self.env['mail.render.mixin']._render_template(
            'digest.digest_mail_main', 'digest.digest', digest.ids, engine='qweb_view',
            add_context={'title': 'Daily', 'top_button_label': 'Connect',
                         'top_button_url': '/', 'company': self.env.company,
                         'user': self.env.user, 'unsubscribe_token': 'x', 'tips_count': 1,
                         'formatted_date': 'today', 'display_mobile_banner': True,
                         'kpi_data': [], 'tips': [], 'preferences': []},
        )[digest.id]
        self.assertNotIn('play.google.com', body)
        self.assertNotIn('Odoo Mobile', body)

    def test_the_default_digest_loses_odoo_from_its_name(self):
        digest = self.env['digest.digest'].create({'name': 'Your Odoo Periodic Digest'})
        mine = self.env['digest.digest'].create({'name': 'Weekly numbers'})
        self.env['digest.digest']._debranding_rename_digests()
        self.assertEqual(digest.name, 'Your Periodic Digest')
        self.assertEqual(mine.name, 'Weekly numbers')
