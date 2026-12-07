# -*- coding: utf-8 -*-
from datetime import timedelta

import vobject

from odoo import fields
from odoo.tests import TransactionCase, tagged

LINK = 'https://meet.example/abc-123'


@tagged('post_install', '-at_install')
class TestInviteMeetingLink(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        start = fields.Datetime.now() + timedelta(days=5)
        cls.guest = cls.env['res.partner'].create({'name': 'Guest', 'email': 'guest@example.com'})
        cls.event = cls.env['calendar.event'].with_context(no_mail_to_attendees=True).create({
            'name': 'Planning call', 'start': start, 'stop': start + timedelta(hours=1),
            'partner_ids': [(4, cls.guest.id)], 'videocall_location': LINK,
        })

    def _vevent(self, event):
        return vobject.readOne(event._get_ics_file()[event.id].decode()).vevent

    def test_link_in_the_invitation_file(self):
        vevent = self._vevent(self.event)
        self.assertEqual(vevent.url.value, LINK)
        self.assertTrue(vevent.description.value.endswith(LINK))

    def test_notes_kept_above_the_link(self):
        self.event.description = '<p>Agenda: launch</p>'
        text = self._vevent(self.event).description.value
        self.assertTrue(text.startswith('Agenda: launch'))
        self.assertTrue(text.endswith(LINK))

    def test_no_link_no_change(self):
        self.event.videocall_location = False
        vevent = self._vevent(self.event)
        self.assertFalse(hasattr(vevent, 'url'))
        self.assertNotIn('Join the video meeting', getattr(vevent, 'description', None) and vevent.description.value or '')

    def test_discuss_meeting_link(self):
        self.event._set_discuss_videocall_location()
        self.assertTrue(self.event.videocall_location.startswith('http'))
        self.assertEqual(self._vevent(self.event).url.value, self.event.videocall_location)
