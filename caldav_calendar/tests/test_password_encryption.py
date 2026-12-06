# -*- coding: utf-8 -*-
from unittest.mock import patch

from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase, new_test_user, tagged

from odoo.addons.caldav_calendar.models import caldav_crypto
from odoo.addons.caldav_calendar.models.caldav_account import PASSWORD_MASK
from odoo.addons.caldav_calendar.models.caldav_service import CalDAVAuthError


@tagged('post_install', '-at_install')
class TestPasswordEncryption(TransactionCase):
    """Calendar passwords are kept encrypted, and never sent back to the
    browser: the form only ever gets a mask."""

    def setUp(self):
        super().setUp()
        self.user = new_test_user(self.env, login='cal_person', groups='base.group_user')
        self.account = self.env['caldav.account'].with_user(self.user).create({
            'name': 'Calendar', 'discovery_url': 'https://dav.example.com/', 'url': 'https://dav.example.com/me/cal/',
            'username': 'me@example.com', 'password': 'my secret'})

    def _stored(self):
        self.env.flush_all()
        self.env.cr.execute('SELECT password_encrypted FROM caldav_account WHERE id = %s',
                            (self.account.id,))
        return self.env.cr.fetchone()[0]

    def test_the_database_never_holds_the_password_as_typed(self):
        stored = self._stored()
        self.assertTrue(stored.startswith('fernet:'))
        self.assertNotIn('my secret', stored)
        self.assertEqual(self.account._caldav_password(), 'my secret')

    def test_the_form_gets_a_mask_not_the_password(self):
        self.account.invalidate_recordset()
        self.assertEqual(self.account.read(['password'])[0]['password'], PASSWORD_MASK)

    def test_saving_the_mask_back_keeps_the_password(self):
        self.account.write({'password': PASSWORD_MASK, 'name': 'Work'})
        self.assertEqual(self.account._caldav_password(), 'my secret')

    def test_a_new_password_replaces_the_old_one(self):
        self.account.password = 'new secret'
        self.assertEqual(self.account._caldav_password(), 'new secret')
        self.account.password = False
        self.assertFalse(self._stored())

    def test_people_cant_read_the_encrypted_value(self):
        with self.assertRaises(AccessError):
            self.account.read(['password_encrypted'])

    def test_the_client_gets_the_real_password(self):
        with patch('odoo.addons.caldav_calendar.models.caldav_account.CalDAVClient') as client:
            self.account._caldav_get_client()
        self.assertEqual(client.call_args.args[2], 'my secret')

    def test_a_lost_key_asks_for_the_password_again(self):
        with patch.object(caldav_crypto, 'decrypt', side_effect=caldav_crypto.UnreadablePassword):
            with self.assertRaisesRegex(CalDAVAuthError, 'enter it again'):
                self.account._caldav_get_client()

    def test_a_password_saved_before_encryption_still_works(self):
        self.assertEqual(caldav_crypto.decrypt('old plain'), 'old plain')
