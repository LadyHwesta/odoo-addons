# -*- coding: utf-8 -*-
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestSignupSection(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.news = cls.env['mailing.list'].create({
            'name': 'News and Updates', 'is_public': True, 'signup_page_slug': 'news'})
        cls.env['mailing.list'].create({'name': 'No page', 'is_public': True})
        cls.marketer = new_test_user(cls.env, 'md.marketer', groups='base.group_user,mass_mailing.group_mass_mailing_user')
        cls.staff = new_test_user(cls.env, 'md.staff', groups='base.group_user')

    def _section(self, user):
        day = self.env['my.day'].with_user(user).get_day()
        return next((s for s in day['sections'] if s['key'] == 'signup'), None)

    def test_signup_pages_with_kiosk_buttons(self):
        section = self._section(self.marketer)
        self.assertEqual(section['column'], 'plan')
        self.assertEqual([item['name'] for item in section['items']], ['News and Updates'])
        item = section['items'][0]
        self.assertEqual(item['meta'], '/join/news')
        self.assertEqual([b['method'] for b in item['buttons']],
                         ['action_open_signup_kiosk', 'action_open_signup_qr'])
        self.assertIn('kiosk PIN', section['note'])
        self.marketer.signup_kiosk_pin = '2468'
        self.marketer.invalidate_recordset(['signup_kiosk_pin_set'])
        self.assertFalse(self._section(self.marketer)['note'])

    def test_last_in_the_plan_column(self):
        keys = self.env['my.day']._my_day_sections()
        plan = [key for column, key in keys if column == 'plan']
        self.assertEqual(plan[-1], 'signup')

    def test_hidden_without_email_marketing(self):
        self.assertIsNone(self._section(self.staff))
