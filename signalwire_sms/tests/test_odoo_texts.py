# -*- coding: utf-8 -*-
from unittest.mock import MagicMock, patch

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged

from odoo.addons.signalwire_voip.models.signalwire_api import SignalWireAPIError


@tagged('post_install', '-at_install')
class TestOdooTexts(TransactionCase):
    """Odoo's own texts (sms.sms), sent from our number."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.country_id = cls.env.ref('base.us')
        server = cls.env['signalwire.server'].create({
            'name': 'Test SignalWire', 'space': 'example.signalwire.com',
            'project_id': 'pid123', 'api_token': 'tok456',
        })
        subproject = cls.env['signalwire.subproject'].create({
            'name': 'Internal Team', 'server_id': server.id,
            'account_sid': 'sub-abc', 'state': 'active',
        })
        cls.number = cls.env['signalwire.phone_number'].create({
            'name': '+12084449665', 'sid': 'pn-123', 'subproject_id': subproject.id,
        })
        cls.env.company.signalwire_sms_number_id = cls.number
        cls.partner = cls.env['res.partner'].create({
            'name': 'Jane Customer', 'phone': '(707) 802-1234'})

    def setUp(self):
        super().setUp()
        self.client = MagicMock()
        self.client.compat_post.return_value = {'sid': 'sms-1', 'status': 'queued'}
        patcher = patch(
            'odoo.addons.signalwire_voip.models.signalwire_server.'
            'SignalWireServer._get_client', return_value=self.client)
        patcher.start()
        self.addCleanup(patcher.stop)
        iap = patch('odoo.addons.sms.tools.sms_api.SmsApi._contact_iap')
        self.iap = iap.start()
        self.addCleanup(iap.stop)

    def _text(self, user=None):
        """What the SMS button next to a phone number does."""
        env = self.env(user=user) if user else self.env
        env['sms.composer'].with_context(
            default_res_model='res.partner', default_res_id=self.partner.id,
            default_composition_mode='comment', default_number_field_name='phone',
        ).create({'body': 'hello there'}).action_send_sms()
        return self.env['mail.notification'].search(
            [('res_partner_id', '=', self.partner.id), ('notification_type', '=', 'sms')],
            order='id desc', limit=1)

    def test_the_sms_button_uses_our_number(self):
        notification = self._text()

        self.client.compat_post.assert_called_once()
        self.assertEqual(self.client.compat_post.call_args.kwargs['From'], '+12084449665')
        self.assertEqual(self.client.compat_post.call_args.kwargs['To'], '+17078021234')
        self.assertEqual(notification.notification_status, 'pending')
        self.iap.assert_not_called()
        text = self.env['signalwire.sms'].search([('sid', '=', 'sms-1')])
        self.assertEqual(text.partner_id, self.partner)
        self.assertEqual(
            len(self.partner.message_ids.filtered(lambda m: 'hello there' in m.body)), 1,
            "it's on the contact once, not twice")

    def test_without_a_number_odoos_service_is_used(self):
        self.env.company.signalwire_sms_number_id = False
        self.iap.return_value = []

        self._text()

        self.iap.assert_called_once()
        self.client.compat_post.assert_not_called()

    def test_someone_without_phone_system_access_can_send(self):
        user = self.env['res.users'].create({
            'name': 'Office', 'login': 'office-texts', 'email': 'office@example.com',
            'group_ids': [(6, 0, [self.env.ref('base.group_user').id,
                                  self.env.ref('base.group_partner_manager').id])]})
        self.assertEqual(self._text(user).notification_status, 'pending')
        self.client.compat_post.assert_called_once()

    def test_a_contact_who_replied_stop_is_never_texted(self):
        self.partner.sms_blocked = True

        notification = self._text()

        self.client.compat_post.assert_not_called()
        self.assertEqual(notification.notification_status, 'bounce')
        self.assertEqual(notification.failure_type, 'sms_not_allowed')
        self.assertIn('STOP', notification.failure_reason)

    def test_stop_counts_for_every_contact_with_the_number(self):
        self.env['res.partner'].create({
            'name': 'Zed, same phone', 'phone': '+1 707-802-1234', 'sms_blocked': True})
        with self.assertRaises(UserError):
            self.number.send_sms('+17078021234', 'hi')
        self.client.compat_post.assert_not_called()

    def test_a_refusal_says_why(self):
        self.client.compat_post.side_effect = SignalWireAPIError('Not registered', status=400)
        notification = self._text()
        self.assertEqual(notification.failure_type, 'sms_rejected')
        self.assertIn('Not registered', notification.failure_reason)

    def test_one_bad_text_doesnt_stop_the_others(self):
        self.client.compat_post.side_effect = [
            SignalWireAPIError('no connection'), {'sid': 'sms-2', 'status': 'queued'}]
        texts = self.env['sms.sms'].create([
            {'number': '+17078021234', 'body': 'same'}, {'number': '+17078021235', 'body': 'same'}])
        texts.send(unlink_sent=False)
        self.assertEqual(texts.mapped('state'), ['error', 'pending'])

    def test_delivery_reports_reach_the_chatter(self):
        notification = self._text()
        text = self.env['signalwire.sms'].search([('sid', '=', 'sms-1')])

        text._set_delivery_status('delivered')

        self.assertEqual(notification.notification_status, 'sent')

    def test_a_text_blocked_by_the_carrier_shows_as_failed(self):
        notification = self._text()
        text = self.env['signalwire.sms'].search([('sid', '=', 'sms-1')])

        text._set_delivery_status('undelivered', '30007')

        self.assertEqual(text.state, 'undelivered (30007)')
        self.assertEqual(notification.failure_type, 'sms_rejected')
        self.assertIn('spam', notification.failure_reason)

    def test_numbers_are_sent_the_way_the_phone_service_needs(self):
        for written in ('(707) 802-1234', '707.802.1234', '1 707 802 1234', '+1 (707) 802-1234'):
            self.assertEqual(self.number._sms_e164(written), '+17078021234', written)
        self.assertEqual(self.number._sms_e164('+44 20 7946 0958'), '+442079460958')
        for bad in ('', 'ask at the desk', '12'):
            with self.assertRaises(UserError):
                self.number._sms_e164(bad)

    def test_the_send_sms_window_explains_a_refusal(self):
        self.client.compat_post.side_effect = SignalWireAPIError('Not registered', status=400)
        wizard = self.env['signalwire.sms.compose'].create({
            'partner_id': self.partner.id, 'phone_number_id': self.number.id,
            'to': self.partner.phone, 'body': 'hi'})
        with self.assertRaisesRegex(UserError, 'Not registered'):
            wizard.action_send()

    def test_the_settings_page_opens(self):
        arch = self.env['res.config.settings'].get_view(view_type='form')['arch']
        self.assertIn('signalwire_sms_number_id', arch)
