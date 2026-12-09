# -*- coding: utf-8 -*-
import re

from odoo.tests.common import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestSignupLead(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.team = cls.env['crm.team'].create({'name': 'Events'})
        cls.tag = cls.env['crm.tag'].create({'name': 'Signed up at an event'})
        cls.news = cls.env['mailing.list'].create({
            'name': 'News and Updates', 'is_public': True, 'signup_page_slug': 'news',
            'signup_create_lead': True, 'signup_lead_team_id': cls.team.id,
            'signup_lead_tag_ids': [(6, 0, cls.tag.ids)],
        })

    def _post(self, data, kiosk=False):
        url = '/odoo/signup-kiosk/news' if kiosk else '/join/news'
        token = re.search(r'name="csrf_token"[^>]*?value="([^"]+)"', self.url_open(url).text)
        return self.url_open(url, data={'csrf_token': token.group(1), **data},
                             allow_redirects=False)

    def _leads(self, email):
        return self.env['crm.lead'].with_context(active_test=False).search(
            [('email_normalized', '=', email)])

    def test_a_signup_becomes_a_lead_and_joins_the_list(self):
        response = self._post({'name': 'Dana Whitfield', 'email': 'Dana@Example.com'})
        self.assertEqual(response.status_code, 303)
        lead = self._leads('dana@example.com')
        self.assertEqual(len(lead), 1)
        self.assertEqual(lead.contact_name, 'Dana Whitfield')
        self.assertEqual(lead.team_id, self.team)
        self.assertEqual(lead.tag_ids, self.tag)
        self.assertIn('the signup page', lead.description)
        self.assertTrue(self.env['mailing.subscription'].search([
            ('list_id', '=', self.news.id), ('contact_id.email', '=', 'dana@example.com')]))

    def test_the_kiosk_makes_leads_too_and_nobody_is_the_salesperson(self):
        self.authenticate('admin', 'admin')
        self._post({'email': 'kiosk@example.com'}, kiosk=True)
        lead = self._leads('kiosk@example.com')
        self.assertEqual(len(lead), 1)
        self.assertIn('the kiosk', lead.description)
        self.assertNotEqual(lead.user_id, self.env.ref('base.user_admin'))

    def test_signing_up_again_notes_the_open_lead_instead(self):
        self._post({'email': 'again@example.com'})
        self._post({'email': 'again@example.com'})
        lead = self._leads('again@example.com')
        self.assertEqual(len(lead), 1)
        self.assertTrue(lead.message_ids.filtered(lambda m: 'again' in (m.body or '')))

    def test_the_chosen_salesperson_gets_the_lead(self):
        seller = self.env['res.users'].create({
            'name': 'Sam Seller', 'login': 'sam.seller',
            'group_ids': [(4, self.env.ref('sales_team.group_sale_salesman').id)]})
        self.news.signup_lead_user_id = seller
        self._post({'email': 'assigned@example.com'})
        self.assertEqual(self._leads('assigned@example.com').user_id, seller)

    def test_no_lead_when_the_list_does_not_ask_for_one(self):
        self.news.signup_create_lead = False
        self._post({'email': 'quiet@example.com'})
        self.assertFalse(self._leads('quiet@example.com'))
