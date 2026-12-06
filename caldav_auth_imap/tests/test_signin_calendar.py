# -*- coding: utf-8 -*-
from unittest.mock import MagicMock, patch

from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, new_test_user, tagged

from odoo.addons.caldav_calendar.models.caldav_service import CalDAVAuthError

CLIENT = 'odoo.addons.caldav_calendar.models.caldav_account.CalDAVAccount._caldav_get_client'
SERVER = 'https://dav.example.com/'


@tagged('post_install', '-at_install')
class TestSigninCalendar(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.imap = cls.env['res.company.imap'].create({
            'company': cls.env.company.id, 'imap_server': 'mail.example.com',
            'caldav_server_url': SERVER})
        cls.user = new_test_user(cls.env, login='rosa@example.com', groups='base.group_user')
        cls.user._auth_imap_clear_password()
        cls.Account = cls.env['caldav.account'].sudo().with_context(active_test=False)

    def setUp(self):
        super().setUp()
        self.mail_password = 'first-password'
        self.startPatcher(patch.object(
            type(self.env['res.company.imap']), '_authenticate',
            lambda _self, conf, login, password: password == self.mail_password))
        self.triggered = []
        self.startPatcher(patch.object(
            type(self.env['ir.cron']), '_trigger',
            lambda cron, at=None: self.triggered.append(cron.cron_name)))

    def _sign_in(self, password=None, user=None):
        user = user or self.user
        return user.with_user(user).sudo()._check_credentials(
            {'type': 'password', 'password': password or self.mail_password},
            {'interactive': True})

    def _accounts(self, user=None):
        return self.Account.search([('user_id', '=', (user or self.user).id)])

    def test_the_first_sign_in_sets_up_the_calendar(self):
        self.assertEqual(self._sign_in()['auth_method'], 'imap')
        account = self._accounts()
        self.assertEqual(len(account), 1)
        self.assertTrue(account.signin_managed)
        self.assertEqual(account.username, 'rosa@example.com')
        self.assertEqual(account.discovery_url, SERVER)
        self.assertEqual(account._caldav_password(), 'first-password')
        self.assertTrue(self.triggered, 'finding the calendar starts straight away')

        client = MagicMock()
        client.discover_calendars.return_value = [
            {'display_name': 'Rosa', 'url': SERVER + 'rosa@example.com/calendar/'}]
        with patch(CLIENT, return_value=client), \
                patch.object(type(account), '_caldav_sync') as sync:
            self.env['caldav.account']._cron_caldav_signin_setup()
        self.assertEqual(account.url, SERVER + 'rosa@example.com/calendar/')
        self.assertEqual(account.name, 'Rosa')
        self.assertEqual(account.sync_status, 'active')
        sync.assert_called_once()

    def test_signing_in_again_changes_nothing(self):
        self._sign_in()
        account = self._accounts()
        account.flush_recordset()
        before = account.write_date
        self.triggered.clear()
        with patch.object(type(account), 'write') as write:
            self._sign_in()
        write.assert_not_called()
        self.assertEqual(len(self._accounts()), 1)
        self.assertEqual(account.write_date, before)

    def test_a_new_mail_password_reaches_the_calendar_at_the_next_sign_in(self):
        self._sign_in()
        account = self._accounts()
        account.write({'url': SERVER + 'cal/', 'sync_status': 'error',
                       'last_sync_error': 'Authentication failed'})
        self.mail_password = 'second-password'
        self._sign_in()
        self.assertEqual(account._caldav_password(), 'second-password')
        self.assertEqual(account.sync_status, 'active')
        self.assertFalse(account.last_sync_error)

    def test_a_calendar_added_by_hand_is_taken_over_not_doubled(self):
        own = self.env['caldav.account'].with_user(self.user).create({
            'name': 'Mine', 'discovery_url': 'https://DAV.example.com/', 'url': SERVER + 'mine/',
            'username': 'Rosa@example.com', 'password': 'old typed password'})
        self._sign_in()
        self.assertEqual(self._accounts(), own)
        self.assertTrue(own.signin_managed)
        self.assertEqual(own._caldav_password(), 'first-password')
        self.assertEqual(own.name, 'Mine')

    def test_no_calendar_server_set_means_nothing_happens(self):
        self.imap.caldav_server_url = False
        self._sign_in()
        self.assertFalse(self._accounts())

    def test_turning_it_off_and_removing_it(self):
        self._sign_in()
        self._accounts().with_user(self.user).action_remove()
        self.assertTrue(self.user.caldav_signin_off, "removing it means they don't want it back")
        self._sign_in()
        self.assertFalse(self._accounts())

    def test_a_portal_user_gets_no_calendar(self):
        portal = new_test_user(self.env, login='client@example.com', groups='base.group_portal')
        portal._auth_imap_clear_password()
        self._sign_in(user=portal)
        self.assertFalse(self._accounts(portal))

    def test_a_refused_password_stops_instead_of_retrying(self):
        self._sign_in()
        account = self._accounts()
        client = MagicMock()
        client.discover_calendars.side_effect = CalDAVAuthError('401 Unauthorized')
        with patch(CLIENT, return_value=client):
            self.env['caldav.account']._cron_caldav_signin_setup()
            self.assertEqual(account.sync_status, 'error')
            self.env['caldav.account']._cron_caldav_signin_setup()
        self.assertEqual(client.discover_calendars.call_count, 1)

    def test_a_calendar_problem_never_stops_the_sign_in(self):
        with patch.object(type(self.env['caldav.account']), '_caldav_signin_update',
                          side_effect=RuntimeError('boom')):
            self.assertEqual(self._sign_in()['auth_method'], 'imap')
        self.assertFalse(self._accounts())

    def test_the_server_address_must_be_https(self):
        with self.assertRaises(ValidationError):
            self.imap.caldav_server_url = 'http://dav.example.com/'

    def test_preferences_show_the_choice_only_where_it_applies(self):
        self.assertTrue(self.user.caldav_signin_available)
        self.imap.caldav_server_url = False
        self.user.invalidate_recordset(['caldav_signin_available'])
        self.assertFalse(self.user.caldav_signin_available)
