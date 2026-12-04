# -*- coding: utf-8 -*-
import base64

from odoo.tests.common import TransactionCase, tagged
from odoo.tools import file_open

from ..models.bot_name import PARAM_EMAIL, PARAM_NAME


@tagged('post_install', '-at_install')
class TestBotName(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.bot = cls.env.ref('base.partner_root').with_context(active_test=False)
        cls.company = cls.env.ref('base.main_company')
        cls.params = cls.env['ir.config_parameter'].sudo()

    def _reset(self, name='OdooBot', email='odoobot@example.com', image=True):
        self.params.set_param(PARAM_NAME, False)
        self.params.set_param(PARAM_EMAIL, False)
        vals = {'name': name, 'email': email}
        if image:
            vals['image_1920'] = self.env['res.company']._debranding_stock_bot_image()
        self.bot.write(vals)
        self.company.alias_domain_id = False

    def test_installed_bot_no_longer_called_odoobot(self):
        self.assertNotEqual(self.bot.name, 'OdooBot')
        self.assertNotEqual(self.bot.image_1920, self.env['res.company']._debranding_stock_bot_image())

    def test_odoo_values_replaced(self):
        self._reset()
        self.company.name = 'Bear Valley Bakery'
        self.assertEqual(self.bot.name, 'Bear Valley Bakery Bot')
        self.assertFalse(self.bot.image_1920)
        self.assertEqual(self.bot.email, 'odoobot@example.com')  # no mail domain yet

    def test_email_from_the_mail_domain_added_later(self):
        self._reset()
        domain = self.env['mail.alias.domain'].create({'name': 'bakery.example', 'catchall_alias': 'catchall'})
        self.company.alias_domain_id = domain
        self.assertEqual(self.bot.email, 'catchall@bakery.example')
        domain.catchall_alias = 'replies'
        self.assertEqual(self.bot.email, 'replies@bakery.example')

    def test_own_name_follows_a_renamed_company(self):
        self._reset()
        self.company.name = 'Old Name'
        self.company.name = 'New Name'
        self.assertEqual(self.bot.name, 'New Name Bot')

    def test_hand_chosen_values_left_alone(self):
        self._reset(name='MW Bot', email='catchall@meskis.example', image=False)
        with file_open('base/static/img/company_image.png', 'rb') as image:
            self.bot.image_1920 = base64.b64encode(image.read())  # their own picture
        domain = self.env['mail.alias.domain'].create({'name': 'other.example'})
        self.company.write({'name': 'Meskis Works', 'alias_domain_id': domain.id})
        self.assertEqual(self.bot.name, 'MW Bot')
        self.assertEqual(self.bot.email, 'catchall@meskis.example')
        self.assertTrue(self.bot.image_1920)

    def test_renamed_by_hand_after_us_then_left_alone(self):
        self._reset()
        self.company.name = 'Acme'
        self.bot.name = 'Acme Helper'
        self.company.name = 'Acme Two'
        self.assertEqual(self.bot.name, 'Acme Helper')
