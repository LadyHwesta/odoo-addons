# -*- coding: utf-8 -*-
import re

from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import HttpCase, tagged
from odoo.tools import mute_logger

BODY = ('<p>Thanks for signing up.</p>'
        '<p><a href="/unsubscribe_from_list">Unsubscribe</a></p>')


@tagged('post_install', '-at_install')
class TestSignupPage(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.news = cls.env['mailing.list'].create({
            'name': 'News and Updates', 'is_public': True, 'signup_page_slug': 'News',
            'signup_page_intro': 'News about new suites, now and then.',
        })
        cls.welcome = cls.env['mailing.mailing'].create({
            'subject': 'Welcome',
            'mailing_model_id': cls.env.ref('mass_mailing.model_mailing_list').id,
            'contact_list_ids': [(4, cls.news.id)],
            'body_html': BODY,
            'email_from': 'hello@example.com',
        })
        cls.news.welcome_mailing_id = cls.welcome

    def _post(self, data, kiosk=False, url=None):
        page_url = '/odoo/signup-kiosk/news' if kiosk else '/join/news'
        page = self.url_open(page_url)
        token = re.search(r'name="csrf_token"[^>]*?value="([^"]+)"', page.text)
        assert token, page.text[:3000]
        token = token.group(1)
        data = {'csrf_token': token, **data}
        return self.url_open(url or page_url, data=data, allow_redirects=False)

    def test_kiosk_signup_ignores_a_kiosk_field_in_the_form(self):
        """A kiosk page loaded before the fix still sends kiosk=1."""
        response = self._post({'email': 'stale@example.com', 'kiosk': '1',
                               'exit_error': 'x'}, kiosk=True)
        self.assertEqual(response.status_code, 303)
        self.assertIn('/odoo/signup-kiosk/news?thanks=1', response.headers['Location'])
        self.assertTrue(self._subscriptions('stale@example.com'))

    def test_kiosk_form_sends_no_kiosk_field(self):
        page = self.url_open('/odoo/signup-kiosk/news')
        self.assertNotIn('name="kiosk"', page.text)

    def _subscriptions(self, email):
        return self.env['mailing.subscription'].search([
            ('list_id', '=', self.news.id), ('contact_id.email', '=', email)])

    def _welcome_mails(self, email):
        return self.env['mail.mail'].sudo().search([
            ('mailing_id', '=', self.welcome.id), ('email_to', 'ilike', email)])

    # -- the list's settings ----------------------------------------------------------

    def test_address_is_cleaned_and_checked(self):
        self.assertEqual(self.news.signup_page_slug, 'news')
        self.assertEqual(self.news.signup_page_url, self.news.get_base_url() + '/join/news')
        self.assertIn('barcode_type=QR', self.news.signup_page_qr_url)
        self.assertIn('%2Fjoin%2Fnews', self.news.signup_page_qr_url)
        with self.assertRaises(ValidationError):
            self.news.signup_page_slug = 'spring fair!'

    def test_only_public_lists_get_a_page(self):
        with self.assertRaises(ValidationError):
            self.env['mailing.list'].create({'name': 'Staff', 'signup_page_slug': 'staff'})

    @mute_logger('odoo.sql_db')
    def test_addresses_are_unique(self):
        with self.assertRaises(Exception):
            self.env['mailing.list'].create({'name': 'Again', 'is_public': True, 'signup_page_slug': 'news'})
            self.env.flush_all()

    # -- the page ------------------------------------------------------------------------

    def test_page_shows_the_form(self):
        page = self.url_open('/join/news')
        self.assertEqual(page.status_code, 200)
        self.assertIn('Nice to meet you!', page.text)
        self.assertIn('News about new suites', page.text)
        self.assertIn('data-captcha="mailing_list_signup"', page.text)
        self.assertIn('autocomplete="email"', page.text)

    def test_unknown_address_is_not_found(self):
        self.assertEqual(self.url_open('/join/nothing-here').status_code, 404)

    def test_signup_subscribes_and_sends_the_welcome_once(self):
        response = self._post({'name': 'Dana Whitfield', 'email': 'Dana@Example.com'})
        self.assertEqual(response.status_code, 303)
        self.assertIn('/join/news?thanks=1', response.headers['Location'])
        subscription = self._subscriptions('dana@example.com')
        self.assertEqual(len(subscription), 1)
        self.assertEqual(subscription.contact_id.name, 'Dana Whitfield')
        self.assertEqual(len(self._welcome_mails('dana@example.com')), 1)
        # Signing up again: still one subscription, still one welcome email.
        self._post({'email': 'dana@example.com'})
        self.assertEqual(len(self._subscriptions('dana@example.com')), 1)
        self.assertEqual(len(self._welcome_mails('dana@example.com')), 1)
        thanks = self.url_open('/join/news?thanks=1')
        self.assertIn('A welcome email is on its way', thanks.text)

    def test_kiosk_forgets_each_person(self):
        page = self.url_open('/odoo/signup-kiosk/news')
        self.assertIn('autocomplete="off"', page.text)
        self.assertNotIn('id="top"', page.text)  # no site header to wander off to
        response = self._post({'email': 'first@example.com'}, kiosk=True)
        self.assertIn('/odoo/signup-kiosk/news?thanks=1', response.headers['Location'])
        # The next person sees an empty form, not "already subscribed".
        result = self.make_jsonrpc_request('/website_mass_mailing/is_subscriber', {
            'list_id': self.news.id, 'subscription_type': 'email'})
        self.assertFalse(result['value'])
        thanks = self.url_open('/odoo/signup-kiosk/news?thanks=1')
        self.assertIn('Next person', thanks.text)

    def test_old_kiosk_addresses_still_work(self):
        for old in ('/join/news?kiosk=1', '/join/news/kiosk'):
            response = self.url_open(old, allow_redirects=False)
            self.assertTrue(response.headers['Location'].endswith('/odoo/signup-kiosk/news'), old)

    # -- leaving the kiosk ------------------------------------------------------------

    def test_kiosk_pin_is_digits_and_only_its_hash_is_kept(self):
        user = self.env.ref('base.user_admin')
        with self.assertRaises(ValidationError):
            user.signup_kiosk_pin = 'abcd'
        with self.assertRaises(ValidationError):
            user.signup_kiosk_pin = '12'
        user.signup_kiosk_pin = '2468'
        self.assertTrue(user.signup_kiosk_pin_set)
        self.assertFalse(user.signup_kiosk_pin)
        self.assertNotIn('2468', user.sudo().signup_kiosk_pin_hash)
        self.assertTrue(user._check_signup_kiosk_pin('2468'))
        self.assertFalse(user._check_signup_kiosk_pin('1357'))

    def test_people_set_their_own_pin(self):
        user = self.env['res.users'].create({
            'name': 'Sam Staff', 'login': 'sam.kiosk', 'group_ids': [(6, 0, [self.env.ref('base.group_user').id])]})
        user.with_user(user).write({'signup_kiosk_pin': '9753'})
        self.assertTrue(user._check_signup_kiosk_pin('9753'))

    def test_visitors_get_no_way_out(self):
        page = self.url_open('/odoo/signup-kiosk/news')
        self.assertNotIn('Leave the kiosk', page.text)
        response = self._post({'pin': '0000'}, kiosk=True, url='/odoo/signup-kiosk/news/exit')
        self.assertTrue(response.headers['Location'].endswith('/odoo/signup-kiosk/news'))

    def test_leaving_needs_the_pin(self):
        self.env.ref('base.user_admin').signup_kiosk_pin = '2468'
        self.authenticate('admin', 'admin')
        page = self.url_open('/odoo/signup-kiosk/news')
        self.assertIn('Leave the kiosk', page.text)
        self.assertIn('.o_frontend_to_backend_nav { display: none !important; }', page.text)
        wrong = self._post({'pin': '1111'}, kiosk=True, url='/odoo/signup-kiosk/news/exit')
        self.assertEqual(wrong.status_code, 200)
        self.assertIn("That PIN isn", wrong.text)
        right = self._post({'pin': '2468'}, kiosk=True, url='/odoo/signup-kiosk/news/exit')
        self.assertTrue(right.headers['Location'].endswith('/odoo'))

    def test_too_many_wrong_pins_pause(self):
        self.env.ref('base.user_admin').signup_kiosk_pin = '2468'
        self.authenticate('admin', 'admin')
        for _attempt in range(5):
            self._post({'pin': '1111'}, kiosk=True, url='/odoo/signup-kiosk/news/exit')
        paused = self._post({'pin': '2468'}, kiosk=True, url='/odoo/signup-kiosk/news/exit')
        self.assertEqual(paused.status_code, 200)
        self.assertIn('Too many wrong PINs', paused.text)

    def test_kiosk_button_needs_a_pin(self):
        admin = self.env.ref('base.user_admin')
        news = self.news.with_user(admin)
        with self.assertRaises(UserError):
            news.action_open_signup_kiosk()
        admin.signup_kiosk_pin = '2468'
        news.invalidate_recordset()
        admin.invalidate_recordset(['signup_kiosk_pin_set'])
        action = news.action_open_signup_kiosk()
        self.assertEqual(action['url'], '/odoo/signup-kiosk/news')
        self.assertEqual(action['target'], 'self')
        self.assertIn('/report/barcode/', news.action_open_signup_qr()['url'])

    def test_bad_address_shows_an_error(self):
        response = self._post({'name': 'Typo', 'email': 'not-an-address'})
        self.assertEqual(response.status_code, 200)
        self.assertIn('look right. Could you check it?', response.text)
        self.assertIn('value="Typo"', response.text)
        self.assertFalse(self.env['mailing.contact'].search([('name', '=', 'Typo')]))

    def test_bots_filling_the_hidden_field_are_ignored(self):
        response = self._post({'email': 'bot@example.com', 'nickname': 'spammy'})
        self.assertIn('thanks=1', response.headers['Location'])
        self.assertFalse(self._subscriptions('bot@example.com'))

    def test_sign_report_renders(self):
        html = self.env['ir.actions.report']._render_qweb_html(
            'mailing_list_signup_page.report_signup_sign', self.news.ids)[0].decode()
        self.assertIn('Scan with your phone', html)
        self.assertIn('/report/barcode/?barcode_type=QR', html)
