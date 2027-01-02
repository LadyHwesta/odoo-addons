# -*- coding: utf-8 -*-
import re
from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.tests.common import HttpCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestGigPortal(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = new_test_user(cls.env, login='gig.client@example.com', password='gig.client@example.com',
                                 groups='base.group_portal', name='Riley Example')
        cls.client_partner = cls.user.partner_id
        cls.product = cls.env['product.product'].create({
            'name': 'DJ package', 'type': 'service', 'list_price': 800, 'taxes_id': [(5, 0, 0)]})
        today = fields.Date.today()
        cls.gig = cls._gig(cls.client_partner, today + timedelta(days=30), venue_name='Example Hall')
        cls.old = cls._gig(cls.client_partner, today - timedelta(days=60), venue_name='Old Barn')
        cls.stranger = cls.env['res.partner'].create({'name': 'Sam Example', 'email': 'sam.gig@example.com'})
        cls.theirs = cls._gig(cls.stranger, today + timedelta(days=40), venue_name='Secret Cellar')

    @classmethod
    def _gig(cls, partner, day, **vals):
        return cls.env['sale.order'].create({
            'partner_id': partner.id, 'gig_date': day, 'gig_start_hour': 19.0, 'gig_end_hour': 23.5,
            'gig_type': 'private', 'require_signature': True, 'require_payment': False, 'state': 'sent',
            'order_line': [(0, 0, {'product_id': cls.product.id})], **vals})

    def _book(self, order):
        order.with_context(gig_conflict_ok=True).action_confirm()

    def _page(self, url):
        response = self.url_open(url)
        self.assertEqual(response.status_code, 200)
        return re.sub(r'\s+', ' ', response.text)

    def test_signed_in_client_sees_their_events_only(self):
        self.authenticate(self.user.login, self.user.login)
        page = self._page('/my/gigs')
        self.assertIn('Private party at Example Hall', page)
        self.assertIn('Private party at Old Barn', page)
        self.assertLess(page.index('Example Hall'), page.index('Old Barn'))
        self.assertNotIn('Secret Cellar', page)
        self.assertIn('Private party at Example Hall', self._page(f'/my/orders/{self.gig.id}/event'))
        denied = self.url_open(f'/my/orders/{self.theirs.id}/event')
        self.assertNotIn('Secret Cellar', denied.text)
        self.assertEqual(self.make_jsonrpc_request('/my/counters', {'counters': ['gig_count']})['gig_count'], 2)
        self.assertIn('/my/gigs', self._page('/my'))

    def test_signed_out_needs_the_link(self):
        self.assertNotIn('Example Hall', self.url_open(f'/my/orders/{self.gig.id}/event').text)
        self.assertNotIn('Example Hall', self.url_open(f'/my/orders/{self.gig.id}/event?access_token=wrong').text)
        self.assertNotIn('Example Hall', self.url_open('/my/gigs').text)
        self.assertIn('Example Hall', self._page(self.gig.get_portal_url(suffix='/event')))

    def test_every_page_has_the_same_heading(self):
        for suffix in (None, '/event', '/timeline'):
            page = self._page(self.gig.get_portal_url(suffix=suffix))
            self.assertIn('id="gig_heading"', page)
            self.assertIn('7:00', page)
            self.assertNotIn('07:00', page)
            self.assertNotIn('/my/quotes', page)
            self.assertIn('Waiting for your signature', page)
            for path in ('/event?', '/timeline?'):
                self.assertIn(f'/my/orders/{self.gig.id}{path}', page)
            self.assertEqual(page.count('aria-current="page"'), 1)
        plain = self.env['sale.order'].create({'partner_id': self.stranger.id, 'state': 'sent'})
        self.assertNotIn('id="gig_heading"', self._page(plain.get_portal_url()))

    def test_steps_follow_the_booking(self):
        texts = lambda: {s['text']: s['done'] for s in self.gig._gig_portal_steps()}
        self.assertFalse(texts()['Read and sign your quote'])
        self._book(self.gig)
        self.assertTrue(texts()['Date booked'])
        self.assertEqual(self.gig._gig_portal_status()[0], 'Booked')
        self.assertEqual(self.old._gig_portal_status()[0], 'Past event')
        invoice = self.gig._create_invoices()
        self.assertFalse([t for t in texts() if t.startswith('Pay')])
        invoice.action_post()
        self.assertTrue([t for t in texts() if t.startswith('Pay')])
        self.gig._action_cancel()
        self.assertFalse(self.gig._gig_portal_steps())

    def test_sign_in_link_goes_to_the_client_only(self):
        url = self.theirs.get_portal_url(suffix='/event')
        page = self._page(url)
        self.assertIn('Email me a sign-in link', page)
        token = re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)
        post = f'/my/orders/{self.theirs.id}/event/sign-in'
        sent = []
        Wizard = self.env.registry['portal.wizard.user']
        with patch.object(Wizard, '_send_email', lambda wizard: sent.append(wizard.user_id.login)):
            self.url_open(post, data={'csrf_token': token, 'access_token': 'wrong'})
            self.assertFalse(sent)
            data = {'csrf_token': token, 'access_token': self.theirs.access_token, 'email': 'thief@example.com'}
            page = self.url_open(post, data=data).text
            self.url_open(post, data=data)
        self.assertEqual(sent, ['sam.gig@example.com'])
        self.assertIn('Check your email', page)
        self.assertNotIn('signup_token', page)
        self.assertEqual(self.stranger.user_ids.login, 'sam.gig@example.com')
        self.assertTrue(self.stranger.user_ids._is_portal())
        self.assertIn('/web/login?redirect=/my/gigs', self._page(url))

    def test_sign_in_link_without_an_address(self):
        self.stranger.email = False
        self.assertTrue(self.theirs._gig_invite_client())
        self.assertFalse(self.stranger.user_ids)

    def test_time_choices_cover_the_event(self):
        clean = lambda order: [' '.join(t.split()) for t in order._gig_time_choices()]
        times = clean(self.gig)
        self.assertEqual((times[0], times[1], times[-1], len(times)), ('7:00 PM', '7:15 PM', '11:30 PM', 19))
        self.gig.write({'gig_start_hour': 21 + 40 / 60, 'gig_end_hour': 1.0})
        times = clean(self.gig)
        self.assertEqual(times[:3], ['9:40 PM', '9:45 PM', '10:00 PM'])
        self.assertEqual(times[-2:], ['12:45 AM', '1:00 AM'])
        self.assertEqual(len(times), len(set(times)))
        # Every offered time reads back as itself.
        for text in self.gig._gig_time_choices():
            self.assertFalse(self.gig._gig_read_time(text)[1], text)

    def test_typed_times(self):
        self.gig.write({'gig_start_hour': 19.0, 'gig_end_hour': 1.0})
        for text, hour in (('7:10 PM', 19 + 10 / 60), ('7pm', 19), ('8', 20), ('8:20', 20 + 20 / 60), ('19:45', 19.75),
                           ('930', 21.5), ('5 p.m.', 17), ('12:30', 0.5), ('12:15 pm', 12.25), ('0:15', 0.25),
                           ('1:00', 1), ('midnight', 0), ('Noon', 12), ('7:10\u202fPM', 19 + 10 / 60)):
            got, error = self.gig._gig_read_time(text)
            self.assertFalse(error, text)
            self.assertAlmostEqual(got, hour, msg=text)
        for text in ('', 'soon', '25:00', '7:75', '13 pm', '5:00', '5'):
            self.assertTrue(self.gig._gig_read_time(text)[1], text)

    def test_a_time_it_cannot_read_keeps_the_form(self):
        page = self._page(self.gig.get_portal_url(suffix='/timeline'))
        token = re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)
        answer = self.url_open(f'/my/orders/{self.gig.id}/timeline', data={
            'csrf_token': token, 'access_token': self.gig.access_token, 'time': '5:00', 'moment': 'Doors open'}).text
        self.assertIn('AM or PM', answer)
        self.assertIn('value="Doors open"', answer)
        self.assertFalse(self.gig.gig_timeline_ids)
