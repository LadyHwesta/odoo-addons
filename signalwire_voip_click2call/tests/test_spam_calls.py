# -*- coding: utf-8 -*-
from odoo.exceptions import ValidationError
from odoo.tests.common import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestSpamCalls(HttpCase):
    """Blocked Callers and the Robot Check for unknown callers."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.server = cls.env['signalwire.server'].create({
            'name': 'Test SignalWire', 'space': 'example.signalwire.com',
            'sip_domain': 'example-abc123.sip.signalwire.com',
            'project_id': 'pid123', 'api_token': 'tok456',
        })
        cls.subproject = cls.env['signalwire.subproject'].create({
            'name': 'Internal Team', 'server_id': cls.server.id,
            'account_sid': 'sub-abc', 'state': 'active',
        })
        cls.user = cls.env['res.users'].create({
            'name': 'Jane Agent', 'login': 'jane.agent@example.com',
            'voip_username': 'user_jane',
        })
        cls.number = cls.env['signalwire.phone_number'].create({
            'name': '+12084449665', 'sid': 'pn-123',
            'subproject_id': cls.subproject.id, 'assigned_user_id': cls.user.id,
        })
        cls.contact = cls.env['res.partner'].create({
            'name': 'Known Customer', 'phone': '(555) 222-3333',
        })
        cls.Blocked = cls.env['signalwire.blocked_caller']

    def _call(self, caller, sid='CA-spam'):
        return self.url_open('/signalwire/voice/inbound', data={
            'To': '+12084449665', 'From': caller, 'CallSid': sid})

    # ---- Blocked Callers ------------------------------------------

    def test_blocked_caller_is_refused_before_ringing(self):
        blocked = self.Blocked.create({'phone_number': '(707) 336-3127'})

        body = self._call('+17073363127').text

        self.assertIn('<Reject', body)
        self.assertNotIn('<Dial', body)
        self.assertEqual(blocked.call_count, 1)
        self.assertTrue(blocked.last_call_date)
        self.assertFalse(self.env['signalwire.live_call'].search(
            [('call_sid', '=', 'CA-spam')]), "a refused call never shows on the panel")

    def test_other_callers_still_ring(self):
        self.Blocked.create({'phone_number': '+17073363127'})
        self.assertIn('<Dial', self._call('+15551234567').text)

    def test_same_number_cannot_be_blocked_twice_in_another_format(self):
        self.Blocked.create({'phone_number': '+1 707 336 3127'})
        with self.assertRaises(Exception), self.cr.savepoint():
            self.Blocked.create({'phone_number': '7073363127'})

    def test_a_partial_number_cannot_be_blocked(self):
        with self.assertRaises(ValidationError):
            self.Blocked.create({'phone_number': '123'})

    def test_block_caller_from_a_voicemail(self):
        voicemail = self.env['signalwire.voicemail'].create({
            'phone_number_id': self.number.id, 'user_id': self.user.id,
            'from_number': '+13605810647'})
        self.assertFalse(voicemail.caller_blocked)

        voicemail.with_user(self.user).action_block_caller()

        voicemail.invalidate_recordset(['caller_blocked'])
        self.assertTrue(voicemail.caller_blocked)
        self.assertTrue(self.Blocked._find('360-581-0647'))
        self.assertIn('<Reject', self._call('+13605810647').text)

    def test_a_caller_without_caller_id_cannot_be_blocked(self):
        voicemail = self.env['signalwire.voicemail'].create({
            'phone_number_id': self.number.id, 'user_id': self.user.id,
            'from_number': 'anonymous'})
        with self.assertRaises(ValidationError):
            voicemail.action_block_caller()

    # ---- Robot Check ------------------------------------------------

    def test_robot_check_off_by_default(self):
        self.assertIn('<Dial', self._call('+15551234567').text)

    def test_unknown_caller_must_press_1(self):
        self.number.robot_check = True

        body = self._call('+15551234567').text

        self.assertIn('<Gather', body)
        self.assertIn('press 1', body)
        self.assertNotIn('<Dial', body)
        self.assertFalse(self.env['signalwire.live_call'].search(
            [('call_sid', '=', 'CA-spam')]), "not on the panel until they pass")

    def test_contacts_skip_the_robot_check(self):
        self.number.robot_check = True
        self.assertIn('<Dial', self._call('+15552223333').text)

    def test_pressing_1_routes_the_call(self):
        self.number.robot_check = True

        body = self.url_open(f'/signalwire/voice/robot_check/{self.number.id}?attempt=1', data={
            'To': '+12084449665', 'From': '+15551234567', 'CallSid': 'CA-ok', 'Digits': '1'}).text

        self.assertIn('sip:user_jane@example-abc123.sip.signalwire.com', body)
        self.assertTrue(self.env['signalwire.live_call'].search([('call_sid', '=', 'CA-ok')]))

    def test_no_answer_gets_one_more_try_then_goodbye(self):
        self.number.robot_check = True
        url = f'/signalwire/voice/robot_check/{self.number.id}'
        form = {'To': '+12084449665', 'From': '+15551234567', 'CallSid': 'CA-bot'}

        second = self.url_open(f'{url}?attempt=1', data=form).text
        self.assertIn('<Gather', second)
        self.assertIn('attempt=2', second)

        last = self.url_open(f'{url}?attempt=2', data=dict(form, Digits='9')).text
        self.assertIn('Goodbye', last)
        self.assertIn('<Hangup', last)
        self.assertNotIn('<Dial', last)

    def test_blocked_beats_being_a_contact(self):
        self.number.robot_check = True
        self.Blocked.create({'phone_number': '+15552223333'})
        self.assertIn('<Reject', self._call('+15552223333').text)
